#!/usr/bin/env python3
"""コード検証（V6）: MMS の収束次数判定とパッチテスト判定。

  uv run python scripts/fem_order.py order --h 0.4 0.2 0.1 0.05 --err 1e-2 2.6e-3 6.4e-4 1.6e-4 --expect 2 [--run-dir RUN]
  uv run python scripts/fem_order.py patch --err 3e-13 8e-14 | --csv patch.csv(列 ERR) [--run-dir RUN] [--threshold V6.patch_test_tol=1e-6]
order: 連続水準間の観測次数 ln(e_i/e_{i+1})/ln(h_i/h_{i+1}) と対数回帰の傾きを出し、
       最細 2 水準の次数と回帰傾きが expect±V6.mms_order_tol なら pass。err は L2/H1 等の誤差ノルム（理論次数: L2 = p+1, H1 = p）。
patch: 一定応力場の再現誤差（相対）が V6.patch_test_tol 以下なら pass。反復法では閾値を緩める。
fail 時は failure（physical/nonphysical: 参照解との不一致）も出す。
終了コード: 0 = pass, 1 = fail, 2 = 入力不正
"""
import argparse
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import simcheck as sc  # noqa: E402
from fem_common import load_columns, thresholds  # noqa: E402


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    o = sub.add_parser("order")
    o.add_argument("--h", type=float, nargs="+", required=True)
    o.add_argument("--err", type=float, nargs="+", required=True)
    o.add_argument("--expect", type=float, required=True)
    p = sub.add_parser("patch")
    p.add_argument("--err", type=float, nargs="+")
    p.add_argument("--csv", help="相対誤差の CSV（列 ERR の全行を使う）")
    for x in (o, p):
        x.add_argument("--run-dir", help="metadata.yaml 探索用の run ディレクトリ（省略可）")
        sc.add_threshold_args(x)
    a = ap.parse_args()
    th = thresholds(__file__, a.run_dir, a.threshold)
    if a.cmd == "patch":
        if a.csv:
            c = load_columns(a.csv)
            if not c.get("ERR"):
                sc.bad_input(f"列 ERR がない（検出列: {sorted(c)}）")
            a.err = c["ERR"]
        elif not a.err:
            sc.bad_input("--err または --csv が必要")
        m = max(abs(e) for e in a.err)
        ev = f"パッチテスト 最大相対誤差 {m:.3g}; {th.fmt('V6.patch_test_tol')}"
        ok = m <= th["V6.patch_test_tol"]
        f = None if ok else sc.Failure("physical", "nonphysical", "一定応力場を再現できない（要素・材料ルーチン・積分の誤り）", ev)
        sys.exit(sc.emit([sc.Verdict("V6", "pass" if ok else "fail", ev)], failure=f))
    if len(a.h) != len(a.err) or len(a.h) < 3:
        sc.bad_input("--h と --err は同数で 3 水準以上")
    if any(e <= 0 for e in a.err) or any(h <= 0 for h in a.h):
        sc.bad_input("--h と --err は正の値")
    pairs = sorted(zip(a.h, a.err), reverse=True)
    hs, es = [x[0] for x in pairs], [x[1] for x in pairs]
    ps = [math.log(es[i] / es[i + 1]) / math.log(hs[i] / hs[i + 1]) for i in range(len(hs) - 1)]
    lx, ly = [math.log(h) for h in hs], [math.log(e) for e in es]
    mx, my = sum(lx) / len(lx), sum(ly) / len(ly)
    slope = sum((x - mx) * (y - my) for x, y in zip(lx, ly)) / sum((x - mx) ** 2 for x in lx)
    tol = th["V6.mms_order_tol"]
    ok = abs(ps[-1] - a.expect) <= tol and abs(slope - a.expect) <= tol
    ev = (f"MMS 観測次数 最細2水準 {ps[-1]:.3f}, 回帰傾き {slope:.3f} vs 理論 {a.expect:g}; {th.fmt('V6.mms_order_tol')}"
          "; 水準間次数（粗→細）: " + ", ".join(f"{x:.3f}" for x in ps))
    f = None if ok else sc.Failure("physical", "nonphysical", "収束次数が理論次数と一致しない（実装の誤り・漸近域外・特異点）", ev)
    sys.exit(sc.emit([sc.Verdict("V6", "pass" if ok else "fail", ev)], failure=f))


if __name__ == "__main__":
    main()
