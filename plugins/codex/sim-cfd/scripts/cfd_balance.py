#!/usr/bin/env python3
"""質量・エネルギー等の収支（V5）。符号付きフラックス時系列（各境界 1 ファイル）の末尾平均を合計し、
imbalance = |Σq| / (0.5 Σ|q|) を閾値と比べる。OpenFOAM の phi/流量は流入が負・流出が正なので全境界の和が 0 になるはず。
(surfaceFieldValue の sum(phi), patchFlowRate, 熱流束の面積分 等)。蓄積（非定常）・発熱・潜熱は呼び出し側で項に加える。

  uv run python scripts/cfd_balance.py [--kind mass|energy] [--frac 0.1] inlet.dat[:col] outlet.dat[:col] ... [--threshold V5.mass_balance_rel=0.01]
col は列名または番号（省略は 1）。`ファイル:列` で指定。閾値キー: mass→V5.mass_balance_rel, energy→V5.energy_balance_rel。
"""
import argparse
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import simcheck as sc  # noqa: E402
from cfd_common import series, tail_mean  # noqa: E402


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("files", nargs="+")
    ap.add_argument("--kind", choices=("mass", "energy"), default="mass")
    ap.add_argument("--frac", type=float, default=0.1)
    ap.add_argument("--run-dir", help="閾値の metadata.yaml 上書きを探す起点（runs/<n>）")
    sc.add_threshold_args(ap)
    a = ap.parse_args()
    key = f"V5.{a.kind}_balance_rel"
    th = sc.load_thresholds(sc.locate(__file__, "thresholds.json"),
                            sc.find_metadata(a.run_dir) if a.run_dir else None, a.threshold)
    qs, comments = [], []
    for spec in a.files:
        path, _, col = spec.partition(":")
        if not os.path.isfile(path):
            sc.bad_input(f"ファイルがない: {path}")
        t, x = series(path, col or "1")
        if not x:
            sc.bad_input(f"データなし: {spec}")
        qs.append(tail_mean(x, a.frac))
        comments.append(f"{spec}: {qs[-1]:.8g}")
    net, ref = sum(qs), 0.5 * sum(abs(q) for q in qs)
    imb = abs(net) / ref if ref else float("inf")
    ev = f"{a.kind} Σq={net:.4g}, 基準 {ref:.4g}, imbalance={imb:.3%}; " + th.fmt(key)
    ok = imb <= th[key]
    fail = None if ok else sc.Failure("physical", "conservation", f"{a.kind} 収支が閉じない（収束不足・出口逆流・BC・放射/潜熱項の欠落を切り分け）", ev)
    sys.exit(sc.emit([sc.Verdict("V5", "pass" if ok else "fail", ev)], failure=fail, comments=comments))


if __name__ == "__main__":
    main()
