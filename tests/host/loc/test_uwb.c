/* C 版の検証。
 *
 * 数値の一致だけでなく、**アルゴリズムが持つべき性質**を確かめる
 * (Python 版のテストと同じ方針):
 *
 *   * 無雑音なら閉形式が真値を返す
 *   * Beck 法は LLS より偏りが小さい
 *   * NLOS が 1 本混じっても Lv2 は Lv1 ほど崩れない
 *   * EKF は 1 本ずつの更新でも追従する
 *   * EKF は上下が逆の解に入り込んでも自分で戻る (遮蔽や外れ値では動かない)
 *   * 同一平面配置で鏡像が検出される
 *   * 数値が壊れても NaN を返さず ok=0 で返る
 */
#include "uwb_loc.h"
#include "ref/ref_bridge.h"

#include <math.h>
#include <stdio.h>
#include <string.h>

static int g_fail = 0;
static int g_run = 0;

/* 許容誤差は精度に合わせる。float は仮数 24 bit ≒ 有効 7 桁しかないので、
 * double と同じしきい値では「アルゴリズムは正しいのに落ちる」ことになる。
 * 数字を緩めているのではなく、**単精度で出せる精度を書いている**。 */
#if UWB_REAL_IS_FLOAT
#define TOL_EXACT  2e-4    /* 無雑音での位置一致 [m] */
#define TOL_TIGHT  1e-5    /* 幾何的に厳密なはずの量 */
/* 実測値 (4x4, make float): 残差最大 4.5e-6 / 直交性最大 3.5e-7。
 * 余裕を持たせて一桁以上離す。 */
#define TOL_EIGVEC 1e-4    /* Jacobi 固有ベクトルの残差 |A v - lambda v| */
#define TOL_ORTHO  1e-5    /* 固有ベクトルの直交性 (V^T V の単位行列からのずれ) */
#else
#define TOL_EXACT  1e-6
#define TOL_TIGHT  1e-9
/* 実測値 (4x4, make test): 残差最大 4.0e-15 / 直交性最大 6.7e-16。 */
#define TOL_EIGVEC 1e-9
#define TOL_ORTHO  1e-9
#endif

#define CHECK(cond, ...)                                                       \
    do {                                                                       \
        ++g_run;                                                               \
        if (!(cond)) {                                                         \
            ++g_fail;                                                          \
            printf("  NG  %s:%d  ", __FILE__, __LINE__);                       \
            printf(__VA_ARGS__);                                               \
            printf("\n");                                                      \
        }                                                                      \
    } while (0)

static double dist3(const uwb_real *a, const uwb_real *b)
{
    double dx = (double)a[0] - (double)b[0];
    double dy = (double)a[1] - (double)b[1];
    double dz = (double)a[2] - (double)b[2];
    return sqrt(dx * dx + dy * dy + dz * dz);
}

/* 高さをばらした 6 台。3 次元で解ける最低限より少し余裕がある配置。 */
static uwb_anchor ANCH[6] = {
    {"A0", {0.2, 0.2, 2.4}, 1, 0.0, 0.08, 0.0},
    {"A1", {7.8, 0.2, 0.3}, 1, 0.0, 0.08, 0.0},
    {"A2", {7.8, 5.8, 2.4}, 1, 0.0, 0.08, 0.0},
    {"A3", {0.2, 5.8, 0.3}, 1, 0.0, 0.08, 0.0},
    {"A4", {4.0, 0.2, 2.4}, 1, 0.0, 0.08, 0.0},
    {"A5", {4.0, 5.8, 0.3}, 1, 0.0, 0.08, 0.0}
};

/* 決定的な擬似乱数 (再現性のため自前で持つ) */
static unsigned long g_seed = 12345UL;
static double urand(void)
{
    g_seed = g_seed * 1103515245UL + 12345UL;
    return (double)((g_seed >> 16) & 0x7fff) / 32767.0;
}
static double nrand(void)  /* Box-Muller */
{
    double u1 = urand(), u2 = urand();
    if (u1 < 1e-12) u1 = 1e-12;
    return sqrt(-2.0 * log(u1)) * cos(6.283185307179586 * u2);
}

static void make_meas(const uwb_config *cfg, const uwb_real *truth,
                      uwb_meas *m, int n, double noise)
{
    int i;
    for (i = 0; i < n; ++i) {
        m[i].anchor = i;
        m[i].value = (uwb_real)(dist3(truth, cfg->anchors[i].p) + noise * nrand());
        m[i].sigma = (uwb_real)0;
        m[i].quality = (uwb_real)-1;
    }
}

/* ------------------------------------------------------------------ */

static void test_exact_when_noiseless(void)
{
    uwb_config cfg;
    uwb_meas m[6];
    uwb_fix fix;
    uwb_real truth[3] = {(uwb_real)3.1, (uwb_real)2.4, (uwb_real)1.2};
    uwb_real p[3];

    uwb_config_init(&cfg, ANCH, 6);
    make_meas(&cfg, truth, m, 6, 0.0);

    CHECK(uwb_lls_trilateration(&cfg, m, 6, p), "LLS が解けない");
    CHECK(dist3(p, truth) < TOL_EXACT, "LLS 誤差 %.3g m", dist3(p, truth));

    CHECK(uwb_beck_gtrs(&cfg, m, 6, p), "Beck が解けない");
    CHECK(dist3(p, truth) < TOL_EXACT, "Beck 誤差 %.3g m", dist3(p, truth));

    CHECK(uwb_solve_lv0(&cfg, m, 6, &fix) && fix.ok, "Lv0 が解けない");
    CHECK(dist3(fix.p, truth) < TOL_EXACT, "Lv0 誤差 %.3g m", dist3(fix.p, truth));

    CHECK(uwb_solve_lv1(&cfg, m, 6, &fix) && fix.ok, "Lv1 が解けない");
    CHECK(dist3(fix.p, truth) < TOL_EXACT, "Lv1 誤差 %.3g m", dist3(fix.p, truth));

    CHECK(uwb_solve_lv2(&cfg, m, 6, &fix) && fix.ok, "Lv2 が解けない");
    CHECK(dist3(fix.p, truth) < TOL_EXACT, "Lv2 誤差 %.3g m", dist3(fix.p, truth));
}

