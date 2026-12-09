#!/usr/bin/env python3
"""ガードレール（guardrails.json）の判定スクリプト。exit 0=pass, 1=fail, 2=入力不正（判定不能 = unknown）。stdout に根拠 1 行以上。

  cfd_guard.py output-interval <run_dir>   熱履歴 runs/<n>/thermal/*.csv（時刻, 温度）の出力間隔が液相線→固相線の区間を
                                           V5.thermal_output_samples_min 点以上で捉えているか
  cfd_guard.py full-history   <run_dir>    熱履歴が凝固完了（末尾 < 固相線）まで・溶融前から記録され、溶融回数 ≥ job.yaml の passes か
  cfd_guard.py thermal-meta   <run_dir>    runs/<n>/thermal/meta.yaml に座標系・時間原点・単位・物性データ参照があるか
  cfd_guard.py diffusion      <job_dir>    job.yaml params.dt・mesh_size と metadata の fluid(rho,cp,k) から拡散数を V1.diffusion_number_max/dim で判定
  cfd_guard.py exp-verdict    <exp_dir> --level V2   metadata.yaml verification.exp_level.<level> の verdict が pass|n/a か
液相線/固相線は metadata.yaml の system.fluid.liquidus / solidus（K）、または --liquidus / --solidus。
"""
import argparse
import glob
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import simcheck as sc  # noqa: E402
from cfd_common import flat_number, flat_value, series  # noqa: E402
from cfd_thermal import crossings, thermal_history  # noqa: E402

META_KEYS = ("coordinate_system", "time_origin", "time_unit", "temperature_unit", "length_unit", "properties_ref")


def result(ok, msg):
    print(msg)
    sys.exit(0 if ok else 1)


def thermal_files(run_dir):
    if not os.path.isdir(run_dir):
        sc.bad_input(f"run_dir がない: {run_dir}")
    fs = sorted(glob.glob(os.path.join(run_dir, "thermal", "*.csv")))
    if not fs:
        sc.bad_input(f"熱履歴がない: {run_dir}/thermal/*.csv（時刻, 温度の 2 列以上）")
    return fs


def liq_sol(a, run_dir):
    md = sc.find_metadata(run_dir)
    liq = a.liquidus if a.liquidus is not None else (flat_number(md, "liquidus") if md else None)
    sol = a.solidus if a.solidus is not None else (flat_number(md, "solidus") if md else None)
    if liq is None or sol is None:
        sc.bad_input("液相線/固相線が不明: metadata.yaml の system.fluid.liquidus/solidus か --liquidus/--solidus")
    return liq, sol


def cmd_output_interval(a):
    liq, sol = liq_sol(a, a.dir)
    th = sc.load_thresholds(sc.locate(__file__, "thresholds.json"), sc.find_metadata(a.dir), a.threshold)
    need, bad, ev = th["V5.thermal_output_samples_min"], [], []
    for f in thermal_files(a.dir):
        t, T = series(f, a.col)
        if len(t) < 3:
            sc.bad_input(f"データ点が少ない: {f}")
        h = thermal_history(t, T, liq, sol)
        if h["t_liq"] is None or h["t_sol"] is None:
            sc.bad_input(f"{os.path.basename(f)}: 降温での液相線→固相線通過がなく判定不能")
        n = sum(1 for x in t if h["t_liq"] <= x <= h["t_sol"])
        ev.append(f"{os.path.basename(f)}: 凝固区間 {h['t_sol'] - h['t_liq']:.4g}s に {n} 点")
        if n < need:
            bad.append(os.path.basename(f))
    result(not bad, "; ".join(ev) + f"; 必要 {need:g} 点以上 [{th.fmt('V5.thermal_output_samples_min')}]"
           + (f"。不足: {','.join(bad)}（出力間隔を細かく）" if bad else ""))


