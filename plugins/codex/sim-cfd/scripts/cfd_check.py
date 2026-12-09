#!/usr/bin/env python3
"""ソルバログから V0（正常終了）/ V1（反復収束・時間刻み）を判定し、job.yaml の verification に貼れる YAML を出す。
対応: OpenFOAM（log.*）, ANSYS Fluent（transcript の residual 表）, FLOW-3D（パターンは cfd_patterns.py。全て要確認）。

  uv run python scripts/cfd_check.py jobs/<job>/runs/<n> [--log FILE ...] [--code auto|openfoam|fluent|flow3d]
      [--mode auto|steady|transient] [--maxiter 1000] [--exit-status N]
      [--pattern KEY=REGEX ...] [--patterns-file F.json]      # FLOW-3D のログパターン（cfd_patterns.py）
      [--threshold KEY=VALUE ...]                             # 閾値（references/type/thresholds.json のキー）

scheduler/resource 層は simcheck.classify_pbs（Exit_status と pbs.log）。software 以降はソルバのログ文字列で分類。
V0: 終了マーカー(OpenFOAM は `End`)・FATAL/FPE/MPI abort・Fluent の Error:/Divergence の有無
V1 steady: 各場の初期残差が V1.residual_decline_min 桁以上低下（または最終値 <= V1.residual_final_max）、
           または `SIMPLE solution converged`。QoI モニタの定常は cfd_steady.py で別途判定する。
V1 transient: 線形ソルバの反復上限到達なし、V1.cfl_max 超過なし、bounding が後半で多発しない（V1.bounding_late_frac）。
V1 FLOW-3D: step_line が設定されていれば dt の崩壊（V1.dt_collapse_ratio）、pressure_nonconv の頻度（V1.pressure_nonconv_frac）。
判定できない項目は unknown。終了コード: fail なし=0, fail あり=1, ログなし/引数不正=2。
"""
import argparse
import fnmatch
import glob
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import simcheck as sc  # noqa: E402
import cfd_patterns  # noqa: E402
from cfd_common import classify_fatal, decline, fnum, scan_fatal  # noqa: E402

OF_FATAL = [r"FOAM FATAL ERROR", r"FOAM FATAL IO ERROR", r"Floating point exception", r"Segmentation fault",
            r"MPI_ABORT was invoked", r"mpirun detected that one or more processes exited with non-zero status"]
FL_FATAL = [r"^\s*Error:", r"Divergence detected", r"(?i:floating point exception)"]

# (regex, category, subcategory, 説明)。fatal 行から後続 10 行までを連結した文脈に対し、上から最初の一致を採る。
OF_RULES = [
    (r"Segmentation fault", "software", "crash", "セグメンテーション違反"),
    (r"MPI_ABORT was invoked|mpirun detected", "software", "mpi_abort", "MPI 異常終了（最初に落ちた rank のログを確認）"),
    (r"Floating point exception", "numerical", "divergence", "FPE（発散・0 除算）。Δt/緩和/格子品質を確認"),
    (r"cannot (find|open) file|No such file", "input", "missing_file", "入力ファイルが開けない"),
    (r"FOAM FATAL IO ERROR", "input", "syntax", "辞書の入出力エラー（キー欠落・構文。要確認）"),
    (r"FOAM FATAL ERROR", "software", "other", "OpenFOAM の致命エラー（原因は文面で要確認）"),
]
FL_RULES = [
    (r"Divergence detected", "numerical", "divergence", "Fluent の発散検出"),
    (r"(?i:floating point exception)", "numerical", "divergence", "FPE（発散の疑い。要確認）"),
    (r"(?i:licen[cs]e)", "resource", "license", "ライセンスエラー（要確認）"),
    (r"(?i:cannot (open|read)|no such file|not found)", "input", "missing_file", "ファイルが開けない（要確認）"),
    (r"^\s*Error:", "software", "other", "Fluent の Error:（要確認）"),
]
F3_RULES = [
    (r"(?i)segmentation fault", "software", "crash", "セグメンテーション違反"),
    (r"MPI_ABORT was invoked", "software", "mpi_abort", "MPI 異常終了"),
    (r"(?i)floating point exception", "numerical", "divergence", "FPE（要確認）"),
    (r".", "software", "other", "FLOW-3D 側の致命エラー（パターンは要確認。メッセージ全文で原因を再分類）"),
]
RANK = {k: i for i, k in enumerate(sc.FAILURE_CATEGORIES)}
ENERGY_FIELDS = {"T", "h", "e", "energy"}