static void test_minimum_anchor_count(void)
{
    uwb_config cfg;
    uwb_meas m[6];
    uwb_fix fix;
    uwb_real truth[3] = {(uwb_real)3.1, (uwb_real)2.4, (uwb_real)1.2};

    uwb_config_init(&cfg, ANCH, 6);
    make_meas(&cfg, truth, m, 6, 0.0);

    /* 3 次元は未知数 3 つ。4 本あれば解け、3 本では解けない。 */
    CHECK(uwb_solve_lv2(&cfg, m, 4, &fix) && fix.ok, "4 本で解けるはず");
    CHECK(!uwb_solve_lv2(&cfg, m, 3, &fix), "3 本では解けないはず");
    CHECK(fix.ok == 0, "解けないとき ok=0 であるべき");
    CHECK(!uwb_solve_lv2(&cfg, m, 0, &fix), "0 本では解けないはず");
}

static void test_beck_beats_lls_on_noise(void)
{
    /* Beck は差分をとらないので偏りが小さい。多数回の平均で比べる。 */
    uwb_config cfg;
    uwb_real truth[3] = {(uwb_real)3.1, (uwb_real)2.4, (uwb_real)1.2};
    double sum_lls = 0.0, sum_beck = 0.0;
    int i, n = 300;

    uwb_config_init(&cfg, ANCH, 6);
    g_seed = 999UL;
    for (i = 0; i < n; ++i) {
        uwb_meas m[6];
        uwb_real a[3], b[3];
        make_meas(&cfg, truth, m, 6, 0.08);
        if (uwb_lls_trilateration(&cfg, m, 6, a)) sum_lls += dist3(a, truth);
        if (uwb_beck_gtrs(&cfg, m, 6, b)) sum_beck += dist3(b, truth);
    }
    printf("     LLS 平均誤差 %.3f m / Beck 平均誤差 %.3f m\n",
           sum_lls / n, sum_beck / n);
    CHECK(sum_beck <= sum_lls, "Beck が LLS より悪い (%.3f > %.3f)",
          sum_beck / n, sum_lls / n);
}

static void test_lv2_resists_one_nlos(void)
{
    /* NLOS は距離を伸ばす。1 本混ぜて Lv1 と Lv2 を比べる。 */
    uwb_config cfg;
    uwb_real truth[3] = {(uwb_real)3.1, (uwb_real)2.4, (uwb_real)1.2};
    double sum1 = 0.0, sum2 = 0.0;
    int i, n = 200;

    uwb_config_init(&cfg, ANCH, 6);
    g_seed = 4242UL;
    for (i = 0; i < n; ++i) {
        uwb_meas m[6];
        uwb_fix f1, f2;
        make_meas(&cfg, truth, m, 6, 0.05);
        m[2].value += (uwb_real)1.5;             /* A2 だけ 1.5 m 伸びた */
        if (uwb_solve_lv1(&cfg, m, 6, &f1) && f1.ok) sum1 += dist3(f1.p, truth);
        if (uwb_solve_lv2(&cfg, m, 6, &f2) && f2.ok) sum2 += dist3(f2.p, truth);
    }
    printf("     NLOS 1 本: Lv1 %.3f m / Lv2 %.3f m\n", sum1 / n, sum2 / n);
    CHECK(sum2 < sum1, "Lv2 が Lv1 より崩れている (%.3f >= %.3f)", sum2 / n, sum1 / n);
}

static void test_outlier_is_excluded(void)
{
    uwb_config cfg;
    uwb_meas m[6];
    uwb_fix fix;
    uwb_real truth[3] = {(uwb_real)3.1, (uwb_real)2.4, (uwb_real)1.2};

    uwb_config_init(&cfg, ANCH, 6);
    make_meas(&cfg, truth, m, 6, 0.0);
    m[3].value += (uwb_real)3.0;                 /* 明らかな外れ値 */

    CHECK(uwb_solve_lv2(&cfg, m, 6, &fix) && fix.ok, "Lv2 が解けない");
    CHECK((fix.excluded & (1UL << 3)) != 0UL, "A3 が除外されていない (mask=%lu)",
          fix.excluded);
    CHECK(dist3(fix.p, truth) < 0.2, "外れ値に引っぱられた (%.3f m)", dist3(fix.p, truth));
}

static void test_2d_mode(void)
{
    uwb_config cfg;
    uwb_meas m[6];
    uwb_fix fix;
    uwb_real truth[3] = {(uwb_real)3.1, (uwb_real)2.4, (uwb_real)1.2};

    uwb_config_init(&cfg, ANCH, 6);
    cfg.dim = 2;
    cfg.z_fixed = (uwb_real)1.2;
    make_meas(&cfg, truth, m, 6, 0.0);

    CHECK(uwb_solve_lv2(&cfg, m, 6, &fix) && fix.ok, "2D で解けない");
    CHECK(fabs((double)fix.p[2] - (double)(uwb_real)1.2) < TOL_TIGHT,
          "z が固定されていない (%.6f)", (double)fix.p[2]);
    CHECK(dist3(fix.p, truth) < TOL_EXACT, "2D 誤差 %.3g m", dist3(fix.p, truth));
}

