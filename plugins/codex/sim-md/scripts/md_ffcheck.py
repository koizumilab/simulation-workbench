#!/usr/bin/env python3
"""LAMMPS の入力（in.lmp と data）が力場の定義を過不足なく覆っているかを静的に点検する（実行前・input dry-check）。

  uv run python scripts/md_ffcheck.py in.lmp [--data data.lmp] [--threshold KEY=VALUE]

点検項目（`include` は再帰、`read_data` は in から取得。パスは in.lmp のあるディレクトリ基準）:
- pair_coeff が全原子タイプ対を覆うか（lj/* 等は混合則で補えるので対角のみ必須、hybrid は判定しない = unknown）
- bond/angle/dihedral/improper: data で使われる型・宣言数に対し style と coeff が揃うか
- 多元素ポテンシャル（`pair_coeff * * file El...`）: eam/alloy・eam/fs は setfl ヘッダの元素リストと質量（data の Masses との相対差）、
  tersoff・sw は全元素の 3 体組合せ（順序付き）、reaxff は ffield の元素リストを検査
- data の Masses コメント（`# Fe` 等）が元素記号なら pair_coeff の元素対応と照合
input ゲートのガードレール用（V レベルの判定ではない）。stdout に根拠、終了コード 0=pass / 1=fail / 2=判定不能・入力不正。
閾値: V5.mass_match_rel_tol（references/type/thresholds.json）。個別ルールは md_guard.py。
"""
import argparse
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import simcheck as sc  # noqa: E402

COEFF_SECTIONS = {"Pair Coeffs": "pair", "PairIJ Coeffs": "pairij", "Bond Coeffs": "bond", "Angle Coeffs": "angle",
                  "Dihedral Coeffs": "dihedral", "Improper Coeffs": "improper"}
CHARGE_COL = {"full": 3, "charge": 2, "dipole": 2}   # Atoms 行の電荷の列（0 始まり）
USE_SECTIONS = {"Bonds": "bond", "Angles": "angle", "Dihedrals": "dihedral", "Impropers": "improper"}
HEADER_TYPES = {"atom types": "atom", "bond types": "bond", "angle types": "angle", "dihedral types": "dihedral",
                "improper types": "improper"}
MIXING_PREFIX = ("lj/", "lj96/", "mie/")
ELEMENT = re.compile(r"^[A-Z][a-z]?$")
TUPLE_SIZE = {"tersoff": 17, "sw": 14}   # 1 エントリのトークン数（3 元素 + パラメータ）


class Model:
    def __init__(self):
        self.ntypes = {k: 0 for k in ("atom", "bond", "angle", "dihedral", "improper")}
        self.masses, self.mass_comment = {}, {}
        self.styles = {k: [] for k in ("pair", "bond", "angle", "dihedral", "improper")}
        self.pair_cmds = []            # pair_coeff の引数リスト
        self.coeff = {k: [] for k in ("bond", "angle", "dihedral", "improper")}   # 定義された型の範囲トークン
        self.pair_pairs = set()
        self.used = {k: set() for k in ("bond", "angle", "dihedral", "improper")}
        self.missing_files = []
        self.notes = []
        self.base = "."
        self.atom_style, self.units, self.vars, self.timestep = None, None, {}, None
        self.constraints, self.berendsen = [], []
        self.net_charge, self.charge_atoms = None, 0


def rng(tok, n):
    """LAMMPS の型範囲（`*`, `a*b`, `*b`, `a*`, `a`）→ range。解釈できなければ None。"""
    if re.fullmatch(r"\d+", tok):
        return range(int(tok), int(tok) + 1)
    m = re.fullmatch(r"(\d*)\*(\d*)", tok)
    if not m:
        return None
    return range(int(m.group(1) or 1), int(m.group(2) or n) + 1)


def logical_lines(path):
    """コメント除去・`&` 継続連結済みの行リスト。"""
    out, buf = [], ""
    with open(path, errors="replace") as f:
        for raw in f:
            s = raw.split("#", 1)[0].rstrip()
            if s.endswith("&"):
                buf += s[:-1] + " "
                continue
            s = (buf + s).strip()
            buf = ""
            if s:
                out.append(s)
    return out


def find(base, name, m):
    p = name if os.path.isabs(name) else os.path.join(base, name)
    if "$" in name:
        m.notes.append(f"{name} は変数を含むため追跡しない")
        return None
    if not os.path.isfile(p):
        m.missing_files.append(name)
        return None
    return p


