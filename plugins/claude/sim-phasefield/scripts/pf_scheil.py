#!/usr/bin/env python3
"""Scheil / てこの原理の固相率 fs(T) を計算し、シミュレーションの表形式出力（T, fs）と比較する（V5）。標準ライブラリのみ。

線形化状態図（液相線 T_L(c)=Tm+ml·c、分配係数 k 一定）の 2 成分系:
  Scheil（固相拡散なし）: fs = 1 - ((Tm-T)/(Tm-TL))^(1/(k-1))      TL = Tm + ml·c0
  てこ（完全拡散）      : fs = (TL-T) / ((1-k)(Tm-T))
  同じ T（= 同じ液相組成）で fs_Scheil <= fs_sim <= fs_lever（後方拡散・有限拡散は両者の間）
  --te: 共晶温度。T<Te では一次相の fs を Te での値で打切る（残液は共晶）。
温度・Tm・TL の単位は揃える（K か ℃。差のみ使う）。c0 と ml は同じ組成単位（wt% か at% か mol 分率）。

  uv run python scripts/pf_scheil.py runs/1 --csv tab.csv --T-col T --fs-col fs --tm 933.47 --k 0.17 --ml=-3.4 --c0 4.5 [--te 821]
      --ref band|scheil|lever   band: fs_sim が [Scheil, てこ] の帯に入る（V5.scheil_band_tol）。scheil|lever: RMS 差（V5.scheil_rmse_max）
      --fl-col で液相率列を指定（fs=1-fl）。--export-csv で T,fs を CSV に書き出す（MICRESS の表を CSV 化）。
      --curve N: 参照曲線を N 点で標準出力のコメントに出す（--csv なしなら曲線のみで exit 0）
終了コード: fail なし=0, fail あり=1, 入力不正=2。
"""
import argparse
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import simcheck as sc  # noqa: E402
from pf_common import read_csv  # noqa: E402


def liquidus_T(tm, ml, c0):
    return tm + ml * c0


def fs_scheil(T, tm, tl, k, te=None):
    """Scheil の固相率。T>=TL で 0。te 以下は te での値で打切る。"""
    if te is not None and T < te:
        T = te
    if T >= tl:
        return 0.0
    r = (tm - T) / (tm - tl)
    return min(1.0, max(0.0, 1.0 - r ** (1.0 / (k - 1.0))))


def fs_lever(T, tm, tl, k, te=None):
    if te is not None and T < te:
        T = te
    if T >= tl:
        return 0.0
    return min(1.0, max(0.0, (tl - T) / ((1.0 - k) * (tm - T))))


