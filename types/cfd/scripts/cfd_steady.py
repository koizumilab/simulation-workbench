#!/usr/bin/env python3
"""モニタ量（Cd, Δp, 流量, 最高温度 等）の定常判定（V1）。末尾 V1.monitor_window_frac の窓で
peak-to-peak と線形ドリフト（傾き×窓幅）が tol × V1.monitor_steady_factor 以下なら pass。

  uv run python scripts/cfd_steady.py <file> --col Cd --tol 0.002 [--rel] [--tmin T] [--threshold KEY=VALUE]
tol は QoI の許容差（aim.qoi[].tolerance）。--rel なら tol を |mean| に対する相対値として扱う。
出力: verification の V1（fail 時は failure）。終了コード: fail=1, 入力不正=2。
"""
import argparse
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import simcheck as sc  # noqa: E402
from cfd_common import series  # noqa: E402


def analyze(t, x, frac, tol, rel, factor):
    n = max(3, int(round(len(x) * frac)))
    t, x = t[-n:], x[-n:]
    m = sum(x) / len(x)
    tm = sum(t) / len(t)
    sxx = sum((a - tm) ** 2 for a in t)
    slope = sum((a - tm) * (b - m) for a, b in zip(t, x)) / sxx if sxx else 0.0
    drift = slope * (t[-1] - t[0])
    p2p = max(x) - min(x)
    lim = (tol * abs(m) if rel else tol) * factor
    return dict(n=n, t0=t[0], t1=t[-1], mean=m, p2p=p2p, drift=drift, limit=lim,
                ok=(p2p <= lim and abs(drift) <= lim))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("file")
    ap.add_argument("--col", required=True)
    ap.add_argument("--tol", type=float, required=True)
    ap.add_argument("--rel", action="store_true")
    ap.add_argument("--tmin", type=float)
    ap.add_argument("--run-dir", help="閾値の metadata.yaml 上書きを探す起点（runs/<n>）")
    sc.add_threshold_args(ap)
    a = ap.parse_args()
    if not os.path.isfile(a.file):
        sc.bad_input(f"ファイルがない: {a.file}")
    th = sc.load_thresholds(sc.locate(__file__, "thresholds.json"),
                            sc.find_metadata(a.run_dir) if a.run_dir else None, a.threshold)
    t, x = series(a.file, a.col, a.tmin)
    if len(x) < 10:
        sc.bad_input(f"データ点が少なすぎます: {len(x)}")
    r = analyze(t, x, th["V1.monitor_window_frac"], a.tol, a.rel, th["V1.monitor_steady_factor"])
    ev = (f"{a.col} 末尾{th['V1.monitor_window_frac']:.0%}(t={r['t0']:g}–{r['t1']:g}): mean={r['mean']:.8g}, "
          f"p2p={r['p2p']:.3g}, drift={r['drift']:.3g}, limit={r['limit']:.3g}; "
          + th.fmt("V1.monitor_window_frac", "V1.monitor_steady_factor"))
    fail = None if r["ok"] else sc.Failure("numerical", "nonconvergence",
                                           f"{a.col} が末尾窓で定常でない（振動・ドリフト。物理的非定常の可能性もあり要確認）", ev)
    sys.exit(sc.emit([sc.Verdict("V1", "pass" if r["ok"] else "fail", ev)], failure=fail))


if __name__ == "__main__":
    main()
