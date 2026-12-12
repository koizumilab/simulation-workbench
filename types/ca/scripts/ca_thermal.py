#!/usr/bin/env python3
"""ExaCA 向け温度データの準備・範囲チェック。出力形式は ExaCA 2.1.0 の FromFile 形式（version 依存。examples/README.md）:
CSV 1 行目ヘッダ `x,y,z,tm,tl,cr`、x,y,z=セル座標 [m]、tm=液相線を上回った時刻 [s]、tl=液相線を下回った時刻 [s]、cr=液相線での冷却速度（K/s と推定。x,y,z [m]・tm,tl [s] は公式 examples/README.md、cr の単位のみ公式未記載）。
再溶融点は複数行、行順は不問、倍精度。最大 z を平坦な上面とみなす。バイナリ `.catemp`（ヘッダ・区切りなし、リトルエンディアン倍精度、x,y,z,tm,tl,cr 順）への変換は未実装。
本スクリプトは入力の単位のまま出力するので、ExaCA に渡す前に m・s にそろえる（--cols の列は m・s の履歴を与える）。
純粋計算（交差・冷却速度・Hunt CET）は lib/thermal の simthermal.py。ここは ExaCA 形式への変換と検査。

  rates   --G 5e5 (--R 0.01 | --cr 5000) [--n0 N --dtn K (--dtc K | --a A --n N)]   G·R, G/R, Hunt CET
  convert --csv hist.csv --tliq K [--tsol K] [--cols x y z t T] [--cycle first|last] [--out f.csv]
          点ごとの温度履歴 → 融解時刻 tm・液相線通過時刻 tl・冷却速度 cr（列順 x,y,z,tm,tl,cr = ExaCA 2.1.0 の列）
  convert/check は出力間隔×冷却速度 / 凝固温度範囲（V1.sampling_ratio_max）と再溶融サイクル数も報告
  check   --file f.csv [--cols x y z tm tl cr] [--no-header] [--bbox x0 x1 y0 y1 z0 z1]   範囲・順序・有限性
  sha256  FILE   depends_on の成果物ハッシュ用
  cfl     (--vmax V | --coef A B C D --dT K) --cell-size dx --dt dt   V·dt/dx（V(ΔT)=AΔT³+BΔT²+CΔT+D、係数形は要確認）

`--threshold KEY=VAL` はサブコマンドの前に置く（例: ca_thermal.py --threshold V1.cfl_max=0.3 cfl ...）。
終了コード: 0 = 問題なし, 1 = 基準超過/無効点あり, 2 = 入力不正。閾値は types/ca/thresholds.json（--threshold で上書き）。
"""
import argparse
import csv
import hashlib
import json
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import simcheck as sc  # noqa: E402
import simthermal as st  # noqa: E402

CELL = ("x", "y", "z")


def read_rows(path, cols, header=True):
    """CSV/空白区切りを列名（header あり）または列順で dict のリストに。"""
    with open(path, newline="", errors="replace") as f:
        lines = [l for l in f if l.strip() and not l.lstrip().startswith("#")]
    sep = "," if "," in lines[0] else None
    rows = [[c.strip() for c in (l.split(sep) if sep else l.split())] for l in lines]
    if header:
        head, rows = rows[0], rows[1:]
        missing = [c for c in cols if c not in head]
        if missing:
            sc.bad_input(f"列がない: {missing}（ヘッダ: {head}）")
        idx = [head.index(c) for c in cols]
    else:
        idx = list(range(len(cols)))
    out = []
    for r in rows:
        try:
            out.append({c: float(r[i]) for c, i in zip(cols, idx)})
        except (ValueError, IndexError):
            out.append({c: math.nan for c in cols})
    return out


def check_rows(rows, bbox=None, cols=("x", "y", "z", "tm", "tl", "cr")):
    """無効点の内訳。{n, nonfinite, order, cr_nonpositive, outside, cr:(min,max), invalid}（invalid=いずれかの点数）。"""
    x, y, z, tm, tl, cr = cols
    bad = {"nonfinite": 0, "order": 0, "cr_nonpositive": 0, "outside": 0}
    inv = 0
    crs = []
    for r in rows:
        flags = set()
        if any(not math.isfinite(r[c]) for c in cols):
            flags.add("nonfinite")
        else:
            if r[tm] >= r[tl]:
                flags.add("order")
            if r[cr] <= 0:
                flags.add("cr_nonpositive")
            crs.append(r[cr])
            if bbox and not all(bbox[2 * i] <= r[c] <= bbox[2 * i + 1] for i, c in enumerate((x, y, z))):
                flags.add("outside")
        for f in flags:
            bad[f] += 1
        inv += bool(flags)
    return {"n": len(rows), **bad, "cr": (min(crs), max(crs)) if crs else None, "invalid": inv}


