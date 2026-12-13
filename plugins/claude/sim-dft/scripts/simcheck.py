#!/usr/bin/env python3
"""種別 *_check.py と simwb.py が共有する判定モジュール（標準ライブラリのみ）。

種別スクリプトでの使い方（プラグインでは scripts/ に同居、リポジトリでは tests/helpers.py が PYTHONPATH を設定）:

    import os, sys
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import simcheck as sc

    ap = argparse.ArgumentParser(); ap.add_argument("run_dir"); sc.add_threshold_args(ap)
    a = ap.parse_args()
    if not os.path.isdir(a.run_dir): sc.bad_input(f"run_dir がない: {a.run_dir}")
    th = sc.load_thresholds(sc.locate(__file__, "thresholds.json"), sc.find_metadata(a.run_dir), a.threshold)
    fail = sc.classify_pbs(a.run_dir)                          # scheduler / resource 層
    v0 = sc.Verdict("V0", "fail", "pbs.log: ...") if fail else sc.Verdict("V0", "pass", "...")
    sys.exit(sc.emit([v0], failure=fail))                      # YAML を stdout へ、fail→1

verdict と failure の定義: references/core/verification.md, references/core/failures.md
"""
import argparse
import json
import math
import os
import re
import statistics
import signal
import sys
from dataclasses import dataclass

# ---------- 定数 ----------
VERDICTS = ("pass", "fail", "n/a", "unknown")

# 層の順（上流から）。値は subcategory の一覧。
FAILURE_CATEGORIES = {
    "scheduler": ("launch", "node", "terminated"),
    "resource": ("timeout", "memory", "disk", "license", "other"),
    "software": ("crash", "mpi_abort", "missing_executable", "other"),
    "input": ("missing_file", "syntax", "parameter"),
    "numerical": ("divergence", "nonconvergence", "instability", "nan"),
    "physical": ("conservation", "nonphysical"),
    "unknown": (),
}
ACTIONS = ("extend", "fix-resources", "fix-input", "redesign", "rerun", "report")
# 既定の次アクション。(category, subcategory) → action、無ければ category の既定。
DEFAULT_ACTION = {
    ("scheduler", "launch"): "rerun", ("scheduler", "node"): "rerun", ("scheduler", "terminated"): "report",
    ("resource", "timeout"): "extend", ("resource", "memory"): "fix-resources",
    ("resource", "disk"): "fix-resources", ("resource", "license"): "rerun", ("resource", "other"): "fix-resources",
    ("software", "missing_executable"): "fix-input", ("software", "crash"): "report",
    ("software", "mpi_abort"): "report", ("software", "other"): "report",
    ("input", ""): "fix-input",
    ("numerical", ""): "fix-input",
    ("physical", ""): "redesign",
    ("unknown", ""): "report",
}
EXIT_PASS, EXIT_FAIL, EXIT_BAD_INPUT = 0, 1, 2
EXIT_UNKNOWN = 2  # ガード判定スクリプト: 0 = pass（n/a 含む）, 1 = fail, 2 = unknown（判定不能・入力不正）


def default_action(category, subcategory=""):
    return DEFAULT_ACTION.get((category, subcategory)) or DEFAULT_ACTION.get((category, ""), "report")


# ---------- データ構造 ----------
def q(s):
    """YAML の二重引用符文字列（改行は空白に）。"""
    s = " ".join(str(s).split())
    return '"' + s.replace("\\", "\\\\").replace('"', '\\"') + '"'


@dataclass
class Verdict:
    level: str            # "V0".."V7"
    verdict: str          # pass | fail | n/a | unknown
    evidence: str = ""

    def __post_init__(self):
        if not re.fullmatch(r"V[0-7]", self.level):
            raise ValueError(f"level が不正: {self.level}")
        if self.verdict not in VERDICTS:
            raise ValueError(f"verdict が不正: {self.verdict}（{' | '.join(VERDICTS)}）")

    def to_yaml(self):
        return f"  {self.level}: {{verdict: {self.verdict}, evidence: {q(self.evidence)}}}"


@dataclass
class Failure:
    category: str
    subcategory: str = ""
    detail: str = ""      # 症状 → 原因の仮説（1 文）
    evidence: str = ""    # 根拠（ファイル: 該当行 / Exit_status）
    action: str = ""      # 空なら既定（default_action）

    def __post_init__(self):
        if self.category not in FAILURE_CATEGORIES:
            raise ValueError(f"failure.category が不正: {self.category}")
        if self.subcategory and self.subcategory not in FAILURE_CATEGORIES[self.category]:
            raise ValueError(f"failure.subcategory が不正: {self.category}/{self.subcategory}")
        self.action = self.action or default_action(self.category, self.subcategory)
        if self.action not in ACTIONS:
            raise ValueError(f"failure.action が不正: {self.action}")

    def to_yaml(self):
        return "\n".join([
            "failure:                      # job.yaml の runs[-1].failure に貼る（verdict=fail の run のみ）",
            f"  category: {self.category}",
            f"  subcategory: {self.subcategory or 'null'}",
            f"  detail: {q(self.detail)}",
            f"  evidence: {q(self.evidence)}",
            f"  action: {self.action}",
        ])


# ---------- 出力と exit code ----------
def format_yaml(verdicts, failure=None, comments=()):
    """job.yaml の `verification:` に貼れる YAML（＋ fail 時は failure ブロック）。"""
    lines = ["verification:"] + [v.to_yaml() for v in verdicts]
    lines += [f"# {c}" for c in comments]
    if failure is not None:
        lines.append(failure.to_yaml())
    return "\n".join(lines) + "\n"


def exit_code(verdicts):
    """規約: fail が 1 つでもあれば 1、それ以外（unknown を含む）は 0。入力不正の 2 は bad_input()。"""
    return EXIT_FAIL if any(v.verdict == "fail" for v in verdicts) else EXIT_PASS


