#!/usr/bin/env python3
"""ガードレール実行器（標準ライブラリのみ）。simwb.py guard / validate / status と pbs_guard.py が使う。

仕様: references/core/guardrails.md。ルール = references/core/guardrails.json（core）+ references/type/guardrails.json（種別）。
結果は <exp_dir>/.guard/<gate>.json。判定 status: pass | fail | unknown | ack | waived。
"""
import datetime as dt
import glob
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import simcheck  # noqa: E402
GATES = ("design", "input", "check", "analyze")
PHASES = ["aim", "system", "design", "input", "run", "check", "analyze", "done"]
# ゲート → そのゲートを越えた（要合格となる）最初の phase
GATE_NEXT = {"design": "input", "input": "run", "check": "analyze", "analyze": "done"}
SEVERITIES = ("error", "warn")
SCOPES = ("exp", "job", "run")
PLACEHOLDERS = ("exp_dir", "job_dir", "run_dir", "workspace")
OK_STATUS = ("pass", "ack", "waived")
DEFAULT_TIMEOUT = 120
TYPE_PREFIX = {"dft": "dft", "md": "md", "dem": "dem", "fem": "fem", "cfd": "cfd", "phasefield": "pf", "ca": "ca"}


# ---------- ファイル・YAML ----------
def sha256_file(path, cap=20 * 1024 * 1024):
    """ファイルの sha256。cap を超える巨大ファイルはサイズのみ（hook を軽く保つ）。"""
    h = hashlib.sha256()
    try:
        size = os.path.getsize(path)
        if size > cap:
            return f"size:{size}"
        with open(path, "rb") as f:
            for chunk in iter(lambda: f.read(1 << 20), b""):
                h.update(chunk)
    except OSError:
        return None
    return h.hexdigest()


def sha256_text(s):
    return hashlib.sha256(s.encode()).hexdigest()


def read_text(path):
    try:
        with open(path, errors="replace") as f:
            return f.read()
    except OSError:
        return ""


def load_yaml(path):
    """simcheck.load_yaml（PyYAML 無しでも読める）。読めない場合は None。"""
    try:
        return simcheck.load_yaml(path)
    except (OSError, ValueError):
        return None


def scalar(path, key):
    """トップレベル `key:` の値（YAML 不要）。無ければ None。"""
    m = re.search(rf"^{re.escape(key)}:\s*(.*?)\s*(#.*)?$", read_text(path), re.M)
    if not m:
        return None
    v = m.group(1).strip().strip("\"'")
    return None if v in ("", "null", "~") else v


def exp_type(exp_dir):
    return scalar(os.path.join(exp_dir, "metadata.yaml"), "type")


def workspace_of(exp_dir):
    return os.path.dirname(os.path.dirname(os.path.abspath(exp_dir)))


def job_dirs(exp_dir, include_excluded=False):
    jd = os.path.join(exp_dir, "jobs")
    out = []
    for j in sorted(os.listdir(jd)) if os.path.isdir(jd) else []:
        jy = os.path.join(jd, j, "job.yaml")
        if not os.path.isfile(jy):
            continue
        if not include_excluded and re.search(r"^status:\s*excluded\b", read_text(jy), re.M):
            continue
        out.append(os.path.join(jd, j))
    return out


def latest_run_dir(job_dir):
    rd = os.path.join(job_dir, "runs")
    nums = [int(x) for x in os.listdir(rd) if x.isdigit() and os.path.isdir(os.path.join(rd, x))] if os.path.isdir(rd) else []
    return os.path.join(rd, str(max(nums))) if nums else None


# ---------- フィンガープリント（stale 検出） ----------
# ゲートを通した後に正当に変わる項目（phase, status, runs 等）は除外し、設計・入力の変更だけを検出する。
_FP_META = {
    "design": {"top": {"phase", "updated", "guardrails", "conclusion"}, "nested": {("verification", "exp_level")}},
    "check": {"top": {"phase", "updated", "guardrails", "conclusion"}, "nested": set()},
    "analyze": {"top": {"phase", "updated", "guardrails"}, "nested": set()},
}
_FP_META["input"] = _FP_META["design"]
_FP_JOB = {
    "design": {"top": {"status", "runs", "verification"}, "nested": set()},
    "check": {"top": {"status"}, "nested": set()},
    "analyze": {"top": {"status"}, "nested": set()},
}
_FP_JOB["input"] = _FP_JOB["design"]


def normalize_yaml_text(text, drop_top=(), drop_nested=()):
    """コメント・空行を除き、トップレベルキー drop_top と (top, 2段目) drop_nested のブロックを除いた正規化テキスト。"""
    out, cur, skip_indent = [], None, None
    for line in text.splitlines():
        s = line.rstrip()
        if not s.strip() or s.lstrip().startswith("#"):
            continue
        indent = len(s) - len(s.lstrip())
        if skip_indent is not None:
            if indent > skip_indent:
                continue
            skip_indent = None
        if indent == 0:
            m = re.match(r"^([A-Za-z_][\w.-]*):", s)
            if m:
                cur = m.group(1)
        if cur in drop_top:
            continue
        if indent > 0:
            m = re.match(r"^\s+([\w.-]+):", s)
            if m and (cur, m.group(1)) in drop_nested:
                skip_indent = indent
                continue
        out.append(s)
    return "\n".join(out)


def fingerprint(exp_dir, gate):
    """{metadata: sha, jobs: {job: sha}}。input ゲートは job 直下の入力ファイル（submit.sh 除く）も含める。"""
    cm, cj = _FP_META[gate], _FP_JOB[gate]
    meta = normalize_yaml_text(read_text(os.path.join(exp_dir, "metadata.yaml")), cm["top"], cm["nested"])
    jobs = {}
    for jd in job_dirs(exp_dir, include_excluded=True):
        t = normalize_yaml_text(read_text(os.path.join(jd, "job.yaml")), cj["top"], cj["nested"])
        parts = [t]
        if gate == "input":
            for f in sorted(os.listdir(jd)):
                p = os.path.join(jd, f)
                if f in ("job.yaml", "submit.sh") or not os.path.isfile(p):
                    continue
                parts.append(f"{f}:{sha256_file(p)}")
        jobs[os.path.basename(jd)] = sha256_text("\n".join(parts))
    return {"metadata": sha256_text(meta), "jobs": jobs}


