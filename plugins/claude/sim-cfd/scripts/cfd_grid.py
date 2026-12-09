#!/usr/bin/env python3
"""格子水準の代表格子幅 h=(V/N)^(1/d) と細分化比 r を出し、simwb.py gci のコマンドを生成する（V2）。

  uv run python scripts/cfd_grid.py --cells 125000 1000000 8000000 --dim 3 [--volume V] [--phi f_coarse f_med f_fine]
--cells は粗→細でも細→粗でもよい（出力は細→粗に並べ替える）。
"""
import argparse
import sys


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--cells", type=float, nargs="+", required=True)
    ap.add_argument("--dim", type=int, choices=(2, 3), default=3)
    ap.add_argument("--volume", type=float, default=1.0, help="領域の体積（2D は面積）。省略で h は相対値")
    ap.add_argument("--phi", type=float, nargs="+", help="QoI（--cells と同じ順）。指定時は gci コマンドを出す")
    ap.add_argument("--p-theory", type=float, default=2.0)
    a = ap.parse_args()
    if len(a.cells) < 2 or (a.phi and len(a.phi) != len(a.cells)):
        sys.exit("--cells は 2 水準以上、--phi は --cells と同数")
    order = sorted(range(len(a.cells)), key=lambda i: -a.cells[i])  # 細(セル多)→粗
    cells = [a.cells[i] for i in order]
    h = [(a.volume / n) ** (1.0 / a.dim) for n in cells]
    print(f"{'level':>5} {'cells':>12} {'h':>12} {'r(to finer)':>12}")
    for k, (n, hk) in enumerate(zip(cells, h)):
        r = f"{hk / h[k - 1]:.3f}" if k else "-"
        print(f"{k + 1:>5} {n:12.6g} {hk:12.6g} {r:>12}")
    rs = [h[k] / h[k - 1] for k in range(1, len(h))]
    for k, r in enumerate(rs):
        if r < 1.3:
            print(f"警告: 水準 {k + 1}→{k + 2} の r={r:.3f} < 1.3（Celik et al. 推奨）")
    if max(rs) / min(rs) > 1.05:
        print("注意: r が一定でない（simwb.py gci は一般の r を扱う。一様細分化が望ましい）")
    if a.phi and len(cells) >= 3:
        phi = [a.phi[i] for i in order]
        print("uv run python scripts/simwb.py gci --phi " + " ".join(f"{v:g}" for v in phi[:3])
              + " --h " + " ".join(f"{v:.6g}" for v in h[:3]) + f" --p-theory {a.p_theory:g}")


if __name__ == "__main__":
    main()