def add_guard_arg(ap):
    """argparse に `--guard`（ガードレールから呼ぶとき。emit(..., guard=args.guard)）を追加。"""
    ap.add_argument("--guard", action="store_true",
                    help="ガード用: 1 行目に PASS|FAIL|UNKNOWN: 要約、fail→exit 1、unknown→exit 2")


def emit(verdicts, failure=None, comments=(), out=None, guard=False):
    """YAML を出力して exit code を返す。fail があるのに failure が無ければ unknown/report を補う。

    guard=True: stdout 1 行目に `PASS|FAIL|UNKNOWN: <要約>` を足し、fail があれば 1、unknown があれば 2、他は 0
    （渡した verdicts を全て対象とする。required のレベルだけ渡すこと）。"""
    if failure is None and any(v.verdict == "fail" for v in verdicts):
        failure = Failure("unknown", detail="fail の原因を分類できない（要確認）",
                          evidence="; ".join(v.evidence for v in verdicts if v.verdict == "fail"))
        print("WARN: fail なのに failure が無い → category=unknown を補った", file=sys.stderr)
    if guard:
        fails = [v for v in verdicts if v.verdict == "fail"]
        unk = [v for v in verdicts if v.verdict == "unknown"]
        label = "FAIL" if fails else "UNKNOWN" if unk else "PASS"
        bad = fails or unk
        summ = ", ".join(f"{v.level}={v.verdict}" for v in bad) if bad else f"{len(verdicts)} レベルが pass/n/a"
        (out or sys.stdout).write(f"{label}: {summ}\n")
    (out or sys.stdout).write(format_yaml(verdicts, failure, comments))
    if guard:
        return EXIT_FAIL if fails else EXIT_UNKNOWN if unk else EXIT_PASS
    return exit_code(verdicts)


def guard_result(ok, evidence=""):
    """ガード判定スクリプト（<prefix>_guard.py 等）の終了処理。stdout 1 行目に `PASS|FAIL|UNKNOWN: <要約>`、
    以降に根拠行（evidence の 2 行目以降）を出し、exit code を返す。

        sys.exit(sc.guard_result(True, "根拠"))   # 0 = pass（該当なしの n/a も True）
        sys.exit(sc.guard_result(False, "根拠"))  # 1 = fail
        sys.exit(sc.guard_result(None, "何が足りないか"))  # 2 = unknown（判定不能・入力不正）
    """
    label = "UNKNOWN" if ok is None else ("PASS" if ok else "FAIL")
    summary, _, rest = str(evidence).partition("\n")
    print(f"{label}: {summary}" + (f"\n{rest}" if rest else ""))
    return EXIT_UNKNOWN if ok is None else (EXIT_PASS if ok else EXIT_FAIL)


def bad_input(msg):
    """入力不正（run_dir がない、対応ログなし、引数エラー）: stderr に出して exit 2。"""
    print(f"error: {msg}", file=sys.stderr)
    sys.exit(EXIT_BAD_INPUT)


# ---------- ファイル位置 ----------
def locate(script_file, name):
    """同梱ファイルの場所。プラグイン: scripts/../references/type/<name>、リポジトリ: types/<t>/<name>。無ければ None。"""
    here = os.path.dirname(os.path.abspath(script_file))
    for p in (os.path.join(here, "..", "references", "type", name), os.path.join(here, "..", name)):
        if os.path.isfile(p):
            return os.path.normpath(p)
    return None


def find_metadata(run_dir):
    """runs/<n> → job → jobs → exp の metadata.yaml。無ければ None。"""
    p = os.path.join(os.path.abspath(run_dir), "..", "..", "..", "..", "metadata.yaml")
    return os.path.normpath(p) if os.path.isfile(p) else None


# ---------- YAML の簡易読み込み ----------
class YamlError(ValueError):
    """簡易パーサが扱えない構文（複数行文字列 | >、アンカー、タグ等）や構文エラー。"""


def _strip_comment(line):
    q = None
    for i, ch in enumerate(line):
        if q:
            if ch == "\\" and q == '"':
                continue
            if ch == q:
                q = None
        elif ch in "\"'" and (i == 0 or line[i - 1] in " \t[{,:-"):
            q = ch
        elif ch == "#" and (i == 0 or line[i - 1] in " \t"):
            return line[:i].rstrip()
    return line.rstrip()


def _plain(s):
    s = s.strip()
    if s in ("", "null", "Null", "NULL", "~"):
        return None
    if s in ("true", "True", "TRUE"):
        return True
    if s in ("false", "False", "FALSE"):
        return False
    if re.fullmatch(r"[-+]?\d+", s):
        return int(s)
    if re.fullmatch(r"[-+]?(\d+\.\d*|\.\d+|\d+)([eE][-+]?\d+)?", s):
        return float(s)
    if s[0] in "&*!|>@`%" and not s.startswith(("!=",)):
        raise YamlError(f"未対応の YAML 構文: {s[:30]}")
    return s


def _quoted(s):
    q = s[0]
    if len(s) < 2 or s[-1] != q:
        raise YamlError(f"クォートが閉じていない: {s[:30]}")
    body = s[1:-1]
    if q == "'":
        return body.replace("''", "'")
    esc = {"n": "\n", "t": "\t", '"': '"', "\\": "\\", "/": "/"}
    return re.sub(r"\\(.)", lambda m: esc.get(m.group(1), m.group(0)), body)


def _scalar_value(s):
    s = s.strip()
    return _quoted(s) if s[:1] in "\"'" else _plain(s)