# ---------- 結果ファイル ----------
def result_path(exp_dir, gate, partial=None):
    name = f"{gate}.json" if not partial else f"{gate}.partial.json"
    return os.path.join(exp_dir, ".guard", name)


def load_result(exp_dir, gate):
    try:
        with open(result_path(exp_dir, gate)) as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


def is_stale(exp_dir, gate, res=None):
    res = res or load_result(exp_dir, gate)
    if not res:
        return False
    old, new = res.get("fingerprint") or {}, fingerprint(exp_dir, gate)
    return old != new


def gate_state(exp_dir, gate):
    """'ok' | 'NG' | 'stale' | '-'（未実行）。"""
    res = load_result(exp_dir, gate)
    if not res:
        return "-"
    if is_stale(exp_dir, gate, res):
        return "stale"
    return "ok" if res.get("ok") else "NG"


def guard_cmd(exp_dir, gate):
    return f"uv run python {os.path.join(HERE, 'simwb.py')} guard {exp_dir} --gate {gate}"


def qsub_gate_problem(exp_dir, job_dir):
    """pbs_guard 用: input ゲートの要件を満たさなければ理由（文字列）、満たせば None。JSON を読むだけ。"""
    res = load_result(exp_dir, "input")
    hint = f"`{guard_cmd(exp_dir, 'input')}` を実行して合格させてください（references/core/guardrails.md）。"
    if res is None:
        return f"{exp_dir} は input ゲート未実行です。{hint}"
    if not res.get("ok"):
        bad = [f"{r['id']}[{r.get('target')}]" for r in res.get("results", [])
               if r.get("severity") == "error" and r.get("status") not in OK_STATUS][:5]
        return f"{exp_dir} の input ゲートが不合格です（{', '.join(bad)}）。{hint}"
    fp, now = res.get("fingerprint") or {}, fingerprint(exp_dir, "input")
    job = os.path.basename(job_dir)
    if fp.get("metadata") != now["metadata"]:
        return f"input ゲート評価後に metadata.yaml が変更されています（stale）。{hint}"
    if job not in (fp.get("jobs") or {}):
        return f"job {job} は input ゲートの評価対象に入っていません。{hint}"
    if fp["jobs"][job] != now["jobs"].get(job):
        return f"input ゲート評価後に job {job} の job.yaml / input が変更されています（stale）。{hint}"
    return None


# ---------- ルール ----------
def lint_rules(rules, prefixes, where="guardrails.json", thresholds=None):
    """ルール定義の構造エラーのリスト。prefixes: 許される id 接頭辞（'core.' など）。
    thresholds: 種別 thresholds.json のキー集合（与えると tol / min_key / max_key の実在を検査）。"""
    errs, seen = [], set()
    if not isinstance(rules, list):
        return [f"{where}: rules が配列でない"]
    for i, r in enumerate(rules):
        rid = r.get("id") if isinstance(r, dict) else None
        tag = f"{where}[{i}] {rid}"
        if not isinstance(r, dict):
            errs.append(f"{tag}: オブジェクトでない")
            continue
        if not isinstance(rid, str) or not re.fullmatch(r"[a-z]+(\.[a-z0-9_]+)+", rid):
            errs.append(f"{tag}: id は <prefix>.<領域>.<名前>（小文字・数字・_）")
        elif not any(rid.startswith(p) for p in prefixes):
            errs.append(f"{tag}: id の接頭辞は {' / '.join(prefixes)} のいずれか")
        if rid in seen:
            errs.append(f"{tag}: id が重複")
        seen.add(rid)
        if r.get("gate") not in GATES:
            errs.append(f"{tag}: gate は {' | '.join(GATES)}")
        if r.get("severity") not in SEVERITIES:
            errs.append(f"{tag}: severity は {' | '.join(SEVERITIES)}")
        if r.get("scope", "job") not in SCOPES:
            errs.append(f"{tag}: scope は {' | '.join(SCOPES)}")
        if not str(r.get("summary") or "").strip():
            errs.append(f"{tag}: summary が空")
        c = r.get("check")
        kinds = [k for k in ("script", "manual", "builtin") if isinstance(c, dict) and k in c]
        if len(kinds) != 1:
            errs.append(f"{tag}: check は script | manual | builtin のいずれか 1 つ")
        elif kinds[0] == "script":
            if not isinstance(c["script"], str) or not isinstance(c.get("args", []), list):
                errs.append(f"{tag}: check.script は文字列、args は配列")
        elif kinds[0] == "manual":
            if not str(c["manual"]).strip():
                errs.append(f"{tag}: check.manual が空")
        elif not builtin_known(c["builtin"]):
            errs.append(f"{tag}: builtin '{c['builtin']}' は未定義（{', '.join(sorted(BUILTINS))}, phys.<{'|'.join(simcheck.PHYS_KINDS)}>）")
        elif c["builtin"].startswith("phys."):
            k = c["builtin"].split(".", 1)[1]
            if not c.get("file"):
                errs.append(f"{tag}: phys.* には file（例 \"{{run_dir}}/x.csv\"）が必要")
            unk = sorted(set(c) - PHYS_ALLOWED.get(k, set()))
            if unk:
                errs.append(f"{tag}: phys.{k} に未知の引数 {unk}（使えるもの: {sorted(PHYS_ALLOWED.get(k, ()))}）")
            if thresholds is not None:
                for key in [c.get("tol"), c.get("min_key"), c.get("max_key")]:
                    if isinstance(key, str) and key not in thresholds:
                        errs.append(f"{tag}: 閾値キー {key} が thresholds.json にない")
            for key in ("min", "max", "target"):
                if key in c and (isinstance(c[key], bool) or not isinstance(c[key], (int, float))):
                    errs.append(f"{tag}: {key} は数値（閾値は {key}_key / tol に thresholds キーを書く）")
            if "tol" in c and (isinstance(c["tol"], bool) or not isinstance(c["tol"], (int, float, str))):
                errs.append(f"{tag}: tol は数値か thresholds キー")
            if "direction" in c and c["direction"] not in ("decreasing", "increasing"):
                errs.append(f"{tag}: direction は decreasing | increasing")
            if isinstance(c.get("when"), dict) and not c["when"].get("meta"):
                errs.append(f"{tag}: when には meta（metadata のドットパス）が必要")
        if isinstance(c, dict) and "builtin" in c or "script" in c:
            texts = [str(x) for x in c.get("args", [])] + [str(c.get("file", ""))]
            toks = set(m for t in texts for m in _PH_TOKEN.findall(t))
            sc = r.get("scope", "job")
            bad = [t for t in toks if sc == "exp" and (t in ("job_dir", "run_dir") or t.startswith("params."))]
            if bad:
                errs.append(f"{tag}: scope={sc} では {{{'}, {'.join(sorted(bad))}}} を使えない")
    return errs


