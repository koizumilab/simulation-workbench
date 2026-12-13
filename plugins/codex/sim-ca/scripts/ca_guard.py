#!/usr/bin/env python3
"""guardrails.json の script ルール用判定。熱履歴 → 組織予測の受け渡し記録（thermal_transfer.json）を検査する。

  uv run python scripts/ca_guard.py <rule> <dir> [--record FILE] [--workspace DIR] [--threshold K=V]
rule: interval | crossing | remelt | provenance | frame | interpolation | depends | memfit
  memfit: 領域セル数 × V0.bytes_per_cell ≤ GPU メモリ（<workspace>/environment.yaml hardware.gpu.memory_gb）。--workspace 必須。
          バイト数 null・environment.yaml なし・領域不明は UNKNOWN、GPU 無し/CPU バックエンドは対象外（PASS）。
  dir: job_dir（depends は exp_dir）。記録は <job_dir>/thermal_transfer.json。
  （exp_dir = job_dir/../..）。ca_thermal.py convert --record が measured を書き、source/frame/interpolation/remelt は人が記入。
終了コード（guardrails の規約）: 0 pass / 1 fail / 2 判定不能（記録なし・未記入）。stdout に根拠を 1 行以上。
"""
import argparse
import hashlib
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import simcheck as sc  # noqa: E402


def out(code, msg):
    print(msg)
    return code


def find_record(d, explicit):
    cands = [explicit] if explicit else [os.path.join(d, "thermal_transfer.json")]
    for c in cands:
        if c and os.path.isfile(c):
            with open(c) as f:
                return os.path.normpath(c), json.load(f)
    return None, None


def blank(v):
    return v in (None, "", [], {})


def _dig(d, *keys):
    for k in keys:
        d = d.get(k) if isinstance(d, dict) else None
    return d


def memfit(a, th):
    """job_dir で GPU メモリに領域が収まるか。推測値は使わない（bytes_per_cell が null なら UNKNOWN）。"""
    if not a.workspace:
        return sc.guard_result(None, "--workspace が必要（environment.yaml の場所）")
    env_path = os.path.join(a.workspace, "environment.yaml")
    if not os.path.isfile(env_path):
        return sc.guard_result(None, f"{env_path} がない（setup-environment で作成）")
    env = sc.load_yaml(env_path) or {}
    gpu = _dig(env, "hardware", "gpu")
    backend = str(_dig(env, "code", "build", "backend") or "").lower()
    if gpu in (None, "none", "", [], {}) or backend in ("serial", "openmp", "threads"):
        return sc.guard_result(True, f"GPU なし/CPU バックエンド（hardware.gpu={gpu!r}, backend={backend or 'unknown'}）: 対象外")
    entries = gpu if isinstance(gpu, list) else [gpu]
    mems = [e.get("memory_gb") for e in entries if isinstance(e, dict)]
    mems = [m for m in mems if isinstance(m, (int, float)) and not isinstance(m, bool) and m > 0]
    if not mems:
        return sc.guard_result(None, f"{env_path}: hardware.gpu.memory_gb が数値で記録されていない")
    bpc = th.get("V0.bytes_per_cell")
    if not isinstance(bpc, (int, float)) or isinstance(bpc, bool) or bpc <= 0:
        return sc.guard_result(None, "V0.bytes_per_cell が未設定（null）。ExaCA の version 依存。smoke test の実測から metadata.yaml verification.thresholds に設定")
    exp_dir = os.path.normpath(os.path.join(a.dir, "..", ".."))
    job = sc.load_yaml(os.path.join(a.dir, "job.yaml")) if os.path.isfile(os.path.join(a.dir, "job.yaml")) else {}
    meta = sc.load_yaml(os.path.join(exp_dir, "metadata.yaml")) if os.path.isfile(os.path.join(exp_dir, "metadata.yaml")) else {}
    dom = _dig(job, "params", "domain_cells") or _dig(meta, "design", "fixed", "domain_cells") or _dig(meta, "system", "domain_cells")
    if not (isinstance(dom, list) and len(dom) == 3 and all(isinstance(v, int) and v > 0 for v in dom)):
        return sc.guard_result(None, f"domain_cells（[nx, ny, nz]）が job.yaml params / metadata にない（{dom!r}）")
    ranks = _dig(job, "params", "ranks") or 1
    cells = dom[0] * dom[1] * dom[2]
    per_dev = cells / ranks  # 1 rank = 1 GPU で Y 方向に均等分割と仮定（ghost・温度データは bytes_per_cell に含める）
    need, cap = per_dev * bpc, min(mems) * 1024 ** 3
    return sc.guard_result(need <= cap,
               f"1 GPU あたり {per_dev:.3g} セル × {bpc:g} B = {need / 1024 ** 3:.3g} GiB / GPU {min(mems):g} GiB（最小の型番、ranks={ranks}）"
               f"（{th.fmt('V0.bytes_per_cell')}）。1 rank = 1 GPU は要確認")


