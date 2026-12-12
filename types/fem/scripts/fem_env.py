#!/usr/bin/env python3
"""simenv.py の FEM（MOOSE / CalculiX / Abaqus）固有 probe。直接実行はせず simenv.py が読み込む。読み取りのみ。

Abaqus は商用: 所在のみ（版・ライセンスは手で確認）。
"""
import glob
import os
import re
import shutil
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import simenv  # noqa: E402

ENV_VARS = ["MOOSE_DIR", "LM_LICENSE_FILE", "ABAQUSLM_LICENSE_FILE", "CCX_NPROC_EQUATION_SOLVER", "OMP_NUM_THREADS"]


def parse_ccx_version(text):
    m = re.search(r"CalculiX\s+Version\s+([\d.]+)", text or "", re.I)
    return m.group(1) if m else "unknown"


def env_presence(environ, names=ENV_VARS):
    return {n: ("set" if environ.get(n) else "unset") for n in names}


def moose_apps(dirs):
    """dirs の直下にある `*-opt` 実行ファイル（MOOSE アプリの慣習。要確認）。"""
    out = []
    for d in dirs:
        out += [p for p in sorted(glob.glob(os.path.join(d, "*-opt"))) if os.path.isfile(p)]
    return out


def probe(info, args):
    fem = {}
    ccx = shutil.which("ccx")
    if ccx:
        out, _ = simenv.run([ccx, "-v"])
        fem["calculix"] = {"path": ccx, "version": parse_ccx_version(out)}
    else:
        fem["calculix"] = "not found"
    apps = moose_apps([os.path.join(p, "bin") for p in args.prefix] + [p for p in os.environ.get("PATH", "").split(os.pathsep) if p])
    fem["moose_apps"] = apps[:10] or "not found"
    fem["abaqus"] = shutil.which("abaqus") or "not found"
    fem["env"] = env_presence(os.environ)
    fem["note"] = "MOOSE の版・ビルド（conda / ソース）、Abaqus の版・ライセンスは手で確認（setup.md）"
    info["fem"] = fem
