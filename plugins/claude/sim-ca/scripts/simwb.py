#!/usr/bin/env python3
"""simulation-workbench helper (stdlib only; PyYAML があれば厳密に検査).

記録:
  new-exp <slug> [--root experiments]   experiments/exp_<YYYYMMDD>-<slug>/ を作成
  new-job <exp_dir> <job-id> [--param k=v ...] [--seed N]   jobs/<job-id>/job.yaml を作成
  status [exp_dir ...] [--no-qstat]     phase・job・最新 run・判定を表示
  validate [exp_dir ...] [--schema FILE]  metadata.yaml / job.yaml / README.md の必須項目・failure・schema（system, params）を検査
  index [--root experiments]            experiments/README.md（exp 一覧）を生成
  guard <exp_dir> --gate design|input|check|analyze [--job J] [--json]  ガードレール評価 → <exp_dir>/.guard/<gate>.json
  migrate <exp_dir> [--apply]           旧構造の metadata.yaml を新構造へ移行（既定 dry-run。行ベース編集、手動項目は表示のみ）
  render <template> <job_dir> [-o out]  基準 input の {{param}} を job.yaml params・seed と design.fixed で差し込む
検証:
  conv <csv> --x X --y Y --tol T        逐次細分化の相対変化（V2/V4）
  gci --phi f1 f2 f3 --h h1 h2 h3 [--p-theory p]   Richardson 外挿・観測次数・GCI（V2）
  blockavg <file> [--col NAME|IDX] [--skip N]  平衡化検出・ブロック平均・統計的非効率（V3）
  concat <out.csv> <in1.csv> <in2.csv> ... [--time-col NAME|IDX]  extend した run の時系列を時刻で連結（後の run 優先）
判定値（verdict）: pass | fail | n/a | unknown（references/core/verification.md）
"""
import argparse
import csv
import datetime as dt
import json
import math
import os
import re
import statistics
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import simcheck  # noqa: E402  共通の判定モジュール（verdict / failure 定数、schema 検証）
import simguard  # noqa: E402  ガードレール実行器
TEMPLATES = os.path.join(os.path.dirname(HERE), "templates")
ROOT_DEFAULT = "experiments"
PHASES = ["aim", "system", "design", "input", "run", "check", "analyze", "done"]
JOB_STATUS = ["planned", "prepared", "ready", "submitted", "running", "finished", "passed", "failed", "excluded"]
VERDICTS = list(simcheck.VERDICTS)
README_SECTIONS = ["## 概要", "## 目的", "## 判断ログ", "## 検証", "## 結果", "## 結論"]


# ---------- yaml reading ----------
def load_yaml(path):
    """simcheck.load_yaml（PyYAML が無くても簡易パーサで読む）。読めない構文なら None（呼び出し側が簡易検査に落ちる）。"""
    try:
        return simcheck.load_yaml(path)
    except (OSError, ValueError):
        return None


def read_scalar(path, key):
    """'a.b' 形式のキーの値。PyYAML が無い場合は最初に一致した行（ブロック形式のみ）。"""
    if not os.path.isfile(path):
        return None
    d = load_yaml(path)
    if d is not None:
        for k in key.split("."):
            d = d.get(k) if isinstance(d, dict) else None
        return d
    last = key.split(".")[-1]
    with open(path) as f:
        for line in f:
            m = re.match(rf"^\s*{re.escape(last)}:\s*(.*?)\s*(#.*)?$", line)
            if m:
                v = m.group(1).strip().strip('"\'')
                return None if v in ("", "null", "~") else v
    return None


def last_run(job_yaml):
    """job.yaml の runs[] の最後の要素（dict）。PyYAML 無しでは `- run:` ブロックを正規表現で読む。"""
    if not os.path.isfile(job_yaml):
        return None
    d = load_yaml(job_yaml)
    if d is not None:
        runs = d.get("runs") or []
        return runs[-1] if runs else None
    with open(job_yaml) as f:
        text = f.read()
    m = re.search(r"^runs:\s*\n(.*?)(?=^\S|\Z)", text, re.M | re.S)
    if not m:
        return None
    blocks = re.split(r"^\s*-\s+(?=run:)", m.group(1), flags=re.M)[1:]
    if not blocks:
        return None
    out = {}
    for line in blocks[-1].splitlines():
        kv = re.match(r"^\s*(\w+):\s*(.*?)\s*(#.*)?$", line)
        if kv and kv.group(1) not in out:
            v = kv.group(2).strip('"\'')
            out[kv.group(1)] = None if v in ("", "null", "~") else v
    return out


def find_exps(root):
    if not os.path.isdir(root):
        return []
    return sorted(os.path.join(root, x) for x in os.listdir(root)
                  if x.startswith("exp_") and os.path.isfile(os.path.join(root, x, "metadata.yaml")))


def today():
    return f"{dt.date.today()}"


def render(path, repl):
    with open(path) as f:
        s = f.read()
    for k, v in repl.items():
        s = s.replace(k, v)
    return s


def write_new(path, text):
    if os.path.exists(path):
        sys.exit(f"既に存在: {path}")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w") as f:
        f.write(text)


# ---------- new-exp / new-job ----------
def cmd_new_exp(a):
    if not re.fullmatch(r"[a-z0-9][a-z0-9-]*", a.slug):
        sys.exit("slug は英小文字・数字・'-' のみ")
    exp_id = f"{dt.date.today():%Y%m%d}-{a.slug}"
    d = os.path.join(a.root, f"exp_{exp_id}")
    if os.path.exists(d):
        sys.exit(f"既に存在: {d}")
    os.makedirs(os.path.join(d, "jobs"))
    os.makedirs(os.path.join(d, "analysis"))
    write_new(os.path.join(d, "metadata.yaml"),
              render(os.path.join(TEMPLATES, "metadata.yaml"), {"YYYYMMDD-slug": exp_id, "YYYY-MM-DD": today()}))
    write_new(os.path.join(d, "README.md"),
              render(os.path.join(TEMPLATES, "README.md"), {"exp_<id>": f"exp_{exp_id}"})
              .replace("理由（根拠ファイル） -->\n", f"理由（根拠ファイル） -->\n- {today()} [aim] exp を作成\n", 1))
    print(d)


def cmd_new_job(a):
    if not re.fullmatch(r"j\d{2}-[a-z0-9][a-z0-9.-]*", a.job_id):
        sys.exit("job-id は j<2桁>-<短名>（英小文字・数字・'.'・'-'）")
    if not os.path.isfile(os.path.join(a.exp_dir, "metadata.yaml")):
        sys.exit(f"{a.exp_dir}/metadata.yaml がありません")
    params = {}
    for p in a.param:
        k, _, v = p.partition("=")
        params[k] = v
    ptxt = "{" + ", ".join(f"{k}: {v}" for k, v in params.items()) + "}"
    text = render(os.path.join(TEMPLATES, "job.yaml"), {"JOB_ID": a.job_id})
    text = re.sub(r"^params: \{\}", f"params: {ptxt}", text, flags=re.M)
    if a.seed is not None:
        text = re.sub(r"^seed: null", f"seed: {a.seed}", text, flags=re.M)
    write_new(os.path.join(a.exp_dir, "jobs", a.job_id, "job.yaml"), text)
    print(os.path.join(a.exp_dir, "jobs", a.job_id))
    print("# metadata.yaml の design.jobs にも追加すること")


