#!/usr/bin/env python3
"""平板/管の摩擦相関から第 1 セル高さを見積もる（input）。概算（実測と 2 倍程度ずれうる）。必ず実行後に yPlus で確認する。
  平板(flat): Cf = 0.026 Re_L^(-1/7)（Re は代表長さ L）, δ = 0.37 L Re_L^(-1/5)
  管(pipe):   Cf = 0.079 Re_D^(-1/4)（Fanning, Re は水力直径 D）, δ = D/2
  u_tau = U sqrt(Cf/2), y = y+ ν/u_tau（壁からセル中心までの距離）, 第 1 セル高さ Δy = 2y

  uv run python scripts/cfd_yplus.py --U 10 --L 1 --nu 1.5e-5 --yplus 1 [--growth 1.2] [--kind flat|pipe]
  uv run python scripts/cfd_yplus.py --U 10 --L 1 --nu 1.5e-5 --dy 7e-5     # 逆算: 第 1 セル高さ -> y+
nu の代わりに --rho と --mu も可。
"""
import argparse
import math
import sys


def estimate(U, L, nu, kind="flat"):
    Re = U * L / nu
    if kind == "flat":
        cf = 0.026 * Re ** (-1.0 / 7.0)
        delta = 0.37 * L * Re ** (-0.2)
    else:
        cf = 0.079 * Re ** (-0.25)
        delta = L / 2.0
    u_tau = U * math.sqrt(cf / 2.0)
    return Re, cf, u_tau, delta


def n_layers(dy, growth, delta):
    """第 1 層 dy, 成長率 growth の等比数列の総厚が delta に達する層数。"""
    if growth <= 1.0:
        return delta / dy
    return math.log(1.0 + delta * (growth - 1.0) / dy) / math.log(growth)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--U", type=float, required=True)
    ap.add_argument("--L", type=float, required=True, help="平板: 流れ方向長さ / 管: 水力直径")
    ap.add_argument("--nu", type=float)
    ap.add_argument("--rho", type=float)
    ap.add_argument("--mu", type=float)
    ap.add_argument("--kind", choices=("flat", "pipe"), default="flat")
    ap.add_argument("--yplus", type=float, default=1.0)
    ap.add_argument("--growth", type=float, default=1.2)
    ap.add_argument("--dy", type=float, help="第 1 セル高さ（指定時は y+ を逆算）")
    a = ap.parse_args()
    nu = a.nu if a.nu else (a.mu / a.rho if a.mu and a.rho else None)
    if not nu:
        sys.exit("--nu または --rho と --mu が必要")
    Re, cf, ut, delta = estimate(a.U, a.L, nu, a.kind)
    print(f"Re={Re:.6g}  Cf={cf:.5g}  u_tau={ut:.5g} m/s  delta≈{delta:.5g} m  ({a.kind})")
    if a.dy:
        print(f"第 1 セル高さ {a.dy:g} m -> y+ ≈ {a.dy / 2 * ut / nu:.4g}（セル中心基準）")
        return
    y = a.yplus * nu / ut
    dy = 2.0 * y
    print(f"目標 y+={a.yplus:g}: セル中心 y={y:.5g} m, 第 1 セル高さ Δy={dy:.5g} m")
    print(f"成長率 {a.growth:g} で境界層厚 delta を覆う層数 ≈ {n_layers(dy, a.growth, delta):.1f}")
    print("注意: 壁関数(y+ 30–300)・低 Re(y+≈1)のどちらかに揃え、実行後に yPlus で確認する")


if __name__ == "__main__":
    main()
