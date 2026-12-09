#!/usr/bin/env python3
"""粒子ダンプ（LIGGGHTS `dump custom` テキスト）から充填の指標を計算する。

  uv run python scripts/dem_packing.py dump.packing [--frame=-1] [--rattler-min 2] [--zmax Z]

dump に必要な列: x y z radius（`dump ... custom N file id type x y z radius`）。
出力: 粒子数、充填率 φ（球体積/領域体積）、粒径 D10/D50/D90（個数基準）、
      配位数 Z（全粒子）、機械的配位数 Z_m（接触 < --rattler-min の粒子を反復除去）、
      重なり δ/d_min の平均・最大（δ = r_i + r_j − |ri − rj|、d_min = 2 min(r_i, r_j)）。
領域は既定でダンプの box bounds。--zmax 指定時は z in [zlo, zmax] の粒子のみ（堆積層の上面で切る）。
周期境界（box の `pp`）は最小イメージで扱う。接触は gap <= --tol·d_min（既定 0 = 重なりのみ）。
"""
import argparse
import math
import statistics
import os
import sys
from collections import defaultdict

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import simcheck as sc  # noqa: E402
import dem_common as dc  # noqa: E402


def read_frame(path, frame=-1):
    frames = []
    with open(path) as f:
        lines = f.read().splitlines()
    i = 0
    while i < len(lines):
        if lines[i].startswith("ITEM: TIMESTEP"):
            fr = {"step": int(lines[i + 1])}
            i += 2
            while i < len(lines) and lines[i].startswith("ITEM:"):
                tag = lines[i]
                if tag.startswith("ITEM: NUMBER OF ATOMS"):
                    fr["n"] = int(lines[i + 1])
                    i += 2
                elif tag.startswith("ITEM: BOX BOUNDS"):
                    fr["pbc"] = [x == "pp" for x in tag.split()[3:6]] if len(tag.split()) >= 6 else [False] * 3
                    fr["box"] = [tuple(float(v) for v in lines[i + 1 + k].split()[:2]) for k in range(3)]
                    i += 4
                elif tag.startswith("ITEM: ATOMS"):
                    cols = tag.split()[2:]
                    rows = [lines[i + 1 + k].split() for k in range(fr["n"])]
                    fr["cols"], fr["rows"] = cols, rows
                    i += 1 + fr["n"]
                    break
                else:
                    i += 1
            frames.append(fr)
        else:
            i += 1
    if not frames:
        sc.bad_input("フレームが読めません")
    return frames[frame]


