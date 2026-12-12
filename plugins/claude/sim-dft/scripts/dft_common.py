#!/usr/bin/env python3
"""DFT 出力の共通パーサ（VASP / Quantum ESPRESSO）。標準ライブラリのみ。dft_*.py から import される。"""
import glob
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import simcheck as sc  # noqa: E402

RY_EV = 13.605693123
BOHR_A = 0.529177210903
RY_BOHR_TO_EV_A = RY_EV / BOHR_A          # 25.711...
BOHR3_TO_A3 = BOHR_A ** 3
FLOAT = r"[-+]?(?:\d+\.?\d*|\.\d+)(?:[EeDd][-+]?\d+)?"


def read(path):
    try:
        with open(path, errors="replace") as f:
            return f.read()
    except OSError:
        return None


def num(s):
    return float(s.replace("D", "E").replace("d", "e"))


def find_qe_output(run_dir, name=None):
    if name:
        p = os.path.join(run_dir, name)
        return p if os.path.isfile(p) else None
    p = os.path.join(run_dir, "pw.out")
    if os.path.isfile(p):
        return p
    for p in sorted(glob.glob(os.path.join(run_dir, "*.out")) + glob.glob(os.path.join(run_dir, "*.log"))):
        t = read(p)
        if t and "Program PWSCF" in t:
            return p
    return None


def detect(run_dir, qe_out=None):
    """('vasp'|'qe'|None, qe 出力パス)"""
    if os.path.isfile(os.path.join(run_dir, "OUTCAR")):
        return "vasp", None
    q = find_qe_output(run_dir, qe_out)
    if q:
        return "qe", q
    if os.path.isfile(os.path.join(run_dir, "INCAR")) or os.path.isfile(os.path.join(run_dir, "POSCAR")):
        return "vasp", None
    if glob.glob(os.path.join(run_dir, "pw*.in")):
        return "qe", None
    return None, None


# ---------- 入力ファイル ----------
def parse_incar(text):
    d = {}
    if not text:
        return d
    for line in text.splitlines():
        line = re.split(r"[#!]", line, 1)[0]
        for part in line.split(";"):
            if "=" in part:
                k, v = part.split("=", 1)
                d[k.strip().upper()] = v.strip()
    return d


def parse_qe_input(text):
    """namelist の key=value（小文字キー）と K_POINTS automatic の (n1,n2,n3)。"""
    d = {}
    if not text:
        return d
    for line in text.splitlines():
        line = line.split("!")[0]
        for m in re.finditer(r"(\w+)\s*=\s*('[^']*'|[^,\s/]+)", line):
            d.setdefault(m.group(1).lower(), m.group(2).strip("'"))
    m = re.search(r"K_POINTS\s*[{(]?\s*automatic\s*[})]?\s*\n\s*(\d+)\s+(\d+)\s+(\d+)", text, re.I)
    if m:
        d["_kmesh"] = tuple(int(x) for x in m.groups())
    return d


def parse_poscar_elements(text):
    """POSCAR の元素記号列（VASP5 形式の 6 行目）。VASP4 形式（6 行目が数値）なら None。"""
    lines = (text or "").splitlines()
    if len(lines) < 7:
        return None
    toks = lines[5].split()
    return toks if toks and all(re.fullmatch(r"[A-Z][a-z]?(?:[_.\-]\w+)?", t) for t in toks) else None


def parse_qe_species(text):
    """ATOMIC_SPECIES の [(ラベル, 質量, PP ファイル名)]。"""
    m = re.search(r"ATOMIC_SPECIES[^\n]*\n((?:[ \t]*\S+[ \t]+\S+[ \t]+\S+[^\n]*\n?)+)", text or "", re.I)
    return [tuple(ln.split()[:3]) for ln in m.group(1).splitlines() if ln.strip()] if m else []


def parse_kpoints_vasp(text):
    if not text:
        return None
    lines = text.splitlines()
    if len(lines) >= 4 and lines[1].split()[:1] == ["0"] and lines[2].strip()[:1] in "GgMm":
        try:
            return tuple(int(x) for x in lines[3].split()[:3])
        except ValueError:
            return None
    return None


