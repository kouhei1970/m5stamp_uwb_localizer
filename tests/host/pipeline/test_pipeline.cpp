/**
 * @file test_pipeline.cpp
 * @brief components/uwb_ranging のハード非依存部分（AnchorTable /
 * PositioningPipeline）を、実機ハードウェアなしで検証するホスト側テスト。
 *
 * 合成測距データ（既知アンカー配置＋既知タグ座標から計算した理論距離）を
 * uwb::RangingSample[] の形で組み立て、uwb::PositioningPipeline::solve() に
 * 直接渡す。スケジューラ（components/uwb_ranging/src/uwb_ranging_scheduler.cpp、
 * ESP-IDF依存）は経由しない — ここで検証したいのは測位パイプラインの論理
 * （欠測の扱い、外れ値ゲート、同一平面/原点通過の検出と警告、
 * 「測位不能」の返し方）であり、TWRの通信そのものではないため。
 *
 * さらに components/uwb_cfgstore のハード非依存部分（設定のシリアライズ/
 * デシリアライズ）も同じバイナリで検算する。NVSへの実際の読み書きは
 * ESP-IDF 依存なのでここには含めず、バイト列の往復・境界値・壊れたデータの
 * 扱いだけを見る（実機が無い段階で検証できるのはこの層まで）。
 *
 * tests/host/loc/test_uwb.c と同じ CHECK() マクロの
 * 流儀（PASS/FAILをその場でカウントし、失敗時だけ内容を表示する）を踏襲する。
 */
#include <cmath>
#include <cstdio>

#include <cstring>

#include "uwb_cfgstore_blob.hpp"
#include "uwb_qm33120_frame_match.hpp"
#include "uwb_qm33120_timing.hpp"
#include "uwb_qm33120_twr_config.hpp"
#include "uwb_qm33120_units.hpp"
#include "uwb_ranging_anchor_table.hpp"
#include "uwb_ranging_mode.hpp"
#include "uwb_ranging_pipeline.hpp"

using namespace uwb;

static int g_run  = 0;
static int g_fail = 0;

#define CHECK(cond, ...)                                            \
    do {                                                            \
        ++g_run;                                                    \
        if (!(cond)) {                                               \
            ++g_fail;                                                \
            std::printf("  NG  %s:%d  ", __FILE__, __LINE__);         \
            std::printf(__VA_ARGS__);                                 \
            std::printf("\n");                                        \
        }                                                             \
    } while (0)

namespace {

float dist3(const float* a, const float* b)
{
    const float dx = a[0] - b[0];
    const float dy = a[1] - b[1];
    const float dz = a[2] - b[2];
    return std::sqrt(dx * dx + dy * dy + dz * dz);
}

/** entries/tag から、全アンカー分の RangingSample を（欠測なしで）組み立てる。 */
void makeSamples(const AnchorEntry* entries, size_t n, const float* tag, RangingSample* out)
{
    for (size_t i = 0; i < n; ++i) {
        out[i].anchor_index = i;
        out[i].ok            = true;
        out[i].distance_m    = dist3(tag, entries[i].pos);
        out[i].elapsed_ms    = 5;
    }
}

/*
 * ------------------------------------------------------------ 乱数
 *
 * tests/host/survey/test_survey.c の自前 xorshift32 + Box-Muller をそのまま
 * 移植したもの（libc の rand() は実装依存で環境ごとに数値が変わるので使わない。
 * 固定シードでどの環境でも同じ数値が出ることが目的）。シナリオ19（ノイズ+
 * 外れ値混入下でのLv2ゲート検証）と29で使う。
 */
struct Rng32 {
    unsigned int s;
};

void rngSeed(Rng32& r, unsigned int seed) { r.s = seed ? seed : 1u; }

unsigned int rngNext(Rng32& r)
{
    unsigned int x = r.s;
    x ^= x << 13;
    x ^= x >> 17;
    x ^= x << 5;
    r.s = x;
    return x;
}

/** [0,1) の一様乱数。上位24bitだけ使う。 */
double rngUniform(Rng32& r)
{
    return static_cast<double>(rngNext(r) >> 8) * (1.0 / 16777216.0);
}

/** Box-Muller。標準正規。 */
double rngNormal(Rng32& r)
{
    double u1 = rngUniform(r);
    double u2 = rngUniform(r);
    if (u1 < 1e-12) u1 = 1e-12;
    return std::sqrt(-2.0 * std::log(u1)) * std::cos(2.0 * 3.14159265358979323846 * u2);
}

} // namespace

/* ==================================================================== *
 * 1. アンカー4台・非同一平面・ノイズなし → 真値と一致
 * ==================================================================== */
static void scenario1_exact_4anchors()
{
    std::printf("--- 1. アンカー4台・非同一平面・ノイズなし ---\n");

    static const AnchorEntry entries[4] = {
        {0x0001, {0.0f, 0.0f, 2.4f}, 0.0f, true},
        {0x0002, {5.0f, 0.0f, 0.2f}, 0.0f, true},
        {0x0003, {5.0f, 5.0f, 2.4f}, 0.0f, true},
        {0x0004, {0.0f, 5.0f, 0.2f}, 0.0f, true},
    };
    const float truth[3] = {2.0f, 3.0f, 1.2f};

    AnchorTable table;
    CHECK(table.set(entries, 4), "AnchorTable::set() 失敗");

    const PlacementCheck pc = table.checkPlacement();
    CHECK(!pc.coplanar, "4台が非同一平面のはずなのに coplanar=1 と判定された");

    RangingSample samples[4];
    makeSamples(entries, 4, truth, samples);

    PositioningPipeline pipeline(table);

    const PositionResult lv0 = pipeline.solve(samples, 4, SolverLevel::Lv0);
    CHECK(lv0.solvable && lv0.ok, "Lv0 が解けなかった (solvable=%d ok=%d)", lv0.solvable, lv0.ok);
    CHECK(dist3(lv0.p, truth) < 1e-3f, "Lv0 の位置が真値と一致しない (誤差=%.6f)",
          static_cast<double>(dist3(lv0.p, truth)));

    const PositionResult lv2 = pipeline.solve(samples, 4, SolverLevel::Lv2);
    CHECK(lv2.solvable && lv2.ok, "Lv2 が解けなかった (solvable=%d ok=%d)", lv2.solvable, lv2.ok);
    CHECK(dist3(lv2.p, truth) < 1e-3f, "Lv2 の位置が真値と一致しない (誤差=%.6f)",
          static_cast<double>(dist3(lv2.p, truth)));
    CHECK(!lv2.ambiguous, "非同一平面配置なのに ambiguous=1 になった");
    CHECK(lv2.excluded == 0, "無雑音・外れ値なしなのに excluded=0x%lx", lv2.excluded);
}

/* ==================================================================== *
 * 2. アンカー5台で1台に大きな外れ値 → Lv2が弾き、解が維持される
 * ==================================================================== */
static void scenario2_outlier_rejected()
{
    std::printf("--- 2. アンカー5台、1台に大きな外れ値 ---\n");

    static const AnchorEntry entries[5] = {
        {0x0001, {0.0f, 0.0f, 2.4f}, 0.0f, true}, {0x0002, {5.0f, 0.0f, 0.2f}, 0.0f, true},
        {0x0003, {5.0f, 5.0f, 2.4f}, 0.0f, true}, {0x0004, {0.0f, 5.0f, 0.2f}, 0.0f, true},
        {0x0005, {2.5f, 2.5f, 2.4f}, 0.0f, true},
    };
    const float truth[3] = {2.0f, 3.0f, 1.2f};

    AnchorTable table;
    CHECK(table.set(entries, 5), "AnchorTable::set() 失敗");

    RangingSample samples[5];
    makeSamples(entries, 5, truth, samples);
    const size_t outlierIdx = 2;
    samples[outlierIdx].distance_m += 3.0f; // 大きなNLOSバイアスを模擬

    PositioningPipeline pipeline(table);
    const PositionResult lv2 = pipeline.solve(samples, 5, SolverLevel::Lv2);

    CHECK(lv2.solvable && lv2.ok, "外れ値混入で解が維持されなかった (solvable=%d ok=%d)", lv2.solvable,
          lv2.ok);
    const bool excludedOutlier = (lv2.excluded & (1UL << outlierIdx)) != 0;
    CHECK(excludedOutlier, "外れ値アンカー(添字%zu)が excluded に入っていない (excluded=0x%lx)",
          outlierIdx, lv2.excluded);
    CHECK(dist3(lv2.p, truth) < 0.05f, "外れ値を弾いた後も真値から離れすぎている (誤差=%.4f)",
          static_cast<double>(dist3(lv2.p, truth)));
}

/* ==================================================================== *
 * 3. アンカー5台のうち2台が欠測 → 有効3件なので「測位不能」
 * ==================================================================== */
static void scenario3_two_missing_unsolvable()
{
    std::printf("--- 3. アンカー5台のうち2台が欠測（有効3件） ---\n");

    static const AnchorEntry entries[5] = {
        {0x0001, {0.0f, 0.0f, 2.4f}, 0.0f, true}, {0x0002, {5.0f, 0.0f, 0.2f}, 0.0f, true},
        {0x0003, {5.0f, 5.0f, 2.4f}, 0.0f, true}, {0x0004, {0.0f, 5.0f, 0.2f}, 0.0f, true},
        {0x0005, {2.5f, 2.5f, 2.4f}, 0.0f, true},
    };
    const float truth[3] = {2.0f, 3.0f, 1.2f};

    AnchorTable table;
    CHECK(table.set(entries, 5), "AnchorTable::set() 失敗");

    RangingSample samples[5];
    makeSamples(entries, 5, truth, samples);
    samples[3].ok = false; // 欠測（応答なし/タイムアウト）
    samples[4].ok = false;

    PositioningPipeline pipeline(table);
    const PositionResult lv2 = pipeline.solve(samples, 5, SolverLevel::Lv2);

    CHECK(lv2.nTotal == 3, "有効測距数の数え方がおかしい (nTotal=%d, 期待3)", lv2.nTotal);
    CHECK(!lv2.solvable, "有効測距3件なのにソルバを呼んでしまった (solvable=%d)", lv2.solvable);
    CHECK(!lv2.ok, "有効測距3件なのに ok=1 になった（測位不能を返すべき）");
}

/* ==================================================================== *
 * 4. アンカー5台のうち1台が欠測 → 有効4件で解ける
 * ==================================================================== */
static void scenario4_one_missing_solvable()
{
    std::printf("--- 4. アンカー5台のうち1台が欠測（有効4件） ---\n");

    static const AnchorEntry entries[5] = {
        {0x0001, {0.0f, 0.0f, 2.4f}, 0.0f, true}, {0x0002, {5.0f, 0.0f, 0.2f}, 0.0f, true},
        {0x0003, {5.0f, 5.0f, 2.4f}, 0.0f, true}, {0x0004, {0.0f, 5.0f, 0.2f}, 0.0f, true},
        {0x0005, {2.5f, 2.5f, 2.4f}, 0.0f, true},
    };
    const float truth[3] = {2.0f, 3.0f, 1.2f};

    AnchorTable table;
    CHECK(table.set(entries, 5), "AnchorTable::set() 失敗");

    RangingSample samples[5];
    makeSamples(entries, 5, truth, samples);
    samples[4].ok = false; // 1台だけ欠測。外れ値バイアスは入れない（無雑音）

    PositioningPipeline pipeline(table);
    const PositionResult lv2 = pipeline.solve(samples, 5, SolverLevel::Lv2);

    CHECK(lv2.nTotal == 4, "有効測距数の数え方がおかしい (nTotal=%d, 期待4)", lv2.nTotal);
    CHECK(lv2.solvable, "有効測距4件あるのに solvable=0 になった");
    CHECK(lv2.ok, "有効測距4件あるのに ok=0 になった (残差RMS=%.4f)",
          static_cast<double>(lv2.residualRms));
    CHECK(dist3(lv2.p, truth) < 1e-3f, "1台欠測時の位置が真値と一致しない (誤差=%.6f)",
          static_cast<double>(dist3(lv2.p, truth)));
}

/* ==================================================================== *
 * 5. 同一平面配置（天井4隅、原点は通らない）→ coplanarが検出され警告が出る
 * ==================================================================== */
static void scenario5_coplanar_detected()
{
    std::printf("--- 5. 同一平面配置（天井、原点は通らない） ---\n");

    static const AnchorEntry entries[4] = {
        {0x0001, {0.2f, 0.2f, 2.4f}, 0.0f, true}, {0x0002, {7.8f, 0.2f, 2.4f}, 0.0f, true},
        {0x0003, {7.8f, 5.8f, 2.4f}, 0.0f, true}, {0x0004, {0.2f, 5.8f, 2.4f}, 0.0f, true},
    };
    const float truth[3] = {4.0f, 3.0f, 1.2f};

    AnchorTable table;
    CHECK(table.set(entries, 4), "AnchorTable::set() 失敗");

    const PlacementCheck pc = table.checkPlacement();
    CHECK(pc.coplanar, "天井4隅の同一平面配置なのに coplanar=0 と判定された"
                        "（呼び出し側はこの値を見て警告ログを出す）");
    CHECK(!pc.originWarning,
          "平面オフセット=2.4m でワールド原点を通らないはずなのに originWarning=1 になった "
          "(offset=%.4f)",
          static_cast<double>(pc.offsetM));

    // 同一平面でも Lv2 自体は解ける（ただし高さは鏡像の可能性があるので
    // ambiguous=1 になる。docs/ANCHOR_PLACEMENT.md の実測どおりであることも
    // 併せて確認しておく）。
    RangingSample samples[4];
    makeSamples(entries, 4, truth, samples);
    PositioningPipeline pipeline(table);
    const PositionResult lv2 = pipeline.solve(samples, 4, SolverLevel::Lv2);
    CHECK(lv2.solvable, "同一平面配置(非原点)で solvable=0 になった");
    CHECK(lv2.ok, "同一平面配置(非原点)で ok=0 になった（原点通過ケースと混同していないか確認）");
    CHECK(lv2.ambiguous, "同一平面配置なのに ambiguous=0 になった（高さが一意に決まるのは不自然）");
}

/* ==================================================================== *
 * 6. アンカー平面が z=0（原点を通る）→ Lv2が失敗し、パイプラインが
 *    それを「測位不能」として正しく扱う
 * ==================================================================== */