static void test_coplanar_is_detected(void)
{
    /* 天井 4 隅 = 同一平面。3 次元では鏡像が原理的に選べない。 */
    static uwb_anchor flat[4] = {
        {"A0", {0.2, 0.2, 2.4}, 1, 0.0, 0.08, 0.0},
        {"A1", {7.8, 0.2, 2.4}, 1, 0.0, 0.08, 0.0},
        {"A2", {7.8, 5.8, 2.4}, 1, 0.0, 0.08, 0.0},
        {"A3", {0.2, 5.8, 2.4}, 1, 0.0, 0.08, 0.0}
    };
    uwb_config cfg;
    uwb_real nrm[3], off;
    uwb_meas m[4];
    uwb_fix fix;
    uwb_real truth[3] = {(uwb_real)4.0, (uwb_real)3.0, (uwb_real)1.2};
    uwb_real mirror[3];
    int i;

    uwb_config_init(&cfg, flat, 4);
    CHECK(uwb_anchors_coplanar(&cfg, nrm, &off), "同一平面を検出できていない");
    CHECK(fabs(fabs((double)nrm[2]) - 1.0) < TOL_EXACT, "法線が z 方向でない (%.4f)", (double)nrm[2]);

    /* 真値と鏡像で、全アンカーからの距離が完全に一致することを確かめる */
    mirror[0] = truth[0]; mirror[1] = truth[1];
    mirror[2] = (uwb_real)(2.0 * 2.4 - 1.2);
    for (i = 0; i < 4; ++i) {
        double a = dist3(truth, flat[i].p), b = dist3(mirror, flat[i].p);
        CHECK(fabs(a - b) < TOL_TIGHT, "鏡像の距離が一致しない (%.9f vs %.9f)", a, b);
    }

    make_meas(&cfg, truth, m, 4, 0.0);
    CHECK(uwb_solve_lv2(&cfg, m, 4, &fix) && fix.ok, "同一平面でも解は出るはず");
    CHECK(fix.ambiguous == 1, "ambiguous が立っていない");

    /* z の範囲を教えれば片側に決まる */
    cfg.use_z_bounds = 1;
    cfg.z_min = (uwb_real)0;
    cfg.z_max = (uwb_real)2.3;
    CHECK(uwb_solve_lv2(&cfg, m, 4, &fix) && fix.ok, "z_bounds つきで解けない");
    CHECK(fix.ambiguous == 0, "z_bounds を与えたのに ambiguous のまま");
    CHECK(fix.p[2] <= (uwb_real)2.3 + (uwb_real)1e-6, "z が範囲外 (%.3f)", (double)fix.p[2]);
}

static void test_gdop_and_crlb(void)
{
    static uwb_anchor flat[4] = {
        {"A0", {0.2, 0.2, 2.4}, 1, 0.0, 0.08, 0.0},
        {"A1", {7.8, 0.2, 2.4}, 1, 0.0, 0.08, 0.0},
        {"A2", {7.8, 5.8, 0.3}, 1, 0.0, 0.08, 0.0},
        {"A3", {0.2, 5.8, 0.3}, 1, 0.0, 0.08, 0.0}
    };
    uwb_config good, bad;
    uwb_real center[3] = {(uwb_real)4.0, (uwb_real)3.0, (uwb_real)1.2};
    uwb_real g_good, g_bad, crlb;

    uwb_config_init(&good, ANCH, 6);
    uwb_config_init(&bad, flat, 4);

    g_good = uwb_gdop_at(&good, center);
    g_bad = uwb_gdop_at(&bad, center);
    printf("     GDOP: 6 台立体 %.2f / 4 台平面 %.2f\n", (double)g_good, (double)g_bad);
    CHECK(g_good > 0, "GDOP が出ない");
    CHECK(g_good < g_bad, "良い配置の GDOP が悪い配置より大きい");

    crlb = uwb_crlb_at(&good, center);
    CHECK(crlb > 0 && crlb < 1.0, "CRLB が変 (%.3f)", (double)crlb);
}

static void test_sym_eig_vectors(void)
{
    /* Jacobi 法による対称固有値・固有ベクトル分解は本体 (components/uwb_loc)
     * から削除され、参照実装 (tests/host/loc/ref、上流 uwb_localizer 凍結版)
     * にだけ残っている。ここでは新実装そのものではなく、回帰テスト
     * (test_regress.c) の比較対象である ref_bridge の ref_sym_eig が
     * 正しく動くことを確かめる (test_regress.c 自身は新旧の Lv0/Lv1/Lv2 等の
     * 出力を比較するだけで、固有値分解そのものの正しさまでは検証しないため)。
     *
     * 対称だが特別な構造のない 4x4。恒等行列だと固有ベクトルが何でも
     * 通ってしまうので検証にならない。 */
    double A[16] = {
        4, 1, 0, 2,
        1, 3, 1, 0,
        0, 1, 5, 1,
        2, 0, 1, 6
    };
    double orig[16];   /* ref_sym_eig は a を破壊するので残しておく */
    double work[16];
    double eig[4];
    double vec[16];
    int i, j, k;

    memcpy(orig, A, sizeof(A));
    memcpy(work, A, sizeof(A));

    CHECK(ref_sym_eig(work, eig, vec, 4), "固有値・固有ベクトルが求まらない");

    for (i = 1; i < 4; ++i)
        CHECK(eig[i - 1] <= eig[i] + TOL_TIGHT,
              "固有値が昇順でない (%.6f > %.6f)", eig[i - 1], eig[i]);

    /* 固有ベクトル残差 A v_i == eig_i v_i。元の (破壊されていない) 行列で確認する。
     * vec[row*4+col] が固有ベクトル col の第 row 成分。 */
    for (i = 0; i < 4; ++i) {
        double res = 0.0;
        for (j = 0; j < 4; ++j) {
            double av = 0.0;
            for (k = 0; k < 4; ++k) av += orig[j * 4 + k] * vec[k * 4 + i];
            double diff = av - eig[i] * vec[j * 4 + i];
            res += diff * diff;
        }
        res = sqrt(res);
        CHECK(res < TOL_EIGVEC, "固有ベクトル残差が大きい (列 %d, %.3g)", i, res);
    }

    /* 直交性 V^T V == I */
    for (i = 0; i < 4; ++i) {
        for (j = 0; j < 4; ++j) {
            double dot = 0.0, want = (i == j) ? 1.0 : 0.0;
            for (k = 0; k < 4; ++k) dot += vec[k * 4 + i] * vec[k * 4 + j];
            CHECK(fabs(dot - want) < TOL_ORTHO,
                  "V^T V が単位行列でない (%d,%d)=%.3g", i, j, dot);
        }
    }
}