def _read_json(path):
    with open(path) as f:
        return json.load(f)


def rule_sources(exp_dir, core_rules=None, type_rules=None, scripts_dirs=()):
    """(core_rules_path, type_rules_path, scripts_dirs)。プラグイン内 → リポジトリ内の順に探す。"""
    ref = os.path.normpath(os.path.join(HERE, "..", "references"))
    root = os.path.normpath(os.path.join(HERE, "..", ".."))
    t = exp_type(exp_dir)
    if core_rules is None:
        for p in (os.path.join(ref, "core", "guardrails.json"), os.path.join(HERE, "..", "guardrails.json")):
            if os.path.isfile(p):
                core_rules = os.path.normpath(p)
                break
    if type_rules is None and t:
        for p in (os.path.join(ref, "type", "guardrails.json"), os.path.join(root, "types", t, "guardrails.json")):
            if os.path.isfile(p):
                type_rules = os.path.normpath(p)
                break
    sdirs = [HERE] + [os.path.abspath(d) for d in scripts_dirs]
    tdir = os.path.join(root, "types", t or "-", "scripts")
    if os.path.isdir(tdir) and tdir not in sdirs:
        sdirs.append(tdir)
    return core_rules, type_rules, sdirs


def load_rules(exp_dir, core_rules=None, type_rules=None, scripts_dirs=()):
    """(rules, sources_sha256, scripts_dirs, errors)。"""
    core_p, type_p, sdirs = rule_sources(exp_dir, core_rules, type_rules, scripts_dirs)
    t = exp_type(exp_dir)
    rules, shas, errs = [], {}, []
    for label, p, prefixes in (("core", core_p, ("core.",)),
                               ("type", type_p, tuple(f"{x}." for x in {TYPE_PREFIX.get(t, t or "-"), t or "-"}))):
        if not p:
            if label == "core":
                errs.append("core の guardrails.json が見つからない")
            continue
        try:
            rs = _read_json(p).get("rules", [])
        except (OSError, ValueError, AttributeError) as e:
            errs.append(f"{p}: 読めない（{e}）")
            continue
        errs += lint_rules(rs, prefixes, p)
        rules += [dict(r, _source=label) for r in rs if isinstance(r, dict)]
        shas[label] = sha256_file(p)
    ids = [r.get("id") for r in rules]
    errs += [f"id が core と種別で重複: {i}" for i in sorted(set(x for x in ids if ids.count(x) > 1))]
    return rules, shas, sdirs, errs


# ---------- ack / waiver ----------
def read_guardrails(exp_dir, meta):
    g = (meta or {}).get("guardrails")
    g = g if isinstance(g, dict) else {}
    norm = lambda xs: [{k: ("" if v is None else str(v)) for k, v in x.items()} for x in (xs or []) if isinstance(x, dict)]
    return {"acks": norm(g.get("acks")), "waivers": norm(g.get("waivers"))}


def _matches(entry, rid, labels):
    if entry.get("id") != rid:
        return False
    t = entry.get("target")
    return not t or t in labels


def find_entry(entries, rid, labels, required):
    """rid・target が一致し、required の項目が全て非空の最初の記録。不備のあるものは (None, 理由)。"""
    problem = None
    for e in entries:
        if _matches(e, rid, labels):
            miss = [k for k in required if not str(e.get(k) or "").strip()]
            if not miss:
                return e, None
            problem = f"{rid} の記録に {', '.join(miss)} がない"
    return None, problem


# ---------- 組み込み判定（check: {builtin}） ----------
class Ctx:
    def __init__(self, exp_dir):
        self.exp_dir = os.path.abspath(exp_dir)
        self.workspace = workspace_of(self.exp_dir)
        self.meta_path = os.path.join(self.exp_dir, "metadata.yaml")
        self.meta = load_yaml(self.meta_path)
        self.readme = read_text(os.path.join(self.exp_dir, "README.md"))

    def need_meta(self):
        if self.meta is None:
            return "metadata.yaml を読めない（YAML 構文エラー）ため判定できない"
        return None


def _job_yaml(job_dir):
    return load_yaml(os.path.join(job_dir, "job.yaml"))


def b_qoi_tolerance(c, target, chk):
    e = c.need_meta()
    if e:
        return "unknown", e
    qois = (c.meta.get("aim") or {}).get("qoi") or []
    if not qois:
        return "fail", "aim.qoi が空"
    bad = []
    for q in qois:
        tol = q.get("tolerance") if isinstance(q, dict) else None
        if not isinstance(q, dict) or not q.get("name") or isinstance(tol, bool) or not isinstance(tol, (int, float)) or tol <= 0:
            bad.append(str(q.get("name") if isinstance(q, dict) else q))
    return ("fail", f"tolerance が正の数でない QoI: {', '.join(bad)}") if bad else ("pass", f"{len(qois)} 個の QoI に tolerance あり")


def b_plausible_declared(c, target, chk):
    e = c.need_meta()
    if e:
        return "unknown", e
    bad = []
    for q in (c.meta.get("aim") or {}).get("qoi") or []:
        r = q.get("plausible_range") if isinstance(q, dict) else None
        if not (isinstance(r, list) and len(r) == 2) or not q.get("plausible_source"):
            bad.append(str(q.get("name") if isinstance(q, dict) else q))
    return ("fail", f"plausible_range / plausible_source が無い QoI: {', '.join(bad)}（文献・経験の範囲を記録する。physical-validity.md ⑨）") if bad \
        else ("pass", "全 QoI に plausible_range と出典あり")


