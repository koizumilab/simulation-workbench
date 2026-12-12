#!/usr/bin/env python3
"""PreToolUse hook: qsub / qdel を規約に照らして検査する。

プラグインには同梱しない。`simsetup.py hooks` がプロジェクトの `.simwb/hooks/` に配置し、
Claude は `.claude/settings.json`、Codex は `.codex/hooks.json` の PreToolUse（matcher `Bash`。
Codex ではシェル実行も `Bash` として照合される）から呼ぶ。

    pbs_guard.py [--checks submit,delete]   既定は両方
      submit = qsub の規約・input ゲート検査、delete = 一括 qdel の禁止

stdin: hook の JSON（`cwd` と `tool_input.command` を探す）。
exit 0 = 許可、exit 2 = 拒否（理由を stderr に出す）。
qsub は exp の `.guard/input.json` が合格・非 stale であることも要求する（references/core/guardrails.md）。
"""
import json
import os
import re
import shlex
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import simguard  # noqa: E402  input ゲートの結果 JSON を読むだけ

QSUB_VALUE_OPTS = set("-W -J -N -q -l -o -e -v -A -P -a -c -C -m -M -r -S -u -k -p -R -G".split())
REQUIRED = {
    "-N": re.compile(r"^#PBS\s+.*-N\s+\S+", re.M),
    "select": re.compile(r"^#PBS\s+.*-l\s+.*select=", re.M),
    "walltime": re.compile(r"^#PBS\s+.*-l\s+.*walltime=", re.M),
}


def find_commands(obj):
    if isinstance(obj, dict):
        for k, v in obj.items():
            if k in ("command", "cmd"):
                if isinstance(v, str):
                    yield v
                elif isinstance(v, list) and all(isinstance(x, str) for x in v):
                    yield " ".join(shlex.quote(x) for x in v)
            else:
                yield from find_commands(v)
    elif isinstance(obj, list):
        for v in obj:
            yield from find_commands(v)


def deny(msg):
    print(f"[sim pbs_guard] {msg}", file=sys.stderr)
    sys.exit(2)


def check_qdel(cmd):
    if re.search(r"\bqselect\b", cmd) and re.search(r"\bqdel\b", cmd):
        deny("qselect と qdel の組み合わせ（一括削除）は禁止。job id を個別に指定してください。")
    if re.search(r"\bqdel\b[^;&|]*\ball\b", cmd):
        deny("qdel all は禁止。job id を個別に指定してください。")


def qsub_scripts(cmd, base):
    cwd = base
    for seg in re.split(r"&&|;|\|\||\n", cmd):
        try:
            toks = shlex.split(seg)
        except ValueError:
            continue
        if toks[:1] == ["cd"] and len(toks) > 1:
            cwd = os.path.normpath(os.path.join(cwd, os.path.expanduser(toks[1])))
            continue
        if "qsub" not in toks:
            continue
        args = toks[toks.index("qsub") + 1:]
        script, i = None, 0
        while i < len(args):
            t = args[i]
            if t == "--":
                break
            if t in QSUB_VALUE_OPTS:
                i += 2
                continue
            if t.startswith("-"):
                i += 1
                continue
            script = t
            i += 1
        if script:
            yield os.path.normpath(os.path.join(cwd, os.path.expanduser(script)))


def check_qsub(cmd, base):
    for path in qsub_scripts(cmd, base):
        if not os.path.isfile(path):
            continue  # 解決できない場合は検査しない
        parts = path.split(os.sep)
        ok = (len(parts) >= 5 and parts[-2] != "" and parts[-3] == "jobs"
              and parts[-4].startswith("exp_") and parts[-5] == "experiments")
        if not ok or parts[-1] != "submit.sh":
            deny(f"{path} は experiments/exp_<id>/jobs/<job>/submit.sh ではありません（references/core/conventions.md）。")
        with open(path, errors="replace") as f:
            s = f.read()
        missing = [k for k, rx in REQUIRED.items() if not rx.search(s)]
        if missing:
            deny(f"{path} に #PBS {', '.join(missing)} がありません（references/core/pbs.md）。")
        if "{{" in s:
            deny(f"{path} にテンプレートの置換漏れ（{{{{...}}}}）があります。")
        job_dir = os.path.dirname(path)
        exp_dir = os.path.dirname(os.path.dirname(job_dir))
        if not os.path.isfile(os.path.join(exp_dir, "metadata.yaml")):
            deny(f"{exp_dir}/metadata.yaml がありません。design-aim で exp を作成してください。")
        if not os.path.isfile(os.path.join(job_dir, "job.yaml")):
            deny(f"{job_dir}/job.yaml がありません。record-experiment で job を登録してください。")
        msg = simguard.qsub_gate_problem(exp_dir, job_dir)
        if msg:
            deny(msg)


def config_error(msg):
    # hook の設定ミスは fail-closed（exit 2 = hook としては拒否）。理由は設定エラーと明示する
    print(f"[sim pbs_guard] 設定エラー（hook の --checks 指定）: {msg}。.claude/settings.json / .codex/hooks.json を "
          "`simsetup.py hooks --apply` で再配置してください。この間は Bash 実行が拒否されます。", file=sys.stderr)
    sys.exit(2)


def parse_checks(argv):
    raw = None
    for i, a in enumerate(argv):
        if a == "--checks":
            if i + 1 >= len(argv):
                config_error("--checks に値がない")
            raw = argv[i + 1]
        elif a.startswith("--checks="):
            raw = a.split("=", 1)[1]
    if raw is None:
        return {"submit", "delete"}
    items = [c.strip() for c in raw.split(",")]
    bad = [c for c in items if c not in ("submit", "delete")]
    if not items or bad:
        config_error(f"--checks は submit,delete のみ（指定: {raw!r}。空・空要素・未知の値は不可）")
    return set(items)


def main():
    checks = parse_checks(sys.argv[1:])
    try:
        data = json.load(sys.stdin)
    except (json.JSONDecodeError, ValueError):
        sys.exit(0)
    base = data.get("cwd") or os.getcwd()
    for cmd in find_commands(data.get("tool_input", data)):
        if "delete" in checks and "qdel" in cmd:
            check_qdel(cmd)
        if "submit" in checks and "qsub" in cmd:
            check_qsub(cmd, base)
    sys.exit(0)


if __name__ == "__main__":
    main()
