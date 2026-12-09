#!/usr/bin/env python3
"""LAMMPS log の thermo ブロック / GROMACS .xvg を列 CSV に変換する（simwb.py blockavg 等に渡す用）。

例:
  uv run python scripts/md_extract.py runs/1/log.prod.lammps --list
  uv run python scripts/md_extract.py runs/1/log.prod.lammps --section last -o analysis/thermo_r1.csv
  uv run python scripts/md_extract.py runs/1/energy.xvg -o analysis/energy_r1.csv
  uv run python scripts/simwb.py blockavg analysis/thermo_r1.csv --col 2     # 列番号は 0 始まり

GROMACS の .edr は先に xvg に落とす:
  echo "Potential Kinetic-En. Total-Energy Conserved-En. Temperature Pressure Density Volume" \\
    | gmx energy -f md.edr -o energy.xvg
"""
import argparse
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import simcheck as sc  # noqa: E402
import md_common as c  # noqa: E402


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("file")
    ap.add_argument("-o", "--out", help="出力 CSV（省略時 stdout）")
    ap.add_argument("--section", default="last", help="LAMMPS: thermo ブロック番号 / last / all（既定 last）")
    ap.add_argument("--cols", help="抽出する列（カンマ区切り、列名 or 0 始まり番号）。省略時は全列")
    ap.add_argument("--list", action="store_true", help="LAMMPS: ブロック一覧を表示して終了")
    a = ap.parse_args()

    if a.file.endswith(".xvg"):
        names, rows = c.parse_xvg(a.file)
    else:
        secs = c.parse_lammps_thermo(a.file)
        if not secs:
            sc.bad_input("thermo ブロックが見つかりません（先頭列 Step の one/custom 形式のみ対応）")
        if a.list:
            for i, s in enumerate(secs):
                r = s["rows"]
                rng = f"step {r[0][0]:.0f}..{r[-1][0]:.0f}" if r else "empty"
                print(f"[{i}] rows={len(r)} {rng} cols={' '.join(s['header'])}")
            return
        if a.section == "all":
            if any(s["header"] != secs[0]["header"] for s in secs):
                sc.bad_input("ブロック間で列が異なります。--section N で個別に指定してください（--list で確認）")
            names, rows = secs[0]["header"], [r for s in secs for r in s["rows"]]
        else:
            s = secs[-1] if a.section == "last" else secs[int(a.section)]
            names, rows = s["header"], s["rows"]
    if not rows:
        sc.bad_input("データ行がありません")
    if a.cols:
        try:
            idx = [c.col_index(names, k) for k in a.cols.split(",")]
        except ValueError as e:
            sc.bad_input(str(e))
        names, rows = [names[i] for i in idx], [[r[i] for i in idx] for r in rows]
    if a.out:
        with open(a.out, "w") as f:
            c.write_csv(f, names, rows)
        print(f"{a.out}: {len(rows)} 行 × {len(names)} 列 ({', '.join(names)})", file=sys.stderr)
    else:
        c.write_csv(sys.stdout, names, rows)


if __name__ == "__main__":
    main()
