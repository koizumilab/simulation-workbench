#!/usr/bin/env python3
"""core/ と types/<type>/ から Claude 用・Codex 用の別々のプラグインと marketplace を生成する。

  plugins/claude/sim-<type>/   Claude Code 用（.claude-plugin/plugin.json, skills, agents）
  plugins/codex/sim-<type>/    Codex 用（.codex-plugin/plugin.json, skills）
  .claude-plugin/marketplace.json  → plugins/claude/*
  .agents/plugins/marketplace.json → plugins/codex/*

usage:
  python3 scripts/build.py           # 生成
  python3 scripts/build.py --check   # 生成物がコミット済みの内容と一致するか検査（CI）

手で編集するのは各プラグインの manifest（plugins/<platform>/sim-<type>/.<platform>-plugin/plugin.json）のみ。
version はプラットフォームごとに独立。無ければ type.json から 0.1.0 で作成する。

core のテンプレートでは {{type}} {{title}} {{codes}} を置換し、
{{#claude}}...{{/claude}} / {{#codex}}...{{/codex}} は該当プラットフォームでのみ残す。
"""
import argparse
import filecmp
import json
import os
import re
import shutil
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "core", "scripts"))
import simguard  # noqa: E402  ガードレールの lint
CORE = os.path.join(ROOT, "core")
TYPES = os.path.join(ROOT, "types")
LIB = os.path.join(ROOT, "lib")
REPO_URL = "https://github.com/koizumilab/simulation-workbench"
AUTHOR = {"name": "koizumilab", "url": "https://github.com/koizumilab"}
MARKETPLACE = "simulation-workbench"
PLATFORMS = ["claude", "codex"]
# スキルは <verb>-<object>。core/skills/<name>/ のディレクトリ名 = スキル名。(name, phase, 説明)。表示順。
# skill は高々 1 つの phase に属する（phase なしは None）。phase に複数 skill は属してよい。
SKILL_PHASES = {"setup", "aim", "system", "design", "input", "run", "check", "analyze"}
SKILLS = [
    ("setup-environment", "setup", "実行環境の調査・整備・記録（environment.yaml。exp の外）"),
    ("route-experiment", None, "入口。exp の phase から次のスキルを選ぶ"),
    ("design-aim", "aim", "exp 作成・目的（問い・QoI・許容差・判定基準）の確定"),
    ("collect-properties", "system", "物性値を文献から集め、物性値 CSV に candidate で記録・承認"),
    ("define-system", "system", "CSV の verified 行から採用値を選び system を確定（出典・仮定の記録）"),
    ("design-conditions", "design", "vary/fixed・仮説・job 一覧・検証レベルの設計と design ゲート"),
    ("prepare-inputs", "input", "input と submit.sh の作成"),
    ("verify-inputs", "input", "input 投入前の点検（dry-check・job 間差分・小規模試験）"),
    ("run-jobs", "run", "OpenPBS 投入・監視・再投入"),
    ("verify-results", "check", "検証 V0–V7・診断"),
    ("discuss-results", "analyze", "比較・不確かさ・結論"),
    ("record-experiment", None, "記録: metadata.yaml / README.md / job.yaml の作成・更新・検査"),
]
SKILL_DESC = {n: d for n, _, d in SKILLS}
TYPE_DOCS = [f"{x}.md" for x in ("overview", "plan", "input", "run", "check", "analyze")]
SKILL_NAME = re.compile(r"[a-z]+-[a-z]+(-[a-z]+)*")
PATH_NOTE = "> 相対パスはこの SKILL.md のあるディレクトリ基準。コマンド実行時は絶対パスに直す。\n"


def type_skills(t):
    """types/<type>/skills/<name>/SKILL.md の種別固有スキル。共通スキルと同名なら置き換え。"""
    d = os.path.join(TYPES, t["type"], "skills")
    return sorted(x for x in os.listdir(d) if os.path.isfile(os.path.join(d, x, "SKILL.md"))) if os.path.isdir(d) else []


def declared_skills(t):
    """type.json の "skills": {<name>: <phase|"none">} → {name: phase or None}。"""
    return {k: (None if v == "none" else v) for k, v in (t.get("skills") or {}).items()}