static void test_ekf_tracks_a_moving_tag(void)
{
    uwb_config cfg;
    uwb_ekf ekf;
    double sum = 0.0;
    int i, n = 0;

    uwb_config_init(&cfg, ANCH, 6);
    uwb_ekf_init(&ekf, &cfg, UWB_MOTION_CV, (uwb_real)1.0);
    g_seed = 777UL;

    for (i = 0; i < 200; ++i) {
        uwb_real t = (uwb_real)(i * 0.1);
        uwb_real truth[3];
        uwb_meas m[6];
        uwb_fix fix;
        /* 円運動 */
        truth[0] = (uwb_real)(4.0 + 2.0 * cos(i * 0.05));
        truth[1] = (uwb_real)(3.0 + 2.0 * sin(i * 0.05));
        truth[2] = (uwb_real)1.2;
        make_meas(&cfg, truth, m, 6, 0.06);
        if (uwb_ekf_update(&ekf, t, m, 6, &fix) && fix.ok && i > 20) {
            sum += dist3(fix.p, truth);
            ++n;
        }
    }
    CHECK(n > 150, "EKF が追従していない (成功 %d 回)", n);
    printf("     EKF 平均誤差 %.3f m (%d エポック)\n", sum / (n ? n : 1), n);
    CHECK(sum / (n ? n : 1) < 0.25, "EKF の誤差が大きい (%.3f m)", sum / (n ? n : 1));
}

static void test_ekf_bootstraps_from_one_range_at_a_time(void)
{
    /* 1 本ずつ届く経路 (順繰りの TWR、BLE 通知) でも立ち上がるか。
     * 測距 1 本は球面 1 枚でしかないので、貯めて揃うのを待つ実装。 */
    uwb_config cfg;
    uwb_ekf ekf;
    uwb_fix fix;
    int i, ok_count = 0;

    uwb_config_init(&cfg, ANCH, 6);
    uwb_ekf_init(&ekf, &cfg, UWB_MOTION_CV, (uwb_real)1.0);
    g_seed = 31337UL;

    for (i = 0; i < 300; ++i) {
        uwb_real t = (uwb_real)(i * 0.02);
        uwb_real truth[3] = {(uwb_real)3.5, (uwb_real)2.5, (uwb_real)1.2};
        uwb_meas one;
        int a = i % 6;
        one.anchor = a;
        one.value = (uwb_real)(dist3(truth, ANCH[a].p) + 0.05 * nrand());
        one.sigma = (uwb_real)0;
        one.quality = (uwb_real)-1;
        if (uwb_ekf_update(&ekf, t, &one, 1, &fix) && fix.ok) {
            ++ok_count;
            if (i > 100) {
                CHECK(dist3(fix.p, truth) < 0.5,
                      "1 本ずつ更新の誤差が大きい (%.3f m, i=%d)", dist3(fix.p, truth), i);
                break;
            }
        }
    }
    CHECK(ok_count > 0, "1 本ずつでは立ち上がらなかった");
}

static void test_ekf_bootstrap_dim_plus2_fires_immediately(void)
{
    /* 経路1 (m >= dim+2): 登録アンカー全部 (6台) が揃っていなくても、
     * 同一エポックで dim+2=5 本届けば待たずに即座に立ち上がるべき
     * (退行防止 — この経路は今回の修正前から存在していた)。 */
    uwb_config cfg;
    uwb_ekf ekf;
    uwb_meas m[5];
    uwb_fix fix;
    uwb_real truth[3] = {(uwb_real)3.1, (uwb_real)2.4, (uwb_real)1.2};
    int ret;

    uwb_config_init(&cfg, ANCH, 6);
    uwb_ekf_init(&ekf, &cfg, UWB_MOTION_CV, (uwb_real)1.0);
    make_meas(&cfg, truth, m, 5, 0.0); /* A0-A4 の 5 本。A5 は含めない */

    ret = uwb_ekf_update(&ekf, (uwb_real)0.1, m, 5, &fix);
    CHECK(ret && fix.ok, "6台中5本が同一エポックで届いても即座にbootstrapしない (経路1の退行)");
    CHECK(dist3(fix.p, truth) < TOL_EXACT, "経路1 bootstrap直後の位置が違う (%.4f m)",
          dist3(fix.p, truth));
}

static void test_ekf_bootstraps_three_anchor_2d_one_cycle(void)
{
    /* 実機の主構成 (3台×2D、モード自動切替の既定動作)。dim+2=4本には
     * 届かないが、登録された enabled アンカーは3台しかないので、経路2
     * (m >= dim+1 かつ m >= enabled アンカー台数) で1周期(3本)そろった
     * 時点で立ち上がるべき (本テストが検証する退行修正の本体)。 */
    static uwb_anchor a3[3] = {
        {"B0", {0.0, 0.0, 2.4}, 1, 0.0, 0.08, 0.0},
        {"B1", {5.0, 0.0, 0.2}, 1, 0.0, 0.08, 0.0},
        {"B2", {5.0, 5.0, 2.4}, 1, 0.0, 0.08, 0.0}
    };
    uwb_config cfg;
    uwb_ekf ekf;
    uwb_fix fix;
    uwb_real truth[3] = {(uwb_real)2.0, (uwb_real)3.0, (uwb_real)1.2};
    int i;

    uwb_config_init(&cfg, a3, 3);
    cfg.dim = 2;
    cfg.z_fixed = (uwb_real)1.2;
    uwb_ekf_init(&ekf, &cfg, UWB_MOTION_CV, (uwb_real)1.0);
    memset(&fix, 0, sizeof(fix));

    for (i = 0; i < 3; ++i) {
        uwb_real t = (uwb_real)((i + 1) * 0.01);
        uwb_meas one;
        one.anchor = i;
        one.value = (uwb_real)dist3(truth, a3[i].p);
        one.sigma = (uwb_real)0;
        one.quality = (uwb_real)-1;
        uwb_ekf_update(&ekf, t, &one, 1, &fix);
    }
    CHECK(fix.ok, "3台・2Dモードで1周期(3本)そろってもbootstrapしない");
    CHECK(dist3(fix.p, truth) < TOL_EXACT, "3台bootstrap直後の位置が違う (%.4f m)",
          dist3(fix.p, truth));
}

