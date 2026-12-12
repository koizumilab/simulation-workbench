#!/usr/bin/env python3
"""粒 ID 配列から粒数・平均粒径（等価円/球径）・平均アスペクト比・等軸晶率を計算（V2/V3/V4 の QoI）。

  uv run python scripts/ca_grains.py FILE [FILE ...] --layout grid2d|flat|points [--shape nx ny nz] [--cell-size um]
      [--exclude 0] [--min-cells 1] [--drop-border [xyz]] [--equiaxed-ar 2.0] [--check] [--json]
複数 FILE（seed 違い・水準違い）は各ファイルの値に加え、平均径の平均 ± 95% 区間を出す（V3）。
--check: 閾値 V2.min_cells_per_diameter / V3.rel_se_max / V4.grains_min を判定し、満たさなければ exit 1。
ここでは単純なテキスト配列のみ読む（変換は利用者側）。ExaCA 2.1.0 の GrainID（README）: 正の整数＝基板/粉末層のエピタキシャル粒、LayerID は未溶融セル -1、VTK は GrainID・LayerID を最低限含む。
核生成粒の ID の符号・方位との対応（基板ファイル経由）・VTK/CSV の列順は公式 README で未確認（要確認）。既定 --exclude 0 の意味（未凝固/基板）も要確認。
等価径: 2D 2√(A/π)、3D (6V/π)^(1/3)。アスペクト比: セル共分散の固有値比の平方根（回転不変）。
equiaxed_fraction はセル数重みで AR < --equiaxed-ar の粒が占める割合（定義は経験則。値は QoI 定義として記録）。
"""
import argparse
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import simcheck as sc  # noqa: E402
import ca_common as cc  # noqa: E402


def stats(path, a):
    dims, data = cc.read_grid(path, a.layout, a.shape, a.cell_size if a.layout == "points" else None)
    nd = 2 if dims[2] == 1 else 3
    g = cc.grain_moments(dims, data, set(a.exclude))
    if a.drop_border:
        ax = {"x": 0, "y": 1, "z": 2}
        keep = {}
        for k, v in g.items():
            lo, hi = v["bbox"]
            if not any(lo[ax[c]] == 0 or hi[ax[c]] == dims[ax[c]] - 1 for c in a.drop_border if dims[ax[c]] > 1):
                keep[k] = v
        g = keep
    g = {k: v for k, v in g.items() if v["n"] >= a.min_cells}
    if not g:
        sc.bad_input(f"{path}: 対象の粒がない（除外条件を確認）")
    h = a.cell_size or 1.0
    d = [cc.equiv_diameter(v["n"], nd) for v in g.values()]
    cells = sum(v["n"] for v in g.values())
    out = {"file": path, "dims": list(dims), "ndim": nd, "n_grains": len(g),
           "mean_diameter_cells": sum(d) / len(d), "mean_diameter": sum(d) / len(d) * h,
           "mean_cells_per_grain": cells / len(g),
           "mean_aspect_ratio": sum(v["ar"] for v in g.values()) / len(g),
           "equiaxed_fraction": sum(v["n"] for v in g.values() if v["ar"] < a.equiaxed_ar) / cells}
    if nd == 2:
        out["mean_grain_area"] = out["mean_cells_per_grain"] * h * h
    return out


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("files", nargs="+")
    p.add_argument("--layout", choices=["grid2d", "flat", "points"], default="grid2d")
    p.add_argument("--shape", nargs=3, type=int)
    p.add_argument("--cell-size", type=float, help="セル寸法（出力の長さ単位。未指定ならセル単位）")
    p.add_argument("--exclude", nargs="*", type=int, default=[0], help="粒として数えない ID（既定 0。未凝固/基板は要確認）")
    p.add_argument("--min-cells", type=int, default=1)
    p.add_argument("--drop-border", nargs="?", const="xyz", default="", help="指定軸の境界に接する粒を除く（既定 xyz）")
    p.add_argument("--equiaxed-ar", type=float, default=2.0)
    p.add_argument("--check", action="store_true")
    p.add_argument("--json", action="store_true")
    p.add_argument("--csv", help="各ファイルの統計を CSV で書く（ガードレールの builtin phys.* 用）")
    sc.add_threshold_args(p)
    a = p.parse_args(argv)
    for f in a.files:
        if not os.path.isfile(f):
            sc.bad_input(f"ファイルがない: {f}")
    th = sc.load_thresholds(sc.locate(__file__, "thresholds.json"), None, a.threshold)
    try:
        res = [stats(f, a) for f in a.files]
    except ValueError as e:
        sc.bad_input(str(e))
    summ = sc.summarize([r["mean_diameter_cells"] for r in res]) if len(res) > 1 else None
    checks = []
    nmin = min(r["n_grains"] for r in res)
    checks.append(("V4.grains_min", nmin >= th.get("V4.grains_min", 0), f"最小粒数 {nmin}"))
    cpd = min(r["mean_diameter_cells"] for r in res)
    checks.append(("V2.min_cells_per_diameter", cpd >= th.get("V2.min_cells_per_diameter", 0), f"平均径 {cpd:.3g} セル"))
    if summ and summ["se"] is not None:
        rel = summ["se"] / summ["mean"]
        checks.append(("V3.rel_se_max", rel <= th.get("V3.rel_se_max", 1e9),
                       f"相対 SE {rel:.3g} (n={summ['n']})"))
    if a.csv:
        import csv
        keys = [k for k in res[0] if k not in ("dims",)]
        with open(a.csv, "w", newline="") as fh:
            w = csv.writer(fh)
            w.writerow(keys)
            for r in res:
                w.writerow([r.get(k, "") for k in keys])
    if a.json:
        print(json.dumps({"results": res, "across": summ, "checks": [list(c) for c in checks]}, ensure_ascii=False))
    else:
        for r in res:
            print(f"{r['file']}: " + ", ".join(f"{k}={v:.6g}" if isinstance(v, float) else f"{k}={v}"
                                                for k, v in r.items() if k not in ("file",)))
        if summ:
            print(f"平均径[セル] 平均 {summ['mean']:.6g} ± {summ['ci95']:.3g} (95%), SE {summ['se']:.3g}, n={summ['n']}")
        if a.check:
            for k, ok, ev in checks:
                print(f"check {k}: {'pass' if ok else 'fail'} ({ev}; {th.fmt(k)})")
    return 1 if a.check and not all(c[1] for c in checks) else 0


if __name__ == "__main__":
    sys.exit(main())