def skill_phase(t, sname):
    d = declared_skills(t)
    if sname in d:
        return d[sname]
    return next((p for n, p, _ in SKILLS if n == sname), None)


def skill_names(t):
    return [s for s, _, _ in SKILLS] + [s for s in type_skills(t) if s not in SKILL_DESC]


def skill_src(t, sname):
    p = os.path.join(TYPES, t["type"], "skills", sname, "SKILL.md")
    return p if os.path.isfile(p) else os.path.join(CORE, "skills", sname, "SKILL.md")


def skill_desc(t, sname):
    d = SKILL_DESC.get(sname)
    if d and skill_src(t, sname).startswith(CORE):
        return d
    m = re.search(r"^description:\s*(.+)$", read(skill_src(t, sname)), re.M)
    return (m.group(1) if m else "")[:60]


def load_types():
    out = []
    for t in sorted(os.listdir(TYPES)):
        p = os.path.join(TYPES, t, "type.json")
        if os.path.isfile(p):
            with open(p) as f:
                d = json.load(f)
            assert d["type"] == t, f"{p}: type mismatch"
            out.append(d)
    return out


def render(text, t, platform):
    for pf in PLATFORMS:
        keep = r"\1" if pf == platform else ""
        text = re.sub(r"\{\{#" + pf + r"\}\}(.*?)\{\{/" + pf + r"\}\}", keep, text, flags=re.S)
    for k in ("type", "title", "codes"):
        text = text.replace("{{" + k + "}}", t[k])
    return text