# ---------- status ----------
def qstat_state(pbs_id):
    try:
        out = subprocess.run(["qstat", "-xf", pbs_id], capture_output=True, text=True, timeout=20).stdout
    except (OSError, subprocess.TimeoutExpired):
        return None, None
    st = re.search(r"job_state = (\w)", out)
    ex = re.search(r"Exit_status = (-?\d+)", out)
    return (st.group(1) if st else None), (ex.group(1) if ex else None)


def exp_dirs_arg(a):
    dirs = a.exp_dirs or find_exps(a.root)
    if not dirs:
        sys.exit(f"exp が見つかりません（{a.root}/exp_*/metadata.yaml が無い）")
    return dirs


def cmd_status(a):
    for d in exp_dirs_arg(a):
        y = os.path.join(d, "metadata.yaml")
        print(f"## {os.path.basename(d.rstrip('/'))}  type={read_scalar(y, 'type')} "
              f"kind={read_scalar(y, 'kind')} phase={read_scalar(y, 'phase')}")
        print(f"  {simguard.status_line(d)}")
        jd = os.path.join(d, "jobs")
        jobs = sorted(os.listdir(jd)) if os.path.isdir(jd) else []
        if not jobs:
            print("  (jobs なし)")
        for j in jobs:
            jy = os.path.join(jd, j, "job.yaml")
            st = read_scalar(jy, "status")
            r = last_run(jy)
            if not r:
                print(f"  {j:30s} status={st} run=-")
                continue
            pid, ex = r.get("pbs_id"), r.get("exit_status")
            extra = ""
            if pid and ex is None and not a.no_qstat:
                s, e = qstat_state(str(pid))
                extra = f" qstat={s}" + (f" exit={e}" if e is not None else "")
            print(f"  {j:30s} status={st} run={r.get('run')} pbs={pid} exit={ex} verdict={r.get('verdict')}{extra}")


# ---------- validate ----------
def check_entries(entries, where, errs, warns):
    """verification エントリ {Vn: {verdict, evidence}} の verdict 集合と evidence を検査。"""
    if not isinstance(entries, dict):
        return
    for lv, e in entries.items():
        if not isinstance(e, dict):
            errs.append(f"{where}.{lv}: {{verdict, evidence}} の形でない")
            continue
        v = e.get("verdict")
        if v is None:
            continue
        if v not in VERDICTS:
            errs.append(f"{where}.{lv}: verdict が不正 '{v}'（{' | '.join(VERDICTS)}）")
        elif v in ("pass", "fail") and not str(e.get("evidence") or "").strip():
            warns.append(f"{where}.{lv}: verdict={v} なのに evidence が空")


def gate_entries(entries, levels, where, errs):
    """phase が analyze 以降: required の判定が pass/n/a であること。"""
    for lv in levels:
        e = (entries or {}).get(lv)
        if not isinstance(e, dict):
            continue
        v = e.get("verdict")
        if v is None:
            errs.append(f"{where}.{lv}: verdict が空（analyze 以降は必須）")
        elif v in ("fail", "unknown"):
            errs.append(f"{where}.{lv}: verdict={v} が残っている（unknown は人が確認して pass/fail に書き換える）")


def validate_simple_verdicts(my, job_files, phase, errs, warns):
    """PyYAML なし: フロー形式 `Vn: {verdict: x, ...}` を正規表現で読む簡易検査。"""
    pat = re.compile(r"\b(V\d)\s*:\s*\{\s*verdict:\s*([^,}\s#]*)(?:\s*,\s*evidence:\s*(\"[^\"]*\"|'[^']*'|[^}]*))?")
    with open(my) as f:
        mt = f.read()
    rq = re.search(r"^\s*required:\s*\[([^\]]*)\]", mt, re.M)
    req = [x.strip().strip('"\'') for x in rq.group(1).split(",")] if rq else []
    gate = phase in ("analyze", "done")
    for path in [my] + job_files:
        with open(path) as f:
            text = f.read()
        if path != my and gate and re.search(r"^status:\s*excluded\b", text, re.M):
            continue
        where = os.path.relpath(path, os.path.dirname(my))
        for lv, v, ev in pat.findall(text):
            v = v.strip('"\'')
            if v in ("", "null", "~"):
                continue
            if v not in VERDICTS:
                errs.append(f"{where}.{lv}: verdict が不正 '{v}'（{' | '.join(VERDICTS)}）")
            elif v in ("pass", "fail") and not ev.strip().strip('"\'').strip():
                warns.append(f"{where}.{lv}: verdict={v} なのに evidence が空")
            elif gate and lv in req and v in ("fail", "unknown"):
                errs.append(f"{where}.{lv}: verdict={v} が残っている")


def failure_errors(r, where):
    """verdict=fail の run: failure.category が集合内、subcategory/action も集合内（ERROR/WARN のリスト）。"""
    errs, warns = [], []
    f = r.get("failure")
    cat = f.get("category") if isinstance(f, dict) else None
    if cat not in simcheck.FAILURE_CATEGORIES:
        errs.append(f"{where}: verdict=fail なのに failure.category が無い/不正 '{cat}'"
                    f"（{' | '.join(simcheck.FAILURE_CATEGORIES)}。references/core/failures.md）")
        return errs, warns
    sub = f.get("subcategory")
    if sub not in (None, "") and sub not in simcheck.FAILURE_CATEGORIES[cat]:
        warns.append(f"{where}: failure.subcategory '{sub}' は {cat} の一覧外（{' | '.join(simcheck.FAILURE_CATEGORIES[cat]) or '-'}）")
    act = f.get("action")
    if act in (None, ""):
        warns.append(f"{where}: failure.action が空（{' | '.join(simcheck.ACTIONS)}）")
    elif act not in simcheck.ACTIONS:
        errs.append(f"{where}: failure.action が不正 '{act}'（{' | '.join(simcheck.ACTIONS)}）")
    if not str(f.get("evidence") or "").strip():
        warns.append(f"{where}: failure.evidence が空")
    return errs, warns