def read_input(path, m, seen=None, data_override=None):
    seen = seen or set()
    if path in seen:
        return None
    seen.add(path)
    base, data = os.path.dirname(path), None
    for line in logical_lines(path):
        t = line.split()
        c, a = t[0], t[1:]
        if c == "include" and a:
            p = find(base, a[0], m)
            if p:
                data = read_input(p, m, seen) or data
        elif c == "atom_style" and a:
            m.atom_style = a[0]
        elif c == "units" and a:
            m.units = a[0]
        elif c == "variable" and len(a) >= 3 and a[1] in ("index", "equal", "string"):
            m.vars.setdefault(a[0], a[2])
        elif c == "timestep" and a:
            m.timestep = a[0]
        elif c == "fix" and len(a) >= 3:
            if a[2].startswith(("shake", "rattle")):
                m.constraints.append(a[2])
            if "berendsen" in a[2]:
                m.berendsen.append(f"{os.path.basename(path)}: fix {a[0]} {a[2]}")
        elif c == "read_data" and a:
            data = find(base, a[0], m) or data
        elif c in ("pair_style", "bond_style", "angle_style", "dihedral_style", "improper_style") and a:
            m.styles[c.split("_")[0]] = a if c == "pair_style" else a[:1] if a[0] != "hybrid" else a
        elif c == "pair_coeff" and len(a) >= 2:
            m.pair_cmds.append(a)
        elif c in ("bond_coeff", "angle_coeff", "dihedral_coeff", "improper_coeff") and a:
            m.coeff[c.split("_")[0]].append(a[0])
        elif c == "mass" and len(a) >= 2:
            r = rng(a[0], m.ntypes["atom"] or 10**6)
            try:
                for i in (r if r and m.ntypes["atom"] else [int(a[0])] if a[0].isdigit() else []):
                    m.masses[i] = float(a[1])
            except ValueError:
                pass
    return data


def read_data(path, m):
    section = None
    with open(path, errors="replace") as f:
        next(f, None)
        for raw in f:
            s = raw.split("#", 1)[0].strip()
            cm = raw.split("#", 1)[1].strip() if "#" in raw else ""
            if not s:
                continue
            h = re.fullmatch(r"(\d+)\s+(.+?)", s)
            if h and h.group(2) in HEADER_TYPES and section is None:
                m.ntypes[HEADER_TYPES[h.group(2)]] = int(h.group(1))
                continue
            if re.fullmatch(r"[A-Za-z][A-Za-z ]*", s):
                section = s if (s in COEFF_SECTIONS or s in USE_SECTIONS or s in ("Masses", "Atoms")) else "other"
                continue
            if section is None:
                continue
            t = s.split()
            if section == "Masses" and len(t) >= 2:
                m.masses[int(t[0])] = float(t[1])
                if cm:
                    m.mass_comment[int(t[0])] = cm.split()[0]
            elif section in COEFF_SECTIONS:
                kind = COEFF_SECTIONS[section]
                if kind == "pair":
                    m.pair_pairs.add((int(t[0]), int(t[0])))
                elif kind == "pairij":
                    i, j = sorted((int(t[0]), int(t[1])))
                    m.pair_pairs.add((i, j))
                else:
                    m.coeff[kind].append(t[0])
            elif section == "Atoms" and CHARGE_COL.get(m.atom_style) is not None:
                try:
                    m.net_charge = (m.net_charge or 0.0) + float(t[CHARGE_COL[m.atom_style]])
                    m.charge_atoms += 1
                except (ValueError, IndexError):
                    pass
            elif section in USE_SECTIONS and len(t) >= 2 and t[1].isdigit():
                m.used[USE_SECTIONS[section]].add(int(t[1]))


class Report:
    def __init__(self):
        self.ok, self.fails, self.unk = [], [], []

    def fail(self, cat, sub, detail, ev):
        self.fails.append(sc.Failure(cat, sub, detail, ev))

    def rank_failure(self):
        order = sorted(self.fails, key=lambda f: (list(sc.FAILURE_CATEGORIES).index(f.category),
                                                  (sc.FAILURE_CATEGORIES[f.category] or ("",)).index(f.subcategory)
                                                  if f.subcategory in sc.FAILURE_CATEGORIES[f.category] else 0))
        return order[0] if order else None


