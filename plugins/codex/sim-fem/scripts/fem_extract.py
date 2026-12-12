#!/usr/bin/env python3
"""QoI 抽出（analyze）: CSV（MOOSE Postprocessor, Abaqus 履歴の CSV 化等）から統計・初期剛性・ピークを取り出す。

  uv run python scripts/fem_extract.py out.csv --col max_vm reaction --stat last max
  uv run python scripts/fem_extract.py lc.csv --x disp --y force --stiffness 0.1 --peak
  ... --append-csv analysis/verification/mesh_conv.csv --label-col h --label 0.5   # simwb.py conv 用の表に 1 行追記
--stiffness F: x が先頭 F 割（x 範囲比）の点で y=a*x+b を最小二乗し傾き a を初期剛性とする。
"""
import argparse
import csv
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import simcheck as sc  # noqa: E402


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("csv")
    ap.add_argument("--col", nargs="*", default=[])
    ap.add_argument("--stat", nargs="*", default=["last"], choices=["last", "first", "max", "min", "absmax", "mean"])
    ap.add_argument("--x")
    ap.add_argument("--y")
    ap.add_argument("--stiffness", type=float, metavar="FRAC")
    ap.add_argument("--peak", action="store_true", help="--y の最大値と対応する --x")
    ap.add_argument("--append-csv")
    ap.add_argument("--label-col", default="level")
    ap.add_argument("--label")
    a = ap.parse_args()
    with open(a.csv, newline="") as f:
        rows = list(csv.DictReader(f))
    if not rows:
        sc.bad_input("データ行なし")
    col = lambda k: [float(r[k]) for r in rows if r.get(k, "") not in ("", None)]
    out = {}
    for k in a.col:
        if k not in rows[0]:
            sc.bad_input(f"列 {k} がない（列: {list(rows[0])}）")
        v = col(k)
        f = {"last": v[-1], "first": v[0], "max": max(v), "min": min(v),
             "absmax": max(abs(x) for x in v), "mean": sum(v) / len(v)}
        for s in a.stat:
            out[f"{k}_{s}"] = f[s]
    if a.x and a.y:
        xs, ys = col(a.x), col(a.y)
        if a.peak:
            i = max(range(len(ys)), key=lambda j: ys[j])
            out[f"{a.y}_peak"], out[f"{a.x}_at_peak"] = ys[i], xs[i]
        if a.stiffness:
            lim = min(xs) + a.stiffness * (max(xs) - min(xs))
            pts = [(x, y) for x, y in zip(xs, ys) if x <= lim]
            if len(pts) < 3:
                sc.bad_input("初期剛性の点が 3 未満。--stiffness を増やす")
            mx, my = sum(p[0] for p in pts) / len(pts), sum(p[1] for p in pts) / len(pts)
            den = sum((p[0] - mx) ** 2 for p in pts)
            out["stiffness"] = sum((p[0] - mx) * (p[1] - my) for p in pts) / den
    for k, v in out.items():
        print(f"{k}: {v:.10g}")
    if a.append_csv:
        if a.label is None:
            sc.bad_input("--append-csv には --label が必要")
        new = not os.path.exists(a.append_csv)
        with open(a.append_csv, "a") as f:
            if new:
                f.write(",".join([a.label_col] + list(out)) + "\n")
            f.write(",".join([a.label] + [f"{v:.10g}" for v in out.values()]) + "\n")


if __name__ == "__main__":
    main()