class _Flow:
    def __init__(self, s):
        self.s, self.i = s, 0

    def ws(self):
        while self.i < len(self.s) and self.s[self.i] in " \t":
            self.i += 1

    def value(self):
        self.ws()
        if self.i >= len(self.s):
            raise YamlError("フロー形式が途中で終わっている")
        c = self.s[self.i]
        if c == "{":
            return self.map()
        if c == "[":
            return self.seq()
        if c in "\"'":
            j = self.i + 1
            while j < len(self.s):
                if self.s[j] == "\\" and c == '"':
                    j += 2
                    continue
                if self.s[j] == c:
                    if c == "'" and self.s[j + 1:j + 2] == "'":
                        j += 2
                        continue
                    break
                j += 1
            tok = self.s[self.i:j + 1]
            self.i = j + 1
            return _quoted(tok)
        j = self.i
        while j < len(self.s) and self.s[j] not in ",]}":
            if self.s[j] == ":" and (j + 1 == len(self.s) or self.s[j + 1] in " ,]}"):
                break
            j += 1
        tok = self.s[self.i:j]
        self.i = j
        return _plain(tok)

    def seq(self):
        self.i += 1
        out = []
        while True:
            self.ws()
            if self.s[self.i:self.i + 1] == "]":
                self.i += 1
                return out
            out.append(self.value())
            self.ws()
            if self.s[self.i:self.i + 1] == ",":
                self.i += 1
            elif self.s[self.i:self.i + 1] != "]":
                raise YamlError(f"フロー配列の区切りが不正: {self.s}")

    def map(self):
        self.i += 1
        out = {}
        while True:
            self.ws()
            if self.s[self.i:self.i + 1] == "}":
                self.i += 1
                return out
            k = self.value()
            self.ws()
            if self.s[self.i:self.i + 1] != ":":
                raise YamlError(f"フロー mapping に ':' がない: {self.s}")
            self.i += 1
            self.ws()
            out[k] = None if self.s[self.i:self.i + 1] in (",", "}") else self.value()
            self.ws()
            if self.s[self.i:self.i + 1] == ",":
                self.i += 1
            elif self.s[self.i:self.i + 1] != "}":
                raise YamlError(f"フロー mapping の区切りが不正: {self.s}")


def _flow_balanced(s):
    depth, q = 0, None
    for ch in s:
        if q:
            if ch == q:
                q = None
        elif ch in "\"'":
            q = ch
        elif ch in "[{":
            depth += 1
        elif ch in "]}":
            depth -= 1
    return depth <= 0


def _value(text):
    text = text.strip()
    if text[:1] in "[{":
        f = _Flow(text)
        v = f.value()
        f.ws()
        if f.i != len(text):
            raise YamlError(f"フロー形式の後ろに余計な文字: {text}")
        return v
    return _scalar_value(text)


_KEY = re.compile(r"""^("[^"]*"|'[^']*'|[^\s"'\[\]{},#&*!|>][^:]*?|[^\s"'\[\]{},#&*!|>])\s*:(?:\s+(.*)|)$""")


def parse_yaml(text):
    """このリポジトリのテンプレートが使う YAML の部分集合を読む簡易パーサ（標準ライブラリのみ）。

    対応: ブロックの mapping / list の入れ子、`- ` 要素内の mapping、フロー {k: v} / [a, b]（複数行可）、
    クォート付き/無しスカラー、数値・bool・null、# コメント。日付は文字列のまま。
    非対応（YamlError）: 複数行文字列（| >）、アンカー・エイリアス・タグ。
    """
    raw = text.splitlines()
    lines = []  # [indent, content]
    i = 0
    while i < len(raw):
        s = _strip_comment(raw[i])
        i += 1
        if not s.strip() or s.strip() in ("---", "..."):
            continue
        if "\t" in s[:len(s) - len(s.lstrip())]:
            raise YamlError("インデントにタブは使えない")
        while not _flow_balanced(s) and i < len(raw):  # 複数行のフロー形式を連結
            s += " " + _strip_comment(raw[i]).strip()
            i += 1
        lines.append([len(s) - len(s.lstrip()), s.strip()])
    if not lines:
        return {}
    pos = [0]

    def block(indent):
        ind, c = lines[pos[0]]
        return seq(ind) if c == "-" or c.startswith("- ") else mapping(ind)

    def nested(parent_indent, allow_same_seq=False):
        if pos[0] >= len(lines):
            return None
        ind, c = lines[pos[0]]
        if ind > parent_indent or (allow_same_seq and ind == parent_indent and (c == "-" or c.startswith("- "))):
            return block(ind)
        return None

    def mapping(indent):
        out = {}
        while pos[0] < len(lines):
            ind, c = lines[pos[0]]
            if ind < indent:
                break
            if ind > indent:
                raise YamlError(f"インデントが不正: {c}")
            if c == "-" or c.startswith("- "):
                break
            m = _KEY.match(c)
            if not m:
                raise YamlError(f"mapping の行として読めない: {c}")
            key = _scalar_value(m.group(1)) if m.group(1)[:1] in "\"'" else m.group(1).strip()
            rest = (m.group(2) or "").strip()
            pos[0] += 1
            if rest == "":
                out[key] = nested(indent, allow_same_seq=True)
            else:
                out[key] = _value(rest)
        return out

    def seq(indent):
        out = []
        while pos[0] < len(lines):
            ind, c = lines[pos[0]]
            if ind != indent or not (c == "-" or c.startswith("- ")):
                break
            rest = c[1:].strip()
            if rest == "":
                pos[0] += 1
                out.append(nested(indent))
            elif rest[:1] not in "[{\"'" and _KEY.match(rest):  # `- key: v`（要素が mapping）
                off = ind + (len(c) - len(c[1:].lstrip()))
                lines[pos[0]] = [off, rest]
                out.append(mapping(off))
            else:
                pos[0] += 1
                out.append(_value(rest))
        return out

    r = block(lines[0][0])
    if pos[0] < len(lines):
        raise YamlError(f"解釈できない行: {lines[pos[0]][1]}")
    return r


