#!/usr/bin/env python3
"""プロジェクトのセットアップ（hook 配置・environment.yaml 作成・種別固有のビルド/smoke 手順の生成）。標準ライブラリのみ。

    simsetup.py hooks    --workspace DIR --platform claude|codex|both [--select pbs-submit,pbs-delete] [--apply] [--remove]
    simsetup.py init-env --workspace DIR [--prefix DIR ...] [--build-dir DIR ...] [--apply] [--force]
    simsetup.py run      --workspace DIR [--only env,hooks,type] [--platform ...] [--apply [--execute]] [--show-scripts]
                         [種別固有の option（例: CA は --exaca-version / --kokkos-version）]

- **変更を伴うサブコマンドは既定が dry-run**（何も書かず、書く予定の内容と差分を表示）。`--apply` で実行。
- hook はプラグインに同梱しない。`hooks` が `<ws>/.simwb/hooks/`（pbs_guard.py・simguard.py・simcheck.py・VERSION）に
  コピーし、Claude は `<ws>/.claude/settings.json`、Codex は `<ws>/.codex/hooks.json` の PreToolUse（matcher `Bash`）に
  マージする。既存の設定は保持し、冪等。自分のエントリは command 内の `.simwb/hooks/pbs_guard.py` で識別し、
  `--remove` はそれだけを取り除く。プラグイン更新時は `hooks --apply` で再配置する。
- Codex: `.codex/hooks.json` は信頼されたプロジェクトの層からのみ読まれ、新規・変更された hook は `/hooks` で
  review・trust するまで実行されない（trust は hook の hash に紐づく）。
- `run` は env → hooks → type の順。種別固有の手順は同ディレクトリの `*_setup.py` の `steps(info, args)` が返す step
  （name, kind=build|smoke|note, description, script, needs_approval）。`--apply` は `<ws>/.simwb/setup/<name>.sh` を
  書き出すだけ。ビルド・ジョブ投入の実行は `--apply --execute` を別に要求する（既定は生成まで）。
  `*_setup.py` は任意で `add_arguments(parser)` を持てる。
- 出力は stdout、エラーは exit 2。
"""
import argparse
import difflib
import glob
import importlib
import json
import os
import re
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

HOOK_FILES = ["pbs_guard.py", "simguard.py", "simcheck.py"]  # pbs_guard → simguard → simcheck（標準ライブラリのみ）
MARK = ".simwb/hooks/pbs_guard.py"
SELECT = {"pbs-submit": "submit", "pbs-delete": "delete"}
CODEX_NOTE = ("Codex: `/hooks` で新規 hook を review・trust する必要がある（trust は hook の hash に紐づく。変更のたびに再 review）。"
              "プロジェクトの `.codex/` 層も trust されている必要がある。")


class SetupError(Exception):
    pass


def die(msg):
    print(f"[simsetup] {msg}", file=sys.stderr)
    sys.exit(2)


# ---- ops（書く予定のファイル操作）-------------------------------------------------

def read_text(path):
    try:
        with open(path, encoding="utf-8") as f:
            return f.read()
    except FileNotFoundError:
        return None


def op(path, content, mode=None):
    """content=None は削除。"""
    return {"path": path, "content": content, "old": read_text(path), "mode": mode}


def show_ops(ops, ws):
    n = 0
    for o in ops:
        rel = os.path.relpath(o["path"], ws)
        old, new = o["old"], o["content"]
        if new is None:
            if old is None and not os.path.exists(o["path"]):
                continue
            print(f"- 削除: {rel}")
        elif old == new:
            print(f"= 変更なし: {rel}")
            continue
        else:
            print(f"+ {'作成' if old is None else '更新'}: {rel}")
            if old is not None:
                d = difflib.unified_diff(old.splitlines(), new.splitlines(), f"a/{rel}", f"b/{rel}", lineterm="", n=2)
                print("\n".join("    " + x for x in d))
            elif len(new.splitlines()) <= 40 and not o["mode"]:
                print("\n".join("    " + x for x in new.splitlines()))
        n += 1
    return n