def b_jobs_match(c, target, chk):
    e = c.need_meta()
    if e:
        return "unknown", e
    listed = set((c.meta.get("design") or {}).get("jobs") or [])
    actual = {os.path.basename(j) for j in job_dirs(c.exp_dir, include_excluded=True)}
    if not listed:
        return "fail", "design.jobs が空"
    if listed != actual:
        return "fail", f"design.jobs {sorted(listed)} と jobs/ {sorted(actual)} が不一致"
    return "pass", f"{len(actual)} job が一致"


def b_numerical_basis(c, target, chk):
    e = c.need_meta()
    if e:
        return "unknown", e
    d = c.meta.get("design") or {}
    if c.meta.get("kind") == "convergence":
        return "pass", "kind=convergence（この exp 自体が収束試験）"
    if d.get("depends_on"):
        return "pass", f"depends_on: {d['depends_on']}"
    if re.search(r"収束|convergence", str(d.get("notes") or ""), re.I):
        return "pass", "design.notes に収束確認の記述あり（同一 exp 内の収束 job を確認すること）"
    return "fail", "数値パラメータの根拠がない（depends_on に収束 exp を入れるか、収束 job を含めて design.notes に書く）"


def _resolve_in(rel, bases):
    for b in bases:
        p = os.path.normpath(os.path.join(b, rel))
        if os.path.isfile(p):
            return p
    return None


def b_inputs_from_hash(c, target, chk):
    e = c.need_meta()
    if e:
        return "unknown", e
    items, bad, n = [], [], 0
    for i in (c.meta.get("design") or {}).get("inputs_from") or []:
        if isinstance(i, dict):
            items.append(("inputs_from", i, i.get("path"), [
                os.path.join(c.workspace, "experiments", str(i.get("exp") or ""), "jobs", str(i.get("job") or "")),
                os.path.join(c.workspace, "experiments", str(i.get("exp") or "")), c.workspace]))
    for s in (c.meta.get("system") or {}).get("sources") or []:
        if isinstance(s, dict) and s.get("path"):
            items.append(("system.sources", s, s.get("path"), [c.workspace, c.exp_dir]))
    for kind, ent, rel, bases in items:
        n += 1
        label = f"{kind}:{rel}"
        want = str(ent.get("sha256") or "").strip().lower()
        if not want:
            bad.append(f"{label}: sha256 が未記録")
            continue
        p = _resolve_in(str(rel), bases)
        if not p:
            bad.append(f"{label}: ファイルが見つからない")
        elif sha256_file(p, cap=1 << 62) != want:
            bad.append(f"{label}: sha256 不一致（{p}）")
    if bad:
        return "fail", "; ".join(bad)
    return "pass", f"{n} 件の sha256 が一致" if n else "対象（sha256 付き参照）なし"


# --- テンプレートへの params 差し込み（simwb.py render） ---
_PH = re.compile(r"\{\{\s*([A-Za-z_][\w.]*)\s*\}\}")


def _lookup(d, dotted):
    cur = d
    for k in dotted.split("."):
        if not isinstance(cur, dict) or k not in cur:
            return False, None
        cur = cur[k]
    return True, cur


def _fmt_value(v):
    if isinstance(v, bool):
        return "true" if v else "false"
    if isinstance(v, (list, tuple)):
        return " ".join(_fmt_value(x) for x in v)
    return "" if v is None else str(v)


def render_template(text, job_yaml, meta):
    """{{name}} を job.yaml params > metadata design.fixed の順で解決し、{{seed}} {{job_id}} も使える。(出力, 未定義名のリスト)。"""
    params = (job_yaml or {}).get("params") or {}
    fixed = ((meta or {}).get("design") or {}).get("fixed") or {}
    special = {"seed": (job_yaml or {}).get("seed"), "job_id": (job_yaml or {}).get("id")}
    missing = []

    def sub(m):
        name = m.group(1)
        for src in (params, fixed, special):
            ok, v = _lookup(src, name)
            if ok and v is not None:
                return _fmt_value(v)
        missing.append(name)
        return m.group(0)

    return _PH.sub(sub, text), sorted(set(missing))


def _same(a, b):
    if isinstance(a, (int, float)) and isinstance(b, (int, float)) and not isinstance(a, bool) and not isinstance(b, bool):
        return abs(a - b) <= 1e-9 * max(1.0, abs(a), abs(b))
    return a == b


def _upstream_meta(c, exp_id):
    return load_yaml(os.path.join(c.workspace, "experiments", "exp_" + str(exp_id).removeprefix("exp_"), "metadata.yaml"))


def b_adopted_recorded(c, target, chk):
    e = c.need_meta()
    if e:
        return "unknown", e
    bad, n = [], 0
    for dep in (c.meta.get("design") or {}).get("depends_on") or []:
        um = _upstream_meta(c, dep)
        if um is None:
            continue
        if um.get("kind") in ("convergence", "calibration"):
            n += 1
            if not isinstance((um.get("conclusion") or {}).get("adopted"), dict) or not um["conclusion"]["adopted"]:
                bad.append(str(dep))
    return ("fail", f"収束/較正 exp の conclusion.adopted が未記録: {', '.join(bad)}") if bad else ("pass", f"{n} 件の上流 exp に adopted あり" if n else "対象の上流 exp なし")


def b_adopted_match(c, target, chk):
    e = c.need_meta()
    if e:
        return "unknown", e
    jy = _job_yaml(target["job_dir"]) or {}
    params = jy.get("params") or {}
    fixed = (c.meta.get("design") or {}).get("fixed") or {}
    bad, n = [], 0
    for dep in (c.meta.get("design") or {}).get("depends_on") or []:
        um = _upstream_meta(c, dep)
        adopted = ((um or {}).get("conclusion") or {}).get("adopted")
        if not isinstance(adopted, dict):
            continue
        for k, v in adopted.items():
            mine = params[k] if k in params else fixed.get(k, None) if k in fixed else None
            if k not in params and k not in fixed:
                continue
            n += 1
            if not _same(mine, v):
                bad.append(f"{k}: 採用値 {v}（{dep}） != この job {mine}")
    return ("fail", "; ".join(bad)) if bad else ("pass", f"{n} 件の採用値が一致" if n else "照合対象の採用値なし")