RE_TIME = re.compile(r"^Time = (\S+?)s?\s*$")
RE_SOLVE = re.compile(r"Solving for ([^,]+), Initial residual = ([^,]+), Final residual = ([^,]+), No Iterations (\d+)")
RE_COURANT = re.compile(r"Courant Number mean: (\S+) max: (\S+)")
RE_CONT = re.compile(r"time step continuity errors : sum local = ([^,]+), global = ([^,]+), cumulative = (\S+)")
RE_BOUND = re.compile(r"^bounding ([^,]+), min: (\S+) max: (\S+)")
RE_EXEC = re.compile(r"^Exec\s*:\s*(\S+)")
RE_FL_HEAD = re.compile(r"^\s*iter\s+continuity")
RE_FL_ROW = re.compile(r"^\s*[!_]?\s*(\d+)\s+((?:[-+]?\d[\d.]*(?:[eE][-+]?\d+)?\s+)+)")


def has_end(lines):
    return any(ln.strip() == "End" for ln in lines[-30:])


def res_limits(th):
    return th["V1.residual_decline_min"], th["V1.residual_final_max"]


def analyze_openfoam(lines, a, th):
    """-> info, ok(None=ソルバログでない), ev, failure"""
    exe = next((m.group(1) for m in map(RE_EXEC.match, lines) if m), "?")
    mode = a.mode
    if mode == "auto":
        mode = "steady" if ("simple" in exe.lower() or any("SIMPLE solution converged" in l for l in lines)) else "transient"
    steps, first = [], {}
    cur, seen = None, set()
    maxit_hits, bound_steps, cfl, cum, nsolve = [], [], [], None, 0
    for ln in lines:
        m = RE_TIME.match(ln)
        if m:
            cur = fnum(m.group(1))
            steps.append(cur)
            seen = set()
            continue
        m = RE_SOLVE.search(ln)
        if m and cur is not None:
            f = m.group(1).strip()
            nsolve += 1
            if f not in seen:
                seen.add(f)
                first.setdefault(f, []).append(fnum(m.group(2)))
            if int(m.group(4)) >= a.maxiter:
                maxit_hits.append(len(steps))
            continue
        m = RE_COURANT.search(ln)
        if m:
            cfl.append(fnum(m.group(2)))
        m = RE_CONT.search(ln)
        if m:
            cum = fnum(m.group(3))
        if RE_BOUND.match(ln):
            bound_steps.append(len(steps))
    n = len(steps)
    info = {"solver": exe, "mode": mode, "steps": n}
    if n == 0 or nsolve == 0:
        return info, None, [], None
    dmin, rtol = res_limits(th)
    ev, ok, fail = [], True, None
    keys = ["V1.residual_decline_min", "V1.residual_final_max", "V1.energy_residual_final_max",
            "V1.cfl_max", "V1.bounding_late_frac"]
    converged = any(l.startswith("SIMPLE solution converged") or "solution converged" in l for l in lines)
    if mode == "steady":
        bad = []
        for f, v in first.items():
            d, f0, f1 = decline(v)
            if d is None:
                continue
            ev.append(f"{f}:{f0:.1e}->{f1:.1e}({d:.1f}桁)")
            tol = th["V1.energy_residual_final_max"] if f in ENERGY_FIELDS else rtol
            if d < dmin and f1 > tol:
                bad.append(f)
        if converged:
            ev.append("SIMPLE converged マーカーあり")
        elif bad:
            ok = False
            ev.append(f"低下不足: {','.join(bad)}（< {dmin:g} 桁 かつ > 最終値上限）")
            fail = sc.Failure("numerical", "nonconvergence", f"残差低下不足: {','.join(bad)}",
                              f"{','.join(bad)} の初期残差が {dmin:g} 桁未満しか低下せず最終値も上限超過")
    else:
        late = [s for s in maxit_hits if s > n * 0.9]
        ev.append(f"{n} steps, 線形ソルバ反復上限({a.maxiter})到達 {len(maxit_hits)} 回（末尾10%: {len(late)}）")
        if late:
            ok = False
            fail = sc.Failure("numerical", "nonconvergence", "線形ソルバが末尾で反復上限に到達",
                              f"末尾10%で No Iterations >= {a.maxiter} が {len(late)} 回")
        for f, v in first.items():
            tail = [x for x in v[int(len(v) * 0.9):] if x is not None]
            if tail:
                ev.append(f"{f}:初期残差(末尾10%最大)={max(tail):.1e}")
    if mode == "steady" and maxit_hits:
        ev.append(f"線形ソルバ反復上限到達 {len(maxit_hits)} 回")
    cfl_max = th.get("V1.cfl_max")
    if cfl:
        ev.append(f"Co max={max(cfl):.3g}(末尾 {cfl[-1]:.3g})")
        if cfl_max is not None and max(cfl) > cfl_max:
            ok = False
            ev.append(f"Co max > {cfl_max:g}")
            fail = fail or sc.Failure("numerical", "instability", f"Co max={max(cfl):.3g} > {cfl_max:g}",
                                      f"Courant Number max={max(cfl):.3g}")
    if cum is not None:
        ev.append(f"連続誤差 cumulative(末尾)={cum:.2e}")
    if bound_steps:
        half = [s for s in bound_steps if s > n / 2]
        nb = len(set(half))
        ev.append(f"bounding: 全 {len(set(bound_steps))} step, 後半 {nb} step")
        if nb > th["V1.bounding_late_frac"] * (n / 2):
            ok = False
            ev.append(f"後半の bounding 率 > {th['V1.bounding_late_frac']:.0%}")
            fail = fail or sc.Failure("numerical", "instability", "後半に bounding が多発（乱流量・温度の負値クリップ）",
                                      f"後半 {nb} step で bounding")
    ev.append("閾値: " + th.fmt(*keys))
    return info, ok, ev, fail


