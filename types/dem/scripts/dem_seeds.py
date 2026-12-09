#!/usr/bin/env python3
"""seed（独立充填）間の集計。平均 ± t_{n-1} s/√n、相対 SE、tolerance 判定、2 群比較。

  uv run python scripts/dem_seeds.py --values 30.1 29.8 30.5 --tol 0.5
  uv run python scripts/dem_seeds.py --csv seeds.csv --col angle           # ヘッダ付き CSV（seed,angle,...）
  uv run python scripts/dem_seeds.py --values 30 31 29 --compare 33 34 32  # 差 > 2·sqrt(uA²+uB²) か
u = SE（標準誤差）。比較は simwb の規約（差 > 2 u_comb）に従う。
"""
import argparse
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import simcheck as sc  # noqa: E402
import simwb  # noqa: E402  列読み込み（load_series）

def summarize(x):
    if len(x) < 2:
        raise ValueError("n >= 2 が必要")
    return sc.summarize(x)


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--values", type=float, nargs="+")
    p.add_argument("--csv")
    p.add_argument("--col")
    p.add_argument("--tol", type=float, help="許容差（SE と比較）")
    p.add_argument("--compare", type=float, nargs="+", help="比較する群の値")
    a = p.parse_args(argv)
    if a.csv:
        if not a.col:
            sc.bad_input("--csv には --col が必要")
        x = simwb.load_series(a.csv, a.col)
    elif a.values:
        x = a.values
    else:
        sc.bad_input("--values か --csv が必要")
    s = summarize(x)
    print(f"n={s['n']}  mean={s['mean']:.6g}  sd={s['sd']:.4g}  SE={s['se']:.4g}  "
          f"95%CI=±{s['ci95']:.4g}  rel.SE={100 * s['rel_se']:.3g}%")
    if s["n"] < 3:
        print("注意: n < 3（推奨 5）")
    rc = 0
    if a.tol is not None:
        ok = s["se"] < a.tol
        print(f"SE {'<' if ok else '>='} tol {a.tol} → {'統計収束 OK' if ok else '試行数不足'}")
        rc = 0 if ok else 1
    if a.compare:
        b = summarize(a.compare)
        d = abs(s["mean"] - b["mean"])
        u = math.sqrt(s["se"] ** 2 + b["se"] ** 2)
        sig = d > 2 * u
        print(f"B: mean={b['mean']:.6g} SE={b['se']:.4g}; |Δ|={d:.4g}, 2u={2 * u:.4g} → {'有意' if sig else '有意差なし'}")
    return rc


if __name__ == "__main__":
    sys.exit(main())