static void test_ekf_bootstraps_four_anchor_3d_one_cycle(void)
{
    /* 4台×3D (dim+1構成)。3台×2Dと同じ経路2で、1周期(4本)そろった
     * 時点で立ち上がるべき。 */
    static uwb_anchor a4[4] = {
        {"C0", {0.0, 0.0, 2.4}, 1, 0.0, 0.08, 0.0},
        {"C1", {5.0, 0.0, 0.2}, 1, 0.0, 0.08, 0.0},
        {"C2", {5.0, 5.0, 2.4}, 1, 0.0, 0.08, 0.0},
        {"C3", {0.0, 5.0, 0.2}, 1, 0.0, 0.08, 0.0}
    };
    uwb_config cfg;
    uwb_ekf ekf;
    uwb_fix fix;
    uwb_real truth[3] = {(uwb_real)2.0, (uwb_real)3.0, (uwb_real)1.2};
    int i;

    uwb_config_init(&cfg, a4, 4);
    uwb_ekf_init(&ekf, &cfg, UWB_MOTION_CV, (uwb_real)1.0);
    memset(&fix, 0, sizeof(fix));

    for (i = 0; i < 4; ++i) {
        uwb_real t = (uwb_real)((i + 1) * 0.01);
        uwb_meas one;
        one.anchor = i;
        one.value = (uwb_real)dist3(truth, a4[i].p);
        one.sigma = (uwb_real)0;
        one.quality = (uwb_real)-1;
        uwb_ekf_update(&ekf, t, &one, 1, &fix);
    }
    CHECK(fix.ok, "4台・3Dモードで1周期(4本)そろってもbootstrapしない");
    CHECK(dist3(fix.p, truth) < TOL_EXACT, "4台bootstrap直後の位置が違う (%.4f m)",
          dist3(fix.p, truth));
}

static void test_ekf_bootstrap_rescues_with_one_anchor_occluded(void)
{
    /* 5台登録 (dim=3, want=dim+2=5) だが1台 (D4) が遮蔽されて測距が
     * 一切届かない。残り4台 (=dim+1) は届き続けるが、揃うのは dim+1
     * 止まりなので経路2 (m >= enabled台数=5) には届かない。待ち始めて
     * から max_dt 秒経てば経路3 (救済) で立ち上がるべき。 */
    static uwb_anchor a5[5] = {
        {"D0", {0.0, 0.0, 2.4}, 1, 0.0, 0.08, 0.0},
        {"D1", {5.0, 0.0, 0.2}, 1, 0.0, 0.08, 0.0},
        {"D2", {5.0, 5.0, 2.4}, 1, 0.0, 0.08, 0.0},
        {"D3", {0.0, 5.0, 0.2}, 1, 0.0, 0.08, 0.0},
        {"D4", {2.5, 2.5, 2.4}, 1, 0.0, 0.08, 0.0}  /* 遮蔽されて届かない */
    };
    uwb_config cfg;
    uwb_ekf ekf;
    uwb_fix fix;
    uwb_real truth[3] = {(uwb_real)2.0, (uwb_real)3.0, (uwb_real)1.2};
    int i;

    uwb_config_init(&cfg, a5, 5);
    uwb_ekf_init(&ekf, &cfg, UWB_MOTION_CV, (uwb_real)1.0);
    memset(&fix, 0, sizeof(fix));

    for (i = 0; i < 20; ++i) {
        uwb_real t = (uwb_real)((i + 1) * 0.2); /* 20 x 0.2s = 4s > max_dt(2s) */
        uwb_meas one;
        int a = i % 4; /* D0-D3 だけを繰り返す。D4 (添字4) は送らない */
        one.anchor = a;
        one.value = (uwb_real)dist3(truth, a5[a].p);
        one.sigma = (uwb_real)0;
        one.quality = (uwb_real)-1;
        uwb_ekf_update(&ekf, t, &one, 1, &fix);
        if (i < 9) {
            /* t <= 1.8s はまだ待ち始め(0.2s)から max_dt(2s) 未満 */
            CHECK(!fix.ok, "max_dt経過前(t=%.1f)に救済が働いてしまった (早すぎる)", (double)t);
        }
    }
    CHECK(fix.ok, "1台遮蔽でもmax_dt経過後にbootstrapしない (救済経路が働いていない)");
    CHECK(dist3(fix.p, truth) < TOL_EXACT, "救済経路bootstrap直後の位置が違う (%.4f m)",
          dist3(fix.p, truth));
}

