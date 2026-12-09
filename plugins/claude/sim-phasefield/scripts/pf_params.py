#!/usr/bin/env python3
"""二重井戸モデルの物理値 <-> モデルパラメータ換算と安定 dt 上限。標準ライブラリのみ。

モデル（F = ∫ [f(φ) + κ/2 |∇φ|²] dV）
  dw01: f = m φ²(1-φ)²,   φ∈[0,1]  平衡 φ=0,1  障壁 f(1/2)=m/16
  dwpm: f = m/4 (1-φ²)²,  φ∈[-1,1] 平衡 φ=±1   障壁 f(0)=m/4
1D 平衡プロファイル（φ を [0,1] に正規化）: φ = 1/(1+exp(-a x)) = (1+tanh(a x/2))/2
  dw01: σ = κ a/6 = sqrt(2κm)/6,  m = κ a²/2   => κ = 6σ/a,  m = 3σa
  dwpm: a = 2b (φ=tanh(b x)), σ = 2m/(3b), κ = m/(2b²)  => m = 3σb/2, κ = 3σ/(4b)
幅の定義 (--width-def):
  tanh : φ=(1+tanh(x/W))/2 の W         (a = 2/W)
  slope: 1/max|φ'| （最大勾配幅）       (a = 4/W)
  P-Q  : φ が P% -> Q% (Q=100-P) の距離 (例 10-90: a = 2 ln9 / w)
"""
import argparse
import json
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import simcheck as sc  # noqa: E402


def a_from_width(w, wdef):
    if wdef == "tanh":
        return 2.0 / w
    if wdef == "slope":
        return 4.0 / w
    try:
        p, q = (float(s) for s in wdef.split("-"))
    except ValueError:
        sys.exit(f"--width-def が不正: {wdef}（tanh | slope | P-Q）")
    if not (0 < p < 50 and abs(p + q - 100) < 1e-9):
        sys.exit("P-Q は P<50, Q=100-P（例 10-90, 1-99）")
    return 2.0 * math.log((100 - p) / p) / w


def width_from_a(a, wdef):
    if wdef == "tanh":
        return 2.0 / a
    if wdef == "slope":
        return 4.0 / a
    p = float(wdef.split("-")[0])
    return 2.0 * math.log((100 - p) / p) / a


def to_model(model, sigma, a):
    """(sigma, a) -> (kappa, m)"""
    if model == "dw01":
        return 6.0 * sigma / a, 3.0 * sigma * a
    b = a / 2.0
    return 3.0 * sigma / (4.0 * b), 1.5 * sigma * b


def from_model(model, kappa, m):
    """(kappa, m) -> (sigma, a)"""
    if model == "dw01":
        return math.sqrt(2 * kappa * m) / 6.0, math.sqrt(2 * m / kappa)
    b = math.sqrt(m / (2 * kappa))
    return (4.0 / 3.0) * math.sqrt(kappa * m / 2.0), 2 * b


def dt_limits(args, kappa, m):
    out = {}
    d, dx = args.dim, args.dx
    lap = 4.0 * d / dx ** 2  # 中心差分ラプラシアンの最大固有値の絶対値
    fpp = 2.0 * m  # max f'' （φ=平衡値）。dw01・dwpm とも 2m
    if args.L is not None:
        out["AC_explicit"] = 2.0 / (args.L * (kappa * lap + fpp))
    if args.M is not None:
        out["CH_explicit"] = 2.0 / (args.M * (kappa * lap ** 2 + fpp * lap))
    if args.D is not None:
        out["diffusion_explicit"] = dx ** 2 / (2 * d * args.D)
    return out


