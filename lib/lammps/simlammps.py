#!/usr/bin/env python3
"""LAMMPS / LIGGGHTS のログ・thermo 解析と ERROR → failure 対応表（標準ライブラリのみ）。md と dem が共用する。
判定（閾値・failure の組み立て）は呼び出し側。ここは抽出と分類だけ。

  parse_lammps_thermo(path)  thermo ブロック [{'header', 'rows'}]（先頭列 Step の one/custom 形式）
  lammps_scan(text)          ログ全文の判定材料（終了マーカー・ERROR・nan・WARNING・最小化停止理由・Dangerous builds・kspace 精度）
  parse_log(path) / column / thermo_rows / find_log / detect_code / classify_app / ERR_RULES
"""
import glob
import math
import os
import re
import sys
from collections import Counter

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import simcheck as sc  # noqa: E402

LMP_ERR = re.compile(r"^\s*ERROR\b|\bERROR:|Lost atoms|Out of range atoms|Bond atoms .* missing|Neighbor list overflow")
NAN = re.compile(r"(^|\s)[-+]?(nan|inf)(\s|$)", re.I)
MARKER = re.compile(r"Total wall time")
WARN = re.compile(r"^WARNING\b")
LOOP = re.compile(r"^Loop time of")
DANGER = re.compile(r"^Dangerous builds\s*=\s*(\d+)")
MPI_ABORT = re.compile(r"MPI_ABORT was invoked|mpirun noticed that process rank")
SEGV = re.compile(r"Segmentation fault|SIGSEGV")
# 新しい LAMMPS: "  Time step     : 1e-05"。入力エコー: "timestep 1e-5"（バージョン依存・要確認）
DT_RES = (re.compile(r"^\s*Time step\s*:\s*(\S+)"), re.compile(r"^\s*timestep\s+([0-9.eE+-]+)\s*$"))

# (regex, category, subcategory, 説明)。上から最初に一致したものを採る。層の上流を先に。文言はバージョン依存（要確認）。
ERR_RULES = [
    (r"Segmentation fault", "software", "crash", "セグメンテーション違反"),
    (r"Cannot open|Cannot read|No such file|[Cc]ould not open|Unable to open", "input", "missing_file", "入力・ポテンシャル・restart ファイルが開けない"),
    (r"Unknown command|Unrecognized|Illegal .* command|Invalid .* style|Expected (integer|floating)|Unexpected end of input|Substitution for illegal variable",
     "input", "syntax", "入力スクリプトの構文エラー"),
    (r"Neighbor list overflow", "input", "parameter", "近接リストあふれ（neigh_modify one の不足。要確認）"),
    (r"Lost atoms|Out of range atoms|Bond atoms .* missing", "numerical", "instability", "原子消失（爆発・重なり・Δt 過大の疑い）"),
]


def isfloat(s):
    try:
        float(s)
        return True
    except ValueError:
        return False


def parse_lammps_thermo(path):
    """LAMMPS log の thermo ブロックを返す: [{'header': [...], 'rows': [[float]...]}, ...]。
    `thermo_style one/custom` 形式（先頭列 Step）のみ。multi 形式は非対応。"""
    secs, cur = [], None
    with open(path, errors="replace") as f:
        for line in f:
            t = line.split()
            if not t:
                continue
            if t[0] == "Step" and not any(isfloat(x) for x in t):
                cur = {"header": t, "rows": []}
                secs.append(cur)
            elif line.startswith("Loop time of"):
                cur = None
            elif cur is not None and len(t) == len(cur["header"]) and all(isfloat(x) for x in t):
                cur["rows"].append([float(x) for x in t])
    return secs


def lammps_scan(text):
    """LAMMPS ログ全文から判定材料を抜き出す（判定はしない）。行番号は 1 始まり。

    戻り値: {finished: 終了マーカー有無, errors/nan: [(行, 文字列)], warnings: Counter,
             min_stops: [(行, 停止理由)], dangerous: [(行, 件数)], kspace_acc: [(行, 精度)]}
    """
    lines = text.splitlines()
    out = {"finished": bool(re.search(r"^Total wall time:", text, re.M)), "errors": [], "nan": [],
           "min_stops": [], "dangerous": [], "kspace_acc": [], "warnings": Counter(),
           "dangerous_unchecked": "Dangerous builds not checked" in text}
    for i, l in enumerate(lines, 1):
        s = l.strip()
        if LMP_ERR.search(l):
            out["errors"].append((i, s))
        if NAN.search(l) and not l.lstrip().startswith(("WARNING", "#")):
            out["nan"].append((i, s))
        if l.startswith("WARNING:"):
            w = " ".join(l.split("WARNING:", 1)[1].split())[:50]
            out["warnings"][re.sub(r"\d+", "N", w)] += 1
        m = re.search(r"Stopping criterion = (.+)", l)
        if m:
            out["min_stops"].append((i, m.group(1).strip()))
        m = re.search(r"Dangerous builds = (\d+)", l)
        if m:
            out["dangerous"].append((i, int(m.group(1))))
        m = re.search(r"estimated relative force accuracy = ([\d.eE+-]+)", l)
        if m:
            out["kspace_acc"].append((i, float(m.group(1))))
    return out


def parse_lammps_help(text, want=()):
    """`lmp -h` の出力 → version・Installed packages・want に挙げたパッケージの有無（simenv の probe 用）。"""
    ver = re.search(r"Large-scale Atomic/Molecular Massively Parallel Simulator - (.+)", text)
    m = re.search(r"Installed packages:\s*\n(.*?)\n\s*\n", text, re.S)
    pk = sorted(m.group(1).split()) if m else []
    return {"version": ver.group(1).strip() if ver else "unknown", "packages": pk or "unknown",
            "has": {k: (k in pk) if pk else "unknown" for k in want}}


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
            if LMP_ERR.search(s):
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
                        if NAN.search(s):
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
        for rx, cat, sub, _desc in ERR_RULES:
            if re.search(rx, text):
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
