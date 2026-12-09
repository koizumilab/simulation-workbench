#!/usr/bin/env python3
"""Phase Field のログ + 表形式出力 CSV から V0/V1/V5（一部）を判定し、job.yaml の verification に貼れる YAML を出す。標準ライブラリのみ。

  uv run python scripts/pf_check.py runs/1 [--code auto|moose|micress] [--patterns FILE.json] [--log FILE] [--csv FILE]
      [--t-end T] [--energy-col total_F] [--mass-col total_c] [--no-energy] [--threshold KEY=VALUE ...]

- V0: PBS 層（classify_pbs）→ ログのエラー規則 → nan/inf・発散・打切り → 終了マーカー・到達時刻
- V1: 非線形反復の上限到達・時間刻み縮小の頻度・dt 張り付き（ステップ行パターンがある場合）
- V5: 全自由エネルギーの単調非増加・総組成の保存・φ 範囲（CSV に列がある場合）。相分率と状態図は pf_scheil.py
- ログ文言は pf_patterns.py の既定（コード別）+ --patterns JSON。MICRESS の既定は未検証（要確認）
- --code auto: run_dir か job ディレクトリに *.dri があれば micress、なければ moose
閾値は thresholds.json（--threshold で上書き）。終了コード: fail なし=0, fail あり=1, 入力不正=2。
"""
import argparse
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import simcheck as sc  # noqa: E402
import pf_patterns  # noqa: E402
from pf_common import check_energy, check_mass, detect_code, find_csv, find_log, parse_log, pick, read_csv  # noqa: E402