def read_inputs(run_dir, code, qe_out=None):
    """run_dir の入力を dict で返す。VASP: {'incar':{}, 'kmesh':tuple|None} / QE: {'qe':{}, 'kmesh':...}"""
    if code == "vasp":
        inc = parse_incar(read(os.path.join(run_dir, "INCAR")))
        return {"incar": inc, "kmesh": parse_kpoints_vasp(read(os.path.join(run_dir, "KPOINTS")))}
    cands = sorted(glob.glob(os.path.join(run_dir, "pw*.in")))
    qe = parse_qe_input(read(cands[0])) if cands else {}
    return {"qe": qe, "kmesh": qe.get("_kmesh")}


# ---------- VASP ----------
def _last(pattern, text, flags=0):
    ms = re.findall(pattern, text, flags)
    return ms[-1] if ms else None


def parse_vasp(run_dir):
    r = {"code": "vasp"}
    t = read(os.path.join(run_dir, "OUTCAR"))
    r["has_output"] = t is not None
    if t is None:
        return r
    r["text"] = t
    m = re.search(r"NIONS\s*=\s*(\d+)", t)
    r["natoms"] = int(m.group(1)) if m else None
    for key in ("NELM", "NSW", "IBRION", "ISIF", "ISPIN"):
        m = re.search(r"\b%s\s*=\s*(-?\d+)" % key, t)
        r[key.lower()] = int(m.group(1)) if m else None
    m = re.search(r"EDIFFG\s*=\s*(%s)" % FLOAT, t)
    r["ediffg"] = num(m.group(1)) if m else None
    m = re.search(r"\bEDIFF\s*=\s*(%s)" % FLOAT, t)
    r["ediff"] = num(m.group(1)) if m else None
    e = _last(r"free\s+energy\s+TOTEN\s*=\s*(%s)" % FLOAT, t)
    r["e_free"] = num(e) if e else None
    e = _last(r"energy\(sigma->0\)\s*=\s*(%s)" % FLOAT, t)
    r["e_sigma0"] = num(e) if e else None
    r["n_toten"] = len(re.findall(r"free\s+energy\s+TOTEN", t))
    # SCF 反復
    iters = {}
    for ion, el in re.findall(r"Iteration\s+(\d+)\(\s*(\d+)\)", t):
        iters[int(ion)] = max(iters.get(int(ion), 0), int(el))
    r["scf_iters"] = [iters[k] for k in sorted(iters)]
    r["n_ionic"] = len(iters)
    r["elec_reached"] = len(re.findall(r"aborting loop because EDIFF is reached", t))
    r["elec_unconv"] = len(re.findall(r"aborting loop EDIFF was not reached", t))
    r["ionic_reached"] = "reached required accuracy - stopping structural energy minimisation" in t
    r["finished"] = "General timing and accounting informations for this job" in t
    # 力
    forces = None
    idx = [m.end() for m in re.finditer(r"TOTAL-FORCE \(eV/Angst\)", t)]
    if idx:
        blk = t[idx[-1]:].splitlines()[1:]
        forces = []
        for ln in blk:
            if ln.strip().startswith("---"):
                if forces:
                    break
                continue
            p = ln.split()
            if len(p) >= 6:
                try:
                    forces.append([num(x) for x in p[3:6]])
                except ValueError:
                    break
    r["forces"] = forces
    s = _last(r"in kB\s+((?:%s\s+){5}%s)" % (FLOAT, FLOAT), t)
    r["stress_kbar"] = [num(x) for x in s.split()] if s else None
    p = _last(r"external pressure\s*=\s*(%s)\s*kB" % FLOAT, t)
    r["pressure_kbar"] = num(p) if p else None
    v = _last(r"volume of cell\s*:\s*(%s)" % FLOAT, t)
    r["volume_A3"] = num(v) if v else None
    mg = _last(r"number of electron\s+%s\s+magnetization\s+(%s)" % (FLOAT, FLOAT), t)
    r["magmom_total"] = num(mg) if mg else None
    osz = read(os.path.join(run_dir, "OSZICAR")) or ""
    r["mag_history"] = [num(x) for x in re.findall(r"\bmag=\s*(%s)" % FLOAT, osz)]
    return r