def validate_simple_failures(job_files, root, errs, warns):
    """PyYAML なし: runs[] の各ブロックで verdict: fail なら failure の category を正規表現で確認。"""
    for path in job_files:
        with open(path) as f:
            text = f.read()
        m = re.search(r"^runs:\s*\n(.*?)(?=^\S|\Z)", text, re.M | re.S)
        for block in re.split(r"^\s*-\s+(?=run:)", m.group(1), flags=re.M)[1:] if m else []:
            if not re.search(r"^\s*verdict:\s*fail\b", block, re.M):
                continue
            run = re.match(r"run:\s*(\S+)", block)
            where = f"{os.path.relpath(path, root)} run {run.group(1) if run else '?'}"
            cm = re.search(r"\bcategory:\s*([\w-]+)", block)
            if not cm or cm.group(1) not in simcheck.FAILURE_CATEGORIES:
                errs.append(f"{where}: verdict=fail なのに failure.category が無い/不正 '{cm.group(1) if cm else None}'"
                            f"（{' | '.join(simcheck.FAILURE_CATEGORIES)}）")
                continue
            sm = re.search(r"\bsubcategory:\s*([\w-]+)", block)
            if sm and sm.group(1) != "null" and sm.group(1) not in simcheck.FAILURE_CATEGORIES[cm.group(1)]:
                warns.append(f"{where}: failure.subcategory '{sm.group(1)}' は {cm.group(1)} の一覧外")
            am = re.search(r"\baction:\s*([\w-]+)", block)
            if am and am.group(1) not in simcheck.ACTIONS:
                errs.append(f"{where}: failure.action が不正 '{am.group(1)}'（{' | '.join(simcheck.ACTIONS)}）")


def default_schema_path():
    """プラグイン内の ../references/type/schema.json（無ければ None）。"""
    p = os.path.join(HERE, "..", "references", "type", "schema.json")
    return os.path.normpath(p) if os.path.isfile(p) else None


def schema_errors(schema, value, key, where, errs):
    sub = schema.get(key)
    if isinstance(sub, dict) and isinstance(value, dict):
        errs += [f"{where}: {e}" for e in simcheck.validate_schema(value, sub, key)]


def validate_exp(d, schema_path=None, guard=True):
    errs, warns = [], []
    my, rd = os.path.join(d, "metadata.yaml"), os.path.join(d, "README.md")
    name = os.path.basename(d.rstrip("/"))
    if not re.fullmatch(r"exp_\d{8}-[a-z0-9][a-z0-9-]*", name):
        errs.append(f"ディレクトリ名が exp_<YYYYMMDD>-<slug> でない: {name}")
    if not os.path.isfile(my):
        return [f"{my} がない"], []
    if not os.path.isfile(rd):
        errs.append(f"{rd} がない")
    else:
        with open(rd) as f:
            r = f.read()
        errs += [f"README.md に節 '{s}' がない" for s in README_SECTIONS if s not in r]
    m = load_yaml(my)
    jobs_dir = os.path.join(d, "jobs")
    job_dirs = sorted(os.listdir(jobs_dir)) if os.path.isdir(jobs_dir) else []
    if m is None:
        warns.append("metadata.yaml / job.yaml のいずれかが YAML として読めない（構文エラーまたは未対応構文）ため構造検査は簡易版")
        for k in ["id", "type", "kind", "phase", "question", "qoi", "decision", "vary", "fixed", "required"]:
            if read_scalar(my, k) is None and not re.search(rf"^\s*{k}:", open(my).read(), re.M):
                errs.append(f"metadata.yaml に {k} がない")
        jfiles = []
        for j in job_dirs:
            if not os.path.isfile(os.path.join(jobs_dir, j, "job.yaml")):
                errs.append(f"jobs/{j}/job.yaml がない")
            else:
                jfiles.append(os.path.join(jobs_dir, j, "job.yaml"))
        validate_simple_verdicts(my, jfiles, read_scalar(my, "phase"), errs, warns)
        validate_simple_failures(jfiles, d, errs, warns)
        if schema_path or default_schema_path():
            warns.append("YAML を読めないため schema 検証（system / params / qoi）をスキップ")
        return errs, warns
    if m.get("id") and f"exp_{m['id']}" != name:
        errs.append(f"metadata.id ({m.get('id')}) とディレクトリ名が不一致")
    phase = m.get("phase")
    if phase not in PHASES:
        errs.append(f"phase が不正: {phase}")
    pi = PHASES.index(phase) if phase in PHASES else 0
    aim = m.get("aim") or {}
    if pi > PHASES.index("aim"):
        if not aim.get("question"):
            errs.append("aim.question が空")
        for q in aim.get("qoi") or []:
            if not q.get("name") or q.get("tolerance") in (None, ""):
                errs.append(f"aim.qoi に name/tolerance が空のものがある: {q}")
        if not aim.get("decision"):
            errs.append("aim.decision が空")
        for q in aim.get("qoi") or []:
            pr = q.get("plausible_range") if isinstance(q, dict) else None
            if pr is not None and not (isinstance(pr, list) and len(pr) == 2 and all(isinstance(x, (int, float)) and not isinstance(x, bool) for x in pr) and pr[0] < pr[1]):
                errs.append(f"aim.qoi[{q.get('name')}].plausible_range は [lo, hi]（数値、lo < hi）: {pr}")
        for k, r in ((m.get("design") or {}).get("regime") or {}).items():
            if not (isinstance(r, list) and len(r) == 2 and all(isinstance(x, (int, float)) and not isinstance(x, bool) for x in r) and r[0] < r[1]):
                errs.append(f"design.regime.{k} は [lo, hi]（数値、lo < hi）: {r}")
        ad = (m.get("conclusion") or {}).get("adopted")
        if ad not in (None, "") and not isinstance(ad, dict):
            errs.append(f"conclusion.adopted は {{param: value}} の mapping: {ad}")
    design = m.get("design") or {}
    if not design.get("hypothesis"):
        if pi > PHASES.index("design"):
            errs.append("design.hypothesis が空（期待する結果と根拠）")
        elif pi > PHASES.index("aim"):
            warns.append("design.hypothesis が空（design-conditions で期待する結果と根拠を書く）")
        if aim.get("hypothesis"):
            warns.append("aim.hypothesis は design.hypothesis へ移行（design.hypothesis に移して aim.hypothesis を削除。`simwb.py migrate <exp_dir>` で移行）")
    sysd = m.get("system") or {}
    if "code_version" in sysd:
        warns.append("system.code_version は system.code.version へ移行（system.code: {name, version}。`simwb.py migrate <exp_dir>` で移行）")
    if "version" in sysd:
        warns.append("system.version は system.code.version へ移行（system.code: {name, version}。`simwb.py migrate <exp_dir>` で移行）")
    if isinstance(sysd.get("code"), str) and sysd["code"]:
        warns.append("system.code は {name, version} の mapping へ移行（system.code.version。`simwb.py migrate <exp_dir>` で移行）")
    pfile = str(sysd.get("properties_file") or "").strip()
    if pfile and not os.path.isfile(pfile if os.path.isabs(pfile) else os.path.join(os.path.dirname(os.path.dirname(d)), pfile)):
        warns.append(f"system.properties_file が実在しない: {pfile}（ワークスペース相対）")
    listed = list(design.get("jobs") or [])
    if pi > PHASES.index("design"):
        if not design.get("vary"):
            warns.append("design.vary が空")
        if not listed:
            errs.append("design.jobs が空")
        if set(listed) != set(job_dirs):
            errs.append(f"design.jobs {sorted(listed)} と jobs/ {job_dirs} が不一致")
    deps = {str(x).removeprefix("exp_") for x in (design.get("depends_on") or [])}
    for i, inp in enumerate(design.get("inputs_from") or []):
        if not isinstance(inp, dict) or not inp.get("exp") or not inp.get("path"):
            errs.append(f"design.inputs_from[{i}] は {{exp, job, path}} で exp と path が必要: {inp}")
        elif str(inp["exp"]).removeprefix("exp_") not in deps:
            warns.append(f"design.inputs_from[{i}].exp '{inp['exp']}' が design.depends_on にない")
    req = (m.get("verification") or {}).get("required") or []
    if not set(["V0", "V1"]) <= set(req):
        errs.append("verification.required に V0, V1 が必要")
    exp_level = (m.get("verification") or {}).get("exp_level") or {}
    check_entries(exp_level, "metadata.yaml verification.exp_level", errs, warns)
    if pi >= PHASES.index("analyze"):
        gate_entries(exp_level, req, "metadata.yaml verification.exp_level", errs)
    for j in job_dirs:
        jy = os.path.join(jobs_dir, j, "job.yaml")
        if not os.path.isfile(jy):
            errs.append(f"jobs/{j}/job.yaml がない")
            continue
        jd = load_yaml(jy)
        if jd is None:
            errs.append(f"jobs/{j}/job.yaml を YAML として読めない")
            continue
        if jd.get("id") != j:
            errs.append(f"jobs/{j}/job.yaml: id が {jd.get('id')}")
        if jd.get("status") not in JOB_STATUS:
            errs.append(f"jobs/{j}/job.yaml: status が不正 {jd.get('status')}")
        runs = jd.get("runs") or []
        nums = [r.get("run") for r in runs]
        if nums != list(range(1, len(runs) + 1)):
            errs.append(f"jobs/{j}: runs[].run が 1 からの連番でない {nums}")
        for r in runs:
            if not os.path.isdir(os.path.join(jobs_dir, j, "runs", str(r.get("run")))):
                warns.append(f"jobs/{j}/runs/{r.get('run')}/ がない")
            if r.get("verdict") is not None and r.get("verdict") not in VERDICTS:
                errs.append(f"jobs/{j} run {r.get('run')}: verdict が不正 '{r.get('verdict')}'（{' | '.join(VERDICTS)}）")
            if r.get("verdict") == "fail":
                if not r.get("diagnosis"):
                    errs.append(f"jobs/{j} run {r.get('run')}: fail なのに diagnosis が空")
                e2, w2 = failure_errors(r, f"jobs/{j} run {r.get('run')}")
                errs += e2
                warns += w2
        check_entries(jd.get("verification"), f"jobs/{j}/job.yaml verification", errs, warns)
        if pi >= PHASES.index("analyze") and jd.get("status") != "excluded":
            v = jd.get("verification") or {}
            miss = [lv for lv in req if lv not in v and lv not in exp_level]
            if miss:
                errs.append(f"jobs/{j}: 検証レベル {miss} の判定がない")
            gate_entries(v, req, f"jobs/{j}/job.yaml verification", errs)
    schema_path = schema_path or default_schema_path()
    if schema_path:
        sch = simcheck.load_schema(schema_path)
        if pi >= PHASES.index("design"):
            schema_errors(sch, m.get("system") or {}, "system", "metadata.yaml", errs)
            names = sch.get("qoi_names") or []
            for qo in aim.get("qoi") or []:
                if names and qo.get("name") not in names:
                    warns.append(f"metadata.yaml aim.qoi name '{qo.get('name')}' は推奨名（schema.qoi_names）にない: {', '.join(names)}")
            for j in job_dirs:
                jp = os.path.join(jobs_dir, j, "job.yaml")
                jd = (load_yaml(jp) or {}) if os.path.isfile(jp) else {}
                schema_errors(sch, jd.get("params") or {}, "params", f"jobs/{j}/job.yaml", errs)
    if phase == "done" and not (m.get("conclusion") or {}).get("verdict"):
        errs.append("phase=done なのに conclusion.verdict が空")
    ge, gw = simguard.validate_problems(d, phase, enforce=guard)
    return errs + ge, warns + gw


