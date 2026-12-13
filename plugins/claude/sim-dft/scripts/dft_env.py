#!/usr/bin/env python3
"""simenv.py の DFT（VASP / Quantum ESPRESSO）固有 probe。直接実行はせず simenv.py が読み込む。読み取りのみ。

VASP・pw.x は引数なしで実行すると計算を始める／入力を待つため、version は調べず所在のみ記録する（version は手で確認）。
"""
import os
import shutil
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

VASP_EXE = ["vasp_std", "vasp_gam", "vasp_ncl", "vasp_gpu", "vasp_gpu_ncl"]
QE_EXE = ["pw.x", "ph.x", "pp.x"]
# 値は出さず存在のみ。VASP_PP_PATH / ESPRESSO_PSEUDO は慣習的な名前（要確認: 研究室の運用）
ENV_VARS = ["VASP_PP_PATH", "ESPRESSO_PSEUDO", "ESPRESSO_TMPDIR", "OMP_NUM_THREADS", "LM_LICENSE_FILE"]


def env_presence(environ, names=ENV_VARS):
    """環境変数の有無のみ（値は出さない）。"""
    return {n: ("set" if environ.get(n) else "unset") for n in names}


def find_exes(names, prefixes=()):
    found = {}
    for n in names:
        p = shutil.which(n)
        for d in prefixes:
            c = os.path.join(d, "bin", n)
            if not p and os.path.isfile(c):
                p = c
        found[n] = p or "not found"
    return found


def probe(info, args):
    prefixes = list(getattr(args, "prefix", []) or [])
    info["dft"] = {
        "vasp": find_exes(VASP_EXE, prefixes),
        "qe": find_exes(QE_EXE, prefixes),
        "env": env_presence(os.environ),
        "note": "version・GPU ビルドか（vasp_gpu = OpenACC ビルド）・MPI/OpenMP ビルドは手で確認（setup.md）。VASP_PP_PATH は ASE 等の慣習で VASP 本体は読まない（要確認）",
    }
