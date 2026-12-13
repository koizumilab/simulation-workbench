#!/usr/bin/env python3
"""guardrails.json の script ルールの判定器（1 サブコマンド = 1 ルール）。

使い方: uv run python scripts/dft_guard.py <subcmd> <job_dir|exp_dir|run_dir> [--threshold KEY=VALUE]
終了コード: 0=pass, 1=fail, 2=入力不正/判定不能（unknown）。stdout に根拠（1 行以上）。
job_dir/run_dir は入力ファイルのあるディレクトリ、または runs/<最大番号> を自動探索。
サブコマンド:
  pp-encut        ENCUT/ecutwfc/ecutrho が PP 推奨以上（dft_potcheck の encut）
  pp-order        POSCAR と POTCAR（QE: ラベルと UPF element）の元素順一致
  pp-functional   PP の生成汎関数の混在なし
  magnetic-ispin  磁性元素を含むのに ISPIN=1（QE: nspin≠2）
  soc-record      [exp] 重元素を含むのに SOC の要否が記録されていない（system.spin.soc=true か README/metadata に SOC の記述）
  hard-encut      硬い元素（elements.json hard）を含むのに ENCUT が下限未満（POTCAR が無い段階の目安。ある場合は pp-encut）
  semicore        半内殻入り PP が推奨される元素（elements.json）に半内殻なしの POTCAR（VASP のみ）
  hydrogen-zpe    [exp] 水素を含むのに ZPE の要否が README/metadata に記録されていない
  smearing        緩和計算で四面体法（ISMEAR=-5 / occupations=tetrahedra*）を使っていない
  adopted-match   depends_on の収束 exp の採用値（conclusion.adopted）と ENCUT/ecut/kspacing/kmesh が一致
  hubbard-record  [exp] +U 候補元素を含む酸化物/フッ化物で system.hubbard_u の記録（値と出典、または none）がある
  electron-count  [run] 電子数 = Σ ZVAL(UPF z_valence) x 原子数 - 電荷（荷電系は INCAR NELECT / QE tot_charge で明示）
  symmetry        [run] 空間群が POSCAR→CONTCAR で保持（spglib が import できる場合のみ。無ければ unknown）
  magmom          [run] 総磁気モーメントが期待（metadata system.spin.total_magmom、非磁性なら 0）と整合
  phonon          [exp] analysis/phonon_freqs.csv（列 freq_THz）に虚振動（< -V5.phonon_imag_tol）が無い
  born            [exp] analysis/elastic.csv（列 c11..c66, GPa。c11,c12,c44 のみなら立方晶として展開）の剛性行列が正定値（Born 安定性）
  eos             [exp] analysis/eos.csv（列 volume_A3, energy_eV[, natoms]）の Birch–Murnaghan フィット（極小が範囲内、B0>0、B0' 範囲、残差、範囲を変えた B0 の安定性）
  hubbard-mix     [exp] job 間で +U あり/なしが混在していない（エネルギー比較の混合補正）
"""
import argparse
import glob
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import simcheck as sc  # noqa: E402
import dft_common as C  # noqa: E402
import dft_potcheck as P  # noqa: E402


def load_sets():
    """elements.json → ({名前: set(元素)}, 生データ)。"""
    p = sc.locate(__file__, "elements.json")
    if not p:
        sc.bad_input("elements.json が見つからない")
    import json
    with open(p) as f:
        raw = {k: v for k, v in json.load(f).items() if not k.startswith("_")}
    return {k: set(v["elements"]) for k, v in raw.items()}, raw


def exp_meta(d):
    """(metadata.yaml の本文, formula の元素 set, README+metadata の本文)。exp が見つからなければ bad_input。"""
    exp = C.exp_of(d)
    meta = C.meta_text(os.path.join(exp, "metadata.yaml")) if exp else ""
    if not meta:
        sc.bad_input("metadata.yaml が見つからない: %s" % d)
    formula = C.meta_value(meta, "formula") or ""
    return meta, set(re.findall(r"[A-Z][a-z]?", formula)), meta + (C.read(os.path.join(exp, "README.md")) or ""), formula


def say(ok, msg):
    print(("pass: " if ok else "fail: ") + msg)
    return sc.EXIT_PASS if ok else sc.EXIT_FAIL