def analyze_fluent(lines, a, th):
    cols, series_, prev, reset = None, None, -1, False
    for ln in lines:
        if RE_FL_HEAD.match(ln):
            toks = ln.split()
            cols = [t for t in toks[1:] if t != "time/iter"]
            series_ = series_ or {c: [] for c in cols}
            continue
        m = RE_FL_ROW.match(ln)
        if m and cols:
            it = int(m.group(1))
            if it < prev:
                reset = True
            prev = it
            vals = m.group(2).split()
            if len(vals) >= len(cols):
                for c, v in zip(cols, vals):
                    series_[c].append(fnum(v))
    if not series_ or not any(series_.values()):
        return {"solver": "fluent"}, None, [], None
    mode = a.mode if a.mode != "auto" else ("transient" if reset else "steady")
    info = {"solver": "fluent", "mode": mode, "steps": prev}
    dmin, rtol = res_limits(th)
    ev, ok, fail = [], True, None
    if mode == "steady":
        bad = []
        for c, v in series_.items():
            d, f0, f1 = decline(v)
            if d is None:
                continue
            ev.append(f"{c}:{f0:.1e}->{f1:.1e}({d:.1f}桁)")
            tol = th["V1.energy_residual_final_max"] if c in ENERGY_FIELDS else rtol
            if d < dmin and f1 > tol:
                bad.append(c)
        if any("solution is converged" in l for l in lines):
            ev.append("'solution is converged' マーカーあり（既定の収束判定は緩い場合がある。残差桁数で再確認）")
        if bad:
            ok = False
            ev.append(f"低下不足: {','.join(bad)}")
            fail = sc.Failure("numerical", "nonconvergence", f"残差低下不足: {','.join(bad)}",
                              f"{','.join(bad)} が {dmin:g} 桁未満の低下")
        ev.append("閾値: " + th.fmt("V1.residual_decline_min", "V1.residual_final_max", "V1.energy_residual_final_max"))
    else:
        ev.append("非定常: 時間ステップ内反復の低下は固定の閾値で判定しない。各ステップ末の残差を目視で確認（要確認）")
    rev = sum(1 for l in lines if re.search(r"(?i)reversed flow", l))
    if rev:
        ev.append(f"reversed flow 警告 {rev} 行")
    return info, ok, ev, fail