static void test_ekf_bootstrap_stays_uninitialized_with_only_two_anchors(void)
{
    /* dim+1 (= 3D なら4本、2Dなら3本) に満たない本数は、経路2/3どちらの
     * 条件 (m >= dim+1) も満たさないので、いくら待っても立ち上がっては
     * いけない (安全側)。5台登録・dim=3のうち2台しか届かない状況を
     * max_dt を大きく超えて続けても bootstrap しないことを確認する。 */
    static uwb_anchor a5[5] = {
        {"E0", {0.0, 0.0, 2.4}, 1, 0.0, 0.08, 0.0},
        {"E1", {5.0, 0.0, 0.2}, 1, 0.0, 0.08, 0.0},
        {"E2", {5.0, 5.0, 2.4}, 1, 0.0, 0.08, 0.0},
        {"E3", {0.0, 5.0, 0.2}, 1, 0.0, 0.08, 0.0},
        {"E4", {2.5, 2.5, 2.4}, 1, 0.0, 0.08, 0.0}
    };
    uwb_config cfg;
    uwb_ekf ekf;
    uwb_fix fix;
    uwb_real truth[3] = {(uwb_real)2.0, (uwb_real)3.0, (uwb_real)1.2};
    int i;

    uwb_config_init(&cfg, a5, 5);
    uwb_ekf_init(&ekf, &cfg, UWB_MOTION_CV, (uwb_real)1.0);
    memset(&fix, 0, sizeof(fix));

    for (i = 0; i < 60; ++i) {          /* 60 x 0.2s = 12s >> max_dt(2s) */
        uwb_real t = (uwb_real)((i + 1) * 0.2);
        uwb_meas one;
        int a = i % 2; /* E0, E1 だけを繰り返す */
        one.anchor = a;
        one.value = (uwb_real)dist3(truth, a5[a].p);
        one.sigma = (uwb_real)0;
        one.quality = (uwb_real)-1;
        uwb_ekf_update(&ekf, t, &one, 1, &fix);
    }
    CHECK(!fix.ok, "2台しか届かないのにbootstrapしてしまった (安全条件違反)");
    CHECK(!ekf.initialized, "初期化フラグが立ってしまった (2台のみ)");
}

static void test_ekf_recovers_from_gate_lockout(void)
{
    /* ゲートが自分の誤りを守り続ける「棺桶問題」からの復帰。 */
    uwb_config cfg;
    uwb_ekf ekf;
    uwb_fix fix;
    uwb_real here[3] = {(uwb_real)2.0, (uwb_real)2.0, (uwb_real)1.2};
    uwb_real there[3] = {(uwb_real)6.5, (uwb_real)5.0, (uwb_real)1.2};
    int i;

    uwb_config_init(&cfg, ANCH, 6);
    uwb_ekf_init(&ekf, &cfg, UWB_MOTION_CV, (uwb_real)0.05); /* わざと鈍くする */
    g_seed = 5150UL;

    for (i = 0; i < 40; ++i) {
        uwb_meas m[6];
        make_meas(&cfg, here, m, 6, 0.02);
        uwb_ekf_update(&ekf, (uwb_real)(i * 0.1), m, 6, &fix);
    }
    /* いきなり瞬間移動させる。ゲートが全部弾くはず。 */
    for (i = 40; i < 80; ++i) {
        uwb_meas m[6];
        make_meas(&cfg, there, m, 6, 0.02);
        uwb_ekf_update(&ekf, (uwb_real)(i * 0.1), m, 6, &fix);
    }
    CHECK(fix.ok, "復帰後に ok が立っていない");
    CHECK(dist3(fix.p, there) < 1.0, "棺桶問題から復帰できていない (%.3f m)",
          dist3(fix.p, there));
}

/* ---- 上下がほぼ逆の解に入り込んだ EKF の復帰 (uwb_ekf.c の watch_round) ---- */

/* 実機で高さがマイナスのままになった配置。1.8 m 四方、1 台だけ高さ 1.0 m。 */
static uwb_anchor SQUARE[4] = {
    {"A1", {0.0, 0.0, 0.0}, 1, 0.0, 0.10, 0.0},
    {"A2", {0.0, 1.8, 0.0}, 1, 0.0, 0.10, 0.0},
    {"A3", {1.8, 1.8, 1.0}, 1, 0.0, 0.10, 0.0},
    {"A4", {1.8, 0.0, 0.0}, 1, 0.0, 0.10, 0.0}
};

typedef struct {
    double x, y;          /* 円運動の中心 */
    double radius, omega; /* 0 なら静止 */
    double z0, z1;        /* 3 秒に z0 から z1 へ動かし始める */
    double lift_s;        /* それにかける時間 [s] */
    double bias;          /* 全アンカー共通の距離のずれ (未校正のアンテナ遅延) */
    int    nlos;          /* 遮られるアンカー (-1 ならなし) */
    double nlos_extra;    /* 遮られて伸びる分 [m]。5 〜 15 秒の間 */
    double spike_prob;    /* 1 本ごとに 0 〜 3 m 長い外れ値が出る確率 */
} watch_case;

typedef struct {
    double max_err;       /* 10 秒以降の位置誤差の最大 [m] */
    double max_err_z;     /* 10 秒以降の高さ誤差の最大 [m] */
    double min_z, max_z;  /* 10 秒以降の z の範囲 */
    unsigned reseeds;
} watch_result;

/* ファームウェアと同じく、8.75 ms ごとに 1 本ずつ渡す (4 台で一巡 35 ms)。
 * watch が 0 なら見張りを切る。1 なら既定の時定数のまま。 */
static watch_result run_watch(const uwb_anchor *anchors, int n, const watch_case *c,
                              int watch, unsigned long seed)
{
    uwb_config cfg;
    uwb_ekf ekf;
    uwb_fix fix;
    watch_result r = {0.0, 0.0, 1e9, -1e9, 0};
    double t = 0.0;

    uwb_config_init(&cfg, anchors, n);
    uwb_ekf_init(&ekf, &cfg, UWB_MOTION_CV, (uwb_real)0.5);
    if (!watch) ekf.watch_tau = (uwb_real)0;
    g_seed = seed;

    while (t < 20.0) {
        int a;
        for (a = 0; a < n; ++a) {
            uwb_real truth[3];
            uwb_meas m;
            double ramp, d;

            t += 0.00875;
            ramp = t < 3.0 ? 0.0 : (t < 3.0 + c->lift_s ? (t - 3.0) / c->lift_s : 1.0);
            truth[0] = (uwb_real)(c->x + c->radius * cos(c->omega * t));
            truth[1] = (uwb_real)(c->y + c->radius * sin(c->omega * t));
            truth[2] = (uwb_real)(c->z0 + (c->z1 - c->z0) * ramp);

            d = dist3(truth, anchors[a].p) + c->bias + 0.02 * nrand();
            if (a == c->nlos && t > 5.0 && t < 15.0) d += c->nlos_extra;
            if (urand() < c->spike_prob) d += 3.0 * urand();

            m.anchor = a;
            m.value = (uwb_real)d;
            m.sigma = (uwb_real)0;
            m.quality = (uwb_real)-1;
            uwb_ekf_update(&ekf, (uwb_real)t, &m, 1, &fix);

            if (t > 10.0 && fix.ok) {
                double e = dist3(fix.p, truth), z = (double)fix.p[2];
                double ez = fabs(z - (double)truth[2]);
                if (e > r.max_err) r.max_err = e;
                if (ez > r.max_err_z) r.max_err_z = ez;
                if (z < r.min_z) r.min_z = z;
                if (z > r.max_z) r.max_z = z;
            }
        }
    }
    r.reseeds = ekf.reseeds;
    return r;
}