def cmd_validate(a):
    bad = False
    for d in exp_dirs_arg(a):
        errs, warns = validate_exp(d, a.schema, guard=not a.no_guard)
        print(f"## {os.path.basename(d.rstrip('/'))}: {'NG' if errs else 'OK'}")
        for e in errs:
            print(f"  ERROR {e}")
        for w in warns:
            print(f"  WARN  {w}")
        bad |= bool(errs)
    sys.exit(1 if bad else 0)


# ---------- guard ----------
# ---------- migrate ----------
def _indent(line):
    return len(line) - len(line.lstrip(" "))


def _is_skip(line):
    t = line.strip()
    return not t or t.startswith("#")


def _raw_value(rest):
    """`key:` の後ろの文字列からコメントを除いた値（引用符は保持）。"""
    rest = rest.strip()
    if rest[:1] in ("'", '"'):
        q = rest[0]
        i = rest.find(q, 1)
        return rest[:i + 1] if i > 0 else rest
    m = re.search(r"\s#", rest)
    return (rest[:m.start()] if m else rest).strip()


def _empty_raw(raw):
    return raw in ("", '""', "''", "null", "~")


def _top_blocks(lines):
    """トップレベルキー → (key 行, ブロック終端)。重複キーは None（編集不可）。"""
    heads = [(i, m.group(1)) for i, l in enumerate(lines) if (m := re.match(r"^([A-Za-z_][\w-]*):", l))]
    out = {}
    for n, (i, k) in enumerate(heads):
        end = heads[n + 1][0] if n + 1 < len(heads) else len(lines)
        while end > i + 1 and (not lines[end - 1].strip() or lines[end - 1].startswith("#")):
            end -= 1
        out[k] = None if k in out else (i, end)
    return out


def _children(lines, start, end):
    """ブロック直下の子キー {key: (行, entry 終端)} と子インデント（無ければ 2）。"""
    ci = next((_indent(lines[i]) for i in range(start + 1, end) if not _is_skip(lines[i])), 2)
    kids = {}
    for i in range(start + 1, end):
        m = re.match(rf"^ {{{ci}}}([A-Za-z_][\w-]*):(.*)$", lines[i])
        if not m:
            continue
        e = i + 1
        while e < end and (not lines[e].strip() or _indent(lines[e]) > ci):
            e += 1
        while e > i + 1 and not lines[e - 1].strip():
            e -= 1
        kids[m.group(1)] = (i, e, m.group(2))
    return kids, ci


def _block_flow(lines, head):
    return bool(_raw_value(re.sub(r"^[^:]+:", "", lines[head], count=1)))


def _plain(s):
    return s if re.fullmatch(r"[A-Za-z0-9_.+\-]+", s) else json.dumps(s, ensure_ascii=False)