static void scenario6_origin_plane_fails()
{
    std::printf("--- 6. アンカー平面が原点を通る (z=0) ---\n");

    static const AnchorEntry entries[4] = {
        {0x0001, {0.0f, 0.0f, 0.0f}, 0.0f, true}, {0x0002, {5.0f, 0.0f, 0.0f}, 0.0f, true},
        {0x0003, {5.0f, 5.0f, 0.0f}, 0.0f, true}, {0x0004, {0.0f, 5.0f, 0.0f}, 0.0f, true},
    };
    const float truth[3] = {2.0f, 3.0f, 1.2f};

    AnchorTable table;
    CHECK(table.set(entries, 4), "AnchorTable::set() 失敗");

    const PlacementCheck pc = table.checkPlacement();
    CHECK(pc.coplanar, "z=0の4台は同一平面のはずなのに coplanar=0 と判定された");
    CHECK(pc.originWarning,
          "平面が厳密に原点を通る(z=0)はずなのに originWarning=0 になった (offset=%.6f)",
          static_cast<double>(pc.offsetM));

    RangingSample samples[4];
    makeSamples(entries, 4, truth, samples);
    PositioningPipeline pipeline(table);
    const PositionResult lv2 = pipeline.solve(samples, 4, SolverLevel::Lv2);

    // 実測で判明している既知の挙動 (docs/ANCHOR_PLACEMENT.md):
    // 有効測距は4件あるのでソルバは呼ばれる (solvable=1) が、
    // Beck法が同一平面かつ原点通過で特異になり Gauss-Newton も動けず、
    // 共分散が特異になって Lv2 は ok=0 を返す。
    CHECK(lv2.solvable, "有効測距4件あるのに solvable=0 になった（原点通過の判定と混同していないか）");
    CHECK(!lv2.ok, "既知の失敗条件(原点通過の同一平面)なのに ok=1 になった。"
                   "third_party 側の挙動が変わった可能性がある");

    // パイプラインの呼び出し側からすると、この ok=0 がそのまま「測位不能」の
    // シグナルになる。2D固定へのフォールバックが用意されていることも確認する。
    table.setDimension2D(truth[2]);
    const PositionResult lv2_2d = pipeline.solve(samples, 4, SolverLevel::Lv2);
    CHECK(lv2_2d.solvable && lv2_2d.ok, "dim=2 フォールバック後も解けなかった (solvable=%d ok=%d)",
          lv2_2d.solvable, lv2_2d.ok);
    if (lv2_2d.solvable && lv2_2d.ok) {
        const float xyErr = std::sqrt((lv2_2d.p[0] - truth[0]) * (lv2_2d.p[0] - truth[0]) +
                                       (lv2_2d.p[1] - truth[1]) * (lv2_2d.p[1] - truth[1]));
        CHECK(xyErr < 1e-3f, "dim=2 フォールバック後のxy位置が真値と一致しない (誤差=%.6f)",
              static_cast<double>(xyErr));
    }
    table.setDimension3D();
}

/* ==================================================================== *
 * 7. docs/archive/REIMPL_PLAN.md R1: usToUus()（実us -> UUS 変換）の検算
 * ==================================================================== */
static void scenario7_r1_us_to_uus()
{
    std::printf("--- 7. R1: uwb::detail::usToUus() 検算 ---\n");
    using uwb::detail::usToUus;

    // docs/archive/REIMPL_PLAN.md R1 に明記された例。
    CHECK(usToUus(650) == 634, "650実us -> 634UUSのはずが %u", usToUus(650));
    CHECK(usToUus(1000) == 975, "1000実us -> 975UUSのはずが %u", usToUus(1000));

    // 端点・追加確認: 0はそのまま0。
    CHECK(usToUus(0) == 0, "0実us -> 0UUSのはずが %u", usToUus(0));

    // 4992/5120 = 499.2/512 が正確な比になる値では割り切れる
    // (10000実us = 9750 UUS ちょうど。9750*512/499.2 = 10000 で検算可能)。
    CHECK(usToUus(10000) == 9750, "10000実us -> 9750UUSのはずが %u", usToUus(10000));

    // 1 UUS ≒ 1.02564 us なので、実usの方がUUS値よりわずかに大きい
    // (Qorvoの*_UUS定数を誤ってそのまま使うと、本APIのUUSとしては
    // 約2.5%長い遅延になる、というR1の指摘そのものを裏から確認する)。
    CHECK(usToUus(400) < 400, "400実us のUUS換算(%u)が400を下回らない", usToUus(400));
}

/* ==================================================================== *
 * 8. docs/archive/REIMPL_PLAN.md R8: sfdTimeoutFromPhy()（SFDタイムアウト自動計算）
 *    の検算。プリアンブル長を変えたときに正しい値へ追随することを確認する。
 * ==================================================================== */
static void scenario8_r8_sfd_timeout_auto()
{
    std::printf("--- 8. R8: uwb::detail::sfdTimeoutFromPhy() 検算 ---\n");
    using uwb::detail::sfdTimeoutFromPhy;

    // 既定PHY (preamble128 / SFD8 / PAC8): 128+1+8-8=129。
    // sfdTimeout==129固定だった旧デフォルトと同じ値になることを確認
    // (デフォルトPHYでの挙動に回帰が無いこと)。
    CHECK(sfdTimeoutFromPhy(0, 128, 8, 8) == 129, "既定PHYの自動計算値が129でない (%u)",
          sfdTimeoutFromPhy(0, 128, 8, 8));

    // R8の核心: preambleLengthをLen256に変えると、257であるべき値に
    // 追随すること（sfdTimeout=129固定だった旧実装はここで129のまま
    // 止まっていた = 受信率が激減する罠だった）。
    CHECK(sfdTimeoutFromPhy(0, 256, 8, 8) == 257, "preamble256での自動計算値が257でない (%u)",
          sfdTimeoutFromPhy(0, 256, 8, 8));

    // 別の組み合わせでも式通りに追随すること (preamble512/SFD16/PAC32)。
    CHECK(sfdTimeoutFromPhy(0, 512, 16, 32) == 497, "preamble512/SFD16/PAC32の自動計算値が497でない (%u)",
          sfdTimeoutFromPhy(0, 512, 16, 32));

    // ユーザが非0を明示指定した場合はそれを優先し、自動計算しないこと
    // （既存挙動の維持）。
    CHECK(sfdTimeoutFromPhy(200, 256, 8, 8) == 200, "非0の明示指定(200)が上書きされた (%u)",
          sfdTimeoutFromPhy(200, 256, 8, 8));
}

/* ==================================================================== *
 * 9. docs/archive/REIMPL_PLAN.md R2: uwb::detail::frameMatchesExpectation()
 *    （受信フレームが「待っていたフレームか」の純関数判定）の検算。
 *    uwb_qm33120_twr.cpp の6箇所の受信ループが、この関数のfalseを
 *    「エラーではなく受信継続」の合図として使う（本体側はハードウェアが
 *    絡むためホストで直接は検証できないが、判定ロジックそのものは
 *    ここで検算できる）。
 * ==================================================================== */
static void scenario9_r2_frame_match()
{
    std::printf("--- 9. R2: uwb::detail::frameMatchesExpectation() 検算 ---\n");
    using uwb::detail::FrameExpectation;
    using uwb::detail::frameMatchesExpectation;
    using uwb::detail::ParsedFrameSummary;

    // requestRange()/requestDSRange() が使う形: sequence/panId/src/dstを
    // すべて厳密照合する。全部一致すればtrue。
    const FrameExpectation strict{/*checkSequence=*/true, 7, 0xDECA, 0x0002, 0x0001};

    {
        const ParsedFrameSummary allMatch{true, true, 7, 0xDECA, 0x0002, 0x0001};
        CHECK(frameMatchesExpectation(allMatch, strict), "全項目一致のフレームがfalseになった");
    }
    {
        // 【R2の核心】シーケンス番号だけ不一致 = 「他人（別リンク）宛て」の
        // 典型例。エラーではなく「待っていたフレームではない」というfalseに
        // なることを確認する（呼び出し側はこれを見てdwt_rxenable()して
        // 受信継続する。中断はしない）。
        const ParsedFrameSummary wrongSeq{true, true, 8, 0xDECA, 0x0002, 0x0001};
        CHECK(!frameMatchesExpectation(wrongSeq, strict), "シーケンス番号不一致がtrueになった");
    }
    {
        // 別リンクの送信元アドレス（5台round-robin構成で最も起こりやすい
        // 不一致パターン）。
        const ParsedFrameSummary wrongSrc{true, true, 7, 0xDECA, 0x0005, 0x0001};
        CHECK(!frameMatchesExpectation(wrongSrc, strict), "送信元アドレス不一致がtrueになった");
    }
    {
        const ParsedFrameSummary wrongDst{true, true, 7, 0xDECA, 0x0002, 0x0003};
        CHECK(!frameMatchesExpectation(wrongDst, strict), "宛先アドレス不一致がtrueになった");
    }
    {
        const ParsedFrameSummary wrongPan{true, true, 7, 0xBEEF, 0x0002, 0x0001};
        CHECK(!frameMatchesExpectation(wrongPan, strict), "PAN ID不一致がtrueになった");
    }
    {
        // ヘッダ解析自体が失敗（frameLenが短すぎる等）。payloadOk側は
        // don't careでもheaderOk=falseなら必ずfalse（短絡評価）。
        const ParsedFrameSummary badHeader{false, true, 7, 0xDECA, 0x0002, 0x0001};
        CHECK(!frameMatchesExpectation(badHeader, strict), "headerOk=falseなのにtrueになった");
    }
    {
        // 関数コード/フレーム長不一致（例: "TWR"応答待ちなのに別の関数コード
        // のフレームが来た）。
        const ParsedFrameSummary badPayload{true, false, 7, 0xDECA, 0x0002, 0x0001};
        CHECK(!frameMatchesExpectation(badPayload, strict), "payloadOk=falseなのにtrueになった");
    }

    // respondRange()/respondDSRange() のPoll待ちが使う形: checkSequence=false
    // かつ src=0(don't care)。「どのTagからのPollでも受理する」の再現。
    const FrameExpectation pollWait{/*checkSequence=*/false, 0, 0xDECA, /*src=*/0, 0x0002};
    {
        const ParsedFrameSummary fromTagA{true, true, 3, 0xDECA, 0x0001, 0x0002};
        const ParsedFrameSummary fromTagB{true, true, 200, 0xDECA, 0x0009, 0x0002};
        CHECK(frameMatchesExpectation(fromTagA, pollWait), "src=0(don't care)でTagAからのPollがfalseになった");
        CHECK(frameMatchesExpectation(fromTagB, pollWait),
              "src=0(don't care)でシーケンス番号違い/別TagからのPollがfalseになった");
    }
    {
        // dstだけは常に照合する（自分宛てでなければ無条件で不一致）。
        const ParsedFrameSummary toOtherAnchor{true, true, 3, 0xDECA, 0x0001, 0x0003};
        CHECK(!frameMatchesExpectation(toOtherAnchor, pollWait), "宛先違いのPollがdon't careですり抜けた");
    }
}


/* ==================================================================== *
 * 10. uwb_cfgstore: 設定のシリアライズ/デシリアライズ
 *
 * 実機が無いので NVS そのものは叩けないが、「NVSに置くバイト列」を作る/
 * 読む部分はホストで完全に検算できる。ここで見るのは
 *   (a) 往復して値が1ビットも変わらないこと
 *   (b) 境界値（件数の下限/上限、座標・遅延の上限、アドレスの端）
 *   (c) 壊れたデータ・未初期化フラッシュを**必ず**弾くこと
 *       （弾けば呼び出し側がコンパイル時の既定値へフォールバックする）
 * ==================================================================== */

namespace {

using uwb::cfg::BlobStatus;

/** 2つの AnchorEntry がビット単位で同じか（float は == で厳密比較する。
 *  シリアライズはビットパターンを保存するので丸めは起きないはず）。 */
bool sameEntry(const AnchorEntry& a, const AnchorEntry& b)
{
    return a.short_addr == b.short_addr && a.enabled == b.enabled && a.pos[0] == b.pos[0] &&
           a.pos[1] == b.pos[1] && a.pos[2] == b.pos[2] && a.antenna_delay_m == b.antenna_delay_m;
}

/** CRC を計算し直して末尾へ書く（バイト列を意図的に改ざんしたあとに使う）。 */
void refreshCrc(uint8_t* blob, size_t len)
{
    const uint32_t crc = uwb::cfg::crc32(blob, len - uwb::cfg::kBlobCrcSize);
    uint8_t* p          = blob + len - uwb::cfg::kBlobCrcSize;
    p[0]                 = static_cast<uint8_t>(crc & 0xFFu);
    p[1]                 = static_cast<uint8_t>((crc >> 8) & 0xFFu);
    p[2]                 = static_cast<uint8_t>((crc >> 16) & 0xFFu);
    p[3]                 = static_cast<uint8_t>((crc >> 24) & 0xFFu);
}

} // namespace

static void scenario10_cfgstore_roundtrip()
{
    std::printf("--- 10. uwb_cfgstore: アンカーテーブルの往復 ---\n");

    // firmware/tag の kAnchors[] と同じ形（実運用でそのまま保存される値）。
    const AnchorEntry src[5] = {
        {0x0002, {0.0f, 0.0f, 2.4f}, 0.0f, true},
        {0x0003, {5.0f, 0.0f, 0.2f}, 0.125f, true},
        {0x0004, {5.0f, 5.0f, 2.4f}, -0.0625f, true},
        {0x0005, {0.0f, 5.0f, 0.2f}, 0.0f, false}, // enabled=false も往復すること
        {0x0006, {2.5f, 2.5f, 2.4f}, 0.1f, true},  // 0.1f は2進で割り切れない値
    };

    uint8_t blob[uwb::cfg::kMaxBlobSize];
    size_t len = 0;
    CHECK(uwb::cfg::serializeAnchorTable(src, 5, blob, sizeof(blob), &len) == BlobStatus::Ok,
          "5件のシリアライズに失敗した");
    CHECK(len == uwb::cfg::anchorTableBlobSize(5), "長さが anchorTableBlobSize(5)=%zu と違う (%zu)",
          uwb::cfg::anchorTableBlobSize(5), len);
    CHECK(len == 12 + 20 * 5 + 4, "バイト列の長さが仕様（ヘッダ12+20*件数+CRC4）と違う: %zu", len);

    AnchorEntry back[kMaxAnchors];
    size_t count = 0;
    CHECK(uwb::cfg::deserializeAnchorTable(blob, len, back, kMaxAnchors, &count) == BlobStatus::Ok,
          "5件のデシリアライズに失敗した");
    CHECK(count == 5, "復元件数が違う: %zu", count);
    for (size_t i = 0; i < 5; ++i) {
        CHECK(sameEntry(src[i], back[i]), "エントリ%zuが往復で変化した", i);
    }

    // 件数の下限（1件）と上限（kMaxAnchors）。
    AnchorEntry many[kMaxAnchors];
    for (size_t i = 0; i < kMaxAnchors; ++i) {
        many[i].short_addr      = static_cast<uint16_t>(0x0010 + i);
        many[i].pos[0]          = static_cast<float>(i) * 1.5f;
        many[i].pos[1]          = -static_cast<float>(i);
        many[i].pos[2]          = 0.25f * static_cast<float>(i);
        many[i].antenna_delay_m = 0.001f * static_cast<float>(i);
        many[i].enabled         = ((i % 2) == 0);
    }
    CHECK(uwb::cfg::serializeAnchorTable(many, 1, blob, sizeof(blob), &len) == BlobStatus::Ok,
          "1件（下限）のシリアライズに失敗した");
    CHECK(uwb::cfg::deserializeAnchorTable(blob, len, back, kMaxAnchors, &count) == BlobStatus::Ok &&
              count == 1 && sameEntry(many[0], back[0]),
          "1件（下限）の往復に失敗した");

    CHECK(uwb::cfg::serializeAnchorTable(many, kMaxAnchors, blob, sizeof(blob), &len) == BlobStatus::Ok,
          "%zu件（上限）のシリアライズに失敗した", kMaxAnchors);
    CHECK(len == uwb::cfg::kMaxBlobSize, "上限件数のときの長さが kMaxBlobSize と違う: %zu", len);
    CHECK(uwb::cfg::deserializeAnchorTable(blob, len, back, kMaxAnchors, &count) == BlobStatus::Ok &&
              count == kMaxAnchors,
          "%zu件（上限）のデシリアライズに失敗した", kMaxAnchors);
    for (size_t i = 0; i < kMaxAnchors; ++i) {
        CHECK(sameEntry(many[i], back[i]), "上限件数のエントリ%zuが往復で変化した", i);
    }

    // 自局アドレス（アンカー側）の往復。0x0000 と 0xFFFE が端。
    const uint16_t addrs[3] = {0x0000, 0x0002, 0xFFFE};
    for (int i = 0; i < 3; ++i) {
        uint8_t abuf[uwb::cfg::anchorAddrBlobSize()];
        size_t alen  = 0;
        uint16_t got = 0xAAAA;
        CHECK(uwb::cfg::serializeAnchorAddr(addrs[i], abuf, sizeof(abuf), &alen) == BlobStatus::Ok,
              "アドレス0x%04Xのシリアライズに失敗した", addrs[i]);
        CHECK(alen == uwb::cfg::anchorAddrBlobSize() && alen == 20,
              "アドレスのバイト列長が仕様（ヘッダ12+本体4+CRC4=20）と違う: %zu", alen);
        CHECK(uwb::cfg::deserializeAnchorAddr(abuf, alen, &got) == BlobStatus::Ok && got == addrs[i],
              "アドレス0x%04Xの往復に失敗した (got=0x%04X)", addrs[i], got);
    }
}

