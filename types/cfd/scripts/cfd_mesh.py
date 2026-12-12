#!/usr/bin/env python3
"""OpenFOAM の checkMesh / yPlus ログを閾値と照合する（input dry-check: V2 格子品質、事後の y+: V5）。

  uv run python scripts/cfd_mesh.py log.checkMesh [--threshold V2.mesh_nonorth_max=65]
  uv run python scripts/cfd_mesh.py log.yPlus --wall wallfn         # V5.yplus_wallfn_min/max（壁関数）
  uv run python scripts/cfd_mesh.py log.yPlus --wall lowre          # V5.yplus_lowre_max（低 Re 型）
出力は verification（V2: checkMesh, V5: y+）。時間ごとに複数ブロックがある yPlus ログは最後のブロックを使う。
"""
import argparse
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import simcheck as sc  # noqa: E402
from cfd_common import flat_value  # noqa: E402

R_NONORTH = re.compile(r"non-orthogonality Max: (\S+) average: (\S+)")
R_SKEW = re.compile(r"Max skewness = (\S+)")
R_ASPECT = re.compile(r"Max aspect ratio = (\S+)")
R_YP = re.compile(r"patch\s+(\S+)\s+y\+\s*:\s*min\s*=\s*([^,\s]+),\s*max\s*=\s*([^,\s]+),\s*average\s*=\s*(\S+)")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("log")
    ap.add_argument("--wall", choices=("wallfn", "lowre", "auto"),
                    help="y+ の基準（省略時は y+ を表示のみ）。auto は metadata.yaml の wall_treatment（low-Re 系→lowre / wall function 系→wallfn）")
    ap.add_argument("--run-dir", help="閾値の metadata.yaml 上書きを探す起点（runs/<n>）")
    sc.add_threshold_args(ap)
    a = ap.parse_args()
    if not os.path.isfile(a.log):
        sc.bad_input(f"ファイルがない: {a.log}")
    th = sc.load_thresholds(sc.locate(__file__, "thresholds.json"),
                            sc.find_metadata(a.run_dir) if a.run_dir else None, a.threshold)
    if a.wall == "auto":
        md = sc.find_metadata(a.run_dir or os.path.dirname(os.path.abspath(a.log)))
        wt = (flat_value(md, "wall_treatment") or "").lower() if md else ""
        a.wall = "lowre" if "low" in wt else "wallfn" if "func" in wt else None
        if not a.wall:
            sc.bad_input("--wall auto: metadata.yaml の system.turbulence.wall_treatment を判別できない（low-Re / wall-function）")
    txt = open(a.log, errors="replace").read()
    vs, fails, comments = [], [], []
    ev2, bad2 = [], []
    m = R_NONORTH.search(txt)
    if m:
        v, lim = float(m.group(1)), th["V2.mesh_nonorth_max"]
        ev2.append(f"non-orthogonality max={v:g} avg={m.group(2)} (< {lim:g})")
        if v >= lim:
            bad2.append("non-orthogonality")
    m = R_SKEW.search(txt)
    if m:
        v, lim = float(m.group(1)), th["V2.mesh_skewness_max"]
        ev2.append(f"skewness max={v:g} (< {lim:g})")
        if v >= lim:
            bad2.append("skewness")
    m = R_ASPECT.search(txt)
    if m:
        comments.append(f"aspect ratio max={m.group(1)}（境界層セルでは大きくて正常）")
    fm = re.search(r"Failed \d+ mesh checks", txt)
    if fm:
        ev2.append(fm.group(0))
        bad2.append("checkMesh")
    elif "Mesh OK" in txt:
        ev2.append("Mesh OK")
    if ev2:
        e = "; ".join(ev2) + "; " + th.fmt("V2.mesh_nonorth_max", "V2.mesh_skewness_max")
        vs.append(sc.Verdict("V2", "fail" if bad2 else "pass", e))
        if bad2:
            fails.append(sc.Failure("input", "parameter", f"格子品質不良: {','.join(bad2)}", e))
    yp = R_YP.findall(re.split(r"(?m)^Time = ", txt)[-1])
    if yp:
        keys = {"wallfn": ("V5.yplus_wallfn_min", "V5.yplus_wallfn_max"), "lowre": (None, "V5.yplus_lowre_max")}.get(a.wall)
        parts, bad = [], []
        for patch, lo, hi, avg in yp:
            lo, hi = float(lo), float(hi)
            parts.append(f"y+ {patch}: min={lo:g} max={hi:g} avg={avg}")
            if keys and ((keys[0] and lo < th[keys[0]]) or hi > th[keys[1]]):
                bad.append(patch)
        if keys:
            e = "; ".join(parts) + "; " + th.fmt(*[k for k in keys if k])
            vs.append(sc.Verdict("V5", "fail" if bad else "pass", e + (f"（範囲外: {','.join(bad)}）" if bad else "")))
            if bad:
                fails.append(sc.Failure("input", "parameter", f"y+ が範囲外: {','.join(bad)}（境界層格子の再生成）", e))
        else:
            comments += parts
    if not vs:
        if not (R_NONORTH.search(txt) or yp):
            sc.bad_input("checkMesh / yPlus の出力を認識できません")
        comments.append("判定対象なし（y+ は --wall wallfn|lowre で判定）")
        vs.append(sc.Verdict("V2", "unknown", "checkMesh の出力なし。y+ は --wall で判定"))
    sys.exit(sc.emit(vs, failure=fails[0] if fails else None, comments=comments))


if __name__ == "__main__":
    main()