def migrate_plan(text, m, mtype):
    """(edits, auto, manual, conflicts)。edits = [(start, end, new_lines)]（元の行番号）。"""
    lines = text.split("\n")
    blocks = _top_blocks(lines)
    edits, auto, manual, conflicts = [], [], [], []
    aim, design, sysd = (m.get(k) if isinstance(m.get(k), dict) else {} for k in ("aim", "design", "system"))

    # 1. aim.hypothesis -> design.hypothesis
    if "hypothesis" in aim:
        ah, dh = aim.get("hypothesis"), design.get("hypothesis")
        ab, db = blocks.get("aim"), blocks.get("design")
        if ah and dh:
            conflicts.append("aim.hypothesis と design.hypothesis が両方ある（どちらを残すか判断し、手で aim.hypothesis を削除）")
        elif not ab or _block_flow(lines, ab[0]):
            manual.append("aim.hypothesis -> design.hypothesis: aim がフロー形式または重複キーで行編集できない。手で移す")
        else:
            kids, _ = _children(lines, *ab)
            i, e, rest = kids["hypothesis"]
            raw = _raw_value(rest)
            if _empty_raw(raw) and e == i + 1:
                # 空の aim.hypothesis は削除のみ（design の値は触らない: 非空の値を失わない）
                edits.append((i, e, []))
                auto.append("aim.hypothesis（空）を削除")
            elif "design" in m and (not db or _block_flow(lines, db[0])):
                manual.append("aim.hypothesis -> design.hypothesis: design がフロー形式または重複キーで行編集できない。手で移す")
            elif raw[:1] in "{[&*!" and raw:
                manual.append("aim.hypothesis: 値がフロー/アンカー形式で行編集できない。手で design.hypothesis へ移す")
            elif dh:
                conflicts.append("aim.hypothesis と design.hypothesis が両方ある（どちらを残すか判断し、手で aim.hypothesis を削除）")
            else:
                old_ci = _indent(lines[i])
                dkids, dci = _children(lines, *db) if db else ({}, 2)
                moved = [" " * dci + lines[i][old_ci:]] + [(" " * dci + l[old_ci:]) if l.strip() else "" for l in lines[i + 1:e]]
                edits.append((i, e, []))
                if "hypothesis" in dkids:
                    edits.append((dkids["hypothesis"][0], dkids["hypothesis"][1], moved))
                elif db:
                    edits.append((db[0] + 1, db[0] + 1, moved))
                else:
                    at = len(lines) - 1 if lines and lines[-1] == "" else len(lines)  # 末尾の改行を保つ
                    edits.append((at, at, ["", "design:"] + moved))
                auto.append("aim.hypothesis を design.hypothesis へ移動")

    # 2. system.code / code_version / version -> system.code: {name, version}
    code = sysd.get("code")
    need = ("code_version" in sysd or "version" in sysd or (isinstance(code, str) and code))
    if need and not (isinstance(code, dict) and code.get("version")):
        sb = blocks.get("system")
        if isinstance(code, dict):
            manual.append("system.code が mapping で version が空: system.code_version / system.version の値を system.code.version に手で移す")
        elif not sb or _block_flow(lines, sb[0]):
            manual.append("system がフロー形式または重複キーで行編集できない。system.code: {name, version} へ手で移す")
        else:
            kids, ci = _children(lines, *sb)
            ent = {k: kids[k] for k in ("code", "code_version", "version") if k in kids}
            raws = {k: _raw_value(v[2]) for k, v in ent.items()}
            if any(v[1] != v[0] + 1 or raws[k][:1] in "{[&*!|>" and raws[k] for k, v in ent.items()):
                manual.append("system.code / code_version / version が複数行・フロー形式で行編集できない。system.code: {name, version} へ手で移す")
            else:
                name = raws.get("code", "")
                ver = raws.get("code_version") or raws.get("version") or ""
                if _empty_raw(name):
                    name = "unknown"
                if _empty_raw(ver):
                    ver = "unknown"
                new = [f"{' ' * ci}code: {{name: {name}, version: {ver}}}"]
                first = min(v[0] for v in ent.values())
                for k, (i, e, _) in ent.items():
                    edits.append((i, e, new if i == first else []))
                auto.append(f"system.code を {{name: {name}, version: {ver}}} へ（旧 code_version / version は削除）")

    # 手動項目
    pi = PHASES.index(m.get("phase")) if m.get("phase") in PHASES else 0
    if mtype == "ca" and sysd.get("problem_type") == "single_melt_pool":
        manual.append("system.problem_type: single_melt_pool: spot か from_file かは input による。2.1.0 の SimulationType との対応は references/type/plan.md")
    fluid = sysd.get("fluid")
    if mtype == "cfd" and isinstance(fluid, dict) and "properties_ref" in fluid:
        manual.append("system.fluid.properties_ref: system.properties_file に統合（sha256 は熱履歴 meta.yaml の properties_ref）")
    if pi > PHASES.index("aim") and not any(sysd.get(k) for k in ("properties_file", "property_refs", "assumptions")):
        manual.append("物性 CSV が未設定（system.properties_file / property_refs / assumptions が空）: collect-properties と define-system で作成。"
                      "検査 core.system.property_traced は UNKNOWN になる。急がない過去 exp は waiver 可")
    return edits, auto, manual, conflicts


def _load_masked(text):
    """text を読む。簡易パーサが未対応のブロックスカラー（|, >）は本文を "<block>" に置換して読む（判定専用）。失敗は None。"""
    import tempfile
    out, lines, i = [], text.split("\n"), 0
    while i < len(lines):
        l = lines[i]
        mm = re.match(r"^(\s*(?:- )?[\w-]+:)\s*[|>][+-]?\d*\s*(#.*)?$", l)
        if mm:
            ind = _indent(l)
            out.append(f'{mm.group(1)} "<block>"')
            i += 1
            while i < len(lines) and (not lines[i].strip() or _indent(lines[i]) > ind):
                i += 1
            continue
        out.append(l)
        i += 1
    with tempfile.NamedTemporaryFile("w", suffix=".yaml", delete=False) as t:
        t.write("\n".join(out))
    try:
        return simcheck.load_yaml(t.name)
    except (ValueError, OSError):
        return None
    finally:
        os.unlink(t.name)


def _apply_edits(text, edits):
    lines = text.split("\n")
    for s, e, new in sorted(edits, key=lambda x: (x[0], x[1]), reverse=True):
        lines[s:e] = new
    return "\n".join(lines)


def _backup_path(my):
    b = my + ".pre-migrate"
    n = 0
    while os.path.exists(b):
        n += 1
        b = f"{my}.pre-migrate.{n}"
    return b


def _log_readme(rd, phase, summary):
    """判断ログ節の末尾に 1 行追記。節が無ければ False。"""
    with open(rd, newline="") as f:
        raw = f.read()
    nl = "\r\n" if "\r\n" in raw else "\n"
    lines = raw.replace("\r\n", "\n").split("\n")
    try:
        h = next(i for i, l in enumerate(lines) if l.strip() == "## 判断ログ")
    except StopIteration:
        return False
    end = next((i for i in range(h + 1, len(lines)) if lines[i].startswith("## ")), len(lines))
    while end > h + 1 and not lines[end - 1].strip():
        end -= 1
    lines.insert(end, f"- {today()} [{phase}] migrate: {summary}")
    with open(rd, "w", newline="") as f:
        f.write(nl.join(lines))
    return True


