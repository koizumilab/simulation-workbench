#!/usr/bin/env python3
"""擬ポテンシャル（PP）と入力の整合を判定し、job.yaml の verification（V5）に貼れる YAML を出力する。

使い方: uv run python scripts/dft_potcheck.py <入力ディレクトリ（runs/<n>）> [--threshold V5.encut_enmax_factor=1.3] [--pseudo-dir DIR]
VASP: POTCAR の TITEL/ENMAX/ZVAL と POSCAR の元素順の一致、ENCUT >= 係数 x max(ENMAX)、PP 生成汎関数（TITEL 先頭語）の混在。
QE:   ATOMIC_SPECIES の UPF（v2 ヘッダ）の element/functional/pseudo_type と推奨カットオフ、ecutwfc/ecutrho、汎関数の混在。
転移性（単体の格子定数・体積弾性率・Δ-gauge）と半内殻の選択は自動判定しない（check.md V6、人が確認）。
終了コード: 0=fail なし, 1=fail あり, 2=入力不正（VASP の POTCAR も QE の pw*.in も無い）
"""
import argparse
import glob
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import simcheck as sc  # noqa: E402
import dft_common as C  # noqa: E402

BAD = "input"


def fail(sub, detail, evidence, bad, tag=""):
    """tag: dft_guard.py がルール別に絞り込むための識別子（encut | order | functional | missing）。"""
    f = sc.Failure(BAD, sub, detail, evidence, "fix-input")
    f.tag = tag
    bad.append(f)


def parse_potcar(text):
    """[{title, enmax, zval, element}]（データセットごと）。"""
    out = []
    for blk in text.split("End of Dataset"):
        t = re.search(r"TITEL\s*=\s*(\S+)\s+(\S+)", blk)
        if not t:
            continue
        en = re.search(r"ENMAX\s*=\s*([\d.]+)", blk)
        zv = re.search(r"ZVAL\s*=\s*([\d.]+)", blk)
        out.append({"functional": t.group(1), "name": t.group(2), "element": re.split(r"[_.]", t.group(2))[0],
                    "enmax": float(en.group(1)) if en else None, "zval": float(zv.group(1)) if zv else None})
    return out


def check_vasp(d, th, bad, ev):
    pots = parse_potcar(C.read(os.path.join(d, "POTCAR")) or "")
    if not pots:
        fail("missing_file", "POTCAR のヘッダ（TITEL）を読めない", "%s/POTCAR" % d, bad, "missing")
        return
    ev.append("POTCAR: " + ", ".join("%s %s(ENMAX=%s, ZVAL=%s)" % (p["functional"], p["name"], p["enmax"], p["zval"]) for p in pots))
    els = C.parse_poscar_elements(C.read(os.path.join(d, "POSCAR")))
    if els is None:
        ev.append("POSCAR に元素行（VASP5 形式）が無い。元素順の一致は人が確認")
    elif [e.split("_")[0] for e in els] != [p["element"] for p in pots]:
        fail("parameter", "POSCAR と POTCAR の元素順が不一致（エネルギーが無意味になる）",
             "POSCAR: %s / POTCAR: %s" % (" ".join(els), " ".join(p["element"] for p in pots)), bad, "order")
    else:
        ev.append("元素順 POSCAR = POTCAR（%s）" % " ".join(els))
    funcs = sorted({p["functional"] for p in pots})
    if len(funcs) > 1:
        fail("parameter", "PP の生成汎関数が混在（%s）" % ", ".join(funcs), "POTCAR TITEL: " + ", ".join(funcs), bad, "functional")
    inc = C.parse_incar(C.read(os.path.join(d, "INCAR")))
    if "GGA" in inc or "METAGGA" in inc:
        ev.append("INCAR に GGA/METAGGA 指定あり（PP の生成汎関数 %s と整合するか人が確認。VASP は PBE 用 PP を他の GGA・meta-GGA・hybrid にも使う）" % "/".join(funcs))
    enmax = [p["enmax"] for p in pots if p["enmax"]]
    if not enmax:
        ev.append("ENMAX を読めず ENCUT は判定しない")
        return
    mx = max(enmax)
    cell = int(float(inc.get("NSW", "0").split()[0] or 0)) > 0 and int(float(inc.get("ISIF", "2").split()[0] or 2)) >= 3
    key = "V5.encut_enmax_factor_cellrelax" if cell else "V5.encut_enmax_factor"
    if "ENCUT" not in inc:
        ev.append("ENCUT 未指定（VASP は最大 ENMAX=%.1f eV を既定にする）。収束試験の値を明示するのが望ましい" % mx)
        return
    encut = C.num(inc["ENCUT"].split()[0])
    lim = th[key] * mx
    ev.append("ENCUT=%g eV, max ENMAX=%.1f eV, 下限 %.1f eV（%s）" % (encut, mx, lim, th.fmt(key)))
    if encut < lim:
        fail("parameter", "ENCUT が下限（%s x 最大 ENMAX）未満" % th[key], "INCAR ENCUT=%g < %.1f（%s）" % (encut, lim, th.fmt(key)), bad, "encut")


def parse_upf_header(text):
    m = re.search(r"<PP_HEADER([^>]*)>", text)
    if not m:
        return None
    return {k: v.strip() for k, v in re.findall(r'(\w+)\s*=\s*"([^"]*)"', m.group(1))}


