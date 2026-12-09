#!/usr/bin/env python3
"""DEM スクリプト共通: LAMMPS / LIGGGHTS ログの解析とアプリ層の失敗分類（標準ライブラリのみ）。

LAMMPS ログ解析（parse_log の thermo ブロック・終了マーカー・ERROR・Lost atoms・Dangerous builds）は
types/md/scripts/md_common.py と重複する。共通化候補（core の共通モジュールへ切り出す想定）:
  parse_log / column / detect_code / find_log / classify_app の LAMMPS 部分。
"""
import glob
import math
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import simcheck as sc  # noqa: E402

MARKER = re.compile(r"Total wall time")
ERR = re.compile(r"^ERROR\b|\bERROR:")
LOST = re.compile(r"Lost atoms")
NANRE = re.compile(r"(?<![A-Za-z_])-?(nan|inf)(?![A-Za-z_])", re.I)
WARN = re.compile(r"^WARNING\b")
LOOP = re.compile(r"^Loop time of")
DANGER = re.compile(r"^Dangerous builds\s*=\s*(\d+)")
MPI_ABORT = re.compile(r"MPI_ABORT was invoked|mpirun noticed that process rank")
SEGV = re.compile(r"Segmentation fault|SIGSEGV")
# 新しい LAMMPS: "  Time step     : 1e-05"。入力エコー: "timestep 1e-5"（バージョン依存・要確認）
DT_RES = (re.compile(r"^\s*Time step\s*:\s*(\S+)"), re.compile(r"^\s*timestep\s+([0-9.eE+-]+)\s*$"))

# ERROR 文言 → (category, subcategory)。上から最初の一致。文言はバージョン依存（要確認）。
ERR_RULES = [
    ("input", "missing_file", re.compile(r"Cannot open|Cannot read|No such file|[Cc]ould not open|Unable to open", re.I)),
    ("numerical", "instability", re.compile(r"Lost atoms|Out of range atoms|Neighbor list overflow")),
    ("input", "syntax", re.compile(r"Illegal .* command|Unknown command|Unrecognized|Invalid .* style|Expected (integer|floating)|Unexpected end of input|Substitution for illegal variable")),
]


def find_log(run_dir, explicit=None):
    """ログの場所。explicit（絶対/存在するパス、または run_dir 相対）> 既定名。pbs.log は除く。"""
    if explicit:
        return explicit if os.path.isabs(explicit) or os.path.exists(explicit) else os.path.join(run_dir, explicit)
    for pat in ("log.lammps", "log.liggghts", "log.out", "log", "*.log", "*.out", "*.o[0-9]*"):
        hits = [h for h in sorted(glob.glob(os.path.join(run_dir, pat)))
                if os.path.isfile(h) and os.path.basename(h) != "pbs.log"]
        if hits:
            return hits[0]
    return None


def detect_code(path):
    """先頭付近から 'lammps' | 'liggghts' | None。"""
    with open(path, errors="replace") as f:
        for _, line in zip(range(50), f):
            if line.startswith("LIGGGHTS"):
                return "liggghts"
            if line.startswith("LAMMPS"):
                return "lammps"
    return None


def parse_log(path):
    """thermo ブロック（先頭列 Step）と注目行（行番号付き）を返す。"""
    info = {"marker": None, "errors": [], "warnings": {}, "nan_first": None, "blocks": [],
            "dangerous": [], "dangerous_unchecked": False, "dt": None, "mpi_abort": None, "segv": None}
    cur = None
    with open(path, errors="replace") as f:
        for n, line in enumerate(f, 1):
            s = line.rstrip("\n")
            t = s.split()
            if MARKER.search(s):
                info["marker"] = (n, s.strip())
            if ERR.search(s) or LOST.search(s):
                info["errors"].append((n, s.strip()))
            if MPI_ABORT.search(s) and not info["mpi_abort"]:
                info["mpi_abort"] = (n, s.strip())
            if SEGV.search(s) and not info["segv"]:
                info["segv"] = (n, s.strip())
            m = DANGER.match(s)
            if m:
                info["dangerous"].append(int(m.group(1)))
            elif "Dangerous builds not checked" in s:
                info["dangerous_unchecked"] = True
            if info["dt"] is None:
                for rx in DT_RES:
                    m = rx.match(s)
                    if m:
                        try:
                            info["dt"] = float(m.group(1))
                        except ValueError:
                            pass
                        break
            if WARN.match(s):
                key = re.sub(r"[0-9.eE+-]+", "#", s)[:80]
                info["warnings"][key] = info["warnings"].get(key, 0) + 1
                continue                       # thermo ブロックの途中に出る WARNING でブロックを閉じない
            if t and t[0] == "Step" and len(t) > 1:
                cur = {"cols": t, "rows": []}
                info["blocks"].append(cur)
                continue
            if cur is not None:
                if LOOP.match(s):
                    cur = None
                    continue
                if len(t) == len(cur["cols"]):
                    try:
                        row = [float(v) for v in t]
                        cur["rows"].append(row)
                        if info["nan_first"] is None and any(math.isnan(v) or math.isinf(v) for v in row):
                            info["nan_first"] = (n, s.strip())
                        continue
                    except ValueError:
                        if NANRE.search(s):
                            info["nan_first"] = info["nan_first"] or (n, s.strip())
                            continue
                cur = None
    return info


def column(info, name):
    out = []
    for b in info["blocks"]:
        if name in b["cols"]:
            i = b["cols"].index(name)
            out.extend(r[i] for r in b["rows"])
    return out


