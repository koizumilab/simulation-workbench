"""TDB（Thermo-Calc データベース）と MICRESS .dri の最小パーサ。標準ライブラリのみ。pf_guard.py が使う。

TDB: 文は '!' で終わり、'$' 始まりの行はコメント。ELEMENT / PHASE / CONSTITUENT / FUNCTION / PARAMETER を拾う。
.dri: **MICRESS のキーワードは未確認（要確認）**。パーサは差し替え可能で、既定は何も抽出しない。
  `--dri-patterns FILE.json` に {"elements": "<正規表現（グループ 1 = 空白区切りの元素名）>", "phases": "...", "interaction_pairs": "..."} を書く。
  実 .dri で確認したキーワードをここに入れる（check.md の MICRESS 節）。
"""
import re

NUM = r"[-+]?\d+\.?\d*(?:[Ee][-+]?\d+)?"


def read_tdb(path):
    with open(path, errors="replace") as f:
        text = "\n".join(l for l in f.read().splitlines() if not l.lstrip().startswith("$"))
    st = [s.strip() for s in text.split("!")]
    elements, phases, funcs, cons = set(), set(), [], {}
    for s in st:
        m = re.match(r"ELEMENT\s+(\S+)", s, re.I)
        if m:
            elements.add(m.group(1).upper())
            continue
        m = re.match(r"PHASE\s+(\S+)", s, re.I)
        if m:
            phases.add(m.group(1).upper())
            continue
        m = re.match(rf"CONSTITUENT\s+(\S+)\s*:(.*)", s, re.I | re.S)
        if m:
            cons[m.group(1).upper()] = [x.strip().upper() for x in m.group(2).split(":") if x.strip()]
            continue
        m = re.match(rf"FUNCTION\s+(\S+)\s+({NUM})\s+(.*)", s, re.I | re.S)
        if m:
            highs = [float(x) for x in re.findall(rf";\s*({NUM})\s+[YNyn]\b", m.group(3))]
            if highs:
                funcs.append((m.group(1), float(m.group(2)), max(highs)))
    line_compounds = sorted(p for p, subs in cons.items()
                            if len([x for x in subs if x != "VA"]) >= 2 and all("," not in x for x in subs))
    return {"elements": elements, "phases": phases, "functions": funcs, "line_compounds": line_compounds,
            "magnetic": bool(re.search(r"\b(TC|BMAGN)\s*\(", text, re.I))}


def function_range(tdb):
    """全 FUNCTION が有効な温度範囲 [max(下限), min(上限)]。無ければ None。"""
    f = tdb["functions"]
    return (max(x[1] for x in f), min(x[2] for x in f)) if f else None


def parse_dri(path, patterns):
    """patterns（dict）に従い .dri から {キー: set(大文字トークン)} を抽出。未設定のキーは含めない。"""
    out = {}
    with open(path, errors="replace") as f:
        lines = f.read().splitlines()
    for key in ("elements", "phases", "interaction_pairs"):
        rx = (patterns or {}).get(key)
        if not rx:
            continue
        r = re.compile(rx)
        toks = set()
        for l in lines:
            m = r.search(l)
            if m:
                toks.update(t.upper() for t in m.group(1).split())
        out[key] = toks
    return out
