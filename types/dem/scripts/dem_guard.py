#!/usr/bin/env python3
"""ガードレール判定（guardrails.json の check.script）。

  uv run python scripts/dem_guard.py <rule> <job_dir|run_dir|exp_dir> [--input FILE] [--threshold KEY=VALUE]

rule: dt_ratio | contact_pairs | box_ratio | seed_count | inertial | dangerous_builds
      | stress_match | energy_balance | unbalanced_force（job_dir/analysis/*.csv を読む。--csv で上書き）
終了コード: 0=pass（対象外も 0）, 1=fail, 2=入力不正/判定不能（unknown）。stdout に根拠。
閾値は thresholds.json（V1.rayleigh_ratio_max 等）。有効 params = metadata design.fixed < job.yaml params。
"""
import argparse
import glob
import math
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import simcheck as sc  # noqa: E402
import dem_common as dc  # noqa: E402
import dem_timestep  # noqa: E402
import simwb  # noqa: E402  列読み込み（load_series）

PASS, FAIL, UNKNOWN = sc.EXIT_PASS, sc.EXIT_FAIL, sc.EXIT_BAD_INPUT


def out(code, msg):
    print(("pass: " if code == PASS else "fail: " if code == FAIL else "unknown: ") + msg)
    return code


def num(d, *keys):
    for k in keys:
        d = d.get(k) if isinstance(d, dict) else None
    return d if isinstance(d, (int, float)) and not isinstance(d, bool) else None


def r_dt_ratio(ctx):
    p, sysd, th = ctx["params"], ctx["system"], ctx["th"]
    lim = th["V1.rayleigh_ratio_max"]
    ratio = num(p, "timestep_ratio")
    how = "params.timestep_ratio"
    if ratio is None:
        dt, E, nu = num(p, "timestep"), num(p, "E"), num(p, "nu")
        rho, rmin = num(sysd, "particles", "density"), num(sysd, "particles", "rmin")
        miss = [k for k, v in (("params.timestep", dt), ("params.E", E), ("params.nu", nu),
                               ("system.particles.density", rho), ("system.particles.rmin", rmin)) if v is None]
        if miss:
            return out(UNKNOWN, f"Δt/Δt_R を計算できない。不足: {', '.join(miss)}（または params.timestep_ratio）")
        ratio = dt / dem_timestep.rayleigh_dt(E, nu, rho, rmin)
        how = f"Δt={dt:g} / Δt_R(E={E:g}, ν={nu:g}, ρ={rho:g}, rmin={rmin:g})"
    return out(PASS if ratio <= lim else FAIL, f"Δt/Δt_R={ratio:.3g} ({how}) {'<=' if ratio <= lim else '>'} {lim:g}; {th.fmt('V1.rayleigh_ratio_max')}")


_ASSIGN = re.compile(r"\$\{|\$\(")


def _join_continuations(text):
    return re.sub(r"&[ \t]*\n", " ", text)


def inputs_for(ctx, explicit):
    if explicit:
        return [explicit]
    cands = []
    for base in (ctx["job_dir"],):
        for pat in ("in.*", "*.lmp", "*/in.*"):
            cands += glob.glob(os.path.join(base, pat))
    return sorted({c for c in cands if os.path.isfile(c) and not c.endswith((".restart", ".yaml"))})


def r_contact_pairs(ctx):
    files = inputs_for(ctx, ctx["input"])
    if not files:
        return out(UNKNOWN, "入力ファイル（in.* / *.lmp）が job_dir に見つからない（--input で指定）")
    msgs, bad = [], []
    for f in files:
        text = _join_continuations(open(f, errors="replace").read())
        text = "\n".join(l.split("#")[0] for l in text.splitlines())
        m = re.search(r"\bcreate_box\s+(\S+)", text)
        if not m:
            continue                      # 段 2（read_restart のみ）は対象外
        if _ASSIGN.search(m.group(1)):
            msgs.append(f"{os.path.basename(f)}: create_box の type 数が変数（要確認）")
            continue
        n = int(m.group(1))
        name = os.path.basename(f)
        lig = re.findall(r"property/global\s+(\w+)\s+(peratomtypepair|peratomtype)\s+(\S+)((?:[ \t]+\S+)*)", text)
        if lig:                           # LIGGGHTS: 全 type 組合せの材料行列
            for prop, kind, m_, vals in lig:
                if kind == "peratomtype":
                    vals = f"{m_} {vals}"          # peratomtype は個数トークンが無い
                cnt = len(vals.split())
                if kind == "peratomtype" and cnt != n:
                    bad.append(f"{name}: {prop} の値が {cnt} 個（type 数 {n}）")
                if kind == "peratomtypepair" and (not m_.isdigit() or int(m_) != n or cnt != n * n):
                    bad.append(f"{name}: {prop} は {m_}x{m_} で値 {cnt} 個（必要 {n}x{n}={n * n}）")
            msgs.append(f"{name}: LIGGGHTS 材料行列 {len(lig)} 件を確認（type 数 {n}）")
            continue
        pcs = re.findall(r"^\s*pair_coeff\s+(\S+)\s+(\S+)", text, re.M)   # LAMMPS
        if not pcs:
            bad.append(f"{name}: 接触パラメータの定義（pair_coeff / property/global）が無い")
            continue
        if ("*", "*") in pcs:
            msgs.append(f"{name}: pair_coeff * * で全組合せを定義")
            continue
        have = {tuple(sorted((int(a), int(b)))) for a, b in pcs if a.isdigit() and b.isdigit()}
        miss = [(i, j) for i in range(1, n + 1) for j in range(i, n + 1) if (i, j) not in have]
        if miss:
            bad.append(f"{name}: pair_coeff 未定義の組合せ {miss[:5]}（type 数 {n}）")
        else:
            msgs.append(f"{name}: pair_coeff で全 {len(have)} 組合せを定義")
    if bad:
        return out(FAIL, "; ".join(bad))
    if not msgs:
        return out(UNKNOWN, "create_box を含む入力が無く判定できない（段 2 のみ？）")
    return out(PASS, "; ".join(msgs) + "（粒子–壁は壁 fix の type/係数を目視確認: manual）")