def b_schema(c, target, chk):
    e = c.need_meta()
    if e:
        return "unknown", e
    sp = None
    for p in (os.path.join(HERE, "..", "references", "type", "schema.json"),
              os.path.join(HERE, "..", "..", "types", str(exp_type(c.exp_dir)), "schema.json")):
        if os.path.isfile(p):
            sp = os.path.normpath(p)
            break
    if not sp:
        return "pass", "schema.json なし（検査対象なし）"
    sch = simcheck.load_schema(sp)
    errs = []
    if isinstance(sch.get("system"), dict):
        errs += [f"system: {x}" for x in simcheck.validate_schema(c.meta.get("system") or {}, sch["system"], "system")]
    if isinstance(sch.get("params"), dict):
        for jd in job_dirs(c.exp_dir):
            y = _job_yaml(jd) or {}
            errs += [f"{os.path.basename(jd)}.params: {x}" for x in simcheck.validate_schema(y.get("params") or {}, sch["params"], "params")]
    return ("fail", "; ".join(errs[:10])) if errs else ("pass", "system / params が schema に適合")


def b_verdicts_complete(c, target, chk):
    e = c.need_meta()
    if e:
        return "unknown", e
    req = (c.meta.get("verification") or {}).get("required") or []
    exp_level = (c.meta.get("verification") or {}).get("exp_level") or {}
    y = _job_yaml(target["job_dir"]) or {}
    v = y.get("verification") or {}
    bad = []
    for lv in req:
        ent = v.get(lv) if isinstance(v.get(lv), dict) and v.get(lv).get("verdict") else exp_level.get(lv)
        if not isinstance(ent, dict) or not ent.get("verdict"):
            bad.append(f"{lv}: 判定なし")
        elif ent["verdict"] not in ("pass", "n/a"):
            bad.append(f"{lv}: verdict={ent['verdict']}")
        elif not str(ent.get("evidence") or "").strip():
            bad.append(f"{lv}: evidence が空")
    return ("fail", "; ".join(bad)) if bad else ("pass", f"required {req} が全て pass/n/a + evidence あり")


def b_failure_classified(c, target, chk):
    y = _job_yaml(target["job_dir"])
    if y is None:
        return "unknown", "job.yaml を読めない（YAML 構文エラー）"
    bad = []
    for r in y.get("runs") or []:
        if r.get("verdict") != "fail":
            continue
        f = r.get("failure")
        cat = f.get("category") if isinstance(f, dict) else None
        if cat not in simcheck.FAILURE_CATEGORIES:
            bad.append(f"run {r.get('run')}: failure.category が無い/不正 '{cat}'")
        elif not r.get("diagnosis"):
            bad.append(f"run {r.get('run')}: diagnosis が空")
    return ("fail", "; ".join(bad)) if bad else ("pass", "fail の run は全て分類済み（または fail なし）")


def b_excluded_logged(c, target, chk):
    active = set(job_dirs(c.exp_dir))
    ex = [os.path.basename(j) for j in job_dirs(c.exp_dir, include_excluded=True) if j not in active]
    miss = [j for j in ex if j not in c.readme]
    return ("fail", f"README 判断ログに除外理由が無い job: {', '.join(miss)}") if miss else \
        ("pass", f"除外 job {len(ex)} 件の理由が README にある" if ex else "除外 job なし")


def b_check_gate(c, target, chk):
    st = gate_state(c.exp_dir, "check")
    return ("pass", "check ゲート合格済み") if st == "ok" else ("fail", f"check ゲートが合格していない（状態: {st}）")


def b_finite_outputs(c, target, chk):
    """最新 run の *.csv に NaN/inf がない（①有限性）。巨大ファイル・読めない表は対象外。"""
    rd = target.get("run_dir") or latest_run_dir(target["job_dir"])
    if not rd:
        return "unknown", "run がない"
    bad, n = [], 0
    for dp, _, fs in os.walk(rd):
        for f in sorted(fs):
            p = os.path.join(dp, f)
            if not f.endswith(".csv") or os.path.getsize(p) > 20 * 1024 * 1024:
                continue
            try:
                ok, ev = simcheck.phys_finite(simcheck.read_table(p))
            except ValueError:
                continue
            n += 1
            if not ok:
                bad.append(f"{os.path.relpath(p, rd)}: {ev}")
    return ("fail", "; ".join(bad[:5])) if bad else ("pass", f"{n} 個の CSV が全て有限" if n else "対象の CSV なし")


def _qoi_columns(path, names):
    t = simcheck.read_table(path)
    low = {k.lower(): k for k in t}
    out = {}
    for n in names:
        k = low.get(n.lower())
        if k:
            out[n] = t[k]
    if not out and len(names) == 1 and "value" in low:
        out[names[0]] = t[low["value"]]
    return out


def b_qoi_plausible(c, target, chk):
    e = c.need_meta()
    if e:
        return "unknown", e
    qois = [q for q in (c.meta.get("aim") or {}).get("qoi") or [] if isinstance(q, dict)]
    ranged = [q for q in qois if isinstance(q.get("plausible_range"), list) and len(q["plausible_range"]) == 2]
    if not ranged:
        return "pass", "plausible_range の宣言なし（design ゲートの core.design.plausible_declared で警告済み）"
    path = os.path.join(c.exp_dir, "analysis", "qoi.csv")
    try:
        cols = _qoi_columns(path, [q["name"] for q in ranged])
    except ValueError as ex:
        return "unknown", f"analysis/qoi.csv を読めない: {ex}"
    bad, miss, ok_n = [], [], 0
    for q in ranged:
        if q["name"] not in cols:
            miss.append(q["name"])
            continue
        lo, hi = q["plausible_range"]
        ok, ev = simcheck.phys_plausible(cols[q["name"]], lo, hi, q["name"])
        ok_n += ok
        if not ok:
            bad.append(ev + f"（出典: {q.get('plausible_source') or '未記録'}）")
    if bad:
        return "fail", "; ".join(bad)
    if miss:
        return "unknown", f"qoi.csv に列が無い QoI: {', '.join(miss)}（列名 = QoI 名、または 1 QoI なら value）"
    return "pass", f"{ok_n} 個の QoI が plausible_range 内"