def column(cols, head, key):
    if key in cols:
        return cols[key]
    try:
        return cols[head[int(key)]]
    except (ValueError, IndexError):
        return None


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("run_dir")
    ap.add_argument("--csv", help="シミュレーションの表（T, fs または fl）。無ければ参照曲線のみ")
    ap.add_argument("--T-col", default="T", help="温度列（名前か 0 始まりの番号）")
    ap.add_argument("--fs-col")
    ap.add_argument("--fl-col")
    ap.add_argument("--tm", type=float, required=True, help="純溶媒の融点")
    ap.add_argument("--k", type=float, required=True, help="平衡分配係数（0<k<1 または k>1。k=1 は不可）")
    ap.add_argument("--ml", type=float, required=True, help="液相線の傾き dT/dc（k<1 では負）")
    ap.add_argument("--c0", type=float, required=True, help="初期（公称）組成")
    ap.add_argument("--te", type=float, help="共晶温度（一次相の fs を打切る）")
    ap.add_argument("--ref", choices=["band", "scheil", "lever"], default="band")
    ap.add_argument("--curve", type=int, default=0, help="参照曲線の点数（コメント出力）")
    ap.add_argument("--export-csv", help="T,fs を書き出す CSV パス")
    sc.add_threshold_args(ap)
    a = ap.parse_args(argv)

    if not os.path.isdir(a.run_dir):
        sc.bad_input(f"run_dir がない: {a.run_dir}")
    if abs(a.k - 1.0) < 1e-12 or a.k <= 0:
        sc.bad_input("k は正で 1 以外")
    tl = liquidus_T(a.tm, a.ml, a.c0)
    if not tl < a.tm and not tl > a.tm:
        sc.bad_input("TL = Tm（ml·c0 = 0）")
    th = sc.load_thresholds(sc.locate(__file__, "thresholds.json"), sc.find_metadata(a.run_dir), a.threshold)
    notes = [f"TL={tl:.6g}（Tm={a.tm:g}, ml={a.ml:g}, c0={a.c0:g}）, k={a.k:g}" + (f", Te={a.te:g}" if a.te is not None else "")]
    if a.te is not None:
        notes.append(f"fs_Scheil(Te)={fs_scheil(a.te, a.tm, tl, a.k):.4f}, fs_lever(Te)={fs_lever(a.te, a.tm, tl, a.k):.4f}（残りは共晶）")
    if a.curve:
        lo = a.te if a.te is not None else tl - 0.5 * abs(a.tm - tl)
        for i in range(a.curve + 1):
            T = tl + (lo - tl) * i / a.curve
            notes.append(f"curve T={T:.6g} fs_scheil={fs_scheil(T, a.tm, tl, a.k, a.te):.5f} fs_lever={fs_lever(T, a.tm, tl, a.k, a.te):.5f}")
    if not a.csv:
        for n in notes:
            print(f"# {n}")
        return 0

    if not os.path.isfile(a.csv):
        sc.bad_input(f"--csv がない: {a.csv}")
    head, cols = read_csv(a.csv)
    T = column(cols, head, a.T_col)
    fs = column(cols, head, a.fs_col) if a.fs_col else None
    if fs is None and a.fl_col:
        fl = column(cols, head, a.fl_col)
        fs = [1.0 - x for x in fl] if fl is not None else None
    if T is None or fs is None:
        sc.bad_input(f"温度列/固相率列が見つからない（列: {head}。--T-col と --fs-col か --fl-col）")
    pts = [(t, f) for t, f in zip(T, fs) if t == t and f == f]
    if len(pts) < 2:
        sc.bad_input("有効な点が 2 点未満")
    if a.export_csv:
        with open(a.export_csv, "w") as f:
            f.write("T,fs\n" + "".join(f"{t:.10g},{x:.10g}\n" for t, x in pts))
        notes.append(f"CSV を書き出した: {a.export_csv}")

    # 液相線以上（fs=0 の領域）も含めて比較する
    sch = [fs_scheil(t, a.tm, tl, a.k, a.te) for t, _ in pts]
    lev = [fs_lever(t, a.tm, tl, a.k, a.te) for t, _ in pts]
    sim = [f for _, f in pts]
    rm = lambda ref: math.sqrt(sum((s - r) ** 2 for s, r in zip(sim, ref)) / len(sim))
    rs, rl = rm(sch), rm(lev)
    tol = th["V5.scheil_band_tol"]
    out_band = [(abs(s - min(c, l)) if s < min(c, l) - tol else abs(s - max(c, l)) if s > max(c, l) + tol else 0.0)
                for s, c, l in zip(sim, sch, lev)]
    nout, worst = sum(1 for x in out_band if x > 0), max(out_band)
    if a.ref == "band":
        ok = nout == 0
        ev = (f"{a.csv}: {len(pts)} 点, [Scheil, てこ] の帯から外れる点 {nout}（最大逸脱 {worst:.3g}）, "
              f"RMS(Scheil)={rs:.3g}, RMS(てこ)={rl:.3g}; {th.fmt('V5.scheil_band_tol')}")
    else:
        r = rs if a.ref == "scheil" else rl
        ok = r <= th["V5.scheil_rmse_max"]
        ev = f"{a.csv}: {len(pts)} 点, RMS({a.ref})={r:.3g}（Scheil {rs:.3g}, てこ {rl:.3g}）; {th.fmt('V5.scheil_rmse_max')}"
    fail = None if ok else sc.Failure(
        "physical", "nonphysical",
        "固相率が Scheil/てこの帯と不一致（要確認: 線形化範囲・k・ml・c0 の入力、拡散係数、冷却速度、核生成・領域サイズ）", ev)
    return sc.emit([sc.Verdict("V5", "pass" if ok else "fail",
                               ev + " ※V5 のうち相分率の状態図比較のみ。保存則等は pf_check.py")],
                   failure=fail, comments=notes)


if __name__ == "__main__":
    sys.exit(main())