static void test_ekf_leaves_upside_down_solution(void)
{
    /* 低い所で起動してから持ち上げる。距離が一律 0.11 m 長い (未校正) と、
     * 起動時に負の側の解に入る。見張りが無ければ持ち上げても 0 付近か負に
     * 居座り、あれば正の側へ戻る。 */
    static const double raise[3] = {0.5, 0.8, 1.2};
    static const double lift[2] = {3.0, 0.5};   /* ゆっくり / 素早く */
    int i, j, k;

    for (i = 0; i < 3; ++i)
        for (j = 0; j < 2; ++j) {
            watch_case c = {0.8, 1.0, 0.0, 0.0, 0.05, 0.0, 0.0, 0.11, -1, 0.0, 0.0};
            c.z1 = raise[i];
            c.lift_s = lift[j];
            for (k = 0; k < 5; ++k) {
                watch_result off = run_watch(SQUARE, 4, &c, 0, 100UL + (unsigned long)k);
                watch_result on = run_watch(SQUARE, 4, &c, 1, 100UL + (unsigned long)k);
                CHECK(off.max_z < c.z1 - 0.4, "見張りなしで居座りが再現していない (z1=%.1f lift=%.1f max_z=%.3f)",
                      c.z1, c.lift_s, off.max_z);
                CHECK(on.min_z > 0.0, "負の側に居座ったまま (z1=%.1f lift=%.1f min_z=%.3f)",
                      c.z1, c.lift_s, on.min_z);
                /* 未校正なので高めに出る分は残る */
                CHECK(on.max_err_z < 0.45, "高さの誤差が大きい (z1=%.1f lift=%.1f err=%.3f)",
                      c.z1, c.lift_s, on.max_err_z);
                CHECK(on.reseeds >= 1 && on.reseeds <= 2, "組み直しの回数がおかしい (%u)", on.reseeds);
            }
        }
}

static void test_ekf_keeps_tag_below_the_anchors(void)
{
    /* アンカーより本当に低いタグは、負のまま返すこと。高い所から下げても
     * 追いつくこと。 */
    static const double start[2] = {-0.5, 0.5};
    int i;
    for (i = 0; i < 2; ++i) {
        watch_case c = {0.8, 1.0, 0.0, 0.0, 0.0, -0.5, 3.0, 0.11, -1, 0.0, 0.0};
        watch_result r;
        c.z0 = start[i];
        r = run_watch(SQUARE, 4, &c, 1, 7UL);
        CHECK(r.max_z < 0.0, "低いタグが正の側に出た (z0=%.1f max_z=%.3f)", c.z0, r.max_z);
        CHECK(r.max_err_z < 0.35, "低いタグの高さの誤差が大きい (z0=%.1f err=%.3f)", c.z0, r.max_err_z);
    }
}

static void test_ekf_does_not_reseed_needlessly(void)
{
    int a;

    /* 正常に動いているタグ: 校正の有無によらず 1 度も組み直さない */
    for (a = 0; a < 2; ++a) {
        watch_case c = {0.9, 0.9, 0.5, 1.5, 0.6, 0.9, 3.0, 0.0, -1, 0.0, 0.0};
        watch_result r;
        c.bias = a ? 0.11 : 0.0;
        r = run_watch(SQUARE, 4, &c, 1, 21UL);
        CHECK(r.reseeds == 0, "正常なのに組み直した (bias=%.2f, %u 回)", c.bias, r.reseeds);
    }
    /* 1 台が 10 秒遮られ続ける (1 m 長い): 棄却で足り、組み直さない */
    for (a = 0; a < 6; ++a) {
        watch_case c = {4.0, 3.0, 1.0, 0.5, 1.2, 1.2, 3.0, 0.05, 0, 1.0, 0.0};
        watch_result r;
        c.nlos = a;
        r = run_watch(ANCH, 6, &c, 1, 31UL);
        CHECK(r.reseeds == 0, "A%d の遮蔽で組み直した (%u 回)", a, r.reseeds);
        CHECK(r.max_err < 0.4, "A%d の遮蔽で位置が崩れた (%.3f m)", a, r.max_err);
    }
    {
        watch_case c = {0.8, 1.0, 0.0, 0.0, 0.6, 0.6, 3.0, 0.05, 2, 1.0, 0.0};
        watch_result r = run_watch(SQUARE, 4, &c, 1, 41UL);
        CHECK(r.reseeds == 0, "4 台のうち高い 1 台の遮蔽で組み直した (%u 回)", r.reseeds);
        CHECK(r.min_z > 0.0, "4 台のうち高い 1 台の遮蔽で負の側に出た (%.3f)", r.min_z);
    }
    /* 20 本に 1 本の外れ値: 単発では動かない */
    for (a = 0; a < 5; ++a) {
        watch_case c = {0.9, 0.9, 0.4, 0.7, 0.8, 0.8, 3.0, 0.0, -1, 0.0, 0.05};
        watch_result r = run_watch(SQUARE, 4, &c, 1, 51UL + (unsigned long)a);
        CHECK(r.reseeds <= 1, "外れ値で組み直しが続いた (%u 回)", r.reseeds);
        CHECK(r.max_err < 0.4, "外れ値で位置が崩れた (%.3f m)", r.max_err);
    }
}

