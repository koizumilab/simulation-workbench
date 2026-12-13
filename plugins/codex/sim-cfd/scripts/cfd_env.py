#!/usr/bin/env python3
"""simenv.py の CFD（FLOW-3D / OpenFOAM / Fluent）固有 probe。直接実行はせず simenv.py が読み込む。読み取りのみ。

FLOW-3D・Fluent は商用でインストールしない。実行ファイル名・ライセンスサーバの確認方法はサイト依存のため、
PATH 上の候補名と環境変数の存在のみ記録し、残りは `unknown`（手で確認）とする。
"""
import os
import shutil
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

ENV_VARS = ["WM_PROJECT_VERSION", "FOAM_APPBIN", "ANSYSLMD_LICENSE_FILE", "LM_LICENSE_FILE", "OMP_NUM_THREADS"]


def path_matches(prefix, path_env, limit=10):
    """PATH 上で名前が prefix（大文字小文字無視）で始まる実行ファイル。"""
    found = []
    for d in path_env.split(os.pathsep):
        try:
            names = os.listdir(d) if d else []
        except OSError:
            continue
        for n in sorted(names):
            p = os.path.join(d, n)
            if n.lower().startswith(prefix) and os.access(p, os.X_OK) and os.path.isfile(p) and p not in found:
                found.append(p)
    return found[:limit]


def env_info(environ, names=ENV_VARS):
    """WM_PROJECT_VERSION だけは値（OpenFOAM の version）を出す。他は存在のみ。"""
    out = {n: ("set" if environ.get(n) else "unset") for n in names}
    if environ.get("WM_PROJECT_VERSION"):
        out["WM_PROJECT_VERSION"] = environ["WM_PROJECT_VERSION"]
    return out


def probe(info, args):
    pe = os.environ.get("PATH", "")
    info["cfd"] = {
        "flow3d_candidates": path_matches("flow3d", pe) or "not found",
        "openfoam": {"simpleFoam": shutil.which("simpleFoam") or "not found", "interFoam": shutil.which("interFoam") or "not found"},
        "fluent": shutil.which("fluent") or "not found",
        "env": env_info(os.environ),
        "note": "FLOW-3D の version・GPU ソルバー有無・ライセンスサーバは手で確認（要確認）。OpenFOAM は WM_PROJECT_VERSION（ESI/Foundation で意味が違う）",
    }
