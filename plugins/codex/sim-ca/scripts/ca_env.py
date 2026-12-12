#!/usr/bin/env python3
"""simenv.py の CA（ExaCA/Kokkos）固有 probe。直接実行はせず simenv.py が読み込む。"""
import os
import re
import shutil

# compute capability → Kokkos_ARCH_*（Kokkos の版で増える。要確認）
ARCH = {"6.0": "PASCAL60", "6.1": "PASCAL61", "7.0": "VOLTA70", "7.2": "VOLTA72", "7.5": "TURING75",
        "8.0": "AMPERE80", "8.6": "AMPERE86", "8.7": "AMPERE87", "8.9": "ADA89", "9.0": "HOPPER90"}


def parse_cmake_cache(text):
    """CMakeCache.txt → 有効な Kokkos_ENABLE_* / Kokkos_ARCH_*、ビルド型、prefix。"""
    on = sorted(m.group(1) for m in re.finditer(r"^(Kokkos_(?:ENABLE|ARCH)_\w+):\w+=ON$", text, re.M))
    pre = re.search(r"^CMAKE_INSTALL_PREFIX:\w+=(.+)$", text, re.M)
    bt = re.search(r"^CMAKE_BUILD_TYPE:\w+=(.*)$", text, re.M)
    return {"kokkos_on": on, "install_prefix": pre.group(1) if pre else "unknown", "build_type": bt.group(1) if bt else "unknown"}


def probe(info, args):
    caps = [g["compute_cap"] for g in info.get("gpu", {}).get("detected_here", []) if isinstance(g, dict)]
    ca = {"kokkos_arch_candidates": sorted({ARCH.get(c, f"unknown({c})") for c in caps})}
    exe = shutil.which("ExaCA")
    for p in args.prefix:
        cand = os.path.join(p, "bin", "ExaCA")
        if os.path.isfile(cand):
            exe = exe or cand
    ca["exaca"] = exe or "not found"
    builds = []
    for d in args.build_dir:
        f = os.path.join(d, "CMakeCache.txt")
        if os.path.isfile(f):
            with open(f, errors="replace") as fh:
                builds.append({"dir": d, **parse_cmake_cache(fh.read())})
        else:
            builds.append({"dir": d, "note": "CMakeCache.txt が無い"})
    ca["builds"] = builds
    info["ca"] = ca