def cmd_full_history(a):
    liq, sol = liq_sol(a, a.dir)
    job_yaml = os.path.join(a.dir, "..", "..", "job.yaml")
    passes = flat_number(job_yaml, "passes")
    bad, ev = [], []
    for f in thermal_files(a.dir):
        t, T = series(f, a.col)
        name = os.path.basename(f)
        nmelt = sum(1 for c in crossings(t, T, liq) if c[1] > 0)
        ev.append(f"{name}: T0={T[0]:g}, T_end={T[-1]:g}, 溶融回数={nmelt}")
        if T[-1] >= sol:
            bad.append(f"{name}: 末尾 T={T[-1]:g} >= 固相線（凝固完了前で切れている）")
        if T[0] >= liq:
            bad.append(f"{name}: 先頭 T={T[0]:g} >= 液相線（溶融開始後から記録）")
        if passes and nmelt < passes:
            bad.append(f"{name}: 溶融回数 {nmelt} < passes {passes:g}（再溶融の履歴が欠落）")
    result(not bad, "; ".join(ev) + (" / " + "; ".join(bad) if bad else ""))


def cmd_thermal_meta(a):
    thermal_files(a.dir)
    p = os.path.join(a.dir, "thermal", "meta.yaml")
    if not os.path.isfile(p):
        result(False, f"{p} がない（{', '.join(META_KEYS)} を記録）")
    miss = [k for k in META_KEYS if not flat_value(p, k)]
    result(not miss, f"{p}: " + (f"未記入 {','.join(miss)}" if miss else "必須キーあり"))


def cmd_diffusion(a):
    if not os.path.isdir(a.dir):
        sc.bad_input(f"job_dir がない: {a.dir}")
    jy, md = os.path.join(a.dir, "job.yaml"), os.path.join(a.dir, "..", "..", "metadata.yaml")
    dt, dx = flat_number(jy, "dt"), flat_number(jy, "mesh_size")
    rho, cp, k = (flat_number(md, x) for x in ("rho", "cp", "k"))
    if None in (dt, dx, rho, cp, k):
        sc.bad_input("dt, mesh_size（job.yaml params）と rho, cp, k（metadata.yaml system.fluid）が必要（適応刻みのコードは未指定のため判定不能）")
    th = sc.load_thresholds(sc.locate(__file__, "thresholds.json"), md if os.path.isfile(md) else None, a.threshold)
    lim = th["V1.diffusion_number_max"] / a.dim
    fo = k / (rho * cp) * dt / dx ** 2
    result(fo <= lim, f"Fo={fo:.4g}, 上限 {lim:g}（{th.fmt('V1.diffusion_number_max')} / dim={a.dim}。陽的に扱う場合のみ意味を持つ）")


def cmd_exp_verdict(a):
    md = os.path.join(a.dir, "metadata.yaml")
    if not os.path.isfile(md):
        sc.bad_input(f"metadata.yaml がない: {md}")
    with open(md, errors="replace") as f:
        m = re.search(r"^\s*" + re.escape(a.level) + r":\s*\{?\s*verdict:\s*(pass|fail|n/a|unknown)", f.read(), re.M)
    if not m:
        result(False, f"verification.exp_level.{a.level} の verdict が未記録")
    result(m.group(1) in ("pass", "n/a"), f"exp_level.{a.level}: {m.group(1)}")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name, fn in (("output-interval", cmd_output_interval), ("full-history", cmd_full_history),
                     ("thermal-meta", cmd_thermal_meta), ("diffusion", cmd_diffusion), ("exp-verdict", cmd_exp_verdict)):
        p = sub.add_parser(name)
        p.add_argument("dir")
        p.set_defaults(fn=fn)
        if name in ("output-interval", "full-history"):
            p.add_argument("--col", default="1")
            p.add_argument("--liquidus", type=float)
            p.add_argument("--solidus", type=float)
        if name in ("output-interval", "diffusion"):
            sc.add_threshold_args(p)
        if name == "diffusion":
            p.add_argument("--dim", type=int, choices=(1, 2, 3), default=3)
        if name == "exp-verdict":
            p.add_argument("--level", default="V2")
    a = ap.parse_args()
    a.fn(a)


if __name__ == "__main__":
    main()