static void scenario11_cfgstore_boundaries()
{
    std::printf("--- 11. uwb_cfgstore: 境界値と不正な入力 ---\n");

    uint8_t blob[uwb::cfg::kMaxBlobSize];
    size_t len = 0;
    AnchorEntry e{0x0002, {0.0f, 0.0f, 2.4f}, 0.0f, true};

    // 件数 0 と 上限+1 は拒否する。
    CHECK(uwb::cfg::serializeAnchorTable(&e, 0, blob, sizeof(blob), &len) == BlobStatus::BadCount,
          "件数0がBadCountにならなかった");
    CHECK(uwb::cfg::serializeAnchorTable(&e, kMaxAnchors + 1, blob, sizeof(blob), &len) ==
              BlobStatus::BadCount,
          "件数が上限超なのにBadCountにならなかった");

    // 出力バッファが1バイト足りない。
    CHECK(uwb::cfg::serializeAnchorTable(&e, 1, blob, uwb::cfg::anchorTableBlobSize(1) - 1, &len) ==
              BlobStatus::TooShort,
          "出力バッファ不足がTooShortにならなかった");

    // nullptr。
    CHECK(uwb::cfg::serializeAnchorTable(nullptr, 1, blob, sizeof(blob), &len) == BlobStatus::NullArg,
          "entries=nullptrがNullArgにならなかった");
    CHECK(uwb::cfg::deserializeAnchorTable(blob, 32, nullptr, kMaxAnchors, nullptr) == BlobStatus::NullArg,
          "out=nullptrがNullArgにならなかった");

    // 座標の上限ちょうどは通り、少し超えると弾く。
    AnchorEntry lim{0x0002, {uwb::cfg::kMaxCoordM, -uwb::cfg::kMaxCoordM, 0.0f}, uwb::cfg::kMaxAntennaDelayM,
                     true};
    CHECK(uwb::cfg::isValidAnchorEntry(lim), "座標・遅延が上限ちょうどなのに弾かれた");
    CHECK(uwb::cfg::serializeAnchorTable(&lim, 1, blob, sizeof(blob), &len) == BlobStatus::Ok,
          "上限ちょうどのエントリを書けなかった");

    AnchorEntry over = lim;
    over.pos[0]       = uwb::cfg::kMaxCoordM * 1.001f;
    CHECK(!uwb::cfg::isValidAnchorEntry(over), "座標が上限超なのに通った");
    CHECK(uwb::cfg::serializeAnchorTable(&over, 1, blob, sizeof(blob), &len) == BlobStatus::BadEntry,
          "座標が上限超なのにBadEntryにならなかった");

    AnchorEntry overDelay = lim;
    overDelay.antenna_delay_m = uwb::cfg::kMaxAntennaDelayM * 1.001f;
    CHECK(uwb::cfg::serializeAnchorTable(&overDelay, 1, blob, sizeof(blob), &len) == BlobStatus::BadEntry,
          "アンテナ遅延が上限超なのにBadEntryにならなかった");

    // NaN / Inf は書かせない（測位ソルバへ渡ると全体が壊れる）。
    AnchorEntry nan = lim;
    nan.pos[2]       = std::nanf("");
    CHECK(!uwb::cfg::isValidAnchorEntry(nan), "NaN座標が通った");
    CHECK(uwb::cfg::serializeAnchorTable(&nan, 1, blob, sizeof(blob), &len) == BlobStatus::BadEntry,
          "NaN座標がBadEntryにならなかった");

    AnchorEntry inf = lim;
    inf.pos[1]       = HUGE_VALF;
    CHECK(uwb::cfg::serializeAnchorTable(&inf, 1, blob, sizeof(blob), &len) == BlobStatus::BadEntry,
          "Inf座標がBadEntryにならなかった");

    // ブロードキャストアドレスは自局にもアンカーにも使えない。
    CHECK(!uwb::cfg::isValidShortAddr(0xFFFF), "0xFFFFが有効アドレス扱いされた");
    CHECK(uwb::cfg::isValidShortAddr(0xFFFE), "0xFFFEが無効アドレス扱いされた");
    AnchorEntry bcast = lim;
    bcast.short_addr   = 0xFFFF;
    CHECK(uwb::cfg::serializeAnchorTable(&bcast, 1, blob, sizeof(blob), &len) == BlobStatus::BadEntry,
          "アンカーの0xFFFFがBadEntryにならなかった");
    uint8_t abuf[uwb::cfg::anchorAddrBlobSize()];
    CHECK(uwb::cfg::serializeAnchorAddr(0xFFFF, abuf, sizeof(abuf), nullptr) == BlobStatus::BadEntry,
          "自局アドレスの0xFFFFがBadEntryにならなかった");

    // 受け側の容量が足りない場合（保存は5件、受けは3件ぶんしか無い）。
    const AnchorEntry five[5] = {
        {0x0002, {0.0f, 0.0f, 2.4f}, 0.0f, true}, {0x0003, {5.0f, 0.0f, 0.2f}, 0.0f, true},
        {0x0004, {5.0f, 5.0f, 2.4f}, 0.0f, true}, {0x0005, {0.0f, 5.0f, 0.2f}, 0.0f, true},
        {0x0006, {2.5f, 2.5f, 2.4f}, 0.0f, true},
    };
    CHECK(uwb::cfg::serializeAnchorTable(five, 5, blob, sizeof(blob), &len) == BlobStatus::Ok,
          "5件のシリアライズに失敗した");
    AnchorEntry small[3];
    size_t count = 0;
    CHECK(uwb::cfg::deserializeAnchorTable(blob, len, small, 3, &count) == BlobStatus::TooShort,
          "受け側の容量不足がTooShortにならなかった");
}

static void scenario12_cfgstore_corruption()
{
    std::printf("--- 12. uwb_cfgstore: 壊れたデータ・未初期化フラッシュ ---\n");

    const AnchorEntry src[4] = {
        {0x0002, {0.0f, 0.0f, 2.4f}, 0.0f, true},
        {0x0003, {5.0f, 0.0f, 0.2f}, 0.0f, true},
        {0x0004, {5.0f, 5.0f, 2.4f}, 0.0f, true},
        {0x0005, {0.0f, 5.0f, 0.2f}, 0.0f, true},
    };
    uint8_t good[uwb::cfg::kMaxBlobSize];
    size_t len = 0;
    CHECK(uwb::cfg::serializeAnchorTable(src, 4, good, sizeof(good), &len) == BlobStatus::Ok,
          "基準となるバイト列を作れなかった");

    AnchorEntry out[kMaxAnchors];
    size_t count = 0;
    uint8_t bad[uwb::cfg::kMaxBlobSize];

    // (1) 未初期化フラッシュ。全0 と 全0xFF のどちらも「設定が無い」と
    //     判定できること（＝呼び出し側が既定値へ倒せること）。
    std::memset(bad, 0x00, len);
    CHECK(uwb::cfg::deserializeAnchorTable(bad, len, out, kMaxAnchors, &count) == BlobStatus::BadMagic,
          "全0のバイト列がBadMagicにならなかった");
    std::memset(bad, 0xFF, len);
    CHECK(uwb::cfg::deserializeAnchorTable(bad, len, out, kMaxAnchors, &count) == BlobStatus::BadMagic,
          "全0xFFのバイト列がBadMagicにならなかった");

    // (2) 短すぎる（書き込み途中で電源が落ちた等）。
    CHECK(uwb::cfg::deserializeAnchorTable(good, 0, out, kMaxAnchors, &count) == BlobStatus::TooShort,
          "長さ0がTooShortにならなかった");
    CHECK(uwb::cfg::deserializeAnchorTable(good, uwb::cfg::kBlobHeaderSize + uwb::cfg::kBlobCrcSize - 1, out,
                                            kMaxAnchors, &count) == BlobStatus::TooShort,
          "ヘッダ+CRC未満がTooShortにならなかった");

    // (3) フォーマット版が違う（将来の版で書かれた設定を読んだ場合）。
    std::memcpy(bad, good, len);
    bad[4] = static_cast<uint8_t>(uwb::cfg::kBlobVersion + 1);
    refreshCrc(bad, len);
    CHECK(uwb::cfg::deserializeAnchorTable(bad, len, out, kMaxAnchors, &count) == BlobStatus::BadVersion,
          "版違いがBadVersionにならなかった");

    // (4) 種別が違う（アドレスのキーにテーブルが入っていた等）。
    CHECK(uwb::cfg::deserializeAnchorAddr(good, len, nullptr) == BlobStatus::NullArg,
          "outAddr=nullptrがNullArgにならなかった");
    uint16_t addr = 0;
    CHECK(uwb::cfg::deserializeAnchorAddr(good, len, &addr) == BlobStatus::BadKind,
          "テーブルのバイト列をアドレスとして読んだのにBadKindにならなかった");

    // (5) CRC不一致（1ビット化け）。**CRCを直さずに**中身だけ書き換える。
    std::memcpy(bad, good, len);
    bad[uwb::cfg::kBlobHeaderSize + 4] ^= 0x01u; // 先頭エントリの pos[0] の最下位バイト
    CHECK(uwb::cfg::deserializeAnchorTable(bad, len, out, kMaxAnchors, &count) == BlobStatus::BadCrc,
          "1ビット化けがBadCrcにならなかった");

    // (6) 件数だけ改ざん（長さと合わなくなる）。CRCも直しておく＝
    //     CRCでは検出できないので、長さの整合で弾く必要がある。
    std::memcpy(bad, good, len);
    bad[8] = 5; // count 4 -> 5
    refreshCrc(bad, len);
    CHECK(uwb::cfg::deserializeAnchorTable(bad, len, out, kMaxAnchors, &count) == BlobStatus::BadLength,
          "件数改ざん（長さ不整合）がBadLengthにならなかった");

    // (7) 件数が上限超。
    std::memcpy(bad, good, len);
    bad[8] = static_cast<uint8_t>(kMaxAnchors + 1);
    bad[9] = 0;
    refreshCrc(bad, len);
    CHECK(uwb::cfg::deserializeAnchorTable(bad, len, out, kMaxAnchors, &count) == BlobStatus::BadCount,
          "件数が上限超なのにBadCountにならなかった");

    // (8) 件数0。
    std::memcpy(bad, good, len);
    bad[8] = 0;
    bad[9] = 0;
    refreshCrc(bad, len);
    CHECK(uwb::cfg::deserializeAnchorTable(bad, len, out, kMaxAnchors, &count) == BlobStatus::BadCount,
          "件数0がBadCountにならなかった");

    // (9) enabled が 0/1 以外（CRCは通るが値としてありえない）。
    std::memcpy(bad, good, len);
    bad[uwb::cfg::kBlobHeaderSize + 2] = 0x7F;
    refreshCrc(bad, len);
    CHECK(uwb::cfg::deserializeAnchorTable(bad, len, out, kMaxAnchors, &count) == BlobStatus::BadEntry,
          "enabledが0/1以外なのにBadEntryにならなかった");

    // (10) 座標にNaNが入っている（CRCは通る）。ソルバへ渡す前に弾くこと。
    std::memcpy(bad, good, len);
    const uint8_t nanBits[4] = {0x00, 0x00, 0xC0, 0x7F}; // quiet NaN (LE)
    std::memcpy(bad + uwb::cfg::kBlobHeaderSize + 4, nanBits, 4);
    refreshCrc(bad, len);
    CHECK(uwb::cfg::deserializeAnchorTable(bad, len, out, kMaxAnchors, &count) == BlobStatus::BadEntry,
          "NaN座標がBadEntryにならなかった");

    // (11) 座標が桁違い（約 1.99e30 m）。CRCは通るが範囲外。
    std::memcpy(bad, good, len);
    const uint8_t hugeBits[4] = {0xCA, 0xF2, 0x49, 0x71}; // 1e30f (LE)
    std::memcpy(bad + uwb::cfg::kBlobHeaderSize + 4, hugeBits, 4);
    refreshCrc(bad, len);
    CHECK(uwb::cfg::deserializeAnchorTable(bad, len, out, kMaxAnchors, &count) == BlobStatus::BadEntry,
          "桁違いの座標がBadEntryにならなかった");

    // (12) アドレスのバイト列に 0xFFFF が入っている（CRCは通る）。
    uint8_t abuf[uwb::cfg::anchorAddrBlobSize()];
    size_t alen = 0;
    CHECK(uwb::cfg::serializeAnchorAddr(0x0003, abuf, sizeof(abuf), &alen) == BlobStatus::Ok,
          "アドレスのバイト列を作れなかった");
    abuf[uwb::cfg::kBlobHeaderSize + 0] = 0xFF;
    abuf[uwb::cfg::kBlobHeaderSize + 1] = 0xFF;
    refreshCrc(abuf, alen);
    CHECK(uwb::cfg::deserializeAnchorAddr(abuf, alen, &addr) == BlobStatus::BadEntry,
          "アドレス0xFFFFがBadEntryにならなかった");

    // (13) CRC-32 そのものの検算（既知ベクトル "123456789" -> 0xCBF43926）。
    const uint8_t vec[9] = {'1', '2', '3', '4', '5', '6', '7', '8', '9'};
    CHECK(uwb::cfg::crc32(vec, sizeof(vec)) == 0xCBF43926u, "CRC-32の既知ベクトルが合わない (0x%08lX)",
          static_cast<unsigned long>(uwb::cfg::crc32(vec, sizeof(vec))));

    // (14) ログ表示に使う名前が必ず返ること（nullptrを返さない）。
    const BlobStatus all[] = {BlobStatus::Ok,        BlobStatus::TooShort,  BlobStatus::BadMagic,
                              BlobStatus::BadVersion, BlobStatus::BadKind,   BlobStatus::BadCount,
                              BlobStatus::BadLength,  BlobStatus::BadCrc,    BlobStatus::BadEntry,
                              BlobStatus::NullArg};
    for (size_t i = 0; i < sizeof(all) / sizeof(all[0]); ++i) {
        CHECK(uwb::cfg::blobStatusName(all[i]) != nullptr, "blobStatusName()がnullptrを返した (i=%zu)", i);
    }
}

/* ==================================================================== *
 * 13. docs/TIMING_PRESETS.md §2 プリセット表の検算（タスクE-1）。
 *     uwb_qm33120_timing.hpp は ESP-IDF/Qorvo SDK 非依存なのでここから
 *     直接includeでき、実物の timingPresetSs()/timingPresetDs() を叩ける。
 * ==================================================================== */
