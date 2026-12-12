#!/usr/bin/env python3
"""FEM run ディレクトリのログから V0（正常終了）/ V1（反復収束）を判定し、job.yaml 用 YAML を出力する。

対応: Abaqus (.sta/.msg/.dat), MOOSE/PETSc (stdout ログ), CalculiX (stdout ログ, V1 は要目視),
      その他は --marker で終了マーカーを指定（V0 のみ）。
使い方: uv run python scripts/fem_check.py jobs/<job>/runs/<n> [--code auto|abaqus|moose|calculix] [--exit-status N]
                                   [--threshold V1.cutback_ratio_warn=0.2]
V1 を自動判定できないとき verdict: unknown（人が確認）。fail 時は failure: ブロック（scheduler/resource →
software/input/numerical の順。分類は references/core/failures.md）も出す。
終了コード: 0 = fail なし（unknown を含む）, 1 = fail あり, 2 = 入力不正（run_dir・ログなし）
"""
import argparse
import glob
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import simcheck as sc  # noqa: E402
from fem_common import thresholds  # noqa: E402

ABQ_OK = "THE ANALYSIS HAS COMPLETED SUCCESSFULLY"
ABQ_NG = "THE ANALYSIS HAS NOT BEEN COMPLETED"
# V1 を fail にするメッセージ（Abaqus .msg/.sta）。小文字で照合
ABQ_FATAL = ["too many attempts", "time increment required is less than the minimum"]
CRASH_RX = r"Segmentation fault|SIGSEGV"
MPI_RX = r"MPI_ABORT|MPI_Abort"
# 警告として notes に出すキーワード
ABQ_WARN_KEYS = ["numerical singularity", "zero pivot", "negative eigenvalue", "excessive distortion"]
FLOAT = re.compile(r"^[-+]?(\d+\.\d*|\.\d+)([eE][-+]?\d+)?$|^[-+]?\d+[eE][-+]?\d+$")


def read(path):
    with open(path, errors="replace") as f:
        return f.read()


def newest(paths):
    return max(paths, key=os.path.getmtime) if paths else None


def parse_sta(text):
    """.sta の増分行 → [{step, inc, att, iters, total_time, step_time, inc_time}]。
    列配置はversion により異なり得る（要確認）ため、小数表記の連続 3 値を (total, step, inc) 時間とみなす。"""
    rows = []
    for line in text.splitlines():
        m = re.match(r"^\s*(\d+)\s+(\d+)\s+(\d+)[A-Za-z]*\s+(.*)$", line)
        if not m:
            continue
        toks = m.group(4).split()
        idx = next((i for i in range(len(toks) - 2) if all(FLOAT.match(t) for t in toks[i:i + 3])), None)
        if idx is None:
            continue
        iters = int(toks[idx - 1]) if idx >= 1 and toks[idx - 1].isdigit() else None
        t = [float(x) for x in toks[idx:idx + 3]]
        rows.append({"step": int(m.group(1)), "inc": int(m.group(2)), "att": int(m.group(3)),
                     "iters": iters, "total_time": t[0], "step_time": t[1], "inc_time": t[2]})
    return rows


def sta_stats(rows):
    by_inc = {}
    for r in rows:
        k = (r["step"], r["inc"])
        by_inc[k] = max(by_inc.get(k, 0), r["att"])
    cut = sum(a - 1 for a in by_inc.values())
    iters = [r["iters"] for r in rows if r["iters"] is not None]
    dts = [r["inc_time"] for r in rows if r["inc_time"] > 0]
    return {"increments": len(by_inc), "cutbacks": cut,
            "incs_with_cutback": sum(1 for a in by_inc.values() if a > 1),
            "max_iters": max(iters) if iters else None,
            "min_dt": min(dts) if dts else None, "max_dt": max(dts) if dts else None,
            "final_total_time": rows[-1]["total_time"] if rows else None}


def count(text, pat):
    return len(re.findall(pat, text))


def hit(paths, rx):
    """paths のうち最初に rx（大小無視）が一致した 'file:line: text'。無ければ ''。"""
    for p in paths:
        if p and os.path.isfile(p):
            h = sc.grep_file(p, rx, re.I)
            if h:
                return f"{os.path.basename(p)}:{h[0]}: {h[1].strip()}"
    return ""


def classify_common(paths):
    """コード共通の software 層（crash / mpi_abort）。"""
    for sub, rx, det in (("mpi_abort", MPI_RX, "MPI_ABORT。最初に落ちた rank のログを探す"),
                         ("crash", CRASH_RX, "segfault")):
        ev = hit(paths, rx)
        if ev:
            return sc.Failure("software", sub, det, ev)
    return None


