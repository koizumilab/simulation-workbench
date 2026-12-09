"""Phase Field 種別スクリプト共通（ログ・表形式 CSV の読み取り）。標準ライブラリのみ。pf_check.py / pf_scheil.py が使う。

出力（Verdict/Failure/emit）・PBS 分類・閾値は core の simcheck を使う（ここでは実装しない）。
"""
import csv
import glob
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import simcheck as sc  # noqa: E402

CATS = list(sc.FAILURE_CATEGORIES)


def detect_code(run_dir):
    job = os.path.join(os.path.abspath(run_dir), "..", "..")
    for d in (run_dir, job):
        if glob.glob(os.path.join(d, "*.dri")):
            return "micress"
    return "moose"


def find_log(run_dir):
    for pat in ("log.out", "*.log", "*.out", "*.TXT", "*.txt", "*.o[0-9]*"):
        for f in sorted(glob.glob(os.path.join(run_dir, pat))):
            if os.path.isfile(f) and os.path.basename(f) != "pbs.log":
                return f
    return None


def find_csv(run_dir):
    c = sorted(glob.glob(os.path.join(run_dir, "*_out.csv"))) or sorted(glob.glob(os.path.join(run_dir, "*.csv")))
    c = [f for f in c if not re.search(r"_\d{4}\.csv$", f)]  # VectorPostprocessor の連番 CSV を除く
    return c[0] if c else None


def num(s):
    try:
        return float(s)
    except (TypeError, ValueError):
        return None


def parse_log(path, P):
    rx = lambda s: re.compile(s) if s else None
    step, nl, div, nanx, nanf = rx(P.get("step")), rx(P.get("nl")), rx(P.get("diverged")), rx(P.get("nan")), rx(P.get("nan_line_filter"))
    fin = [re.compile(s) for s in P.get("finished") or []]
    cut = [re.compile(s) for s in P.get("cutback") or []]
    abt = [re.compile(s) for s in P.get("abort") or []]
    rules = [(re.compile(r["regex"]), r) for r in P.get("rules") or []]
    R = {"finished": False, "bad": [], "div": [], "aborted": None, "cutbacks": 0, "steps": [], "nl_seen": False, "hits": []}
    with open(path, errors="replace") as f:
        for ln, line in enumerate(f, 1):
            if any(x.search(line) for x in fin):
                R["finished"] = True
            if any(x.search(line) for x in cut):
                R["cutbacks"] += 1
            if R["aborted"] is None and any(x.search(line) for x in abt):
                R["aborted"] = (ln, line.strip()[:120])
            if div:
                m = div.search(line)
                if m and m.group(0) not in R["div"]:
                    R["div"].append(m.group(0))
            for r, rule in rules:
                if r.search(line) and sum(1 for h in R["hits"] if h[0] is rule) < 1:
                    R["hits"].append((rule, ln, line.strip()[:160]))
            if step:
                m = step.search(line)
                if m:
                    g = m.groupdict()
                    R["steps"].append({"t": num(g.get("t")), "dt": num(g.get("dt")), "its": 0})
                    continue
            if nl:
                m = nl.match(line)
                if m:
                    R["nl_seen"] = True
                    if R["steps"]:
                        R["steps"][-1]["its"] = max(R["steps"][-1]["its"], int(m.group("it")))
            if nanx and (nanf is None or nanf.search(line)) and nanx.search(line) and len(R["bad"]) < 3:
                R["bad"].append(ln)
    return R


def read_csv(path, delimiter=None):
    """表形式出力（CSV/空白区切り）を {列名: [float]} で読む。'#' 始まりの行は無視、先頭の非コメント行を見出しとする。
    区切りは自動判定（カンマ > タブ > 空白）。戻り値 (見出し, 列辞書)。"""
    with open(path, errors="replace") as f:
        lines = [l.rstrip("\n") for l in f if l.strip() and not l.lstrip().startswith("#")]
    if not lines:
        return [], {}
    d = delimiter or ("," if "," in lines[0] else "\t" if "\t" in lines[0] else None)
    rows = list(csv.reader(lines, delimiter=d)) if d else [l.split() for l in lines]
    head = [h.strip() for h in rows[0]]
    cols = {h: [] for h in head}
    for row in rows[1:]:
        for h, v in zip(head, row):
            x = num(v.strip())
            cols[h].append(x if x is not None else float("nan"))
    return head, cols


def pick(fails):
    """最も上流の層の Failure を返す。"""
    return min(fails, key=lambda f: CATS.index(f.category)) if fails else None


def check_energy(cols, col, th):
    """F の単調非増加。(verdict ok|None(判定不能), evidence, Failure|None)。"""
    e = cols.get(col)
    if e is None:
        return None, f"エネルギー列 '{col}' なし（列: {list(cols)}）", None
    if len(e) < 2 or any(x != x for x in e):
        return False, "F に nan または点数不足", sc.Failure("numerical", "nan", "全自由エネルギー列に nan/点数不足", col)
    f0 = max(abs(e[0]), 1e-300)
    tol = th["V5.energy_increase_rel"] * f0
    inc = [(e[i + 1] - e[i], i) for i in range(len(e) - 1) if e[i + 1] - e[i] > tol]
    mx = max(inc)[0] if inc else 0.0
    ev = f"F: {e[0]:.6g}->{e[-1]:.6g}, 増加={len(inc)}/{len(e) - 1}点, 最大増分/|F0|={mx / f0:.2g}（{th.fmt('V5.energy_increase_rel')}）"
    return (not inc), ev, (None if not inc else sc.Failure(
        "numerical", "instability", "F が増加（要確認: Δt 過大・離散化・AMR 投影・ノイズ/外部仕事の有無）", f"{col}: 最初の増加は {inc[0][1] + 1} 点目"))


def check_mass(cols, col, th):
    c = cols.get(col)
    if c is None:
        return None, f"組成列 '{col}' なし（列: {list(cols)}）", None
    if len(c) < 2 or any(x != x for x in c):
        return False, "総組成に nan または点数不足", sc.Failure("numerical", "nan", "総組成列に nan/点数不足", col)
    dm = max(abs(x - c[0]) for x in c) / (abs(c[0]) if c[0] else 1.0)
    ok = dm < th["V5.mass_rel"]
    return ok, f"総組成: max|c-c0|/|c0|={dm:.2g}（{th.fmt('V5.mass_rel')}）", (None if ok else sc.Failure(
        "physical", "conservation", "総組成が保存しない（境界条件・非保存形・非線形許容を確認）", f"{col}: {dm:.2g}"))