static void scenario13_timing_preset_table()
{
    std::printf("--- 13. docs/TIMING_PRESETS.md §2 プリセット表の検算 ---\n");
    using uwb::TimingProfile;

    // §2.1 RangeConfig(SS-TWR)。
    {
        const uwb::TimingPresetSs p = uwb::timingPresetSs(TimingProfile::PollingBoth);
        CHECK(p.responseTxDelayUus == 3000 && p.responseRxAfterTxDelayUus == 500 && p.rxTimeoutUus == 4500,
              "SS PollingBothが表と違う (tx=%u rx=%u to=%u)", p.responseTxDelayUus, p.responseRxAfterTxDelayUus,
              p.rxTimeoutUus);
    }
    {
        const uwb::TimingPresetSs p = uwb::timingPresetSs(TimingProfile::AnchorIrq);
        CHECK(p.responseTxDelayUus == 878 && p.responseRxAfterTxDelayUus == 400 && p.rxTimeoutUus == 1200,
              "SS AnchorIrqが表と違う (tx=%u rx=%u to=%u)", p.responseTxDelayUus, p.responseRxAfterTxDelayUus,
              p.rxTimeoutUus);
    }
    {
        const uwb::TimingPresetSs p = uwb::timingPresetSs(TimingProfile::BothIrq);
        CHECK(p.responseTxDelayUus == 878 && p.responseRxAfterTxDelayUus == 400 && p.rxTimeoutUus == 1200,
              "SS BothIrqが表と違う (tx=%u rx=%u to=%u)", p.responseTxDelayUus, p.responseRxAfterTxDelayUus,
              p.rxTimeoutUus);
    }

    // §2.2 DSRangeConfig(DS-TWR)。
    {
        // 2026-08-29 DS-TWR原因特定 (docs/HANDOFF.md §0-C(2)):
        // finalTxDelayUus 1800->3000, finalRxAfterResponseTxDelayUus
        // 500->1500 (版1->2)。
        const uwb::TimingPresetDs p = uwb::timingPresetDs(TimingProfile::PollingBoth);
        CHECK(p.responseTxDelayUus == 3000 && p.responseRxAfterTxDelayUus == 1500 && p.finalTxDelayUus == 3000 &&
                  p.finalRxAfterResponseTxDelayUus == 1500 && p.resultRxAfterFinalTxDelayUus == 200 &&
                  p.rxTimeoutUus == 3000,
              "DS PollingBothが表と違う (tx=%u rx=%u ftx=%u frx=%u rrx=%u to=%u)", p.responseTxDelayUus,
              p.responseRxAfterTxDelayUus, p.finalTxDelayUus, p.finalRxAfterResponseTxDelayUus,
              p.resultRxAfterFinalTxDelayUus, p.rxTimeoutUus);
    }
    {
        const uwb::TimingPresetDs p = uwb::timingPresetDs(TimingProfile::AnchorIrq);
        CHECK(p.responseTxDelayUus == 878 && p.responseRxAfterTxDelayUus == 400 && p.finalTxDelayUus == 1365 &&
                  p.finalRxAfterResponseTxDelayUus == 500 && p.resultRxAfterFinalTxDelayUus == 0 &&
                  p.rxTimeoutUus == 1200,
              "DS AnchorIrqが表と違う (tx=%u rx=%u ftx=%u frx=%u rrx=%u to=%u)", p.responseTxDelayUus,
              p.responseRxAfterTxDelayUus, p.finalTxDelayUus, p.finalRxAfterResponseTxDelayUus,
              p.resultRxAfterFinalTxDelayUus, p.rxTimeoutUus);
    }
    {
        const uwb::TimingPresetDs p = uwb::timingPresetDs(TimingProfile::BothIrq);
        CHECK(p.responseTxDelayUus == 878 && p.responseRxAfterTxDelayUus == 400 && p.finalTxDelayUus == 683 &&
                  p.finalRxAfterResponseTxDelayUus == 200 && p.resultRxAfterFinalTxDelayUus == 0 &&
                  p.rxTimeoutUus == 1200,
              "DS BothIrqが表と違う (tx=%u rx=%u ftx=%u frx=%u rrx=%u to=%u)", p.responseTxDelayUus,
              p.responseRxAfterTxDelayUus, p.finalTxDelayUus, p.finalRxAfterResponseTxDelayUus,
              p.resultRxAfterFinalTxDelayUus, p.rxTimeoutUus);
    }

    // その他のヘルパ。
    CHECK(std::strcmp(uwb::timingProfileName(TimingProfile::PollingBoth), "PollingBoth") == 0,
          "timingProfileName(PollingBoth)が違う");
    CHECK(std::strcmp(uwb::timingProfileName(TimingProfile::AnchorIrq), "AnchorIrq") == 0,
          "timingProfileName(AnchorIrq)が違う");
    CHECK(std::strcmp(uwb::timingProfileName(TimingProfile::BothIrq), "BothIrq") == 0,
          "timingProfileName(BothIrq)が違う");
    CHECK(std::strcmp(uwb::timingProfileName(static_cast<TimingProfile>(99)), "?") == 0,
          "timingProfileName(不正値)が\"?\"でない");

    CHECK(!uwb::timingProfileNeedsAnchorIrq(TimingProfile::PollingBoth), "needsAnchorIrq(PollingBoth)がtrue");
    CHECK(uwb::timingProfileNeedsAnchorIrq(TimingProfile::AnchorIrq), "needsAnchorIrq(AnchorIrq)がfalse");
    CHECK(uwb::timingProfileNeedsAnchorIrq(TimingProfile::BothIrq), "needsAnchorIrq(BothIrq)がfalse");
    CHECK(!uwb::timingProfileNeedsTagIrq(TimingProfile::PollingBoth), "needsTagIrq(PollingBoth)がtrue");
    CHECK(!uwb::timingProfileNeedsTagIrq(TimingProfile::AnchorIrq), "needsTagIrq(AnchorIrq)がtrue");
    CHECK(uwb::timingProfileNeedsTagIrq(TimingProfile::BothIrq), "needsTagIrq(BothIrq)がfalse");

    CHECK(uwb::timingProfileValid(0) && uwb::timingProfileValid(1) && uwb::timingProfileValid(2),
          "0..2がtimingProfileValid()でfalseになった");
    CHECK(!uwb::timingProfileValid(3), "3がtimingProfileValid()でtrueになった");
}

/* ==================================================================== *
 * 14. PollingBothがRangeConfig/DSRangeConfigの既定値と一致すること
 *     （タスクE-2）。
 *
 * uwb::RangeConfig / uwb::DSRangeConfig の実体は
 * uwb_qm33120_twr_config.hpp（ESP-IDF/Qorvo SDK非依存、G-1でuwb_qm33120_types.hpp
 * から切り出した）にあるため、ここでは転記した数値との比較ではなく、実物の
 * 構造体をデフォルト構築してそのまま timingPresetSs()/timingPresetDs() と
 * 比較する。
 * ==================================================================== */
static void scenario14_timing_preset_matches_struct_defaults()
{
    std::printf("--- 14. PollingBothがRangeConfig/DSRangeConfigの既定値と一致すること ---\n");

    const uwb::RangeConfig ssDefaults;
    const uwb::TimingPresetSs ssPreset = uwb::timingPresetSs(uwb::TimingProfile::PollingBoth);
    CHECK(ssPreset.responseTxDelayUus == ssDefaults.responseTxDelayUus &&
              ssPreset.responseRxAfterTxDelayUus == ssDefaults.responseRxAfterTxDelayUus &&
              ssPreset.rxTimeoutUus == ssDefaults.rxTimeoutUus,
          "SS PollingBothがRangeConfigの既定値と一致しない");

    const uwb::DSRangeConfig dsDefaults;
    const uwb::TimingPresetDs dsPreset = uwb::timingPresetDs(uwb::TimingProfile::PollingBoth);
    CHECK(dsPreset.responseTxDelayUus == dsDefaults.responseTxDelayUus &&
              dsPreset.responseRxAfterTxDelayUus == dsDefaults.responseRxAfterTxDelayUus &&
              dsPreset.finalTxDelayUus == dsDefaults.finalTxDelayUus &&
              dsPreset.finalRxAfterResponseTxDelayUus == dsDefaults.finalRxAfterResponseTxDelayUus &&
              dsPreset.resultRxAfterFinalTxDelayUus == dsDefaults.resultRxAfterFinalTxDelayUus &&
              dsPreset.rxTimeoutUus == dsDefaults.rxTimeoutUus,
          "DS PollingBothがDSRangeConfigの既定値と一致しない");
}

/* ==================================================================== *
 * 15. docs/TIMING_PRESETS.md §1.2 締切式の検算（タスクE-3）。
 *     各プロファイルについて:
 *       responseRxAfterTxDelayUusの実us < responseTxDelayUusの実us - 179
 *       finalRxAfterResponseTxDelayUusの実us < finalTxDelayUusの実us - 179
 *     （実us換算 = uus * 512 / 499.2）
 * ==================================================================== */
namespace {
double uusToRealUsForDeadlineCheck(uint32_t uus)
{
    return static_cast<double>(uus) * 512.0 / 499.2;
}
} // namespace

static void scenario15_timing_deadline_formula()
{
    std::printf("--- 15. docs/TIMING_PRESETS.md §1.2 締切式の検算 ---\n");
    using uwb::TimingProfile;

    const TimingProfile profiles[] = {TimingProfile::PollingBoth, TimingProfile::AnchorIrq, TimingProfile::BothIrq};
    for (TimingProfile p : profiles) {
        const uwb::TimingPresetSs ss  = uwb::timingPresetSs(p);
        const double ssTxReal          = uusToRealUsForDeadlineCheck(ss.responseTxDelayUus);
        const double ssRxReal          = uusToRealUsForDeadlineCheck(ss.responseRxAfterTxDelayUus);
        CHECK(ssRxReal < (ssTxReal - 179.0),
              "SS %s: responseRxAfterTxDelayUus(実%.1fus)がresponseTxDelayUus-179(実%.1fus)以上",
              uwb::timingProfileName(p), ssRxReal, ssTxReal - 179.0);

        const uwb::TimingPresetDs ds     = uwb::timingPresetDs(p);
        const double dsRespTxReal         = uusToRealUsForDeadlineCheck(ds.responseTxDelayUus);
        const double dsRespRxReal         = uusToRealUsForDeadlineCheck(ds.responseRxAfterTxDelayUus);
        CHECK(dsRespRxReal < (dsRespTxReal - 179.0),
              "DS %s: responseRxAfterTxDelayUus(実%.1fus)がresponseTxDelayUus-179(実%.1fus)以上",
              uwb::timingProfileName(p), dsRespRxReal, dsRespTxReal - 179.0);

        const double dsFinalTxReal = uusToRealUsForDeadlineCheck(ds.finalTxDelayUus);
        const double dsFinalRxReal = uusToRealUsForDeadlineCheck(ds.finalRxAfterResponseTxDelayUus);
        CHECK(dsFinalRxReal < (dsFinalTxReal - 179.0),
              "DS %s: finalRxAfterResponseTxDelayUus(実%.1fus)がfinalTxDelayUus-179(実%.1fus)以上",
              uwb::timingProfileName(p), dsFinalRxReal, dsFinalTxReal - 179.0);
    }
}

/* ==================================================================== *
 * 16. applyTimingProfile()がプリセットに無いフィールドを壊さないこと
 *     （タスクE-4）。
 *
 * uwb::RangeConfig / uwb::DSRangeConfig / uwb::applyTimingProfile() の実体は
 * uwb_qm33120_twr_config.hpp（ESP-IDF/Qorvo SDK非依存）にあるため、
 * ここでは実物の構造体・関数をそのまま呼んで検算する。
 * ==================================================================== */
static void scenario16_apply_timing_profile_preserves_other_fields()
{
    std::printf("--- 16. applyTimingProfile()がプリセット外フィールドを壊さないこと ---\n");

    // --- RangeConfig(SS-TWR) ---
    {
        uwb::RangeConfig cfg;
        cfg.panId                       = 0x1234;
        cfg.initiatorAddress            = 0x5678;
        cfg.responderAddress            = 0x9ABC;
        cfg.hostTimeoutMs               = 42;
        cfg.enableClockOffsetCorrection = false;
        uwb::applyTimingProfile(cfg, uwb::TimingProfile::AnchorIrq);

        CHECK(cfg.panId == 0x1234 && cfg.initiatorAddress == 0x5678 && cfg.responderAddress == 0x9ABC,
              "SS: panId/アドレスが変化した");
        CHECK(cfg.hostTimeoutMs == 42, "SS: hostTimeoutMsが変化した");
        CHECK(cfg.enableClockOffsetCorrection == false, "SS: enableClockOffsetCorrectionが変化した");
        CHECK(cfg.responseTxDelayUus == 878 && cfg.responseRxAfterTxDelayUus == 400 && cfg.rxTimeoutUus == 1200,
              "SS: プリセットが正しく適用されなかった (AnchorIrq)");
    }

    // --- DSRangeConfig(DS-TWR) ---
    {
        uwb::DSRangeConfig cfg;
        cfg.panId             = 0x1111;
        cfg.initiatorAddress  = 0x2222;
        cfg.responderAddress  = 0x3333;
        cfg.hostTimeoutMs     = 99;
        cfg.resultRepeatCount = 7;
        cfg.resultRepeatGapMs = 123;
        uwb::applyTimingProfile(cfg, uwb::TimingProfile::BothIrq);

        CHECK(cfg.panId == 0x1111 && cfg.initiatorAddress == 0x2222 && cfg.responderAddress == 0x3333,
              "DS: panId/アドレスが変化した");
        CHECK(cfg.hostTimeoutMs == 99, "DS: hostTimeoutMsが変化した");
        CHECK(cfg.resultRepeatCount == 7, "DS: resultRepeatCountが変化した");
        CHECK(cfg.resultRepeatGapMs == 123, "DS: resultRepeatGapMsが変化した");
        CHECK(cfg.responseTxDelayUus == 878 && cfg.responseRxAfterTxDelayUus == 400 && cfg.finalTxDelayUus == 683 &&
                  cfg.finalRxAfterResponseTxDelayUus == 200 && cfg.resultRxAfterFinalTxDelayUus == 0 &&
                  cfg.rxTimeoutUus == 1200,
              "DS: プリセットが正しく適用されなかった (BothIrq)");
    }
}

/* ==================================================================== *
 * 17. payloadMatchesEither()/readTimingTag() の検算（タスクE-5）。
 *
 * これらの実体は uwb_qm33120_frame_match.hpp（G-2でuwb_qm33120_internal.hpp
 * から切り出した、ESP-IDF/Qorvo SDK非依存のヘッダ）にあるため、ここでは
 * 実物の関数をそのまま呼んで検算する。
 * ==================================================================== */
static void scenario17_payload_matches_either_and_timing_tag()
{
    std::printf("--- 17. payloadMatchesEither()/readTimingTag() 検算 ---\n");
    using uwb::detail::kShortAddressHeaderLen;
    using uwb::detail::payloadMatchesEither;
    using uwb::detail::readTimingTag;

    // 旧長(3バイトpayload、版情報なし)の "DWP" Poll。
    uint8_t legacy[14] = {0};
    std::memcpy(&legacy[kShortAddressHeaderLen], "DWP", 3);
    CHECK(payloadMatchesEither(legacy, sizeof(legacy), "DWP", 3, /*lenLegacy=*/3, /*lenTagged=*/5),
          "旧長(payload3)のPollが受理されなかった");
    {
        uint8_t v = 0xAA, p = 0xAA;
        CHECK(!readTimingTag(legacy, sizeof(legacy), 3, v, p),
              "旧長フレームがreadTimingTagでtrueになった");
    }

    // 新長(5バイトpayload、版/種別付き)の "DWP" Poll。
    uint8_t tagged[16] = {0};
    std::memcpy(&tagged[kShortAddressHeaderLen], "DWP", 3);
    tagged[kShortAddressHeaderLen + 3] = 7; // version
    tagged[kShortAddressHeaderLen + 4] = 1; // profile = AnchorIrq(1)
    CHECK(payloadMatchesEither(tagged, sizeof(tagged), "DWP", 3, /*lenLegacy=*/3, /*lenTagged=*/5),
          "新長(payload5)のPollが受理されなかった");
    {
        uint8_t v = 0, p = 0;
        CHECK(readTimingTag(tagged, sizeof(tagged), 3, v, p),
              "新長フレームがreadTimingTagでfalseになった");
        CHECK(v == 7 && p == 1, "version/profileの往復が一致しない (v=%u p=%u)", v, p);
    }

    // それ以外の長さ(旧/新のどちらでもない)は拒否する。
    uint8_t wrongLen[15] = {0};
    std::memcpy(&wrongLen[kShortAddressHeaderLen], "DWP", 3);
    CHECK(!payloadMatchesEither(wrongLen, sizeof(wrongLen), "DWP", 3, 3, 5),
          "旧(3)/新(5)どちらでもない長さが受理された");

    // 長さが合っていても関数コード(先頭3バイト)が違えば拒否する。
    uint8_t wrongCode[14] = {0};
    std::memcpy(&wrongCode[kShortAddressHeaderLen], "XXX", 3);
    CHECK(!payloadMatchesEither(wrongCode, sizeof(wrongCode), "DWP", 3, 3, 5),
          "関数コード不一致が受理された");
}

