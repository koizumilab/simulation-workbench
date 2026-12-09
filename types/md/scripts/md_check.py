#!/usr/bin/env python3
"""run ディレクトリの LAMMPS / GROMACS ログから V0（正常終了）・V1（反復収束）を判定し、
job.yaml の `verification:` に貼れる YAML（fail 時は `failure:` ブロックも）を stdout に出す。

  uv run python scripts/md_check.py jobs/<job>/runs/<n> [--expect-step N] [--exit-status N] [--threshold KEY=VALUE]

- ログは run_dir 直下の `log*` / `*.log`（pbs.log 除く）を全て検査（多段 em/nvt/npt/md に対応）。
- scheduler/resource 層は simcheck.classify_pbs（Exit_status と pbs.log）。software 以降はアプリのログ文字列で分類。
- 閾値は references/type/thresholds.json（V1.dangerous_builds_max, V1.kspace_rel_force_accuracy_max）。
- 終了コード: 0=fail なし / 1=fail あり / 2=入力不正（run_dir なし・対応ログなし）。
- 自動判定できない項目は verdict: unknown（人が確認して pass/fail に書き換える）。V2 以降は対象外。
"""
import argparse
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import simcheck as sc  # noqa: E402
import md_common as c  # noqa: E402

NAN = c.NAN
GMX_FATAL = re.compile(r"Fatal error|particles moved more than|Segmentation fault|can not be settled|Software inconsistency")
GOOD_MIN_STOP = ("energy tolerance", "force tolerance")

# (regex, category, subcategory, 説明)。上から最初に一致したものを採る。層の上流を先に。
LMP_RULES = [
    (r"Segmentation fault", "software", "crash", "セグメンテーション違反"),
    (r"Cannot open|No such file", "input", "missing_file", "入力・ポテンシャル・restart ファイルが開けない"),
    (r"Unknown command|Unrecognized|Illegal .* command", "input", "syntax", "入力スクリプトの構文エラー"),
    (r"Neighbor list overflow", "input", "parameter", "近接リストあふれ（neigh_modify one の不足。要確認）"),
    (r"Lost atoms|Out of range atoms|Bond atoms .* missing", "numerical", "instability", "原子消失（爆発・重なり・Δt 過大の疑い）"),
]
GMX_RULES = [
    (r"Segmentation fault", "software", "crash", "セグメンテーション違反"),
    (r"Software inconsistency", "software", "other", "GROMACS 内部の整合性エラー"),
    (r"No such file|does not exist|Could not open|cannot open", "input", "missing_file", "入力ファイルが開けない"),
    (r"particles moved more than|can not be settled", "numerical", "instability", "粒子の過大移動・settle 失敗（爆発の疑い）"),
]
RANK = {k: i for i, k in enumerate(sc.FAILURE_CATEGORIES)}


def find_logs(d):
    out = []
    for f in sorted(os.listdir(d)):
        p = os.path.join(d, f)
        if f == "pbs.log" or not os.path.isfile(p):
            continue
        if f.startswith("log") or f.endswith(".log"):
            out.append(p)
    return out


def detect(text):
    if re.search(r"^LAMMPS \(", text, re.M) or "Total wall time:" in text or "Loop time of" in text:
        return "lammps"
    if "GROMACS" in text or "Started mdrun" in text or "Finished mdrun" in text or "Steepest Descents" in text:
        return "gromacs"
    return None


def short(s, n=70):
    s = " ".join(s.split())
    return s if len(s) <= n else s[: n - 1] + "…"


class Res:
    """1 ログ分の結果。ok は True / False / None（unknown）。cands は (層 rank, Failure)。"""

    def __init__(self, name):
        self.name, self.v0, self.v1, self.ok0, self.ok1, self.notes, self.cands = name, [], [], True, True, [], []

    def fail0(self, msg):
        self.ok0 = False
        self.v0.append(msg)

    def fail1(self, msg):
        self.ok1 = False
        self.v1.append(msg)

    def cand(self, cat, sub, detail, ln, line, action=""):
        ev = f"{self.name}:{ln}: {short(line, 100)}" if ln else f"{self.name}: {line}"
        self.cands.append((RANK[cat], sc.Failure(cat, sub, detail, ev, action)))


def first(lines, rx, skip=None):
    """(行番号, 行) か (0, '')。"""
    r = re.compile(rx)
    for i, l in enumerate(lines, 1):
        if r.search(l) and not (skip and skip(l)):
            return i, l.strip()
    return 0, ""


def apply_rules(res, lines, rules):
    for rx, cat, sub, desc in rules:
        ln, line = first(lines, rx)
        if ln:
            res.cand(cat, sub, desc, ln, line)
            return True
    return False


