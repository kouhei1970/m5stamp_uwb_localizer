/**
 * @file uwb_ranging_service.cpp
 * @brief uwb::RangingService の実装（ハード依存、ESP-IDF/FreeRTOS を使う）。
 */
#include "uwb_ranging_service.hpp"

#include "esp_log.h"
#include "esp_timer.h"

namespace uwb {

namespace {
const char* kLogTag = "uwb_ranging_svc";

/** EkfTuning::model (0=CV/1=CA) を uwb_motion へ変換する。
 *  model は uwb_motion の値そのままに揃えてあるが（uwb_ranging_types.hpp
 *  EkfTuning::model のコメント参照）、未知の値（NVS破損等）は安全側の
 *  CV へ倒す。 */
uwb_motion motionFromTuning(const EkfTuning& tuning)
{
    return (tuning.model == 1) ? UWB_MOTION_CA : UWB_MOTION_CV;
}
} // namespace

RangingService::~RangingService()
{
    stop();
}

bool RangingService::start(Qm33120& radio, AnchorTable& table, const ServiceConfig& cfg)
{
    if (taskHandle_ != nullptr) {
        // 二重 start()。先に stop() すること。
        ESP_LOGE(kLogTag, "start() called while already running");
        return false;
    }

    radio_ = &radio;
    table_  = &table;
    cfg_    = cfg;

    // 二重刻みの取り違えに気づけるよう、両方のペーシングが同時に有効なら
    // 1回だけ警告する（値は自動で変えない。ServiceConfig::cycleIntervalMs
    // のフィールドコメント参照）。
    if (cfg_.cycleIntervalMs > 0 && cfg_.scheduler.cycleIntervalMs > 0) {
        ESP_LOGW(kLogTag,
                 "ServiceConfig::cycleIntervalMs(%lu) と scheduler.cycleIntervalMs(%lu) が"
                 "両方非ゼロです。周期が二重に刻まれます。scheduler.cycleIntervalMs は0にしてください",
                 static_cast<unsigned long>(cfg_.cycleIntervalMs),
                 static_cast<unsigned long>(cfg_.scheduler.cycleIntervalMs));
    }

    tableMutex_   = xSemaphoreCreateMutex();
    latestMutex_  = xSemaphoreCreateMutex();
    statsMutex_   = xSemaphoreCreateMutex();
    stoppedSem_    = xSemaphoreCreateBinary();
    resultQueue_  = xQueueCreate(4, sizeof(CycleResult));
    latestQueue_  = xQueueCreate(1, sizeof(CycleResult));

    if (tableMutex_ == nullptr || latestMutex_ == nullptr || statsMutex_ == nullptr ||
        stoppedSem_ == nullptr || resultQueue_ == nullptr || latestQueue_ == nullptr) {
        ESP_LOGE(kLogTag, "failed to allocate mutex/queue objects");
        // running_ はまだ false のまま。stop() は生成済み分だけ後始末する。
        stop();
        return false;
    }

    running_ = true;
    const BaseType_t ok = xTaskCreatePinnedToCore(&RangingService::taskTrampoline, "uwb_ranging_svc",
                                                   cfg_.stack, this, cfg_.prio, &taskHandle_,
                                                   uwb_port_task_core(cfg_.core));
    if (ok != pdPASS) {
        ESP_LOGE(kLogTag, "xTaskCreatePinnedToCore() failed");
        running_    = false;
        taskHandle_ = nullptr;
        stop();
        return false;
    }
    return true;
}

void RangingService::stop()
{
    if (taskHandle_ != nullptr) {
        running_ = false;
        // 実行中の1周期が終わって処理タスクが自ら終了するまで待つ
        // （無線交換の途中で強制終了しない。taskMain() 末尾で give される）。
        if (stoppedSem_ != nullptr) {
            xSemaphoreTake(stoppedSem_, portMAX_DELAY);
        }
        taskHandle_ = nullptr;
    }

    if (resultQueue_ != nullptr) {
        vQueueDelete(resultQueue_);
        resultQueue_ = nullptr;
    }
    if (latestQueue_ != nullptr) {
        vQueueDelete(latestQueue_);
        latestQueue_ = nullptr;
    }
    if (tableMutex_ != nullptr) {
        vSemaphoreDelete(tableMutex_);
        tableMutex_ = nullptr;
    }
    if (latestMutex_ != nullptr) {
        vSemaphoreDelete(latestMutex_);
        latestMutex_ = nullptr;
    }
    if (statsMutex_ != nullptr) {
        vSemaphoreDelete(statsMutex_);
        statsMutex_ = nullptr;
    }
    if (stoppedSem_ != nullptr) {
        vSemaphoreDelete(stoppedSem_);
        stoppedSem_ = nullptr;
    }
}

void RangingService::lockTable()
{
    // 先にインクリメントしてから待つ: 処理タスクが周期末で tableMutex_ を
    // 離した直後にこのカウンタを見て vTaskDelay(1) するかどうかを決める
    // ため、待ち始める前に「今から待つ」ことを見えるようにしておく必要が
    // ある（tableMutex() の優先度逆転対策。uwb_ranging_service.hpp 冒頭
    // コメント参照）。
    //
    // Increment before waiting: the service task inspects this counter
    // right after releasing tableMutex_ at the end of a cycle, so a waiter
    // must become visible before it actually starts waiting.
    tableWaiters_.fetch_add(1, std::memory_order_release);
    xSemaphoreTake(tableMutex_, portMAX_DELAY);
    tableWaiters_.fetch_sub(1, std::memory_order_release);
}

void RangingService::unlockTable()
{
    xSemaphoreGive(tableMutex_);
}

bool RangingService::getLatest(CycleResult& out) const
{
    if (latestMutex_ == nullptr) {
        return false; // start() 前 / stop() 後
    }
    xSemaphoreTake(latestMutex_, portMAX_DELAY);
    out = latest_;
    xSemaphoreGive(latestMutex_);
    return true;
}

AnchorStats RangingService::stats(size_t anchorIndex) const
{
    AnchorStats result{};
    if (statsMutex_ == nullptr) {
        return result;
    }
    const size_t idx = (anchorIndex >= kMaxAnchors) ? (kMaxAnchors - 1) : anchorIndex;
    xSemaphoreTake(statsMutex_, portMAX_DELAY);
    result = statsSnapshot_[idx];
    xSemaphoreGive(statsMutex_);
    return result;
}

void RangingService::resetStats()
{
    if (tableMutex_ == nullptr) {
        return;
    }
    // scheduler_ の書き込み（処理タスクが周期の中で行う）と競合しないよう
    // tableMutex() を取ってから触る（tableMutex() のフィールドコメント参照:
    // 処理タスクは1周期の間ずっとこれを保持しているため、ここを取れた時点で
    // 「今この瞬間は周期の合間」であることが保証される）。コンソールから
    // 呼ばれ得るので、素の xSemaphoreTake() ではなく lockTable() の
    // 飢餓対策プロトコルを使う（uwb_ranging_service.hpp 冒頭コメント参照）。
    lockTable();
    if (scheduler_ != nullptr) {
        scheduler_->resetStats();
    }
    unlockTable();

    if (statsMutex_ != nullptr) {
        xSemaphoreTake(statsMutex_, portMAX_DELAY);
        for (size_t i = 0; i < kMaxAnchors; ++i) {
            statsSnapshot_[i] = AnchorStats{};
        }
        xSemaphoreGive(statsMutex_);
    }
}

void RangingService::reinitEkf()
{
    if (!cfg_.enableEkf || tableMutex_ == nullptr) {
        return;
    }
    // resetStats() 同様、コンソールから呼ばれ得るので lockTable() の
    // 飢餓対策プロトコルを使う。
    lockTable();
    if (pipeline_ != nullptr && table_ != nullptr) {
        const EkfTuning& tuning = table_->ekfTuning();
        pipeline_->initEkf(motionFromTuning(tuning), tuning.sigmaA, tuning.gate);
    }
    unlockTable();
}

void RangingService::taskTrampoline(void* arg)
{
    static_cast<RangingService*>(arg)->taskMain();
}

void RangingService::sampleHookTrampoline(const RangingSample& sample, void* user)
{
    static_cast<RangingService*>(user)->onRangingSample(sample);
}

void RangingService::onRangingSample(const RangingSample& sample)
{
    // taskMain() の手順2（runCycle()呼び出し）の内側から同期的に呼ばれる。
    // その手順は手順1でtableMutex_を取った後なので、ここもtableMutex_保持中
    // （table_->modeDecision()の参照・pipeline_->updateEkf()の呼び出しとも、
    // 他タスクによる table.set()/update() と競合しない。uwb_ranging_service.hpp
    // tableMutex() コメント参照）。
    //
    // 78d7cfa で入った測位モード自動切替の規律をここでも守る:
    // RangingOnly（有効アンカー2台以下）のときはソルバ・EKFを一切呼ばない
    // （taskMain() のrangingOnly判定と同じ条件）。
    if (!cfg_.enableEkf || table_->modeDecision().mode == PositioningMode::RangingOnly) {
        return;
    }

    // updateEkf() の tS は「単調増加の秒」であればよい（uwb_ranging_pipeline.hpp
    // のコメント）。サンプル自身の測距時刻（RangingSample::t_us、rangeOne()が
    // 測距開始直前に埋めた実測値）をそのまま使う — これが本改修の狙い
    // （周期末尾のtUsではなく、各距離が実際に測られた時刻で処理される）。
    const double tS  = static_cast<double>(sample.t_us) / 1e6;
    const int64_t t0 = esp_timer_get_time();
    // サンプル1本だけを渡す（n=1）。uwb_ekf_update()はスカラー逐次更新
    // 設計なので1本ずつ呼んでも正しい（components/uwb_loc/src/uwb_ekf.c
    // 冒頭コメント）。同じ測距を周期末尾でもう一度渡すと二重更新になるため、
    // taskMain() はこの呼び出し以外でupdateEkf()を呼ばない。
    lastEkfFix_ = pipeline_->updateEkf(tS, &sample, 1);
    const int64_t t1 = esp_timer_get_time();

    ekfUsThisCycle_ += static_cast<uint32_t>(t1 - t0);
    ekfUpdatedThisCycle_ = true;
}

void RangingService::taskMain()
{
    // タスク自身のスタック上ではなく heap に置く（components/uwb_qm33120/src/
    // uwb_qm33120.cpp の Impl と同じ new/delete による PImpl 的所有）。
    scheduler_ = new RangingScheduler(*radio_, *table_, cfg_.scheduler);
    pipeline_   = new PositioningPipeline(*table_, cfg_.pipeline);

    // 測距1本ごとの逐次EKF観測更新フック（onRangingSample()）を登録する。
    // enableEkf==falseのときもフック自体は常に登録しておき、no-opの判定は
    // onRangingSample()側に持たせる（設定変更のたびに付け外しする必要が
    // なく単純）。runCycle()の内側から同じタスク文脈で同期的に呼ばれるので、
    // 新しいタスク・キューは増えない（RangingSampleHookのコメント参照）。
    scheduler_->setSampleHook(&RangingService::sampleHookTrampoline, this);

    if (cfg_.enableEkf) {
        // 起動直後の1回だけ組む。以後はアンカー表の構成が変わるたびに
        // reinitEkf() を呼び出し側（コンソール等）から呼んでもらう
        // （旧main.cppが `pipeline.initEkf()` を再度呼んでいたのと同じ考え方）。
        // 呼び出し側（main.cpp）が service.start() より前に table.setEkfTuning()
        // 済みであること — ここは table_->ekfTuning() をそのまま使う。
        const EkfTuning& tuning = table_->ekfTuning();
        pipeline_->initEkf(motionFromTuning(tuning), tuning.sigmaA, tuning.gate);
    }

    uint32_t seq              = 0;
    TickType_t lastWakeTick   = xTaskGetTickCount();

    while (running_) {
        CycleResult result{};

        // --- アンカー表を保護しながら1周期ぶん測距・測位する ---
        // tableMutex() のフィールドコメントのとおり、runCycle() の無線
        // 交換の間ずっと保持する（table.set() との競合を避けるため）。
        xSemaphoreTake(tableMutex_, portMAX_DELAY);

        result.tUs      = esp_timer_get_time();

        // 逐次EKF更新（onRangingSample()）の今周期ぶんの集計をリセットして
        // から回す。onRangingSample()はrunCycle()の内側、測距1本が成功する
        // たびに同期的に呼ばれる（uwb_ranging_scheduler.hpp
        // RangingSampleHook / onRangingSample() のコメント参照）。
        ekfUpdatedThisCycle_ = false;
        ekfUsThisCycle_        = 0;

        result.n         = scheduler_->runCycle(result.samples, kMaxAnchors);
        result.cycleMs  = scheduler_->lastCycleMs();

        // モードが RANGING_ONLY（有効アンカー2台以下、AnchorTable::evaluateMode()の
        // 自動判定）のときはソルバ・EKFを一切呼ばない（呼んでも有効測距数不足で
        // 同じ ok=false になるだけだが、無駄な計算そのものを省く。docs記載の
        // 「測位モード自動切替」仕様）。PositionResult は既定構築のまま
        // （ok=false, solvable=false）にし、levelUsed だけ通常経路と揃えておく。
        const bool rangingOnly = (table_->modeDecision().mode == PositioningMode::RangingOnly);

        const int64_t t0 = esp_timer_get_time();
        if (rangingOnly) {
            result.lv0.levelUsed = SolverLevel::Lv0;
        } else {
            result.lv0 = pipeline_->solve(result.samples, result.n, SolverLevel::Lv0);
        }
        const int64_t t1 = esp_timer_get_time();
        result.solveUsLv0 = static_cast<uint32_t>(t1 - t0);

        if (rangingOnly) {
            result.lv2.levelUsed = SolverLevel::Lv2;
        } else {
            result.lv2 = pipeline_->solve(result.samples, result.n, SolverLevel::Lv2);
        }
        const int64_t t2 = esp_timer_get_time();
        result.solveUsLv2 = static_cast<uint32_t>(t2 - t1);

        // Lv3（EKF）は上のLv0/Lv2と違い、ここではもう呼ばない。
        // onRangingSample()がrunCycle()の内側で測距1本ごとに逐次
        // updateEkf(...,1)を呼び済みなので、ここで改めてまとめて呼ぶと
        // 同じ測距を二重にEKFへ入れてしまう（uwb_ranging_service.hpp
        // 冒頭のタスク・キュー構成コメント参照）。ここでは、その周期中に
        // 得られた結果（lastEkfFix_/ekfUpdatedThisCycle_/ekfUsThisCycle_）を
        // CycleResultへ詰め替えるだけ。
        result.haveLv3 = cfg_.enableEkf;
        if (cfg_.enableEkf) {
            if (rangingOnly) {
                // RangingOnlyの間はonRangingSample()も何もしていないので
                // （同じ条件判定）、lastEkfFix_は古いモードのときの値の
                // ままにせず、Lv0/Lv2と同様に既定値（ok=false,solvable=false）
                // を見せる。
                result.lv3.levelUsed = SolverLevel::Lv3;
            } else if (ekfUpdatedThisCycle_) {
                // この周期に1本以上成功し、onRangingSample()が実際に
                // updateEkf()を呼んだ。その最後の結果をそのまま使う。
                result.lv3 = lastEkfFix_;
            } else {
                // この周期は1本も測距成功しなかった（欠測）。EKFの内部状態
                // （e->t含む）は前回成功時のまま保持されている——次に成功
                // した時刻からのdtで uwb_ekf_update() 内部の予測が正しく
                // 繋がる設計なので（components/uwb_loc/src/uwb_ekf.c）、
                // ここで0本のupdateEkf()呼び出しを追加する必要はない
                // （追加すると、周期開始時刻という実測に基づかない時刻を
                // 使う羽目になるだけで、しかも「呼び出した」という点で
                // 二重更新の一種になる）。呼び出し側には「この周期に新しい
                // 推定は無い」ことだけ伝えるため、保持している最後の推定を
                // 見せつつ ok=false にする（Lv0/Lv2が欠測時にsolvable=false,
                // ok=falseを返すのと意味論を揃えた）。
                result.lv3        = lastEkfFix_;
                result.lv3.ok      = false;
                result.lv3.levelUsed = SolverLevel::Lv3;
            }
            // 逐次更新の合計所要時間（1本も成功しなければ0のまま）。
            result.solveUsLv3 = ekfUsThisCycle_;
        }

        // stats() 用のスナップショットをこの周期のうちに更新する
        // （tableMutex 保持中 = scheduler_ の書き込みと競合しないタイミング）。
        if (statsMutex_ != nullptr) {
            xSemaphoreTake(statsMutex_, portMAX_DELAY);
            for (size_t i = 0; i < kMaxAnchors; ++i) {
                statsSnapshot_[i] = scheduler_->stats(i);
            }
            xSemaphoreGive(statsMutex_);
        }

        xSemaphoreGive(tableMutex_);

        // --- 飢餓対策: 離した直後に待ち手がいれば1ティック譲る ---
        // cycleIntervalMs==0（連続実行）だと次周期の頭で即座にこの
        // tableMutex_ を取り直してしまい、FreeRTOS のミューテックスは
        // FIFO ではないため core 0 の低優先度タスク（コンソール等）が
        // 無期限に飢える（uwb_ranging_service.hpp 冒頭「tableMutex() の
        // 優先度逆転」参照。実機で確認・修正済み）。待ち手がいないときは
        // vTaskDelay() を呼ばないのでコストはゼロ。
        //
        // Starvation fix: yield one tick right after releasing the mutex
        // if someone is waiting. With cycleIntervalMs==0 this task would
        // otherwise re-take tableMutex_ again immediately at the top of
        // the next cycle, and FreeRTOS mutexes aren't FIFO-fair, so a
        // low-priority waiter on core 0 (console etc.) could starve
        // forever. Costs nothing when nobody is waiting.
        // 追記（実機で判明）: 1 tick 譲るだけでは足りない。core 0 に固定された
        // 待ち手（TCP コンソール・WebSocket コマンドのタスク、優先度 4〜5）は、
        // その 1 ms の間 core 0 を優先度 10 のログタスク（USB へ毎周期 1 KB
        // 書き出し）に取られて走れず、依然として飢えた。そこで「待ち手が
        // ミューテックスを取る（= カウンタが減る）まで、上限 20 ms の範囲で
        // 1 tick ずつ譲り続ける」。待ち手は取得後すぐカウンタを減らすので、
        // 通常は 1〜3 ms で再開する。上限は、待ち手が消えた場合でも測距が
        // 止まらないための安全弁。
        //
        // Addendum (measured on hardware): a single tick is not enough.
        // Waiters pinned to core 0 (TCP console / WebSocket command tasks,
        // priority 4-5) could not run during that 1 ms because the logger
        // task (priority 10, ~1 KB of USB output per cycle) owned core 0,
        // so they still starved. Keep yielding one tick at a time until
        // the waiter has taken the mutex (the counter drops), bounded by
        // 20 ms so ranging never stalls if the waiter disappears.
        if (tableWaiters_.load(std::memory_order_acquire) != 0) {
            const TickType_t handoffStart = xTaskGetTickCount();
            do {
                vTaskDelay(1);
            } while (tableWaiters_.load(std::memory_order_acquire) != 0 &&
                     (xTaskGetTickCount() - handoffStart) < pdMS_TO_TICKS(20));
        }

        ++seq;
        result.seq = seq;

        // --- 結果の配布（このタスクは絶対にブロックしない） ---
        xSemaphoreTake(latestMutex_, portMAX_DELAY);
        latest_ = result;
        xSemaphoreGive(latestMutex_);

        xQueueOverwrite(latestQueue_, &result);

        if (xQueueSend(resultQueue_, &result, 0) != pdTRUE) {
            // 満杯: 最古の1件を捨てて入れ直す（drop-oldest）。
            CycleResult dropped;
            (void)xQueueReceive(resultQueue_, &dropped, 0);
            (void)xQueueSend(resultQueue_, &result, 0);
        }

        if (cfg_.cycleIntervalMs > 0) {
            vTaskDelayUntil(&lastWakeTick, pdMS_TO_TICKS(cfg_.cycleIntervalMs));
        } else {
            // ペーシング無し。次の周期の起点として使う lastWakeTick だけは
            // 更新しておく（cycleIntervalMs を後から変える運用は想定して
            // いないため、実際にはここは通らない経路だが安全側に倒す）。
            lastWakeTick = xTaskGetTickCount();
        }
    }

    delete pipeline_;
    pipeline_ = nullptr;
    delete scheduler_;
    scheduler_ = nullptr;

    if (stoppedSem_ != nullptr) {
        xSemaphoreGive(stoppedSem_);
    }
    vTaskDelete(nullptr);
}

} // namespace uwb