def resolve(d):
    if not os.path.isdir(d):
        sc.bad_input("ディレクトリがない: %s" % d)
    i = C.find_input_dir(d)
    if i is None:
        sc.bad_input("入力ファイル（INCAR/POTCAR/POSCAR/pw*.in）が見つからない: %s" % d)
    return i


def qe_nl(d):
    c = sorted(glob.glob(os.path.join(d, "pw*.in")))
    return C.parse_qe_input(C.read(c[0])) if c else None


def pp_rule(d, tags, th):
    i = resolve(d)
    bad, ev = [], []
    if os.path.isfile(os.path.join(i, "POTCAR")):
        P.check_vasp(i, th, bad, ev)
    elif glob.glob(os.path.join(i, "pw*.in")):
        P.check_qe(i, th, None, bad, ev)
    else:
        sc.bad_input("POTCAR も pw*.in も無い: %s" % i)
    if any(f.tag == "missing" for f in bad):
        print("unknown: " + "; ".join(f.detail for f in bad if f.tag == "missing"))
        return sc.EXIT_BAD_INPUT
    mine = [f for f in bad if f.tag in tags]
    return say(not mine, "; ".join("%s（%s）" % (f.detail, f.evidence) for f in mine) or "; ".join(ev[-2:]))


def magnetic_ispin(d, th):
    i = resolve(d)
    sets, _ = load_sets()
    mag = sorted(set(C.input_elements(i)) & sets["magnetic"])
    if not mag:
        return say(True, "磁性元素（elements.json magnetic）を含まない")
    nl = qe_nl(i)
    if nl is not None:
        spin = nl.get("nspin", "1")
        ok = spin == "2" or nl.get("noncolin", "").lower().startswith(".t")
        return say(ok, "%s を含む。QE nspin=%s" % ("/".join(mag), spin))
    inc = C.parse_incar(C.read(os.path.join(i, "INCAR")))
    spin = inc.get("ISPIN", "1").split()[0]
    return say(spin == "2" or inc.get("LNONCOLLINEAR", "").upper().startswith(".T"),
               "%s を含む。INCAR ISPIN=%s%s" % ("/".join(mag), spin, "" if "ISPIN" in inc else "（未指定=既定 1）"))


def soc_record(d, th):
    meta, els, text, formula = exp_meta(d)
    sets, _ = load_sets()
    heavy = sorted(els & sets["heavy_soc"])
    if not formula:
        print("unknown: system.structure.formula が未記入")
        return sc.EXIT_BAD_INPUT
    if not heavy:
        return say(True, "SOC を検討する重元素を含まない（formula=%s）" % formula)
    on = (C.meta_value(meta, "soc") or "").lower() == "true"
    noted = bool(re.search(r"SOC|スピン軌道", text))
    return say(on or noted, "%s を含む。SOC の要否の記録%s（system.spin.soc=true、または README/metadata に SOC の判断を書く）" % (
        "/".join(heavy), "あり" if on or noted else "なし"))


def hard_encut(d, th):
    i = resolve(d)
    sets, raw = load_sets()
    hard = sorted(set(C.input_elements(i)) & sets["hard"])
    if not hard:
        return say(True, "硬い元素（%s）を含まない" % "/".join(sorted(sets["hard"])))
    if os.path.isfile(os.path.join(i, "POTCAR")) or qe_nl(i) is not None:
        return say(True, "%s を含む。POTCAR/UPF があるので pp-encut で判定（n/a）" % "/".join(hard))
    inc = C.parse_incar(C.read(os.path.join(i, "INCAR")))
    if "ENCUT" not in inc:
        print("unknown: %s を含むが ENCUT 未指定で POTCAR も無い" % "/".join(hard))
        return sc.EXIT_BAD_INPUT
    mn, enc = raw["hard"]["min_encut_eV"], C.num(inc["ENCUT"].split()[0])
    return say(enc >= mn, "%s を含む。ENCUT=%g eV（下限の目安 %g eV。elements.json hard: VASP wiki の標準 PBE PP の ENMAX 400 eV）" % ("/".join(hard), enc, mn))


def semicore(d, th):
    i = resolve(d)
    sets, raw = load_sets()
    pots = P.parse_potcar(C.read(os.path.join(i, "POTCAR")) or "")
    if not pots:
        print("unknown: POTCAR が無い（VASP のみ対応。QE は PP を人が確認）")
        return sc.EXIT_BAD_INPUT
    suf = tuple(raw["semicore_recommended"]["suffixes"])
    need = [p["name"] for p in pots if p["element"] in sets["semicore_recommended"] and not any(x in p["name"] for x in suf)]
    return say(not need, ("半内殻入りが推奨される元素に標準 PP: " + ", ".join(need) + "（意図的なら理由を記録）") if need else "推奨元素の PP は半内殻入り、または該当元素なし")