/* ==================================================================== *
 * 18. RangingSample::t_us（タスクF, docs/HANDOFF.md §5）の検算。
 *
 * t_us はハード依存のスケジューラ（uwb_ranging_scheduler.cpp、ホストからは
 * includeできない）が測距開始直前に埋めるフィールドで、ここではホストから
 * 確認できる範囲 — 既定値・コピー/代入での保持・既存パイプラインが
 * t_us=0のままでも壊れないこと — だけを検算する。
 * ==================================================================== */
static void scenario18_ranging_sample_t_us()
{
    std::printf("--- 18. RangingSample::t_us の既定値・コピー・既存経路への影響 ---\n");

    // (a) デフォルト構築ではt_us=0（「未設定」の意味、uwb_ranging_types.hpp）。
    RangingSample defaulted;
    CHECK(defaulted.t_us == 0, "デフォルト構築でt_usが0でない (%lld)", static_cast<long long>(defaulted.t_us));

    // (b) 値渡し/コピーしてもt_usが保たれる（構造体はtrivially copyableで、
    // コピーコンストラクタ・代入演算子ともコンパイラ生成のメンバ単位コピー
    // のはずだが、将来誰かがコピーコンストラクタを手書きして t_us を
    // 書き忘れる、といった劣化を検出できるよう明示的に確認しておく）。
    RangingSample src;
    src.anchor_index = 3;
    src.ok             = true;
    src.distance_m     = 1.234f;
    src.elapsed_ms     = 7;
    src.t_us            = 123456789LL;

    const RangingSample copied = src; // コピーコンストラクタ
    CHECK(copied.t_us == 123456789LL, "コピーコンストラクタでt_usが保たれない (%lld)",
          static_cast<long long>(copied.t_us));
    CHECK(copied.anchor_index == 3 && copied.ok && copied.elapsed_ms == 7,
          "コピーコンストラクタで他フィールドが壊れた（t_us追加の副作用の可能性）");

    RangingSample assigned;
    assigned = src; // 代入演算子（RangingScheduler::runCycle()がsamplesOut[n++]=sample
                     // で使っているのと同じ経路）
    CHECK(assigned.t_us == 123456789LL, "代入演算子でt_usが保たれない (%lld)",
          static_cast<long long>(assigned.t_us));

    // (c) 既存のパイプラインテスト（makeSamples()）はt_usに一切触れないので
    // 0のままソルバへ渡る。ソルバがt_usを無視して壊れないことを、
    // シナリオ1と同じ配置・真値で再確認する。
    static const AnchorEntry entries[4] = {
        {0x0001, {0.0f, 0.0f, 2.4f}, 0.0f, true},
        {0x0002, {5.0f, 0.0f, 0.2f}, 0.0f, true},
        {0x0003, {5.0f, 5.0f, 2.4f}, 0.0f, true},
        {0x0004, {0.0f, 5.0f, 0.2f}, 0.0f, true},
    };
    const float truth[3] = {2.0f, 3.0f, 1.2f};

    AnchorTable table;
    CHECK(table.set(entries, 4), "AnchorTable::set() 失敗");

    RangingSample samples[4];
    makeSamples(entries, 4, truth, samples);
    for (size_t i = 0; i < 4; ++i) {
        CHECK(samples[i].t_us == 0, "makeSamples()はt_usに触れないはず (i=%zu, t_us=%lld)", i,
              static_cast<long long>(samples[i].t_us));
    }

    PositioningPipeline pipeline(table);
    const PositionResult lv2 = pipeline.solve(samples, 4, SolverLevel::Lv2);
    CHECK(lv2.solvable && lv2.ok, "t_us=0のままでもLv2が解けるはず (solvable=%d ok=%d)", lv2.solvable, lv2.ok);
    CHECK(dist3(lv2.p, truth) < 1e-3f, "t_us=0でも位置が真値と一致しない (誤差=%.6f)",
          static_cast<double>(dist3(lv2.p, truth)));
}

/* ==================================================================== *
 * 19. ノイズ+外れ値混入下でLv2の外れ値ゲート（Huber+chi2）が実際に効くこと
 *
 * これまでの全シナリオは無雑音（合成距離そのまま）だった。外れ値棄却
 * （シナリオ2）はノイズ0で+3.0mバイアスを弾く例しか無く、Lv2の
 * chi2ゲート（uwb_nls.c の solve_gated()）がノイズを乗せた残差分布の
 * 中で「実際に効いている」ことを一度も確認していなかった
 * （ノイズ無しだと、外れ値以外の残差は数値誤差レベルまで0に落ちるので、
 * ゲートの閾値判定そのものは素通りしているだけでも見分けが付かない）。
 *
 * ここでは tests/host/survey/test_survey.c と同じ手法（自前xorshift32 +
 * Box-Muller、固定シード）でアンカーsigma0の既定値(0.1m, uwb_model.c)に
 * 対して意味のある5cmのガウスノイズを全リンクに乗せたうえで、1本に
 * chi2ゲートの閾値（既定 |残差| > 4*sigma = 0.4m）を大きく超える+3.0mの
 * バイアスを混ぜる（シナリオ2で無雑音のとき確実に弾けることを確認済みの
 * 大きさと配置）。固定シードで200試行し、「ほぼ毎回、正しいアンカーだけが
 * excludedに入り、位置は真値近くに留まる」ことを見る。ゲートが効いて
 * いなければ excluded=0 のまま座標が大きくずれる試行が多発するはず。
 * ==================================================================== */
static void scenario19_noise_and_outlier_gate()
{
    std::printf("--- 19. ノイズ(5cm)+外れ値(+3.0m)混入下でLv2ゲートが効くこと ---\n");

    // シナリオ2と同じ5台配置・同じ外れ値アンカー（無雑音での正解が
    // 既に確認済みの組み合わせに、ノイズだけを足す）。
    static const AnchorEntry entries[5] = {
        {0x0001, {0.0f, 0.0f, 2.4f}, 0.0f, true}, {0x0002, {5.0f, 0.0f, 0.2f}, 0.0f, true},
        {0x0003, {5.0f, 5.0f, 2.4f}, 0.0f, true}, {0x0004, {0.0f, 5.0f, 0.2f}, 0.0f, true},
        {0x0005, {2.5f, 2.5f, 2.4f}, 0.0f, true},
    };
    const float truth[3] = {2.0f, 3.0f, 1.2f};
    const size_t outlierIdx    = 2;
    const float outlierBiasM   = 3.0f;
    const double noiseSigmaM   = 0.05; // 5cm。アンカーsigma0既定0.1mの半分。

    AnchorTable table;
    CHECK(table.set(entries, 5), "AnchorTable::set() 失敗");
    PositioningPipeline pipeline(table);

    Rng32 rng;
    rngSeed(rng, 20260823u); // 固定シード（このファイル内で再現性を持たせる）
    const int trials = 200;
    int nFail = 0, nCorrectExcluded = 0, nWrongExcluded = 0, nExcludedTrials = 0;
    double sumErrWhenExcluded = 0.0;
    float  worstErrWhenExcluded = 0.0f;

    for (int t = 0; t < trials; ++t) {
        RangingSample samples[5];
        makeSamples(entries, 5, truth, samples);
        samples[outlierIdx].distance_m += outlierBiasM;
        for (size_t i = 0; i < 5; ++i) {
            samples[i].distance_m = static_cast<float>(
                static_cast<double>(samples[i].distance_m) + noiseSigmaM * rngNormal(rng));
        }

        const PositionResult lv2 = pipeline.solve(samples, 5, SolverLevel::Lv2);
        if (!(lv2.solvable && lv2.ok)) {
            ++nFail;
            continue;
        }

        const bool excludedOutlier = (lv2.excluded & (1UL << outlierIdx)) != 0;
        if (excludedOutlier) {
            ++nCorrectExcluded;
            ++nExcludedTrials;
            const float e = dist3(lv2.p, truth);
            sumErrWhenExcluded += static_cast<double>(e);
            if (e > worstErrWhenExcluded) worstErrWhenExcluded = e;
        } else if (lv2.excluded != 0) {
            ++nWrongExcluded; // 外れ値ではない無関係なリンクを落とした
        }
    }

    std::printf("    5cmノイズ+外れ値(添字%zu,+%.1fm) x%d回: 正しく棄却 %d / 無関係を誤棄却 %d / "
                "解けず %d / 棄却時の座標誤差 平均 %.4f m 最大 %.4f m\n",
                outlierIdx, static_cast<double>(outlierBiasM), trials, nCorrectExcluded, nWrongExcluded,
                nFail, nExcludedTrials ? sumErrWhenExcluded / nExcludedTrials : 0.0,
                static_cast<double>(worstErrWhenExcluded));

    CHECK(nFail == 0, "ノイズ+外れ値混入で %d/%d 回解けなかった", nFail, trials);
    // ゲートが実際に効いていることの核心のCHECK。
    //
    // 実測（このシード・この配置での固定値）: 200回中184回（92%）で正しく
    // 棄却できる。redundancy=2（5測距−自由度3）と低めなので、Huberで
    // ロバスト化した後の残差がノイズの乗り方次第でchi2ゲートの閾値
    // (4*sigma=0.4m)をわずかに下回る試行が数%残る（tests/host/survey の
    // scenario9(A-2)で文書化されているマスキングと同種の限界で、実装の
    // バグではない）。閾値は実測(184)に十分な余裕を持たせつつ、
    // 「ノイズを入れてもゲートがほぼ機能している」ことを担保する85%
    // （170/200）に置く。
    CHECK(nCorrectExcluded >= (trials * 85) / 100,
          "外れ値を正しく棄却できたのが %d/%d 回しかない（ノイズ下でLv2ゲートが効いていない疑い）",
          nCorrectExcluded, trials);
    CHECK(nWrongExcluded == 0, "無関係なリンクを %d 回誤って棄却した", nWrongExcluded);
    // 実測の最大 0.2263m に対して余裕を持たせた 0.35m（無制限の暴走は防ぐ）。
    CHECK(worstErrWhenExcluded < 0.35f, "棄却後の座標誤差の最大値が大きすぎる: %.4f m",
          static_cast<double>(worstErrWhenExcluded));
}

/* ==================================================================== *
 * 20. 欠測 + 外れ値棄却の組み合わせ: excluded がアンカーテーブル添字を
 *     指すこと（fillResult() の添字変換のバグを踏みやすい組み合わせ）
 *
 * シナリオ2（外れ値棄却）は欠測なしの5台、シナリオ3/4（欠測あり）は
 * 外れ値バイアス無しだった。この2つを一度も同時に検証していなかった。
 *
 * PositioningPipeline::buildMeasurements() は samples を先頭から見て
 * ok==true のものだけを measBuf_ に詰め、usedAnchorIndex[] に「measBuf_の
 * 添字 -> アンカーテーブルの添字」の対応を残す。fillResult() はソルバが
 * 返す uwb_fix.excluded（measBuf_ の添字基準のビット）をこの対応で
 * アンカーテーブル添字基準へ変換する（uwb_ranging_pipeline.cpp 参照）。
 * 欠測が「間」にあると measBuf_ の添字とアンカーテーブル添字がずれる
 * （このシナリオでは添字1のアンカーが欠けるので、以降のアンカーは
 * measBuf_上で必ず1つ若い位置に詰まる）ので、対応表を使わず measBuf_の
 * 添字をそのままアンカー添字として扱う実装ミスがあれば、ここで
 * excluded のビットが1つずれて検出できる。
 *
 * chi2ゲート（solve_gated, uwb_nls.c）は set->n > nf+1（3D なら > 3+1=4）
 * のときしか働かないため、有効測距がちょうど4件（5台中1台欠測の最小構成）
 * だとゲート自体が作動しない。ゲートを実際に働かせるため、ここでは
 * 6台中1台欠測で有効5件（5 > 4）にしてある。
 * ==================================================================== */
static void scenario20_missing_plus_outlier_excluded_index()
{
    std::printf("--- 20. 欠測+外れ値棄却: excludedがアンカーテーブル添字を指すこと ---\n");

    // 添字{0,2,3,4}にシナリオ1と同じ非同一平面4台（無雑音で誤差<1e-3m実証済み）
    // を割り当て、添字1と5は「欠測にする1台」「外れ値にする1台」という
    // 役回り専用のおまけアンカーにする。こうすると、欠測(添字1)と外れ値棄却
    // (添字5)を両方取り除いたあとに残る集合が、たまたま同一直線/悪条件に
    // ならず、座標誤差のチェックを添字変換以外の要因（幾何の悪条件）で
    // 曇らせない。
    static const AnchorEntry entries[6] = {
        {0x0001, {0.0f, 0.0f, 2.4f}, 0.0f, true},  // シナリオ1と同じ4台(1/4)
        {0x0002, {2.5f, 2.5f, 1.3f}, 0.0f, true},  // おまけ: これを欠測にする
        {0x0003, {5.0f, 0.0f, 0.2f}, 0.0f, true},  // シナリオ1と同じ4台(2/4)
        {0x0004, {5.0f, 5.0f, 2.4f}, 0.0f, true},  // シナリオ1と同じ4台(3/4)
        {0x0005, {0.0f, 5.0f, 0.2f}, 0.0f, true},  // シナリオ1と同じ4台(4/4)
        {0x0006, {2.5f, 2.5f, 2.4f}, 0.0f, true},  // おまけ: これに外れ値バイアス
    };
    const float truth[3] = {2.0f, 3.0f, 1.2f};

    AnchorTable table;
    CHECK(table.set(entries, 6), "AnchorTable::set() 失敗");

    RangingSample samples[6];
    makeSamples(entries, 6, truth, samples);

    // アンカー添字1（0x0002）が欠測。有効なのは添字 {0,2,3,4,5} の5件で、
    // measBuf_ にはこの順に詰まる（位置0..4）。つまり添字2以降は
    // measBuf_上で必ず「添字−1」の位置にずれる。
    samples[1].ok = false;

    // アンカー添字5（0x0006。measBuf_上の位置は4）に大きな外れ値バイアス。
    // 添字(5)と詰めた後の位置(4)が異なる状態を作るのが狙い。
    const size_t outlierAnchorIdx = 5;
    samples[outlierAnchorIdx].distance_m += 3.0f;

    PositioningPipeline pipeline(table);
    const PositionResult lv2 = pipeline.solve(samples, 6, SolverLevel::Lv2);

    CHECK(lv2.nTotal == 5, "有効測距数の数え方がおかしい (nTotal=%d, 期待5)", lv2.nTotal);
    CHECK(lv2.solvable, "有効測距5件あるのに solvable=0 になった");
    CHECK(lv2.ok, "欠測+外れ値混入で解が維持されなかった (ok=%d, 残差RMS=%.4f)", lv2.ok,
          static_cast<double>(lv2.residualRms));

    const unsigned long expectedBit = (1UL << outlierAnchorIdx);
    CHECK(lv2.excluded == expectedBit,
          "excludedがアンカー添字%zu(期待0x%lx)を指していない (excluded=0x%lx)。"
          "欠測でずれたmeasBuf_内の位置がそのまま出ている疑い（fillResult()の添字変換バグ）",
          outlierAnchorIdx, expectedBit, lv2.excluded);
    // 欠測アンカー自身（添字1）のビットが立っていないこと
    // （欠測とexcludedが混同されていないか）。
    CHECK((lv2.excluded & (1UL << 1)) == 0,
          "欠測アンカー(添字1)のビットがexcludedに混入している (excluded=0x%lx)", lv2.excluded);

    const float err = dist3(lv2.p, truth);
    std::printf("    欠測(添字1)+外れ値(添字5,+3.0m): excluded=0x%lx / 座標誤差=%.4f m / nUsed=%d\n",
                lv2.excluded, static_cast<double>(err), lv2.nUsed);
    CHECK(err < 0.1f, "欠測+外れ値棄却後の座標誤差が大きすぎる (%.4f m)", static_cast<double>(err));
}