def write(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w") as f:
        f.write(text)


def dump_json(path, obj):
    write(path, json.dumps(obj, ensure_ascii=False, indent=2) + "\n")


def read(path):
    with open(path) as f:
        return f.read()


def plugin_dir(root, platform, t):
    return os.path.join(root, "plugins", platform, f"sim-{t['type']}")


def manifest_path(root, platform, t):
    return os.path.join(plugin_dir(root, platform, t), f".{platform}-plugin", "plugin.json")


def build_plugin(t, out_root, platform, manifest):
    name = f"sim-{t['type']}"
    pdir = plugin_dir(out_root, platform, t)
    if os.path.isdir(pdir):
        shutil.rmtree(pdir)

    for sname in skill_names(t):
        text = render(read(skill_src(t, sname)), t, platform)
        text = re.sub(r"(\n# [^\n]+\n)", lambda m: m.group(1) + "\n" + PATH_NOTE, text, count=1)
        write(os.path.join(pdir, "skills", sname, "SKILL.md"), text)

    if platform == "claude":
        for a in sorted(os.listdir(os.path.join(CORE, "agents"))):
            write(os.path.join(pdir, "agents", f"{name}-{a}"),
                  render(read(os.path.join(CORE, "agents", a)), t, platform))

    for f in sorted(os.listdir(os.path.join(CORE, "references"))):
        write(os.path.join(pdir, "references", "core", f),
              render(read(os.path.join(CORE, "references", f)), t, platform))
    tdir = os.path.join(TYPES, t["type"])
    for f in sorted(os.listdir(tdir)):
        if f.endswith(".md"):
            write(os.path.join(pdir, "references", "type", f), read(os.path.join(tdir, f)))
    for f in sorted(os.listdir(tdir)):  # thresholds / schema / guardrails / elements など types/<t>/*.json（type.json を除く）
        if f.endswith(".json") and f != "type.json":
            write(os.path.join(pdir, "references", "type", f), read(os.path.join(tdir, f)))
    write(os.path.join(pdir, "references", "core", "guardrails.json"), read(os.path.join(CORE, "guardrails.json")))
    if not os.path.isfile(os.path.join(tdir, "setup.md")):  # setup.md は任意。無い種別は共通項目のみ
        write(os.path.join(pdir, "references", "type", "setup.md"),
              "# 環境整備\n\nこの種別の固有項目は未作成。`environment.yaml` の共通項目（scheduler / modules / code / hardware / smoke_test）のみ調査する。\n")
    missing = [f for f in TYPE_DOCS if not os.path.isfile(os.path.join(tdir, f))]
    if missing:
        print(f"warning: types/{t['type']}: {', '.join(missing)} がない（未作成の種別）", file=sys.stderr)

    for f in sorted(os.listdir(os.path.join(CORE, "templates"))):
        write(os.path.join(pdir, "templates", f), render(read(os.path.join(CORE, "templates", f)), t, platform))
    scripts = [(os.path.join(CORE, "scripts"), "core/scripts")]
    if os.path.isdir(os.path.join(tdir, "scripts")):
        scripts.append((os.path.join(tdir, "scripts"), f"types/{t['type']}/scripts"))
    for sdir, label in scripts:
        for f in sorted(os.listdir(sdir)):
            if f.endswith(".py"):
                dst = os.path.join(pdir, "scripts", f)
                if os.path.exists(dst):
                    sys.exit(f"{label}/{f} がスクリプト名で衝突")
                write(dst, read(os.path.join(sdir, f)))
                os.chmod(dst, 0o755)
    for lib in t.get("libs", []):  # lib/<name>/: *.py → scripts/、*.md・*.json → references/lib/
        ldir = os.path.join(LIB, lib)
        if not os.path.isdir(ldir):
            sys.exit(f"types/{t['type']}/type.json: libs の {lib} が lib/ にない")
        for f in sorted(os.listdir(ldir)):
            src = os.path.join(ldir, f)
            if f.endswith(".py"):
                dst = os.path.join(pdir, "scripts", f)
                if os.path.exists(dst):
                    sys.exit(f"lib/{lib}/{f} がスクリプト名で衝突")
                write(dst, read(src))
                os.chmod(dst, 0o755)
            elif f.endswith((".md", ".json")):
                write(os.path.join(pdir, "references", "lib", f), read(src))
    tt = os.path.join(tdir, "templates")
    if os.path.isdir(tt):
        for dp, _, fs in os.walk(tt):
            for f in sorted(fs):
                src = os.path.join(dp, f)
                write(os.path.join(pdir, "templates", "type", os.path.relpath(src, tt)), read(src))

    dump_json(os.path.join(pdir, f".{platform}-plugin", "plugin.json"), manifest)
    write(os.path.join(pdir, "README.md"), plugin_readme(t, name, platform))
    return f"{platform}/{name}"


def plugin_readme(t, name, platform):
    skills = "\n".join(f"| `{s}` | {skill_phase(t, s) or '-'} | {skill_desc(t, s)} |" for s in skill_names(t))
    if platform == "claude":
        install = f"/plugin install {name} --marketplace koizumilab/simulation-workbench"
        extra = (f"- エージェント: `{name}-checker`（job 単位の V0/V1 判定、読み取り専用）\n"
                 "- hook: プラグインには同梱しない。`scripts/simsetup.py hooks` がプロジェクトの `.simwb/hooks/` と `.claude/settings.json` に配置する")
        title = "Claude Code 用"
    else:
        install = ("codex plugin marketplace add koizumilab/simulation-workbench\n"
                   f"codex plugin add {name}@simulation-workbench")
        extra = "- hook: プラグインには同梱しない。`scripts/simsetup.py hooks` がプロジェクトの `.simwb/hooks/` と `.codex/hooks.json` に配置する（Codex の `/hooks` で review・trust が必要）"
        title = "Codex 用"
    return f"""# {name}（{title}）

{t['title']}シミュレーションを exp（1 比較）単位で進めるプラグイン。対応コード: {t['codes']}。

## インストール
```
{install}
```

> このディレクトリは `scripts/build.py` の生成物。編集は `core/` と `types/{t['type']}/` で行う（`.{platform}-plugin/plugin.json` を除く）。

| スキル | phase | 役割 |
|---|---|---|
{skills}

{extra}
- 参照: `references/core/`（共通規約・検証）, `references/type/`（{t['title']}固有）
"""


def default_manifest(t, platform):
    m = {
        "name": f"sim-{t['type']}",
        "version": "0.1.0",
        "description": t["description"],
        "author": AUTHOR,
        "homepage": REPO_URL,
        "repository": REPO_URL,
        "keywords": t["keywords"],
    }
    if platform == "codex":
        m["skills"] = "./skills/"
        m["interface"] = {
            "displayName": f"sim-{t['type']}",
            "shortDescription": t["title"],
            "longDescription": t["description"],
            "developerName": AUTHOR["name"],
            "category": "Research",
            "capabilities": ["Interactive", "Read", "Write"],
            "defaultPrompt": [f"{t['title']}の新しい比較 exp を計画したい", "この exp の結果を検証して"],
            "websiteURL": REPO_URL,
        }
    return m


def load_manifest(t, platform):
    p = manifest_path(ROOT, platform, t)
    if not os.path.isfile(p):
        return default_manifest(t, platform)
    with open(p) as f:
        m = json.load(f)
    if m.get("name") != f"sim-{t['type']}":
        sys.exit(f"{p}: name は sim-{t['type']} であること")
    if not re.fullmatch(r"\d+\.\d+\.\d+", str(m.get("version", ""))):
        sys.exit(f"{p}: version は semver（x.y.z）であること")
    return m


def build(out_root):
    types = load_types()
    names = []
    for platform in PLATFORMS:
        for t in types:
            names.append(build_plugin(t, out_root, platform, load_manifest(t, platform)))
    desc = "シミュレーション（DFT/MD/DEM/FEM/CFD/Phase Field/CA）の exp 計画・実行・検証・解析プラグイン集"
    dump_json(os.path.join(out_root, ".claude-plugin", "marketplace.json"), {
        "name": MARKETPLACE,
        "owner": AUTHOR,
        "metadata": {"description": f"{desc}（Claude Code 用）"},
        "plugins": [{"name": f"sim-{t['type']}", "source": f"./plugins/claude/sim-{t['type']}",
                     "description": t["description"]} for t in types],
    })
    dump_json(os.path.join(out_root, ".agents", "plugins", "marketplace.json"), {
        "name": MARKETPLACE,
        "interface": {"displayName": "Simulation Workbench"},
        "plugins": [{"name": f"sim-{t['type']}",
                     "source": {"source": "local", "path": f"./plugins/codex/sim-{t['type']}"},
                     "policy": {"installation": "AVAILABLE", "authentication": "ON_INSTALL"},
                     "category": "Research"} for t in types],
    })
    return names


def lint_guardrails(pdir, n):
    """references/{core,type}/guardrails.json: 構造・id 接頭辞と一意性・script の実在・ref のファイル実在・閾値キーの実在。"""
    errs = []
    t = n.split("sim-", 1)[1]
    ref = os.path.join(pdir, "references")
    th = None
    tp = os.path.join(ref, "type", "thresholds.json")
    if os.path.isfile(tp):
        th = {k for k in json.loads(read(tp)) if not k.startswith("_")}
    seen = {}
    for label, prefixes in (("core", ("core.",)), ("type", (simguard.TYPE_PREFIX.get(t, t) + ".",))):
        p = os.path.join(ref, label, "guardrails.json")
        if not os.path.isfile(p):
            if label == "core":
                errs.append(f"{n}: references/core/guardrails.json がない")
            continue
        try:
            rules = json.loads(read(p)).get("rules", [])
        except ValueError as e:
            errs.append(f"{n}: {label}/guardrails.json が JSON として不正: {e}")
            continue
        errs += [f"{n}: {e}" for e in simguard.lint_rules(rules, prefixes, f"{label}/guardrails.json", th)]
        for r in rules:
            if not isinstance(r, dict):
                continue
            if r.get("id") in seen:
                errs.append(f"{n}: rule id が core と種別で重複: {r['id']}")
            seen[r.get("id")] = label
            c = r.get("check") or {}
            if isinstance(c, dict) and "script" in c and not os.path.isfile(os.path.join(pdir, "scripts", str(c["script"]))):
                errs.append(f"{n}: {r.get('id')}: script {c['script']} が scripts/ にない")
            rf = str(r.get("ref") or "").split("#")[0]
            if rf and not any(os.path.isfile(os.path.join(ref, d, rf)) for d in ("type", "core", "lib")):
                errs.append(f"{n}: {r.get('id')}: ref {rf} が references/type, core, lib にない")
    return errs


def lint_md_refs(pdir, n):
    """md 内の `references/(core|type|lib)/<file>` と `../../references/...` 参照先の実在。"""
    errs = []
    for dp, _, fs in os.walk(pdir):
        for f in fs:
            if not f.endswith(".md"):
                continue
            for m in re.finditer(r"references/(core|type|lib)/([\w.\-]+\.(?:md|json))", read(os.path.join(dp, f))):
                if not os.path.isfile(os.path.join(pdir, "references", m.group(1), m.group(2))):
                    errs.append(f"{n}: {os.path.relpath(os.path.join(dp, f), pdir)}: 参照先がない references/{m.group(1)}/{m.group(2)}")
    return errs


def lint_type_skills(types):
    """types/<type>/skills/ ↔ type.json の "skills" 宣言の整合。種別固有スキルの phase は type.json が正。"""
    errs = []
    common = {n: p for n, p, _ in SKILLS}
    for t in types:
        ty = t["type"]
        decl = t.get("skills") or {}
        if not isinstance(decl, dict):
            errs.append(f"types/{ty}/type.json: skills は {{name: phase|none}} の object")
            continue
        have = type_skills(t)
        for n in have:
            if n not in decl:
                errs.append(f"types/{ty}/skills/{n}: type.json の \"skills\" に phase が未宣言（phase 名か \"none\"）")
        for n in decl:
            if n not in have:
                errs.append(f"types/{ty}/type.json: skills.{n} を宣言しているが types/{ty}/skills/{n}/SKILL.md がない")
            if not SKILL_NAME.fullmatch(n):
                errs.append(f"types/{ty}/type.json: skills.{n} が <verb>-<object> でない")
        for n, ph in decl.items():
            if ph != "none" and ph not in SKILL_PHASES:
                errs.append(f"types/{ty}/type.json: skills.{n} の phase '{ph}' が許容値 {sorted(SKILL_PHASES)} か \"none\" にない")
            elif n in common and (None if ph == "none" else ph) != common[n]:
                errs.append(f"types/{ty}/type.json: skills.{n} は共通スキルを置き換えるので phase を共通側（{common[n] or 'none'}）に合わせる（宣言: {ph}）")
    return errs


def lint_skill_phases():
    """SKILLS ↔ core/skills/ ↔ phases.md の整合。skill は高々 1 phase（phases.md の表で 2 phase に出たら ERROR）。"""
    types = load_types()
    errs = lint_type_skills(types)
    type_declared = {n for t in types if isinstance(t.get("skills"), dict) for n in t["skills"]}
    names = [n for n, _, _ in SKILLS]
    if len(set(names)) != len(names):
        errs.append("SKILLS に重複した skill 名がある")
    have = sorted(x for x in os.listdir(os.path.join(CORE, "skills")) if os.path.isdir(os.path.join(CORE, "skills", x)))
    if have != sorted(names):
        errs.append(f"core/skills/ と SKILLS が不一致: ディレクトリのみ {sorted(set(have) - set(names))}, SKILLS のみ {sorted(set(names) - set(have))}")
    if "plan-experiment" in names or "plan-experiment" in have:
        errs.append("plan-experiment は廃止（design-aim / collect-properties / define-system / design-conditions に分割）")
    for n, ph, _ in SKILLS:
        if ph is not None and ph not in SKILL_PHASES:
            errs.append(f"{n}: phase '{ph}' が許容値 {sorted(SKILL_PHASES)} にない")
    in_table = {}
    for line in read(os.path.join(CORE, "references", "phases.md")).splitlines():
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if line.startswith("|") and len(cells) >= 2 and cells[0] in SKILL_PHASES:
            for sk in (x.strip() for x in cells[1].split(",")):
                if sk in in_table and in_table[sk] != cells[0]:
                    errs.append(f"phases.md: skill {sk} が 2 phase（{in_table[sk]}, {cells[0]}）に出ている（1 skill = 1 phase）")
                in_table[sk] = cells[0]
    for n, ph, _ in SKILLS:
        if ph not in (None, "setup") and in_table.get(n) != ph:
            errs.append(f"phases.md の表に {n} が phase {ph} として載っていない（載っている phase: {in_table.get(n)}）")
    for sk, ph in in_table.items():
        if sk not in names and sk not in type_declared:  # 種別固有スキルは表に出なくてよいが、出るなら type.json の宣言と一致させる
            errs.append(f"phases.md の表に未定義の skill: {sk}")
        elif sk not in names and ph not in {declared_skills(t).get(sk, "-") for t in types}:
            errs.append(f"phases.md の表の {sk}（phase {ph}）が type.json の宣言と一致しない（種別固有スキルは type.json の宣言が正）")
    return errs


def lint(root, names):
    errs = lint_skill_phases()
    for n in names:
        platform = n.split("/")[0]
        pdir = os.path.join(root, "plugins", n)
        for dp, _, fs in os.walk(pdir):
            for f in fs:
                text = read(os.path.join(dp, f))
                if f.endswith((".md", ".json")) and re.search(r"\{\{(type|title|codes)\}\}", text):
                    errs.append(f"未置換プレースホルダ: {os.path.join(dp, f)}")
                if re.search(r"\{\{[#/](claude|codex)\}\}", text):
                    errs.append(f"プラットフォーム分岐の閉じ忘れ: {os.path.join(dp, f)}")
        for s in os.listdir(os.path.join(pdir, "skills")):
            m = re.search(r"^name:\s*(\S+)", read(os.path.join(pdir, "skills", s, "SKILL.md")), re.M)
            if not m or m.group(1) != s:
                errs.append(f"skill 名とディレクトリ名の不一致: {n}/{s}")
            if not SKILL_NAME.fullmatch(s):
                errs.append(f"skill 名が <verb>-<object> でない: {n}/{s}")
        if sorted(os.listdir(os.path.join(pdir, "skills"))) != sorted(skill_names({"type": n.split("sim-")[1]})):
            errs.append(f"{n}: skills が共通 + 種別固有の一覧と不一致")
        errs += lint_guardrails(pdir, n)
        errs += lint_md_refs(pdir, n)
        for h in (os.path.join(pdir, "hooks.json"), os.path.join(pdir, "hooks")):
            if os.path.exists(h):
                errs.append(f"{n}: プラグインに hook を同梱しない（simsetup.py が配置）: {os.path.relpath(h, root)}")
        other = "codex" if platform == "claude" else "claude"
        if os.path.exists(os.path.join(pdir, f".{other}-plugin")):
            errs.append(f"{n}: .{other}-plugin が混入")
    return errs


def tree(root):
    paths = [os.path.join(root, ".claude-plugin", "marketplace.json"),
             os.path.join(root, ".agents", "plugins", "marketplace.json")]
    for dp, _, fs in os.walk(os.path.join(root, "plugins")):
        paths += [os.path.join(dp, f) for f in fs]
    return {os.path.relpath(p, root) for p in paths
            if os.path.exists(p) and "__pycache__" not in p.split(os.sep) and not p.endswith(".pyc")}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true")
    a = ap.parse_args()
    if not a.check:
        names = build(ROOT)
        errs = lint(ROOT, names)
        for e in errs:
            print(e, file=sys.stderr)
        print(f"built: {', '.join(names)}")
        sys.exit(1 if errs else 0)
    with tempfile.TemporaryDirectory() as tmp:
        names = build(tmp)
        errs = lint(tmp, names)
        want, have = tree(tmp), tree(ROOT)
        for p in sorted(want - have):
            errs.append(f"未生成（build.py を実行）: {p}")
        for p in sorted(have - want):
            errs.append(f"余分なファイル: {p}")
        for p in sorted(want & have):
            if not filecmp.cmp(os.path.join(tmp, p), os.path.join(ROOT, p), shallow=False):
                errs.append(f"生成物と不一致（build.py を実行）: {p}")
    for e in errs:
        print(e, file=sys.stderr)
    if errs:
        sys.exit(1)
    print(f"ok: {', '.join(names)}")


if __name__ == "__main__":
    main()
