#!/usr/bin/env python3
"""「要確認」を含む行を集めて docs/open-questions/ を生成する（標準ライブラリのみ）。

    uv run python scripts/open_questions.py          # 生成（上書き）
    uv run python scripts/open_questions.py --check  # docs と一致するか検査（不一致なら exit 1）

対象: types/<type>/**, lib/<name>/**, core/**（__pycache__・tests・バイナリは除く）。plugins/ docs/ は対象外。
"""
import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join("docs", "open-questions")
MARK = "要確認"
MAXLEN = 160
TYPES = ["dft", "md", "dem", "fem", "cfd", "phasefield", "ca"]
MD_ORDER = ["setup", "properties", "overview", "plan", "input", "run", "check", "analyze"]
JSON_ORDER = ["guardrails.json", "thresholds.json", "schema.json"]
SKIP_DIRS = {"__pycache__", "tests", ".git"}


def walk(root, rel):
    """rel 以下のテキストファイルを (相対パス, 行リスト) で返す。"""
    base = os.path.join(root, rel)
    for d, dirs, files in os.walk(base):
        dirs[:] = sorted(x for x in dirs if x not in SKIP_DIRS)
        for f in sorted(files):
            p = os.path.join(d, f)
            try:
                with open(p, encoding="utf-8") as fh:
                    lines = fh.read().split("\n")
            except (UnicodeDecodeError, OSError):
                continue
            yield os.path.relpath(p, root).replace(os.sep, "/"), lines


def collect(root, rel):
    """rel 以下の「要確認」行を [(path, lineno, text)] で返す（path → 行番号順）。"""
    out = []
    for path, lines in walk(root, rel):
        for i, ln in enumerate(lines, 1):
            if MARK in ln:
                out.append((path, i, ln))
    return sorted(out, key=lambda t: (t[0], t[1]))


def clean(line):
    s = line.strip()
    if s.startswith("|"):
        cells = [c.strip() for c in s.strip("|").split("|")]
        s = " / ".join(c for c in cells if c and not re.fullmatch(r":?-{2,}:?", c))
    s = re.sub(r"^(?:[-*+]\s+|#+\s+)", "", s).strip()
    if len(s) <= MAXLEN:
        return s
    i = s.find(MARK)
    if i < MAXLEN - len(MARK) - 10:
        return s[:MAXLEN] + "…"
    a = max(0, i - 60)  # 切り詰めで「要確認」が消えないよう、その周辺を残す
    return "…" + s[a:a + MAXLEN - 1] + "…"


def item(path, no, text):
    return f"- `{path}:{no}` {clean(text)}"


def section_of(path, type_name):
    """types/<type>/ 以下の path のファイル区分と並び順キー。"""
    sub = path.split("/", 2)[2]
    if "/" not in sub:
        stem = sub[:-3] if sub.endswith(".md") else None
        if stem in MD_ORDER:
            return (MD_ORDER.index(stem), sub)
        if sub in JSON_ORDER:
            return (100 + JSON_ORDER.index(sub), sub)
        return (200, sub)
    top = sub.split("/")[0]
    return {"scripts": (50, "scripts/"), "templates": (60, "templates/")}.get(top, (210, top + "/"))


def codes_and_base(root, t):
    with open(os.path.join(root, "types", t, "type.json"), encoding="utf-8") as fh:
        codes = json.load(fh).get("codes", "")
    base = ""
    ov = os.path.join(root, "types", t, "overview.md")
    if os.path.exists(ov):
        with open(ov, encoding="utf-8") as fh:
            for ln in fh:
                m = re.search(r"基準 version[:：]?\s*\*{0,2}\s*([^*（(\n]+)", ln)
                if "基準 version" in ln and m:
                    base = m.group(1).strip(" *")
                    break
    return codes, base


def type_doc(root, t):
    items = collect(root, f"types/{t}")
    codes, base = codes_and_base(root, t)
    groups = {}
    for it in items:
        groups.setdefault(section_of(it[0], t), []).append(it)
    head = [f"# 未確定事項: {t}", "", f"件数: {len(items)}", f"コード: {codes}"]
    if base:
        head.append(f"基準 version: {base}")
    head.append("")
    body = []
    for key in sorted(groups):
        body += [f"## {key[1]}", ""] + [item(*i) for i in groups[key]] + [""]
    return len(items), "\n".join(head + body).rstrip("\n") + "\n"


def lib_users(root):
    users = {}
    for t in TYPES:
        with open(os.path.join(root, "types", t, "type.json"), encoding="utf-8") as fh:
            for lib in json.load(fh).get("libs", []):
                users.setdefault(lib, []).append(t)
    return users


def shared_doc(root):
    users = lib_users(root)
    parts = [("core/", collect(root, "core"))]
    for lib in sorted(os.listdir(os.path.join(root, "lib"))):
        if os.path.isdir(os.path.join(root, "lib", lib)):
            u = ", ".join(users.get(lib, [])) or "なし"
            parts.append((f"lib/{lib}/（使う種別: {u}）", collect(root, f"lib/{lib}")))
    n = sum(len(p[1]) for p in parts)
    out = ["# 未確定事項: shared（core・lib）", "", f"件数: {n}", ""]
    for title, items in parts:
        if items:
            out += [f"## {title}", ""] + [item(*i) for i in items] + [""]
    return n, "\n".join(out).rstrip("\n") + "\n"


def generate(root):
    """{docs 内の相対パス: 内容} を返す。"""
    files, counts = {}, {}
    for t in TYPES:
        counts[t], files[f"{t}.md"] = type_doc(root, t)
    counts["shared"], files["shared.md"] = shared_doc(root)
    total = sum(counts.values())
    rows = ["| 区分 | 件数 |", "|---|---|"]
    rows += [f"| [{k}]({k}.md) | {counts[k]} |" for k in TYPES + ["shared"]]
    rows.append(f"| 合計 | {total} |")
    readme = [
        "# 未確定事項（「要確認」）の一覧", "",
        "`types/` `lib/` `core/` の「要確認」を行単位で集めた（`scripts/open_questions.py` で生成。手で編集しない）。種別ごとにファイル区分で分ける。コード（VASP・ExaCA など）への機械的な振り分けはしない。", "",
        f"合計 {total} 件。", "", *rows, "",
        "## 運用", "",
        "- 実ファイル・実 version で確認できたら、該当箇所の「要確認」を外し、`uv run python scripts/open_questions.py` で再生成する。",
        "- 「要確認」を増減したときも同様に再生成する。CI（テスト）が docs との同期を検査する（`--check`）。",
        "",
    ]
    files["README.md"] = "\n".join(readme)
    return files


def main(argv):
    check = "--check" in argv
    files = generate(ROOT)
    outdir = os.path.join(ROOT, OUT)
    bad = []
    for name, content in files.items():
        p = os.path.join(outdir, name)
        cur = None
        if os.path.exists(p):
            with open(p, encoding="utf-8") as fh:
                cur = fh.read()
        if cur != content:
            bad.append(name)
            if not check:
                os.makedirs(outdir, exist_ok=True)
                with open(p, "w", encoding="utf-8") as fh:
                    fh.write(content)
    if os.path.isdir(outdir):
        extra = sorted(set(os.listdir(outdir)) - set(files))
        if extra and check:
            bad += extra
    if check:
        if bad:
            print("docs/open-questions/ が最新でない: " + ", ".join(bad), file=sys.stderr)
            print("`uv run python scripts/open_questions.py` で再生成してください", file=sys.stderr)
            return 1
        print("OK")
        return 0
    print(f"生成: {len(files)} ファイル（更新 {len(bad)}）")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
