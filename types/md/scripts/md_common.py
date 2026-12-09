"""MD スクリプト共通（標準ライブラリのみ・simcheck/simwb に依存しない）。

CSV 列の読み込み・統計的非効率・blockavg・concat・PBS 分類・閾値・YAML 出力は core（simwb.py / simcheck.py）を使う。
ここには MD（LAMMPS/GROMACS）固有のログ解析と小さな数値ヘルパーだけを置く。
LAMMPS のログ解析（parse_lammps_thermo, lammps_scan）は DEM など LAMMPS を使う他種別でも再利用できる
（引数はパスか文字列のみ。閾値判定・failure 分類は呼び出し側で行う）。
"""
import math
import re
import statistics
from collections import Counter

KB = {"eV": 8.617333262e-5, "kcal/mol": 1.987204259e-3, "kJ/mol": 8.314462618e-3}  # エネルギー/K
TO_MEV = {"eV": 1000.0, "kcal/mol": 43.3641, "kJ/mol": 10.3643}  # 1 単位 = x meV（モル当たり）

LMP_ERR = re.compile(r"^\s*ERROR\b|Lost atoms|Out of range atoms|Bond atoms .* missing|Neighbor list overflow")
NAN = re.compile(r"(^|\s)[-+]?(nan|inf)(\s|$)", re.I)


def _isfloat(s):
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
            if t[0] == "Step" and not any(_isfloat(x) for x in t):
                cur = {"header": t, "rows": []}
                secs.append(cur)
            elif line.startswith("Loop time of"):
                cur = None
            elif cur is not None and len(t) == len(cur["header"]) and all(_isfloat(x) for x in t):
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


def parse_xvg(path):
    """GROMACS .xvg → (names, rows)。凡例 (@ sN legend) を列名にする。"""
    xlabel, legends, rows = None, {}, []
    with open(path, errors="replace") as f:
        for line in f:
            s = line.strip()
            if not s or s.startswith("#"):
                continue
            if s.startswith("@"):
                m = re.match(r'@\s+xaxis\s+label\s+"(.*)"', s)
                if m:
                    xlabel = m.group(1)
                m = re.match(r'@\s+s(\d+)\s+legend\s+"(.*)"', s)
                if m:
                    legends[int(m.group(1))] = m.group(2)
                continue
            t = s.split()
            if all(_isfloat(x) for x in t):
                rows.append([float(x) for x in t])
    ncol = len(rows[0]) if rows else 0
    names = [xlabel or "x"] + [legends.get(i, f"c{i + 1}") for i in range(ncol - 1)]
    return names[:ncol], rows


def write_csv(out, names, rows):
    out.write(",".join(names) + "\n")
    for r in rows:
        out.write(",".join(f"{x:.12g}" for x in r) + "\n")


def col_index(names, key):
    """列指定（数字 or 列名。列名は完全一致 → 大小無視の部分一致）。特定できなければ ValueError。"""
    if key.lstrip("-").isdigit():
        return int(key)
    for i, n in enumerate(names):
        if n == key:
            return i
    hits = [i for i, n in enumerate(names) if key.lower() in n.lower()]
    if len(hits) == 1:
        return hits[0]
    raise ValueError(f"列 '{key}' を特定できません（候補: {names}）")


def linfit(x, y):
    """OLS: (slope, intercept, se_slope, r2, residuals)。残差の自己相関は含まない（naive）。"""
    n = len(x)
    mx, my = statistics.fmean(x), statistics.fmean(y)
    sxx = sum((a - mx) ** 2 for a in x)
    sxy = sum((a - mx) * (b - my) for a, b in zip(x, y))
    slope = sxy / sxx
    icpt = my - slope * mx
    res = [b - (icpt + slope * a) for a, b in zip(x, y)]
    sse = sum(r * r for r in res)
    syy = sum((b - my) ** 2 for b in y)
    se = math.sqrt(sse / (n - 2) / sxx) if n > 2 else float("nan")
    r2 = 1 - sse / syy if syy > 0 else 1.0
    return slope, icpt, se, r2, res
