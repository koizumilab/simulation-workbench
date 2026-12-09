#!/usr/bin/env python3
"""ガードレール用の判定（guardrails.json の check.script から呼ぶ）。入力は job_dir（jobs/<job>）または exp_dir。

  uv run python scripts/fem_guard.py depends-h <job_dir>   収束試験 exp への depends_on があり、h が収束済み h 以下（metadata design.fixed.h_converged）
  uv run python scripts/fem_guard.py units <exp_dir>       単位系宣言と材料密度の桁の整合（V0.density_* 閾値）
  uv run python scripts/fem_guard.py locking <job_dir>     1 次完全積分・定ひずみ要素（ロッキング）の検出（job.yaml params）
  uv run python scripts/fem_guard.py sources <exp_dir>     全材料に source が記録されている
終了コード: 0 = pass（または n/a）, 1 = fail, 2 = 入力不正（unknown: 必要な記録がない・PyYAML なし）。
"""
import argparse
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import simcheck as sc  # noqa: E402
from fem_common import exp_files, read_yaml, thresholds  # noqa: E402

# Abaqus 要素名で、1 次の完全積分/定ひずみ（R=低減積分, I=非適合モード, H=ハイブリッド を含まない）。要確認: 他コードは element_order/integration で判定
LINEAR_FULL = re.compile(r"^(C3D8|C3D6|C3D4|CPS4|CPE4|CAX4|CPS3|CPE3|CAX3)$", re.I)


def finish(level, ok, evidence, detail=""):
    f = None if ok else sc.Failure("input", "parameter", detail or evidence, evidence, "fix-input")
    sys.exit(sc.emit([sc.Verdict(level, "pass" if ok else "fail", evidence)], failure=f))


def cmd_depends_h(a):
    md_p, job_p = exp_files(a.path)
    md = read_yaml(md_p)
    if (md.get("kind")) == "convergence":
        sys.exit(sc.emit([sc.Verdict("V2", "n/a", "kind=convergence（収束試験そのもの）")]))
    design = md.get("design") or {}
    if not design.get("depends_on"):
        finish("V2", False, f"{md_p}: design.depends_on が空", "収束試験 exp への depends_on がない")
    hc = (design.get("fixed") or {}).get("h_converged")
    h = ((read_yaml(job_p).get("params") or {}) if job_p else {}).get("h", (design.get("fixed") or {}).get("h"))
    if hc is None or h is None:
        sc.bad_input("design.fixed.h_converged と job params.h（または design.fixed.h）が必要")
    ok = h <= hc * (1 + 1e-9)
    finish("V2", ok, f"h={h:g} vs 収束済み h_converged={hc:g}（depends_on={design['depends_on']}）",
           "h が収束試験で確認した値より粗い")


def cmd_units(a):
    md_p, _ = exp_files(a.path)
    md = read_yaml(md_p)
    system = md.get("system") or {}
    units = str((system.get("geometry") or {}).get("units") or "").strip()
    if not units:
        sc.bad_input("system.geometry.units が未記録（例 mm-N-s-MPa）")
    th = thresholds(__file__, None, a.threshold)
    dens = [(m.get("name"), (m.get("params") or {}).get("density")) for m in system.get("materials") or []]
    dens = [(n, d) for n, d in dens if isinstance(d, (int, float))]
    if not dens:
        sys.exit(sc.emit([sc.Verdict("V0", "n/a", f"units={units}: 密度の記録なし（静的のみなら不要）")]))
    u = units.lower()
    if u.startswith("mm-n"):
        key, bad = "V0.density_tonne_mm3_max", [(n, d) for n, d in dens if d > th["V0.density_tonne_mm3_max"]]
        why = "t/mm³ 系なのに密度が大きい（kg/m³ 値の可能性）"
    elif u == "si" or u.startswith("m-n") or u.startswith("m-kg"):
        key, bad = "V0.density_si_min", [(n, d) for n, d in dens if d < th["V0.density_si_min"]]
        why = "SI（kg/m³）なのに密度が小さい（t/mm³ 値の可能性）"
    else:
        sc.bad_input(f"未対応の単位系 '{units}'（mm-N-s-MPa / SI のみ判定）")
    ev = f"units={units}, 密度 {dens}; {th.fmt(key)}"
    finish("V0", not bad, ev + (f"; 不整合: {[n for n, _ in bad]}" if bad else ""), why)


def cmd_locking(a):
    _, job_p = exp_files(a.path)
    if not job_p:
        sc.bad_input(f"job.yaml がない: {a.path}")
    p = read_yaml(job_p).get("params") or {}
    et, order, integ = p.get("element_type"), p.get("element_order"), p.get("integration")
    if et is None and order is None:
        sc.bad_input("params.element_type / element_order が未記録")
    hit = []
    if et and LINEAR_FULL.match(str(et)):
        hit.append(f"element_type={et}（1 次の完全積分/定ひずみ）")
    if order == 1 and integ == "full":
        hit.append("element_order=1 かつ integration=full")
    finish("V2", not hit, f"element_type={et}, element_order={order}, integration={integ}"
           + (f"; 検出: {'; '.join(hit)}" if hit else ""),
           "曲げ・非圧縮でロッキングの恐れ（2 次/低減/ハイブリッドを検討。要確認）")


def cmd_sources(a):
    md_p, _ = exp_files(a.path)
    mats = (read_yaml(md_p).get("system") or {}).get("materials") or []
    if not mats:
        sc.bad_input("system.materials が未記録")
    miss = [m.get("name") for m in mats if not str(m.get("source") or "").strip()]
    finish("V7", not miss, f"{len(mats)} 材料中 source 欠落 {miss}" if miss else f"{len(mats)} 材料すべてに source あり",
           "材料パラメータの出典が未記録")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name, f in (("depends-h", cmd_depends_h), ("units", cmd_units), ("locking", cmd_locking), ("sources", cmd_sources)):
        p = sub.add_parser(name)
        p.add_argument("path")
        sc.add_threshold_args(p)
        p.set_defaults(f=f)
    a = ap.parse_args()
    a.f(a)


if __name__ == "__main__":
    main()