def check_lammps(path, text, o, th):
    res = Res(os.path.basename(path))
    lines = text.splitlines()
    sc_ = c.lammps_scan(text)
    if not sc_["finished"]:
        res.fail0("終了マーカー `Total wall time` なし")
        res.cand("unknown", "", "終了マーカーなし。異常終了か打切り（要確認: pbs.log・ログ末尾）", 0, "`Total wall time` なし", "report")
    if sc_["errors"]:
        res.fail0(f"エラー {len(sc_['errors'])} 件: {short(sc_['errors'][0][1])}")
        if not apply_rules(res, lines, LMP_RULES):
            ln, line = sc_["errors"][0]
            res.cand("unknown", "", "分類できない LAMMPS エラー（要確認）", ln, line)
    if sc_["nan"]:
        ln, line = sc_["nan"][0]
        res.fail0(f"nan/inf 行 {len(sc_['nan'])} 件: {short(line)}")
        res.cand("numerical", "nan", "thermo に nan/inf（最初に出た step を確認）", ln, line)
    if sc_["warnings"]:
        res.notes.append("WARNING: " + "; ".join(f"{k} x{n}" for k, n in sc_["warnings"].most_common(3)))
    secs = c.parse_lammps_thermo(path)
    last = secs[-1]["rows"][-1][0] if secs and secs[-1]["rows"] else None
    if o.expect_step is not None:
        if last is None or last < o.expect_step:
            res.fail0(f"最終 thermo Step={last} < 期待 {o.expect_step}（timeout/打切りの疑い）")
            res.cand("unknown", "", "最終 Step が目標未達。timer timeout・walltime 打切りなら extend（要確認: pbs.log と照合）",
                     0, f"最終 Step={last}, 期待 {o.expect_step:g}", "report")
        else:
            res.v0.append(f"最終 Step={last:.0f} >= {o.expect_step:g}")
    elif last is not None:
        res.v0.append(f"最終 thermo Step={last:.0f}")
    # V1
    for ln, crit in sc_["min_stops"]:
        if crit in GOOD_MIN_STOP:
            res.v1.append(f"最小化停止理由 '{crit}'")
        else:
            res.fail1(f"最小化停止理由 '{crit}'（要確認: 収束とみなせない）")
            res.cand("numerical", "nonconvergence", f"最小化が '{crit}' で停止（収束せず）", ln, lines[ln - 1])
    kd = "V1.dangerous_builds_max"
    if sc_["dangerous"]:
        mx = max(n for _, n in sc_["dangerous"])
        if mx > th[kd]:
            res.fail1(f"Dangerous builds 最大={mx} > {th.fmt(kd)}")
            ln = next(i for i, n in sc_["dangerous"] if n > th[kd])
            res.cand("numerical", "instability", "近接リストの更新不足（skin 不足・Δt 過大・高速粒子）", ln, lines[ln - 1])
        else:
            res.v1.append(f"Dangerous builds 最大={mx} ({th.fmt(kd)})")
    elif sc_["dangerous_unchecked"]:
        res.notes.append("Dangerous builds not checked（neigh_modify check no）")
    kk = "V1.kspace_rel_force_accuracy_max"
    if sc_["kspace_acc"]:
        mx = max(v for _, v in sc_["kspace_acc"])
        if mx > th[kk]:
            res.fail1(f"kspace 相対力精度 {mx:.2e} > {th.fmt(kk)}")
            ln = next(i for i, v in sc_["kspace_acc"] if v > th[kk])
            res.cand("input", "parameter", "kspace の力精度が閾値に未達（kspace_modify の精度設定）", ln, lines[ln - 1])
        else:
            res.v1.append(f"kspace 相対力精度 {mx:.2e} ({th.fmt(kk)})")
    if not res.v1:
        res.v1.append("判定対象（最小化・近接リスト・kspace）の記録なし → 人手確認")
        res.ok1 = None if res.ok1 else res.ok1
    return res