# ---------- QE ----------
def parse_qe(run_dir, qe_out=None):
    r = {"code": "qe"}
    path = find_qe_output(run_dir, qe_out)
    t = read(path) if path else None
    r["has_output"] = t is not None
    r["output_path"] = path
    if t is None:
        return r
    r["text"] = t
    m = re.search(r"number of atoms/cell\s*=\s*(\d+)", t)
    r["natoms"] = int(m.group(1)) if m else None
    es = re.findall(r"^!\s+total energy\s*=\s*(%s)\s*Ry" % FLOAT, t, re.M)
    r["n_scf_done"] = len(es)
    r["e_total"] = num(es[-1]) * RY_EV if es else None
    h = _last(r"Final enthalpy\s*=\s*(%s)\s*Ry" % FLOAT, t)
    r["enthalpy_final"] = num(h) * RY_EV if h else None
    r["scf_ok"] = len(re.findall(r"convergence has been achieved in", t))
    r["scf_fail"] = len(re.findall(r"convergence NOT achieved", t))
    r["bfgs_converged"] = bool(re.search(r"bfgs converged in|End of BFGS Geometry Optimization", t))
    r["bfgs_maxsteps"] = "The maximum number of steps has been reached" in t
    r["bfgs_failed"] = bool(re.search(r"bfgs failed", t))
    r["finished"] = "JOB DONE." in t
    i = t.rfind("Forces acting on atoms")
    forces = None
    if i >= 0:
        forces = []
        for ln in t[i:].splitlines()[1:]:
            m = re.search(r"atom\s+\d+\s+type\s+\d+\s+force\s*=\s*(%s)\s+(%s)\s+(%s)" % (FLOAT, FLOAT, FLOAT), ln)
            if m:
                forces.append([num(x) * RY_BOHR_TO_EV_A for x in m.groups()])
            elif "Total force" in ln:
                break
    r["forces"] = forces or None
    i = t.rfind("total   stress")
    r["stress_kbar"] = None
    r["pressure_kbar"] = None
    if i >= 0:
        head = t[i:].splitlines()
        m = re.search(r"P=\s*(%s)" % FLOAT, head[0])
        r["pressure_kbar"] = num(m.group(1)) if m else None
        rows = []
        for ln in head[1:4]:
            p = ln.split()
            if len(p) >= 6:
                rows.append([num(x) for x in p[3:6]])
        if len(rows) == 3:
            r["stress_kbar"] = [rows[0][0], rows[1][1], rows[2][2], rows[0][1], rows[1][2], rows[0][2]]
    v = _last(r"(?:new )?unit-cell volume\s*=\s*(%s)\s*\(a\.u\.\)\^3" % FLOAT, t)
    r["volume_A3"] = num(v) * BOHR3_TO_A3 if v else None
    mg = _last(r"total magnetization\s*=\s*(%s)" % FLOAT, t)
    r["magmom_total"] = num(mg) if mg else None
    r["inputs"] = read_inputs(run_dir, "qe")["qe"]
    return r


def parse_run(run_dir, qe_out=None):
    code, q = detect(run_dir, qe_out)
    if code == "vasp":
        return parse_vasp(run_dir)
    if code == "qe":
        return parse_qe(run_dir, qe_out)
    return {"code": None, "has_output": False}


def force_stats(forces):
    """(最大 |F|, 合力ノルム)。forces は [[fx,fy,fz],...]"""
    if not forces:
        return None, None
    mx = max((f[0] ** 2 + f[1] ** 2 + f[2] ** 2) ** 0.5 for f in forces)
    s = [sum(f[i] for f in forces) for i in range(3)]
    return mx, (s[0] ** 2 + s[1] ** 2 + s[2] ** 2) ** 0.5