def analyze(fr, rattler_min=2, zmax=None, tol=0.0):
    c = fr["cols"]
    for need in ("x", "y", "z", "radius"):
        if need not in c:
            sc.bad_input(f"dump に列 {need} がありません")
    ix, iy, iz, ir = (c.index(k) for k in ("x", "y", "z", "radius"))
    lo = [b[0] for b in fr["box"]]
    L = [b[1] - b[0] for b in fr["box"]]
    pbc = fr["pbc"]
    pts = []
    for r in fr["rows"]:
        P = (float(r[ix]), float(r[iy]), float(r[iz]), float(r[ir]))
        if zmax is not None and P[2] > zmax:
            continue
        pts.append(P)
    n = len(pts)
    if n == 0:
        sc.bad_input("粒子なし")
    Lz = (zmax - lo[2]) if zmax is not None else L[2]
    vol = L[0] * L[1] * Lz
    vs = sum(4.0 / 3.0 * math.pi * p[3] ** 3 for p in pts)
    d = sorted(2 * p[3] for p in pts)

    def pct(q):
        return d[min(n - 1, int(q * n))]

    # セルリスト
    rmax = max(p[3] for p in pts)
    cs = 2 * rmax * (1 + tol) + 1e-12
    ncell = [max(1, int(L[k] // cs)) for k in range(3)]
    cell = defaultdict(list)

    def key(p):
        return tuple(min(ncell[k] - 1, max(0, int((p[k] - lo[k]) / L[k] * ncell[k]))) for k in range(3))

    for i, p in enumerate(pts):
        cell[key(p)].append(i)
    contacts = defaultdict(set)
    ov = []
    for (cx, cy, cz), idx in cell.items():
        seen = set()
        for dx in (-1, 0, 1):
            for dy in (-1, 0, 1):
                for dz in (-1, 0, 1):
                    nc = [cx + dx, cy + dy, cz + dz]
                    ok = True
                    for k in range(3):
                        if nc[k] < 0 or nc[k] >= ncell[k]:
                            if pbc[k]:
                                nc[k] %= ncell[k]
                            else:
                                ok = False
                    if not ok or tuple(nc) in seen:
                        continue
                    seen.add(tuple(nc))
                    for i in idx:
                        for j in cell.get(tuple(nc), ()):
                            if j <= i:
                                continue
                            dd = []
                            for k in range(3):
                                x = pts[i][k] - pts[j][k]
                                if pbc[k]:
                                    x -= L[k] * round(x / L[k])
                                dd.append(x)
                            dist = math.sqrt(sum(x * x for x in dd))
                            ri, rj = pts[i][3], pts[j][3]
                            dmin = 2 * min(ri, rj)
                            delta = ri + rj - dist
                            if delta >= -tol * dmin:
                                contacts[i].add(j)
                                contacts[j].add(i)
                                ov.append(max(0.0, delta) / dmin)
    z_all = sum(len(contacts[i]) for i in range(n)) / n
    active = set(range(n))
    changed = True
    while changed:
        changed = False
        for i in list(active):
            if len(contacts[i] & active) < rattler_min:
                active.discard(i)
                changed = True
    z_m = (sum(len(contacts[i] & active) for i in active) / len(active)) if active else 0.0
    return {
        "step": fr["step"], "n": n, "phi": vs / vol, "D10": pct(0.1), "D50": pct(0.5), "D90": pct(0.9),
        "Z": z_all, "Z_mech": z_m, "n_rattler": n - len(active), "n_contacts": len(ov),
        "overlap_mean": statistics.fmean(ov) if ov else 0.0, "overlap_max": max(ov) if ov else 0.0,
    }


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("dump")
    p.add_argument("--frame", type=int, default=-1)
    p.add_argument("--rattler-min", type=int, default=2, help="接触数がこれ未満の粒子を rattler として反復除去（既定 2）")
    p.add_argument("--zmax", type=float)
    p.add_argument("--tol", type=float, default=0.0, help="接触判定の gap 許容（d_min 比）")
    p.add_argument("--csv", metavar="FILE", help="結果を CSV に書き出す（phi, Z, Z_mech, overlap_*。ガードレール builtin 用）")
    a = p.parse_args(argv)
    r = analyze(read_frame(a.dump, a.frame), a.rattler_min, a.zmax, a.tol)
    print(f"step={r['step']} N={r['n']} φ={r['phi']:.4f}")
    print(f"D10/D50/D90 = {r['D10']:.6g} / {r['D50']:.6g} / {r['D90']:.6g}")
    print(f"Z={r['Z']:.3f}  Z_mech={r['Z_mech']:.3f} (rattler {r['n_rattler']})  contacts={r['n_contacts']}")
    print(f"overlap δ/d_min: mean={100 * r['overlap_mean']:.4g}%  max={100 * r['overlap_max']:.4g}%")
    if a.csv:
        keys = ["step", "n", "phi", "D10", "D50", "D90", "Z", "Z_mech", "overlap_mean", "overlap_max"]
        dc.write_csv(a.csv, ["step", "n", "phi", "D10", "D50", "D90", "Z", "Z_mech", "overlap_mean", "overlap_max"], [[r[k] for k in keys]])
    return 0


if __name__ == "__main__":
    sys.exit(main())