def check_abaqus(d, name, notes, th, inc_csv=None):
    sta = newest([p for p in glob.glob(os.path.join(d, "*.sta")) if not name or os.path.basename(p) == name + ".sta"])
    msg = newest(glob.glob(os.path.join(d, (name or "*") + ".msg")))
    dat = newest(glob.glob(os.path.join(d, (name or "*") + ".dat")))
    if not (sta or msg):
        return None
    st = read(sta) if sta else ""
    mg = read(msg) if msg else ""
    dt = read(dat) if dat else ""
    errs = count(mg, r"\*\*\*ERROR") + count(dt, r"\*\*\*ERROR")
    warns = count(mg, r"\*\*\*WARNING") + count(dt, r"\*\*\*WARNING")
    low = (st + mg + dt).lower()
    for k in ABQ_WARN_KEYS:
        n = low.count(k)
        if n:
            notes.append(f"'{k}' が {n} 回（物理か数値かを判別: check.md の失敗パターン）")
    done = ABQ_OK in st or ABQ_OK in mg
    notgood = ABQ_NG in st or ABQ_NG in mg
    ev0 = f"{os.path.basename(sta or msg)}: " + (f"'{ABQ_OK}'" if done else f"'{ABQ_NG}'" if notgood else "完了マーカーなし")
    ev0 += f"; ***ERROR={errs}, ***WARNING={warns}"
    v0 = "pass" if done and errs == 0 else "fail"
    rows = parse_sta(st)
    s = sta_stats(rows) if rows else None
    if inc_csv and rows:
        with open(inc_csv, "w") as f:
            f.write("step,inc,att,iters,total_time,step_time,inc_time\n")
            for r in rows:
                f.write(",".join("" if r[k] is None else str(r[k]) for k in
                                 ("step", "inc", "att", "iters", "total_time", "step_time", "inc_time")) + "\n")
    fatal = [k for k in ABQ_FATAL if k in low]
    if s:
        ev1 = (f"{os.path.basename(sta)}: {s['increments']} 増分, カットバック {s['cutbacks']} 回"
               f"（{s['incs_with_cutback']} 増分）, 最大反復 {s['max_iters']}, "
               f"Δt {s['min_dt']:.3g}–{s['max_dt']:.3g}, 最終時間 {s['final_total_time']:.6g}")
        lim = th.get("V1.cutback_ratio_warn")
        if lim is not None and s["increments"] and s["cutbacks"] / s["increments"] > lim:
            ev1 += f"; {th.fmt('V1.cutback_ratio_warn')}"
            notes.append(f"カットバック率 > {lim:g}: 接触・材料不安定の兆候。QoI への影響を確認")
    else:
        ev1 = ".sta の増分行を解析できず（陽解法または書式差。.msg を目視）"
    v1 = "pass" if done and not fatal and rows else "fail" if (fatal or not done) else None
    if fatal:
        ev1 += "; 検出: " + ", ".join(fatal)
    files = [msg, dat, sta]
    return {"code": "abaqus", "V0": (v0, ev0), "V1": (v1, ev1), "logs": [p for p in files if p],
            "classify": (lambda: classify_abaqus(files)) if "fail" in (v0, v1) else None}


def classify_abaqus(files):
    """Abaqus 層分類。根本原因に近い順: 特異（拘束不足）→ 要素歪み → 増分の打切り。"""
    f = classify_common(files)
    if f:
        return f
    ev = hit(files, r"zero pivot|numerical singularity")
    if ev:
        return sc.Failure("input", "parameter",
                          "特異（剛体モード・未接続・剛性 0 の疑い）（要確認: 座屈・材料不安定・接触なら numerical）", ev)
    ev = hit(files, r"excessive distortion")
    if ev:
        return sc.Failure("numerical", "instability", "要素の過大な歪み（メッシュ・要素タイプ・荷重増分を確認）", ev)
    ev = hit(files, r"too many attempts|time increment required is less than the minimum")
    if ev:
        return sc.Failure("numerical", "nonconvergence", "増分が収束せず打切り（接触・材料・座屈の不連続を確認）", ev)
    ev = hit(files, r"No such file|cannot open|could not open")
    if ev:
        return sc.Failure("input", "missing_file", "入力ファイルが開けない（要確認: メッセージ書式は version 依存）", ev)
    ev = hit(files, r"\*\*\*ERROR")
    return sc.Failure("unknown", "", "***ERROR あり。内容から入力不正か数値問題かを判断（要確認）", ev or "ログに完了マーカーなし")