def apply_ops(ops, ws):
    for o in ops:
        p = o["path"]
        if o["content"] is None:
            if os.path.exists(p):
                os.remove(p)
                print(f"削除: {os.path.relpath(p, ws)}")
                if os.path.basename(os.path.dirname(p)) in (".claude", ".codex"):  # 自分が消したファイルの親が空なら片付ける
                    try:
                        os.rmdir(os.path.dirname(p))
                    except OSError:
                        pass
            continue
        if o["old"] == o["content"] and os.path.exists(p):
            continue
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "w", encoding="utf-8") as f:
            f.write(o["content"])
        if o["mode"]:
            os.chmod(p, o["mode"])
        print(f"書き込み: {os.path.relpath(p, ws)}")
    for d in (os.path.join(ws, ".simwb", "hooks"), os.path.join(ws, ".simwb")):  # 空になったら片付ける
        try:
            os.rmdir(d)
        except OSError:
            pass


# ---- プラグイン情報・git --------------------------------------------------------------

def plugin_info():
    """scripts の親から manifest を探す。無ければ unknown。"""
    parent = os.path.dirname(HERE)
    for plat in ("claude", "codex"):
        f = os.path.join(parent, f".{plat}-plugin", "plugin.json")
        if os.path.isfile(f):
            try:
                with open(f, encoding="utf-8") as fh:
                    m = json.load(fh)
                return {"name": m.get("name", "unknown"), "version": m.get("version", "unknown"), "platform": plat}
            except (OSError, ValueError):
                pass
    return {"name": "unknown", "version": "unknown", "platform": "unknown"}


def git_root(ws):
    try:
        p = subprocess.run(["git", "-C", ws, "rev-parse", "--show-toplevel"], capture_output=True, text=True, timeout=10)
    except (OSError, subprocess.TimeoutExpired):
        return None
    return os.path.realpath(p.stdout.strip()) if p.returncode == 0 and p.stdout.strip() else None


def parse_version_file(text):
    d = dict(re.findall(r"^(\w+):\s*(.*)$", text or "", re.M))
    return d


# ---- hooks ------------------------------------------------------------------------

def checks_arg(select):
    names = [s.strip() for s in select.split(",") if s.strip()]
    bad = [s for s in names if s not in SELECT]
    if bad or not names:
        die(f"--select は {', '.join(SELECT)} から選ぶ（不正: {bad or '空'}）")
    return names, ",".join(SELECT[s] for s in names)


def hook_command(platform, ws, checks, warnings):
    if platform == "claude":
        root = "$CLAUDE_PROJECT_DIR"
    else:
        if git_root(ws) == os.path.realpath(ws):
            root = "$(git rev-parse --show-toplevel)"
        else:
            root = os.path.realpath(ws)
            bad = [c for c in '"$`\\\n\r' if c in root]
            if bad:
                die(f"workspace のパス {root!r} に command へ安全に埋め込めない文字（\" $ ` \\ 改行）が含まれる。別のパスに置くか git ルートにする")
            warnings.append(f"Codex: {ws} は git リポジトリのルートではない。git root で解決できないため絶対パス `{root}` を command に埋め込む"
                            "（workspace を移動すると動かない。リポジトリのルートに置くことを推奨）。")
    return f'uv run --no-project python "{root}/{MARK}" --checks {checks}'


def our_entry(h):
    return isinstance(h, dict) and MARK in str(h.get("command", ""))


def load_json_or_die(path):
    text = read_text(path)
    if text is None or not text.strip():
        return {}
    try:
        data = json.loads(text)
    except ValueError as e:
        die(f"{path} が壊れた JSON（{e}）。直してから再実行（何も書いていない）")
    if not isinstance(data, dict):
        die(f"{path} のトップが object でない（何も書いていない）")
    return data