def hydrogen_zpe(d, th):
    meta, els, text, formula = exp_meta(d)
    sets, _ = load_sets()
    if not formula:
        print("unknown: system.structure.formula が未記入")
        return sc.EXIT_BAD_INPUT
    if not els & sets["hydrogen"]:
        return say(True, "水素を含まない（formula=%s）" % formula)
    return say(bool(re.search(r"ZPE|零点", text)), "水素を含む。ZPE の要否の記録%s（README 判断ログか metadata に ZPE を書く）" % ("あり" if re.search(r"ZPE|零点", text) else "なし"))


def smearing(d, th):
    i = resolve(d)
    nl = qe_nl(i)
    if nl is not None:
        relax = nl.get("calculation", "scf") in ("relax", "vc-relax")
        tet = nl.get("occupations", "").startswith("tetrahedra")
        return say(not (relax and tet), "QE calculation=%s occupations=%s" % (nl.get("calculation", "scf"), nl.get("occupations", "-")))
    inc = C.parse_incar(C.read(os.path.join(i, "INCAR")))
    try:
        ism, nsw = int(float(inc.get("ISMEAR", "1").split()[0])), int(float(inc.get("NSW", "0").split()[0]))
    except ValueError:
        sc.bad_input("INCAR の ISMEAR/NSW を読めない")
    return say(not (ism == -5 and nsw > 0), "INCAR ISMEAR=%d NSW=%d（-5 は静的計算向け。緩和・力には MP/Gauss）" % (ism, nsw))


def kmesh_of(i):
    k = C.parse_kpoints_vasp(C.read(os.path.join(i, "KPOINTS")))
    return k or (qe_nl(i) or {}).get("_kmesh")


def adopted_match(d, th):
    i = resolve(d)
    exp = C.exp_of(i)
    meta = C.meta_text(os.path.join(exp, "metadata.yaml")) if exp else ""
    if not meta:
        sc.bad_input("metadata.yaml が見つからない: %s" % d)
    deps = C.meta_list(meta, "depends_on")
    if not deps:
        return say(True, "depends_on なし（n/a）")
    varied = {k.lower() for k in C.meta_block(meta, "vary")}
    nl = qe_nl(i)
    inc = C.parse_incar(C.read(os.path.join(i, "INCAR"))) if nl is None else {}
    mine = {"encut": inc.get("ENCUT"), "kspacing": inc.get("KSPACING")}
    if nl is not None:
        mine = {"ecutwfc": nl.get("ecutwfc"), "ecutrho": nl.get("ecutrho")}
    bad, ev = [], []
    for dep in deps:
        dm = C.meta_text(os.path.join(os.path.dirname(exp), dep, "metadata.yaml"))
        if not dm:
            sc.bad_input("依存 exp の metadata.yaml が見つからない: %s" % dep)
        ad = C.meta_block(dm, "adopted")
        if not ad:
            print("unknown: %s の conclusion.adopted（採用値）が未記録" % dep)
            return sc.EXIT_BAD_INPUT
        for k, v in ad.items():
            if k.lower() in varied:
                continue
            if k == "kmesh":
                a = tuple(int(x) for x in re.findall(r"\d+", v))
                m = kmesh_of(i)
                if m and a and tuple(m) != a:
                    bad.append("kmesh %s != 採用 %s（%s）" % (tuple(m), a, dep))
                elif m and a:
                    ev.append("kmesh=%s" % (a,))
                continue
            if mine.get(k) is None:
                continue
            try:
                a, b = float(v), C.num(str(mine[k]).split()[0])
            except ValueError:
                continue
            if abs(a - b) > th["V5.adopted_match_rel_tol"] * abs(a):
                bad.append("%s=%g != 採用 %g（%s）" % (k, b, a, dep))
            else:
                ev.append("%s=%g" % (k, b))
    return say(not bad, "; ".join(bad) or ("採用値と一致: " + ", ".join(ev) if ev else "比較対象の採用値なし（%s）" % th.fmt("V5.adopted_match_rel_tol")))