def spinodal(model, kappa, m, M, c0):
    """dw01 のみ。f''(c0) = m(2-12c+12c²)。"""
    fpp = m * (2 - 12 * c0 + 12 * c0 ** 2)
    res = {"fpp_c0": fpp}
    if fpp >= 0:
        res["unstable"] = False
        return res
    km2 = -fpp / (2 * kappa)
    res.update(unstable=True, k_max=math.sqrt(km2), lambda_max=2 * math.pi / math.sqrt(km2),
               k_c=math.sqrt(-fpp / kappa), omega_max=M * fpp ** 2 / (4 * kappa) if M else None)
    return res


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--model", choices=["dw01", "dwpm"], default="dw01")
    ap.add_argument("--sigma", type=float, help="界面エネルギー [エネルギー/面積]")
    ap.add_argument("--width", type=float, help="界面幅（--width-def の定義）")
    ap.add_argument("--width-def", default="10-90", help="tanh | slope | P-Q（既定 10-90）")
    ap.add_argument("--kappa", type=float, help="逆変換: 勾配係数")
    ap.add_argument("--m", type=float, help="逆変換: 障壁係数 m")
    ap.add_argument("--dx", type=float, help="格子幅（W/Δx と dt 上限を出す）")
    ap.add_argument("--dim", type=int, default=2, choices=[1, 2, 3])
    ap.add_argument("--L", type=float, help="Allen-Cahn 緩和係数（dφ/dt = -L δF/δφ）")
    ap.add_argument("--M", type=float, help="Cahn-Hilliard モビリティ")
    ap.add_argument("--D", type=float, help="拡散係数（陽解法の拡散安定限界）")
    ap.add_argument("--c0", type=float, help="スピノーダル解析の平均組成（dw01, 要 --M）")
    ap.add_argument("--dt", type=float, help="採用する Δt（陽解法の上限に対する余裕 Δt/Δt_crit を判定）")
    ap.add_argument("--json", action="store_true")
    sc.add_threshold_args(ap)
    a = ap.parse_args(argv)

    if a.sigma is not None and a.width is not None:
        aa = a_from_width(a.width, a.width_def)
        kappa, m = to_model(a.model, a.sigma, aa)
        sigma = a.sigma
    elif a.kappa is not None and a.m is not None:
        kappa, m = a.kappa, a.m
        sigma, aa = from_model(a.model, kappa, m)
    else:
        ap.error("--sigma と --width、または --kappa と --m を指定")

    barrier = m / 16 if a.model == "dw01" else m / 4
    widths = {k: width_from_a(aa, k) for k in ("tanh", "slope", "10-90", "1-99")}
    res = {"model": a.model, "sigma": sigma, "kappa": kappa, "m": m, "barrier": barrier, "widths": widths}
    if a.dx:
        res["points_per_width"] = {k: v / a.dx for k, v in widths.items()}
        res["dt_limits"] = dt_limits(a, kappa, m)
        if a.L is not None:
            res["interface_mobility"] = a.L * kappa / sigma  # V = μ σ H（曲率駆動, AC）
    th = sc.load_thresholds(sc.locate(__file__, "thresholds.json"), None, a.threshold)
    if a.dx:
        cells = res["points_per_width"]["10-90"]
        res["checks"] = {"interface_cells_10_90": cells, "interface_cells_min": th["V2.interface_cells_min"],
                         "interface_cells_ok": cells >= th["V2.interface_cells_min"]}
        if a.dt and res["dt_limits"]:
            margin = a.dt / min(res["dt_limits"].values())
            res["checks"].update(dt_margin=margin, dt_margin_max=th["V1.dt_margin_max"],
                                 dt_margin_ok=margin <= th["V1.dt_margin_max"])
    if a.c0 is not None:
        if a.model != "dw01" or not a.M:
            ap.error("--c0 は --model dw01 と --M が必要")
        res["spinodal"] = spinodal(a.model, kappa, m, a.M, a.c0)

    if a.json:
        print(json.dumps(res, indent=2, ensure_ascii=False))
        return 0
    print(f"model={a.model}  sigma={sigma:.6g}  kappa={kappa:.6g}  m={m:.6g}  障壁高さ={barrier:.6g}")
    print("界面幅: " + "  ".join(f"{k}={v:.6g}" for k, v in widths.items()))
    if "points_per_width" in res:
        print("幅内格子点数 (W/dx): " + "  ".join(f"{k}={v:.3g}" for k, v in res["points_per_width"].items())
              + "   ← 目安: 10-90 幅で 4-5 点以上（要 V2 で確認）")
        for k, v in res["dt_limits"].items():
            print(f"dt 上限（前進オイラー・線形安定性）{k}: {v:.6g}")
        if "interface_mobility" in res:
            print(f"界面モビリティ μ = L·kappa/sigma = {res['interface_mobility']:.6g}")
    if "checks" in res:
        c = res["checks"]
        print(f"判定: 10-90 幅内格子点数 {c['interface_cells_10_90']:.3g} {'>=' if c['interface_cells_ok'] else '<'} "
              f"{c['interface_cells_min']}（{th.fmt('V2.interface_cells_min')}）")
        if "dt_margin" in c:
            print(f"判定: Δt/Δt_crit = {c['dt_margin']:.3g} {'<=' if c['dt_margin_ok'] else '>'} {c['dt_margin_max']}（{th.fmt('V1.dt_margin_max')}）")
    if "spinodal" in res:
        s = res["spinodal"]
        if s["unstable"]:
            print(f"スピノーダル域: f''(c0)={s['fpp_c0']:.6g}  k_max={s['k_max']:.6g}  λ_max={s['lambda_max']:.6g}  "
                  f"k_c={s['k_c']:.6g}  ω_max={s['omega_max']:.6g}")
        else:
            print(f"c0 はスピノーダル外: f''(c0)={s['fpp_c0']:.6g} >= 0")
    return 0


if __name__ == "__main__":
    sys.exit(main())