def r_box_ratio(ctx):
    s, th = ctx["system"], ctx["th"]
    box = num(s, "container_size")
    d = (2 * num(s, "particles", "rmax")) if num(s, "particles", "rmax") else num(s, "particles", "d50")
    if not box or not d:
        return out(UNKNOWN, "system.container_size と system.particles.rmax（または d50）が必要")
    ratio, lim = box / d, th["V4.box_to_particle_ratio_min"]
    return out(PASS if ratio >= lim else FAIL, f"容器/粒径比={ratio:.3g} {'>=' if ratio >= lim else '<'} {lim:g}; {th.fmt('V4.box_to_particle_ratio_min')}")


def r_seed_count(ctx):
    meta, th = ctx["meta"], ctx["th"]
    req = (meta.get("verification") or {}).get("required") or []
    if "V3" not in req:
        return out(PASS, "V3 は required でない（対象外）")
    vary = ((meta.get("design") or {}).get("vary")) or {}
    seeds = vary.get("seed") if isinstance(vary, dict) else None
    if not isinstance(seeds, list):
        seeds = []
        for jy in glob.glob(os.path.join(ctx["exp_dir"], "jobs", "*", "job.yaml")):
            j = dc.load_yaml_lite(jy)
            sd = j.get("seed", (j.get("params") or {}).get("seed"))
            if sd is not None:
                seeds.append(sd)
    n, lim = len(set(seeds)), th["V3.n_seeds_min"]
    if n == 0:
        return out(UNKNOWN, "seed の記録が無い（design.vary.seed または各 job.yaml の seed）")
    return out(PASS if n >= lim else FAIL, f"独立 seed {n} 本 {'>=' if n >= lim else '<'} {lim:g}（V3 required）; {th.fmt('V3.n_seeds_min')}")


def r_inertial(ctx):
    p, s, th = ctx["params"], ctx["system"], ctx["th"]
    if p.get("quasistatic") is not True:
        return out(PASS, "params.quasistatic が true でない（対象外）")
    rate, d, rho, pc = num(p, "loading_rate"), num(s, "particles", "d50"), num(s, "particles", "density"), num(p, "confining_pressure")
    miss = [k for k, v in (("params.loading_rate[1/s]", rate), ("system.particles.d50", d),
                           ("system.particles.density", rho), ("params.confining_pressure", pc)) if not v]
    if miss:
        return out(UNKNOWN, f"慣性数を計算できない。不足: {', '.join(miss)}")
    I, lim = rate * d * math.sqrt(rho / pc), th["V5.inertial_number_max"]
    return out(PASS if I <= lim else FAIL, f"I={I:.3g} {'<=' if I <= lim else '>'} {lim:g}（準静的）; {th.fmt('V5.inertial_number_max')}")


def _log(ctx):
    log = dc.find_log(ctx["path"], None)
    return (log, dc.parse_log(log)) if log else (None, None)


def r_dangerous(ctx):
    th = ctx["th"]
    log, info = _log(ctx)
    if not log:
        return out(UNKNOWN, f"ログが見つからない: {ctx['path']}")
    if not info["dangerous"]:
        return out(UNKNOWN, f"{os.path.basename(log)}: Dangerous builds の行が無い（neigh_modify check no など）")
    mx, lim = max(info["dangerous"]), th["V1.dangerous_builds_max"]
    return out(PASS if mx <= lim else FAIL, f"{os.path.basename(log)}: Dangerous builds max={mx} {'<=' if mx <= lim else '>'} {lim:g}; {th.fmt('V1.dangerous_builds_max')}")