def norm_func(f):
    return re.sub(r"[^A-Z0-9]", "", f.upper())


def check_qe(d, th, pseudo_dir, bad, ev):
    inp = sorted(glob.glob(os.path.join(d, "pw*.in")))[0]
    text = C.read(inp)
    nl = C.parse_qe_input(text)
    species = C.parse_qe_species(text)
    if not species:
        fail("syntax", "ATOMIC_SPECIES を読めない", os.path.basename(inp), bad, "missing")
        return
    pdir = pseudo_dir or nl.get("pseudo_dir", ".")
    pdir = pdir if os.path.isabs(pdir) else os.path.join(d, pdir)
    hdrs = []
    for label, _, fn in species:
        p = os.path.join(pdir, fn)
        t = C.read(p)
        if t is None:
            fail("missing_file", "PP ファイルが無い: %s" % fn, "%s（pseudo_dir=%s）" % (fn, pdir), bad, "missing")
            continue
        h = parse_upf_header(t)
        if h is None:
            ev.append("%s: UPF v2 ヘッダ（PP_HEADER）を読めない。element/汎関数/推奨カットオフは人が確認" % fn)
            continue
        el = re.sub(r"[^A-Za-z].*$", "", label)
        if h.get("element", "").strip().lower() != el.lower():
            fail("parameter", "ATOMIC_SPECIES のラベル %s と UPF の element=%s が不一致" % (label, h.get("element", "").strip()),
                 "%s: element=%s" % (fn, h.get("element", "").strip()), bad, "order")
        hdrs.append((fn, h))
        ev.append("%s: %s %s functional=%s wfc_cutoff=%s rho_cutoff=%s" % (fn, h.get("element", "").strip(), h.get("pseudo_type", "?"),
                                                                           h.get("functional", "?"), h.get("wfc_cutoff", "-"), h.get("rho_cutoff", "-")))
    funcs = sorted({norm_func(h["functional"]) for _, h in hdrs if h.get("functional")})
    if len(funcs) > 1:
        fail("parameter", "PP の生成汎関数が混在（%s）" % ", ".join(funcs), "UPF functional: " + ", ".join(funcs), bad, "functional")
    try:
        wfc, rho = float(nl["ecutwfc"]), float(nl.get("ecutrho") or 4 * float(nl["ecutwfc"]))
    except (KeyError, ValueError):
        ev.append("ecutwfc を読めず カットオフは判定しない")
        return
    ev.append("ecutwfc=%g Ry, ecutrho=%g Ry" % (wfc, rho))

    def cut(h, k):
        try:
            return float(h.get(k, 0))
        except ValueError:
            return 0.0
    rw = max([cut(h, "wfc_cutoff") for _, h in hdrs] or [0])
    rr = max([cut(h, "rho_cutoff") for _, h in hdrs] or [0])
    f = th["V5.qe_cutoff_factor"]
    if rw > 0 and wfc < f * rw:
        fail("parameter", "ecutwfc が PP 推奨未満", "ecutwfc=%g < %g（推奨 %g x %s）" % (wfc, f * rw, rw, th.fmt("V5.qe_cutoff_factor")), bad, "encut")
    if rr > 0 and rho < f * rr:
        fail("parameter", "ecutrho が PP 推奨未満", "ecutrho=%g < %g（推奨 %g x %s）" % (rho, f * rr, rr, th.fmt("V5.qe_cutoff_factor")), bad, "encut")
    us = any(h.get("pseudo_type", "").upper() in ("US", "USPP", "PAW") for _, h in hdrs)
    key = "V5.qe_ecutrho_ratio_us" if us else "V5.qe_ecutrho_ratio_nc"
    if rho < th[key] * wfc:
        fail("parameter", "ecutrho/ecutwfc が下限未満（%s）" % ("USPP/PAW を含む" if us else "NC"),
             "ecutrho/ecutwfc=%.1f < %s" % (rho / wfc, th.fmt(key)), bad, "encut")


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("input_dir")
    sc.add_threshold_args(ap)
    ap.add_argument("--pseudo-dir", help="QE の UPF ディレクトリ（既定: pw.in の pseudo_dir。相対は入力ディレクトリ基準）")
    a = ap.parse_args()
    d = a.input_dir
    if not os.path.isdir(d):
        sc.bad_input("入力ディレクトリがない: %s" % d)
    th = sc.load_thresholds(sc.locate(__file__, "thresholds.json"), sc.find_metadata(d), a.threshold)
    bad, ev = [], []
    if os.path.isfile(os.path.join(d, "POTCAR")):
        check_vasp(d, th, bad, ev)
    elif glob.glob(os.path.join(d, "pw*.in")):
        check_qe(d, th, a.pseudo_dir, bad, ev)
    else:
        sc.bad_input("POTCAR も pw*.in も無い: %s" % d)
    evid = "; ".join(ev) + ("; " if ev and bad else "") + "; ".join("%s: %s" % (f.detail, f.evidence) for f in bad)
    v = sc.Verdict("V5", "fail" if bad else "pass", evid)
    f = sc.Failure(BAD, bad[0].subcategory, "; ".join(x.detail for x in bad), "; ".join(x.evidence for x in bad), "fix-input") if bad else None
    return sc.emit([v], f, comments=["PP の転移性（単体の格子定数・体積弾性率・Δ-gauge）・半内殻の選択は未判定。check.md V6 を参照"])


if __name__ == "__main__":
    sys.exit(main())
