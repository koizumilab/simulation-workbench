#!/usr/bin/env python3
"""メッシュ水準の代表格子幅 h=(V/N)^(1/d) を計算し、simwb.py gci のコマンドを出力する（V2）。

  uv run python scripts/fem_mesh_h.py --vol 100 --dim 2 --n 400 1600 6400 --phi 3.21 3.12 3.09 --order 2 --qoi stress
  uv run python scripts/fem_mesh_h.py --vol 100 --dim 3 --inp m1.inp m2.inp m3.inp --phi ...   # Abaqus/CalculiX .inp の *ELEMENT 数を数える
N は要素数（高次要素は節点数/自由度で定義する流儀もある。使った定義を README に記録）。
--phi と --n（--inp）は同じ順序で渡す。内部で細→粗に並べ替える。
"""
import argparse
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import simcheck as sc  # noqa: E402


def count_inp(path):
    n, on, cont = 0, False, False
    with open(path, errors="replace") as f:
        for line in f:
            s = line.strip()
            if s.startswith("*") and not s.startswith("**"):
                on = s.upper().startswith("*ELEMENT") and "OUTPUT" not in s.upper()
                cont = False
                continue
            if on and s and not s.startswith("**"):
                if not cont:
                    n += 1
                cont = s.endswith(",")
    return n


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--vol", type=float, required=True, help="領域の体積（2D は面積、1D は長さ）")
    ap.add_argument("--dim", type=int, choices=[1, 2, 3], required=True)
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--n", type=float, nargs="+")
    g.add_argument("--inp", nargs="+")
    ap.add_argument("--phi", type=float, nargs="+")
    ap.add_argument("--p-theory", type=float)
    ap.add_argument("--order", type=int, help="要素次数 p（--qoi と併用）")
    ap.add_argument("--qoi", choices=["disp", "stress"], help="disp: 理論次数 p+1 / stress: p")
    a = ap.parse_args()
    ns = a.n if a.n else [float(count_inp(p)) for p in a.inp]
    if a.phi and len(a.phi) != len(ns):
        sc.bad_input("--phi と水準数が不一致")
    if a.p_theory is None and a.order and a.qoi:
        a.p_theory = a.order + 1 if a.qoi == "disp" else a.order
    hs = [(a.vol / n) ** (1.0 / a.dim) for n in ns]
    idx = sorted(range(len(ns)), key=lambda i: hs[i])
    print(f"{'level':>5} {'N':>12} {'h':>12} {'r(next/this)':>13}" + (f" {'phi':>14}" if a.phi else ""))
    for k, i in enumerate(idx):
        r = hs[idx[k + 1]] / hs[i] if k + 1 < len(idx) else None
        print(f"{k + 1:>5} {ns[i]:>12.6g} {hs[i]:>12.6g} {(f'{r:.3f}' if r else '-'):>13}"
              + (f" {a.phi[i]:>14.8g}" if a.phi else ""))
        if r is not None and r < 1.3:
            print(f"# 警告: 水準 {k + 1}→{k + 2} の細分化比 r={r:.3f} < 1.3（GCI が不安定）")
    if a.phi and len(idx) >= 3:
        print("# simwb.py gci（連続 3 水準ごと。細→粗）")
        for k in range(len(idx) - 2):
            t = idx[k:k + 3]
            cmd = (f"uv run python scripts/simwb.py gci --phi {' '.join(f'{a.phi[i]:.10g}' for i in t)}"
                   f" --h {' '.join(f'{hs[i]:.6g}' for i in t)}")
            if a.p_theory:
                cmd += f" --p-theory {a.p_theory:g}"
            print(cmd)
    elif a.phi:
        print("# GCI には 3 水準以上が必要")


if __name__ == "__main__":
    main()
