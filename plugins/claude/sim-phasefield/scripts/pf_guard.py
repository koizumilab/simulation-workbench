#!/usr/bin/env python3
"""ガードレール（guardrails.json）の判定スクリプト。標準ライブラリのみ。

  uv run python scripts/pf_guard.py <subcmd> <dir> [options]
  exp スコープ（<dir>=exp_dir）: thermo-recorded | tdb-coverage | interaction-coverage | tdb-range | linearization | elements | thermal-record | thermal-upstream | frozen
  job スコープ（<dir>=job_dir）: solidus | cells | dt-margin | dt-diffusion | anisotropy | nucleus-radius | domain | domain-diffusion | thermal-ratio
  run スコープ（<dir>=run_dir）: energy | mass | scheil   （表形式出力 CSV を読む。--csv/--energy-col/--mass-col/--T-col/--fs-col）
.dri のキーワードは未確認（要確認）: --dri と --dri-patterns（pf_tdb.py）で差し替える。既定は metadata.yaml の components/phases を使う。
規約: exit 0=pass（該当なしも 0）, 1=fail, 2=入力不正/判定不能（unknown）。stdout に 1 行の根拠。閾値は thresholds.json（--threshold で上書き）。
metadata.yaml / job.yaml のキーは PyYAML なしで読むため、キー名（葉の名前）を exp 内で一意にしておく（schema.json 参照）。
"""
import argparse
import hashlib
import io
import itertools
import json
import os
import re
import sys
from contextlib import redirect_stdout

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import simcheck as sc  # noqa: E402
from pf_common import check_energy, check_mass, find_csv, read_csv  # noqa: E402
import pf_scheil  # noqa: E402
import pf_tdb  # noqa: E402

PASS, FAIL, UNK = 0, 1, 2
MISSING = object()


def say(code, msg):
    print(f"{ {PASS: 'pass', FAIL: 'fail', UNK: 'unknown'}[code]}: {msg}")
    return code


def read(path):
    try:
        with open(path) as f:
            return f.read()
    except OSError:
        return ""


def get(text, key, raw=False):
    """flat なキー検索（ブロック・フロー両対応）。値なし/null は None、キーなしは MISSING。"""
    m = re.search(rf"(?:^|[\s{{,])({re.escape(key)}):[ \t]*([^,}}#\n]*)", text, re.M)
    if not m:
        return MISSING
    v = m.group(2).strip().strip("\"'")
    return (v or None) if raw else sc._scalar(v)


def is_set(v):
    return v is not MISSING and v not in (None, "", [])


def get_list(text, key):
    m = re.search(rf"(?:^|[\s{{,]){re.escape(key)}:[ \t]*([^\n#]*)\n((?:[ \t]*-[ \t].*\n?)*)", text, re.M)
    if not m:
        return []
    inline = m.group(1).strip()
    if inline.startswith("["):
        return [x.strip() for x in inline.strip("[]").split(",") if x.strip()]
    return [l.strip()[1:].strip() for l in m.group(2).splitlines() if l.strip()]


def exp_of(d):
    """metadata.yaml を持つ最も近い祖先（exp_dir / job_dir / run_dir のどれからでも）。無ければ d。"""
    cur = os.path.abspath(d)
    for _ in range(6):
        if os.path.isfile(os.path.join(cur, "metadata.yaml")):
            return cur
        cur = os.path.dirname(cur)
    return os.path.abspath(d)


def load(d, thr):
    exp = exp_of(d)
    meta = read(os.path.join(exp, "metadata.yaml"))
    job = read(os.path.join(d, "job.yaml"))
    th = sc.load_thresholds(sc.locate(__file__, "thresholds.json"), os.path.join(exp, "metadata.yaml"), thr)
    return exp, meta, job, th