def analyze_flow3d(lines, pat, th):
    """FLOW-3D。パターンが未設定の項目は判定せず unknown 寄りにする。-> info, ok|None, ev, failure"""
    info = {"solver": "flow3d", "mode": "transient", "steps": 0}
    ev, ok, fail, judged = [], True, None, False
    sl = re.compile(pat["step_line"]) if pat["step_line"] else None
    steps = []
    if sl:
        for ln in lines:
            m = sl.search(ln)
            if m:
                try:
                    steps.append((m.group("cycle"), float(m.group("time")), float(m.group("dt"))))
                except (TypeError, ValueError):
                    pass
    n = len(steps)
    info["steps"] = n
    if sl and n == 0:
        ev.append("step_line に一致する行なし（パターンを実ログで確認）")
    if n:
        dts = [s[2] for s in steps]
        ev.append(f"{n} steps, t={steps[0][1]:g}→{steps[-1][1]:g}, dt min/max/last={min(dts):.3g}/{max(dts):.3g}/{dts[-1]:.3g}")
        judged = True
        ratio = dts[-1] / max(dts) if max(dts) > 0 else 1.0
        if ratio < th["V1.dt_collapse_ratio"]:
            ok = False
            ev.append(f"dt 崩壊: dt_last/dt_max={ratio:.2g} < {th['V1.dt_collapse_ratio']:g}")
            fail = sc.Failure("numerical", "instability", "時間刻みが崩壊（安定性限界・圧力反復で dt が縮小し続けた疑い）",
                              f"dt_last/dt_max={ratio:.2g}（step_line 解析）")
    if pat["pressure_nonconv"]:
        rxs = [re.compile(p) for p in pat["pressure_nonconv"]]
        hits = [i for i, ln in enumerate(lines, 1) if any(r.search(ln) for r in rxs)]
        judged = True
        if n:
            frac = len(hits) / n
            ev.append(f"圧力反復の非収束メッセージ {len(hits)} 行 / {n} steps ({frac:.1%})")
            if frac > th["V1.pressure_nonconv_frac"]:
                ok = False
                fail = fail or sc.Failure("numerical", "nonconvergence", "圧力反復の非収束が高頻度",
                                          f"非収束メッセージ {len(hits)} 行（初出 行 {hits[0]}）")
        else:
            ev.append(f"圧力反復の非収束メッセージ {len(hits)} 行（step_line 未設定のため頻度は判定せず）")
    if pat["dt_limit"]:
        cnt = {k: sum(1 for ln in lines if re.search(v, ln)) for k, v in pat["dt_limit"].items()}
        ev.append("dt 制限要因の行数: " + ", ".join(f"{k}={v}" for k, v in cnt.items()))
    nw = sum(1 for ln in lines for p in pat["warning"] if re.search(p, ln))
    if nw:
        ev.append(f"警告行 {nw}")
    if not judged:
        return info, None, ev, None
    ev.append("閾値: " + th.fmt("V1.dt_collapse_ratio", "V1.pressure_nonconv_frac") + "（パターンは要確認）")
    return info, ok, ev, fail