def check_gromacs(path, text, o, th):
    res = Res(os.path.basename(path))
    lines = text.splitlines()
    if not re.search(r"Finished mdrun", text):
        res.fail0("終了マーカー `Finished mdrun` なし")
        res.cand("unknown", "", "終了マーカーなし。異常終了か打切り（要確認: pbs.log・ログ末尾）", 0, "`Finished mdrun` なし", "report")
    fat = [l.strip() for l in lines if GMX_FATAL.search(l)]
    if fat:
        res.fail0(f"致命的メッセージ {len(fat)} 件: {short(fat[0])}")
        if not apply_rules(res, lines, GMX_RULES):
            ln, line = first(lines, GMX_FATAL.pattern)
            res.cand("unknown", "", "分類できない GROMACS 致命的エラー（要確認）", ln, line)
    nan = [l for l in lines if NAN.search(l)]
    if nan:
        res.fail0(f"nan/inf 行 {len(nan)} 件: {short(nan[0])}")
        ln, line = first(lines, NAN.pattern)
        res.cand("numerical", "nan", "nan/inf が出現（最初に出た step を確認）", ln, line)
    m = re.search(r"Performance:\s+([\d.]+)", text)
    if m:
        res.notes.append(f"性能 {m.group(1)} ns/day")
    # V1
    lincs = sum(1 for l in lines if "LINCS WARNING" in l)
    if lincs:
        res.fail1(f"LINCS WARNING {lincs} 件")
        ln, line = first(lines, "LINCS WARNING")
        res.cand("numerical", "instability", "拘束の収束不良（Δt 過大・最小化不足・トポロジ誤り）", ln, line)
    if re.search(r"did not converge to Fmax", text):
        res.fail1("EM: Fmax 未収束 (did not converge to Fmax)")
        ln, line = first(lines, "did not converge to Fmax")
        res.cand("numerical", "nonconvergence", "EM が要求 Fmax に未収束", ln, line)
    elif re.search(r"converged to machine precision", text):
        res.fail1("EM: machine precision で停止、要求 Fmax 未達（要確認）")
        ln, line = first(lines, "converged to machine precision")
        res.cand("numerical", "nonconvergence", "EM が machine precision で停止（要求 Fmax 未達。要確認）", ln, line)
    else:
        m = re.search(r"converged to Fmax < ([\d.eE+-]+) in (\d+) steps", text)
        if m:
            res.v1.append(f"EM: Fmax < {m.group(1)} に {m.group(2)} step で収束")
    if "Pressure scaling more than 1%" in text:
        res.notes.append("Pressure scaling more than 1%（未平衡・PR 浴の不安定の疑い）")
    if not res.v1:
        res.v1.append("LINCS WARNING なし（EM・拘束以外の V1 指標なし）")
    return res


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("run_dir")
    ap.add_argument("--expect-step", type=float, help="LAMMPS: 到達すべき最終ステップ（thermo の Step）")
    ap.add_argument("--exit-status", type=int, help="PBS Exit_status（既定: job.yaml の該当 run）")
    sc.add_threshold_args(ap)
    o = ap.parse_args()

    if not os.path.isdir(o.run_dir):
        sc.bad_input(f"run_dir がない: {o.run_dir}")
    th = sc.load_thresholds(sc.locate(__file__, "thresholds.json"), sc.find_metadata(o.run_dir), o.threshold)
    results = []
    for p in find_logs(o.run_dir):
        with open(p, errors="replace") as f:
            text = f.read()
        code = detect(text)
        if code is None:
            continue
        results.append((code, (check_lammps if code == "lammps" else check_gromacs)(p, text, o, th)))
    if not results:
        sc.bad_input(f"{o.run_dir}: LAMMPS/GROMACS のログが見つかりません")

    multi = len(results) > 1
    ok0 = all(r.ok0 for _, r in results)
    ok1 = False if any(r.ok1 is False for _, r in results) else (None if any(r.ok1 is None for _, r in results) else True)
    e0 = [(f"{r.name}: " if multi else "") + ("; ".join(r.v0) or "異常なし") for _, r in results]
    e1 = [(f"{r.name}: " if multi else "") + "; ".join(r.v1) for _, r in results]
    cands = [x for _, r in results for x in r.cands]

    pbs = sc.classify_pbs(o.run_dir, o.exit_status)
    if pbs:
        ok0 = False
        e0.append(f"{pbs.category}/{pbs.subcategory}: {short(pbs.evidence, 100)}")
    failure = pbs or (min(cands, key=lambda x: x[0])[1] if cands else None)

    verdicts = [
        sc.Verdict("V0", "pass" if ok0 else "fail", " | ".join(e0)),
        sc.Verdict("V1", "unknown" if ok1 is None else "pass" if ok1 else "fail", " | ".join(e1)),
    ]
    comments = [f"{r.name} [{code}] V0={'pass' if r.ok0 else 'fail'} V1="
                f"{'unknown' if r.ok1 is None else 'pass' if r.ok1 else 'fail'}" for code, r in results]
    comments += [f"{r.name}: {n}" for _, r in results for n in r.notes]
    sys.exit(sc.emit(verdicts, failure, comments))


if __name__ == "__main__":
    main()
