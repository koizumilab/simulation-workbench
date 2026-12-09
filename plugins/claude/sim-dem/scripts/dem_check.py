#!/usr/bin/env python3
"""LAMMPS（GRANULAR）/ LIGGGHTS のログから V0/V1（任意で V5）を判定し、job.yaml の verification に貼れる YAML を出す。

  uv run python scripts/dem_check.py runs/1 [--code auto|lammps|liggghts] [--log FILE] [--exit-status N]
         [--dt-rayleigh S | --E Pa --nu v --rho kg/m3 --rmin m] [--dt S] [--threshold KEY=VALUE]

V0: PBS 層（classify_pbs）→ アプリ層（ERROR / Lost atoms / nan / MPI_ABORT）→ 終了マーカー `Total wall time`、thermo 行、粒子数の減少
V1: Δt/Δt_R（LIGGGHTS: fix check/timestep/gran の thermo 列 --ts-cols。LAMMPS: ログの Δt と Δt_R）、Dangerous builds、--limit 列=上限
    Δt/Δt_R を判定できない場合は pass にせず unknown。
V5（--ke-col と --epot-col または --e-ref の指定時のみ）: 最終 KE / 基準エネルギー vs V5.ke_ratio_max
閾値は thresholds.json（V1.rayleigh_ratio_max 等）。--threshold KEY=VALUE / metadata.yaml verification.thresholds で上書き。
終了コード: fail あり 1、ログなし/引数不正 2、それ以外 0（unknown は 0）。YADE は未対応。
"""
import argparse
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import simcheck as sc  # noqa: E402
import dem_common as dc  # noqa: E402
import dem_timestep  # noqa: E402


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("run_dir")
    p.add_argument("--log")
    p.add_argument("--code", choices=["auto", "lammps", "liggghts"], default="auto")
    p.add_argument("--exit-status", type=int, help="PBS Exit_status（既定: job.yaml の該当 run）")
    p.add_argument("--ts-cols", nargs=2, metavar=("RAYLEIGH", "HERTZ"),
                   help="Δt 余裕度の thermo 列。LIGGGHTS の既定は f_ts[1] f_ts[2]")
    p.add_argument("--dt", type=float, help="Δt [s]（既定: ログの Time step / timestep）")
    p.add_argument("--dt-rayleigh", type=float, help="Rayleigh 臨界時間 [s]（dem_timestep.py の出力）")
    for k in ("E", "nu", "rho", "rmin"):
        p.add_argument(f"--{k}", type=float, help="Δt_R を計算する材料値（4 つ揃えたとき）")
    p.add_argument("--atoms-col", default="Atoms")
    p.add_argument("--limit", action="append", default=[], metavar="COL=MAX", help="任意の thermo 列の最大値上限（V1）")
    p.add_argument("--ke-col")
    p.add_argument("--epot-col", help="基準エネルギー列（LIGGGHTS: 自作 compute/変数。LAMMPS granular は標準で無い）")
    p.add_argument("--e-ref", type=float, help="基準エネルギー [J]（例: 総質量×g×高さ）。--epot-col の代わり")
    p.add_argument("--export-csv", metavar="FILE", help="thermo を CSV に書き出す（ke_ratio 列付き。ガードレール builtin 用。例 runs/1/thermo.csv）")
    sc.add_threshold_args(p)
    a = p.parse_args(argv)
    if not os.path.isdir(a.run_dir):
        sc.bad_input(f"run_dir がない: {a.run_dir}")
    log = dc.find_log(a.run_dir, a.log)
    if not log or not os.path.isfile(log):
        sc.bad_input(f"ログが見つかりません: {a.run_dir}")
    th = sc.load_thresholds(sc.locate(__file__, "thresholds.json"), sc.find_metadata(a.run_dir), a.threshold)
    info = dc.parse_log(log)
    code = a.code if a.code != "auto" else (dc.detect_code(log) or "lammps")
    base = os.path.relpath(log, a.run_dir) if not a.log else a.log
    comments = [f"log: {log}（code={code}）"]

    # ---- V0
    prob, notes = [], []
    pbs = sc.classify_pbs(a.run_dir, a.exit_status)
    app = dc.classify_app(info, base)
    if pbs:
        prob.append(f"{pbs.category}/{pbs.subcategory}: {pbs.evidence}")
    if info["errors"]:
        n, t = min(info["errors"])
        prob.append(f"ERROR/Lost atoms {len(info['errors'])} 行: line {n}: {t[:80]}")
    if info["nan_first"]:
        prob.append(f"nan/inf の thermo 行 line {info['nan_first'][0]}")
    if not any(b["rows"] for b in info["blocks"]):
        prob.append("thermo 出力なし")
    if not info["marker"]:
        prob.append("終了マーカー 'Total wall time' なし")
    atoms = dc.column(info, a.atoms_col)
    if atoms:
        notes.append(f"Atoms {int(atoms[0])}→{int(atoms[-1])} (max {int(max(atoms))})")
        if atoms[-1] < max(atoms):
            notes.append("粒子数が最大値より減少（意図した削除か確認）")
    if info["warnings"]:
        notes.append(f"WARNING {sum(info['warnings'].values())} 件/{len(info['warnings'])} 種")
    failure = pbs or app
    if prob and failure is None:
        failure = sc.Failure("unknown", detail="終了マーカー/thermo が無いが原因ログなし。walltime 切れ・kill の可能性（要確認: pbs.log, qstat -x）",
                             evidence=f"{base}: " + "; ".join(prob))
    ev0 = f"{base}: " + ("; ".join(prob) if prob else "'Total wall time' あり、ERROR/Lost atoms/nan なし")
    if notes:
        ev0 += " [" + "; ".join(notes) + "]"
    verdicts = [sc.Verdict("V0", "fail" if prob else "pass", ev0)]

    # ---- V1
    checks, ev1, dt_checked = [], [], False     # checks: (label, value, limit)
    ts = a.ts_cols or (["f_ts[1]", "f_ts[2]"] if code == "liggghts" else None)
    if ts:
        for col, key, label in ((ts[0], "V1.rayleigh_ratio_max", "Rayleigh比"), (ts[1], "V1.hertz_ratio_max", "Hertz比")):
            vals = dc.column(info, col)
            if vals:
                checks.append((label, max(vals), th[key], key))
                dt_checked = True
    dtr = a.dt_rayleigh
    if dtr is None and None not in (a.E, a.nu, a.rho, a.rmin):
        dtr = dem_timestep.rayleigh_dt(a.E, a.nu, a.rho, a.rmin)
    dt = a.dt or info["dt"]
    if not dt_checked and dtr and dt:
        checks.append(("Δt/Δt_R", dt / dtr, th["V1.rayleigh_ratio_max"], "V1.rayleigh_ratio_max"))
        dt_checked = True
    for spec in a.limit:
        c, _, m = spec.partition("=")
        vals = dc.column(info, c)
        if vals:
            checks.append((c, max(vals), float(m), None))
            dt_checked = True
    if info["dangerous"]:
        checks.append(("Dangerous builds", max(info["dangerous"]), th["V1.dangerous_builds_max"], "V1.dangerous_builds_max"))
    elif info["dangerous_unchecked"]:
        ev1.append("Dangerous builds 未チェック（neigh_modify check no）")
    bad = [c for c in checks if c[1] > c[2]]
    ev1 += [f"{l} max={v:.4g} {'<=' if v <= m else '>'} {m:g}" for l, v, m, _ in checks]
    keys = [k for *_, k in checks if k]
    if bad:
        v1 = "fail"
    elif dt_checked:
        v1 = "pass"
    else:
        v1 = "unknown"
        ev1.append("Δt 余裕度を判定できない（LIGGGHTS: fix check/timestep/gran を thermo に追加。"
                   "LAMMPS: --dt-rayleigh か --E --nu --rho --rmin を指定）")
    if keys:
        ev1.append("閾値 " + th.fmt(*keys))
    verdicts.append(sc.Verdict("V1", v1, f"{base}: " + "; ".join(ev1)))
    if bad and failure is None:
        l, v, m, _ = bad[0]
        if l == "Dangerous builds":
            failure = sc.Failure("numerical", "instability", f"Dangerous builds={v:g}: 近接リスト更新漏れ（要確認: neigh_modify の delay/every/check・skin、Δt）",
                                 f"{base}: Dangerous builds = {v:g} > {m:g}", "fix-input")
        else:
            failure = sc.Failure("numerical", "instability", f"{l}={v:.4g} > {m:g}: Δt 過大の疑い。Δt を下げて再投入",
                                 f"{base}: {l} max={v:.4g} > {m:g}", "fix-input")

    # ---- V5（列/基準が指定されたときのみ）
    if a.ke_col and (a.epot_col or a.e_ref):
        v, ev, r = dc.ke_ratio(info, th, a.ke_col, a.e_ref or a.epot_col)
        verdicts.append(sc.Verdict("V5", v, f"{base}: {ev}"))
        if v == "fail" and failure is None:
            failure = sc.Failure("physical", "nonphysical", f"KE 比 {r:.3g} が閾値超過: 未平衡（安定化を延長して再確認。要確認）",
                                 f"{base}: KE/E_ref={r:.3g}", "extend")
    if a.export_csv:
        extra = None
        if a.ke_col and (a.e_ref or a.epot_col):
            extra = {"ke_ratio": lambda d: d[a.ke_col] / (a.e_ref or d[a.epot_col]) if (a.e_ref or d.get(a.epot_col)) else float("nan")}
        header, rows = dc.thermo_rows(info, extra)
        dc.write_csv(a.export_csv, header, rows)
        comments.append(f"thermo を書き出し: {a.export_csv}")
    return sc.emit(verdicts, failure=failure, comments=comments)


if __name__ == "__main__":
    sys.exit(main())
