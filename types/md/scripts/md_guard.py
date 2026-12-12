#!/usr/bin/env python3
"""ガードレール用の判定（guardrails.json の check.script）。LAMMPS 入力の静的点検と metadata.yaml の記録点検。

  uv run python scripts/md_guard.py <subcmd> <dir> [--threshold KEY=VALUE]

  exp スコープ（dir = {exp_dir}）: ff-provenance（力場の出典・version が system に記録されているか。要 PyYAML）
                                    ff-range（design の T/P が system.forcefield.valid_range 内か。要 PyYAML）
  run スコープ（dir = {run_dir}。{run_dir}/thermo.csv = md_extract.py の出力と job.yaml の params）:
                                    energy-drift（NVE の全エネルギードリフト = md_drift.py）
                                    ensemble（NVT/NPT の温度の平均・揺らぎ = md_ensemble.py）
    params に temperature [K], natoms, ensemble (NVE|NVT|NPT), units (real|metal) が必要（無ければ exit 2）。
  job スコープ（dir = {job_dir}）: pair-coverage / element-map / topology / net-charge / h-timestep / berendsen
    job_dir の `in.*`（LAMMPS 入力。include・read_data は追跡）と `md.mdp`（berendsen のみ）を読む。

終了コード（ガード規約）: 0=pass, 1=fail, 2=判定不能（入力なし・未記録・PyYAML 無し・形式未対応）。stdout に根拠。
"""
import argparse
import glob
import os
import re
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import simcheck as sc  # noqa: E402
import simwb  # noqa: E402
import md_ffcheck as ff  # noqa: E402

PASS, FAIL, UNKNOWN = sc.EXIT_PASS, sc.EXIT_FAIL, sc.EXIT_BAD_INPUT


def out(code, msg):
    print(msg)
    return code


# ---------- metadata.yaml（exp スコープ）。dict を受ける純関数 + CLI ----------
def eval_provenance(meta):
    sysd = (meta or {}).get("system") or {}
    f = sysd.get("forcefield") or {}
    miss = []
    if not f.get("name"):
        miss.append("system.forcefield.name")
    if not (f.get("version") or f.get("source")):
        miss.append("system.forcefield.version または source")
    if not sysd.get("sources"):
        miss.append("system.sources（出典・ファイルのパスと sha256）")
    if miss:
        return out(FAIL, "未記録: " + ", ".join(miss))
    return out(PASS, f"力場 {f['name']} の出典・version が記録済み")


def eval_range(meta):
    meta = meta or {}
    f = ((meta.get("system") or {}).get("forcefield")) or {}
    vr = f.get("valid_range") or {}
    if not vr:
        return out(UNKNOWN, "system.forcefield.valid_range（temperature [K], pressure [bar]）が未記録")
    d = meta.get("design") or {}
    bad, checked = [], []
    for key in ("temperature", "pressure"):
        rg = vr.get(key)
        if not rg or len(rg) != 2:
            continue
        vals = []
        for src in (d.get("fixed") or {}, d.get("vary") or {}):
            v = src.get(key)
            vals += v if isinstance(v, list) else [v] if v is not None else []
        for v in vals:
            checked.append(key)
            if not rg[0] <= v <= rg[1]:
                bad.append(f"{key}={v} は範囲 {rg} の外")
    if bad:
        return out(FAIL, "; ".join(bad))
    if not checked:
        return out(UNKNOWN, "design.fixed/vary に temperature・pressure がなく比較できない")
    return out(PASS, f"{sorted(set(checked))} が valid_range 内")


def exp_meta(d):
    p = os.path.join(d, "metadata.yaml")
    if not os.path.isfile(p):
        return None, out(UNKNOWN, f"metadata.yaml がない: {d}")
    meta = simwb.load_yaml(p)
    if meta is None:
        return None, out(UNKNOWN, "PyYAML が無く metadata.yaml を解釈できない")
    return meta, None


# ---------- job スコープ ----------
def job_model(job_dir):
    files = sorted(p for p in glob.glob(os.path.join(job_dir, "in.*")) if os.path.isfile(p))
    return ff.build(files) if files else None


def h_timestep(m, th):
    key = "V2.dt_fs_max_unconstrained_h"
    if not m.masses:
        return out(UNKNOWN, "質量（data の Masses / mass コマンド）が読めず H の有無を判定できない")
    hs = [t for t, ms in m.masses.items() if 0.5 < ms < 1.5]
    if not hs:
        return out(PASS, "H 原子なし")
    if m.constraints:
        return out(PASS, f"H（type {hs[:5]}）あり、拘束 {sorted(set(m.constraints))} あり")
    if m.units != "real":
        return out(UNKNOWN, f"units={m.units}: dt の fs 換算が未対応")
    ts = m.timestep
    if ts and ts.startswith("${"):
        ts = m.vars.get(ts[2:-1])
    try:
        dt = float(ts)
    except (TypeError, ValueError):
        return out(UNKNOWN, f"timestep を読めない（{m.timestep}）")
    note = "（入力の既定値。submit.sh の -v 上書きは別途確認）"
    if dt > th[key]:
        return out(FAIL, f"H（type {hs[:5]}）あり・拘束なしで dt={dt:g} fs > {th.fmt(key)}{note}")
    return out(PASS, f"H あり・拘束なし、dt={dt:g} fs <= {th.fmt(key)}{note}")