def hubbard_record(d, th):
    meta, els, text, formula = exp_meta(d)
    sets, raw = load_sets()
    if not formula:
        print("unknown: system.structure.formula が未記入")
        return sc.EXIT_BAD_INPUT
    hit = sorted(els & sets["hubbard_u_candidates"])
    if not hit or not els & set(raw["hubbard_u_candidates"]["anions"]):
        return say(True, "+U 候補元素と O/F の共存なし（formula=%s）" % formula)
    block = C.meta_block(meta, "hubbard_u")
    val = C.meta_value(meta, "hubbard_u")
    ok = bool(block) or (val not in (None, "", "{", "null", "~", "[]"))
    return say(ok, "%s を含む酸化物/フッ化物。system.hubbard_u %s（U 値と出典、または none と理由）" % ("/".join(hit), "記録あり" if ok else "が空/未記録"))


def u_state(i):
    nl = qe_nl(i)
    if nl is not None:
        t = C.read(sorted(glob.glob(os.path.join(i, "pw*.in")))[0]) or ""
        return bool(re.search(r"lda_plus_u\s*=\s*\.true\.|HUBBARD\s*[{(]|Hubbard_U", t, re.I))
    return C.parse_incar(C.read(os.path.join(i, "INCAR"))).get("LDAU", "").upper().startswith(".T")


def hubbard_mix(d, th):
    st = {}
    for jd in sorted(glob.glob(os.path.join(d, "jobs", "*"))):
        i = C.find_input_dir(jd)
        if i:
            st[os.path.basename(jd)] = u_state(i)
    if not st:
        sc.bad_input("入力を持つ job が無い: %s" % d)
    on = sorted(k for k, v in st.items() if v)
    off = sorted(k for k, v in st.items() if not v)
    return say(not (on and off), "+U あり: %s / なし: %s（混在するエネルギー比較は混合補正が必要。plan.md）" % (", ".join(on) or "-", ", ".join(off) or "-"))


def poscar_cell(text):
    """POSCAR/CONTCAR → (格子 3x3 [A], 分率座標, 種別番号)。VASP5 形式のみ。読めなければ None。"""
    ln = text.splitlines()
    try:
        sc_ = float(ln[1].split()[0])
        lat = [[float(x) * sc_ for x in ln[i].split()[:3]] for i in (2, 3, 4)]
        names, counts = ln[5].split(), [int(x) for x in ln[6].split()]
        k = 7
        if ln[k].strip().lower().startswith("s"):
            k += 1
        cart = ln[k].strip().lower().startswith(("c", "k"))
        n = sum(counts)
        pos = [[float(x) for x in ln[k + 1 + i].split()[:3]] for i in range(n)]
    except (IndexError, ValueError):
        return None
    if len(names) != len(counts):
        return None
    if cart:   # 直交座標 → 分率: 逆行列
        inv = inv3(lat)
        pos = [[sum(p[j] * inv[j][i] for j in range(3)) for i in range(3)] for p in pos]
    types = [i for i, c in enumerate(counts) for _ in range(c)]
    return lat, pos, types


def inv3(m):
    a, b, c = m[0]; d_, e, f = m[1]; g, h, i = m[2]
    det = a * (e * i - f * h) - b * (d_ * i - f * g) + c * (d_ * h - e * g)
    return [[(e * i - f * h) / det, (c * h - b * i) / det, (b * f - c * e) / det],
            [(f * g - d_ * i) / det, (a * i - c * g) / det, (c * d_ - a * f) / det],
            [(d_ * h - e * g) / det, (b * g - a * h) / det, (a * e - b * d_) / det]]


def unknown(msg):
    print("unknown: " + msg)
    return sc.EXIT_BAD_INPUT


def read_csv_cols(path):
    import csv
    try:
        with open(path, newline="") as f:
            return list(csv.DictReader(f))
    except OSError:
        return None