def file_rule(a, th):
    import ca_common as cc
    if a.rule == "solidified":
        _, data = cc.read_grid(a.dir, a.layout, a.shape)
        uf = sum(1 for v in data if v == a.unsolidified_id) / len(data)
        lim = th.get("V1.unsolidified_fraction_max", 0.0)
        return out(0 if uf <= lim else 1, f"{a.dir}: 未凝固セル(ID={a.unsolidified_id}) {uf:.3g}（{th.fmt('V1.unsolidified_fraction_max')}）")
    if a.rule == "cet":
        # 入力 JSON: {"params": {"n0": m^-3, "dtn": K, "dtc": K | "a","n"}, "points": [{"G": K/m, "R": m/s, "observed": "columnar|mixed|equiaxed"}]}
        import simthermal as st
        with open(a.dir) as f:
            d = json.load(f)
        prm, pts = d.get("params", {}), d.get("points", [])
        if not pts or "n0" not in prm:
            return out(2, f"{a.dir}: params.n0 と points が必要")
        bad = 0
        for pt in pts:
            dtc = prm["dtc"] if "dtc" in prm else st.tip_undercooling(pt["R"], prm["a"], prm["n"])
            gcol, geq = (st.hunt_g_crit(prm["n0"], prm.get("dtn", 0.0), dtc, f) for f in (0.0066, 0.49))
            pred = "columnar" if pt["G"] > gcol else ("equiaxed" if pt["G"] < geq else "mixed")
            if {pred, pt["observed"]} == {"columnar", "equiaxed"}:  # 柱状 vs 等軸の正反対だけを不一致とする
                bad += 1
        fr = bad / len(pts)
        lim = th.get("V6.cet_mismatch_frac_max", 0.2)
        return out(0 if fr <= lim else 1, f"{a.dir}: Hunt と正反対の判定 {bad}/{len(pts)}（{th.fmt('V6.cet_mismatch_frac_max')}）。係数・ΔTc は文献で要確認")
    if a.rule == "orientation":
        vals = []
        with open(a.dir) as f:
            for line in f:
                t = line.split("#")[0].strip().replace(",", " ").split()
                vals += t[:1]
        if not vals:
            return out(2, f"{a.dir}: 粒ごとの方位クラス ID（1 行 1 粒）がない")
        from collections import Counter
        top = Counter(vals).most_common(1)[0]
        fr = top[1] / len(vals)
        lim = th.get("V6.orientation_max_class_fraction", 0.3)
        return out(0 if fr <= lim else 1, f"{a.dir}: 最多方位クラス {top[0]} が {fr:.3g}（{th.fmt('V6.orientation_max_class_fraction')}）。集合組織を意図する系では閾値を上書き")
    if a.rule == "epitaxy":
        if not a.initial or a.interface_row is None:
            return out(2, "--initial と --interface-row が必要")
        d1, g1 = cc.read_grid(a.dir, a.layout, a.shape)
        d0, g0 = cc.read_grid(a.initial, a.layout, a.shape)
        if d0 != d1:
            return out(2, f"寸法が違う: 最終 {d1} / 初期 {d0}")
        nx, ny, nz = d1
        k = a.interface_row
        def plane(g, j):
            if a.axis == "y":
                return [g[x + nx * (j + ny * z)] for z in range(nz) for x in range(nx)]
            return [g[x + nx * (y + ny * j)] for y in range(ny) for x in range(nx)]
        ext = d1[1] if a.axis == "y" else d1[2]
        if not 1 <= k < ext:
            return out(2, f"--interface-row {k} が範囲外（1..{ext - 1}）")
        sub = set(plane(g0, k - 1)) - {a.unsolidified_id}
        cur = plane(g1, k)
        fr = sum(1 for v in cur if v in sub) / len(cur)
        lim = th.get("V5.epitaxy_fraction_min", 0.9)
        return out(0 if fr >= lim else 1, f"{a.dir}: 界面直上の {fr:.3g} が基板粒を継承（{th.fmt('V5.epitaxy_fraction_min')}）")


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("rule", choices=["interval", "crossing", "remelt", "provenance", "frame", "interpolation", "depends",
                                       "solidified", "cet", "orientation", "epitaxy", "memfit"])
    p.add_argument("dir")
    p.add_argument("--record")
    p.add_argument("--workspace")
    p.add_argument("--layout", default="grid2d")
    p.add_argument("--shape", nargs=3, type=int)
    p.add_argument("--unsolidified-id", type=int, default=0)
    p.add_argument("--initial", help="epitaxy: 初期状態（基板）の粒 ID 配列")
    p.add_argument("--interface-row", type=int, help="epitaxy: 溶融/凝固が始まる最初の行（grid2d は y、3D は --axis）")
    p.add_argument("--axis", choices=["y", "z"], default="y")
    sc.add_threshold_args(p)
    a = p.parse_args(argv)
    file_rules = ("solidified", "cet", "orientation", "epitaxy")
    if a.rule in file_rules:
        if not os.path.isfile(a.dir):
            return out(2, f"ファイルがない: {a.dir}")
    elif not os.path.isdir(a.dir):
        return out(2, f"ディレクトリがない: {a.dir}")
    th = sc.load_thresholds(sc.locate(__file__, "thresholds.json"), None, a.threshold)
    if a.rule in file_rules:
        return file_rule(a, th)
    if a.rule == "memfit":
        return memfit(a, th)
    if a.rule == "depends":
        md = os.path.join(a.dir, "metadata.yaml")
        if not os.path.isfile(md):
            return out(2, f"metadata.yaml がない: {md}")
        text = open(md, errors="replace").read()
        if not re.search(r"^\s*type:\s*external\b", text, re.M):
            return out(0, "temperature_source.type が external でない（解析的温度場）: 対象外")
        m = re.search(r"^\s*depends_on:\s*\[([^\]]*)\]", text, re.M) or re.search(r"^\s*depends_on:\s*\n(\s*-\s*\S+)", text, re.M)
        dep = re.search(r"^\s*depends_on_exp:\s*(\S+)", text, re.M)
        ok = bool(m and m.group(1).strip()) and bool(dep and dep.group(1) not in ("null", '""', "''"))
        return out(0 if ok else 1, "design.depends_on と system.temperature_source.depends_on_exp " + ("あり" if ok else "のどちらかが空（external なのに上流 exp を参照していない）"))
    path, rec = find_record(a.dir, a.record)
    if rec is None:
        return out(2, f"thermal_transfer.json が見つからない（{a.dir}）。templates/thermal_transfer.json から作成")
    me = rec.get("measured") or {}
    if a.rule == "interval":
        iv, cr, rg = me.get("output_interval_max"), me.get("cr_max"), me.get("freezing_range")
        if None in (iv, cr, rg):
            return out(2, f"{path}: measured に output_interval_max/cr_max/freezing_range がない（convert --record --tsol）")
        ratio = cr * iv / rg
        lim = th.get("V1.sampling_ratio_max", 0.2)
        return out(0 if ratio <= lim else 1, f"{path}: cr_max*dt/凝固温度範囲={ratio:.3g}（{th.fmt('V1.sampling_ratio_max')}）")
    if a.rule == "crossing":
        n, un = me.get("points"), me.get("unfinished")
        if not n or un is None:
            return out(2, f"{path}: measured に points/unfinished がない")
        fr = un / n
        lim = th.get("V1.unfinished_fraction_max", 0.0)
        return out(0 if fr <= lim else 1, f"{path}: 液相線を上回ったまま記録が終わる点 {un}/{n}（{th.fmt('V1.unfinished_fraction_max')}）")
    if a.rule == "remelt":
        multi = me.get("multi_cycle_points")
        if multi is None:
            return out(2, f"{path}: measured.multi_cycle_points がない")
        if not multi:
            return out(0, f"{path}: 再溶融点なし（cycles_max={me.get('cycles_max')}）")
        rm = rec.get("remelt") or {}
        ok = not blank(rm.get("policy")) and not blank(rm.get("note"))
        return out(0 if ok else 1, f"{path}: 再溶融 {multi} 点（cycles_max={me.get('cycles_max')}, 採用 {me.get('cycle_policy')}）; remelt.policy/note " + ("記入あり" if ok else "未記入（check.md/thermal-coupling.md §3）"))
    if a.rule in ("frame", "interpolation"):
        key = "frame" if a.rule == "frame" else "interpolation"
        need = (("origin", "axes", "length_unit", "time_unit", "time_origin") if key == "frame" else ("space", "time"))
        blk = rec.get(key) or {}
        miss = [k for k in need if blank(blk.get(k))]
        return out(1 if miss else 0, f"{path}: {key} " + (f"未記入 {miss}" if miss else "記入あり"))
    if a.rule == "provenance":
        s = rec.get("source") or {}
        miss = [k for k in ("depends_on_exp", "path", "sha256") if blank(s.get(k))]
        if miss:
            return out(1, f"{path}: source 未記入 {miss}")
        cands = [s["path"]] + ([os.path.join(a.workspace, s["path"])] if a.workspace else []) + [os.path.join(os.path.dirname(path), s["path"])]
        f = next((c for c in cands if os.path.isfile(c)), None)
        if f is None:
            return out(2, f"{path}: source.path が見つからない（{s['path']}。--workspace を指定）")
        with open(f, "rb") as fh:
            h = hashlib.sha256(fh.read()).hexdigest()
        return out(0 if h == s["sha256"] else 1, f"{f}: sha256 {'一致' if h == s['sha256'] else '不一致（記録 ' + s['sha256'][:12] + ' / 実体 ' + h[:12] + '）'}")


if __name__ == "__main__":
    sys.exit(main())
