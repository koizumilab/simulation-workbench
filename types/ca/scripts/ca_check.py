#!/usr/bin/env python3
"""ExaCA の run から V0（正常終了・出力完全性）/ V1（温度データ範囲・全セル凝固）を判定し verification YAML を出す。

  uv run python scripts/ca_check.py jobs/<job>/runs/<n> [--log FILE] [--patterns FILE.json] [--restartable]
      [--temperature FILE [--temp-cols x y z tm tl cr] [--dt-out S --freezing-range K]]
      [--grains FILE --layout grid2d|flat|points [--shape nx ny nz] [--unsolidified-id 0]] [--threshold KEY=VAL]
V0: PBS 層（classify_pbs）→ ログのルール（ca_patterns.py。ExaCA の文言は要確認）→ 終了マーカー（設定時）→ 出力ファイル
V1: CA に反復ソルバは無い。代わりに (a) 温度データの有限性・tm<tl・cr>0・出力間隔比、(b) 終了時に未凝固セルが残らないこと。
    どちらの入力も無ければ unknown。ExaCA は標準で restart しない前提（要確認）→ timeout は既定 fix-resources
    （--restartable で extend）。終了コード: fail あり 1 / 入力不正 2 / それ以外 0。
"""
import argparse
import glob
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import simcheck as sc  # noqa: E402
import ca_common as cc  # noqa: E402
import ca_patterns  # noqa: E402
import ca_thermal  # noqa: E402