def electron_count(d, th):
    if not os.path.isdir(d):
        sc.bad_input("ディレクトリがない: %s" % d)
    tol = th["V5.electron_count_tol"]
    nl = qe_nl(d)
    if nl is None:
        out, pot, pos = (C.read(os.path.join(d, n)) for n in ("OUTCAR", "POTCAR", "POSCAR"))
        if not (out and pot and pos):
            return unknown("OUTCAR/POTCAR/POSCAR のいずれかが無い")
        m = re.search(r"NELECT\s*=\s*([\d.]+)", out)
        ln = pos.splitlines()
        try:
            counts = [int(x) for x in ln[6].split()]
        except (IndexError, ValueError):
            return unknown("POSCAR が VASP5 形式でない（元素数行を読めない）")
        zs = [p["zval"] for p in P.parse_potcar(pot)]
        if not m or len(zs) != len(counts) or None in zs:
            return unknown("NELECT または POTCAR の ZVAL を読めない")
        exp, act = sum(z * c for z, c in zip(zs, counts)), float(m.group(1))
        inc = C.parse_incar(C.read(os.path.join(d, "INCAR")))
        if "NELECT" in inc:
            return say(True, "INCAR NELECT=%s で荷電系を明示（NELECT=%g、中性の電子数 %g）。VASP wiki NELECT: 荷電系は一様背景電荷、点電荷補正の記録が必要・荷電スラブは補正不可" % (inc["NELECT"], act, exp))
        return say(abs(exp - act) <= tol, "OUTCAR NELECT=%g, Σ ZVAL x N=%g（中性。荷電系なら INCAR NELECT で明示）" % (act, exp))
    inp = sorted(glob.glob(os.path.join(d, "pw*.in")))[0]
    text = C.read(inp)
    out = C.find_qe_output(d)
    t = C.read(out) if out else None
    m = re.search(r"number of electrons\s*=\s*([\d.]+)", t or "")
    if not m:
        return unknown("pw 出力から number of electrons を読めない")
    pdir = nl.get("pseudo_dir", ".")
    pdir = pdir if os.path.isabs(pdir) else os.path.join(d, pdir)
    zv, labels = {}, []
    for lab, _, fn in C.parse_qe_species(text):
        h = P.parse_upf_header(C.read(os.path.join(pdir, fn)) or "")
        if not h or "z_valence" not in h:
            return unknown("UPF の z_valence を読めない: %s" % fn)
        zv[lab] = float(h["z_valence"])
        labels.append(lab)
    cnt = {l: 0 for l in labels}
    started = False
    for ln in text.splitlines():
        if started:
            tok = ln.split()
            if tok and tok[0] in cnt:
                cnt[tok[0]] += 1
            elif tok:
                break
        elif ln.strip().upper().startswith("ATOMIC_POSITIONS"):
            started = True
    exp = sum(zv[l] * cnt[l] for l in labels) - float(nl.get("tot_charge", 0))
    act = float(m.group(1))
    return say(abs(exp - act) <= tol, "pw 出力 number of electrons=%g, Σ z_valence x N - tot_charge=%g" % (act, exp))


def symmetry(d, th):
    try:
        import spglib  # 任意依存。標準ライブラリのみの原則の例外（無ければ unknown）
    except ImportError:
        return unknown("spglib が import できない（人が spglib/pymatgen で POSCAR と CONTCAR の空間群を比較する）")
    a, b = (poscar_cell(C.read(os.path.join(d, n)) or "") for n in ("POSCAR", "CONTCAR"))
    if not a or not b:
        return unknown("POSCAR/CONTCAR（VASP5 形式）を読めない")
    sp = th["V5.symprec"]
    g0, g1 = (spglib.get_spacegroup(c, symprec=sp) for c in (a, b))
    return say(g0 == g1, "空間群 POSCAR=%s CONTCAR=%s（%s）" % (g0, g1, th.fmt("V5.symprec")))


def magmom(d, th):
    run = d
    exp = C.exp_of(d)
    meta = C.meta_text(os.path.join(exp, "metadata.yaml")) if exp else ""
    r = C.parse_run(run)
    m = r.get("magmom_total")
    if m is None:
        return unknown("総磁気モーメントを出力から読めない（ISPIN=1/nspin=1 または未完了）")
    want = C.meta_value(meta, "total_magmom")
    if want not in (None, "", "null"):
        w, tol = float(want), th["V5.magmom_total_tol"]
        return say(abs(m - w) <= tol, "総磁気モーメント %.3f（期待 %g, %s）" % (m, w, th.fmt("V5.magmom_total_tol")))
    pol = (C.meta_value(meta, "polarized") or "").lower()
    if pol == "false":
        return say(abs(m) <= th["V5.magmom_nonmag_tol"], "非磁性期待（system.spin.polarized=false）で総磁気モーメント %.3f（%s）" % (m, th.fmt("V5.magmom_nonmag_tol")))
    return unknown("期待値が無い（system.spin.total_magmom を記録するか、非磁性なら polarized: false）")


