#!/usr/bin/env python3
"""時系列の卓越周波数と Strouhal 数（V3/analyze）。平均除去 → Hann 窓 → ゼロ詰め FFT → ピークの放物線補間。
St = f L / U。分解能 Δf=1/T と窓内の周期数を併記（目安: 周期数 ≥ 10、要件は QoI 精度で決める）。

  uv run python scripts/cfd_strouhal.py <file> --col Cl --L 1 --U 10 [--tmin 50] [--tmax 200]
"""
import argparse
import cmath
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from cfd_common import series  # noqa: E402


def fft(a):
    n = len(a)
    j = 0
    for i in range(1, n):
        bit = n >> 1
        while j & bit:
            j ^= bit
            bit >>= 1
        j ^= bit
        if i < j:
            a[i], a[j] = a[j], a[i]
    m = 2
    while m <= n:
        w = cmath.exp(-2j * math.pi / m)
        for s in range(0, n, m):
            wk = 1
            for k in range(m // 2):
                u, v = a[s + k], a[s + k + m // 2] * wk
                a[s + k], a[s + k + m // 2] = u + v, u - v
                wk *= w
        m <<= 1
    return a


def resample(t, x):
    n = len(t)
    dt = (t[-1] - t[0]) / (n - 1)
    y, k = [], 0
    for i in range(n):
        ti = t[0] + i * dt
        while k < n - 2 and t[k + 1] < ti:
            k += 1
        d = t[k + 1] - t[k]
        y.append(x[k] + (x[k + 1] - x[k]) * ((ti - t[k]) / d if d else 0.0))
    return y, dt


def dominant_frequency(t, x, pad=4):
    y, dt = resample(t, x)
    n = len(y)
    m = sum(y) / n
    w = [(y[i] - m) * 0.5 * (1 - math.cos(2 * math.pi * i / (n - 1))) for i in range(n)]
    N = 1
    while N < pad * n:
        N <<= 1
    spec = [abs(c) for c in fft([complex(v) for v in w] + [0j] * (N - n))][: N // 2]
    k = max(range(1, len(spec) - 1), key=lambda i: spec[i])
    a, b, c = spec[k - 1], spec[k], spec[k + 1]
    den = a - 2 * b + c
    off = 0.5 * (a - c) / den if den else 0.0
    return (k + off) / (N * dt)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("file")
    ap.add_argument("--col", required=True)
    ap.add_argument("--L", type=float, required=True)
    ap.add_argument("--U", type=float, required=True)
    ap.add_argument("--tmin", type=float)
    ap.add_argument("--tmax", type=float)
    a = ap.parse_args()
    t, x = series(a.file, a.col, a.tmin, a.tmax)
    if len(x) < 16:
        sys.exit(f"データ点が少なすぎます: {len(x)}")
    f = dominant_frequency(t, x)
    T = t[-1] - t[0]
    print(f"window T={T:g} n={len(x)}  f={f:.6g}  St={f * a.L / a.U:.5g}")
    print(f"分解能 Δf=1/T={1 / T:.4g}（St 換算 {a.L / a.U / T:.4g}）  窓内の周期数={f * T:.1f}")
    if f * T < 10:
        print("警告: 窓内の周期数 < 10。平均区間を延長（extend）")


if __name__ == "__main__":
    main()
