#!/usr/bin/env python3
"""入口の乱流量（k, ε, ω）と Re の見積もり（input）。
  k = 1.5 (U I)^2,  ε = Cμ^0.75 k^1.5 / l,  ω = sqrt(k) / (Cμ^0.25 l)（= ε/(Cμ k)）,  Cμ = 0.09
  l: --l で直接指定、または --Dh から l = 0.07 Dh（管・ダクトの慣用）。
  --nut-ratio を与えると l の代わりに ν_t/ν から ε = Cμ k²/(ν_t) を使う。

  uv run python scripts/cfd_turb.py --U 10 --I 0.05 --l 0.01 [--nu 1.5e-5 --L 1]
"""
import argparse
import math
import sys

CMU = 0.09


def kepsomega(U, I, l=None, nut_ratio=None, nu=None):
    k = 1.5 * (U * I) ** 2
    if l is not None:
        eps = CMU ** 0.75 * k ** 1.5 / l
    else:
        eps = CMU * k * k / (nut_ratio * nu)
    return k, eps, eps / (CMU * k)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--U", type=float, required=True)
    ap.add_argument("--I", type=float, required=True, help="乱流強度（0.05 = 5%%）")
    ap.add_argument("--l", type=float)
    ap.add_argument("--Dh", type=float)
    ap.add_argument("--nut-ratio", type=float)
    ap.add_argument("--nu", type=float)
    ap.add_argument("--L", type=float, help="代表長さ（Re 用）")
    a = ap.parse_args()
    l = a.l if a.l else (0.07 * a.Dh if a.Dh else None)
    if l is None and not (a.nut_ratio and a.nu):
        sys.exit("--l, --Dh, または --nut-ratio と --nu のいずれかが必要")
    k, eps, om = kepsomega(a.U, a.I, l, a.nut_ratio, a.nu)
    print(f"k={k:.6g} m2/s2  epsilon={eps:.6g} m2/s3  omega={om:.6g} 1/s  (Cmu={CMU})")
    if a.nu and a.L:
        print(f"Re={a.U * a.L / a.nu:.6g}")


if __name__ == "__main__":
    main()