def merge_hook(data, entry, path):
    hooks = data.setdefault("hooks", {})
    if not isinstance(hooks, dict) or not isinstance(hooks.setdefault("PreToolUse", []), list):
        die(f"{path}: hooks.PreToolUse の形が不正（何も書いていない）")
    pre = hooks["PreToolUse"]
    for g in pre:
        if isinstance(g, dict) and isinstance(g.get("hooks"), list):
            for i, h in enumerate(g["hooks"]):
                if our_entry(h):
                    g["hooks"][i] = entry
                    return data
    pre.append({"matcher": "Bash", "hooks": [entry]})
    return data


def remove_hook(data, path):
    hooks = data.get("hooks")
    if not isinstance(hooks, dict):
        return data
    pre = hooks.get("PreToolUse")
    if not isinstance(pre, list):
        return data
    keep = []
    for g in pre:
        if isinstance(g, dict) and isinstance(g.get("hooks"), list):
            had = any(our_entry(h) for h in g["hooks"])
            g["hooks"] = [h for h in g["hooks"] if not our_entry(h)]
            if had and not g["hooks"]:
                continue
        keep.append(g)
    if keep:
        hooks["PreToolUse"] = keep
    else:
        hooks.pop("PreToolUse", None)
    if not hooks:
        data.pop("hooks", None)
    return data


def dump_json(d):
    return json.dumps(d, indent=2, ensure_ascii=False) + "\n"


def has_ours(data):
    return MARK in json.dumps(data, ensure_ascii=False)


def hooks_ops(ws, platform, select, remove):
    """(ops, notes, warnings, selected_names)。"""
    names, checks = checks_arg(select)
    plats = ["claude", "codex"] if platform == "both" else [platform]
    paths = {"claude": os.path.join(ws, ".claude", "settings.json"), "codex": os.path.join(ws, ".codex", "hooks.json")}
    ops, warnings, post = [], [], {}
    for plat in ("claude", "codex"):
        data = load_json_or_die(paths[plat])  # 壊れていれば platform に関わらず書く前に止める
        if plat not in plats:
            post[plat] = data
            continue
        if remove:
            data = remove_hook(data, paths[plat])
        else:
            entry = {"type": "command", "command": hook_command(plat, ws, checks, warnings), "timeout": 10}
            if plat == "codex":
                entry["statusMessage"] = "sim: PBS guard"
            data = merge_hook(data, entry, paths[plat])
        post[plat] = data
        ops.append(op(paths[plat], dump_json(data) if data else None))
    hdir = os.path.join(ws, ".simwb", "hooks")
    if remove:
        if not any(has_ours(post[p]) for p in post):  # どちらの設定にも残っていなければ配置物も消す
            ops += [op(os.path.join(hdir, f), None) for f in HOOK_FILES + ["VERSION"]]
    else:
        info = plugin_info()
        for f in HOOK_FILES:
            src = os.path.join(HERE, f)
            text = read_text(src)
            if text is None:
                die(f"{src} が無い（hook の配置元）")
            ops.append(op(os.path.join(hdir, f), text, 0o755))
        ops.append(op(os.path.join(hdir, "VERSION"),
                      f"plugin: {info['name']}\nversion: {info['version']}\nplatform: {info['platform']}\n"
                      f"hook_platform: {platform}\nselected: {','.join(names)}\n"))
    return ops, warnings, names


def cmd_hooks(a):
    ws = os.path.abspath(a.workspace)
    if not os.path.isdir(ws):
        die(f"workspace がない: {ws}")
    ops, warnings, _ = hooks_ops(ws, a.platform, a.select, a.remove)
    return finish(ops, warnings, ws, a, a.platform in ("codex", "both") and not a.remove)


def finish(ops, warnings, ws, a, codex):
    n = show_ops(ops, ws)
    for w in warnings:
        print(f"警告: {w}")
    if not a.apply:
        print(f"dry-run: 変更 {n} 件（書いていない）。--apply で実行。")
        return 0
    apply_ops(ops, ws)
    if codex:
        print(CODEX_NOTE)
    return 0


# ---- init-env ---------------------------------------------------------------------

def template_path():
    for d in (os.path.join(os.path.dirname(HERE), "templates"), os.path.join(os.path.dirname(HERE), "core", "templates")):
        f = os.path.join(d, "environment.yaml")
        if os.path.isfile(f):
            return f
    die("environment.yaml の雛形が見つからない（templates/environment.yaml）")