_BOUND_KEYS = ("min", "max", "min_key", "max_key", "min_meta", "max_meta", "min_exclusive", "max_exclusive")
_BASE_KEYS = ("builtin", "file", "columns", "tol", "when")
PHYS_ALLOWED = {
    "finite": set(_BASE_KEYS),
    "range": set(_BASE_KEYS) | set(_BOUND_KEYS) | {"tol_mode"},
    "nonneg": set(_BASE_KEYS) | {"strict", "tol_mode"},
    "sum_to": set(_BASE_KEYS) | {"target"},
    "balance": set(_BASE_KEYS) | {"in", "out", "acc", "per_row", "time"},
    "monotone": set(_BASE_KEYS) | {"direction", "time"},
    "regime": set(_BASE_KEYS) | set(_BOUND_KEYS) | {"regime", "tol_mode"},
    "plausible": set(_BASE_KEYS) | set(_BOUND_KEYS) | {"qoi", "tol_mode"},
}


class _Err(Exception):
    pass


def _thresholds(c):
    if not hasattr(c, "_th"):
        th_path = None
        for p in (os.path.join(HERE, "..", "references", "type", "thresholds.json"),
                  os.path.join(HERE, "..", "..", "types", str(exp_type(c.exp_dir)), "thresholds.json")):
            if os.path.isfile(p):
                th_path = os.path.normpath(p)
                break
        c._th = simcheck.load_thresholds(th_path, c.meta_path)
    return c._th


def _th_value(c, key):
    th = _thresholds(c)
    if key not in th:
        raise _Err(f"閾値キー {key} が thresholds.json / metadata.yaml にない")
    return th[key], th.fmt(key)


def _tol(c, chk, notes):
    t = chk.get("tol")
    if isinstance(t, str):
        v, f = _th_value(c, t)
        notes.append(f)
        return v
    return t


def _meta_path_value(c, dotted):
    ok, v = _lookup(c.meta or {}, dotted)
    if not ok:
        raise _Err(f"metadata.yaml の {dotted} が未定義")
    return v


def _bound(c, chk, side, notes):
    if chk.get(side) is not None:
        return chk[side]
    if chk.get(side + "_key"):
        v, f = _th_value(c, chk[side + "_key"])
        notes.append(f)
        return v
    if chk.get(side + "_meta"):
        return _meta_path_value(c, chk[side + "_meta"])
    return None


def when_applies(c, when):
    """when: {meta: パス, equals | in | exists}。成立（適用する）なら True。"""
    ok, v = _lookup(c.meta or {}, when.get("meta", ""))
    if "exists" in when:
        return ok == bool(when["exists"])
    if "equals" in when:
        return ok and v == when["equals"]
    if "in" in when:
        return ok and v in when["in"]
    return ok


def b_phys(c, target, chk):
    if chk.get("when"):
        e = c.need_meta()
        if e:
            return "unknown", e
        if not when_applies(c, chk["when"]):
            return "pass", f"n/a: 不適用（when {chk['when']}）"
    try:
        pat = expand_text(str(chk.get("file", "")), target, c)
    except _Err as ex:
        return "unknown", str(ex)
    files = sorted(glob.glob(pat)) if re.search(r"[*?]", pat) else [pat]
    if not files:
        return "unknown", f"ファイルなし: {pat}"
    res = [(f, *_phys_one(c, chk, f)) for f in files]
    if len(res) == 1:
        return res[0][1], res[0][2]
    bad = [r for r in res if r[1] == "fail"]
    unk = [r for r in res if r[1] == "unknown"]
    st = "fail" if bad else "unknown" if unk else "pass"
    lines = [f"{len(res)} ファイル: fail {len(bad)} / unknown {len(unk)}"] + \
            [f"{os.path.basename(f)}: {s_}: {ev.splitlines()[0] if ev else ''}" for f, s_, ev in res]
    return st, "\n".join(lines)


def _phys_one(c, chk, f):
    kind = chk["builtin"].split(".", 1)[1]
    notes = []
    try:
        cols = chk.get("columns")
        tol = _tol(c, chk, notes)
        mode = chk.get("tol_mode", "abs")
        lo = hi = None
        if kind in ("range", "regime", "plausible"):
            if kind == "regime" and chk.get("regime"):
                rng = _meta_path_value(c, f"design.regime.{chk['regime']}")
                lo, hi = rng
                cols = cols or [chk["regime"]]
            elif kind == "plausible" and chk.get("qoi"):
                q = next((x for x in (c.meta or {}).get("aim", {}).get("qoi", []) if isinstance(x, dict) and x.get("name") == chk["qoi"]), None)
                r = (q or {}).get("plausible_range")
                if isinstance(r, list) and len(r) == 2:
                    lo, hi = r
                else:
                    lo, hi = _bound(c, chk, "min", notes), _bound(c, chk, "max", notes)
                    if lo is None and hi is None:
                        raise _Err(f"aim.qoi[{chk['qoi']}].plausible_range が未記録（文献・経験の範囲と plausible_source を記録する）")
                cols = cols or [chk["qoi"], "value"]
            else:
                lo, hi = _bound(c, chk, "min", notes), _bound(c, chk, "max", notes)
            if kind == "plausible" and lo is None and hi is None:
                raise _Err("plausible_range が未記録（qoi か min_key/max_key を指定）")
        if kind == "plausible" and cols and len(cols) > 1:  # 候補列のうち実在する最初の 1 列
            names = simcheck.read_table(f).header
            cols = [next((x for x in cols if x in names), cols[0])]
        t = simcheck.read_table(f, cols)
        if kind == "finite":
            ok, ev = simcheck.phys_finite(t)
        elif kind in ("range", "regime", "plausible"):
            ok, ev = simcheck.phys_range(t, lo, hi, tol, mode, bool(chk.get("min_exclusive")), bool(chk.get("max_exclusive")),
                                         what={"regime": "無次元数", "plausible": "QoI"}.get(kind, "値"))
        elif kind == "nonneg":
            ok, ev = simcheck.phys_nonneg(t, tol, mode, bool(chk.get("strict")))
        elif kind == "sum_to":
            ok, ev = simcheck.phys_sum_to(t, chk.get("target", 1), tol if tol is not None else 1e-6)
        elif kind == "balance":
            tb = simcheck.read_table(f)
            ser = lambda names: [tb[n] for n in (chk.get(names) or [])]
            if not chk.get("in") or not chk.get("out"):
                raise _Err("balance には in と out（列名のリスト）が必要")
            for n in [*chk["in"], *chk["out"], *(chk.get("acc") or [])] + ([chk["time"]] if chk.get("time") else []):
                if n not in tb:
                    raise ValueError(f"列 '{n}' がない（列: {', '.join(tb.header)}）: {f}")
            ok, ev = simcheck.phys_balance(ser("in"), ser("out"), ser("acc"), tol if tol is not None else 1e-3,
                                           tb[chk["time"]] if chk.get("time") else None, bool(chk.get("per_row")))
        else:  # monotone
            tb = simcheck.read_table(f)
            name = (cols or [tb.header[-1] if len(tb.header) > 1 else tb.header[0]])[0]
            if name not in tb:
                raise ValueError(f"列 '{name}' がない（列: {', '.join(tb.header)}）: {f}")
            if chk.get("time") and chk["time"] not in tb:
                raise ValueError(f"time 列 '{chk['time']}' がない: {f}")
            ok, ev = simcheck.phys_monotone(tb[name], chk.get("direction", "decreasing"), tol or 0.0,
                                            tb[chk["time"]] if chk.get("time") else None, name)
    except _Err as ex:
        return "unknown", str(ex)
    except ValueError as ex:
        return "unknown", str(ex)
    return ("pass" if ok else "fail"), ev + (" (" + "; ".join(x for x in notes if x) + ")" if any(notes) else "")