def cmd_rates(a):
    gr, g_over_r = None, None
    R = a.R if a.R is not None else (a.cr / a.G if a.cr is not None else None)
    if R is None:
        sc.bad_input("--R か --cr のどちらかが必要")
    gr, g_over_r = st.gradient_rate(a.G, R)
    print(f"G = {a.G:g} K/m, R = {R:g} m/s")
    print(f"G*R (冷却速度) = {gr:g} K/s")
    print(f"G/R = {g_over_r:g} K s/m^2")
    if a.n0 is not None:
        if a.dtc is None:
            if a.a is None or a.n is None:
                sc.bad_input("CET には --dtc か (--a と --n) が必要")
            dtc = st.tip_undercooling(R, a.a, a.n)
        else:
            dtc = a.dtc
        gcol = st.hunt_g_crit(a.n0, a.dtn, dtc, 0.0066)
        geq = st.hunt_g_crit(a.n0, a.dtn, dtc, 0.49)
        cls = "columnar" if a.G > gcol else ("equiaxed" if a.G < geq else "mixed")
        print(f"ΔTc = {dtc:g} K; Hunt G_c: 完全柱状 (φ=0.0066) > {gcol:g}, 完全等軸 (φ=0.49) < {geq:g} K/m → {cls}")
        print("# 係数・φ 依存・ΔTc の式は文献で要確認（check.md V6）")


def cmd_convert(a, th):
    cols = dict(zip(("x", "y", "z", "t", "T"), a.cols))
    rows = read_rows(a.csv, list(cols.values()))
    pts = {}
    for r in rows:
        pts.setdefault(tuple(r[cols[c]] for c in CELL), []).append((r[cols["t"]], r[cols["T"]]))
    out, unmelted, unfinished, multi, ratios = [], 0, 0, 0, []
    rng = a.freezing_range or ((a.tliq - a.tsol) if a.tsol is not None else None)
    ncyc, dts_all, crs_all = {}, [], []
    for key, s in pts.items():
        s.sort()
        t, T = [p[0] for p in s], [p[1] for p in s]
        cr_ = st.crossings(t, T, a.tliq)
        cycles, up = [], None
        for tc, kind, _s, i in cr_:
            if kind > 0:
                up = tc
            elif up is not None:
                cycles.append((up, tc, i))
                up = None
        if not cycles:
            unfinished += up is not None
            unmelted += up is None
            continue
        multi += len(cycles) > 1
        ncyc[len(cycles)] = ncyc.get(len(cycles), 0) + 1
        tm, tl, i = cycles[0] if a.cycle == "first" else cycles[-1]
        cr = st.cooling_rate_at(t, T, i)
        dts = t[i] - t[i - 1]
        if a.tsol is not None:
            sol = [c for c in st.crossings(t, T, a.tsol) if c[1] < 0 and c[0] > tl]
            if sol:
                cr = (a.tliq - a.tsol) / (sol[0][0] - tl)
        dts_all.append(dts)
        crs_all.append(cr)
        if rng:
            ratios.append(cr * dts / rng)
        out.append(dict(zip(("x", "y", "z"), key), tm=tm, tl=tl, cr=cr))
    f = open(a.out, "w", newline="") if a.out else sys.stdout
    w = csv.writer(f)
    w.writerow(["x", "y", "z", "tm", "tl", "cr"])
    for r in out:
        w.writerow([r[k] for k in ("x", "y", "z", "tm", "tl", "cr")])
    if a.out:
        f.close()
    chk = check_rows(out, cols=("x", "y", "z", "tm", "tl", "cr")) if out else None
    print(f"# 点数 {len(pts)}: 変換 {len(out)}, 未融解 {unmelted}, 液相線を下回らず終了 {unfinished}, 複数サイクル {multi}"
          f"（--cycle {a.cycle} を採用）", file=sys.stderr)
    if chk and chk["cr"]:
        print(f"# cr 範囲 {chk['cr'][0]:g}..{chk['cr'][1]:g}（入力の時間単位あたり）, 無効点 {chk['invalid']}", file=sys.stderr)
    print(f"# 溶融-凝固サイクル数の分布 {dict(sorted(ncyc.items()))}（>1 は再溶融。ExaCA に渡す履歴の扱いを check.md で確認）", file=sys.stderr)
    if a.record:
        rec = {}
        if os.path.isfile(a.record):
            with open(a.record) as fh:
                rec = json.load(fh)
        rec["measured"] = {"output_interval_max": max(dts_all) if dts_all else None,
                           "cr_max": max(crs_all) if crs_all else None, "freezing_range": rng,
                           "points": len(pts), "converted": len(out), "unmelted": unmelted, "unfinished": unfinished,
                           "multi_cycle_points": multi, "cycles_max": max(ncyc) if ncyc else 0,
                           "cycle_policy": a.cycle, "tliq": a.tliq, "tsol": a.tsol}
        with open(a.record, "w") as fh:
            json.dump(rec, fh, ensure_ascii=False, indent=2)
        print(f"# 実測値を {a.record} の measured に記録（source/frame/interpolation/remelt は人が記入。templates/thermal_transfer.json）", file=sys.stderr)
    bad_s = False
    if ratios:
        lim = th.get("V1.sampling_ratio_max", 0.2)
        mx = max(ratios)
        bad_s = mx > lim
        print(f"# 出力間隔×冷却速度/凝固温度範囲 最大 {mx:.3g}（上限 {th.fmt('V1.sampling_ratio_max')}）"
              + (" → 超過: 液相線通過を取りこぼし/冷却速度が粗い。出力間隔を短く" if bad_s else ""), file=sys.stderr)
    else:
        print("# 出力間隔比は --tsol か --freezing-range が無いので未判定", file=sys.stderr)
    return 1 if (chk and chk["invalid"]) or not out or bad_s else 0


