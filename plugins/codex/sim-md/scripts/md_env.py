#!/usr/bin/env python3
"""simenv.py の MD（LAMMPS / GROMACS）固有 probe。直接実行はせず simenv.py が読み込む。読み取りのみ。"""
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import simenv  # noqa: E402
import simlammps  # noqa: E402

LAMMPS_EXE = ["lmp", "lmp_mpi", "lmp_serial", "lmp_kokkos_cuda_mpi", "lmp_gpu"]
GMX_EXE = ["gmx", "gmx_mpi"]
WANT = ["GPU", "KOKKOS", "MANYBODY", "KSPACE", "MPI"]


def parse_gmx_version(text):
    """`gmx --version` の出力 → version・精度・MPI・GPU support・SIMD。"""
    def g(label):
        m = re.search(rf"^{label}:\s*(.+)$", text, re.M)
        return m.group(1).strip() if m else "unknown"
    return {"version": g("GROMACS version"), "precision": g("Precision"), "mpi": g("MPI library"),
            "gpu_support": g("GPU support"), "simd": g("SIMD instructions")}


def probe(info, args):
    md = {}
    for name in LAMMPS_EXE:
        t = simenv.tool_info(name, "-h")
        if t:
            out, _ = simenv.run([t["path"], "-h"])
            md.setdefault("lammps", []).append({"name": name, "path": t["path"], **simlammps.parse_lammps_help(out or "", WANT)})
    if "lammps" not in md:
        md["lammps"] = "not found"
    for name in GMX_EXE:
        t = simenv.tool_info(name, "--version")
        if t:
            out, _ = simenv.run([t["path"], "--version"])
            md.setdefault("gromacs", []).append({"name": name, "path": t["path"], **parse_gmx_version(out or "")})
    if "gromacs" not in md:
        md["gromacs"] = "not found"
    md["note"] = "GPU/KOKKOS の有無は実行ファイルごと（ビルドが別）。GROMACS の GPU は gpu_support を見る"
    info["md"] = md
