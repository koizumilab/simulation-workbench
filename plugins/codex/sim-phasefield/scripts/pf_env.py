#!/usr/bin/env python3
"""simenv.py の Phase Field（MICRESS / MOOSE）固有 probe。直接実行はせず simenv.py が読み込む。読み取りのみ。

MICRESS は商用でインストールしない。実行ファイル名・version・ライセンスの確認方法は不明のため、
PATH 上の候補名（名前に micress を含む）と環境変数の存在のみ記録し、残りは手で確認する。
"""
import glob
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

ENV_VARS = ["MOOSE_DIR", "LM_LICENSE_FILE", "OMP_NUM_THREADS"]


def path_contains(sub, path_env, limit=10):
    """PATH 上で名前に sub（大文字小文字無視）を含む実行ファイル。"""
    found = []
    for d in path_env.split(os.pathsep):
        try:
            names = os.listdir(d) if d else []
        except OSError:
            continue
        for n in sorted(names):
            p = os.path.join(d, n)
            if sub in n.lower() and os.path.isfile(p) and os.access(p, os.X_OK) and p not in found:
                found.append(p)
    return found[:limit]


def env_presence(environ, names=ENV_VARS):
    return {n: ("set" if environ.get(n) else "unset") for n in names}


def probe(info, args):
    pe = os.environ.get("PATH", "")
    moose = []
    for d in [os.path.join(p, "bin") for p in args.prefix] + [p for p in pe.split(os.pathsep) if p]:
        moose += [p for p in sorted(glob.glob(os.path.join(d, "*-opt"))) if os.path.isfile(p)]
    info["pf"] = {
        "micress_candidates": path_contains("micress", pe) or "not found",
        "moose_apps": moose[:10] or "not found",
        "env": env_presence(os.environ),
        "note": "MICRESS の version・ライセンス・MPI/OpenMP・GPU 有無は手で確認（要確認）",
    }
