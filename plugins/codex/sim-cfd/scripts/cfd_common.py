"""cfd_*.py 共通の小さな関数（時系列表の読み込み・数値変換・ログ走査）。標準ライブラリのみ。
CSV の連結・ブロック平均・GCI は core の simwb.py（concat/blockavg/gci）を使い、ここでは再実装しない。
OpenFOAM postProcessing の `(Fx Fy Fz)`・`N/A`・`# Time ...` ヘッダと Fluent report-file の `"..."` ヘッダを読むため、simwb.read_table とは別。
"""
import math
import os
import re
import shlex
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import simcheck as sc  # noqa: E402


def _num(tok):
    if tok in ("N/A", "nan", "NaN"):
        return None
    return float(tok)


def _clean_header(tokens):
    out = []
    for t in tokens:
        t = t.lstrip("(")
        if t.endswith(")") and "(" not in t:
            t = t.rstrip(")")
        if t:
            out.append(t)
    return out


def read_table(path):
    """-> (names, rows)。rows は float|None のリスト。"""
    names, rows = None, []
    with open(path, errors="replace") as f:
        for line in f:
            s = line.strip()
            if not s:
                continue
            if s.startswith("#"):
                toks = _clean_header(s.lstrip("#").split())
                if len(toks) >= 2 and toks[0].lower() in ("time", "t", "iter", "iteration"):
                    names = toks
                continue
            if s.startswith('"'):
                try:
                    toks = shlex.split(s)
                except ValueError:
                    continue
                if len(toks) >= 2:
                    names = toks
                continue
            toks = re.split(r"[,\s]+", s.replace("(", " ").replace(")", " ").strip())
            try:
                rows.append([_num(t) for t in toks])
            except ValueError:
                continue
    if rows:
        n = max(set(map(len, rows)), key=lambda k: sum(len(r) == k for r in rows))
        rows = [r for r in rows if len(r) == n]
        if names is None or len(names) != n:
            names = ["time"] + [f"c{i}" for i in range(1, n)]
    return names or [], rows


def col_index(names, spec):
    if spec.isdigit():
        return int(spec)
    if spec in names:
        return names.index(spec)
    sc.bad_input(f"列 {spec!r} がありません。列: {names}")


def series(path, col, tmin=None, tmax=None):
    """(t, x) のリスト。N/A と範囲外を除く。"""
    names, rows = read_table(path)
    j = col_index(names, str(col))
    t, x = [], []
    for r in rows:
        if r[0] is None or r[j] is None:
            continue
        if tmin is not None and r[0] < tmin:
            continue
        if tmax is not None and r[0] > tmax:
            continue
        t.append(r[0])
        x.append(r[j])
    return t, x


def fnum(s):
    try:
        return float(s)
    except ValueError:
        return None


def tail_mean(x, frac):
    n = max(1, int(round(len(x) * frac)))
    return sum(x[-n:]) / n


def decline(vals):
    """初期 5 点の最大値 / 最終値 の常用対数。(桁数, 初期, 最終)。"""
    vals = [v for v in vals if v is not None and v > 0]
    if len(vals) < 2:
        return None, None, None
    first, last = max(vals[:5]), vals[-1]
    return math.log10(first / last), first, last


def scan_fatal(lines, pats):
    """最初に一致した (行インデックス, 行)。無ければ None。"""
    rxs = [re.compile(p) for p in pats]
    for i, ln in enumerate(lines):
        if any(r.search(ln) for r in rxs):
            return i, ln.strip()[:120]
    return None


def classify_fatal(lines, i, rules):
    """fatal 行から後続 10 行の文脈に対し rules[(regex, category, subcategory, 説明)] の最初の一致。"""
    ctx = "\n".join(lines[i:i + 10])
    for rx, cat, sub, why in rules:
        if re.search(rx, ctx, re.M):
            return cat, sub, why
    return "unknown", "", "致命エラー（分類不能）"


def flat_value(path, key):
    """YAML 内の `key: 値` を（階層を無視して）最初に見つけた値の文字列で返す。PyYAML 不要の簡易読み。無ければ None。"""
    try:
        with open(path, errors="replace") as f:
            for line in f:
                m = re.match(r"^\s*(?:-\s+)?" + re.escape(key) + r":\s*(.*?)\s*(?:#.*)?$", line)
                if m and m.group(1) not in ("", "null", "~", '""', "''"):
                    return m.group(1).strip("\"'")
    except OSError:
        pass
    return None


def flat_number(path, key):
    v = flat_value(path, key)
    try:
        return float(v) if v is not None else None
    except ValueError:
        return None
