#!/usr/bin/env python3
"""OpenFOAM postProcessing の .dat / Fluent report-file(.out) の時系列を CSV 化する。
CSV は `simwb.py blockavg <csv> --col 1` にそのまま渡せる（ヘッダ行は blockavg が読み飛ばす）。

  uv run python scripts/cfd_extract.py <file> --list
  uv run python scripts/cfd_extract.py <file> --col Cd [--col Cl] [--tmin 50] [--tmax 200] [-o out.csv]
"""
import argparse
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from cfd_common import col_index, read_table  # noqa: E402


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("file")
    ap.add_argument("--list", action="store_true", help="列名を表示して終了")
    ap.add_argument("--col", action="append", help="列名または 0 起点の番号（複数可。省略で全列）")
    ap.add_argument("--tmin", type=float)
    ap.add_argument("--tmax", type=float)
    ap.add_argument("-o", "--out")
    a = ap.parse_args()
    names, rows = read_table(a.file)
    if not rows:
        sys.exit(f"数値行がありません: {a.file}")
    if a.list:
        for i, n in enumerate(names):
            print(f"{i}\t{n}")
        print(f"# rows={len(rows)} t=[{rows[0][0]}, {rows[-1][0]}]")
        return
    idx = [0] + [col_index(names, c) for c in a.col] if a.col else list(range(len(names)))
    if a.col and 0 in idx[1:]:
        idx = [0] + [i for i in idx[1:] if i != 0]
    out = open(a.out, "w") if a.out else sys.stdout
    out.write(",".join(names[i] for i in idx) + "\n")
    n = 0
    for r in rows:
        if r[0] is None or (a.tmin is not None and r[0] < a.tmin) or (a.tmax is not None and r[0] > a.tmax):
            continue
        out.write(",".join("" if r[i] is None else repr(r[i]) for i in idx) + "\n")
        n += 1
    if a.out:
        out.close()
        print(f"{n} 行 -> {a.out}（blockavg の --col は 0 始まり: 0=time、列名も可）", file=sys.stderr)


if __name__ == "__main__":
    main()