def check_log(d, code, marker, notes):
    logs = [p for p in glob.glob(os.path.join(d, "*")) if os.path.isfile(p) and
            p.rsplit(".", 1)[-1] in ("log", "out", "txt", "err") and os.path.basename(p) != "pbs.log"]
    for p in sorted(logs, key=os.path.getmtime, reverse=True):
        t = read(p)
        base = os.path.basename(p)
        is_moose = "Nonlinear |R|" in t or "Finished Executing" in t or "Solve Converged" in t or "Solve Did NOT Converge" in t
        is_ccx = "CalculiX" in t or "Job finished" in t
        if code in ("auto", "moose") and is_moose:
            return check_moose(base, t, p, logs)
        if code in ("auto", "calculix") and is_ccx:
            return check_ccx(base, t, p, logs)
        if marker and marker in t:
            ok = "*** ERROR" not in t and "Traceback" not in t
            return {"code": "generic", "V0": ("pass" if ok else "fail", f"{base}: '{marker}'"),
                    "V1": (None, "--marker のみ。反復収束は別途判定"), "logs": logs,
                    "classify": None if ok else (lambda: classify_common([p]) or sc.Failure(
                        "unknown", "", "'*** ERROR' または Traceback あり（要確認）", hit([p], r"\*\*\* ERROR|Traceback")))}
    if marker and logs:
        return {"code": "generic", "V0": ("fail", f"{os.path.basename(logs[0])}: '{marker}' なし"),
                "V1": (None, "未判定"), "logs": logs,
                "classify": lambda: classify_common(logs) or sc.Failure(
                    "unknown", "", f"終了マーカー '{marker}' なし（要確認）", f"{os.path.basename(logs[0])}: マーカーなし")}
    return None


def check_moose(base, t, path, logs):
    solves, cur = [], None
    for m in re.finditer(r"^\s*(\d+)\s+Nonlinear \|R\| = ([0-9.eE+-]+)", t, re.M):
        i, r = int(m.group(1)), float(m.group(2))
        if i == 0:
            cur = [r]
            solves.append(cur)
        elif cur is not None:
            cur.append(r)
    bad = count(t, r"Solve Did NOT Converge")
    div = sorted(set(re.findall(r"DIVERGED_[A-Z_]+", t)))
    err = "*** ERROR ***" in t
    fin = "Finished Executing" in t
    ev0 = f"{base}: " + ("'Finished Executing'" if fin else "終了マーカーなし") + ("; '*** ERROR ***' あり" if err else "")
    v0 = "pass" if fin and not err else "fail"
    ev1 = f"{base}: {len(solves)} solve"
    if solves:
        its = [len(s) - 1 for s in solves]
        ratio = max(s[-1] / s[0] for s in solves if s[0] > 0) if any(s[0] > 0 for s in solves) else float("nan")
        ev1 += f", 非線形反復 最大 {max(its)} 平均 {sum(its) / len(its):.2f}, 最終/初期残差 最大 {ratio:.2g}"
    ev1 += f", 'Solve Did NOT Converge' {bad} 回" + (f", {', '.join(div)}" if div else "")
    v1 = "fail" if bad or div or not fin else "pass" if solves else None
    if not solves:
        ev1 += "（'Nonlinear |R|' 行なし。Console 出力が無効か線形問題）"
    return {"code": "moose", "V0": (v0, ev0), "V1": (v1, ev1), "logs": logs,
            "classify": (lambda: classify_moose(path, div, bad, err, fin)) if "fail" in (v0, v1) else None}


def classify_moose(path, div, bad, err, fin):
    f = classify_common([path])
    if f:
        return f
    if any(x in ("DIVERGED_FNORM_NAN", "DIVERGED_NANORINF") for x in div):
        return sc.Failure("numerical", "nan", "残差が NaN/Inf（最初に出た time step・変数を特定）",
                          hit([path], r"DIVERGED_FNORM_NAN|DIVERGED_NANORINF"))
    if "DIVERGED_DTOL" in div:
        return sc.Failure("numerical", "divergence", "残差が発散（初期値・dt・材料の非凸を確認）", hit([path], r"DIVERGED_DTOL"))
    if div or bad:
        return sc.Failure("numerical", "nonconvergence", "非線形反復が収束せず（初期値・dt・接線整合を確認）",
                          hit([path], r"DIVERGED_[A-Z_]+|Solve Did NOT Converge"))
    if err:
        ev = hit([path], r"Unable to open|Can't open|No such file|does not exist")
        if ev:
            return sc.Failure("input", "missing_file", "入力・メッシュファイルが開けない", ev)
        return sc.Failure("input", "parameter", "'*** ERROR ***'（要確認: 入力の誤りか実行時エラーかはメッセージで判断）",
                          hit([path], r"\*\*\* ERROR \*\*\*"))
    return sc.Failure("unknown", "", "終了マーカーなし。打切り原因を特定できない（要確認）", f"{os.path.basename(path)}: 'Finished Executing' なし")