def energy_eV(r, kind="auto"):
    """kind: auto|free|sigma0。QE は total energy（スメアリング -TS を含む）。"""
    if r.get("code") == "vasp":
        if kind == "free":
            return r.get("e_free")
        return r.get("e_sigma0") if r.get("e_sigma0") is not None else r.get("e_free")
    return r.get("e_total")


# ---------- 判定の共通ヘルパー（dft_check.py の VASP/QE 共通部分） ----------
def find_hits(files, patterns, limit=3):
    """[(file, lineno, line)]（パターンごとに最初の 1 件）。警告の収集用。"""
    hits = []
    for p in files:
        for pat in patterns:
            h = sc.grep_file(p, pat)
            if h:
                hits.append((os.path.basename(p), h[0], h[1].strip()[:100]))
    return hits[:limit]


def fmt_hits(hits):
    return " | ".join("%s:%d: %s" % h for h in hits)


def classify_app(files, rules):
    """ログから software/input/numerical 層の Failure。rules は (正規表現, category, sub, 説明, action, 確実か) の表。無ければ None。"""
    for pat, cat, sub, desc, act, sure in rules:
        for p in files:
            h = sc.grep_file(p, pat)
            if h:
                return sc.Failure(cat, sub, desc + ("" if sure else "（要確認）"),
                                  "%s:%d: %s" % (os.path.basename(p), h[0], h[1].strip()[:120]), act)
    return None


def force_stress(d, th, relax, cell, ev, bad):
    """最大力・応力を th（V1.fmax / V1.pmax）で判定。緩和 run には既定閾値を、それ以外は --threshold で明示された場合のみ適用。"""
    explicit = lambda k: th.sources.get(k) != "default"
    mx, _ = force_stats(d["forces"])
    if mx is not None:
        ev.append("最終最大力 %.4f eV/A（%s）" % (mx, th.fmt("V1.fmax")))
        if "V1.fmax" in th and (relax or explicit("V1.fmax")) and mx > th["V1.fmax"]:
            bad.append(("最大力 %.4f > V1.fmax" % mx, th.fmt("V1.fmax")))
    if d["stress_kbar"]:
        smax = max(abs(x) for x in d["stress_kbar"])
        ev.append("最大応力成分 %.2f kbar（%s）" % (smax, th.fmt("V1.pmax")))
        if "V1.pmax" in th and (cell or explicit("V1.pmax")) and smax > th["V1.pmax"]:
            bad.append(("最大応力成分 %.2f kbar > V1.pmax" % smax, th.fmt("V1.pmax")))


def v1_result(ev, bad, hint):
    """V1 の (Verdict, Failure|None)。bad = [(メッセージ, 根拠)]。"""
    for msg, e in bad:
        ev.append(msg + (" [%s]" % e if e else ""))
    v1 = sc.Verdict("V1", "fail" if bad else "pass", "; ".join(ev))
    if not bad:
        return v1, None
    return v1, sc.Failure("numerical", "nonconvergence", "; ".join(m for m, _ in bad) + "（原因: %s）" % hint,
                          "; ".join(e for _, e in bad if e) or "; ".join(m for m, _ in bad))


def v0_no_output(what, ev, fail, logs, rules, missing, run_dir):
    """出力ファイルが無い場合の (V0, V1, Failure)。what: 'OUTCAR'/'pw 出力'、missing: 必須入力ファイル名（glob 可）。"""
    if fail is None:
        fail = classify_app(logs, rules)
    if fail is None:
        miss = [n for n in missing if not glob.glob(os.path.join(run_dir, n))]
        if miss:
            fail = sc.Failure("input", "missing_file", "入力ファイルが無い: " + ", ".join(miss), "run_dir に %s なし" % "/".join(miss), "fix-input")
        else:
            fail = sc.Failure("scheduler", "launch", "%s が無い。計算コードが起動していない、または出力先が異なる（原因不明: ログに原因の文字列が無い）" % what, "run_dir に %s なし" % what, "rerun")
    return (sc.Verdict("V0", "fail", "%s なし" % what + ("; " + "; ".join(ev) if ev else "")),
            sc.Verdict("V1", "unknown", "%s なし（判定対象の記録がない）" % what), fail)