def cmd_check(a, th):
    rows = read_rows(a.file, a.cols, header=not a.no_header)
    r = check_rows(rows, a.bbox, tuple(a.cols))
    frac = r["invalid"] / r["n"] if r["n"] else 1.0
    lim = th.get("V1.temp_invalid_fraction_max", 0.0)
    bad_s = False
    if a.dt_out and a.freezing_range and r["cr"]:
        ratio = r["cr"][1] * a.dt_out / a.freezing_range
        lim2 = th.get("V1.sampling_ratio_max", 0.2)
        bad_s = ratio > lim2
        print(f"出力間隔比 max(cr)*dt_out/凝固温度範囲 = {ratio:.3g}（{th.fmt('V1.sampling_ratio_max')}）")
    print(f"点数 {r['n']}, 無効 {r['invalid']} ({frac:.3g}): nonfinite={r['nonfinite']} tm>=tl={r['order']} "
          f"cr<=0={r['cr_nonpositive']} 範囲外={r['outside']}; cr 範囲 {r['cr']}; {th.fmt('V1.temp_invalid_fraction_max')}")
    return 1 if frac > lim or bad_s else 0


def cmd_cfl(a, th):
    if a.vmax is None:
        if not a.coef or a.dT is None:
            sc.bad_input("--vmax か (--coef A B C D と --dT) が必要")
        A, B, C, D = a.coef
        v = ((A * a.dT + B) * a.dT + C) * a.dT + D
    else:
        v = a.vmax
    lim = th.get("V1.cfl_max", 0.5)
    c = v * a.dt / a.cell_size
    print(f"V = {v:g}, V*dt/dx = {c:.4g}（上限 {th.fmt('V1.cfl_max')}）, dt 上限 = {lim * a.cell_size / v:g}")
    return 1 if c > lim else 0


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sc.add_threshold_args(p)
    sub = p.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("rates")
    r.add_argument("--G", type=float, required=True, help="K/m")
    r.add_argument("--R", type=float, help="凝固速度 m/s")
    r.add_argument("--cr", type=float, help="冷却速度 K/s（R = cr/G）")
    r.add_argument("--n0", type=float, help="核密度 m^-3")
    r.add_argument("--dtn", type=float, default=0.0, help="核生成過冷度 K")
    r.add_argument("--dtc", type=float, help="柱状先端過冷度 K")
    r.add_argument("--a", type=float)
    r.add_argument("--n", type=float)
    c = sub.add_parser("convert")
    c.add_argument("--csv", required=True)
    c.add_argument("--tliq", type=float, required=True)
    c.add_argument("--tsol", type=float)
    c.add_argument("--cols", nargs=5, default=["x", "y", "z", "t", "T"])
    c.add_argument("--cycle", choices=["first", "last"], default="last")
    c.add_argument("--freezing-range", type=float, help="凝固温度範囲 K（既定 tliq-tsol）")
    c.add_argument("--record", help="thermal_transfer.json に実測値（measured）を書く。ガードレールが読む")
    c.add_argument("--out")
    k = sub.add_parser("check")
    k.add_argument("--file", required=True)
    k.add_argument("--cols", nargs=6, default=["x", "y", "z", "tm", "tl", "cr"])
    k.add_argument("--no-header", action="store_true")
    k.add_argument("--bbox", nargs=6, type=float)
    k.add_argument("--dt-out", type=float, help="元の熱履歴の出力間隔（cr と同じ時間単位）")
    k.add_argument("--freezing-range", type=float, help="凝固温度範囲 K")
    h = sub.add_parser("sha256")
    h.add_argument("file")
    f = sub.add_parser("cfl")
    f.add_argument("--vmax", type=float)
    f.add_argument("--coef", nargs=4, type=float)
    f.add_argument("--dT", type=float)
    f.add_argument("--cell-size", type=float, required=True)
    f.add_argument("--dt", type=float, required=True)
    a = p.parse_args(argv)
    if a.cmd == "sha256":
        if not os.path.isfile(a.file):
            sc.bad_input(f"ファイルがない: {a.file}")
        with open(a.file, "rb") as fh:
            print(hashlib.sha256(fh.read()).hexdigest())
        return 0
    th = sc.load_thresholds(sc.locate(__file__, "thresholds.json"), None, a.threshold)
    for path in (getattr(a, "csv", None), getattr(a, "file", None)):
        if path and not os.path.isfile(path):
            sc.bad_input(f"ファイルがない: {path}")
    return {"rates": lambda: cmd_rates(a) or 0, "convert": lambda: cmd_convert(a, th),
            "check": lambda: cmd_check(a, th), "cfl": lambda: cmd_cfl(a, th)}[a.cmd]()


if __name__ == "__main__":
    sys.exit(main())