def load_yaml(path):
    """YAML ファイルを dict で返す（トップが mapping でなければ {}）。PyYAML があればそれを、無ければ parse_yaml。

    読めない構文は YamlError（PyYAML 使用時は yaml のエラー）。ファイルが無ければ OSError。
    """
    with open(path) as f:
        text = f.read()
    try:
        import yaml  # type: ignore
    except ImportError:
        d = parse_yaml(text)
    else:
        try:
            d = yaml.safe_load(text)
        except yaml.YAMLError as e:
            raise YamlError(str(e)) from e
    return d if isinstance(d, dict) else {}


def _load_yaml(path):
    """load_yaml の失敗時 None 版（互換用。種別スクリプトの旧呼び出し）。"""
    try:
        return load_yaml(path)
    except (OSError, ValueError):
        return None


def _scalar(s):
    s = s.strip().strip("\"'")
    if s in ("", "null", "~"):
        return None
    for conv in (int, float):
        try:
            return conv(s)
        except ValueError:
            pass
    return {"true": True, "false": False}.get(s, s)


def read_run_record(run_dir, job_yaml=None):
    """job.yaml の runs[] のうち run_dir（basename = run 番号）に該当する要素（dict）。無ければ {}。"""
    run_dir = os.path.abspath(run_dir)
    job_yaml = job_yaml or os.path.join(run_dir, "..", "..", "job.yaml")
    if not os.path.isfile(job_yaml):
        return {}
    n = os.path.basename(run_dir)
    d = _load_yaml(job_yaml)
    if d is not None:
        for r in d.get("runs") or []:
            if str(r.get("run")) == n:
                return r
        return {}
    with open(job_yaml) as f:
        text = f.read()
    m = re.search(r"^runs:\s*\n(.*?)(?=^\S|\Z)", text, re.M | re.S)
    for block in re.split(r"^\s*-\s+(?=run:)", m.group(1), flags=re.M)[1:] if m else []:
        rec = {}
        for line in block.splitlines():
            kv = re.match(r"^\s*(\w+):\s*(.*?)\s*(#.*)?$", line)
            if kv and kv.group(1) not in rec:
                rec[kv.group(1)] = _scalar(kv.group(2))
        if str(rec.get("run")) == n:
            return rec
    return {}


# ---------- PBS 層の分類（scheduler / resource） ----------
# (subcategory, 正規表現, 確実か)。確実でない（他の原因もあり得る）ものは「要確認」を detail に付ける。
_LOG_RULES = [
    ("resource", "disk", r"No space left on device", True),
    ("resource", "disk", r"Disk quota exceeded", True),
    ("resource", "timeout", r"PBS: job killed: walltime\s+\d+\s+exceeded limit", True),
    ("resource", "timeout", r"walltime\s+\d+\s+exceeded\s+limit", True),
    ("resource", "memory", r"PBS: job killed: v?mem\s+\S+\s+exceeded limit", True),
    ("resource", "memory", r"Cgroup mem(ory)? limit exceeded", True),
    ("resource", "memory", r"oom[-_ ]?kill|out of memory|std::bad_alloc|Cannot allocate memory", True),
    ("resource", "other", r"PBS: job killed: ncpus\s+\S+\s+exceeded limit", True),
    ("resource", "license", r"Unable to checkout|Failed to check ?out|FLEXlm|lmgrd|license (checkout )?(failed|error|not available|server)|No (valid )?license", False),
    ("scheduler", "node", r"node (is )?(down|failure)|node fail", False),
    ("resource", "memory", r"(?-i:(^|\s)Killed(\s|$))", False),       # bash が SIGKILL を報告。OOM とは限らない
]


def signal_name(n):
    try:
        return signal.Signals(n).name
    except ValueError:
        return f"signal {n}"


def grep_file(path, regex, flags=0):
    """最初に一致した (行番号, 行) か None。種別スクリプトのログ検査用。"""
    rx = re.compile(regex, flags)
    try:
        with open(path, errors="replace") as f:
            for i, line in enumerate(f, 1):
                if rx.search(line):
                    return i, line.rstrip("\n")[:200]
    except OSError:
        pass
    return None


def classify_pbs(run_dir, exit_status=None, job_yaml=None, log_files=("pbs.log",)):
    """scheduler / resource 層の失敗を判定。該当しなければ None（software 以降は種別スクリプトで判定）。

    exit_status: 引数 > job.yaml の該当 run の exit_status。Exit_status が 0 のときはログを走査しない。
    判定順: Exit_status<0（PBS 起動失敗）→ pbs.log の文字列 → 265/271（理由不明の kill）。
    """
    if exit_status is None:
        exit_status = read_run_record(run_dir, job_yaml).get("exit_status")
    try:
        es = int(exit_status) if exit_status is not None else None
    except (TypeError, ValueError):
        es = None
    es_txt = f"Exit_status={es}" if es is not None else "Exit_status 不明"
    if es is not None and es < 0:
        return Failure("scheduler", "launch", f"PBS 起動失敗（Exit_status={es}）。資源指定・ノード・環境を確認",
                       es_txt, "rerun")
    if es != 0:
        for log in log_files:
            path = os.path.join(run_dir, log)
            for cat, sub, rx, sure in _LOG_RULES:
                hit = grep_file(path, rx, re.I)
                if hit:
                    detail = f"{cat}/{sub}" + ("" if sure else "（要確認: 他の原因の可能性）")
                    return Failure(cat, sub, detail, f"{log}:{hit[0]}: {hit[1]}; {es_txt}")
    if es in (265, 271):
        return Failure("scheduler", "terminated",
                       f"{signal_name(es - 256)} で終了。walltime 超過（resource/timeout）・メモリ超過・qdel のいずれか"
                       "（要確認: resources_used と pbs.log を照合）", es_txt, "report")
    return None