def check_pairs(m, r):
    n = m.ntypes["atom"]
    styles = m.styles["pair"]
    if not styles:
        r.unk.append("pair_style が見つからない")
        return
    for a in m.pair_cmds:
        i, j = rng(a[0], n), rng(a[1], n)
        if i and j:
            for x in i:
                for y in j:
                    if x <= y:
                        m.pair_pairs.add((x, y))
    if not n:
        r.unk.append("data の atom types が読めない（--data か read_data を確認）")
        return
    hybrid = styles[0].startswith("hybrid")
    mixing = (not hybrid) and styles[0].startswith(MIXING_PREFIX)
    need = [(i, j) for i in range(1, n + 1) for j in range(i, n + 1)]
    miss = [p for p in need if p not in m.pair_pairs]
    if not miss:
        r.ok.append(f"pair: {n} タイプの全対 {len(need)} を定義")
        return
    diag = [p for p in miss if p[0] == p[1]]
    short = ", ".join(f"{i}-{j}" for i, j in miss[:6]) + (" …" if len(miss) > 6 else "")
    if hybrid:
        r.unk.append(f"hybrid の pair 定義は未判定（未記載の対: {short}。サブスタイルの mix/overlay を確認）")
    elif diag or not mixing:
        r.fail("input", "parameter", f"pair_coeff が未定義のタイプ対あり（{styles[0]} は混合で補えない）" if not mixing
               else "対角（同種）の pair_coeff が未定義", f"pair_style {styles[0]}; 未定義 {len(miss)} 対: {short}")
    else:
        r.ok.append(f"pair: 対角は定義済み、異種 {len(miss)} 対は混合則に依存（pair_modify mix を確認）")


def check_topology(m, r):
    for kind in ("bond", "angle", "dihedral", "improper"):
        n, used = m.ntypes[kind], m.used[kind]
        if not n and not used:
            continue
        style = m.styles[kind]
        if not style or style[0] == "none":
            r.fail("input", "parameter", f"{kind} 型が {n} 個あるが {kind}_style が未指定", f"{kind} types={n}")
            continue
        defined = set()
        for tok in m.coeff[kind]:
            g = rng(tok, n)
            if g:
                defined.update(g)
        if style[0] == "hybrid":
            r.unk.append(f"{kind}_style hybrid の coeff 対応は未判定")
            continue
        missing = sorted(set(range(1, n + 1)) - defined)
        over = sorted(x for x in used if x > n or x < 1)
        undef = sorted(x for x in used if x not in defined)
        if missing:
            r.fail("input", "parameter", f"{kind}_coeff が未定義の型あり", f"{kind} types 未定義: {missing[:8]}")
        elif over or undef:
            r.fail("input", "parameter", f"data の {kind} 型が宣言数・coeff と不整合", f"範囲外 {over[:5]} 未定義 {undef[:5]}")
        else:
            r.ok.append(f"{kind}: {n} 型すべて coeff あり")


def setfl_info(path, fs):
    """eam/alloy|fs ファイル → (元素リスト, {元素: 質量})。解釈できなければ ValueError。"""
    with open(path, errors="replace") as f:
        lines = f.read().splitlines()
    h = lines[3].split()
    ne = int(h[0])
    elems = h[1:1 + ne]
    nrho, nr = int(lines[4].split()[0]), int(lines[4].split()[2])
    tok = " ".join(lines[5:]).split()
    idx, mass = 0, {}
    for e in elems:
        mass[e] = float(tok[idx + 1])
        idx += 4 + nrho + nr * (ne if fs else 1) + (0 if not fs else 0)
    if len(elems) != ne:
        raise ValueError("元素数とリストが不一致")
    return elems, mass