def phonon(d, th):
    rows = read_csv_cols(os.path.join(d, "analysis", "phonon_freqs.csv"))
    if rows is None or not rows or "freq_THz" not in rows[0]:
        return unknown("analysis/phonon_freqs.csv（列 freq_THz）が無い")
    tol = th["V5.phonon_imag_tol"]
    neg = [float(r["freq_THz"]) for r in rows if r["freq_THz"] and float(r["freq_THz"]) < -tol]
    return say(not neg, "%d 個中 %d 個が虚振動（< -%g THz）。最小 %s THz" % (len(rows), len(neg), tol, "%.3f" % min(neg) if neg else "-"))


def cholesky_ok(m, pivot_min):
    n = len(m)
    L = [[0.0] * n for _ in range(n)]
    for i in range(n):
        for j in range(i + 1):
            v = m[i][j] - sum(L[i][k] * L[j][k] for k in range(j))
            if i == j:
                if v <= pivot_min:
                    return False
                L[i][i] = v ** 0.5
            else:
                L[i][j] = v / L[j][j]
    return True


def born(d, th):
    rows = read_csv_cols(os.path.join(d, "analysis", "elastic.csv"))
    if not rows:
        return unknown("analysis/elastic.csv（列 c11..c66, GPa）が無い")
    r = {k.lower(): v for k, v in rows[-1].items()}
    if not any(r.get(k) not in (None, "") for k in ("c22", "c33", "c55", "c66", "c13")) and all(r.get(k) for k in ("c11", "c12", "c44")):
        for k, v in (("c22", "c11"), ("c33", "c11"), ("c13", "c12"), ("c23", "c12"), ("c55", "c44"), ("c66", "c44")):   # 立方晶の省略形
            r[k] = r[v]
    m = [[0.0] * 6 for _ in range(6)]
    for i in range(6):
        for j in range(i, 6):
            v = r.get("c%d%d" % (i + 1, j + 1))
            if v not in (None, ""):
                m[i][j] = m[j][i] = float(v)
    if not any(m[i][i] for i in range(6)):
        return unknown("対角成分 c11.. が無い")
    pm = th["V5.born_pivot_min"]
    return say(cholesky_ok(m, pm), "剛性行列 C（Voigt 6x6, GPa）が%s（Born 安定性: 全固有値 > 0。%s）" % ("正定値", th.fmt("V5.born_pivot_min")) if cholesky_ok(m, pm)
               else "剛性行列 C が正定値でない（Born 不安定。立方晶なら C11>|C12|, C44>0, C11+2C12>0 を確認）")


def lsq_poly(xs, ys, nterm=4):
    """列 f_k(V)=V^(-2k/3)（k=0..nterm-1）への最小二乗係数。正規方程式を Gauss 消去で解く。"""
    A = [[sum(x ** (-2.0 * (i + j) / 3) for x in xs) for j in range(nterm)] for i in range(nterm)]
    b = [sum(y * x ** (-2.0 * i / 3) for x, y in zip(xs, ys)) for i in range(nterm)]
    for i in range(nterm):
        p = max(range(i, nterm), key=lambda r: abs(A[r][i]))
        A[i], A[p], b[i], b[p] = A[p], A[i], b[p], b[i]
        for r in range(i + 1, nterm):
            f = A[r][i] / A[i][i]
            A[r] = [a - f * c for a, c in zip(A[r], A[i])]
            b[r] -= f * b[i]
    c = [0.0] * nterm
    for i in reversed(range(nterm)):
        c[i] = (b[i] - sum(A[i][j] * c[j] for j in range(i + 1, nterm))) / A[i][i]
    return c


def eos_fit(vs, es):
    """3 次 Birch–Murnaghan（V^(-2/3) の 3 次多項式）。(V0, B0[GPa], B0', rms[eV]) か None（極小が範囲外）。"""
    c = lsq_poly(vs, es)
    p = [0.0, 2 / 3, 4 / 3, 2.0]
    def d(V, n):
        t = 0.0
        for k in range(1, 4):
            q = p[k]
            f = {1: -q * V ** (-q - 1), 2: q * (q + 1) * V ** (-q - 2), 3: -q * (q + 1) * (q + 2) * V ** (-q - 3)}[n]
            t += c[k] * f
        return t
    lo, hi = min(vs), max(vs)
    grid = [lo + (hi - lo) * i / 4000 for i in range(4001)]
    k = min(range(len(grid)), key=lambda i: abs(d(grid[i], 1)))
    if k in (0, len(grid) - 1) or d(grid[k - 1], 1) * d(grid[k + 1], 1) > 0:
        return None
    V0 = grid[k]
    e2, e3 = d(V0, 2), d(V0, 3)
    B0 = V0 * e2
    bp = -(e2 + V0 * e3) / e2
    rms = (sum((sum(c[i] * v ** (-p[i]) for i in range(4)) - e) ** 2 for v, e in zip(vs, es)) / len(vs)) ** 0.5
    return V0, B0 * 160.21766208, bp, rms


