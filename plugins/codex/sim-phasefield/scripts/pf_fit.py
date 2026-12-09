#!/usr/bin/env python3
"""フェーズフィールドの後処理フィット。標準ライブラリのみ。

  profile : 1D 界面プロファイルの tanh フィット（V2 界面解像度・V6 界面エネルギー）
            φ = lo + (hi-lo)·(1+tanh((x-x0)/W))/2。atanh 変換した線形回帰で W, x0 を得る
            （数値解のように雑音が小さいデータ向け。雑音が大きいなら使わない）
            --kappa/--m 指定で σ_num = ∫[f(φ)+κ/2 φ'²]dx を台形則で積分し --sigma と比較
  coarsen : 粗大化指数。⟨R⟩^n = K t + R0^n（n 固定）と log R = α log t + b（自由）、窓ごとの局所指数
            LSW（拡散律速）α=1/3, 曲率駆動の粒成長 α=1/2（⟨R⟩² ∝ t）
"""
import argparse
import csv
import math
import sys


def load(path, cols):
    with open(path, newline="") as f:
        rows = list(csv.reader(f))
    head = [h.strip() for h in rows[0]]
    idx = []
    for c in cols:
        if c not in head:
            sys.exit(f"列 '{c}' がない（列: {head}）")
        idx.append(head.index(c))
    data = []
    for r in rows[1:]:
        try:
            data.append(tuple(float(r[i]) for i in idx))
        except (ValueError, IndexError):
            continue
    return data


def linreg(x, y):
    n = len(x)
    mx, my = sum(x) / n, sum(y) / n
    sxx = sum((a - mx) ** 2 for a in x)
    sxy = sum((a - mx) * (b - my) for a, b in zip(x, y))
    syy = sum((b - my) ** 2 for b in y)
    s = sxy / sxx
    i = my - s * mx
    r2 = (sxy * sxy / (sxx * syy)) if syy > 0 else 1.0
    return s, i, r2


def f_loc(model, m, p):
    return m * p * p * (1 - p) ** 2 if model == "dw01" else m / 4 * (1 - p * p) ** 2


def cmd_profile(a):
    d = sorted(load(a.file, [a.x_col, a.phi_col]))
    if len(d) < 5:
        sys.exit("点数が少なすぎる")
    x = [p[0] for p in d]
    ph = [p[1] for p in d]
    dlo, dhi = (0.0, 1.0) if a.model == "dw01" else (-1.0, 1.0)
    lo = dlo if a.lo is None else a.lo
    hi = dhi if a.hi is None else a.hi
    n = [(p - lo) / (hi - lo) for p in ph]
    sel = [(xi, math.atanh(2 * ni - 1)) for xi, ni in zip(x, n) if a.window < ni < 1 - a.window]
    if len(sel) < 3:
        sys.exit(f"窓 ({a.window}, {1 - a.window}) 内の点が {len(sel)} 点しかない（格子が粗い）")
    s, i, r2 = linreg([p[0] for p in sel], [p[1] for p in sel])
    if s == 0:
        sys.exit("勾配 0")
    W = 1.0 / abs(s)
    x0 = -i / s
    w1090 = 2 * math.log(9) * W / 2  # 10-90 幅 = W·ln9
    mod = [0.5 * (1 + math.tanh(((xi - x0) * s))) for xi in x]
    dev = max(abs(ni - mi) for ni, mi in zip(n, mod))
    print(f"点数={len(x)} フィット点={len(sel)}（{a.window}<φn<{1 - a.window}）  R²(atanh 線形)={r2:.6f}")
    print(f"W(tanh)={W:.6g}  x0={x0:.6g}  10-90 幅={w1090:.6g}  最大偏差(正規化 φ)={dev:.3g}")
    if a.dx:
        print(f"W/dx={W / a.dx:.3g}  10-90 幅/dx={w1090 / a.dx:.3g}")
    if a.kappa is not None and a.m is not None:
        g = [(ph[k + 1] - ph[k - 1]) / (x[k + 1] - x[k - 1]) for k in range(1, len(x) - 1)]
        e = [f_loc(a.model, a.m, ph[k]) + 0.5 * a.kappa * g[k - 1] ** 2 for k in range(1, len(x) - 1)]
        # 平衡 φ の過剰エネルギー（f の最小値 0）を積分。バルク寄与は f=0, φ'=0 で消える
        xs = x[1:-1]
        sig = sum(0.5 * (e[k] + e[k + 1]) * (xs[k + 1] - xs[k]) for k in range(len(xs) - 1))
        print(f"σ_num={sig:.6g}", end="")
        if a.sigma:
            print(f"  σ_set={a.sigma:.6g}  相対差={(sig - a.sigma) / a.sigma:+.3g}")
        else:
            print()
    return 0