# ---------- 閾値 ----------
class Thresholds:
    """キー `<level>.<metric>` → 値。由来（default | metadata | cli）を持ち、evidence 用の文字列を作れる。"""

    def __init__(self):
        self.values, self.units, self.sources, self.warnings = {}, {}, {}, []

    def get(self, key, default=None):
        return self.values.get(key, default)

    def __getitem__(self, key):
        return self.values[key]

    def __contains__(self, key):
        return key in self.values

    def fmt(self, *keys):
        """evidence に書く文字列。例: 'V1.scf_max_iter_ratio=0.9[default]'。"""
        return ", ".join(f"{k}={self.values[k]}{self.units.get(k, '')}[{self.sources[k]}]"
                         for k in keys if k in self.values)

    def _set(self, key, entry, source):
        if isinstance(entry, dict):
            if "value" not in entry:
                self.warnings.append(f"閾値 {key} に value がない（無視）")
                return
            if entry.get("unit"):
                self.units[key] = f" {entry['unit']}"
            entry = entry["value"]
        self.values[key], self.sources[key] = entry, source


def _metadata_thresholds(path):
    """metadata.yaml の verification.thresholds（dict）。(dict, warning|None)。"""
    d = _load_yaml(path)
    if d is not None:
        t = (d.get("verification") or {}).get("thresholds")
        return (t if isinstance(t, dict) else {}), None
    with open(path) as f:
        text = f.read()
    m = re.search(r"^verification:\s*\n((?:[ \t]+.*\n?|\n)*)", text, re.M)
    body = m.group(1) if m else ""
    tm = re.search(r"^([ \t]+)thresholds:[ \t]*(.*)\n((?:\1[ \t]+.*\n?)*)", body, re.M)
    if not tm:
        return {}, None
    inline, block = tm.group(2).split("#")[0].strip(), tm.group(3)
    out = {}
    if inline.startswith("{"):
        items = re.findall(r"([\w.\-]+)\s*:\s*([^,}]+)", inline)
    elif inline in ("", "{}"):
        items = re.findall(r"^\s+([\w.\-]+)\s*:[ \t]*([^\n#]*)", block, re.M)
    else:
        return {}, f"{path}: verification.thresholds を解釈できない（PyYAML が無い簡易読み込み）。無視した"
    for k, v in items:
        v = v.strip()
        if v.startswith("{"):
            return {}, f"{path}: thresholds の入れ子形式は PyYAML が必要。無視した（フラットな `key: value` にするか PyYAML を入れる）"
        if v:
            out[k] = _scalar(v)
    return out, None


def load_thresholds(type_defaults_json, metadata_yaml=None, overrides=None):
    """既定（種別 thresholds.json）< metadata.yaml verification.thresholds < overrides（CLI）。

    overrides: dict か ['KEY=VALUE', ...]。警告は Thresholds.warnings に入り stderr にも出す。
    """
    th = Thresholds()
    if type_defaults_json and os.path.isfile(type_defaults_json):
        with open(type_defaults_json) as f:
            for k, e in json.load(f).items():
                if not k.startswith("_"):
                    th._set(k, e, "default")
    elif type_defaults_json:
        th.warnings.append(f"既定の閾値ファイルがない: {type_defaults_json}")
    if metadata_yaml and os.path.isfile(metadata_yaml):
        try:
            md, warn = _metadata_thresholds(metadata_yaml)
        except Exception as e:  # 壊れた YAML など。判定自体は既定値で続ける
            md, warn = {}, f"{metadata_yaml}: thresholds を読めない（{e}）。無視した"
        if warn:
            th.warnings.append(warn)
        for k, e in md.items():
            if k not in th.values:
                th.warnings.append(f"metadata.yaml の閾値 {k} は種別の既定にないキー")
            th._set(k, e, "metadata")
    if overrides:
        items = overrides.items() if isinstance(overrides, dict) else [o.partition("=")[::2] for o in overrides]
        for k, v in items:
            th._set(k.strip(), _scalar(v) if isinstance(v, str) else v, "cli")
    for w in th.warnings:
        print(f"WARN: {w}", file=sys.stderr)
    return th


def add_threshold_args(ap):
    """argparse に `--threshold KEY=VALUE`（繰り返し可。最優先）を追加。"""
    ap.add_argument("--threshold", action="append", default=[], metavar="KEY=VALUE",
                    help="閾値の上書き（例 V1.scf_max_iter_ratio=0.8）。metadata.yaml verification.thresholds より優先")


# ---------- schema 検証（JSON Schema の小さなサブセット） ----------
_TYPES = {
    "object": lambda x: isinstance(x, dict),
    "array": lambda x: isinstance(x, list),
    "string": lambda x: isinstance(x, str),
    "boolean": lambda x: isinstance(x, bool),
    "integer": lambda x: isinstance(x, int) and not isinstance(x, bool),
    "number": lambda x: isinstance(x, (int, float)) and not isinstance(x, bool),
    "null": lambda x: x is None,
}