/* ==================================================================== *
 * 21. モード自動判定: 有効アンカー台数・配置による切り替え
 *     （uwb_ranging_mode.hpp の decidePositioningMode() を
 *      AnchorTable::evaluateMode() 経由で検証する）
 * ==================================================================== */
static void scenario21_mode_auto_by_count()
{
    std::printf("--- 21. モード自動判定: 有効アンカー台数・配置による切り替え ---\n");

    // 2台: RANGING_ONLY（測位しない）。
    {
        static const AnchorEntry e2[2] = {
            {0x0001, {0.0f, 0.0f, 2.4f}, 0.0f, true},
            {0x0002, {5.0f, 0.0f, 0.2f}, 0.0f, true},
        };
        AnchorTable table;
        CHECK(table.set(e2, 2), "2台のset()に失敗");
        const ModeDecision d = table.evaluateMode();
        CHECK(d.mode == PositioningMode::RangingOnly, "2台なのにRANGING_ONLYにならなかった (mode=%d)",
              static_cast<int>(d.mode));
        CHECK(d.reason == ModeReason::TooFewAnchors, "理由がTooFewAnchorsでない (reason=%d)",
              static_cast<int>(d.reason));
        CHECK(d.enabledCount == 2, "enabledCountが違う: %zu", d.enabledCount);
    }

    // 3台: 2D（3点は必ず同一平面なので3D測位不可）。
    {
        static const AnchorEntry e3[3] = {
            {0x0001, {0.0f, 0.0f, 2.4f}, 0.0f, true},
            {0x0002, {5.0f, 0.0f, 0.2f}, 0.0f, true},
            {0x0003, {5.0f, 5.0f, 2.4f}, 0.0f, true},
        };
        AnchorTable table;
        CHECK(table.set(e3, 3), "3台のset()に失敗");
        const ModeDecision d = table.evaluateMode();
        CHECK(d.mode == PositioningMode::Mode2D, "3台なのに2Dにならなかった (mode=%d)", static_cast<int>(d.mode));
        CHECK(d.reason == ModeReason::ThreeAnchors, "理由がThreeAnchorsでない (reason=%d)",
              static_cast<int>(d.reason));
    }

    // 4台・同一平面（天井配置）: 2D（フォールバック理由）。
    {
        static const AnchorEntry e4c[4] = {
            {0x0001, {0.2f, 0.2f, 2.4f}, 0.0f, true}, {0x0002, {7.8f, 0.2f, 2.4f}, 0.0f, true},
            {0x0003, {7.8f, 5.8f, 2.4f}, 0.0f, true}, {0x0004, {0.2f, 5.8f, 2.4f}, 0.0f, true},
        };
        AnchorTable table;
        CHECK(table.set(e4c, 4), "4台(同一平面)のset()に失敗");
        const ModeDecision d = table.evaluateMode();
        CHECK(d.mode == PositioningMode::Mode2D, "4台・同一平面なのに2Dにならなかった (mode=%d)",
              static_cast<int>(d.mode));
        CHECK(d.reason == ModeReason::CoplanarFallback, "理由がCoplanarFallbackでない (reason=%d)",
              static_cast<int>(d.reason));
        CHECK(d.coplanar, "coplanarフラグが立っていない");
    }

    // 4台・立体配置（シナリオ1と同じ配置）: 3D。
    {
        static const AnchorEntry e4v[4] = {
            {0x0001, {0.0f, 0.0f, 2.4f}, 0.0f, true}, {0x0002, {5.0f, 0.0f, 0.2f}, 0.0f, true},
            {0x0003, {5.0f, 5.0f, 2.4f}, 0.0f, true}, {0x0004, {0.0f, 5.0f, 0.2f}, 0.0f, true},
        };
        AnchorTable table;
        CHECK(table.set(e4v, 4), "4台(立体)のset()に失敗");
        const ModeDecision d = table.evaluateMode();
        CHECK(d.mode == PositioningMode::Mode3D, "4台・立体配置なのに3Dにならなかった (mode=%d)",
              static_cast<int>(d.mode));
        CHECK(d.reason == ModeReason::Volumetric, "理由がVolumetricでない (reason=%d)",
              static_cast<int>(d.reason));
        CHECK(!d.coplanar, "立体配置なのにcoplanar=1になった");
    }

    // 5台・立体配置（kAnchors[]と同じ配置）: 3D。
    {
        static const AnchorEntry e5[5] = {
            {0x0002, {0.0f, 0.0f, 2.4f}, 0.0f, true}, {0x0003, {5.0f, 0.0f, 0.2f}, 0.0f, true},
            {0x0004, {5.0f, 5.0f, 2.4f}, 0.0f, true}, {0x0005, {0.0f, 5.0f, 0.2f}, 0.0f, true},
            {0x0006, {2.5f, 2.5f, 2.4f}, 0.0f, true},
        };
        AnchorTable table;
        CHECK(table.set(e5, 5), "5台のset()に失敗");
        const ModeDecision d = table.evaluateMode();
        CHECK(d.mode == PositioningMode::Mode3D, "5台・立体配置なのに3Dにならなかった (mode=%d)",
              static_cast<int>(d.mode));
        CHECK(d.enabledCount == 5, "enabledCountが違う: %zu", d.enabledCount);
    }

    // disable混在: enabledCount()がdisableを数えないこと（テーブル台数4だが有効2台）。
    {
        AnchorEntry e[4] = {
            {0x0001, {0.0f, 0.0f, 2.4f}, 0.0f, true},  {0x0002, {5.0f, 0.0f, 0.2f}, 0.0f, false},
            {0x0003, {5.0f, 5.0f, 2.4f}, 0.0f, true}, {0x0004, {0.0f, 5.0f, 0.2f}, 0.0f, false},
        };
        AnchorTable table;
        CHECK(table.set(e, 4), "disable混在4台のset()に失敗");
        CHECK(table.enabledCount() == 2, "enabledCount()がdisableを数えている: %zu", table.enabledCount());
        const ModeDecision d = table.evaluateMode();
        CHECK(d.mode == PositioningMode::RangingOnly,
              "有効2台(4台登録中disable2台)なのにRANGING_ONLYにならなかった (mode=%d)",
              static_cast<int>(d.mode));
    }
}

/* ==================================================================== *
 * 22. モード手動オーバーライド
 * ==================================================================== */
static void scenario22_mode_manual_override()
{
    std::printf("--- 22. モード手動オーバーライド ---\n");

    // 2台しかなくても強制2Dにすれば2Dになる（判定自体はoverride優先。
    // ソルバは別途minValid2d=3未満で測位不能になるだけ）。
    {
        static const AnchorEntry e2[2] = {
            {0x0001, {0.0f, 0.0f, 2.4f}, 0.0f, true},
            {0x0002, {5.0f, 0.0f, 0.2f}, 0.0f, true},
        };
        AnchorTable table;
        CHECK(table.set(e2, 2), "set()に失敗");
        table.setModeOverride(ModeOverride::Force2D);
        table.setZFixedM(1.2f);
        const ModeDecision d = table.evaluateMode();
        CHECK(d.mode == PositioningMode::Mode2D, "強制2Dなのに2Dにならなかった (mode=%d)",
              static_cast<int>(d.mode));
        CHECK(d.reason == ModeReason::ForcedTwoD, "理由がForcedTwoDでない (reason=%d)", static_cast<int>(d.reason));
        CHECK(table.isDimension2D(), "AnchorTableのdimが2に反映されていない");
    }

    // 4台・非同一平面でも強制2Dが優先される。
    {
        static const AnchorEntry e4v[4] = {
            {0x0001, {0.0f, 0.0f, 2.4f}, 0.0f, true}, {0x0002, {5.0f, 0.0f, 0.2f}, 0.0f, true},
            {0x0003, {5.0f, 5.0f, 2.4f}, 0.0f, true}, {0x0004, {0.0f, 5.0f, 0.2f}, 0.0f, true},
        };
        AnchorTable table;
        CHECK(table.set(e4v, 4), "set()に失敗");
        table.setModeOverride(ModeOverride::Force2D);
        const ModeDecision d = table.evaluateMode();
        CHECK(d.mode == PositioningMode::Mode2D, "非同一平面でも強制2Dが効かなかった (mode=%d)",
              static_cast<int>(d.mode));
    }

    // 4台・同一平面を強制3Dにすると、警告フラグが立つ。
    {
        static const AnchorEntry e4c[4] = {
            {0x0001, {0.2f, 0.2f, 2.4f}, 0.0f, true}, {0x0002, {7.8f, 0.2f, 2.4f}, 0.0f, true},
            {0x0003, {7.8f, 5.8f, 2.4f}, 0.0f, true}, {0x0004, {0.2f, 5.8f, 2.4f}, 0.0f, true},
        };
        AnchorTable table;
        CHECK(table.set(e4c, 4), "set()に失敗");
        table.setModeOverride(ModeOverride::Force3D);
        const ModeDecision d = table.evaluateMode();
        CHECK(d.mode == PositioningMode::Mode3D, "強制3Dなのに3Dにならなかった (mode=%d)",
              static_cast<int>(d.mode));
        CHECK(d.reason == ModeReason::ForcedThreeD, "理由がForcedThreeDでない (reason=%d)",
              static_cast<int>(d.reason));
        CHECK(d.forcedCoplanarWarning, "同一平面配置での強制3Dなのに警告フラグが立たなかった");
        CHECK(!table.isDimension2D(), "強制3DなのにAnchorTableのdimが2のまま");
    }

    // 立体配置での強制3Dは警告なし。
    {
        static const AnchorEntry e4v[4] = {
            {0x0001, {0.0f, 0.0f, 2.4f}, 0.0f, true}, {0x0002, {5.0f, 0.0f, 0.2f}, 0.0f, true},
            {0x0003, {5.0f, 5.0f, 2.4f}, 0.0f, true}, {0x0004, {0.0f, 5.0f, 0.2f}, 0.0f, true},
        };
        AnchorTable table;
        CHECK(table.set(e4v, 4), "set()に失敗");
        table.setModeOverride(ModeOverride::Force3D);
        const ModeDecision d = table.evaluateMode();
        CHECK(!d.forcedCoplanarWarning, "立体配置での強制3Dなのに警告フラグが立った");
    }

    // autoに戻すと通常判定に戻る。
    {
        static const AnchorEntry e3[3] = {
            {0x0001, {0.0f, 0.0f, 2.4f}, 0.0f, true},
            {0x0002, {5.0f, 0.0f, 0.2f}, 0.0f, true},
            {0x0003, {5.0f, 5.0f, 2.4f}, 0.0f, true},
        };
        AnchorTable table;
        CHECK(table.set(e3, 3), "set()に失敗");
        table.setModeOverride(ModeOverride::Force3D);
        (void)table.evaluateMode();
        table.setModeOverride(ModeOverride::Auto);
        const ModeDecision d = table.evaluateMode();
        CHECK(d.mode == PositioningMode::Mode2D && d.reason == ModeReason::ThreeAnchors,
              "autoに戻したのに3台の判定(2D/ThreeAnchors)に戻らなかった");
    }
}

/* ==================================================================== *
 * 23. 2D測位の z_fixed が fix の z に反映されること
 * ==================================================================== */
static void scenario23_mode_zfixed_reflected_in_fix()
{
    std::printf("--- 23. 2D測位の z_fixed がfixのzに反映される ---\n");

    static const AnchorEntry entries[3] = {
        {0x0001, {0.0f, 0.0f, 2.4f}, 0.0f, true},
        {0x0002, {5.0f, 0.0f, 0.2f}, 0.0f, true},
        {0x0003, {5.0f, 5.0f, 2.4f}, 0.0f, true},
    };
    const float zFixed    = 1.2f;
    const float truth[3] = {2.0f, 3.0f, zFixed};

    AnchorTable table;
    CHECK(table.set(entries, 3), "set()に失敗");
    table.setZFixedM(zFixed);
    const ModeDecision d = table.evaluateMode();
    CHECK(d.mode == PositioningMode::Mode2D, "3台なのに2Dにならなかった");
    CHECK(table.isDimension2D(), "dimが2に反映されていない");

    RangingSample samples[3];
    makeSamples(entries, 3, truth, samples);
    PositioningPipeline pipeline(table);
    const PositionResult lv2 = pipeline.solve(samples, 3, SolverLevel::Lv2);
    CHECK(lv2.solvable && lv2.ok, "2D測位が解けなかった (solvable=%d ok=%d)", lv2.solvable, lv2.ok);
    CHECK(std::fabs(lv2.p[2] - zFixed) < 1e-4f, "fixのzがz_fixedと一致しない (z=%.6f 期待=%.3f)",
          static_cast<double>(lv2.p[2]), static_cast<double>(zFixed));
    CHECK(dist3(lv2.p, truth) < 1e-3f, "2D測位の位置が真値と一致しない (誤差=%.6f)",
          static_cast<double>(dist3(lv2.p, truth)));

    // z_fixedを変えて再評価すると、次の解にすぐ反映される
    // （NVS保存とは独立に実行時に効くことの確認）。
    const float zFixed2   = -0.5f;
    table.setZFixedM(zFixed2);
    const ModeDecision d2 = table.evaluateMode();
    CHECK(d2.mode == PositioningMode::Mode2D, "再評価後も2Dのはず");
    const float truth2[3] = {2.0f, 3.0f, zFixed2};
    RangingSample samples2[3];
    makeSamples(entries, 3, truth2, samples2);
    const PositionResult lv2b = pipeline.solve(samples2, 3, SolverLevel::Lv2);
    CHECK(lv2b.solvable && lv2b.ok, "z_fixed変更後の2D測位が解けなかった");
    CHECK(std::fabs(lv2b.p[2] - zFixed2) < 1e-4f, "z_fixed変更後のfixのzが新しい値に一致しない (z=%.6f 期待=%.3f)",
          static_cast<double>(lv2b.p[2]), static_cast<double>(zFixed2));
}

/* ==================================================================== *
 * 24. uwb_cfgstore: 測位モード設定(override/z_fixed)の往復・境界値・新旧互換
 * ==================================================================== */