def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("run_dir")
    ap.add_argument("--code", choices=["auto", "moose", "micress"], default="auto")
    ap.add_argument("--patterns", help="ログ文言パターンの JSON（pf_patterns.py のキー）。既定を上書き")
    ap.add_argument("--log")
    ap.add_argument("--csv")
    ap.add_argument("--t-end", type=float, help="予定終了時刻（到達確認）")
    ap.add_argument("--time-col", default="time")
    ap.add_argument("--energy-col", default="total_F")
    ap.add_argument("--mass-col", default="total_c")
    ap.add_argument("--phi-min-col")
    ap.add_argument("--phi-max-col")
    ap.add_argument("--bounds", nargs=2, type=float, default=[0.0, 1.0], metavar=("LO", "HI"))
    ap.add_argument("--nl-max-its", type=int, default=50, help="非線形反復の上限（ソルバ設定。MOOSE 既定 50）")
    ap.add_argument("--no-energy", action="store_true", help="F 単調性を判定しない（ノイズ・外力あり・非等温）")
    sc.add_threshold_args(ap)
    a = ap.parse_args(argv)

    if not os.path.isdir(a.run_dir):
        sc.bad_input(f"run_dir がない: {a.run_dir}")
    override = None
    if a.patterns:
        try:
            with open(a.patterns) as f:
                override = json.load(f)
        except (OSError, ValueError) as e:
            sc.bad_input(f"--patterns を読めない: {e}")
    code = a.code if a.code != "auto" else (override or {}).get("code") or detect_code(a.run_dir)
    if code not in pf_patterns.DEFAULTS:
        sc.bad_input(f"未対応の code: {code}")
    P = pf_patterns.get_patterns(code, override)
    try:
        th = sc.load_thresholds(sc.locate(__file__, "thresholds.json"), sc.find_metadata(a.run_dir), a.threshold)
    except (OSError, ValueError) as e:
        sc.bad_input(f"閾値を読めない: {e}")

    log = a.log or find_log(a.run_dir)
    csvp = a.csv or find_csv(a.run_dir)
    out, notes, fails = [], [f"code={code}" + ("（MICRESS 既定パターンは未検証・要確認）" if code == "micress" and not override else "")], []
    V = sc.Verdict
    head, cols = ([], {})
    tcsv = None
    if csvp and os.path.isfile(csvp):
        head, cols = read_csv(csvp)
        tcsv = cols.get(a.time_col)

    pbs = sc.classify_pbs(a.run_dir)
    rec = sc.read_run_record(a.run_dir)

    # ---- V0 / V1
    if log and os.path.isfile(log):
        L = parse_log(log, P)
        st = L["steps"]
        t_last = st[-1]["t"] if st else None
        t_reach = max([x for x in [t_last, tcsv[-1] if tcsv else None] if x is not None], default=None)
        probs, f0 = [], []
        if pbs:
            probs.append(f"PBS: {pbs.category}/{pbs.subcategory}")
            f0.append(pbs)
        warn = []
        for rule, ln, txt in L["hits"]:
            msg = f"{os.path.basename(log)}:{ln}: {txt}"
            if rule.get("severity", "fail") == "fail":
                probs.append(rule["detail"])
                f0.append(sc.Failure(rule["category"], rule.get("subcategory", ""), rule["detail"], msg))
            else:
                warn.append(msg)
                notes.append(f"V0 要確認（warn 規則）: {rule['detail']} — {msg}")
        if L["bad"]:
            probs.append(f"nan/inf（ログ行 {L['bad']}）")
            f0.append(sc.Failure("numerical", "nan", f"nan/inf が出現（行 {L['bad']}）", f"{log}:{L['bad'][0]}"))
        if L["div"]:
            sub = "nonconvergence" if any("MAX_IT" in d for d in L["div"]) else "divergence"
            probs.append("発散 " + ",".join(L["div"]))
            f0.append(sc.Failure("numerical", sub, "非線形ソルバが発散: " + ",".join(L["div"]), f"{log}: {','.join(L['div'])}"))
        if L["aborted"]:
            probs.append(f"打切り '{L['aborted'][1]}'")
            f0.append(sc.Failure("numerical", "nonconvergence", "時間刻みを縮小しても収束せず打切り", f"{log}:{L['aborted'][0]}: {L['aborted'][1]}"))
        marker_cfg = bool(P.get("finished"))
        if marker_cfg and not L["finished"]:
            probs.append("終了マーカーなし")
        if a.t_end is not None and (t_reach is None or t_reach < a.t_end * (1 - 1e-9)):
            probs.append(f"終了時刻 {t_reach} < 予定 {a.t_end}")
        if probs and not f0:
            f0.append(sc.Failure("unknown", "", "終了マーカー・到達時刻が不足。ログから原因を特定できない（要確認）", f"{log}: " + "; ".join(probs)))
        if probs:
            out.append(V("V0", "fail", f"{log}: " + "; ".join(probs)))
            fails += f0
        elif marker_cfg:
            out.append(V("V0", "pass", f"{log}: 終了マーカーあり, nan/inf・発散なし, 最終 t={t_reach}"))
        elif rec.get("exit_status") == 0 and a.t_end is not None and not warn:
            out.append(V("V0", "pass", f"{log}: Exit_status=0, 最終 t={t_reach} >= {a.t_end}, nan/inf なし（終了マーカー未設定）"))
        else:
            out.append(V("V0", "unknown", f"{log}: 終了マーカー未設定（--patterns の finished）。Exit_status・ログ末尾を人が確認"
                         + (f"。warn 規則 {len(warn)} 件" if warn else "")))

        if st and any(s["dt"] for s in st):
            dts = [s["dt"] for s in st if s["dt"]]
            fr = L["cutbacks"] / len(st)
            p1, f1 = [], []
            its = max(s["its"] for s in st)
            if L["nl_seen"] and its >= a.nl_max_its:
                p1.append(f"非線形反復が上限 {a.nl_max_its} に到達")
                f1.append(sc.Failure("numerical", "nonconvergence", "非線形反復が上限に到達", f"{log}: max its={its}"))
            if P.get("cutback") and fr > th["V1.cutback_frac_max"]:
                p1.append(f"時間刻み縮小/失敗ステップ比 {fr:.3g} > {th['V1.cutback_frac_max']}")
                f1.append(sc.Failure("numerical", "instability", "時間刻み縮小が多発（dt 過大・初期界面・許容の過剰な厳しさ）", f"{log}: {L['cutbacks']}/{len(st)} steps"))
            if dts[-1] < th["V1.dt_collapse_ratio"] * max(dts):
                p1.append(f"dt 張り付き（最終 {dts[-1]:.3g} < {th['V1.dt_collapse_ratio']} x 最大 {max(dts):.3g}）")
                f1.append(sc.Failure("numerical", "instability", "dt が最大値に対し極小に張り付き（硬い挙動・不安定）", f"{log}: dt {dts[-1]:.3g} vs max {max(dts):.3g}"))
            ev = f"{log}: steps={len(st)}, dt {min(dts):.3g}..{max(dts):.3g}（最終 {dts[-1]:.3g}）, 縮小/失敗={L['cutbacks']}"
            if L["nl_seen"]:
                ev += f", 非線形反復 max={its}"
            ev += "; 閾値 " + th.fmt("V1.cutback_frac_max", "V1.dt_collapse_ratio")
            if not P.get("cutback"):
                notes.append("V1: cutback パターン未設定のため縮小回数は未評価")
            if p1:
                out.append(V("V1", "fail", ev + " | " + "; ".join(p1)))
                fails += f1
            else:
                out.append(V("V1", "pass", ev))
        else:
            out.append(V("V1", "unknown", f"{log}: ステップ行（時刻・dt）のパターン未設定/一致なし（--patterns の step）。陽解法・他コードは dt/dt_crit を記録（pf_params.py --dt）"))
    else:
        why = "ログが見つからない（--log で指定）"
        out.append(V("V0", "fail", f"{why}; {pbs.evidence}") if pbs else V("V0", "unknown", why))
        if pbs:
            fails.append(pbs)
        out.append(V("V1", "unknown", why))

    # ---- V5（部分）
    v5, v5ev, f5 = [], [], []
    if not cols:
        out.append(V("V5", "unknown", "表形式出力の CSV が見つからない（--csv で指定。MICRESS の表は pf_scheil.py --export-csv で CSV 化）"))
    elif not tcsv:
        out.append(V("V5", "unknown", f"CSV に時間列 '{a.time_col}' なし（列: {head}）"))
    else:
        if not a.no_energy:
            ok, ev, fl = check_energy(cols, a.energy_col, th)
            if ok is None:
                notes.append(f"V5: {ev}")
            else:
                v5.append(ok); v5ev.append(ev); f5 += [fl] if fl else []
        ok, ev, fl = check_mass(cols, a.mass_col, th)
        if ok is None:
            notes.append(f"V5: {ev}")
        else:
            v5.append(ok); v5ev.append(ev); f5 += [fl] if fl else []
        for col, which in ((a.phi_min_col, "min"), (a.phi_max_col, "max")):
            if col:
                v = cols.get(col)
                if v is None:
                    notes.append(f"V5: 列 '{col}' なし")
                    continue
                lo, hi = a.bounds
                dev = (lo - min(v)) if which == "min" else (max(v) - hi)
                ok = dev <= th["V5.phi_bounds_tol"]
                v5.append(ok)
                v5ev.append(f"φ {which}={(min(v) if which == 'min' else max(v)):.4g}（範囲 [{lo},{hi}] 逸脱 {max(dev, 0):.2g}, {th.fmt('V5.phi_bounds_tol')}）")
                if not ok:
                    f5.append(sc.Failure("physical", "nonphysical", f"φ が範囲 [{lo},{hi}] を逸脱", f"{csvp}: {col}"))
        if not v5:
            out.append(V("V5", "unknown", f"{csvp}: 判定できる列がない（F={a.energy_col}, 組成={a.mass_col}。列: {head}）"))
        else:
            ok5 = all(v5)
            out.append(V("V5", "pass" if ok5 else "fail", f"{csvp}: " + "; ".join(v5ev) + " ※相分率・界面平衡・弾性釣合いは別途（相分率は pf_scheil.py）"))
            fails += f5

    return sc.emit(out, failure=pick(fails), comments=notes)


if __name__ == "__main__":
    sys.exit(main())