def gpu_entries(info):
    det = info.get("gpu", {}).get("detected_here")
    if not isinstance(det, list) or not det:
        return None
    by = {}
    for g in det:
        by.setdefault(g["model"], []).append(g)
    out = []
    for model, gs in by.items():
        mem = gs[0].get("memory_mib", "unknown")
        try:
            mem = round(int(mem) / 1024, 1)
        except (TypeError, ValueError):
            mem = "unknown"
        out.append({"vendor": "NVIDIA", "model": model, "compute_cap": gs[0].get("compute_cap", "unknown"),
                    "count_per_node": len(gs), "memory_gb": mem})
    return out


def build_env(info, ws):
    import simcheck
    import simenv
    env = simcheck.load_yaml(template_path())
    sch = info.get("scheduler", {})
    if sch.get("type") not in (None, "unknown"):
        env["scheduler"]["type"] = sch["type"]
    if isinstance(sch.get("nodes"), int):
        env["scheduler"]["nodes"] = sch["nodes"]
    code = info.get("code") or {}
    exe = code.get("path") or info.get("ca", {}).get("exaca")
    if exe and exe != "not found":
        env["code"]["path"] = exe
    if code.get("name"):
        env["code"]["name"] = code["name"]
    gpus = gpu_entries(info)
    if gpus:
        env["hardware"]["gpu"] = gpus
    vf = parse_version_file(read_text(os.path.join(ws, ".simwb", "hooks", "VERSION")))
    if vf:
        env["hooks"] = {"platform": vf.get("hook_platform", "unknown"),
                        "selected": [s for s in vf.get("selected", "").split(",") if s],
                        "installed_version": vf.get("version", "unknown")}
    head = "# <workspace>/environment.yaml — 実行環境の正本（simsetup.py init-env が作成、setup-environment が更新）。分からない項目は unknown。\n"
    return head + simenv.dump(env) + "\n"


def cmd_init_env(a, info=None):
    import simenv
    ws = os.path.abspath(a.workspace)
    if not os.path.isdir(ws):
        die(f"workspace がない: {ws}")
    if info is None:
        info = simenv.survey(a)
    path = os.path.join(ws, "environment.yaml")
    text = build_env(info, ws)
    old = read_text(path)
    if old is not None and not a.force:
        print(f"environment.yaml は既にある。上書きしない（--force で上書き）。調査結果との差分:")
        o = op(path, text)
        show_ops([o], ws)
        return 0
    return finish([op(path, text)], [], ws, a, False)


# ---- run --------------------------------------------------------------------------

def load_type_modules():
    mods = []
    for f in sorted(glob.glob(os.path.join(HERE, "*_setup.py"))):
        mods.append(importlib.import_module(os.path.basename(f)[:-3]))
    return mods


def make_parser():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)

    def common(p):
        p.add_argument("--workspace", required=True, help="ワークスペース（environment.yaml を置く場所）")
        p.add_argument("--apply", action="store_true", help="実際に書く（既定は dry-run）")

    def env_opts(p):
        p.add_argument("--prefix", action="append", default=[], help="install prefix（simenv の調査に渡す。複数可）")
        p.add_argument("--build-dir", action="append", default=[], help="CMakeCache.txt を持つビルドディレクトリ（複数可）")
        p.add_argument("--force", action="store_true", help="既存の environment.yaml を上書き")

    h = sub.add_parser("hooks", help="hook を .simwb/hooks/ に配置し、プロジェクトの設定へマージ")
    common(h)
    h.add_argument("--platform", required=True, choices=["claude", "codex", "both"])
    h.add_argument("--select", default=",".join(SELECT), help="pbs-submit,pbs-delete（既定: 両方）")
    h.add_argument("--remove", action="store_true", help="自分が入れたエントリだけ取り除く")
    h.set_defaults(fn=cmd_hooks)

    e = sub.add_parser("init-env", help="simenv の調査結果から environment.yaml を作る")
    common(e)
    env_opts(e)
    e.set_defaults(fn=cmd_init_env)

    r = sub.add_parser("run", help="env → hooks → type を順に実行（既定は dry-run で計画を表示）")
    common(r)
    env_opts(r)
    r.add_argument("--only", default="env,hooks,type", help="env,hooks,type の部分集合（既定: 全部）")
    r.add_argument("--platform", choices=["claude", "codex", "both"], help="hook の対象（既定: プラグインの platform、不明なら both）")
    r.add_argument("--select", default=",".join(SELECT))
    r.add_argument("--execute", action="store_true", help="--apply と併用: 生成したビルド・smoke スクリプトを実行（既定は生成まで）")
    r.add_argument("--show-scripts", action="store_true", help="生成するスクリプトの内容も表示")
    for m in load_type_modules():
        if hasattr(m, "add_arguments"):
            m.add_arguments(r)
    r.set_defaults(fn=cmd_run)
    return ap