def validate_schema(obj, schema, path="$"):
    """type, required, properties, enum, minimum, maximum, items のみ。エラー文字列のリスト（空なら適合）。"""
    errs = []
    t = schema.get("type")
    if t is not None:
        ts = [t] if isinstance(t, str) else list(t)
        if not any(_TYPES[x](obj) for x in ts if x in _TYPES):
            return [f"{path}: 型が {'|'.join(ts)} でない（{type(obj).__name__}）"]
    if "enum" in schema and obj not in schema["enum"]:
        errs.append(f"{path}: {obj!r} は enum {schema['enum']} にない")
    if _TYPES["number"](obj):
        if "minimum" in schema and obj < schema["minimum"]:
            errs.append(f"{path}: {obj} < minimum {schema['minimum']}")
        if "maximum" in schema and obj > schema["maximum"]:
            errs.append(f"{path}: {obj} > maximum {schema['maximum']}")
    if isinstance(obj, dict):
        for k in schema.get("required", []):
            if k not in obj or obj[k] in (None, ""):
                errs.append(f"{path}.{k}: 必須キーが無い/空")
        for k, sub in (schema.get("properties") or {}).items():
            if k in obj and obj[k] is not None:
                errs += validate_schema(obj[k], sub, f"{path}.{k}")
    if isinstance(obj, list) and isinstance(schema.get("items"), dict):
        for i, x in enumerate(obj):
            errs += validate_schema(x, schema["items"], f"{path}[{i}]")
    return errs


def load_schema(path):
    with open(path) as f:
        return json.load(f)


# ---------- 表の読み込み・物理的妥当性の共通判定（references/core/physical-validity.md） ----------
class Table(dict):
    """列名 → float のリスト。header は列名の並び、skipped は数値でない行の数。"""
    header = ()
    skipped = 0


def _split_row(line):
    return [p.strip().strip("\"'") for p in re.split(r"[,\s]+", line.strip()) if p.strip()]


def _isnum(x):
    try:
        float(x)
        return True
    except ValueError:
        return False


def read_table(path, columns=None):
    """CSV / 空白区切りの数値表を読む。先頭の非数値行（`#` 付きも可）を列名とし、無ければ c0, c1, ...。
    `N/A` `NA` `-` は NaN（数値行の一部のとき）、行内 `#` 以降はコメント。

    columns: 列名または 0 始まりの列番号（str/int）のリスト。None なら全列。数値でない行は読み飛ばす
    （nan / inf は数値として読む）。ファイルや列が無ければ ValueError（呼び出し側で exit 2 / unknown）。
    """
    if not os.path.isfile(path):
        raise ValueError(f"ファイルがない: {path}")
    if path.lower().endswith(".parquet"):
        return read_parquet(path, columns)
    header, rows, skipped = None, [], 0
    with open(path, errors="replace") as f:
        for line in f:
            s = line.strip()
            if not s:
                continue
            body = s.lstrip("#@%").strip() if s[0] in "#@%" else re.sub(r"\s#.*$", "", s)
            parts = _split_row(body)
            nan_tokens = {"n/a", "na", "-", "--"}
            if any(x.lower() in nan_tokens for x in parts) and any(_isnum(x) for x in parts):
                parts = ["nan" if x.lower() in nan_tokens else x for x in parts]
            try:
                vals = [float(x) for x in parts]
            except ValueError:
                if header is None and not rows:
                    header = parts
                else:
                    skipped += 1
                continue
            if s[0] in "#@%":
                continue
            rows.append(vals)
    if not rows:
        raise ValueError(f"数値行がない: {path}")
    n = max(len(r) for r in rows)
    names = header if header and len(header) == n else [f"c{i}" for i in range(n)]
    sel = []
    for c in (columns if columns else names):
        c = str(c)
        if c in names:
            sel.append(names.index(c))
        elif c.isdigit() and int(c) < n:
            sel.append(int(c))
        else:
            raise ValueError(f"列 '{c}' がない（列: {', '.join(names)}）: {path}")
    t = Table()
    for i in sel:
        t[names[i]] = [r[i] if i < len(r) else float("nan") for r in rows]
    t.header, t.skipped = tuple(names), skipped
    return t


def _need(mod, hint):
    """任意依存の import。無ければ導入手順つきの ValueError（呼び出し側で exit 2 / unknown）。"""
    try:
        return __import__(mod)
    except ImportError:
        raise ValueError(f"{mod} が未導入。導入を進める: {hint}（ユーザーの承認を得て実行）") from None


def read_parquet(path, columns=None, where=None):
    """Parquet を DuckDB で読む（任意依存）。必要な列・行だけ読む。

    columns: 列名のリスト（None なら全列）。where: SQL の WHERE 句（例 `t > 100`。信頼できる入力のみ）。
    数値列だけを Table にする。DuckDB 未導入・列なしは ValueError。
    """
    if not os.path.isfile(path):
        raise ValueError(f"ファイルがない: {path}")
    duckdb = _need("duckdb", "`uv add duckdb`（一時利用は `uv run --with duckdb ...`）")
    q = lambda c: '"' + str(c).replace('"', '""') + '"'
    con = duckdb.connect()
    try:
        names = [r[0] for r in con.execute("DESCRIBE SELECT * FROM read_parquet(?)", [path]).fetchall()]
        for c in columns or []:
            if str(c) not in names:
                raise ValueError(f"列 '{c}' がない（列: {', '.join(names)}）: {path}")
        sel = ", ".join(q(c) for c in columns) if columns else "*"
        sql = f"SELECT {sel} FROM read_parquet(?)" + (f" WHERE {where}" if where else "")
        cur = con.execute(sql, [path])
        got = [d[0] for d in cur.description]
        data = cur.fetchall()
    except duckdb.Error as e:
        raise ValueError(f"Parquet を読めない: {path}: {e}") from None
    finally:
        con.close()
    if not data:
        raise ValueError(f"数値行がない: {path}")
    t = Table()
    for i, n in enumerate(got):
        col = [r[i] for r in data]
        try:
            t[n] = [float("nan") if x is None else float(x) for x in col]
        except (TypeError, ValueError):
            if columns:
                raise ValueError(f"列 '{n}' が数値でない: {path}") from None
    if not t:
        raise ValueError(f"数値列がない: {path}")
    t.header, t.skipped = tuple(n for n in got if n in t), 0
    return t