def need(vals, names):
    miss = [n for n, v in zip(names, vals) if not is_set(v)]
    return miss


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("sub", choices=[
        "thermo-recorded", "tdb-coverage", "interaction-coverage", "tdb-range", "linearization", "solidus", "elements",
        "thermal-record", "thermal-upstream", "frozen", "cells", "dt-margin", "dt-diffusion", "anisotropy",
        "nucleus-radius", "domain", "domain-diffusion", "thermal-ratio", "energy", "mass", "scheil"])
    ap.add_argument("dir")
    ap.add_argument("--csv")
    ap.add_argument("--time-col", default="time")
    ap.add_argument("--energy-col", default="total_F")
    ap.add_argument("--mass-col", default="total_c")
    ap.add_argument("--T-col", default="T")
    ap.add_argument("--fs-col", default="fs")
    ap.add_argument("--dri", help=".dri のパス（--dri-patterns と併用）")
    ap.add_argument("--dri-patterns", help=".dri 抽出パターンの JSON（pf_tdb.py。キーワードは要確認）")
    sc.add_threshold_args(ap)
    a = ap.parse_args(argv)
    if not os.path.isdir(a.dir):
        sc.bad_input(f"dir がない: {a.dir}")
    exp, meta, job, th = load(a.dir, a.threshold)
    both = job + "\n" + meta  # job の params を優先して探す
    s = a.sub

    if s in ("energy", "mass"):
        csvp = a.csv or find_csv(a.dir)
        if not csvp or not os.path.isfile(csvp):
            return say(UNK, "表形式出力 CSV が見つからない（--csv）")
        head, cols = read_csv(csvp)
        ok, ev, _ = (check_energy if s == "energy" else check_mass)(cols, a.energy_col if s == "energy" else a.mass_col, th)
        return say(UNK if ok is None else PASS if ok else FAIL, f"{csvp}: {ev}")

    if s == "cells":
        v = get(both, "interface_width_cells")
        if not is_set(v):
            return say(UNK, "params.interface_width_cells が未記録")
        lim = th["V2.interface_cells_min"]
        return say(PASS if v >= lim else FAIL, f"interface_width_cells={v} {'>=' if v >= lim else '<'} {lim}（{th.fmt('V2.interface_cells_min')}）")

    if s == "dt-margin":
        v = get(both, "dt_margin")
        if not is_set(v):
            return say(UNK, "params.dt_margin（Δt/Δt_crit。pf_params.py --dt で算出）が未記録")
        lim = th["V1.dt_margin_max"]
        return say(PASS if v <= lim else FAIL, f"dt_margin={v} {'<=' if v <= lim else '>'} {lim}（{th.fmt('V1.dt_margin_max')}）")

    if s == "domain":
        w, lam = get(both, "domain_width"), get(both, "arm_spacing_estimate")
        miss = need([w, lam], ["params.domain_width", "params.arm_spacing_estimate"])
        if miss:
            return say(UNK, "未記録: " + ", ".join(miss))
        r, lim = w / lam, th["V4.domain_arm_spacing_ratio_min"]
        return say(PASS if r >= lim else FAIL, f"領域幅/アーム間隔={r:.3g} {'>=' if r >= lim else '<'} {lim}（{th.fmt('V4.domain_arm_spacing_ratio_min')}）")

    if s == "thermo-recorded":
        cpl = get(meta, "coupling")
        if cpl in (MISSING, None) or cpl in ("parabolic", "double_well"):
            return say(PASS if cpl is not MISSING and cpl is not None else UNK,
                       "熱力学 DB 連携なし" if cpl not in (MISSING, None) else "system.free_energy.coupling が未記録")
        miss = need([get(meta, "thermodynamic_database"), get(meta, "database_hash")],
                    ["free_energy.thermodynamic_database", "free_energy.database_hash"])
        return say(FAIL if miss else PASS, ("未記録: " + ", ".join(miss)) if miss else f"coupling={cpl}, DB とハッシュを記録済み")

    if s == "linearization":
        cpl = get(meta, "coupling")
        if cpl is MISSING or cpl is None:
            return say(UNK, "system.free_energy.coupling が未記録")
        if cpl != "linearized":
            return say(PASS, f"coupling={cpl}（線形化なし）")
        tmin, tmax, t0, t1 = (get(meta, k) for k in ("t_min", "t_max", "t_start", "t_end"))
        miss = need([tmin, tmax, t0, t1], ["linearization_range.t_min", "linearization_range.t_max",
                                           "temperature_field.t_start", "temperature_field.t_end"])
        if miss:
            return say(UNK, "未記録: " + ", ".join(miss))
        lo, hi = min(t0, t1), max(t0, t1)
        ok = tmin <= lo and hi <= tmax
        msg = f"計算温度 [{lo:g}, {hi:g}] {'⊂' if ok else '⊄'} 線形化範囲 [{tmin:g}, {tmax:g}]"
        c0, cmin, cmax = get(meta, "c0"), get(meta, "c_min"), get(meta, "c_max")
        if is_set(c0) and is_set(cmin) and is_set(cmax):
            okc = cmin <= c0 <= cmax
            ok &= okc
            msg += f"; c0={c0:g} {'∈' if okc else '∉'} [{cmin:g}, {cmax:g}]"
        return say(PASS if ok else FAIL, msg)


    if s == "scheil":
        csvp = a.csv or find_csv(a.dir)
        vals = [get(meta, k) for k in ("lin_tm", "lin_k", "lin_ml", "c0")]
        miss = need(vals, ["lin_tm", "lin_k", "lin_ml", "c0"])
        if miss or not csvp:
            return say(UNK, "未記録: " + ", ".join(miss + ([] if csvp else ["表形式出力 CSV（--csv）"])))
        argv = [a.dir, "--csv", csvp, "--T-col", a.T_col, "--fs-col", a.fs_col, "--tm", str(vals[0]), "--k", str(vals[1]),
                "--ml", str(vals[2]), "--c0", str(vals[3])]
        te = get(meta, "lin_te")
        if is_set(te):
            argv += ["--te", str(te)]
        argv += [f"--threshold={t}" for t in a.threshold]
        buf = io.StringIO()
        try:
            with redirect_stdout(buf):
                rc = pf_scheil.main(argv)
        except SystemExit:
            rc = UNK
        ev = " ".join(l.strip() for l in buf.getvalue().splitlines() if "V5:" in l)
        return say(rc if rc in (PASS, FAIL) else UNK, ev or "pf_scheil.py が判定できない（入力不正）")

    if s == "dt-diffusion":
        scheme = get(both, "dt_scheme")
        if not is_set(scheme):
            return say(UNK, "params.dt_scheme（explicit|implicit|auto）が未記録")
        if scheme == "implicit":
            return say(PASS, "陰解法（拡散安定限界は適用外。Δt 感度は V2 で確認）")
        key = "dt" if scheme == "explicit" else "dt_max"  # auto: 自動時間刻みの設定上限を確認
        dt, dx, dim, dmax = get(both, key), get(both, "dx"), get(both, "dimension"), get(both, "diffusion_max")
        miss = need([dt, dx, dim, dmax], [f"params.{key}", "params.dx", "params.dimension", "params.diffusion_max"])
        if miss:
            return say(UNK, "未記録: " + ", ".join(miss))
        f = th["V1.dt_safety_factor"]
        lim = f * dx * dx / (2 * dim * dmax)
        return say(PASS if dt <= lim else FAIL, f"{key}={dt:g} {'<=' if dt <= lim else '>'} {f}·Δx²/(2dD_max)={lim:.4g}（{th.fmt('V1.dt_safety_factor')}）")

    if s == "anisotropy":
        eps, n = get(both, "anisotropy_strength"), get(both, "anisotropy_symmetry")
        if eps is MISSING:
            return say(UNK, "params.anisotropy_strength が未記録（等方なら 0）")
        if eps in (None, 0):
            return say(PASS, "等方（異方性なし）")
        if not isinstance(n, int) or n < 2:
            return say(UNK, f"anisotropy_symmetry={n!r}: 2D の n 回対称（整数）のみ判定。3D 立方等は要確認で手動")
        lim = th["V5.anisotropy_stiffness_margin"] / (n * n - 1)
        return say(PASS if abs(eps) < lim else FAIL,
                   f"|ε|={abs(eps):g} {'<' if abs(eps) < lim else '>='} 1/({n}²-1)×margin={lim:.4g}（界面スティフネス正。{th.fmt('V5.anisotropy_stiffness_margin')}）")

    if s == "nucleus-radius":
        r0, sig, dg, dim = get(both, "nucleus_radius"), get(both, "interface_energy"), get(both, "driving_force"), get(both, "dimension")
        miss = need([r0, sig, dg, dim], ["nucleus_radius", "interface_energy", "driving_force", "dimension"])
        if miss:
            return say(UNK, "未記録: " + ", ".join(miss))
        if dg <= 0:
            return say(FAIL, f"driving_force={dg:g} <= 0（駆動力が正でない）")
        rs = (dim - 1) * sig / dg
        ratio = r0 / rs
        lim = th["V5.nucleus_radius_ratio_min"]
        return say(PASS if ratio > lim else FAIL, f"r0/r*={ratio:.3g}（r*=(d-1)σ/ΔG_v={rs:.4g}）{'>' if ratio > lim else '<='} {lim}（{th.fmt('V5.nucleus_radius_ratio_min')}）")

    if s == "domain-diffusion":
        w, d, v = get(both, "domain_width"), get(both, "diffusion_liquid"), get(both, "growth_velocity_estimate")
        miss = need([w, d, v], ["domain_width", "diffusion_liquid", "growth_velocity_estimate"])
        if miss:
            return say(UNK, "未記録: " + ", ".join(miss))
        f = th["V4.domain_diffusion_length_factor"]
        ld = d / v
        return say(PASS if w >= f * ld else FAIL, f"領域幅={w:g} {'>=' if w >= f * ld else '<'} {f}×D/V={f * ld:.4g}（{th.fmt('V4.domain_diffusion_length_factor')}）")

    if s == "solidus":
        sol, t0 = get(meta, "solidus"), get(meta, "t_start")
        mode = get(meta, "mode")
        if mode == "isothermal":
            return say(PASS, "等温（凝固範囲の通過なし）")
        tend = get(meta, "t_end")
        if not is_set(tend):
            r, tm = get(both, "cooling_rate"), get(both, "end_time")
            if is_set(r) and is_set(tm) and is_set(t0):
                tend = t0 - r * tm
        miss = need([sol, tend], ["free_energy.solidus", "t_end（または t_start・cooling_rate・end_time）"])
        if miss:
            return say(UNK, "未記録: " + ", ".join(miss))
        return say(PASS if tend <= sol else FAIL, f"終了時の温度 {tend:g} {'<=' if tend <= sol else '>'} 固相線 {sol:g}（凝固が終わるまで計算する設計か）")

    # ---- TDB / 相 / 元素
    def tdb_path():
        v = get(meta, "thermodynamic_database")
        if not is_set(v):
            return None
        for base in (exp, os.path.dirname(exp)):
            p = str(v) if os.path.isabs(str(v)) else os.path.join(base, str(v))
            if os.path.isfile(p):
                return p
        return None

    def names():
        comps = {x.upper() for x in get_list(meta, "components")}
        phs = {x.upper() for x in get_list(meta, "phases")}
        if a.dri:
            pat = {}
            if a.dri_patterns:
                try:
                    pat = json.load(open(a.dri_patterns))
                except (OSError, ValueError) as e:
                    sc.bad_input(f"--dri-patterns を読めない: {e}")
            got = pf_tdb.parse_dri(a.dri, pat)
            comps |= got.get("elements", set())
            phs |= got.get("phases", set())
        return comps, phs

    if s in ("tdb-coverage", "tdb-range", "elements"):
        tp = tdb_path()
        if s != "elements" and tp is None:
            return say(UNK, "TDB が見つからない（system.free_energy.thermodynamic_database のパス。exp または workspace 基準）")
        tdb = pf_tdb.read_tdb(tp) if tp else None
        comps, phs = names()

    if s == "tdb-coverage":
        if not comps or not phs:
            return say(UNK, "system.model.components / phases が未記録（または --dri/--dri-patterns で抽出）")
        me, mp = sorted(comps - tdb["elements"]), sorted(phs - tdb["phases"])
        return say(FAIL if me or mp else PASS, (f"TDB にない元素 {me} 相 {mp}" if me or mp else
                   f"全元素 {sorted(comps)}・全相 {sorted(phs)} が TDB に存在"))

    if s == "tdb-range":
        rng = pf_tdb.function_range(tdb)
        t0, t1 = get(meta, "t_start"), get(meta, "t_end")
        if rng is None or not (is_set(t0) and is_set(t1)):
            return say(UNK, "TDB の FUNCTION 温度範囲または temperature_field.t_start/t_end が不明")
        lo, hi = min(t0, t1), max(t0, t1)
        ok = rng[0] <= lo and hi <= rng[1]
        return say(PASS if ok else FAIL, f"計算温度 [{lo:g}, {hi:g}] {'⊂' if ok else '⊄'} TDB の全 FUNCTION が有効な範囲 [{rng[0]:g}, {rng[1]:g}]")

    if s == "interaction-coverage":
        phs = sorted({x.upper() for x in get_list(meta, "phases")})
        if len(phs) < 2:
            return say(UNK, "system.model.phases が 2 相未満（未記録）")
        skip = {frozenset(x.upper().split("-")) for x in get_list(meta, "pairs_not_occurring")}
        defined = {}
        m = re.search(r"(?:^|\s)interactions:[ \t]*\n((?:[ \t]*-[ \t].*\n?)*)", meta, re.M)
        for line in (m.group(1).splitlines() if m else []):
            pr = re.search(r"pair:\s*([^,}]+)", line)
            if pr:
                sg = re.search(r"sigma:\s*([^,}\s]+)", line)
                mb = re.search(r"mobility:\s*([^,}\s]+)", line)
                defined[frozenset(pr.group(1).strip().upper().split("-"))] = bool(sg and sc._scalar(sg.group(1)) is not None
                                                                                  and mb and sc._scalar(mb.group(1)) is not None)
        need_pairs = [frozenset(c) for c in itertools.combinations(phs, 2) if frozenset(c) not in skip]
        miss = [("-".join(sorted(p))) for p in need_pairs if not defined.get(p)]
        return say(FAIL if miss else PASS, (f"界面エネルギー・モビリティ未定義の相ペア {miss}" if miss else
                   f"{len(need_pairs)} 相ペアすべてに σ・モビリティを定義（除外 {len(skip)}）"))

    if s == "elements":
        comps, _ = names()
        if not comps:
            return say(UNK, "system.model.components が未記録")
        ep = sc.locate(__file__, "elements.json")
        if not ep:
            return say(UNK, "elements.json が見つからない")
        fast = {x.upper() for x in json.load(open(ep))["interstitial_fast"]["elements"]}
        model = meta
        probs, info = [], []
        hit = sorted(comps & fast)
        if hit:
            (info if is_set(get(model, "interstitial_treatment")) else probs).append(
                f"侵入型の速い拡散元素 {hit}: " + ("Δt 制約・準平衡扱いを記録済み" if is_set(get(model, "interstitial_treatment")) else "interstitial_treatment が未記録"))
        mk = re.search(r"partition_coefficients:\s*\{([^}]*)\}", meta)
        kmin = th["V5.partition_coeff_min"]
        low = []
        for el, kv in re.findall(r"([A-Za-z]+):\s*([-+0-9.eE]+)", mk.group(1) if mk else ""):
            if float(kv) < kmin:
                low.append(el.upper())
        if low:
            (info if is_set(get(model, "trapping_note")) else probs).append(
                f"k < {kmin}（{th.fmt('V5.partition_coeff_min')}）の元素 {low}: " + ("格子・溶質トラッピングの注意を記録済み" if is_set(get(model, "trapping_note")) else "trapping_note が未記録"))
        lc = {x.upper() for x in get_list(meta, "line_compounds")} | (set(tdb["line_compounds"]) & {x.upper() for x in get_list(meta, "phases")} if tdb else set())
        if lc:
            (info if is_set(get(model, "line_compound_treatment")) else probs).append(
                f"化学量論相 {sorted(lc)}: " + ("専用扱いを記録済み" if is_set(get(model, "line_compound_treatment")) else "line_compound_treatment が未記録"))
        if tdb and tdb["magnetic"]:
            (info if is_set(get(model, "magnetic_note")) else probs).append(
                "TDB に磁性寄与（TC/BMAGN）: " + ("線形化範囲の注意を記録済み" if is_set(get(model, "magnetic_note")) else "magnetic_note が未記録（キュリー点近傍の線形化範囲に注意）"))
        if not tdb:
            info.append("TDB 未取得のため化学量論相・磁性は metadata の記録のみで判定")
        return say(FAIL if probs else PASS, "; ".join(probs + info) or f"該当する元素条件なし（元素 {sorted(comps)}）")

    # 温度場の外部入力関連
    mode = get(meta, "mode")
    ext = mode == "external_file"
    if s == "thermal-record":
        if mode is MISSING or mode is None:
            return say(UNK, "system.temperature_field.mode が未記録")
        if not ext:
            return say(PASS, f"mode={mode}（外部温度場なし）")
        miss = need([get(meta, k) for k in ("file", "thermal_grid_dx", "interp_space", "interp_time")],
                    ["file", "thermal_grid_dx", "interp_space", "interp_time"])
        return say(FAIL if miss else PASS, ("未記録: temperature_field." + ", ".join(miss)) if miss else "温度場ファイル・熱格子幅・補間法（空間/時間）を記録済み")

    if s == "thermal-ratio":
        if not ext:
            return say(PASS, f"mode={mode}（外部温度場なし）")
        dxt, dx = get(meta, "thermal_grid_dx"), get(both, "dx")
        miss = need([dxt, dx], ["temperature_field.thermal_grid_dx", "params.dx"])
        if miss:
            return say(UNK, "未記録: " + ", ".join(miss))
        r, lim = dxt / dx, th["V4.thermal_grid_ratio_max"]
        return say(PASS if r <= lim else FAIL, f"熱格子/MICRESS 格子={r:.3g} {'<=' if r <= lim else '>'} {lim}（{th.fmt('V4.thermal_grid_ratio_max')}）")

    if s == "thermal-upstream":
        if not ext:
            return say(PASS, f"mode={mode}（外部温度場なし）")
        deps, fpath, fh = get_list(meta, "depends_on"), get(meta, "file"), get(meta, "file_hash", raw=True)
        probs = []
        if not deps:
            probs.append("design.depends_on が空（上流の熱解析 exp を記載）")
        if not is_set(fpath):
            probs.append("temperature_field.file が未記録")
        if not (isinstance(fh, str) and re.fullmatch(r"[0-9a-fA-F]{64}", fh)):
            probs.append("temperature_field.file_hash が sha256（64 桁 hex）でない")
        elif is_set(fpath):
            p = fpath if os.path.isabs(str(fpath)) else os.path.join(exp, str(fpath))
            if os.path.isfile(p):
                h = hashlib.sha256(open(p, "rb").read()).hexdigest()
                if h.lower() != fh.lower():
                    probs.append(f"ファイルの sha256 が記録と不一致（{h[:12]}… != {fh[:12]}…）")
        return say(FAIL if probs else PASS, "; ".join(probs) if probs else f"depends_on={deps}, file+sha256 を記録済み")

    if s == "frozen":
        src = get(meta, "thermal_source")
        if mode is MISSING or mode is None:
            return say(UNK, "system.temperature_field.mode が未記録")
        if ext or not is_set(src):
            return say(PASS, "凍結温度近似を熱解析結果の代用に使っていない")
        basis = get(meta, "frozen_basis")
        return say(PASS if is_set(basis) else FAIL,
                   f"熱解析（{src}）由来の G・冷却速度を一定値で与える（mode={mode}）: " +
                   ("適用条件を記録済み" if is_set(basis) else "frozen_basis（G・R が領域・凝固範囲内で一定とみなせる根拠）が未記録"))
    return UNK


if __name__ == "__main__":
    sys.exit(main())