def cmd_migrate(a):
    import difflib
    d = a.exp_dir.rstrip("/")
    my, rd = os.path.join(d, "metadata.yaml"), os.path.join(d, "README.md")
    try:
        with open(my, newline="") as f:
            orig = f.read()
    except OSError as e:
        print(f"ERROR: metadata.yaml を読めない: {e}")
        sys.exit(2)
    crlf = "\r\n" in orig
    text = orig.replace("\r\n", "\n")  # 処理は LF、書き込み時に元の改行へ戻す
    m = _load_masked(text)
    if m is None:
        print("ERROR: metadata.yaml が YAML として読めない（構文エラーまたは未対応構文）。手で直してから再実行")
        sys.exit(2)
    edits, auto, manual, conflicts = migrate_plan(text, m, m.get("type"))
    new = _apply_edits(text, edits) if edits else text
    if edits:
        if new != text and _load_masked(new) is None:
            print("ERROR: 移行後の YAML が読めない（行編集の想定外）。手動で移行すること")
            sys.exit(2)
    head = "[apply]" if a.apply else "[dry-run]"
    print(f"{head} {my}")
    if new != text:
        sys.stdout.writelines(difflib.unified_diff(text.splitlines(True), new.splitlines(True), "metadata.yaml", "metadata.yaml (migrated)"))
        print()
    else:
        print("  変更なし（自動移行の対象なし）")
    for x in auto:
        print(f"  AUTO    {x}")
    for x in conflicts:
        print(f"  CONFLICT {x}")
    for x in manual:
        print(f"  MANUAL  {x}")
    if os.path.isfile(rd) and re.search(r"plan-experiment", open(rd).read()):
        print("  MANUAL  README の判断ログに plan-experiment への言及（履歴のため書き換えない。現行は design-aim / design-conditions など phase 別）")
    ws = os.path.dirname(os.path.dirname(os.path.abspath(d)))
    if not os.path.isdir(os.path.join(ws, ".simwb", "hooks")):
        print(f"  MANUAL  hook 未配置（{ws}/.simwb/hooks がない）: simsetup.py hooks --apply")
    if new == text:
        return
    if not a.apply:
        print("  --apply で書き込む")
        return
    try:
        b = _backup_path(my)
        with open(b, "w", newline="") as f:
            f.write(orig)
        with open(my, "w", newline="") as f:
            f.write(new.replace("\n", "\r\n") if crlf else new)
    except OSError as e:
        print(f"ERROR: 書き込めない: {e}")
        sys.exit(2)
    print(f"  バックアップ: {b}")
    if os.path.isfile(rd) and _log_readme(rd, m.get("phase") or "aim", "; ".join(auto) + f"（バックアップ {os.path.basename(b)}）"):
        print("  README 判断ログに追記")


def cmd_guard(a):
    d = a.exp_dir
    if not os.path.isfile(os.path.join(d, "metadata.yaml")):
        print(f"error: {d}/metadata.yaml がありません", file=sys.stderr)
        sys.exit(2)
    try:
        res = simguard.evaluate(d, a.gate, a.job, a.core_rules, a.type_rules, a.scripts_dir, a.timeout)
    except ValueError as e:
        print(f"error: ガードレール定義が不正: {e}", file=sys.stderr)
        sys.exit(2)
    path = simguard.save_result(d, res)
    print(json.dumps(res, ensure_ascii=False, indent=2) if a.json else simguard.format_table(res))
    if not a.json:
        print(f"  -> {path}")
    sys.exit(0 if res["ok"] or res.get("partial") and not any(
        r["severity"] == "error" and r["status"] not in simguard.OK_STATUS for r in res["results"]) else 1)


# ---------- render ----------
def cmd_render(a):
    jy = os.path.join(a.job_dir, "job.yaml")
    exp_dir = os.path.dirname(os.path.dirname(os.path.abspath(a.job_dir)))
    job, meta = load_yaml(jy), load_yaml(os.path.join(exp_dir, "metadata.yaml"))
    if job is None or meta is None:
        print("error: job.yaml / metadata.yaml を読めない", file=sys.stderr)
        sys.exit(2)
    with open(a.template) as f:
        text, missing = simguard.render_template(f.read(), job, meta)
    if missing:
        print(f"error: 未定義のプレースホルダ: {', '.join(missing)}（job.yaml params / metadata design.fixed / seed / job_id）", file=sys.stderr)
        sys.exit(2)
    if a.o:
        os.makedirs(os.path.dirname(os.path.abspath(a.o)), exist_ok=True)
        with open(a.o, "w") as f:
            f.write(text)
        print(a.o)
    else:
        sys.stdout.write(text)


# ---------- index ----------
def cmd_index(a):
    rows = []
    for d in find_exps(a.root):
        y = os.path.join(d, "metadata.yaml")
        q = read_scalar(y, "aim.question") or ""
        v = read_scalar(y, "conclusion.verdict") or ""
        rows.append(f"| [{os.path.basename(d)}]({os.path.basename(d)}/README.md) | {read_scalar(y, 'type')} | "
                    f"{read_scalar(y, 'kind')} | {read_scalar(y, 'phase')} | {str(q).replace('|', '/')} | {v} | "
                    f"{read_scalar(y, 'updated') or ''} |")
    text = ("# Experiments\n\n<!-- simwb.py index が生成。手で編集しない -->\n\n"
            "| exp | type | kind | phase | question | verdict | updated |\n|---|---|---|---|---|---|---|\n"
            + "\n".join(rows) + "\n")
    os.makedirs(a.root, exist_ok=True)
    with open(os.path.join(a.root, "README.md"), "w") as f:
        f.write(text)
    print(f"{os.path.join(a.root, 'README.md')}: {len(rows)} exp")


# ---------- conv ----------
def cmd_conv(a):
    with open(a.csv) as f:
        rows = list(csv.DictReader(f))
    rows.sort(key=lambda r: float(r[a.x]), reverse=a.desc)
    prev = None
    chosen = None
    print(f"{a.x:>14} {a.y:>18} {'|dQ|':>12} {'rel':>10} ok")
    for r in rows:
        x, y = float(r[a.x]), float(r[a.y])
        if prev is None:
            print(f"{x:14.6g} {y:18.10g}")
        else:
            dq = abs(y - prev)
            rel = dq / abs(y) if y else float("inf")
            ok = dq < a.tol
            if ok and chosen is None:
                chosen = prev_x
            print(f"{x:14.6g} {y:18.10g} {dq:12.4g} {rel:10.3g} {'Y' if ok else 'N'}")
        prev, prev_x = y, x
    print(f"# 最初に |dQ| < {a.tol} となった水準: {chosen}（安全側に 1 段上を推奨）" if chosen is not None
          else "# 許容差内に収束した水準なし → 水準を追加")


