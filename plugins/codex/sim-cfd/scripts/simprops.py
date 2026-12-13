#!/usr/bin/env python3
"""物性値 CSV（properties/<system>.csv）と exp の対応を検査するガードレール判定スクリプト。

  simprops.py check <exp_dir> [--schema schema.json]

metadata.yaml の system.properties_file / property_refs / assumptions を検査する（references/core/properties.md）。
  (0) system.properties_required（bool、既定 true）が false なら理由（properties_waiver_reason）を要求して PASS（n/a）。bool 以外・理由なしは FAIL
  (a) property_refs の全 id が CSV に存在し status=verified
  (b) assumptions の各項目に理由がある
  (c) CSV の property_name が schema の property_names 語彙にない行は 2 行目以降に WARN（fail にしない。語彙が無ければ省略）
exit 0 = pass / 1 = fail / 2 = unknown・入力不正。stdout 1 行目 `PASS|FAIL|UNKNOWN: 要約`。
CSV は文字列列を含むため simcheck.read_table（数値表用）ではなく標準の csv で読む。
"""
import argparse
import csv
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import simcheck as sc  # noqa: E402


def vocabulary(schema_path):
    p = schema_path or sc.locate(__file__, "schema.json")
    if not p or not os.path.isfile(p):
        return None
    try:
        with open(p) as f:
            names = json.load(f).get("property_names")
    except ValueError:
        return None
    return set(names) if isinstance(names, list) and names else None


def cmd_check(a):
    exp = os.path.abspath(a.exp_dir)
    my = os.path.join(exp, "metadata.yaml")
    if not os.path.isfile(my):
        return sc.guard_result(None, f"metadata.yaml がない: {exp}")
    try:
        system = sc.load_yaml(my).get("system") or {}
    except (sc.YamlError, ValueError, OSError) as e:
        return sc.guard_result(None, f"metadata.yaml を読めない: {e}")
    pf = str(system.get("properties_file") or "").strip()
    req = system.get("properties_required", True)
    if not isinstance(req, bool):
        return sc.guard_result(False, f"system.properties_required は bool（true|false）: {req!r}")
    if not req:
        reason = str(system.get("properties_waiver_reason") or "").strip()
        if not reason:
            return sc.guard_result(False, "system.properties_required=false だが properties_waiver_reason（理由）が空")
        return sc.guard_result(True, f"n/a: 物性値不要（{reason}）")
    refs = system.get("property_refs") or {}
    assume = system.get("assumptions") or {}
    if not isinstance(refs, dict) or not isinstance(assume, dict):
        return sc.guard_result(None, "system.property_refs / assumptions は mapping であること")
    if not refs and not assume:
        return sc.guard_result(None, "物性の出典が未記録（system.property_refs / assumptions とも空。物性が不要なら system.properties_required: false と properties_waiver_reason）")

    errs = [f"assumptions.{k} に理由がない" for k, v in assume.items() if not str(v or "").strip()]
    rows, extra = {}, []
    if refs:
        if not pf:
            return sc.guard_result(None, "system.properties_file が空（property_refs の参照先 CSV が不明）")
        path = pf if os.path.isabs(pf) else os.path.join(os.path.dirname(os.path.dirname(exp)), pf)
        if not os.path.isfile(path):
            return sc.guard_result(None, f"物性値 CSV がない: {path}")
        with open(path, newline="", encoding="utf-8-sig", errors="replace") as f:
            table = list(csv.DictReader(f))
        if table and "id" not in table[0]:
            return sc.guard_result(None, f"CSV に id 列がない: {path}")
        ids = [(r.get("id") or "").strip() for r in table]
        dup = sorted({i for i in ids if ids.count(i) > 1})
        if dup:
            return sc.guard_result(False, f"CSV の id が重複: {', '.join(dup)}（id は一意）")
        rows = dict(zip(ids, table))
        for k, rid in refs.items():
            r = rows.get(str(rid))
            if r is None:
                errs.append(f"property_refs.{k}: id {rid} が CSV にない")
            elif (r.get("status") or "").strip() != "verified":
                errs.append(f"property_refs.{k}: {rid} は status={(r.get('status') or '').strip() or '空'}（verified のみ可）")
        vocab = vocabulary(a.schema)
        if vocab:
            extra = [f"WARN: {r.get('id')}: property_name '{r.get('property_name')}' が schema.property_names にない（新規名なら note に記載）"
                     for r in table if (r.get("property_name") or "").strip() not in vocab]
    if errs:
        return sc.guard_result(False, f"物性の追跡に {len(errs)} 件の問題\n" + "\n".join(errs + extra))
    msg = f"property_refs {len(refs)} 件が verified、assumptions {len(assume)} 件に理由あり"
    return sc.guard_result(True, msg + ("\n" + "\n".join(extra) if extra else ""))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("check")
    c.add_argument("exp_dir")
    c.add_argument("--schema", help="property_names を持つ schema.json（既定: 同梱の references/type/schema.json）")
    c.set_defaults(fn=cmd_check)
    a = ap.parse_args()
    sys.exit(a.fn(a))


if __name__ == "__main__":
    main()