static void scenario24_cfgstore_positioning_mode()
{
    std::printf("--- 24. uwb_cfgstore: 測位モード設定(override/z_fixed)の往復 ---\n");

    // 正常系: override各値 × z_fixed(0/正/負/境界)の往復（IEEE754ビットパターンの
    // 完全一致を期待。putFloat/getFloatは丸めを起こさない、シナリオ10と同じ前提）。
    const uint8_t overrides[3] = {uwb::cfg::kModeOverrideAuto, uwb::cfg::kModeOverrideForce2D,
                                   uwb::cfg::kModeOverrideForce3D};
    const float zFixeds[5] = {0.0f, 1.2f, -1.2f, uwb::cfg::kMaxZFixedM, -uwb::cfg::kMaxZFixedM};
    for (uint8_t ov : overrides) {
        for (float z : zFixeds) {
            uint8_t blob[uwb::cfg::positioningModeBlobSize()];
            size_t len = 0;
            CHECK(uwb::cfg::serializePositioningMode(ov, z, blob, sizeof(blob), &len) == BlobStatus::Ok,
                  "override=%u z=%.3f のシリアライズに失敗した", static_cast<unsigned>(ov), static_cast<double>(z));
            CHECK(len == uwb::cfg::positioningModeBlobSize(), "長さがpositioningModeBlobSize()と違う: %zu", len);

            uint8_t gotOv = 0xFF;
            float gotZ     = 12345.0f;
            CHECK(uwb::cfg::deserializePositioningMode(blob, len, &gotOv, &gotZ) == BlobStatus::Ok,
                  "override=%u z=%.3f のデシリアライズに失敗した", static_cast<unsigned>(ov), static_cast<double>(z));
            CHECK(gotOv == ov, "overrideが往復で変化した (got=%u expect=%u)", static_cast<unsigned>(gotOv),
                  static_cast<unsigned>(ov));
            CHECK(gotZ == z, "z_fixedが往復で変化した (got=%.6f expect=%.6f)", static_cast<double>(gotZ),
                  static_cast<double>(z));
        }
    }

    // 境界値・不正値。
    uint8_t blob[uwb::cfg::positioningModeBlobSize()];
    size_t len = 0;
    CHECK(uwb::cfg::isValidModeOverrideCode(uwb::cfg::kModeOverrideForce3D), "Force3Dコードが不正扱いされた");
    CHECK(!uwb::cfg::isValidModeOverrideCode(3), "未知のoverrideコード(3)が有効扱いされた");
    CHECK(uwb::cfg::serializePositioningMode(3, 0.0f, blob, sizeof(blob), &len) == BlobStatus::BadEntry,
          "未知のoverrideコードがBadEntryにならなかった");
    CHECK(uwb::cfg::serializePositioningMode(uwb::cfg::kModeOverrideAuto, uwb::cfg::kMaxZFixedM * 1.001f, blob,
                                              sizeof(blob), &len) == BlobStatus::BadEntry,
          "z_fixedが上限超なのにBadEntryにならなかった");
    CHECK(uwb::cfg::serializePositioningMode(uwb::cfg::kModeOverrideAuto, std::nanf(""), blob, sizeof(blob), &len) ==
              BlobStatus::BadEntry,
          "NaNのz_fixedがBadEntryにならなかった");

    // 出力バッファ不足。
    CHECK(uwb::cfg::serializePositioningMode(uwb::cfg::kModeOverrideAuto, 0.0f, blob,
                                              uwb::cfg::positioningModeBlobSize() - 1, &len) == BlobStatus::TooShort,
          "出力バッファ不足がTooShortにならなかった");

    // nullptr。
    CHECK(uwb::cfg::serializePositioningMode(uwb::cfg::kModeOverrideAuto, 0.0f, nullptr, sizeof(blob), &len) ==
              BlobStatus::NullArg,
          "out=nullptrがNullArgにならなかった");
    uint8_t okBlob[uwb::cfg::positioningModeBlobSize()];
    CHECK(uwb::cfg::serializePositioningMode(uwb::cfg::kModeOverrideAuto, 0.0f, okBlob, sizeof(okBlob), &len) ==
              BlobStatus::Ok,
          "基準となるバイト列を作れなかった");
    uint8_t gotOv = 0;
    float gotZ     = 0.0f;
    CHECK(uwb::cfg::deserializePositioningMode(okBlob, len, nullptr, &gotZ) == BlobStatus::NullArg,
          "outOverrideCode=nullptrがNullArgにならなかった");
    CHECK(uwb::cfg::deserializePositioningMode(okBlob, len, &gotOv, nullptr) == BlobStatus::NullArg,
          "outZFixedM=nullptrがNullArgにならなかった");

    // 【新旧互換】この機能追加前のNVS（"pos_mode"キー自体が存在しない）からの
    // アップグレードでは、ConfigStore::loadPositioningMode() が nvs_get_blob() の
    // ESP_ERR_NVS_NOT_FOUND を見て既定値（Auto/Kconfig値）へ倒す（ESP-IDF依存の
    // ためホストでは検証できない）。ホストで検証できるのはその下の層
    // （バイト列の検査）までなので、未初期化フラッシュ相当のバイト列
    // （全0/全0xFF）や他種別(AnchorTable)のバイト列を渡しても、既定値への
    // フォールバックを促す非Okが返ることを確認する（シナリオ12の
    // AnchorTable版corruptionテストと同じ方針）。
    uint8_t uninit[uwb::cfg::positioningModeBlobSize()];
    std::memset(uninit, 0x00, sizeof(uninit));
    CHECK(uwb::cfg::deserializePositioningMode(uninit, sizeof(uninit), &gotOv, &gotZ) == BlobStatus::BadMagic,
          "全0（未初期化フラッシュ相当）がBadMagicにならなかった");
    std::memset(uninit, 0xFF, sizeof(uninit));
    CHECK(uwb::cfg::deserializePositioningMode(uninit, sizeof(uninit), &gotOv, &gotZ) == BlobStatus::BadMagic,
          "全0xFFがBadMagicにならなかった");

    // 既存のAnchorTableブロブ（この機能追加前から形式を一切変えていない。
    // シナリオ10参照）を誤って測位モードとして読もうとしても、種別不一致で
    // 弾かれること（＝両ブロブ形式が独立で、AnchorTable側の互換性はこの
    // 追加で一切崩れていないことの確認を兼ねる）。
    const AnchorEntry anchorSrc[1] = {{0x0002, {0.0f, 0.0f, 2.4f}, 0.0f, true}};
    uint8_t anchorBlob[uwb::cfg::kMaxBlobSize];
    size_t anchorLen = 0;
    CHECK(uwb::cfg::serializeAnchorTable(anchorSrc, 1, anchorBlob, sizeof(anchorBlob), &anchorLen) == BlobStatus::Ok,
          "比較用のAnchorTableブロブを作れなかった");
    CHECK(uwb::cfg::deserializePositioningMode(anchorBlob, anchorLen, &gotOv, &gotZ) == BlobStatus::BadKind,
          "AnchorTableブロブを測位モードとして読んでもBadKindにならなかった");
}

/* ==================================================================== *
 * 25. EKF逐次更新: 静止タグで「一括更新」と「1本ずつn=1の逐次更新」の
 *     最終位置がほぼ一致すること
 *
 * uwb::RangingService は78d7cfaまで、1周期分の測距をまとめて
 * PositioningPipeline::updateEkf(tS, samples, n) を1回だけ呼んでいたが、
 * 本改修で「測距1本が成功するたびにn=1で逐次呼ぶ」方式に変えた
 * （uwb_ranging_scheduler.hpp RangingSampleHook /
 * uwb_ranging_service.hpp onRangingSample() 参照）。数学的には
 * uwb_ekf_update()（components/uwb_loc/src/uwb_ekf.c）はスカラー逐次更新
 * （観測1本ずつをKalman gainで取り込む）で書かれているので、同じ観測集合を
 * 「まとめて1回」渡しても「1本ずつ」渡しても、同じ時刻に到着したとみなせる
 * 限り最終推定は一致するはず。ここではその等価性を、静止タグ（真の距離が
 * 時刻に依存しない）で確認する。
 * ==================================================================== */
static void scenario25_ekf_sequential_matches_batch_static()
{
    std::printf("--- 25. EKF逐次更新: 静止タグで一括更新と逐次更新(n=1)の最終位置が一致 ---\n");

    // dim=3のEKF bootstrap（components/uwb_loc/src/uwb_ekf.cのbootstrap()）は
    // dim+2=5本の異なるアンカーの観測が集まるまで初期化できない
    // （4本しかない配置では原理上いつまで待っても初期化できない —
    // pendingの年齢トリム後は必ず age<=max_dtになり、m<dim+1+2にとどまる
    // 限り「窓を超えたら妥協する」分岐に到達しないため）。よってシナリオ2/3/4
    // と同じ5台配置を使う。
    static const AnchorEntry entries[5] = {
        {0x0001, {0.0f, 0.0f, 2.4f}, 0.0f, true}, {0x0002, {5.0f, 0.0f, 0.2f}, 0.0f, true},
        {0x0003, {5.0f, 5.0f, 2.4f}, 0.0f, true}, {0x0004, {0.0f, 5.0f, 0.2f}, 0.0f, true},
        {0x0005, {2.5f, 2.5f, 2.4f}, 0.0f, true},
    };
    const float truth[3] = {2.0f, 3.0f, 1.2f};

    RangingSample samples[5];
    makeSamples(entries, 5, truth, samples);

    const double dtCycle = 0.128; // 1周期 [s]（docs/HANDOFF.md §5 Fが挙げる32ms x 4台相当の桁）
    const int numCycles   = 40;

    // --- 一括: 同じ周期分をn=5でまとめて渡す（旧実装の再現） ---
    AnchorTable tableBatch;
    CHECK(tableBatch.set(entries, 5), "tableBatch.set() 失敗");
    PositioningPipeline batch(tableBatch);
    batch.initEkf();

    PositionResult batchFix;
    double t = 0.0;
    for (int cycle = 0; cycle < numCycles; ++cycle) {
        t += dtCycle;
        batchFix = batch.updateEkf(t, samples, 5);
    }

    // --- 逐次: 同じ測距値を1本ずつn=1で渡す（新実装の再現）。静止タグなので
    // 各アンカーの真の距離自体は時刻によらず一定。 ---
    AnchorTable tableSeq;
    CHECK(tableSeq.set(entries, 5), "tableSeq.set() 失敗");
    PositioningPipeline seq(tableSeq);
    seq.initEkf();

    PositionResult seqFix;
    double ts             = 0.0;
    const double dtAnchor = dtCycle / 5.0;
    for (int cycle = 0; cycle < numCycles; ++cycle) {
        for (int a = 0; a < 5; ++a) {
            ts += dtAnchor;
            seqFix = seq.updateEkf(ts, &samples[a], 1);
        }
    }

    CHECK(batchFix.ok, "一括更新がok=0のまま終わった");
    CHECK(seqFix.ok, "逐次更新がok=0のまま終わった");
    CHECK(dist3(batchFix.p, truth) < 0.01f, "一括更新の最終位置が真値と一致しない (誤差=%.6f)",
          static_cast<double>(dist3(batchFix.p, truth)));
    CHECK(dist3(seqFix.p, truth) < 0.01f, "逐次更新の最終位置が真値と一致しない (誤差=%.6f)",
          static_cast<double>(dist3(seqFix.p, truth)));
    CHECK(dist3(batchFix.p, seqFix.p) < 0.005f,
          "静止タグで一括更新と逐次更新(n=1)の最終位置が大きく食い違う (差=%.6f)",
          static_cast<double>(dist3(batchFix.p, seqFix.p)));
}

/* ==================================================================== *
 * 26. EKF逐次更新: 移動タグで実測定時刻を使うと一括更新より位置誤差が
 *     小さいこと（本改修の効果の実証）
 *
 * 動くタグでは、1周期内でアンカーを順に測るため台ごとに測距時刻が
 * ずれる（RangingSample::t_us、uwb_ranging_types.hppのフィールドコメント。
 * 実測: 1周32msで5台を順に測ると同一周でも台ごとに最大32msの差があり、
 * 1m/sなら32mmの歪みになる。docs/HANDOFF.md §5 F）。旧実装は周期末尾で
 * 全アンカー分をまとめて「周期開始時刻」1個だけを付けてupdateEkf()して
 * いたため、後の方に測った距離ほど実際の測定時刻とのズレが大きい状態で
 * EKFに渡っていた。本改修（測距1本ごとに、その距離が実際に測られた時刻
 * RangingSample::t_usでn=1更新する）はこのズレを解消する。
 *
 * ここでは同一の合成軌道・合成距離に対し、
 *   (a) 旧実装相当: 各周期、アンカーごとの真の測定時刻で計算した距離を
 *       「周期開始時刻」1個にまとめてn=5で一括更新
 *   (b) 新実装相当: 各アンカーの真の測定時刻でn=1ずつ逐次更新
 * を行い、周期末（最後のアンカーの測定時刻＝次周期の開始時刻）での推定
 * 位置と真値との誤差を比較する。(a)は一括更新後にupdateEkf(tRef,nullptr,0)
 * （観測0本＝予測のみ）で比較時刻をそろえる（(b)は最後のn=1更新自体が
 * ちょうどその時刻なのでそのまま使える）。
 * ==================================================================== */