def write_parquet(path, cols):
    """列名→数値リストの dict を Parquet に書く（pyarrow、任意依存）。"""
    pa = _need("pyarrow", "`uv add pyarrow`（一時利用は `uv run --with pyarrow ...`）")
    import pyarrow.parquet as pq
    pq.write_table(pa.table({k: list(v) for k, v in cols.items()}), path)


def _flat(cols):
    return [(k, i, x) for k, v in cols.items() for i, x in enumerate(v)]


def phys_finite(cols):
    """① 有限性: NaN / inf がない。"""
    bad = [(k, i) for k, i, x in _flat(cols) if not math.isfinite(x)]
    n = sum(len(v) for v in cols.values())
    return (False, f"非有限値 {len(bad)}/{n} 点（先頭: {bad[0][0]} の行 {bad[0][1]}）") if bad else (True, f"{n} 点すべて有限")


def phys_range(cols, lo=None, hi=None, tol=0.0, tol_mode="abs", lo_excl=False, hi_excl=False, what="値"):
    """② 定義域 / ⑧ 領域 / ⑨ 範囲。境界 lo/hi（None=無制限）、tol は境界への許容（abs=絶対、rel=境界の絶対値に対する比）。
    excl=True なら境界値自体も違反（tol は適用しない）。非有限は fail。"""
    tol = tol or 0.0

    def slack(b):
        return tol * abs(b) if tol_mode == "rel" and b else tol if tol_mode != "rel" else tol * 1e-12

    vals = _flat(cols)

    def viol(x):
        if not math.isfinite(x):
            return True
        if lo is not None and (x <= lo if lo_excl else x < lo - slack(lo)):
            return True
        return hi is not None and (x >= hi if hi_excl else x > hi + slack(hi))

    bad = [(k, i, x) for k, i, x in vals if viol(x)]
    xs = [x for _, _, x in vals if math.isfinite(x)]
    lb, rb = ("(" if lo_excl else "["), (")" if hi_excl else "]")
    rng = f"{lb}{lo if lo is not None else '-inf'}, {hi if hi is not None else 'inf'}{rb}" + (f" tol={tol:g}({tol_mode})" if tol else "")
    if bad:
        k, i, x = bad[0]
        return False, f"{what}が範囲 {rng} 外: {len(bad)}/{len(vals)} 点（先頭 {k}[{i}]={x:g}、実測 min={min(xs, default=float('nan')):g} max={max(xs, default=float('nan')):g}）"
    return True, f"{what}は範囲 {rng} 内（min={min(xs, default=float('nan')):g} max={max(xs, default=float('nan')):g}, {len(vals)} 点）"


def phys_nonneg(cols, tol=0.0, tol_mode="abs", strict=False, what="値"):
    return phys_range(cols, lo=0.0, tol=tol, tol_mode=tol_mode, lo_excl=strict, what=what)


def phys_sum_to(cols, target=1.0, tol=1e-6):
    """③ 和の制約: 各行で指定列の和が target ± tol（絶対差）。"""
    n = min(len(v) for v in cols.values())
    worst, wi = 0.0, 0
    for i in range(n):
        d = abs(sum(v[i] for v in cols.values()) - target)
        if not math.isfinite(d):
            return False, f"行 {i} の和が非有限"
        if d > worst:
            worst, wi = d, i
    ok = worst <= tol
    return ok, f"和 - {target:g} の最大絶対差 {worst:.3g}（行 {wi}）{'<=' if ok else '>'} tol {tol:g}（列 {', '.join(cols)}）"


def _trapz(t, y):
    return sum(0.5 * (y[i] + y[i - 1]) * (t[i] - t[i - 1]) for i in range(1, len(y)))


def phys_balance(ins, outs, accs=(), tol=1e-3, time=None, per_row=False):
    """④ 収支: R = Σin − Σout − Σacc、相対誤差 |R| / max(|Σin|, |Σout|, 微小値) <= tol。
    ins / outs / accs は系列（float のリスト）のリスト。per_row=True は行ごと、既定は time があれば台形積分、無ければ合計。"""
    n = min(len(x) for x in [*ins, *outs, *accs])

    def row(i):
        return (sum(x[i] for x in ins), sum(x[i] for x in outs), sum(x[i] for x in accs))

    tiny = 1e-30
    if per_row:
        worst, wi = 0.0, 0
        for i in range(n):
            a, b, c = row(i)
            if not all(math.isfinite(x) for x in (a, b, c)):
                return False, f"行 {i} に非有限値"
            r = abs(a - b - c) / max(abs(a), abs(b), tiny)
            if r > worst:
                worst, wi = r, i
        ok = worst <= tol
        return ok, f"収支の相対誤差の最大 {worst:.3g}（行 {wi}）{'<=' if ok else '>'} tol {tol:g}"
    series = [row(i) for i in range(n)]
    if not all(math.isfinite(x) for r in series for x in r):
        return False, "非有限値あり"
    if time is not None:
        t = list(time)[:n]
        a, b, c = (_trapz(t, [r[k] for r in series]) for k in range(3))
        how = "時間積分（台形）"
    else:
        a, b, c = (sum(r[k] for r in series) for k in range(3))
        how = "合計"
    r = abs(a - b - c) / max(abs(a), abs(b), tiny)
    ok = r <= tol
    return ok, f"収支 {how}: Σin={a:.6g} Σout={b:.6g} Σacc={c:.6g} 相対誤差 {r:.3g} {'<=' if ok else '>'} tol {tol:g}"


