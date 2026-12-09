#!/usr/bin/env python3
"""V5 物理整合: エネルギー収支（陽解法・動的）と反力釣合い。job.yaml 用 YAML を出力。

energy: CSV（列見出しに ALLIE, ALLKE, ALLWK 必須。ALLAE, ALLVD, ALLFD, ETOTAL 任意。Abaqus 履歴出力を CSV 化したもの）
  uv run python scripts/fem_balance.py energy energy.csv [--quasi-static] [--run-dir RUN] [--threshold V5.allae_allie_max=0.1]
reaction: 反力総和と外力（数値直接 or CSV の最終行）
  uv run python scripts/fem_balance.py reaction --reactions R1 R2 ... --applied F [--run-dir RUN]
  uv run python scripts/fem_balance.py reaction --csv reaction.csv [--reaction-cols RF ...] [--applied-col APPLIED]
    （列名は大文字化して照合。既定: 反力列 RF、外力列 APPLIED。最終行の値を使う）
閾値（thresholds.json）: V5.etotal_drift_rel, V5.allae_allie_max, V5.allke_allie_max, V5.allie_min_frac, V5.reaction_balance_rel
--run-dir: metadata.yaml の verification.thresholds を読むための run ディレクトリ（省略可）。
ALLAE 列がなく他が pass のとき V5 は unknown（YAML は出力）で exit 2（ガードは exit code のみ参照）。
終了コード: 0 = pass, 1 = fail, 2 = 入力不正 / unknown
"""
import argparse
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import simcheck as sc  # noqa: E402
from fem_common import load_columns, thresholds  # noqa: E402


def cmd_energy(a):
    th = thresholds(__file__, a.run_dir, a.threshold)
    c = load_columns(a.csv)
    for k in ("ALLIE", "ALLKE", "ALLWK"):
        if k not in c or not c[k]:
            sc.bad_input(f"列 {k} がない（検出列: {sorted(c)}）")
    n = len(c["ALLIE"])
    g = lambda k: c.get(k) or [0.0] * n
    ie, ke, wk = c["ALLIE"], c["ALLKE"], c["ALLWK"]
    if c.get("ETOTAL") and len(c["ETOTAL"]) == n:
        et, src = c["ETOTAL"], "ETOTAL 列"
    else:
        et = [ie[i] + ke[i] + g("ALLVD")[i] + g("ALLFD")[i] - wk[i] for i in range(n)]
        src = "ALLIE+ALLKE+ALLVD+ALLFD-ALLWK から算出"
    iemax = max(abs(x) for x in ie)
    frac = th["V5.allie_min_frac"]
    sel = [i for i in range(n) if abs(ie[i]) >= frac * iemax]
    if not sel:
        sc.bad_input("ALLIE が全域で 0")
    ke_ie = max(ke[i] / ie[i] for i in sel)
    ae = c.get("ALLAE")
    ae_ie = max(ae[i] / ie[i] for i in sel) if ae and len(ae) == n else None
    scale = max(max(abs(x) for x in ie), max(abs(x) for x in ke), max(abs(x) for x in wk))
    drift = max(abs(x - et[0]) for x in et) / scale if scale else 0.0
    keys = ["V5.etotal_drift_rel", "V5.allie_min_frac"]
    res = {"ETOTAL 変動/最大エネルギー": (drift, th["V5.etotal_drift_rel"])}
    if ae_ie is not None:
        res["max ALLAE/ALLIE"] = (ae_ie, th["V5.allae_allie_max"])
        keys.append("V5.allae_allie_max")
    if a.quasi_static:
        res["max ALLKE/ALLIE"] = (ke_ie, th["V5.allke_allie_max"])
        keys.append("V5.allke_allie_max")
    bad = [f"{k}={v:.3g}>{t:g}" for k, (v, t) in res.items() if v > t]
    ev = (f"{a.csv}: ETOTAL変動 {drift:.3g}（{src}）, max ALLKE/ALLIE {ke_ie:.3g}"
          + (f", max ALLAE/ALLIE {ae_ie:.3g}" if ae_ie is not None else ", ALLAE 列なし")
          + f"（ALLIE >= {frac:g}*max の {len(sel)}/{n} 点で評価）; {th.fmt(*keys)}")
    comments = []
    if not a.quasi_static:
        ev += "; 準静的判定なし（--quasi-static で ALLKE/ALLIE を判定）"
    if bad:
        v = sc.Verdict("V5", "fail", ev + "; 超過: " + ", ".join(bad))
        f = sc.Failure("physical", "conservation", "エネルギー収支の閾値超過: " + ", ".join(bad),
                       v.evidence)
        return sc.emit([v], failure=f)
    if ae_ie is None:
        comments.append("ALLAE が無く アワーグラス/人工エネルギーを未判定 → unknown")
        sc.emit([sc.Verdict("V5", "unknown", ev)], comments=comments)
        return sc.EXIT_BAD_INPUT          # ガードは exit code のみ参照: unknown は 2
    return sc.emit([sc.Verdict("V5", "pass", ev)])


def cmd_reaction(a):
    th = thresholds(__file__, a.run_dir, a.threshold)
    if a.csv:
        c = load_columns(a.csv)
        cols = [x.upper() for x in a.reaction_cols] + [a.applied_col.upper()]
        for k in cols:
            if not c.get(k):
                sc.bad_input(f"列 {k} がない（検出列: {sorted(c)}）")
        a.reactions, a.applied = [c[k.upper()][-1] for k in a.reaction_cols], c[a.applied_col.upper()][-1]
    elif a.reactions is None or a.applied is None:
        sc.bad_input("--reactions と --applied、または --csv が必要")
    s = sum(a.reactions)
    if a.applied == 0:
        sc.bad_input("--applied が 0")
    tol = th["V5.reaction_balance_rel"]
    rel = abs(abs(s) - abs(a.applied)) / abs(a.applied)
    ev = f"反力総和 {s:.6g} vs 外力 {a.applied:.6g}: 相対差 {rel:.3g}; {th.fmt('V5.reaction_balance_rel')}"
    if rel <= tol:
        return sc.emit([sc.Verdict("V5", "pass", ev)])
    v = sc.Verdict("V5", "fail", ev)
    f = sc.Failure("physical", "conservation", "反力と外力が釣り合わない（拘束・荷重の取り違え、反復打切りを切り分け）", ev)
    return sc.emit([v], failure=f)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    e = sub.add_parser("energy")
    e.add_argument("csv")
    e.add_argument("--quasi-static", action="store_true", help="ALLKE/ALLIE も判定")
    e.set_defaults(f=cmd_energy)
    r = sub.add_parser("reaction")
    r.add_argument("--reactions", type=float, nargs="+")
    r.add_argument("--applied", type=float)
    r.add_argument("--csv", help="反力・外力の履歴 CSV（最終行を使う）")
    r.add_argument("--reaction-cols", nargs="+", default=["RF"])
    r.add_argument("--applied-col", default="APPLIED")
    r.set_defaults(f=cmd_reaction)
    for p in (e, r):
        p.add_argument("--run-dir", help="metadata.yaml 探索用の run ディレクトリ（省略可）")
        sc.add_threshold_args(p)
    a = ap.parse_args()
    sys.exit(a.f(a))


if __name__ == "__main__":
    main()