static void scenario26_ekf_sequential_reduces_moving_tag_error()
{
    std::printf("--- 26. EKF逐次更新: 移動タグで実測定時刻を使うと一括更新より誤差が小さい ---\n");

    // シナリオ25と同じ理由（dim=3 bootstrapにはdim+2=5本が要る）で5台配置。
    // 高さ方向にも段差があり、シナリオ2/3/4と同じ「立体配置」。
    static const AnchorEntry entries[5] = {
        {0x0001, {0.0f, 0.0f, 2.4f}, 0.0f, true}, {0x0002, {5.0f, 0.0f, 0.2f}, 0.0f, true},
        {0x0003, {5.0f, 5.0f, 2.4f}, 0.0f, true}, {0x0004, {0.0f, 5.0f, 0.2f}, 0.0f, true},
        {0x0005, {2.5f, 2.5f, 2.4f}, 0.0f, true},
    };

    const float p0[3] = {0.5f, 2.5f, 1.2f};
    const float v[3]  = {0.75f, 0.0f, 0.0f}; // 等速直線 0.75 m/s（指定の0.5〜1 m/s帯の中央）

    const double dtAnchor      = 0.032; // 1台あたりの測距間隔 [s]（docs/HANDOFF.md §5 Fの32ms）
    const size_t numAnchors    = 5;
    const double cyclePeriod  = dtAnchor * static_cast<double>(numAnchors);
    const int numCycles         = 100;
    const int warmupCycles     = 20; // bootstrap直後の過渡応答を比較から除く

    AnchorTable tableBatch;
    CHECK(tableBatch.set(entries, 5), "tableBatch.set() 失敗");
    PositioningPipeline batch(tableBatch);
    batch.initEkf();

    AnchorTable tableSeq;
    CHECK(tableSeq.set(entries, 5), "tableSeq.set() 失敗");
    PositioningPipeline seq(tableSeq);
    seq.initEkf();

    double sumSqBatch = 0.0, sumSqSeq = 0.0;
    float maxErrBatch = 0.0f, maxErrSeq = 0.0f;
    int nCompared        = 0;
    double tCycleStart = 0.0;

    for (int cycle = 0; cycle < numCycles; ++cycle) {
        RangingSample samples[5];
        for (size_t a = 0; a < numAnchors; ++a) {
            const double tAnchor = tCycleStart + static_cast<double>(a + 1) * dtAnchor;
            const float pos[3]    = {
                p0[0] + static_cast<float>(v[0] * tAnchor),
                p0[1] + static_cast<float>(v[1] * tAnchor),
                p0[2] + static_cast<float>(v[2] * tAnchor),
            };
            samples[a].anchor_index = a;
            samples[a].ok             = true;
            samples[a].distance_m     = dist3(pos, entries[a].pos);
            samples[a].elapsed_ms     = 5;
        }

        // (a) 旧実装相当: 「周期開始時刻」1個にまとめてn=5で一括更新。
        const PositionResult batchFixRaw = batch.updateEkf(tCycleStart, samples, 5);
        (void)batchFixRaw;
        const double tRef = tCycleStart + cyclePeriod;
        // 予測のみ(n=0)で比較時刻tRefへそろえる（新しい観測は追加しない）。
        const PositionResult batchFix = batch.updateEkf(tRef, nullptr, 0);

        // (b) 新実装相当: 各アンカーの実測定時刻でn=1ずつ逐次更新。
        PositionResult seqFix;
        for (size_t a = 0; a < numAnchors; ++a) {
            const double tAnchor = tCycleStart + static_cast<double>(a + 1) * dtAnchor;
            seqFix                  = seq.updateEkf(tAnchor, &samples[a], 1);
        }

        const float truthRef[3] = {
            p0[0] + static_cast<float>(v[0] * tRef),
            p0[1] + static_cast<float>(v[1] * tRef),
            p0[2] + static_cast<float>(v[2] * tRef),
        };

        if (cycle >= warmupCycles) {
            CHECK(batchFix.ok, "一括更新がbootstrap後にok=0になった (cycle=%d)", cycle);
            CHECK(seqFix.ok, "逐次更新がbootstrap後にok=0になった (cycle=%d)", cycle);
            const float errBatch = dist3(batchFix.p, truthRef);
            const float errSeq    = dist3(seqFix.p, truthRef);
            sumSqBatch += static_cast<double>(errBatch) * static_cast<double>(errBatch);
            sumSqSeq    += static_cast<double>(errSeq) * static_cast<double>(errSeq);
            if (errBatch > maxErrBatch) maxErrBatch = errBatch;
            if (errSeq > maxErrSeq) maxErrSeq = errSeq;
            ++nCompared;
        }

        tCycleStart += cyclePeriod;
    }

    CHECK(nCompared > 0, "比較対象の周期が無い（warmupCycles設定を確認）");
    const double rmsBatch = std::sqrt(sumSqBatch / nCompared);
    const double rmsSeq    = std::sqrt(sumSqSeq / nCompared);
    std::printf(
        "    速度%.2fm/s、%d周期分(周期=%.0fms): 一括更新RMS誤差=%.4fm(最大%.4fm) / "
        "逐次更新RMS誤差=%.5fm(最大%.5fm)\n",
        static_cast<double>(v[0]), nCompared, cyclePeriod * 1000.0, rmsBatch, static_cast<double>(maxErrBatch),
        rmsSeq, static_cast<double>(maxErrSeq));

    // 本改修の効果そのもの: 実測定時刻を使う逐次更新の方が、周期開始時刻に
    // まとめる一括更新より明確に誤差が小さいこと。
    CHECK(rmsSeq < rmsBatch,
          "逐次更新の方が一括更新よりRMS誤差が小さいはず (一括=%.5f 逐次=%.5f)", rmsBatch, rmsSeq);
    // 具体的な水準も確認しておく（0.75m/s・32ms間隔なら理論上ずれは
    // 数cm〜十数cmのオーダーになるはず。プローブ実測: 一括 RMS≈0.095m、
    // 逐次 RMS≈1e-5m）。
    CHECK(rmsBatch > 0.05, "一括更新のRMS誤差が想定より小さすぎる（テスト設定を確認）: %.5f", rmsBatch);
    CHECK(rmsSeq < 0.01, "逐次更新のRMS誤差が想定より大きい: %.5f", rmsSeq);
}

/* ==================================================================== *
 * 27. EKF逐次更新: 1本だけの周期でも更新が通ること（bootstrap中・bootstrap後）
 *
 * uwb::RangingService::onRangingSample() は測距が1本成功するたびに
 * updateEkf(tS, &sample, 1) を呼ぶ。1周期に1本しか成功しない（他は欠測）
 * ケースでも、EKF側（uwb_ekf_update()）が例外なく動くことを、
 * bootstrap（立ち上げ）の最中と完了後の両方で確認する。
 * ==================================================================== */
static void scenario27_ekf_single_sample_cycle()
{
    std::printf("--- 27. EKF逐次更新: 1本だけの周期でも更新が通る（bootstrap中/後） ---\n");

    static const AnchorEntry entries[5] = {
        {0x0001, {0.0f, 0.0f, 2.4f}, 0.0f, true}, {0x0002, {5.0f, 0.0f, 0.2f}, 0.0f, true},
        {0x0003, {5.0f, 5.0f, 2.4f}, 0.0f, true}, {0x0004, {0.0f, 5.0f, 0.2f}, 0.0f, true},
        {0x0005, {2.5f, 2.5f, 2.4f}, 0.0f, true},
    };
    const float truth[3] = {2.0f, 3.0f, 1.2f};

    AnchorTable table;
    CHECK(table.set(entries, 5), "AnchorTable::set() 失敗");
    PositioningPipeline pipeline(table);
    pipeline.initEkf();

    RangingSample full[5];
    makeSamples(entries, 5, truth, full);

    double t                = 0.0;
    const double dtStep = 0.01; // 10ms間隔（1周期=1本のイメージ）

    // --- bootstrap中: 4本目まではdim+2=5本に届かず初期化未完了のまま
    // （components/uwb_loc/src/uwb_ekf.c bootstrap()）。n=1で呼んでも
    // クラッシュせず、solvable=1・ok=0の妥当な値が返ること。 ---
    for (int a = 0; a < 4; ++a) {
        t += dtStep;
        const PositionResult r = pipeline.updateEkf(t, &full[a], 1);
        CHECK(r.solvable, "bootstrap中でもsolvable=0になった（initEkf済みのはず。i=%d）", a);
        CHECK(!r.ok, "5本そろう前なのにok=1になった（bootstrap未完了のはず。i=%d）", a);
    }

    // --- 5本目のn=1更新でbootstrapが完了すること。 ---
    t += dtStep;
    const PositionResult r5 = pipeline.updateEkf(t, &full[4], 1);
    CHECK(r5.ok, "5本目のn=1更新でbootstrapが完了しなかった (ok=%d)", r5.ok);
    CHECK(dist3(r5.p, truth) < 1e-3f, "bootstrap直後の位置が真値と一致しない (誤差=%.6f)",
          static_cast<double>(dist3(r5.p, truth)));

    // --- bootstrap後: 1本だけの周期を何度繰り返しても正しく更新が通ること。 ---
    bool allOkAfterBootstrap = true;
    for (int i = 0; i < 20; ++i) {
        t += dtStep;
        const size_t a           = static_cast<size_t>(i % 5);
        const PositionResult r = pipeline.updateEkf(t, &full[a], 1);
        if (!r.ok) {
            allOkAfterBootstrap = false;
        }
    }
    CHECK(allOkAfterBootstrap, "bootstrap後、1本だけの周期(n=1)の連続更新のどこかでok=0になった");
}

/* ==================================================================== *
 * 28. EKF bootstrap: 3台・2Dモード (実機の主構成) でn=1逐次更新1周期後に
 *     lv3のfixがokになること
 *
 * components/uwb_loc/src/uwb_ekf.c の bootstrap() は、以前は dim+2 本の
 * 異なるアンカーの測距が揃うまで初期化しなかった。3台×2D（78d7cfaのモード
 * 自動判定で有効アンカー3台のときの既定動作）はdim+1=3台しか無いため、
 * dim+2=4本には原理上決して届かず、EKFが永遠に初期化されない不具合が
 * あった（本シナリオが検証する修正の本体）。修正後は bootstrap() の経路2
 * (m >= dim+1 かつ m >= 登録enabledアンカー台数) により、1周期(3本)が
 * そろった時点で立ち上がる。
 * ==================================================================== */
static void scenario28_ekf_bootstrap_three_anchor_2d_mode()
{
    std::printf("--- 28. EKF bootstrap: 3台・2Dモードでn=1逐次更新1周期後にok=1になる ---\n");

    static const AnchorEntry entries[3] = {
        {0x0001, {0.0f, 0.0f, 2.4f}, 0.0f, true},
        {0x0002, {5.0f, 0.0f, 0.2f}, 0.0f, true},
        {0x0003, {5.0f, 5.0f, 2.4f}, 0.0f, true},
    };
    const float zFixed    = 1.2f;
    const float truth[3] = {2.0f, 3.0f, zFixed};

    AnchorTable table;
    CHECK(table.set(entries, 3), "set()に失敗");
    table.setZFixedM(zFixed);
    const ModeDecision d = table.evaluateMode();
    CHECK(d.mode == PositioningMode::Mode2D, "3台なのに2Dにならなかった");
    CHECK(table.isDimension2D(), "dimが2に反映されていない");

    RangingSample samples[3];
    makeSamples(entries, 3, truth, samples);

    PositioningPipeline pipeline(table);
    pipeline.initEkf();

    double t             = 0.0;
    const double dtStep = 0.01; // 1台あたり10ms間隔（1周期=3本のイメージ）
    PositionResult r{};

    for (int a = 0; a < 3; ++a) {
        t += dtStep;
        r = pipeline.updateEkf(t, &samples[a], 1);
        CHECK(r.solvable, "updateEkfがsolvable=0を返した (a=%d)", a);
    }
    CHECK(r.ok, "3台・2Dモードで1周期(3本)そろってもLv3のfixがokにならない");
    CHECK(dist3(r.p, truth) < 1e-2f, "bootstrap直後の位置が真値と一致しない (誤差=%.6f)",
          static_cast<double>(dist3(r.p, truth)));
    CHECK(std::fabs(r.p[2] - zFixed) < 1e-3f, "bootstrap直後のzがz_fixedと一致しない (z=%.6f)",
          static_cast<double>(r.p[2]));
}

/* ==================================================================== *
 * 29. EKF: 低い所で起動してから持ち上げても、高さが負のまま居座らないこと
 *
 * 実機（アンカー4台、1.8m四方、1台だけ高さ1.0m、アンテナ遅延は未補正）で、
 * タグがA1より高いのにzがほとんど負に出た現象の再現。uwb::RangingService の
 * onRangingSample() と同じく、測距1本ごとに updateEkf(t_us由来の秒, &sample, 1)
 * を呼ぶ。実機に近いノイズ（1sigma 2cm）と、一律 +0.11m のずれを入れる。
 * 直し本体は components/uwb_loc/src/uwb_ekf.c の watch_round()。
 * ==================================================================== */
static void scenario29_ekf_recovers_from_negative_height()
{
    std::printf("--- 29. EKF: 低い所で起動して持ち上げても高さが負のまま居座らない ---\n");

    static const AnchorEntry entries[4] = {
        {0x0002, {0.0f, 0.0f, 0.0f}, 0.0f, true},
        {0x0003, {0.0f, 1.8f, 0.0f}, 0.0f, true},
        {0x0004, {1.8f, 1.8f, 1.0f}, 0.0f, true},
        {0x0005, {1.8f, 0.0f, 0.0f}, 0.0f, true},
    };
    const float biasM = 0.11f;

    AnchorTable table;
    CHECK(table.set(entries, 4), "set()に失敗");
    CHECK(table.evaluateMode().mode == PositioningMode::Mode3D, "4台なのに3Dにならなかった");

    Rng32 rng;
    rngSeed(rng, 29u);
    const EkfTuning tuning = table.ekfTuning();

    // 上げる高さと、上げるのにかける時間（手で素早く持ち上げる場合も含める）
    static const float kLift[6][2] = {{0.5f, 3.0f}, {0.8f, 3.0f}, {1.2f, 3.0f},
                                      {0.5f, 0.5f}, {0.8f, 0.5f}, {1.2f, 0.5f}};
    for (const auto& lift : kLift) {
        const float raised = lift[0];
        const float liftS  = lift[1];
        PositioningPipeline pipeline(table);
        pipeline.initEkf(tuning.model == 1 ? UWB_MOTION_CA : UWB_MOTION_CV, tuning.sigmaA, tuning.gate);

        float firstZ = 0.0f;
        int64_t tUs   = 1000000;
        int negative  = 0;
        int counted   = 0;
        while (tUs < 21000000) {
            for (size_t a = 0; a < 4; ++a) {
                tUs += 8750; // 4台で一巡35ms（実機の周期）
                const float s     = static_cast<float>(tUs - 1000000) / 1e6f;
                const float ramp  = s < 3.0f ? 0.0f : (s < 3.0f + liftS ? (s - 3.0f) / liftS : 1.0f);
                const float pos[3] = {0.8f, 1.0f, 0.05f + (raised - 0.05f) * ramp};

                RangingSample sample;
                sample.anchor_index = a;
                sample.ok           = true;
                sample.distance_m   = dist3(pos, entries[a].pos) + biasM +
                                      0.02f * static_cast<float>(rngNormal(rng));
                sample.t_us         = tUs;
                const PositionResult r = pipeline.updateEkf(static_cast<double>(tUs) / 1e6, &sample, 1);

                if (s < 2.9f) {
                    firstZ = r.p[2];
                }
                if (s > 10.0f) {
                    ++counted;
                    if (!r.ok || r.p[2] < 0.0f) {
                        ++negative;
                    }
                }
            }
        }
        CHECK(firstZ < 0.0f, "持ち上げる前に負の側へ入っていない（再現の前提が崩れた。z=%.3f）",
              static_cast<double>(firstZ));
        CHECK(negative == 0, "%.1f 秒で %.1f m へ上げたのに負のまま（%d / %d 本）",
              static_cast<double>(liftS), static_cast<double>(raised), negative, counted);
    }
}

int main()
{
    std::printf("=== tests/host/pipeline: uwb_ranging 測位パイプライン 合成データ検証 ===\n");
    std::printf("UWB_MAX_ANCHORS=%d UWB_MAX_MEAS=%d UWB_REAL_IS_FLOAT=%d\n\n", UWB_MAX_ANCHORS,
                UWB_MAX_MEAS, UWB_REAL_IS_FLOAT);

    scenario1_exact_4anchors();
    scenario2_outlier_rejected();
    scenario3_two_missing_unsolvable();
    scenario4_one_missing_solvable();
    scenario5_coplanar_detected();
    scenario6_origin_plane_fails();
    scenario7_r1_us_to_uus();
    scenario8_r8_sfd_timeout_auto();
    scenario9_r2_frame_match();
    scenario10_cfgstore_roundtrip();
    scenario11_cfgstore_boundaries();
    scenario12_cfgstore_corruption();
    scenario13_timing_preset_table();
    scenario14_timing_preset_matches_struct_defaults();
    scenario15_timing_deadline_formula();
    scenario16_apply_timing_profile_preserves_other_fields();
    scenario17_payload_matches_either_and_timing_tag();
    scenario18_ranging_sample_t_us();
    scenario19_noise_and_outlier_gate();
    scenario20_missing_plus_outlier_excluded_index();
    scenario21_mode_auto_by_count();
    scenario22_mode_manual_override();
    scenario23_mode_zfixed_reflected_in_fix();
    scenario24_cfgstore_positioning_mode();
    scenario25_ekf_sequential_matches_batch_static();
    scenario26_ekf_sequential_reduces_moving_tag_error();
    scenario27_ekf_single_sample_cycle();
    scenario28_ekf_bootstrap_three_anchor_2d_mode();
    scenario29_ekf_recovers_from_negative_height();

    std::printf("\n=== %d 件中 %d 件失敗 ===\n", g_run, g_fail);
    return (g_fail == 0) ? 0 : 1;
}