def net_charge(m, th):
    key = "V5.net_charge_abs_max"
    if not m.charge_atoms:
        return out(UNKNOWN, f"電荷を読めない（atom_style={m.atom_style}。data の Atoms なし、または電荷列なしの style）")
    if abs(m.net_charge) > th[key]:
        return out(FAIL, f"Σq={m.net_charge:.4g} e（{m.charge_atoms} 原子）、|Σq| > {th.fmt(key)}")
    return out(PASS, f"Σq={m.net_charge:.3g} e（{m.charge_atoms} 原子）、{th.fmt(key)}")


def berendsen(job_dir, m):
    hits = list(m.berendsen) if m else []
    mdp = os.path.join(job_dir, "md.mdp")
    if os.path.isfile(mdp):
        with open(mdp, errors="replace") as f:
            for i, line in enumerate(f, 1):
                if re.match(r"\s*(tcoupl|pcoupl)\s*=\s*berendsen\b", line.split(";")[0], re.I):
                    hits.append(f"md.mdp:{i}: {line.strip()}")
    if hits:
        return out(FAIL, "Berendsen 熱浴/圧力浴: " + "; ".join(hits) + "（平衡化段のみなら許容。production では不可）")
    if m is None and not os.path.isfile(mdp):
        return out(UNKNOWN, "LAMMPS 入力 (in.*) も md.mdp もない")
    return out(PASS, "Berendsen の使用なし")


# ---------- run スコープ（既存スクリプトの呼び出し。ロジックは複製しない） ----------
UNITS = {"real": ("kcal/mol", "fs"), "metal": ("eV", "ps")}


def job_params(run_dir):
    """{run_dir}/../../job.yaml の params（dict）。PyYAML が無ければ 1 行のフロー形式 `params: {a: 1}` のみ。"""
    p = os.path.join(run_dir, "..", "..", "job.yaml")
    if not os.path.isfile(p):
        return None
    d = simwb.load_yaml(p)
    if d is not None:
        return d.get("params") or {}
    with open(p) as f:
        m = re.search(r"^params:\s*\{(.*)\}", f.read(), re.M)
    if not m:
        return None
    return {k.strip(): sc._scalar(v) for k, _, v in (kv.partition(":") for kv in m.group(1).split(",") if ":" in kv)}


def run_script(script, args):
    p = subprocess.run([sys.executable, os.path.join(os.path.dirname(os.path.abspath(__file__)), script), *map(str, args)],
                       capture_output=True, text=True)
    msg = (p.stdout + p.stderr).strip()
    return out(p.returncode if p.returncode in (PASS, FAIL) else UNKNOWN, msg)


def run_scope(sub, run_dir, thr):
    thermo = os.path.join(run_dir, "thermo.csv")
    pr = job_params(run_dir)
    if pr is None or not os.path.isfile(thermo):
        return out(UNKNOWN, f"{thermo} か job.yaml の params（PyYAML が無い場合は 1 行フロー形式）がない")
    ens = str(pr.get("ensemble", "")).upper()
    need = [k for k in ("temperature", "natoms", "ensemble", "units") if pr.get(k) in (None, "")]
    if need or pr["units"] not in UNITS:
        return out(UNKNOWN, f"params に {need or 'units=real|metal'} が必要")
    eunit, tunit = UNITS[pr["units"]]
    thr = [x for t in thr for x in ("--threshold", t)]
    if sub == "energy-drift":
        if ens != "NVE":
            return out(PASS, f"対象外（ensemble={ens}。NVE のみ）")
        return run_script("md_drift.py", [thermo, "--t-col", "Time", "--e-col", "TotEng", "--tunit", tunit, "--eunit", eunit,
                                          "--natoms", pr["natoms"], "--temp", pr["temperature"], *thr])
    if ens == "NVE":
        return out(PASS, "対象外（NVE）")
    return run_script("md_ensemble.py", [thermo, "--temp-col", "Temp", "--target-T", pr["temperature"],
                                         "--natoms", pr["natoms"], "--skip", 0.2, *thr])


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("subcmd", choices=["ff-provenance", "ff-range", "pair-coverage", "element-map", "topology",
                                       "net-charge", "h-timestep", "berendsen", "energy-drift", "ensemble"])
    ap.add_argument("dir")
    sc.add_threshold_args(ap)
    o = ap.parse_args()
    if not os.path.isdir(o.dir):
        sys.exit(out(UNKNOWN, f"ディレクトリがない: {o.dir}"))
    th = sc.load_thresholds(sc.locate(__file__, "thresholds.json"), None, o.threshold)
    if o.subcmd in ("ff-provenance", "ff-range"):
        meta, err = exp_meta(o.dir)
        sys.exit(err if err is not None else (eval_provenance if o.subcmd == "ff-provenance" else eval_range)(meta))
    if o.subcmd in ("energy-drift", "ensemble"):
        sys.exit(run_scope(o.subcmd, o.dir, o.threshold))
    m = job_model(o.dir)
    if o.subcmd == "berendsen":
        sys.exit(berendsen(o.dir, m))
    if m is None:
        sys.exit(out(UNKNOWN, f"LAMMPS 入力 (in.*) が {o.dir} にない（GROMACS は未対応）"))
    if o.subcmd == "h-timestep":
        sys.exit(h_timestep(m, th))
    if o.subcmd == "net-charge":
        sys.exit(net_charge(m, th))
    which = {"pair-coverage": ("pair",), "element-map": ("multi",), "topology": ("topology",)}[o.subcmd]
    sys.exit(ff.report_exit(ff.analyze(m, th, which)))


if __name__ == "__main__":
    main()