BUILTINS = {
    "qoi_tolerance": b_qoi_tolerance, "plausible_declared": b_plausible_declared, "jobs_match": b_jobs_match,
    "numerical_basis": b_numerical_basis, "inputs_from_hash": b_inputs_from_hash,
    "adopted_recorded": b_adopted_recorded, "adopted_match": b_adopted_match,
    "schema": b_schema, "verdicts_complete": b_verdicts_complete, "failure_classified": b_failure_classified,
    "excluded_logged": b_excluded_logged, "check_gate": b_check_gate, "finite_outputs": b_finite_outputs,
    "qoi_plausible": b_qoi_plausible,
}


def builtin_known(name):
    return name in BUILTINS or (name.startswith("phys.") and name.split(".", 1)[1] in simcheck.PHYS_KINDS)


# ---------- 実行 ----------
def targets_for(exp_dir, scope, only_job=None):
    """[(label, placeholders)]。"""
    ws = workspace_of(exp_dir)
    base = {"exp_dir": exp_dir, "workspace": ws}
    if scope == "exp":
        return [("exp", dict(base))]
    out = []
    for jd in job_dirs(exp_dir):
        j = os.path.basename(jd)
        if only_job and j != only_job:
            continue
        if scope == "job":  # {run_dir} は最新 run（無ければ展開できず unknown）
            rd = latest_run_dir(jd)
            out.append((j, dict(base, job_dir=jd, **({"run_dir": rd} if rd else {}))))
        else:
            rd = latest_run_dir(jd)
            out.append((f"{j}/runs/{os.path.basename(rd)}" if rd else f"{j}/runs/-", dict(base, job_dir=jd, **({"run_dir": rd} if rd else {}))))
    return out


_PH_TOKEN = re.compile(r"\{(exp_dir|job_dir|run_dir|workspace|params\.[\w.]+|meta\.[\w.]+)\}")


def expand_text(text, ph, c):
    """{exp_dir} {job_dir} {run_dir} {workspace} {params.<key>} {meta.<パス>} を展開。展開できなければ _Err。"""
    def sub(m):
        k = m.group(1)
        if k in ph:
            return str(ph[k])
        if k.startswith("params."):
            if "job_dir" not in ph:
                raise _Err(f"{{{k}}} はこの scope では使えない")
            y = _job_yaml(ph["job_dir"]) or {}
            ok, v = _lookup(y.get("params") or {}, k[7:])
            if not ok or v is None:
                raise _Err(f"{k[7:]} が未定義（job.yaml params）")
            return _fmt_value(v)
        if k.startswith("meta."):
            if c.meta is None:
                raise _Err("metadata.yaml を読めない")
            ok, v = _lookup(c.meta, k[5:])
            if not ok or v is None:
                raise _Err(f"{k[5:]} が未定義（metadata.yaml）")
            return _fmt_value(v)
        raise _Err(f"{{{k}}} を展開できない（この scope では使えない、または run が無い）")
    return _PH_TOKEN.sub(sub, text)


def run_script(rule, ph, sdirs, timeout, c):
    chk = rule["check"]
    path = next((os.path.join(d, chk["script"]) for d in sdirs if os.path.isfile(os.path.join(d, chk["script"]))), None)
    if not path:
        return "unknown", f"判定スクリプト {chk['script']} が見つからない（{', '.join(sdirs)}）"
    try:
        args = [expand_text(str(a), ph, c) for a in chk.get("args", [])]
    except _Err as e:
        return "unknown", str(e)
    env = dict(os.environ)
    env["PYTHONPATH"] = HERE + (os.pathsep + env["PYTHONPATH"] if env.get("PYTHONPATH") else "")
    try:
        r = subprocess.run([sys.executable, path, *args], capture_output=True, text=True, timeout=timeout,
                           cwd=ph["exp_dir"], env=env)
    except subprocess.TimeoutExpired:
        return "unknown", f"タイムアウト（{timeout}s）"
    except OSError as e:
        return "unknown", f"実行できない: {e}"
    ev = (r.stdout or "").strip()
    if r.returncode in (0, 1):
        return ("pass" if r.returncode == 0 else "fail"), ev or "(根拠の出力なし)"
    err = (r.stderr or "").strip()
    return "unknown", (ev + "\n" if ev else "") + (err or f"exit {r.returncode}（入力不正または異常終了）")