def _table(ctx, name, cols):
    """analysis/<name>.csv の列を {col: [float]} で返す。無い/列欠落は (None, 理由)。simwb.load_series を使う。"""
    path = ctx["csv"] or os.path.join(ctx["job_dir"], "analysis", name + ".csv")
    if not os.path.isfile(path):
        return None, f"{path} が無い（列 {', '.join(cols)}）"
    try:
        d = {c: simwb.load_series(path, c) for c in cols}
    except SystemExit:
        return None, f"{path} に列 {', '.join(cols)} が無い"
    if not all(d.values()):
        return None, f"{path} の列にデータ行が無い"
    return (d, path), None


def r_stress_match(ctx):
    """壁力から求めた応力 sigma_wall と Love–Weber 接触応力 sigma_lw の相対差の最大 <= V5.stress_match_rel。"""
    t, err = _table(ctx, "stress_match", ["sigma_wall", "sigma_lw"])
    if not t:
        return out(UNKNOWN, err)
    d, path = t
    lim = ctx["th"]["V5.stress_match_rel"]
    rel = max(abs(a - b) / max(abs(a), abs(b), 1e-300) for a, b in zip(d["sigma_wall"], d["sigma_lw"]))
    return out(PASS if rel <= lim else FAIL, f"{os.path.basename(path)}: |σ_wall−σ_LW|/max 最大={rel:.3g} {'<=' if rel <= lim else '>'} {lim:g}; {ctx['th'].fmt('V5.stress_match_rel')}")


def r_energy_balance(ctx):
    """最終行で W_ext = E_kin + E_elastic + D_friction + D_damping（列 w_ext, e_kin, e_elastic, d_fric, d_damp）。"""
    cols = ["w_ext", "e_kin", "e_elastic", "d_fric", "d_damp"]
    t, err = _table(ctx, "energy_balance", cols)
    if not t:
        return out(UNKNOWN, err)
    d, path = t
    w = d["w_ext"][-1]
    rhs = sum(d[c][-1] for c in cols[1:])
    lim = ctx["th"]["V5.energy_balance_rel"]
    base = max(abs(w), abs(rhs), 1e-300)
    rel = abs(w - rhs) / base
    return out(PASS if rel <= lim else FAIL, f"{os.path.basename(path)}: W_ext={w:.4g}, 右辺合計={rhs:.4g}, 相対差={rel:.3g} {'<=' if rel <= lim else '>'} {lim:g}; {ctx['th'].fmt('V5.energy_balance_rel')}")


def r_unbalanced(ctx):
    """準静的（params.quasistatic）で最終の不釣合力比（列 unbalanced_ratio）<= V5.unbalanced_force_ratio_max。"""
    if ctx["params"].get("quasistatic") is not True:
        return out(PASS, "params.quasistatic が true でない（対象外）")
    t, err = _table(ctx, "unbalanced_force", ["unbalanced_ratio"])
    if not t:
        return out(UNKNOWN, err)
    d, path = t
    x, lim = d["unbalanced_ratio"][-1], ctx["th"]["V5.unbalanced_force_ratio_max"]
    return out(PASS if x <= lim else FAIL, f"{os.path.basename(path)}: 最終 不釣合力比={x:.3g} {'<=' if x <= lim else '>'} {lim:g}; {ctx['th'].fmt('V5.unbalanced_force_ratio_max')}")


RULES = {"dt_ratio": r_dt_ratio, "contact_pairs": r_contact_pairs, "box_ratio": r_box_ratio, "seed_count": r_seed_count,
         "inertial": r_inertial, "dangerous_builds": r_dangerous,
         "stress_match": r_stress_match, "energy_balance": r_energy_balance, "unbalanced_force": r_unbalanced}
# rule ごとの path の種類: run（runs/<n>）| job | exp
LEVEL = {"dangerous_builds": "run", "seed_count": "exp", "box_ratio": "exp"}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("rule", choices=sorted(RULES))
    ap.add_argument("path")
    ap.add_argument("--input")
    ap.add_argument("--csv", help="stress_match / energy_balance / unbalanced_force の入力 CSV（既定 <job_dir>/analysis/<rule>.csv）")
    sc.add_threshold_args(ap)
    a = ap.parse_args(argv)
    if not os.path.isdir(a.path):
        print(f"unknown: ディレクトリがない: {a.path}")
        return UNKNOWN
    path = os.path.normpath(a.path)
    level = LEVEL.get(a.rule, "job")
    job_dir = os.path.normpath(os.path.join(path, "..", "..")) if level == "run" else path
    exp_dir = path if level == "exp" else os.path.normpath(os.path.join(job_dir, "..", ".."))
    meta = dc.read_meta(exp_dir)
    th = sc.load_thresholds(sc.locate(__file__, "thresholds.json"),
                            os.path.join(exp_dir, "metadata.yaml") if meta else None, a.threshold)
    ctx = {"path": path, "job_dir": job_dir, "exp_dir": exp_dir, "meta": meta, "system": meta.get("system") or {},
           "params": dc.read_params(job_dir) if level != "exp" else {}, "th": th, "input": a.input, "csv": a.csv}
    return RULES[a.rule](ctx)


if __name__ == "__main__":
    sys.exit(main())