def detect_code(lines, name, a, f3_globs):
    if a.code != "auto":
        return a.code
    if any(RE_FL_HEAD.match(l) for l in lines):
        return "fluent"
    if any(fnmatch.fnmatch(name, g) for g in f3_globs):
        return "flow3d"
    return "openfoam"


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("run_dir")
    ap.add_argument("--log", nargs="+")
    ap.add_argument("--code", choices=("auto", "openfoam", "fluent", "flow3d"), default="auto")
    ap.add_argument("--mode", choices=("auto", "steady", "transient"), default="auto")
    ap.add_argument("--maxiter", type=int, default=1000, help="OpenFOAM 線形ソルバの maxIter（既定 1000）")
    ap.add_argument("--exit-status", type=int, help="PBS Exit_status（既定は job.yaml の該当 run）")
    ap.add_argument("--pattern", action="append", default=[], metavar="KEY=REGEX", help="FLOW-3D のログパターン上書き")
    ap.add_argument("--patterns-file", help="FLOW-3D のログパターン JSON")
    sc.add_threshold_args(ap)
    a = ap.parse_args()
    if not os.path.isdir(a.run_dir):
        sc.bad_input(f"run_dir がない: {a.run_dir}")
    try:
        pat = cfd_patterns.flow3d_patterns(a.patterns_file, a.pattern)
    except (ValueError, OSError, re.error) as e:
        sc.bad_input(f"パターン指定が不正: {e}")
    th = sc.load_thresholds(sc.locate(__file__, "thresholds.json"), sc.find_metadata(a.run_dir), a.threshold)
    if a.log:
        logs = a.log
    else:
        logs = set(glob.glob(os.path.join(a.run_dir, "log.*")) + glob.glob(os.path.join(a.run_dir, "*.log")))
        if a.code in ("auto", "flow3d"):
            for g in pat["log_globs"]:
                logs |= set(glob.glob(os.path.join(a.run_dir, g)))
        logs = sorted(p for p in logs if os.path.basename(p) != "pbs.log" and os.path.isfile(p))
    if not logs:
        sc.bad_input(f"ログなし: {a.run_dir}（log.* / *.log / FLOW-3D は --log か --patterns-file の log_globs）")

    pbs_fail = sc.classify_pbs(a.run_dir, a.exit_status)
    v0_bad, v0_ok, v0_unk, v1_bad, v1_ev, nsolver = [], [], [], [], [], 0
    v0_fails, v1_fails, comments = [], [], []
    for p in logs:
        with open(p, errors="replace") as f:
            lines = f.read().splitlines()
        name = os.path.basename(p)
        code = detect_code(lines, name, a, pat["log_globs"])
        if code == "flow3d":
            hit = scan_fatal(lines, pat["fatal"])
            nan = scan_fatal(lines, pat["nan"]) if not hit else None
            done = any(re.search(c, ln) for ln in lines for c in pat["complete"]) if pat["complete"] else None
            if hit:
                i, txt = hit
                v0_bad.append(f"{name}:{i + 1}: '{txt}'")
                cat, sub, why = classify_fatal(lines, i, F3_RULES)
                v0_fails.append(sc.Failure(cat, sub, why, f"{name}:{i + 1}: {txt}"))
            elif nan:
                i, txt = nan
                v0_bad.append(f"{name}:{i + 1}: NaN/Inf '{txt}'")
                v0_fails.append(sc.Failure("numerical", "nan", "NaN/Inf が出力に出現（最初の step・変数を特定）", f"{name}:{i + 1}: {txt}"))
            elif done is None:
                v0_unk.append(f"{name}: FLOW-3D の正常終了マーカー未設定（--pattern complete=... で指定。要確認）")
            elif done:
                v0_ok.append(f"{name}: 終了マーカーあり")
            else:
                v0_bad.append(f"{name}: 終了マーカー {pat['complete']} なし")
                v0_fails.append(sc.Failure("unknown", "", "終了マーカーなし（途中終了/walltime 切れの疑い。要確認）", f"{name}: 末尾に終了マーカーなし"))
            info, ok, ev, fail = analyze_flow3d(lines, pat, th)
        else:
            fluent = code == "fluent"
            hit = scan_fatal(lines, FL_FATAL if fluent else OF_FATAL)
            if hit:
                i, txt = hit
                v0_bad.append(f"{name}:{i + 1}: '{txt}'")
                cat, sub, why = classify_fatal(lines, i, FL_RULES if fluent else OF_RULES)
                v0_fails.append(sc.Failure(cat, sub, why, f"{name}:{i + 1}: {txt}"))
            elif fluent:
                v0_ok.append(f"{name}: エラーなし（Fluent は終了マーカー未確認）")
            elif has_end(lines):
                v0_ok.append(f"{name}: End")
            else:
                v0_bad.append(f"{name}: 終了マーカー 'End' なし（途中終了/walltime 切れ）")
                v0_fails.append(sc.Failure("unknown", "", "終了マーカー 'End' なし（途中終了。要確認）", f"{name}: 'End' なし"))
            info, ok, ev, fail = (analyze_fluent if fluent else analyze_openfoam)(lines, a, th)
        if ok is None:
            if code == "flow3d":
                comments.append(f"{name}: FLOW-3D の V1 パターン（step_line, pressure_nonconv）未設定、または一致なし")
            continue
        nsolver += 1
        comments.append(f"{name}: {info['solver']} {info['mode']} steps={info['steps']}")
        comments += [f"  {e}" for e in ev]
        v1_ev.append(f"{name}[{info['mode']}]: " + "; ".join(ev[:6]))
        if ok is False:
            v1_bad.append(name)
            if fail:
                v1_fails.append(fail)

    v0 = None
    if pbs_fail:
        v0 = sc.Verdict("V0", "fail", f"{pbs_fail.evidence}; {pbs_fail.category}/{pbs_fail.subcategory}")
    elif v0_bad:
        v0 = sc.Verdict("V0", "fail", "; ".join(v0_bad))
    elif v0_unk:
        v0 = sc.Verdict("V0", "unknown", "; ".join(v0_unk + v0_ok))
    else:
        v0 = sc.Verdict("V0", "pass", "; ".join(v0_ok))
    if nsolver:
        v1 = sc.Verdict("V1", "fail" if v1_bad else "pass", "; ".join(v1_ev) + "（QoI モニタの定常は cfd_steady.py で確認）")
    else:
        v1 = sc.Verdict("V1", "unknown", "ソルバログ（Solving for / residual 表 / FLOW-3D の step_line）なし。--log・--pattern で指定して再実行するか目視")
    fails = sorted(v0_fails, key=lambda f: RANK[f.category])
    failure = pbs_fail or (fails[0] if v0_bad and fails else None) or (v1_fails[0] if v1_bad and v1_fails else None)
    sys.exit(sc.emit([v0, v1], failure=failure, comments=comments))


if __name__ == "__main__":
    main()
