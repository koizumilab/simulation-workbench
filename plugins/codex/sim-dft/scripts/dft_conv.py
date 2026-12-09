#!/usr/bin/env python3
"""複数 run から収束試験の CSV を作る（simwb.py conv に渡せる形）。

使い方:
  uv run python scripts/dft_conv.py --x ENCUT jobs/*/runs/1 > analysis/verification/encut.csv
  uv run python ../scripts/simwb.py conv analysis/verification/encut.csv --x x --y energy_per_atom_eV --tol 0.001
--x: VASP は INCAR のキー（ENCUT, KSPACING, SIGMA ...）、QE は namelist のキー（ecutwfc, ecutrho, degauss ...）。
     'kmesh'（k 点数の積）/ 'kppa'（k 点数×原子数）も可。入力に無ければ job.yaml の params から探す。
列: label,x,energy_eV,energy_per_atom_eV,dE_vs_finest_meV_per_atom,max_force_eV_A,pressure_kbar,natoms,V0,V1
"""
import argparse
import csv
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import simcheck as sc  # noqa: E402
import dft_common as C  # noqa: E402
import dft_check  # noqa: E402


def get_x(run_dir, key, d):
    code = d["code"]
    inp = C.read_inputs(run_dir, code)
    k = key.lower()
    if k in ("kmesh", "kppa"):
        m = inp["kmesh"]
        if m:
            p = m[0] * m[1] * m[2]
            return p * (d.get("natoms") or 1) if k == "kppa" else p
        return None
    src = inp["incar"] if code == "vasp" else inp["qe"]
    v = src.get(key.upper() if code == "vasp" else k)
    if v is not None:
        try:
            return C.num(v.split()[0])
        except ValueError:
            return None
    jy = C.read(os.path.join(run_dir, "..", "..", "job.yaml"))
    if jy:
        m = re.search(r"\b%s\s*:\s*(%s)" % (re.escape(key), C.FLOAT), jy, re.I)
        if m:
            return C.num(m.group(1))
    return None


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("run_dirs", nargs="+")
    ap.add_argument("--x", required=True)
    ap.add_argument("--energy", choices=["sigma0", "free"], default="sigma0")
    ap.add_argument("--finest", choices=["max", "min"], default="max", help="最も細かい水準（ENCUT 等は max、KSPACING は min）")
    ap.add_argument("--qe-out")
    sc.add_threshold_args(ap)
    a = ap.parse_args()
    rows = []
    for rd in a.run_dirs:
        rd = rd.rstrip("/")
        v0, v1, _, _, d = dft_check.check_run(rd, dft_check.load_th(rd, a.threshold), a.qe_out, sc.classify_pbs(rd))
        if v0 is None:
            print("# skip（出力なし）: %s" % rd, file=sys.stderr)
            continue
        x = get_x(rd, a.x, d)
        e = C.energy_eV(d, "free" if a.energy == "free" else "auto")
        if x is None or e is None:
            print("# skip（x または energy を取得できない）: %s" % rd, file=sys.stderr)
            continue
        mx, _ = C.force_stats(d.get("forces"))
        n = d.get("natoms")
        par = os.path.dirname(os.path.abspath(rd))
        label = os.path.basename(os.path.dirname(par)) if os.path.basename(par) == "runs" else os.path.basename(rd)
        rows.append({"label": label,
                     "x": x, "energy_eV": e, "energy_per_atom_eV": e / n if n else "",
                     "max_force_eV_A": "" if mx is None else mx,
                     "pressure_kbar": "" if d.get("pressure_kbar") is None else d["pressure_kbar"],
                     "natoms": n or "", "V0": v0.verdict, "V1": v1.verdict})
        if v0.verdict != "pass" or v1.verdict != "pass":
            print("# 警告: V0/V1 が pass でない run は収束判定に使わない: %s" % rd, file=sys.stderr)
    if not rows:
        print("有効な run なし", file=sys.stderr)
        return 2
    rows.sort(key=lambda r: r["x"])
    fin = rows[-1] if a.finest == "max" else rows[0]
    for r in rows:
        r["dE_vs_finest_meV_per_atom"] = (
            (r["energy_per_atom_eV"] - fin["energy_per_atom_eV"]) * 1000 if r["energy_per_atom_eV"] != "" and fin["energy_per_atom_eV"] != "" else "")
    cols = ["label", "x", "energy_eV", "energy_per_atom_eV", "dE_vs_finest_meV_per_atom", "max_force_eV_A", "pressure_kbar", "natoms", "V0", "V1"]
    w = csv.DictWriter(sys.stdout, fieldnames=cols, lineterminator="\n")
    w.writeheader()
    for r in rows:
        w.writerow({k: ("%.10g" % v if isinstance(v, float) else v) for k, v in ((c, r[c]) for c in cols)})
    return 0


if __name__ == "__main__":
    sys.exit(main())