def check_ccx(base, t, path, logs):
    fin = "Job finished" in t
    errs = count(t, r"^\s*\*ERROR")
    res = {"code": "calculix", "V0": ("pass" if fin and not errs else "fail",
                                      f"{base}: " + ("'Job finished'" if fin else "'Job finished' なし") + f"; *ERROR={errs}"),
           "V1": (None, "CalculiX の反復履歴は .cvg / stdout を目視（自動判定未対応）"), "logs": logs, "classify": None}
    if not (fin and not errs):
        res["classify"] = lambda: classify_ccx(path, errs)
    return res


def classify_ccx(path, errs):
    f = classify_common([path])
    if f:
        return f
    if errs:
        ev = hit([path], r"^\s*\*ERROR")
        if re.search(r"\*ERROR reading", ev):
            return sc.Failure("input", "syntax", "入力ファイルの構文エラー", ev)
        return sc.Failure("input", "parameter", "*ERROR（要確認: 入力の誤りか数値問題かはメッセージで判断）", ev)
    return sc.Failure("unknown", "", "'Job finished' なし。打切り原因を特定できない（要確認）", f"{os.path.basename(path)}: 'Job finished' なし")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("run_dir")
    ap.add_argument("--code", default="auto", choices=["auto", "abaqus", "moose", "calculix"])
    ap.add_argument("--name", help="Abaqus job 名（複数 .sta があるとき。拡張子なし）")
    ap.add_argument("--exit-status", type=int, help="qstat -xf の Exit_status（省略時は job.yaml の該当 run）")
    ap.add_argument("--marker", help="その他コード用の終了マーカー文字列")
    ap.add_argument("--inc-csv", help="Abaqus .sta の増分履歴を CSV 出力（Δt 履歴の作図用）")
    sc.add_threshold_args(ap)
    a = ap.parse_args()
    if not os.path.isdir(a.run_dir):
        sc.bad_input(f"run_dir がない: {a.run_dir}")
    th = thresholds(__file__, a.run_dir, a.threshold)
    notes = []
    res = None
    if a.code in ("auto", "abaqus"):
        res = check_abaqus(a.run_dir, a.name, notes, th, a.inc_csv)
    if res is None and a.code != "abaqus":
        res = check_log(a.run_dir, a.code, a.marker, notes)
    if res is None:
        sc.bad_input("判定不能: 既知のログ（.sta/.msg, MOOSE/CalculiX の stdout）なし。--marker を指定するか目視")
    v0, e0 = res["V0"]
    v1, e1 = res["V1"]
    failure = sc.classify_pbs(a.run_dir, a.exit_status)       # scheduler / resource 層
    if failure:
        v0, e0 = "fail", f"{e0}; {failure.evidence}"
        v1, e1 = "unknown", "V0 fail（scheduler/resource 層）のため V1 は未判定。ログは途中で切れている可能性"
    else:
        es = a.exit_status if a.exit_status is not None else sc.read_run_record(a.run_dir).get("exit_status")
        if es not in (None, 0):
            v0, e0 = "fail", f"{e0}; Exit_status={es}"
        elif es == 0:
            e0 += "; Exit_status=0"
        if v0 == "fail" or v1 == "fail":
            # アプリのログ由来の層（license 等は stdout にも出るので PBS 規則を再走査）
            extra = tuple(os.path.basename(p) for p in res["logs"])
            failure = sc.classify_pbs(a.run_dir, a.exit_status, log_files=("pbs.log",) + extra)
            if not failure and res["classify"]:
                failure = res["classify"]()
            if not failure:
                failure = sc.Failure("unknown", "", f"Exit_status={es} だがログは正常終了（要確認: ラッパ・後処理）" if es not in (None, 0)
                                     else "fail の原因を分類できない（要確認）", e0)
    verdicts = [sc.Verdict("V0", v0, e0), sc.Verdict("V1", v1 or "unknown", e1)]
    notes = [f"code={res['code']}"] + ([] if v1 else ["V1 は人手確認"]) + notes
    sys.exit(sc.emit(verdicts, failure=failure if "fail" in (v0, v1) else None, comments=notes))


if __name__ == "__main__":
    main()