def check_multi(m, r, th):
    base, n = m.base, m.ntypes["atom"]
    key = "V5.mass_match_rel_tol"
    for a in m.pair_cmds:
        if a[:2] != ["*", "*"] or len(a) < 3:
            continue
        style = m.styles["pair"][0] if m.styles["pair"] else ""
        sub = style.split("/")[-1] if style.startswith("hybrid") else None
        if style.startswith("hybrid"):
            r.unk.append("hybrid 内の多元素ポテンシャルは未判定")
            continue
        fn, elems = a[2], a[3:]
        path = find(base, fn, m)
        if style in ("eam/alloy", "eam/fs", "tersoff", "sw", "reaxff", "reax/c") and not path:
            continue
        if style in ("eam/alloy", "eam/fs"):
            try:
                have, fmass = setfl_info(path, style == "eam/fs")
            except (ValueError, IndexError):
                r.unk.append(f"{fn}: setfl ヘッダを解釈できない")
                continue
            nf = len(r.fails)
            check_map(m, r, fn, elems, have, n)
            for t, e in enumerate(elems, 1):
                if e in fmass and t in m.masses:
                    d = abs(m.masses[t] - fmass[e]) / fmass[e]
                    if d > th[key]:
                        r.fail("input", "parameter", "data の質量と setfl の質量が不一致（元素対応の取り違えの疑い）",
                               f"type {t} ({e}): data {m.masses[t]:g} vs {fn} {fmass[e]:g}（相対差 {d:.2g} > {th.fmt(key)}）")
            if len(r.fails) == nf:
                r.ok.append(f"{fn}: 元素 {elems} と質量が整合 ({th.fmt(key)})")
        elif style in TUPLE_SIZE:
            toks = []
            with open(path, errors="replace") as f:
                for line in f:
                    toks += line.split("#", 1)[0].split()
            size = TUPLE_SIZE[style]
            ents = {tuple(toks[i:i + 3]) for i in range(0, len(toks) - size + 1, size)}
            used = [e for e in elems if e != "NULL"]
            miss = [(x, y, z) for x in used for y in used for z in used if (x, y, z) not in ents]
            have = sorted({e for t in ents for e in t})
            check_map(m, r, fn, elems, have, n)
            if toks and len(toks) % size:
                r.unk.append(f"{fn}: トークン数が {size} の倍数でない（形式を確認）")
            elif miss:
                r.fail("input", "parameter", f"{style} の 3 体パラメータが未定義の元素組あり",
                       f"{fn}: 未定義 {len(miss)} 組: {', '.join('-'.join(x) for x in miss[:4])}")
            else:
                r.ok.append(f"{fn}: 元素 {sorted(set(used))} の全 3 体組 {len(used) ** 3 if len(set(used)) == len(used) else len(set(used)) ** 3} を定義")
        elif style in ("reaxff", "reax/c"):
            with open(path, errors="replace") as f:
                lines = f.read().splitlines()
            have = None
            for i, l in enumerate(lines):
                mm = re.match(r"\s*(\d+)\s+!\s*Nr of atoms", l, re.I)
                if mm:
                    have = [lines[i + 4 + 4 * k].split()[0] for k in range(int(mm.group(1)))
                            if i + 4 + 4 * k < len(lines)]
                    break
            if have is None:
                r.unk.append(f"{fn}: ffield の原子節を解釈できない")
            else:
                check_map(m, r, fn, elems, have, n)
        else:
            r.unk.append(f"pair_style {style or '?'} の元素定義は未判定")


def check_map(m, r, fn, elems, have, n):
    miss = sorted({e for e in elems if e != "NULL" and e not in have})
    if miss:
        r.fail("input", "parameter", "pair_coeff の元素がポテンシャルファイルに無い", f"{fn} の元素 {have} に {miss} がない")
    if n and len(elems) != n:
        r.fail("input", "parameter", "pair_coeff の元素数が原子タイプ数と不一致", f"元素 {len(elems)} 個 vs atom types {n}")
    for t, e in enumerate(elems, 1):
        c = m.mass_comment.get(t)
        if c and ELEMENT.match(c) and e != "NULL" and c != e and c in have:
            r.fail("input", "parameter", "data の Masses コメントの元素と pair_coeff の対応が不一致",
                   f"type {t}: data コメント {c} vs pair_coeff {e}")


def build(paths, data_arg=None):
    """入力ファイル群（include は再帰）と data から Model を作る。"""
    m = Model()
    m.base = os.path.dirname(os.path.abspath(paths[0]))
    data = None
    for p in paths:
        data = read_input(os.path.abspath(p), m) or data
    data = data_arg or data
    if data:
        read_data(data, m)
    return m


def report_exit(r):
    """ガード規約: 0=pass, 1=fail, 2=判定不能。stdout に根拠（fail 時は分類の目安 category/subcategory も）。"""
    if r.fails:
        for f in r.fails:
            print(f"fail [{f.category}/{f.subcategory}]: {f.detail}: {f.evidence}")
        return sc.EXIT_FAIL
    if r.unk or not r.ok:
        print("判定不能: " + "; ".join(r.unk or ["点検対象なし"]) + (" | OK: " + "; ".join(r.ok) if r.ok else ""))
        return sc.EXIT_BAD_INPUT
    print("pass: " + "; ".join(r.ok))
    return sc.EXIT_PASS


def analyze(m, th, which=("pair", "topology", "multi")):
    """選んだ点検を実行して Report を返す。"""
    r = Report()
    if "pair" in which:
        check_pairs(m, r)
    if "topology" in which:
        check_topology(m, r)
    if "multi" in which:
        check_multi(m, r, th)
    for fn in m.missing_files:
        r.fail("input", "missing_file", "参照ファイルが見つからない", f"{fn}（基準 {m.base}）")
    r.unk += m.notes
    return r


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("input")
    ap.add_argument("--data", help="data ファイル（in の read_data を上書き）")
    sc.add_threshold_args(ap)
    o = ap.parse_args()
    if not os.path.isfile(o.input):
        sc.bad_input(f"入力ファイルがない: {o.input}")
    if o.data and not os.path.isfile(o.data):
        sc.bad_input(f"data ファイルがない: {o.data}")
    th = sc.load_thresholds(sc.locate(__file__, "thresholds.json"), None, o.threshold)
    m = build([o.input], o.data)
    r = analyze(m, th)
    sys.exit(report_exit(r))


if __name__ == "__main__":
    main()
