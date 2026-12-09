#!/usr/bin/env python3
"""VASP / QE の run ディレクトリから QoI（最終エネルギー・力・応力・磁気モーメント等）を JSON で出力する。

使い方: uv run python scripts/dft_extract.py jobs/<job>/runs/<n> [--energy sigma0|free]
エネルギーは eV。力 eV/A。応力 kbar（VASP: XX YY ZZ XY YZ ZX の順 / QE: 同順に並べ替え）。
"""
import argparse
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import dft_common as C  # noqa: E402


def extract(run_dir, energy="sigma0", qe_out=None):
    d = C.parse_run(run_dir, qe_out)
    if not d.get("has_output"):
        return None
    mx, net = C.force_stats(d.get("forces"))
    e = C.energy_eV(d, "free" if energy == "free" else "auto")
    n = d.get("natoms")
    q = {
        "code": d["code"], "natoms": n,
        "energy_eV": e, "energy_per_atom_eV": e / n if (e is not None and n) else None,
        "energy_kind": ("free(TOTEN)" if energy == "free" else "sigma->0") if d["code"] == "vasp" else "QE total energy (smearing -TS 含む)",
        "max_force_eV_A": mx, "net_force_eV_A": net,
        "stress_kbar": d.get("stress_kbar"), "pressure_kbar": d.get("pressure_kbar"),
        "volume_A3": d.get("volume_A3"), "magmom_total": d.get("magmom_total"),
        "volume_per_atom_A3": d["volume_A3"] / n if (d.get("volume_A3") is not None and n) else None,
    }
    if d["code"] == "vasp":
        q["energy_free_eV"] = d.get("e_free")
        q["energy_sigma0_eV"] = d.get("e_sigma0")
        q["ionic_steps"] = d.get("n_toten")
        q["scf_iters_per_step"] = d.get("scf_iters")
    else:
        q["ionic_steps"] = d.get("n_scf_done")
        q["enthalpy_final_eV"] = d.get("enthalpy_final")
    return q


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("run_dir")
    ap.add_argument("--energy", choices=["sigma0", "free"], default="sigma0", help="VASP のエネルギー定義（既定 sigma0）")
    ap.add_argument("--qe-out")
    ap.add_argument("--csv", action="store_true", help="スカラー量を 1 行 CSV で出力（ガードレールの phys.* が読む runs/<n>/qoi.csv 用: `> runs/<n>/qoi.csv`）")
    a = ap.parse_args()
    q = extract(a.run_dir, a.energy, a.qe_out)
    if q is None:
        print("出力を検出できない: %s" % a.run_dir, file=sys.stderr)
        return 2
    if a.csv:
        cols = [k for k, v in q.items() if not isinstance(v, (list, dict, str)) or v is None]
        print(",".join(cols))
        print(",".join("" if q[c] is None else "%.10g" % q[c] if isinstance(q[c], float) else str(q[c]) for c in cols))
        return 0
    print(json.dumps(q, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