def cmd_run(a):
    import simenv
    only = {s.strip() for s in a.only.split(",") if s.strip()}
    if not only or not only <= {"env", "hooks", "type"}:
        die("--only は env,hooks,type から選ぶ")
    if a.execute and not a.apply:
        die("--execute は --apply と併用する")
    ws = os.path.abspath(a.workspace)
    if not os.path.isdir(ws):
        die(f"workspace がない: {ws}")
    platform = a.platform or (plugin_info()["platform"] if plugin_info()["platform"] != "unknown" else "both")

    info = simenv.survey(a) if only & {"env", "type"} else {}
    steps = []
    if "type" in only:  # version 未指定などの exit 2 は、何も表示・書き込みする前に起きるよう先に評価
        for m in load_type_modules():
            steps += m.steps(info, a)
    ops, warnings = [], []
    if "env" in only:
        path = os.path.join(ws, "environment.yaml")
        text = build_env(info, ws)
        if read_text(path) is None or a.force:
            ops.append(op(path, text))
        else:
            print("[env] environment.yaml は既にある（--force で上書き）。変更しない。")
    if "hooks" in only:
        hops, w, _ = hooks_ops(ws, platform, a.select, False)
        ops += hops
        warnings += w
    sdir = os.path.join(ws, ".simwb", "setup")
    for s in steps:
        if s.get("script"):
            ops.append(op(os.path.join(sdir, f"{s['name']}.sh"), s["script"], 0o755))

    print(f"== plan（workspace={ws}, platform={platform}, only={','.join(sorted(only))}）==")
    n = show_ops(ops, ws)
    for w in warnings:
        print(f"警告: {w}")
    if steps:
        print("== 種別固有の step ==")
        for s in steps:
            ap = "（承認が必要）" if s.get("needs_approval") else ""
            print(f"- [{s['kind']}] {s['name']}{ap}: {s['description']}")
            if a.show_scripts and s.get("script"):
                print("\n".join("    | " + x for x in s["script"].splitlines()))
    if not a.apply:
        print(f"dry-run: 書き込み予定 {n} 件（書いていない）。--apply で書き出し、--apply --execute でビルド・smoke も実行。")
        return 0
    apply_ops(ops, ws)
    if "hooks" in only and platform in ("codex", "both"):
        print(CODEX_NOTE)
    runnable = [s for s in steps if s["kind"] in ("build", "smoke") and s.get("script")]
    if not a.execute:
        if runnable:
            print(f"スクリプトを {sdir} に生成した。内容を確認し、承認のうえ bash で実行するか `--apply --execute` で再実行。")
        return 0
    for s in runnable:
        p = os.path.join(sdir, f"{s['name']}.sh")
        print(f"実行: {s['name']}")
        rc = subprocess.run(["bash", p], cwd=ws).returncode
        if rc != 0:
            print(f"step {s['name']} が exit {rc}。中断。", file=sys.stderr)
            return 1
    return 0


def main(argv=None):
    ap = make_parser()
    a = ap.parse_args(argv)
    sys.exit(a.fn(a))


if __name__ == "__main__":
    main()