static void test_ekf_does_not_reseed_on_coplanar_anchors(void)
{
    /* 全部同じ高さなら、上下の解の良さは同じ。比べて飛び移らないこと。 */
    uwb_anchor flat[4];
    watch_case c = {0.8, 1.0, 0.0, 0.0, 0.05, 0.8, 3.0, 0.11, -1, 0.0, 0.0};
    watch_result r;
    memcpy(flat, SQUARE, sizeof(SQUARE));
    flat[2].p[2] = (uwb_real)0;
    r = run_watch(flat, 4, &c, 1, 61UL);
    CHECK(r.reseeds == 0, "同一平面の配置で組み直した (%u 回)", r.reseeds);
}

static void test_no_nan_on_degenerate_input(void)
{
    /* 一直線に並べる = 3 次元では解けない配置。NaN を返さず ok=0 で返ること。 */
    static uwb_anchor line[5] = {
        {"L0", {0.0, 0.0, 0.0}, 1, 0.0, 0.08, 0.0},
        {"L1", {1.0, 0.0, 0.0}, 1, 0.0, 0.08, 0.0},
        {"L2", {2.0, 0.0, 0.0}, 1, 0.0, 0.08, 0.0},
        {"L3", {3.0, 0.0, 0.0}, 1, 0.0, 0.08, 0.0},
        {"L4", {4.0, 0.0, 0.0}, 1, 0.0, 0.08, 0.0}
    };
    uwb_config cfg;
    uwb_meas m[5];
    uwb_fix fix;
    int i, k;

    uwb_config_init(&cfg, line, 5);
    for (i = 0; i < 5; ++i) {
        m[i].anchor = i;
        m[i].value = (uwb_real)2.0;
        m[i].sigma = (uwb_real)0;
        m[i].quality = (uwb_real)-1;
    }
    uwb_solve_lv2(&cfg, m, 5, &fix);
    for (k = 0; k < 3; ++k)
        CHECK(fix.p[k] == fix.p[k], "退化入力で NaN が出た (p[%d])", k);

    /* 全部同じ点 = 完全に退化 */
    for (i = 0; i < 5; ++i) { m[i].value = (uwb_real)0; }
    uwb_solve_lv2(&cfg, m, 5, &fix);
    for (k = 0; k < 3; ++k)
        CHECK(fix.p[k] == fix.p[k], "ゼロ距離で NaN が出た (p[%d])", k);
}

static void test_antenna_delay_and_quality(void)
{
    uwb_anchor delayed[6];
    uwb_config cfg;
    uwb_meas m[6];
    uwb_fix fix;
    uwb_real truth[3] = {(uwb_real)3.1, (uwb_real)2.4, (uwb_real)1.2};
    int i;

    memcpy(delayed, ANCH, sizeof(ANCH));
    for (i = 0; i < 6; ++i) delayed[i].antenna_delay_m = (uwb_real)0.25;

    uwb_config_init(&cfg, delayed, 6);
    /* 実測は 25 cm 長く出る。アンカー側に遅延を持たせてあるので相殺されるはず。 */
    for (i = 0; i < 6; ++i) {
        m[i].anchor = i;
        m[i].value = (uwb_real)(dist3(truth, delayed[i].p) + 0.25);
        m[i].sigma = (uwb_real)0;
        m[i].quality = (uwb_real)-1;
    }
    CHECK(uwb_solve_lv2(&cfg, m, 6, &fix) && fix.ok, "遅延つきで解けない");
    CHECK(dist3(fix.p, truth) < TOL_EXACT, "アンテナ遅延が補正されていない (%.4f m)",
          dist3(fix.p, truth));

    /* 品質値が低いと sigma が膨らみ、共分散が大きくなる */
    {
        uwb_fix low;
        for (i = 0; i < 6; ++i) m[i].quality = (uwb_real)0.0;
        CHECK(uwb_solve_lv2(&cfg, m, 6, &low) && low.ok, "品質値つきで解けない");
        CHECK(low.sigma > fix.sigma, "品質が低いのに sigma が増えていない");
    }
}

static void test_version_matches_python(void)
{
    CHECK(strcmp(uwb_version(), "0.1.0") == 0, "バージョンが違う: %s", uwb_version());
}

/* ------------------------------------------------------------------ */

int main(void)
{
    printf("uwb_loc C 版のテスト (%s)\n",
           UWB_REAL_IS_FLOAT ? "float" : "double");
    printf("----------------------------------------------------------\n");

    test_version_matches_python();
    test_exact_when_noiseless();
    test_minimum_anchor_count();
    test_beck_beats_lls_on_noise();
    test_lv2_resists_one_nlos();
    test_outlier_is_excluded();
    test_2d_mode();
    test_coplanar_is_detected();
    test_gdop_and_crlb();
    test_sym_eig_vectors();
    test_ekf_tracks_a_moving_tag();
    test_ekf_bootstraps_from_one_range_at_a_time();
    test_ekf_bootstrap_dim_plus2_fires_immediately();
    test_ekf_bootstraps_three_anchor_2d_one_cycle();
    test_ekf_bootstraps_four_anchor_3d_one_cycle();
    test_ekf_bootstrap_rescues_with_one_anchor_occluded();
    test_ekf_bootstrap_stays_uninitialized_with_only_two_anchors();
    test_ekf_recovers_from_gate_lockout();
    test_ekf_leaves_upside_down_solution();
    test_ekf_keeps_tag_below_the_anchors();
    test_ekf_does_not_reseed_needlessly();
    test_ekf_does_not_reseed_on_coplanar_anchors();
    test_no_nan_on_degenerate_input();
    test_antenna_delay_and_quality();

    printf("----------------------------------------------------------\n");
    if (g_fail == 0) {
        printf("OK  %d 件すべて通った\n", g_run);
        return 0;
    }
    printf("NG  %d / %d 件が失敗\n", g_fail, g_run);
    return 1;
}