def classify_app(info, base):
    """アプリのログから software / input / numerical 層の Failure を返す。該当なしは None。

    最初の ERROR 行の文言で分類。numerical（Lost atoms 等）の前に nan が出ていれば nan（根本原因）とする。
    """
    err = min(info["errors"]) if info["errors"] else None
    if err:
        n, text = err
        for cat, sub, rx in ERR_RULES:
            if rx.search(text):
                if cat == "numerical" and info["nan_first"] and info["nan_first"][0] < n:
                    break
                return sc.Failure(cat, sub, f"{text[:100]}", f"{base}:{n}: {text[:160]}")
        if not info["nan_first"] or info["nan_first"][0] > n:
            return sc.Failure("input", "parameter", f"ERROR: {text[:100]}（要確認: 入力値・組合せの誤りと推定）",
                              f"{base}:{n}: {text[:160]}")
    if info["nan_first"]:
        n, text = info["nan_first"]
        return sc.Failure("numerical", "nan", f"thermo に nan/inf（line {n}）。発散の疑い: Δt・初期重なり・載荷速度を確認",
                          f"{base}:{n}: {text[:160]}")
    if info["mpi_abort"]:
        n, text = info["mpi_abort"]
        return sc.Failure("software", "mpi_abort", "MPI_ABORT（先に落ちた rank の出力を確認）", f"{base}:{n}: {text[:160]}")
    if info["segv"]:
        n, text = info["segv"]
        return sc.Failure("software", "crash", "セグメンテーション違反", f"{base}:{n}: {text[:160]}")
    return None


# ---------- 記録（metadata.yaml / job.yaml）の読み込み ----------
# PyYAML が無い環境向けの簡易ブロック読み込み（入れ子マッピング・インライン [a, b] / {k: v}・スカラーのみ。ブロックリストは無視）。
# 共通化候補: simcheck の公開 load_yaml。
def _inline(v):
    v = v.strip()
    if v.startswith("[") and v.endswith("]"):
        return [sc._scalar(x) for x in v[1:-1].split(",") if x.strip()]
    if v.startswith("{") and v.endswith("}"):
        out = {}
        for part in v[1:-1].split(","):
            k, _, x = part.partition(":")
            if k.strip():
                out[k.strip()] = sc._scalar(x)
        return out
    return sc._scalar(v)


def load_yaml_lite(path):
    if not path or not os.path.isfile(path):
        return {}
    d = sc._load_yaml(path)
    if d is not None:
        return d
    root, stack = {}, [(-1, {})]
    stack[0] = (-1, root)
    with open(path) as f:
        for line in f:
            s = re.sub(r"(^|\s)#.*$", "", line.rstrip("\n"))
            m = re.match(r"^(\s*)([\w.\-]+):\s*(.*)$", s)
            if not m:
                continue
            ind, k, v = len(m.group(1)), m.group(2), m.group(3).strip()
            while stack and stack[-1][0] >= ind:
                stack.pop()
            parent = stack[-1][1]
            if v == "":
                parent[k] = {}
                stack.append((ind, parent[k]))
            else:
                parent[k] = _inline(v)
    return root


def read_meta(exp_dir):
    return load_yaml_lite(os.path.join(exp_dir, "metadata.yaml"))


def read_params(job_dir):
    """job の有効 params = metadata design.fixed < job.yaml params（＋ job.yaml seed）。"""
    exp_dir = os.path.normpath(os.path.join(job_dir, "..", ".."))
    fixed = ((read_meta(exp_dir).get("design") or {}).get("fixed")) or {}
    job = load_yaml_lite(os.path.join(job_dir, "job.yaml"))
    p = dict(fixed if isinstance(fixed, dict) else {})
    p.update(job.get("params") or {})
    if job.get("seed") is not None:
        p.setdefault("seed", job["seed"])
    return p


def ke_ratio(info, th, ke_col, ref):
    """最終 KE / 基準エネルギー と V5.ke_ratio_max の比較。ref は数値、または thermo 列名。
    戻り値 (verdict, evidence, ratio)。基準が無い/0 は unknown。"""
    ke = column(info, ke_col)
    r = ref if isinstance(ref, (int, float)) else (column(info, ref) or [None])[-1] if ref else None
    if not ke or not r:
        return "unknown", f"列 {ke_col} が thermo に無い、または基準エネルギーが無い/0", None
    x = ke[-1] / r
    ok = x <= th["V5.ke_ratio_max"]
    return ("pass" if ok else "fail"), f"最終 KE/E_ref={x:.3g} {'<=' if ok else '>'} {th['V5.ke_ratio_max']:g}; {th.fmt('V5.ke_ratio_max')}", x


# ---------- 解析結果の CSV 書き出し（ガードレールの builtin 判定 phys.* が読む） ----------
def write_csv(path, header, rows):
    import csv
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    with open(path, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(header)
        w.writerows(rows)


def thermo_rows(info, extra=None):
    """最大の thermo ブロックと同じ列を持つ行を連結。extra: {列名: f(row_dict)->値}。(header, rows)。"""
    if not info["blocks"]:
        return [], []
    cols = max(info["blocks"], key=lambda b: len(b["rows"]))["cols"]
    rows = []
    for b in info["blocks"]:
        if b["cols"] == cols:
            for r in b["rows"]:
                d = dict(zip(cols, r))
                rows.append(r + [f(d) for f in (extra or {}).values()])
    return cols + list((extra or {}).keys()), rows