def evaluate(exp_dir, gate, only_job=None, core_rules=None, type_rules=None, scripts_dirs=(), timeout=DEFAULT_TIMEOUT):
    """ゲートを評価して結果 dict を返す（ファイルには書かない）。ルール不正は ValueError。"""
    exp_dir = os.path.abspath(exp_dir)
    rules, shas, sdirs, errs = load_rules(exp_dir, core_rules, type_rules, scripts_dirs)
    if errs:
        raise ValueError("; ".join(errs))
    c = Ctx(exp_dir)
    g = read_guardrails(exp_dir, c.meta)
    warnings = []
    if c.meta is None:
        warnings.append("metadata.yaml を読めない（YAML 構文エラー）。ack/waiver・組み込み判定は使えない")
    results = []
    for rule in rules:
        if rule["gate"] != gate:
            continue
        for label, ph in targets_for(exp_dir, rule.get("scope", "job"), only_job):
            labels = {label, label.split("/")[0]}
            chk = rule["check"]
            kind = next(k for k in ("script", "manual", "builtin") if k in chk)
            if kind == "script":
                st, ev = run_script(rule, ph, sdirs, timeout, c)
            elif kind == "builtin":
                try:
                    fn = b_phys if chk["builtin"].startswith("phys.") else BUILTINS[chk["builtin"]]
                    st, ev = fn(c, ph, chk)
                except Exception as e:  # 組み込み判定の想定外の例外は unknown に
                    st, ev = "unknown", f"組み込み判定 {chk['builtin']} が例外: {type(e).__name__}: {e}"
            else:
                st, ev = "unknown", f"未確認（manual）: {chk['manual']}"
                ack, prob = find_entry(g["acks"], rule["id"], labels, ("by", "date"))
                if ack:
                    st, ev = "ack", f"{ack.get('by')} {ack.get('date')} {ack.get('note', '')}".strip()
                elif prob:
                    ev += f"（ack 不備: {prob}）"
            if st in ("fail", "unknown") and rule["severity"] == "error":
                w, prob = find_entry(g["waivers"], rule["id"], labels, ("reason", "by", "date"))
                if w:
                    ev = f"[waived: {w.get('reason')} / {w.get('by')} {w.get('date')}] {ev}"
                    st = "waived"
                    if rule["id"] not in c.readme:
                        warnings.append(f"waiver {rule['id']}[{label}] が README 判断ログに記載されていない")
                elif prob:
                    warnings.append(f"waiver 不備: {prob}")
            results.append({"id": rule["id"], "severity": rule["severity"], "scope": rule.get("scope", "job"),
                            "target": label, "status": st, "kind": kind, "summary": rule["summary"],
                            "evidence": ev[:4000], "ref": rule.get("ref")})
    ok = all(r["status"] in OK_STATUS for r in results if r["severity"] == "error")
    return {"gate": gate, "exp": os.path.basename(exp_dir), "type": exp_type(exp_dir), "ok": ok,
            "partial": only_job, "evaluated": dt.datetime.now().astimezone().isoformat(timespec="seconds"),
            "rules_sha256": shas, "fingerprint": fingerprint(exp_dir, gate),
            "warnings": warnings, "results": results}


def save_result(exp_dir, res):
    if res.get("partial"):
        res = dict(res, ok=False)
    p = result_path(exp_dir, res["gate"], res.get("partial"))
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, "w") as f:
        json.dump(res, f, ensure_ascii=False, indent=2)
        f.write("\n")
    return p


MARK = {"pass": "PASS", "fail": "FAIL", "unknown": "UNKN", "ack": "ACK ", "waived": "WAIV"}


def format_table(res):
    lines = [f"## guard gate={res['gate']} {res['exp']}: {'OK' if res['ok'] else 'NG'}"
             + (f"  (partial job={res['partial']}: 結果はゲート判定に使われない)" if res.get("partial") else "")]
    for r in res["results"]:
        ev = (r["evidence"] or "").splitlines()
        first = ev[0] if ev else ""
        lines.append(f"  [{MARK[r['status']]}] {r['severity']:5s} {r['id']} @{r['target']}: {first}")
        if r["status"] in ("fail", "unknown"):
            lines.append(f"         {r['summary']}" + (f"  (ref: {r['ref']})" if r.get("ref") else ""))
            lines += [f"         | {x}" for x in ev[1:8]]
    for w in res["warnings"]:
        lines.append(f"  WARN  {w}")
    if not res["results"]:
        lines.append("  (このゲートに該当するルールなし)")
    return "\n".join(lines)


# ---------- validate / status 連携 ----------
def validate_problems(exp_dir, phase, enforce=True):
    """(errs, warns): phase が越えたゲートの未合格 = ERROR（enforce=False なら省く）、評価後の変更（stale）・waiver の未記載 = WARN。"""
    errs, warns = [], []
    pi = PHASES.index(phase) if phase in PHASES else 0
    for gate in GATES:
        res = load_result(exp_dir, gate)
        crossed = pi >= PHASES.index(GATE_NEXT[gate])
        stale = bool(res) and is_stale(exp_dir, gate, res)
        if crossed and enforce:
            if res is None:
                errs.append(f"phase={phase} だが {gate} ゲートが未実行: {guard_cmd(exp_dir, gate)}")
            elif not res.get("ok"):
                errs.append(f"phase={phase} だが {gate} ゲートが不合格（.guard/{gate}.json）: {guard_cmd(exp_dir, gate)}")
        if stale:
            warns.append(f".guard/{gate}.json の評価後に metadata.yaml / job.yaml / input が変更されている（stale）。再実行: {guard_cmd(exp_dir, gate)}")
    g = read_guardrails(exp_dir, load_yaml(os.path.join(exp_dir, "metadata.yaml")))
    readme = read_text(os.path.join(exp_dir, "README.md"))
    for w in g["waivers"]:
        if w.get("id") and w["id"] not in readme:
            warns.append(f"waiver {w['id']} が README 判断ログに記載されていない")
        miss = [k for k in ("reason", "by", "date") if not w.get(k)]
        if miss:
            warns.append(f"waiver {w.get('id')} に {', '.join(miss)} がない（無効）")
    for a in g["acks"]:
        miss = [k for k in ("by", "date") if not a.get(k)]
        if miss:
            warns.append(f"ack {a.get('id')} に {', '.join(miss)} がない（無効）")
    return errs, warns


def status_line(exp_dir):
    return "guard: " + " ".join(f"{g}={gate_state(exp_dir, g)}" for g in GATES)