def eos(d, th):
    rows = read_csv_cols(os.path.join(d, "analysis", "eos.csv"))
    if not rows or "volume_A3" not in rows[0] or "energy_eV" not in rows[0]:
        return unknown("analysis/eos.csv（列 volume_A3, energy_eV）が無い")
    pts = sorted((float(r["volume_A3"]), float(r["energy_eV"])) for r in rows if r["volume_A3"] and r["energy_eV"])
    n = float(rows[0].get("natoms") or 1)
    if len(pts) < 7:
        return unknown("EOS 点が %d 点（範囲を変えた安定性確認に 7 点以上）" % len(pts))
    vs, es = [p[0] for p in pts], [p[1] for p in pts]
    full = eos_fit(vs, es)
    if full is None:
        return say(False, "E-V 曲線の極小がデータ範囲内にない（体積範囲を広げる）")
    V0, B0, bp, rms = full
    bad = []
    if B0 <= 0:
        bad.append("B0=%.1f GPa <= 0" % B0)
    if not th["V5.eos_bprime_min"] <= bp <= th["V5.eos_bprime_max"]:
        bad.append("B0'=%.2f が範囲外（%s, %s）" % (bp, th.fmt("V5.eos_bprime_min"), th.fmt("V5.eos_bprime_max")))
    if rms / n > th["V5.eos_rms_max"]:
        bad.append("フィット残差 rms=%.2g eV/atom > %s" % (rms / n, th.fmt("V5.eos_rms_max")))
    subs = [eos_fit(vs[1:], es[1:]), eos_fit(vs[:-1], es[:-1])]
    if any(x is None for x in subs):
        bad.append("端の点を除くと極小が範囲外（範囲が不足）")
    else:
        rel = max(abs(x[1] - B0) / abs(B0) for x in subs) if B0 else 1
        if rel > th["V5.eos_b0_stability_rel"]:
            bad.append("範囲を変えると B0 が %.0f%% 変わる（%s）" % (rel * 100, th.fmt("V5.eos_b0_stability_rel")))
    return say(not bad, "; ".join(bad) or "V0=%.3f A^3/atom, B0=%.1f GPa, B0'=%.2f, rms=%.2g eV/atom（%d 点）" % (V0 / n, B0, bp, rms / n, len(pts)))


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("subcmd", choices=["pp-encut", "pp-order", "pp-functional", "magnetic-ispin", "soc-record", "smearing",
                                       "adopted-match", "hubbard-record", "hubbard-mix", "hard-encut", "semicore", "hydrogen-zpe",
                                       "electron-count", "symmetry", "magmom", "phonon", "born", "eos"])
    ap.add_argument("dir")
    sc.add_threshold_args(ap)
    a = ap.parse_args()
    exp = C.exp_of(a.dir) if os.path.isdir(a.dir) else None
    th = sc.load_thresholds(sc.locate(__file__, "thresholds.json"), os.path.join(exp, "metadata.yaml") if exp else None, a.threshold)
    c = a.subcmd
    if c == "pp-encut":
        return pp_rule(a.dir, ("encut",), th)
    if c == "pp-order":
        return pp_rule(a.dir, ("order",), th)
    if c == "pp-functional":
        return pp_rule(a.dir, ("functional",), th)
    return {"magnetic-ispin": magnetic_ispin, "soc-record": soc_record, "smearing": smearing, "adopted-match": adopted_match,
            "hubbard-record": hubbard_record, "hubbard-mix": hubbard_mix, "hard-encut": hard_encut, "semicore": semicore,
            "hydrogen-zpe": hydrogen_zpe, "electron-count": electron_count, "symmetry": symmetry, "magmom": magmom,
            "phonon": phonon, "born": born, "eos": eos}[c](a.dir, th)


if __name__ == "__main__":
    sys.exit(main())