# ---------- 入力ディレクトリ・元素・metadata の共通ヘルパー（dft_potcheck.py / dft_guard.py） ----------
def find_input_dir(d):
    """入力ファイルを持つディレクトリ。d 自身、無ければ d/runs/<最大番号>。無ければ None。"""
    def has(x):
        return any(os.path.isfile(os.path.join(x, n)) for n in ("INCAR", "POTCAR", "POSCAR")) or glob.glob(os.path.join(x, "pw*.in"))
    if has(d):
        return d
    runs = sorted((x for x in glob.glob(os.path.join(d, "runs", "*")) if os.path.basename(x).isdigit()),
                  key=lambda x: int(os.path.basename(x)))
    for x in reversed(runs):
        if has(x):
            return x
    return None


def input_elements(d):
    """入力の元素（重複除去・順序保持）。POSCAR（VASP5）→ POTCAR TITEL → QE ATOMIC_SPECIES の順。無ければ []。"""
    els = parse_poscar_elements(read(os.path.join(d, "POSCAR")))
    if not els:
        els = [m.group(2).split("_")[0] for m in re.finditer(r"TITEL\s*=\s*(\S+)\s+(\S+)", read(os.path.join(d, "POTCAR")) or "")]
    if not els:
        cands = sorted(glob.glob(os.path.join(d, "pw*.in")))
        els = [re.sub(r"[^A-Za-z].*$", "", sp[0]) for sp in parse_qe_species(read(cands[0]))] if cands else []
    return list(dict.fromkeys(e.split("_")[0] for e in els))


def csv_set(value):
    """thresholds.json の元素リスト文字列 'Fe,Co,Ni' → set。"""
    return {x.strip() for x in str(value).split(",") if x.strip()}


def meta_text(path):
    return read(path) or ""


def meta_value(text, key):
    """metadata.yaml の `key:` の値（行頭または flow 形式 {.., key: v, ..} 内）。無ければ None。PyYAML なしの簡易読み込み。"""
    m = re.search(r"(?:^|[{,])[ \t]*%s:[ \t]*([^,}\n#]*)" % re.escape(key), text, re.M)
    return m.group(1).strip().strip("\"'") if m else None


def meta_block(text, key):
    """`key:` の値。行内 {a: 1, b: 2} かインデントされた子行を {k: 文字列} にする。無ければ {}。"""
    m = re.search(r"^([ \t]*)%s:[ \t]*(.*?)[ \t]*(?:#.*)?\n((?:\1[ \t]+.*\n?)*)" % re.escape(key), text, re.M)
    if not m:
        return {}
    inline, block = m.group(2), m.group(3)
    if inline.startswith("{"):
        return {k: v.strip().strip("\"'") for k, v in re.findall(r"([\w.\-]+)\s*:\s*([^,}]+)", inline)}
    return {k: v.strip().strip("\"'") for k, v in re.findall(r"^\s+([\w.\-]+):[ \t]*([^\n#]*)", block, re.M) if v.strip()}


def exp_of(d):
    """d（exp/job/run のどれか）から上へたどって metadata.yaml のある exp ディレクトリを返す。無ければ None。"""
    x = os.path.abspath(d)
    for _ in range(6):
        if os.path.isfile(os.path.join(x, "metadata.yaml")):
            return x
        x = os.path.dirname(x)
    return None


def meta_list(text, key):
    """`key: [a, b]` または `key:` + `- a` 行のリスト。無ければ []。"""
    m = re.search(r"^([ \t]*)%s:[ \t]*(.*?)[ \t]*(?:#.*)?\n((?:\1[ \t]*-.*\n?)*)" % re.escape(key), text, re.M)
    if not m:
        return []
    if m.group(2).startswith("["):
        return [x.strip().strip("\"'") for x in m.group(2).strip("[]").split(",") if x.strip()]
    return [re.sub(r"^\s*-\s*", "", ln).split("#")[0].strip().strip("\"'") for ln in m.group(3).splitlines() if ln.strip()]
