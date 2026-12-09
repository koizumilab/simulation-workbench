#!/usr/bin/env python3
"""DEM の無次元数・基準式。サブコマンド:
  inertial   慣性数 I = γ̇ d sqrt(rho/p)（GDR MiDi 2004）。rho は粒子材料密度
  stiffness  剛性数 κ = (E*/p)^(2/3)（Hertz）、E* = E/(2(1-nu^2))（同材料）。要確認: 剛体極限の閾値は文献依存
  beverloo   Beverloo 流量 W = C rho_b sqrt(g) (D0 - k d)^(5/2) [kg/s]（C≈0.55–0.65, k≈1.3–1.5 は球の典型値）
  overlap    重なり率 δ/d_min の判定
"""
import argparse
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import simcheck as sc  # noqa: E402


def inertial_number(gamma_dot, d, rho, p):
    return gamma_dot * d * math.sqrt(rho / p)


def regime(I, qs_max, dense_max):
    if I < qs_max:
        return f"準静的 (I < {qs_max:g})"
    if I < dense_max:
        return f"密な流れ ({qs_max:g} <= I < {dense_max:g})"
    return f"衝突流 (I >= {dense_max:g})"


def stiffness_number(E, nu, p):
    Es = E / (2.0 * (1.0 - nu ** 2))
    return (Es / p) ** (2.0 / 3.0)


def beverloo(D0, d, rho_b, C=0.58, k=1.4, g=9.81, dim3=True):
    """dim3: 円形開口 (指数 5/2)。False は 2D スロット (指数 3/2)。"""
    ex = 2.5 if dim3 else 1.5
    return C * rho_b * math.sqrt(g) * (D0 - k * d) ** ex


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sp = p.add_subparsers(dest="cmd", required=True)
    s = sp.add_parser("inertial")
    s.add_argument("--rate", type=float, help="せん断速度 γ̇ [1/s]")
    s.add_argument("--velocity", type=float, help="載荷/壁速度 [m/s]（--height と併用で γ̇=v/h）")
    s.add_argument("--height", type=float)
    s.add_argument("--d", type=float, required=True, help="平均粒径 [m]")
    s.add_argument("--rho", type=float, required=True, help="粒子密度 [kg/m3]")
    s.add_argument("--p", type=float, required=True, help="拘束圧 [Pa]")
    s.add_argument("--csv", metavar="FILE", help="rate, I を CSV に書き出す（ガードレール builtin phys.regime 用）")
    sc.add_threshold_args(s)
    s = sp.add_parser("stiffness")
    s.add_argument("--E", type=float, required=True)
    s.add_argument("--nu", type=float, required=True)
    s.add_argument("--p", type=float, required=True)
    s = sp.add_parser("beverloo")
    s.add_argument("--D0", type=float, required=True, help="開口径 [m]")
    s.add_argument("--d", type=float, required=True, help="粒径 [m]")
    s.add_argument("--rho-bulk", type=float, required=True, help="かさ密度 [kg/m3]")
    s.add_argument("--C", type=float, default=0.58)
    s.add_argument("--k", type=float, default=1.4)
    s.add_argument("--g", type=float, default=9.81)
    s.add_argument("--slot", action="store_true", help="2D スロット（指数 3/2、単位 kg/s/m）")
    s = sp.add_parser("overlap")
    s.add_argument("--delta", type=float, required=True, help="重なり [m]")
    s.add_argument("--d", type=float, required=True, help="接触する小さい方の粒径 [m]")
    s.add_argument("--max-pct", type=float, help="最大重なり許容 [%%]（既定: thresholds.json V1.overlap_max_pct）")
    sc.add_threshold_args(s)
    a = p.parse_args(argv)
    th = sc.load_thresholds(sc.locate(__file__, "thresholds.json"), None, getattr(a, "threshold", []))
    if a.cmd == "inertial":
        rate = a.rate if a.rate is not None else (a.velocity / a.height if a.velocity and a.height else None)
        if rate is None:
            sc.bad_input("--rate か --velocity と --height が必要")
        I = inertial_number(rate, a.d, a.rho, a.p)
        if a.csv:
            import dem_common as dc
            dc.write_csv(a.csv, ["rate", "I"], [[rate, I]])
        print(f"γ̇ = {rate:.6g} 1/s,  I = {I:.4g}  → {regime(I, th['V5.inertial_number_max'], th['V5.inertial_dense_max'])}")
    elif a.cmd == "stiffness":
        print(f"κ = (E*/p)^(2/3) = {stiffness_number(a.E, a.nu, a.p):.4g}")
    elif a.cmd == "beverloo":
        if a.D0 <= a.k * a.d:
            sc.bad_input("D0 <= k d: 式の適用外（閉塞）")
        W = beverloo(a.D0, a.d, a.rho_bulk, a.C, a.k, a.g, not a.slot)
        print(f"W = {W:.6g} {'kg/s/m' if a.slot else 'kg/s'}  (D0/d = {a.D0 / a.d:.3g})")
    elif a.cmd == "overlap":
        pct = 100.0 * a.delta / a.d
        lim = a.max_pct if a.max_pct is not None else th["V1.overlap_max_pct"]
        ok = pct <= lim
        print(f"δ/d = {pct:.4g} %  → {'OK' if ok else 'NG'} (<= {lim:g} %)")
        return 0 if ok else 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
