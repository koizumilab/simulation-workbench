#!/usr/bin/env python3
"""NVT/NPT のアンサンブル整合を簡易検査する（V5）: 温度の平均・揺らぎ、圧力の平均。

  uv run python scripts/md_ensemble.py thermo.csv --temp-col Temp --target-T 300 --natoms 4000 \\
      [--press-col Press --target-P 1.0] [--skip 0.2] [--threshold KEY=VALUE]

- 正準分布: σ_T/<T> = sqrt(2/Ndof)。比 sd/期待値 が 1 から外れる（Berendsen 熱浴は小さくなる）なら熱浴を疑う。
- 平均の SE は統計的非効率 g で補正。--skip は先頭除去割合（平衡化）。
- 閾値（references/type/thresholds.json）: V5.temp_mean_dev_se_max, V5.temp_fluct_ratio_tol_floor, V5.temp_fluct_ratio_n_sigma, V3.n_eff_min。
- 終了コード: 平均 T が目標から閾値 SE 超、または揺らぎ比が不整合なら 1。入力不正は 2。
"""
import argparse
import math
import statistics
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import simcheck as sc  # noqa: E402
import simwb  # noqa: E402
import md_common as c  # noqa: E402


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("file")
    ap.add_argument("--temp-col", required=True)
    ap.add_argument("--target-T", type=float, required=True)
    ap.add_argument("--natoms", type=int)
    ap.add_argument("--ndof", type=int, help="自由度（既定 3N-3）")
    ap.add_argument("--press-col")
    ap.add_argument("--target-P", type=float)
    ap.add_argument("--skip", type=float, default=0.0)
    sc.add_threshold_args(ap)
    a = ap.parse_args()
    th = sc.load_thresholds(sc.locate(__file__, "thresholds.json"), None, a.threshold)
    if not (a.natoms or a.ndof):
        sc.bad_input("--natoms か --ndof が必要")
    ndof = a.ndof or 3 * a.natoms - 3
    bad = False

    def stats(col):
        x = simwb.load_series(a.file, col)
        x = x[int(len(x) * a.skip):]
        g = simwb.stat_ineff(x)
        return x, statistics.fmean(x), statistics.stdev(x), g, statistics.stdev(x) * math.sqrt(g / len(x))

    x, m, sd, g, se = stats(a.temp_col)
    neff = len(x) / g
    exp_sd = m * math.sqrt(2.0 / ndof)
    ratio = sd / exp_sd
    kf, kn = "V5.temp_fluct_ratio_tol_floor", "V5.temp_fluct_ratio_n_sigma"
    tol = max(th[kf], th[kn] / math.sqrt(2 * neff))
    print(f"T: mean={m:.5g} ± {se:.2g} (目標 {a.target_T:g}, 差 {(m - a.target_T) / se:+.1f} SE)  N_eff={neff:.0f}")
    print(f"T 揺らぎ: sd={sd:.4g}  正準期待 {exp_sd:.4g}  比={ratio:.3f}  (許容 ±{tol:.2f}; {th.fmt(kf, kn)})")
    ks = "V5.temp_mean_dev_se_max"
    if neff < th["V3.n_eff_min"]:
        print(f"注意: N_eff={neff:.0f} < {th.fmt('V3.n_eff_min')}（標本不足。判定の信頼性が低い）")
    if abs(m - a.target_T) > th[ks] * se:
        bad = True
        print(f"NG: 平均温度が目標とずれている（{th.fmt(ks)}。熱浴・自由度・未平衡）")
    if abs(ratio - 1) > tol:
        bad = True
        print("NG: 揺らぎが正準分布と不整合（熱浴の種類・時定数・ndof を確認。NVE では対象外）")
    if a.press_col:
        _, pm, psd, pg, pse = stats(a.press_col)
        line = f"P: mean={pm:.5g} ± {pse:.2g} sd={psd:.4g}"
        if a.target_P is not None:
            line += f"  (目標 {a.target_P:g}, 差 {(pm - a.target_P) / pse:+.1f} SE)"
        print(line)
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()
