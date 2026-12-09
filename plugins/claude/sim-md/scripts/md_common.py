"""MD スクリプト共通（標準ライブラリのみ・simcheck/simwb に依存しない）。

CSV 列の読み込み・統計的非効率・blockavg・concat・PBS 分類・閾値・YAML 出力は core（simwb.py / simcheck.py）を使う。
ここには MD（LAMMPS/GROMACS）固有のログ解析と小さな数値ヘルパーだけを置く。
LAMMPS のログ解析（parse_lammps_thermo, lammps_scan）は lib/lammps の simlammps.py（dem と共用）。
"""
import math
import os
import re
import statistics
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

KB = {"eV": 8.617333262e-5, "kcal/mol": 1.987204259e-3, "kJ/mol": 8.314462618e-3}  # エネルギー/K
TO_MEV = {"eV": 1000.0, "kcal/mol": 43.3641, "kJ/mol": 10.3643}  # 1 単位 = x meV（モル当たり）

from simlammps import NAN, parse_lammps_thermo, lammps_scan, isfloat as _isfloat  # noqa: E402,F401  LAMMPS ログ解析は lib/lammps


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