# ---------- gci ----------
def observed_order(f1, f2, f3, r21, r32):
    e21, e32 = f2 - f1, f3 - f2
    if e21 == 0:
        return float("inf")
    s = 1.0 if e32 / e21 > 0 else -1.0
    p = abs(math.log(abs(e32 / e21))) / math.log(r21)
    for _ in range(200):
        q = math.log((r21 ** p - s) / (r32 ** p - s))
        pn = abs(math.log(abs(e32 / e21)) + q) / math.log(r21)
        if abs(pn - p) < 1e-10:
            break
        p = pn
    return p


def cmd_gci(a):
    f1, f2, f3 = a.phi
    h1, h2, h3 = a.h
    if not (h1 < h2 < h3):
        sys.exit("--h は 細→粗 の順（h1 < h2 < h3）")
    r21, r32 = h2 / h1, h3 / h2
    R = (f1 - f2) / (f2 - f3) if f2 != f3 else float("inf")
    kind = "単調収束" if 0 < R < 1 else "振動収束" if -1 < R < 0 else "発散/非漸近"
    print(f"収束比 R = {R:.4g} ({kind})")
    if not (0 < R < 1):
        print("# 単調収束でないため Richardson 外挿は不適。振れ幅 max-min を不確かさとする: "
              f"{max(a.phi) - min(a.phi):.4g}")
        return
    p = observed_order(f1, f2, f3, r21, r32)
    ext = f1 + (f1 - f2) / (r21 ** p - 1)
    gci12 = a.fs * abs((f1 - f2) / f1) / (r21 ** p - 1)
    gci23 = a.fs * abs((f2 - f3) / f2) / (r32 ** p - 1)
    print(f"観測次数 p = {p:.4g}" + (f"（理論 {a.p_theory}）" if a.p_theory else ""))
    print(f"外挿値 phi_ext = {ext:.10g}")
    print(f"GCI_fine = {gci12 * 100:.4g} %  (= ±{gci12 * abs(f1):.4g})")
    print(f"GCI_coarse = {gci23 * 100:.4g} %")
    print(f"漸近域指標 GCI23/(r^p GCI12) = {gci23 / (r21 ** p * gci12):.4g}（≈1 なら漸近域）")


# ---------- blockavg ----------
def split_fields(line):
    return [p.strip("\"'") for p in re.split(r"[,\s]+", line.strip()) if p]


def load_series(path, col, skip_comments=("#", "@", "%")):
    """col: 0 始まりの列番号（数字）または列名（ヘッダ行から探す）。ヘッダ行・非数値行は黙ってスキップ。"""
    by_name = not str(col).lstrip("-").isdigit()
    idx = None if by_name else int(col)
    xs = []
    with open(path) as f:
        for line in f:
            s = line.strip()
            if not s:
                continue
            if s.startswith(skip_comments):
                # `# time x` 形式のヘッダ行も列名の探索対象にする
                if by_name and idx is None and s[0] in "#%":
                    names = split_fields(s[1:])
                    if col in names:
                        idx = names.index(col)
                continue
            parts = split_fields(s)
            if by_name and idx is None and col in parts:
                idx = parts.index(col)
                continue
            if idx is None:
                continue
            try:
                xs.append(float(parts[idx]))
            except (ValueError, IndexError):
                continue
    if by_name and idx is None:
        sys.exit(f"列名 '{col}' がヘッダ行に見つかりません: {path}")
    return xs


