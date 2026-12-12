#!/usr/bin/env python3
"""simenv.py の CA（ExaCA/Kokkos）固有 probe。直接実行はせず simenv.py が読み込む。"""
import os
import re
import shutil

# compute capability → Kokkos_ARCH_*（Kokkos の version で増える。下限は KOKKOS_MIN）
ARCH = {"6.0": "PASCAL60", "6.1": "PASCAL61", "7.0": "VOLTA70", "7.2": "VOLTA72", "7.5": "TURING75",
        "8.0": "AMPERE80", "8.6": "AMPERE86", "8.7": "AMPERE87", "8.9": "ADA89", "9.0": "HOPPER90", "10.0": "BLACKWELL100", "12.0": "BLACKWELL120"}
# Kokkos CHANGELOG（develop）から読んだ追加 version。AMPERE87 のみ識別子が CHANGELOG に明記。ADA89・HOPPER90・BLACKWELL100 は
# 「Ada/Hopper/Blackwell 対応追加」の記述からの推定。BLACKWELL120 は追加 version を確認できず（要確認）。公式ドキュメントの arch 一覧は未確認
KOKKOS_MIN = {"HOPPER90": "4.0.00", "ADA89": "4.0.01", "AMPERE87": "4.7.00", "BLACKWELL100": "4.6.01"}


def parse_cmake_cache(text):
    """CMakeCache.txt → 有効な Kokkos_ENABLE_* / Kokkos_ARCH_*、ビルド型、prefix。"""
    on = sorted(m.group(1) for m in re.finditer(r"^(Kokkos_(?:ENABLE|ARCH)_\w+):\w+=ON$", text, re.M))
    pre = re.search(r"^CMAKE_INSTALL_PREFIX:\w+=(.+)$", text, re.M)
    bt = re.search(r"^CMAKE_BUILD_TYPE:\w+=(.*)$", text, re.M)
    return {"kokkos_on": on, "install_prefix": pre.group(1) if pre else "unknown", "build_type": bt.group(1) if bt else "unknown"}


def probe(info, args):
    caps = [g["compute_cap"] for g in info.get("gpu", {}).get("detected_here", []) if isinstance(g, dict)]
    arch = sorted({ARCH.get(c, f"unknown({c})") for c in caps})
    ca = {"kokkos_arch_candidates": arch,
          "kokkos_min_version": {a: KOKKOS_MIN.get(a, "unknown") for a in arch}}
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