def cmd_coarsen(a):
    if a.area_col:  # 面積/体積 -> 等価半径（2D: sqrt(A/π), 3D: (3V/4π)^(1/3)）
        raw = load(a.file, [a.t_col, a.area_col])
        conv = (lambda A: math.sqrt(A / math.pi)) if a.dim == 2 else (lambda A: (3 * A / (4 * math.pi)) ** (1 / 3))
        raw = [(t_, conv(A)) for t_, A in raw if A > 0]
    else:
        raw = load(a.file, [a.t_col, a.r_col])
    d = sorted(p for p in raw if p[0] >= a.tmin and (a.tmax is None or p[0] <= a.tmax) and p[0] > 0 and p[1] > 0)
    if len(d) < 4:
        sys.exit("有効点が少なすぎる（t>0, R>0, 範囲指定を確認）")
    t = [p[0] for p in d]
    r = [p[1] for p in d]
    s, b, r2 = linreg([math.log(v) for v in t], [math.log(v) for v in r])
    print(f"点数={len(t)}  t∈[{t[0]:.6g},{t[-1]:.6g}]")
    print(f"自由フィット R∝t^α: α={s:.4g} (n_eff=1/α={1 / s:.4g})  R²={r2:.5f}   [LSW α=0.333, 粒成長 α=0.5]")
    for nn in a.n:
        k, c, r2n = linreg(t, [v ** nn for v in r])
        r0 = c ** (1 / nn) if c > 0 else float("nan")
        print(f"n={nn:g} 固定: R^n = K t + R0^n  K={k:.6g}  R0^n={c:.6g}(R0={r0:.4g})  R²={r2n:.5f}")
    if a.windows > 1 and len(t) >= 2 * a.windows:
        lt0, lt1 = math.log(t[0]), math.log(t[-1])
        print("局所指数（log t 等分窓）:")
        for w in range(a.windows):
            lo, hi = lt0 + (lt1 - lt0) * w / a.windows, lt0 + (lt1 - lt0) * (w + 1) / a.windows
            ids = [i for i in range(len(t)) if lo <= math.log(t[i]) <= hi]
            if len(ids) >= 3:
                sw, _, _ = linreg([math.log(t[i]) for i in ids], [math.log(r[i]) for i in ids])
                print(f"  t∈[{math.exp(lo):.4g},{math.exp(hi):.4g}] 点={len(ids)}  α={sw:.4g}")
        print("  → α が窓間でほぼ一定の範囲 = スケーリング域。過渡域・有限サイズ域は除外")
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sp = ap.add_subparsers(dest="cmd", required=True)
    s = sp.add_parser("profile")
    s.add_argument("file")
    s.add_argument("--x-col", default="x")
    s.add_argument("--phi-col", default="phi")
    s.add_argument("--model", choices=["dw01", "dwpm"], default="dw01")
    s.add_argument("--lo", type=float)
    s.add_argument("--hi", type=float)
    s.add_argument("--window", type=float, default=0.02, help="正規化 φ がこの値から 1-値 の点だけ使う（既定 0.02）")
    s.add_argument("--dx", type=float)
    s.add_argument("--kappa", type=float)
    s.add_argument("--m", type=float)
    s.add_argument("--sigma", type=float)
    s.set_defaults(fn=cmd_profile)
    s = sp.add_parser("coarsen")
    s.add_argument("file")
    s.add_argument("--t-col", default="time")
    s.add_argument("--r-col", default="R")
    s.add_argument("--area-col", help="R の代わりに面積/体積の列を指定し等価半径に換算（--dim）")
    s.add_argument("--dim", type=int, choices=[2, 3], default=2)
    s.add_argument("--n", type=float, nargs="*", default=[2.0, 3.0])
    s.add_argument("--tmin", type=float, default=0.0)
    s.add_argument("--tmax", type=float)
    s.add_argument("--windows", type=int, default=3)
    s.set_defaults(fn=cmd_coarsen)
    a = ap.parse_args(argv)
    return a.fn(a)


if __name__ == "__main__":
    sys.exit(main())
