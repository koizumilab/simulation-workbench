#!/usr/bin/env python3
"""NVE（または保存量 Conserved-En./econserve）のエネルギードリフトを線形フィットで評価する（V2/V5）。

  uv run python scripts/md_drift.py nve.csv --t-col Time --e-col TotEng --tunit ps \\
      --eunit kcal/mol --natoms 4000 --temp 300 [--ke-col KinEng] [--threshold V2.energy_drift_kt_per_ns_dof=0.01]

--tunit step の場合は --dt-fs（1 step の fs）が必要。残差の自己相関で SE を補正（g）。
判定閾値 V2.energy_drift_kt_per_ns_dof は references/type/thresholds.json（--temp 指定時のみ判定、超過で exit 1、入力不正は exit 2）。
出力: 傾き（エネルギー単位/ns）、meV/atom/ns、kT/ns/自由度（--temp 指定時）、揺らぎ比（--ke-col 指定時）。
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

TO_NS = {"fs": 1e-6, "ps": 1e-3, "ns": 1.0}


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("file")
    ap.add_argument("--t-col", default="0")
    ap.add_argument("--e-col", required=True)
    ap.add_argument("--tunit", choices=["fs", "ps", "ns", "step"], required=True)
    ap.add_argument("--dt-fs", type=float, help="tunit=step のとき 1 step の fs")
    ap.add_argument("--eunit", choices=list(c.KB), required=True, help="エネルギー単位（モル当たり or eV）")
    ap.add_argument("--natoms", type=int, required=True)
    ap.add_argument("--ndof", type=int, help="自由度（既定 3N-3）")
    ap.add_argument("--temp", type=float, help="温度 K（kT 換算用）")
    ap.add_argument("--ke-col", help="運動エネルギー列（揺らぎ比用）")
    ap.add_argument("--skip", type=float, default=0.0, help="先頭を除く割合 0-1")
    sc.add_threshold_args(ap)
    a = ap.parse_args()

    th = sc.load_thresholds(sc.locate(__file__, "thresholds.json"), None, a.threshold)
    def col(k):
        x = simwb.load_series(a.file, k)
        return x[int(len(x) * a.skip):]

    tt, e = col(a.t_col), col(a.e_col)
    if len(e) < 10:
        sc.bad_input("データ点が少なすぎます")
    if a.tunit == "step":
        if not a.dt_fs:
            sc.bad_input("--tunit step には --dt-fs が必要")
        scale = a.dt_fs * 1e-6
    else:
        scale = TO_NS[a.tunit]
    t = [x * scale for x in tt]
    slope, _, se, r2, res = c.linfit(t, e)
    g = simwb.stat_ineff(res)
    se_g = se * math.sqrt(g)
    ndof = a.ndof or 3 * a.natoms - 3
    span = t[-1] - t[0]
    print(f"N={len(e)} 区間 {span:.4g} ns  R2={r2:.3f}  g(残差)={g:.1f}")
    print(f"drift = {slope:.5g} ± {se_g:.2g} {a.eunit}/ns （全系）")
    mev = slope / a.natoms * c.TO_MEV[a.eunit]
    print(f"        = {mev:.5g} ± {se_g / a.natoms * c.TO_MEV[a.eunit]:.2g} meV/atom/ns")
    verdict = None
    if a.temp:
        kt = c.KB[a.eunit] * a.temp
        d = slope / kt / ndof
        print(f"        = {d:.4g} ± {se_g / kt / ndof:.2g} kT/ns/dof  (ndof={ndof}, kT={kt:.5g} {a.eunit})")
        key = "V2.energy_drift_kt_per_ns_dof"
        verdict = abs(d) < th[key]
        print(f"|drift| {'<' if verdict else '>='} {th.fmt(key)} → {'pass' if verdict else 'fail'}")
    else:
        print("--temp 未指定のため kT 基準の判定は省略（unknown）")
    if a.ke_col:
        sd_e = statistics.stdev(res)
        sd_k = statistics.stdev(col(a.ke_col))
        print(f"揺らぎ比 sd(E 残差)/sd(KE) = {sd_e / sd_k:.3g}  （≪1 が目安）")
    if verdict is False:
        sys.exit(1)


if __name__ == "__main__":
    main()
