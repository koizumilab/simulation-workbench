#!/usr/bin/env python3
"""材料定数と最小粒径から Rayleigh 臨界時間・Hertz 衝突時間・推奨 Δt を計算する。

  uv run python scripts/dem_timestep.py --E 1e8 --nu 0.25 --rho 2500 --rmin 1e-3 --v 1.0

式（SI）:
  G = E / (2(1+nu))
  Δt_R = π R sqrt(rho/G) / (0.1631 nu + 0.8766)          （Rayleigh 臨界時間, R=最小粒子半径）
  Hertz 衝突時間 t_c = 2.87 (m*^2 / (R* E*^2 v))^(1/5)    （同材料の球同士, v=最大衝突速度）
    1/m* = 1/m1 + 1/m2,  1/R* = 1/R1 + 1/R2,  E* = E / (2(1-nu^2))
  Hertz 最大重なり δmax = (15 m* v^2 / (16 E* sqrt(R*)))^(2/5)
  線形ばね（--kn 指定時）: t_c = π sqrt(m*/kn)（減衰なし）
推奨 Δt = min(frac·Δt_R, t_c/nres)。
"""
import argparse
import json
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import simcheck as sc  # noqa: E402


def shear_modulus(E, nu):
    return E / (2.0 * (1.0 + nu))


def rayleigh_dt(E, nu, rho, R):
    G = shear_modulus(E, nu)
    return math.pi * R * math.sqrt(rho / G) / (0.1631 * nu + 0.8766)


def sphere_mass(rho, R):
    return 4.0 / 3.0 * math.pi * R ** 3 * rho


def reduced(a, b):
    return a * b / (a + b)


def hertz_tc(E, nu, rho, R1, R2, v):
    Es = E / (2.0 * (1.0 - nu ** 2))
    ms = reduced(sphere_mass(rho, R1), sphere_mass(rho, R2))
    Rs = reduced(R1, R2)
    return 2.87 * (ms ** 2 / (Rs * Es ** 2 * v)) ** 0.2


def hertz_delta_max(E, nu, rho, R1, R2, v):
    Es = E / (2.0 * (1.0 - nu ** 2))
    ms = reduced(sphere_mass(rho, R1), sphere_mass(rho, R2))
    Rs = reduced(R1, R2)
    return (15.0 * ms * v ** 2 / (16.0 * Es * math.sqrt(Rs))) ** 0.4


def linear_tc(rho, R1, R2, kn):
    ms = reduced(sphere_mass(rho, R1), sphere_mass(rho, R2))
    return math.pi * math.sqrt(ms / kn)


def compute(a):
    out = {"rmin": a.rmin, "G": shear_modulus(a.E, a.nu)}
    dtr = rayleigh_dt(a.E, a.nu, a.rho, a.rmin)
    out["dt_rayleigh"] = dtr
    cands = {"rayleigh": a.frac * dtr}
    if a.v:
        out["hertz_tc_minmin"] = hertz_tc(a.E, a.nu, a.rho, a.rmin, a.rmin, a.v)
        out["hertz_delta_max"] = hertz_delta_max(a.E, a.nu, a.rho, a.rmin, a.rmin, a.v)
        out["hertz_delta_max_over_dmin"] = out["hertz_delta_max"] / (2 * a.rmin)
        cands["hertz"] = out["hertz_tc_minmin"] / a.nres
        if a.rmax:
            out["hertz_tc_minmax"] = hertz_tc(a.E, a.nu, a.rho, a.rmin, a.rmax, a.v)
    if a.kn:
        out["linear_tc_minmin"] = linear_tc(a.rho, a.rmin, a.rmin, a.kn)
        cands["linear"] = out["linear_tc_minmin"] / a.nres
    out["dt_candidates"] = cands
    key = min(cands, key=cands.get)
    out["dt_recommended"] = cands[key]
    out["limited_by"] = key
    if a.dt:
        out["dt_given"] = a.dt
        out["dt_over_rayleigh"] = a.dt / dtr
        if "hertz_tc_minmin" in out:
            out["steps_per_hertz_contact"] = out["hertz_tc_minmin"] / a.dt
        out["dt_ok"] = all(a.dt <= c * (1 + 1e-9) for c in cands.values())
    return out


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--E", type=float, required=True, help="ヤング率 [Pa]（剛性スケーリング後の値）")
    p.add_argument("--nu", type=float, required=True, help="ポアソン比")
    p.add_argument("--rho", type=float, required=True, help="密度 [kg/m3]")
    p.add_argument("--rmin", type=float, required=True, help="最小粒子半径 [m]")
    p.add_argument("--rmax", type=float, help="最大粒子半径 [m]（異径接触の t_c 参考値）")
    p.add_argument("--v", type=float, help="最大衝突速度 [m/s]（落下 sqrt(2gH)、せん断速度など）")
    p.add_argument("--kn", type=float, help="線形ばね定数 [N/m]")
    p.add_argument("--frac", type=float, help="Rayleigh 比の上限（既定: thresholds.json V1.dt_rayleigh_frac）")
    p.add_argument("--nres", type=float, help="衝突時間あたり最小ステップ数（既定: thresholds.json V1.hertz_steps_min）")
    p.add_argument("--dt", type=float, help="使用予定の Δt [s]（判定する）")
    p.add_argument("--json", action="store_true")
    sc.add_threshold_args(p)
    a = p.parse_args(argv)
    th = sc.load_thresholds(sc.locate(__file__, "thresholds.json"), None, a.threshold)
    a.frac = a.frac if a.frac is not None else th["V1.dt_rayleigh_frac"]
    a.nres = a.nres if a.nres is not None else th["V1.hertz_steps_min"]
    if min(a.E, a.rho, a.rmin) <= 0 or not -1 < a.nu < 0.5:
        sc.bad_input("入力が不正（E, rho, rmin > 0 かつ -1 < nu < 0.5）")
    out = compute(a)
    if a.json:
        print(json.dumps(out, indent=2))
        return 1 if out.get("dt_ok") is False else 0
    print(f"G = {out['G']:.6g} Pa")
    print(f"Δt_Rayleigh = {out['dt_rayleigh']:.6g} s  (R_min={a.rmin:g})")
    if "hertz_tc_minmin" in out:
        print(f"Hertz t_c(min-min, v={a.v:g}) = {out['hertz_tc_minmin']:.6g} s")
        if "hertz_tc_minmax" in out:
            print(f"Hertz t_c(min-max) = {out['hertz_tc_minmax']:.6g} s")
        print(f"Hertz δmax = {out['hertz_delta_max']:.6g} m  (δmax/d_min = {out['hertz_delta_max_over_dmin']:.3g})")
    if "linear_tc_minmin" in out:
        print(f"線形ばね t_c = {out['linear_tc_minmin']:.6g} s")
    print("候補: " + ", ".join(f"{k}={v:.4g}" for k, v in out["dt_candidates"].items()))
    print(f"推奨 Δt = {out['dt_recommended']:.4g} s  (律速: {out['limited_by']}, frac={a.frac}, nres={a.nres:g})")
    if a.dt:
        print(f"指定 Δt = {a.dt:g} s → Δt/Δt_R = {out['dt_over_rayleigh']:.3g}"
              + (f", t_c/Δt = {out['steps_per_hertz_contact']:.1f}" if "steps_per_hertz_contact" in out else "")
              + f" → {'OK' if out['dt_ok'] else 'NG（推奨超過）'}")
    return 1 if out.get("dt_ok") is False else 0


if __name__ == "__main__":
    sys.exit(main())
