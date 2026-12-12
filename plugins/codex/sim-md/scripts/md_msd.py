#!/usr/bin/env python3
"""MSD(t) の線形域フィットから拡散係数 D = slope/(2d) を求める（V3/analyze）。Yeh–Hummer 補正も出せる。

  uv run python scripts/md_msd.py msd.xvg --tunit ps --lunit nm [--fit-range 10 100] [--dim 3] \\
      [--temp 300 --eta 0.85 --box 3.1]

- 入力: 時間列と MSD 列（既定 0, 1）。gmx msd の `-o msd.xvg`（ps, nm^2）や LAMMPS の fix ave/time 出力の CSV。
- 既定のフィット窓は t_max の 10%–50%（後半は平均が少なく雑音大）。--fit-range で時間（入力単位）指定。
- 窓内の log-log 傾き（拡散域=1）を表示。V3.msd_loglog_slope_min/max（references/type/thresholds.json、--threshold で上書き）外なら警告（弾道/亜拡散域の混入）。
- 窓の前半/後半での D の差を感度として表示。--eta は mPa·s、--box は箱長（--lunit 単位）。
"""
import argparse
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import simcheck as sc  # noqa: E402
import simwb  # noqa: E402
import md_common as c  # noqa: E402

T_S = {"fs": 1e-15, "ps": 1e-12, "ns": 1e-9}
L_M = {"A": 1e-10, "nm": 1e-9}
KB_SI = 1.380649e-23
XI = 2.837297  # 立方セル（Yeh–Hummer 2004）


def fit(t, y, lo, hi):
    pts = [(a, b) for a, b in zip(t, y) if lo <= a <= hi]
    if len(pts) < 5:
        sc.bad_input(f"窓 [{lo:g}, {hi:g}] の点が少なすぎます（{len(pts)}）")
    x, z = zip(*pts)
    return c.linfit(list(x), list(z)), len(pts)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("file")
    ap.add_argument("--t-col", default="0")
    ap.add_argument("--msd-col", default="1")
    ap.add_argument("--tunit", choices=list(T_S), required=True)
    ap.add_argument("--lunit", choices=list(L_M), required=True, help="MSD の長さ単位（MSD は lunit^2）")
    ap.add_argument("--dim", type=int, default=3)
    ap.add_argument("--fit-range", type=float, nargs=2, metavar=("TMIN", "TMAX"))
    ap.add_argument("--temp", type=float)
    ap.add_argument("--eta", type=float, help="粘度 mPa·s（Yeh–Hummer 補正用）")
    ap.add_argument("--box", type=float, help="箱長（lunit、立方体）")
    sc.add_threshold_args(ap)
    a = ap.parse_args()
    th = sc.load_thresholds(sc.locate(__file__, "thresholds.json"), None, a.threshold)

    t = simwb.load_series(a.file, a.t_col)
    y = simwb.load_series(a.file, a.msd_col)
    tmax = max(t)
    lo, hi = a.fit_range or (0.1 * tmax, 0.5 * tmax)
    (s, ic, se, r2, _), n = fit(t, y, lo, hi)
    mid = 0.5 * (lo + hi)
    (s1, *_), _ = fit(t, y, lo, mid)
    (s2, *_), _ = fit(t, y, mid, hi)
    pos = [(a_, b) for a_, b in zip(t, y) if lo <= a_ <= hi and a_ > 0 and b > 0]
    lx, ly = [math.log(p[0]) for p in pos], [math.log(p[1]) for p in pos]
    alpha = c.linfit(lx, ly)[0]
    f = L_M[a.lunit] ** 2 / T_S[a.tunit]
    k = 1.0 / (2 * a.dim)
    d = s * k * f
    print(f"窓 [{lo:g}, {hi:g}] {a.tunit}  n={n}  R2={r2:.4f}  log-log 傾き={alpha:.2f}")
    ka, kb = "V3.msd_loglog_slope_min", "V3.msd_loglog_slope_max"
    if not th[ka] <= alpha <= th[kb]:
        print(f"警告: log-log 傾きが範囲外（{th.fmt(ka, kb)}）。窓を拡散域に取り直す")
    print(f"D = {d:.5g} m^2/s = {d * 1e4:.5g} cm^2/s   (フィット SE naive: ±{se * k * f:.2g} m^2/s)")
    print(f"窓前半 D={s1 * k * f:.4g} / 後半 D={s2 * k * f:.4g} m^2/s  （差が大きければ窓・長さ不足）")
    if a.temp and a.eta and a.box:
        dd = KB_SI * a.temp * XI / (6 * math.pi * a.eta * 1e-3 * a.box * L_M[a.lunit])
        print(f"Yeh–Hummer: ΔD = {dd:.4g} m^2/s → D_inf = {d + dd:.5g} m^2/s ({(d + dd) * 1e4:.5g} cm^2/s)")
        print("注: 立方セル・水など η が既知の系。η は同じ力場/温度の値を使う")


if __name__ == "__main__":
    main()
