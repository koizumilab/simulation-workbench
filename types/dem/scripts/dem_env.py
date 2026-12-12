#!/usr/bin/env python3
"""simenv.py の DEM（LAMMPS GRANULAR / LIGGGHTS / YADE）固有 probe。直接実行はせず simenv.py が読み込む。読み取りのみ。"""
import os
import shutil
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import simenv  # noqa: E402
import simlammps  # noqa: E402

LAMMPS_EXE = ["lmp", "lmp_mpi", "lmp_serial", "lmp_kokkos_cuda_mpi", "lmp_gpu"]
OTHER_EXE = {"liggghts": ["liggghts", "lmp_liggghts"], "yade": ["yade", "yade-batch"]}
WANT = ["GRANULAR", "GPU", "KOKKOS", "MPI"]


def probe(info, args):
    dem = {}
    for name in LAMMPS_EXE:
        t = simenv.tool_info(name, "-h")
        if t:
            out, _ = simenv.run([t["path"], "-h"])
            dem.setdefault("lammps", []).append({"name": name, "path": t["path"], **simlammps.parse_lammps_help(out or "", WANT)})
    if "lammps" not in dem:
        dem["lammps"] = "not found"
    for key, names in OTHER_EXE.items():
        # --version の有効性・副作用が未確認（yade-batch は起動を伴う恐れ）のため所在確認のみ
        dem[key] = next(({"name": n, "path": p} for n in names for p in [shutil.which(n)] if p), "not found")
    dem["note"] = "LIGGGHTS・YADE は所在のみ（version は手で確認）。GPU/KOKKOS の有無は実行ファイルごと。GRANULAR が無いと granular の pair/fix が使えない"
    info["dem"] = dem
