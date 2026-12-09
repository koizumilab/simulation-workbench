#!/usr/bin/env python3
"""DEM スクリプト共通: 記録（metadata/job.yaml）の読み込み、KE 比、CSV 書き出し。LAMMPS / LIGGGHTS ログ解析は lib/lammps の simlammps.py。"""
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import simcheck as sc  # noqa: E402

from simlammps import find_log, detect_code, parse_log, column, classify_app  # noqa: E402,F401  LAMMPS ログ解析は lib/lammps


# ---------- 記録（metadata.yaml / job.yaml）の読み込み ----------
def load_yaml_lite(path):
    """YAML を dict で読む（無い/読めなければ {}）。実体は simcheck.load_yaml。"""
    d = sc._load_yaml(path) if path and os.path.isfile(path) else None
    return d or {}


def read_meta(exp_dir):
    return load_yaml_lite(os.path.join(exp_dir, "metadata.yaml"))


def read_params(job_dir):
    """job の有効 params = metadata design.fixed < job.yaml params（＋ job.yaml seed）。"""
    exp_dir = os.path.normpath(os.path.join(job_dir, "..", ".."))
    fixed = ((read_meta(exp_dir).get("design") or {}).get("fixed")) or {}
    job = load_yaml_lite(os.path.join(job_dir, "job.yaml"))
    p = dict(fixed if isinstance(fixed, dict) else {})
    p.update(job.get("params") or {})
    if job.get("seed") is not None:
        p.setdefault("seed", job["seed"])
    return p


def ke_ratio(info, th, ke_col, ref):
    """最終 KE / 基準エネルギー と V5.ke_ratio_max の比較。ref は数値、または thermo 列名。
    戻り値 (verdict, evidence, ratio)。基準が無い/0 は unknown。"""
    ke = column(info, ke_col)
    r = ref if isinstance(ref, (int, float)) else (column(info, ref) or [None])[-1] if ref else None
    if not ke or not r:
        return "unknown", f"列 {ke_col} が thermo に無い、または基準エネルギーが無い/0", None
    x = ke[-1] / r
    ok = x <= th["V5.ke_ratio_max"]
    return ("pass" if ok else "fail"), f"最終 KE/E_ref={x:.3g} {'<=' if ok else '>'} {th['V5.ke_ratio_max']:g}; {th.fmt('V5.ke_ratio_max')}", x


# ---------- 解析結果の CSV 書き出し（ガードレールの builtin 判定 phys.* が読む） ----------
def write_csv(path, header, rows):
    import csv
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    with open(path, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(header)
        w.writerows(rows)


from simlammps import thermo_rows  # noqa: E402,F401