def phys_monotone(series, direction="decreasing", tol=0.0, time=None, name="値"):
    """⑤ 単調性: 各ステップの逆行量が、隣接値の大きい方の絶対値に対する相対 tol 以下。time があればその昇順に並べ替える。"""
    v = list(series)
    if time is not None:
        v = [x for _, x in sorted(zip(time, v), key=lambda p: p[0])]
    sign = -1.0 if direction.startswith("dec") else 1.0
    worst, wi = 0.0, 0
    for i in range(1, len(v)):
        d = -sign * (v[i] - v[i - 1])
        if not math.isfinite(d):
            return False, f"{name}[{i}] が非有限"
        r = d / max(abs(v[i]), abs(v[i - 1]), 1e-30) if d > 0 else 0.0
        if r > worst:
            worst, wi = r, i
    ok = worst <= tol
    return ok, f"{name} は{'減少' if sign < 0 else '増加'}方向: 最大の相対逆行 {worst:.3g}（ステップ {wi}）{'<=' if ok else '>'} tol {tol:g}"


def phys_regime(cols, lo=None, hi=None, what="無次元数", **kw):
    return phys_range(cols, lo=lo, hi=hi, what=what, **kw)


def phys_plausible(values, lo, hi, what="QoI"):
    """⑨ QoI が plausible_range [lo, hi] 内。"""
    return phys_range({what: list(values)}, lo=lo, hi=hi, what=what)


PHYS_KINDS = ("finite", "range", "nonneg", "sum_to", "balance", "monotone", "regime", "plausible")


def phys_dispatch(kind, cols, cfg, tol=None):
    """CLI 用: kind と設定（min, max, target, direction）から判定。balance は列 [in, out, acc?]、monotone は先頭列。"""
    names = list(cols)
    if kind == "finite":
        return phys_finite(cols)
    if kind in ("range", "regime", "plausible"):
        return phys_range(cols, cfg.get("min"), cfg.get("max"), tol)
    if kind == "nonneg":
        return phys_nonneg(cols, tol)
    if kind == "sum_to":
        return phys_sum_to(cols, cfg.get("target", 1.0), tol if tol is not None else 1e-6)
    if kind == "balance":
        if len(names) not in (2, 3):
            raise ValueError("balance の列は [in, out] または [in, out, acc]")
        return phys_balance([cols[names[0]]], [cols[names[1]]], [cols[n] for n in names[2:]],
                            tol if tol is not None else 1e-3, per_row=True)
    if kind == "monotone":
        return phys_monotone(cols[names[0]], cfg.get("direction", "decreasing"), tol or 0.0, name=names[0])
    raise ValueError(f"未知の phys 種別: {kind}（{' | '.join(PHYS_KINDS)}）")


def _phys_cli(a):
    try:
        cols = read_table(a.file, a.columns)
        ok, ev = phys_dispatch(a.kind, cols, {"min": a.min, "max": a.max, "target": a.target, "direction": a.direction}, a.tol)
    except ValueError as e:
        sys.exit(guard_result(None, f"入力不正: {e}"))
    sys.exit(guard_result(ok, ev))


# ---------- 統計の要約 ----------
_T975 = {1: 12.706, 2: 4.303, 3: 3.182, 4: 2.776, 5: 2.571, 6: 2.447, 7: 2.365, 8: 2.306, 9: 2.262,
         10: 2.228, 11: 2.201, 12: 2.179, 13: 2.160, 14: 2.145, 15: 2.131, 16: 2.120, 17: 2.110,
         18: 2.101, 19: 2.093, 20: 2.086, 21: 2.080, 22: 2.074, 23: 2.069, 24: 2.064, 25: 2.060,
         26: 2.056, 27: 2.052, 28: 2.048, 29: 2.045, 30: 2.042}


def t975(df):
    """t 分布の両側 95% 点（df<=30 は表、以降は区間で近似）。"""
    if df in _T975:
        return _T975[df]
    return 2.021 if df <= 40 else 2.000 if df <= 60 else 1.980 if df <= 120 else 1.960


def summarize(x):
    """平均・標準偏差・SE・95% 区間半幅・相対 SE。n<2 は sd/se/ci95/rel_se が None。"""
    n = len(x)
    m = statistics.fmean(x)
    if n < 2:
        return {"n": n, "mean": m, "sd": None, "se": None, "ci95": None, "rel_se": None}
    sd = statistics.stdev(x)
    se = sd / math.sqrt(n)
    return {"n": n, "mean": m, "sd": sd, "se": se, "ci95": t975(n - 1) * se, "rel_se": se / abs(m) if m else float("inf")}


# ---------- CLI（動作確認・エージェント用） ----------
def _main():
    ap = argparse.ArgumentParser(description="scheduler/resource 層の失敗分類（classify）")
    sub = ap.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("classify", help="run_dir の pbs.log と Exit_status から scheduler/resource 層を判定")
    c.add_argument("run_dir")
    c.add_argument("--exit-status", type=int)
    c.add_argument("--job-yaml")
    p = sub.add_parser("phys", help="物理的妥当性の共通判定（physical-validity.md）。exit 0=pass 1=fail 2=unknown/入力不正")
    p.add_argument("kind", choices=PHYS_KINDS)
    p.add_argument("file", help="CSV / 空白区切りの表")
    p.add_argument("--columns", nargs="+", help="列名または列番号（balance は in out [acc]）")
    p.add_argument("--min", type=float)
    p.add_argument("--max", type=float)
    p.add_argument("--tol", type=float)
    p.add_argument("--target", type=float, default=1.0, help="sum_to の目標値")
    p.add_argument("--direction", default="decreasing", choices=["decreasing", "increasing"], help="monotone の向き")
    p.set_defaults(f=_phys_cli)
    a = ap.parse_args()
    if getattr(a, "f", None):
        a.f(a)
    if not os.path.isdir(a.run_dir):
        bad_input(f"run_dir がない: {a.run_dir}")
    f = classify_pbs(a.run_dir, a.exit_status, a.job_yaml)
    print(f.to_yaml() if f else "# scheduler/resource 層の失敗は検出されず（software 以降は種別スクリプト）")
    sys.exit(EXIT_FAIL if f else EXIT_PASS)


if __name__ == "__main__":
    _main()