def stat_ineff(x):
    n = len(x)
    if n < 4:
        return 1.0
    m = statistics.fmean(x)
    v = statistics.pvariance(x, m)
    if v == 0:
        return 1.0
    g, t = 1.0, 1
    while t < n - 1:
        c = sum((x[i] - m) * (x[i + t] - m) for i in range(n - t)) / ((n - t) * v)
        if c <= 0:
            break
        g += 2.0 * c * (1 - t / n)
        t += 1 if t < 10 else max(1, t // 10)
    return max(1.0, g)


def cmd_blockavg(a):
    x = load_series(a.file, a.col)[a.skip:]
    if len(x) < 20:
        sys.exit(f"データ点が少なすぎます: {len(x)}")
    n = len(x)
    # 平衡化検出（N_eff 最大化, Chodera 2016）: 候補 t0 を 20 点で走査
    best = (0, 0.0, 1.0)
    for k in range(20):
        t0 = int(n * k / 40)  # 前半 50% まで
        seg = x[t0:]
        g = stat_ineff(seg)
        neff = len(seg) / g
        if neff > best[1]:
            best = (t0, neff, g)
    t0, neff, g = best
    y = x[t0:]
    m = statistics.fmean(y)
    sd = statistics.stdev(y)
    se_g = sd * math.sqrt(g / len(y))
    print(f"N={n}  平衡化除去 t0={t0} (+skip {a.skip})  N_eff={neff:.1f}  g={g:.2f}")
    print(f"mean={m:.10g}  sd={sd:.4g}  SE(g)={se_g:.4g}  naive SE={sd / math.sqrt(len(y)):.4g}")
    # ブロック平均
    print(f"{'block':>8} {'nblk':>6} {'SE':>12}")
    b = 1
    while len(y) // b >= 4:
        nb = len(y) // b
        means = [statistics.fmean(y[i * b:(i + 1) * b]) for i in range(nb)]
        se = statistics.stdev(means) / math.sqrt(nb)
        print(f"{b:8d} {nb:6d} {se:12.4g}")
        b *= 2
    h = len(y) // 2
    d = abs(statistics.fmean(y[:h]) - statistics.fmean(y[h:]))
    print(f"前半/後半の平均差 = {d:.4g}  (2·SE·√2 = {2 * se_g * math.sqrt(2):.4g}) "
          f"{'OK' if d < 2 * se_g * math.sqrt(2) else '要延長（ドリフト）'}")
    if a.tol is not None:
        print(f"SE {'<' if se_g < a.tol else '>='} tol {a.tol} → {'統計収束 OK' if se_g < a.tol else '延長が必要'}")


# ---------- concat ----------
def read_table(path):
    """(header or None, rows[list[str]])。先頭の非数値行をヘッダとし、以降の非数値行は読み飛ばす。"""
    header, rows = None, []
    with open(path) as f:
        for line in f:
            s = line.strip()
            if not s or s[0] in "#@%":
                continue
            parts = split_fields(s)
            try:
                [float(x) for x in parts]
            except ValueError:
                if header is None and not rows:
                    header = parts
                continue
            rows.append(parts)
    return header, rows


def cmd_parquet(a):
    """CSV / 空白区切りの数値表を Parquet に変換する（書き込みは pyarrow）。"""
    out = a.output or os.path.splitext(a.input)[0] + ".parquet"
    try:
        t = simcheck.read_table(a.input)
        simcheck.write_parquet(out, {n: t[n] for n in t.header})
    except ValueError as e:
        print(f"parquet: {e}", file=sys.stderr)
        sys.exit(2)
    print(f"{out}: {len(t.header)} 列 × {len(t[t.header[0]])} 行")


def cmd_concat(a):
    if len(a.inputs) < 2:
        sys.exit("入力は 2 つ以上")
    tables = [read_table(p) for p in a.inputs]
    header = tables[0][0]
    for p, (h, _) in zip(a.inputs, tables):
        if h != header:
            sys.exit(f"ヘッダ（列名）が先頭ファイルと一致しません: {p}\n  先頭: {header}\n  この: {h}")
    tc = str(a.time_col)
    if tc.lstrip("-").isdigit():
        ti = int(tc)
    elif header and tc in header:
        ti = header.index(tc)
    else:
        sys.exit(f"時刻列 '{tc}' がヘッダにありません: {header}")
    ncols = None
    out = []  # (t, parts)
    for p, (_, rows) in zip(a.inputs, tables):
        if not rows:
            sys.exit(f"データ行がありません: {p}")
        for r in rows:
            if ncols is None:
                ncols = len(r)
            if len(r) != ncols or not (-ncols <= ti < ncols):
                sys.exit(f"列数が一定でない/時刻列が範囲外: {p}: {r}")
        t0 = float(rows[0][ti])
        keep = [x for x in out if x[0] < t0]
        dropped = len(out) - len(keep)
        out = keep + [(float(r[ti]), r) for r in rows]
        print(f"{p}: {len(rows)} 行, 開始 t={t0:g}" + (f", 前 run の {dropped} 行（t >= {t0:g}）を置換" if dropped else ""))
    with open(a.out, "w") as f:
        if header:
            f.write(",".join(header) + "\n")
        for _, r in out:
            f.write(",".join(r) + "\n")
    print(f"{a.out}: {len(out)} 行")


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sp = p.add_subparsers(dest="cmd", required=True)

    s = sp.add_parser("new-exp")
    s.add_argument("slug")
    s.add_argument("--root", default=ROOT_DEFAULT)
    s.set_defaults(f=cmd_new_exp)

    s = sp.add_parser("new-job")
    s.add_argument("exp_dir")
    s.add_argument("job_id")
    s.add_argument("--param", action="append", default=[], help="k=v（vary の値、繰り返し可）")
    s.add_argument("--seed", type=int)
    s.set_defaults(f=cmd_new_job)

    s = sp.add_parser("status")
    s.add_argument("exp_dirs", nargs="*")
    s.add_argument("--root", default=ROOT_DEFAULT)
    s.add_argument("--no-qstat", action="store_true")
    s.set_defaults(f=cmd_status)

    s = sp.add_parser("validate")
    s.add_argument("exp_dirs", nargs="*")
    s.add_argument("--root", default=ROOT_DEFAULT)
    s.add_argument("--schema", help="schema.json（既定: プラグインの ../references/type/schema.json）")
    s.add_argument("--no-guard", action="store_true", help="phase が越えたゲートの合格検査を省く（ガードレール導入前の exp 用。stale の WARN は出す）")
    s.set_defaults(f=cmd_validate)

    s = sp.add_parser("guard", help="ガードレールを評価（references/core/guardrails.md）。error の fail/unknown（未 waiver）があれば exit 1")
    s.add_argument("exp_dir")
    s.add_argument("--gate", required=True, choices=simguard.GATES)
    s.add_argument("--job", help="この job だけ評価（部分評価。結果はゲート判定に使われない）")
    s.add_argument("--json", action="store_true")
    s.add_argument("--timeout", type=int, default=simguard.DEFAULT_TIMEOUT, help="判定スクリプト 1 回の秒数")
    s.add_argument("--core-rules", help="core の guardrails.json（既定: 同梱）")
    s.add_argument("--type-rules", help="種別の guardrails.json（既定: 同梱）")
    s.add_argument("--scripts-dir", action="append", default=[], help="判定スクリプトの追加探索先（繰り返し可）")
    s.set_defaults(f=cmd_guard)

    s = sp.add_parser("migrate", help="旧構造の metadata.yaml を新構造へ移行（既定 dry-run、--apply で書き込み。手動項目は表示のみ）")
    s.add_argument("exp_dir")
    s.add_argument("--apply", action="store_true")
    s.set_defaults(f=cmd_migrate)

    s = sp.add_parser("render", help="基準 input の {{param}} に job.yaml params・seed と design.fixed を差し込む")
    s.add_argument("template")
    s.add_argument("job_dir")
    s.add_argument("-o", help="出力ファイル（既定: stdout）")
    s.set_defaults(f=cmd_render)

    s = sp.add_parser("index")
    s.add_argument("--root", default=ROOT_DEFAULT)
    s.set_defaults(f=cmd_index)

    s = sp.add_parser("conv")
    s.add_argument("csv")
    s.add_argument("--x", required=True, help="解像度の列（大きいほど細かい）")
    s.add_argument("--y", required=True, help="QoI の列")
    s.add_argument("--tol", type=float, required=True)
    s.add_argument("--desc", action="store_true", help="x が小さいほど細かい場合（dt, h）")
    s.set_defaults(f=cmd_conv)

    s = sp.add_parser("gci")
    s.add_argument("--phi", type=float, nargs=3, required=True, help="QoI 細 中 粗")
    s.add_argument("--h", type=float, nargs=3, required=True, help="代表格子幅 細 中 粗")
    s.add_argument("--fs", type=float, default=1.25, help="安全係数")
    s.add_argument("--p-theory", type=float)
    s.set_defaults(f=cmd_gci)

    s = sp.add_parser("blockavg")
    s.add_argument("file")
    s.add_argument("--col", default="1",
                   help="列名（ヘッダ行から探す）または 0 始まりの列番号（数字なら番号）。"
                        "カンマ/空白区切り。ヘッダ行・数値でない行・コメント行（# @ %%）は黙ってスキップ")
    s.add_argument("--skip", type=int, default=0, help="先頭から捨てる点数")
    s.add_argument("--tol", type=float, help="SE の許容値")
    s.set_defaults(f=cmd_blockavg)

    s = sp.add_parser("parquet", help="CSV / 空白区切りの数値表を Parquet に変換（読み出しは DuckDB、書き込みは pyarrow）")
    s.add_argument("input")
    s.add_argument("-o", "--output", help="出力先（既定: 入力の拡張子を .parquet に）")
    s.set_defaults(f=cmd_parquet)

    s = sp.add_parser("concat", help="extend した複数 run の時系列を時刻で連結（重複・巻き戻りは後の run を優先）")
    s.add_argument("out")
    s.add_argument("inputs", nargs="+", help="run 順の入力 CSV/テキスト。ヘッダは先頭ファイルのものを使い、全ファイルで列名が一致すること")
    s.add_argument("--time-col", default="0", help="時刻列: 列名または 0 始まりの列番号（既定 0）")
    s.set_defaults(f=cmd_concat)

    a = p.parse_args()
    a.f(a)


if __name__ == "__main__":
    main()