def find_log(run_dir, explicit, globs):
    if explicit:
        return explicit if os.path.isabs(explicit) or os.path.exists(explicit) else os.path.join(run_dir, explicit)
    for g in globs:
        for h in sorted(glob.glob(os.path.join(run_dir, g))):
            if os.path.isfile(h) and not h.endswith("pbs.log"):
                return h
    return None


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("run_dir")
    p.add_argument("--log")
    p.add_argument("--patterns")
    p.add_argument("--restartable", action="store_true")
    p.add_argument("--temperature")
    p.add_argument("--temp-cols", nargs=6, default=["x", "y", "z", "tm", "tl", "cr"])
    p.add_argument("--dt-out", type=float)
    p.add_argument("--freezing-range", type=float)
    p.add_argument("--grains")
    p.add_argument("--layout", default="grid2d")
    p.add_argument("--shape", nargs=3, type=int)
    p.add_argument("--unsolidified-id", type=int, default=0)
    sc.add_threshold_args(p)
    a = p.parse_args(argv)
    if not os.path.isdir(a.run_dir):
        sc.bad_input(f"run_dir がない: {a.run_dir}")
    extra = None
    if a.patterns:
        with open(a.patterns) as f:
            extra = json.load(f)
    pat = ca_patterns.load(extra)
    th = sc.load_thresholds(sc.locate(__file__, "thresholds.json"), sc.find_metadata(a.run_dir), a.threshold)
    log = find_log(a.run_dir, a.log, pat["log_globs"])
    pbs = sc.classify_pbs(a.run_dir)
    has_pbs = os.path.isfile(os.path.join(a.run_dir, "pbs.log"))
    if not log and not pbs and not has_pbs:
        sc.bad_input(f"ログも pbs.log も見つからない: {a.run_dir}（--log で指定）")
    verdicts, failure, notes = [], None, []

    # ---- V0
    ev, fail0, unk0 = [], None, False
    if pbs:
        if pbs.category == "resource" and pbs.subcategory == "timeout" and not a.restartable:
            pbs.action = "fix-resources"
            pbs.detail += "。ExaCA は標準で restart しない前提のため walltime を増やして再実行（要確認）"
        fail0 = pbs
        ev.append(f"PBS: {pbs.evidence}")
    marker = False
    if log:
        base = os.path.relpath(log, a.run_dir)
        with open(log, errors="replace") as f:
            lines = f.read().splitlines()
        for rule in pat["rules"]:
            rx = re.compile(rule["regex"])
            hit = next(((i, l) for i, l in enumerate(lines, 1) if rx.search(l)), None)
            if not hit:
                continue
            msg = f"{base}:{hit[0]}: {hit[1].strip()[:100]}"
            if rule.get("severity", "fail") == "fail":
                if fail0 is None:
                    fail0 = sc.Failure(rule["category"], rule["subcategory"], rule["detail"], msg)
                ev.append(msg)
            else:
                notes.append(f"{rule['detail']}: {msg}")
        marker = any(re.search(r, l) for r in pat["finished"] for l in lines)
        if pat["finished"] and not marker and fail0 is None:
            fail0 = sc.Failure("software", "other", "終了マーカーなし（途中終了。walltime でなければ原因ログ確認）",
                               f"{base}: {pat['finished']} が無い")
            ev.append("終了マーカーなし")
    else:
        notes.append("アプリのログなし（--log で指定）")
    missing = []
    for g in pat["outputs"]:
        if not glob.glob(os.path.join(a.run_dir, g)):
            missing.append(g)
    if missing and fail0 is None:
        fail0 = sc.Failure("software", "other", "出力ファイルが無い/不完全", f"{a.run_dir}: {missing} なし")
        ev.append(f"出力なし {missing}")
    if fail0:
        verdicts.append(sc.Verdict("V0", "fail", "; ".join(ev) or fail0.evidence))
        failure = fail0
    else:
        es = sc.read_run_record(a.run_dir).get("exit_status")
        ok_markers = bool(pat["finished"]) and marker
        if es == 0 or ok_markers:
            verdicts.append(sc.Verdict("V0", "pass", f"Exit_status={es}, マーカー={'あり' if ok_markers else '未設定'}, "
                                                    f"出力検査={'実施' if pat['outputs'] else '未設定（要確認）'}"))
        else:
            verdicts.append(sc.Verdict("V0", "unknown", "Exit_status 不明で終了マーカー未設定（ca_patterns.py/--patterns を要確認）"))

    # ---- V1
    ev1, bad1, any1, f1 = [], False, False, None
    if a.temperature:
        any1 = True
        if not os.path.isfile(a.temperature):
            sc.bad_input(f"--temperature がない: {a.temperature}")
        rows = ca_thermal.read_rows(a.temperature, a.temp_cols)
        r = ca_thermal.check_rows(rows, None, tuple(a.temp_cols))
        frac = r["invalid"] / r["n"] if r["n"] else 1.0
        ok = frac <= th.get("V1.temp_invalid_fraction_max", 0.0)
        ev1.append(f"温度データ 無効 {r['invalid']}/{r['n']} ({th.fmt('V1.temp_invalid_fraction_max')})")
        if a.dt_out and a.freezing_range and r["cr"]:
            ratio = r["cr"][1] * a.dt_out / a.freezing_range
            ok &= ratio <= th.get("V1.sampling_ratio_max", 0.2)
            ev1.append(f"出力間隔比 {ratio:.3g} ({th.fmt('V1.sampling_ratio_max')})")
        if not ok:
            bad1 = True
            f1 = sc.Failure("input", "parameter", "温度データが無効/粗い（tm>=tl, cr<=0, nan, 出力間隔）", "; ".join(ev1))
    if a.grains:
        any1 = True
        dims, data = cc.read_grid(a.grains, a.layout, a.shape)
        uf = sum(1 for v in data if v == a.unsolidified_id) / len(data)
        ok = uf <= th.get("V1.unsolidified_fraction_max", 0.0)
        ev1.append(f"未凝固セル(ID={a.unsolidified_id}) {uf:.3g} ({th.fmt('V1.unsolidified_fraction_max')})")
        if not ok:
            bad1 = True
            f1 = f1 or sc.Failure("input", "parameter", "未凝固セルが残る（温度データが領域を覆わない/終了時刻不足。要確認）",
                                  ev1[-1])
    if not any1:
        verdicts.append(sc.Verdict("V1", "unknown", "--temperature/--grains 未指定。温度データ範囲と全セル凝固を手動確認"))
    else:
        verdicts.append(sc.Verdict("V1", "fail" if bad1 else "pass", "; ".join(ev1)))
        failure = failure or f1
    return sc.emit(verdicts, failure, notes)


if __name__ == "__main__":
    sys.exit(main())
