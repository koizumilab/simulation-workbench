#!/usr/bin/env python3
"""三軸/一軸圧縮の応力–ひずみ時系列（CSV）から強度 QoI を抽出する。

  uv run python scripts/dem_triaxial.py ss.csv --eps eps_a --s1 sigma_1 --s3 sigma_3 [--epsv eps_v]

符号は圧縮正（応力・ひずみとも）。出力:
  q = σ1−σ3、p = (σ1+2σ3)/3（軸対称）、sinφ = (σ1−σ3)/(σ1+σ3)
  ピーク q/p とその ε、ピーク摩擦角 φ_peak、残留（終端 --tail 割の平均）φ_res、
  E50（q=0.5 q_peak までの割線係数、σ3 一定の三軸前提）、
  最大体積膨張率 -dε_v/dε_a の最小値（ε_v = ε_a + 2ε_r, 圧縮正; 膨張で負）。
行の絞り込み（段ごと）が必要なら事前に CSV を分けておく。
注意: ダイレイタンシー角 ψ の換算は定義依存（要確認）。ここでは dε_v/dε_a のみ出す。
"""
import argparse
import math
import os
import statistics
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import simwb  # noqa: E402  列読み込み（load_series）


def load(path, cols):
    return {c: simwb.load_series(path, c) for c in cols if c}


def analyze(eps, s1, s3, epsv=None, tail=0.1, smooth=5):
    n = len(eps)
    q = [a - b for a, b in zip(s1, s3)]
    p = [(a + 2 * b) / 3 for a, b in zip(s1, s3)]
    sinphi = [(a - b) / (a + b) if (a + b) else 0.0 for a, b in zip(s1, s3)]
    k = max(range(n), key=lambda i: q[i] / p[i])
    r = {"n": n, "q_peak": q[k], "eps_peak": eps[k], "qp_peak": q[k] / p[k],
         "phi_peak_deg": math.degrees(math.asin(max(-1, min(1, sinphi[k]))))}
    t0 = int(n * (1 - tail))
    tl = sinphi[t0:] or sinphi[-1:]
    r["phi_res_deg"] = math.degrees(math.asin(max(-1, min(1, statistics.fmean(tl)))))
    half = 0.5 * q[k]
    for i in range(k + 1):
        if q[i] >= half and eps[i] > eps[0]:
            r["E50"] = (q[i] - q[0]) / (eps[i] - eps[0])
            break
    if epsv:
        w = max(1, smooth)
        best = None
        for i in range(0, n - w):
            de = eps[i + w] - eps[i]
            if de > 0:
                rate = (epsv[i + w] - epsv[i]) / de
                if best is None or rate < best[0]:
                    best = (rate, eps[i + w])
        if best:
            r["dev_dea_min"], r["eps_at_dilation"] = best
    return r


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("csv")
    p.add_argument("--eps", required=True)
    p.add_argument("--s1", required=True)
    p.add_argument("--s3", required=True)
    p.add_argument("--epsv")
    p.add_argument("--tail", type=float, default=0.1)
    p.add_argument("--smooth", type=int, default=5, help="膨張率の差分幅（点数）")
    p.add_argument("--out-csv", metavar="FILE", help="QoI を 1 行 CSV に書き出す（qoi_names 準拠。ガードレール builtin 用）")
    a = p.parse_args(argv)
    d = load(a.csv, [a.eps, a.s1, a.s3, a.epsv])
    r = analyze(d[a.eps], d[a.s1], d[a.s3], d.get(a.epsv) if a.epsv else None, a.tail, a.smooth)
    for k, v in r.items():
        print(f"{k} = {v:.6g}" if isinstance(v, float) else f"{k} = {v}")
    if a.out_csv:
        import dem_common as dc
        m = {"peak_deviator_stress": "q_peak", "qp_peak": "qp_peak", "peak_friction_angle": "phi_peak_deg",
             "residual_friction_angle": "phi_res_deg", "secant_modulus_e50": "E50"}
        keys = [k for k, v in m.items() if v in r]
        dc.write_csv(a.out_csv, keys, [[r[m[k]] for k in keys]])
    return 0


if __name__ == "__main__":
    sys.exit(main())
