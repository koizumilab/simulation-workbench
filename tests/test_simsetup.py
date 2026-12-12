"""simsetup.py（hook 配置・init-env・run）と ca_setup.steps のテスト。"""
import argparse
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout

from helpers import ROOT

CORE = os.path.join(ROOT, "core", "scripts")
CA = os.path.join(ROOT, "types", "ca", "scripts")
sys.path.insert(0, CORE)
sys.path.insert(0, CA)
import simsetup  # noqa: E402
import ca_setup  # noqa: E402

MARK = ".simwb/hooks/pbs_guard.py"


def run(argv):
    out, err = io.StringIO(), io.StringIO()
    code = 0
    with redirect_stdout(out), redirect_stderr(err):
        try:
            simsetup.main(argv)
        except SystemExit as e:
            code = e.code or 0
    return code, out.getvalue(), err.getvalue()


def jread(p):
    with open(p) as f:
        return json.load(f)


def read_text(p):
    with open(p) as f:
        return f.read()


class HooksTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.ws = os.path.realpath(self.tmp.name)
        self.claude = os.path.join(self.ws, ".claude", "settings.json")
        self.codex = os.path.join(self.ws, ".codex", "hooks.json")

    def tearDown(self):
        self.tmp.cleanup()

    def hooks(self, *extra, platform="both"):
        return run(["hooks", "--workspace", self.ws, "--platform", platform, *extra])

    def test_dry_run_writes_nothing(self):
        code, out, _ = self.hooks()
        self.assertEqual(code, 0)
        self.assertIn("dry-run", out)
        self.assertEqual(os.listdir(self.ws), [])

    def test_apply_places_files_and_commands(self):
        code, out, _ = self.hooks("--apply")
        self.assertEqual(code, 0)
        for f in ("pbs_guard.py", "simguard.py", "simcheck.py", "VERSION"):
            self.assertTrue(os.path.isfile(os.path.join(self.ws, ".simwb", "hooks", f)), f)
        c = jread(self.claude)["hooks"]["PreToolUse"][0]
        self.assertEqual(c["matcher"], "Bash")
        self.assertEqual(c["hooks"][0]["command"],
                         f'uv run --no-project python "$CLAUDE_PROJECT_DIR/{MARK}" --checks submit,delete')
        x = jread(self.codex)["hooks"]["PreToolUse"][0]
        self.assertEqual(x["matcher"], "Bash")
        self.assertIn("statusMessage", x["hooks"][0])
        self.assertIn("/hooks", out)  # Codex の trust 案内
        self.assertIn("trust", out)

    def test_codex_command_git_root_and_fallback(self):
        # git でない workspace → 絶対パスにフォールバック + 警告
        code, out, _ = self.hooks("--apply", platform="codex")
        cmd = jread(self.codex)["hooks"]["PreToolUse"][0]["hooks"][0]["command"]
        self.assertIn(f'"{self.ws}/{MARK}"', cmd)
        self.assertIn("警告", out)
        # git リポジトリのルート → git rev-parse で解決
        subprocess.run(["git", "init", "-q", self.ws], check=True)
        self.hooks("--apply", platform="codex")
        cmd = jread(self.codex)["hooks"]["PreToolUse"][0]["hooks"][0]["command"]
        self.assertEqual(cmd, f'uv run --no-project python "$(git rev-parse --show-toplevel)/{MARK}" --checks submit,delete')
        self.assertEqual(len(jread(self.codex)["hooks"]["PreToolUse"]), 1)  # 置換で重複しない

    def test_merge_preserves_existing_and_idempotent(self):
        os.makedirs(os.path.dirname(self.claude))
        other = {"matcher": "Edit", "hooks": [{"type": "command", "command": "echo hi"}]}
        with open(self.claude, "w") as f:
            json.dump({"permissions": {"allow": ["Bash(ls)"]}, "hooks": {"PreToolUse": [other], "Stop": [{"hooks": []}]}}, f)
        self.hooks("--apply", platform="claude")
        first = read_text(self.claude)
        self.hooks("--apply", platform="claude")
        self.assertEqual(read_text(self.claude), first)
        d = jread(self.claude)
        self.assertEqual(d["permissions"], {"allow": ["Bash(ls)"]})
        self.assertIn("Stop", d["hooks"])
        self.assertEqual(d["hooks"]["PreToolUse"][0], other)
        self.assertEqual(len(d["hooks"]["PreToolUse"]), 2)
        self.assertFalse(os.path.exists(self.codex))

    def test_select_checks(self):
        self.hooks("--apply", "--select", "pbs-submit", platform="claude")
        cmd = jread(self.claude)["hooks"]["PreToolUse"][0]["hooks"][0]["command"]
        self.assertTrue(cmd.endswith("--checks submit"))
        code, _, err = self.hooks("--select", "bogus")
        self.assertEqual(code, 2)

    def test_remove_only_ours(self):
        os.makedirs(os.path.dirname(self.claude))
        other = {"matcher": "Edit", "hooks": [{"type": "command", "command": "echo hi"}]}
        with open(self.claude, "w") as f:
            json.dump({"hooks": {"PreToolUse": [other]}}, f)
        self.hooks("--apply")
        code, _, _ = self.hooks("--apply", "--remove")
        self.assertEqual(code, 0)
        self.assertEqual(jread(self.claude), {"hooks": {"PreToolUse": [other]}})
        self.assertFalse(os.path.exists(self.codex))  # 空になった設定は削除
        self.assertFalse(os.path.exists(os.path.join(self.ws, ".simwb")))

    def test_remove_cleans_empty_dirs_only(self):
        self.hooks("--apply")
        self.hooks("--apply", "--remove")
        self.assertEqual(os.listdir(self.ws), [])  # .claude / .codex / .simwb が残らない
        # 他のファイルがあれば残す
        self.hooks("--apply")
        with open(os.path.join(self.ws, ".codex", "config.toml"), "w") as f:
            f.write("x")
        self.hooks("--apply", "--remove")
        self.assertTrue(os.path.isfile(os.path.join(self.ws, ".codex", "config.toml")))
        self.assertFalse(os.path.exists(os.path.join(self.ws, ".claude")))
        # 既存の空ディレクトリ（自分が作っていない）は触らない
        os.makedirs(os.path.join(self.ws, ".claude"), exist_ok=True)
        self.hooks("--apply", "--remove", platform="claude")
        self.assertTrue(os.path.isdir(os.path.join(self.ws, ".claude")))

    def test_unsafe_workspace_path_rejected(self):
        for name in ('a"b$(id)', "a`id`", "a$b", "a\\b", "a\nb"):
            ws = os.path.join(self.ws, name)
            os.makedirs(ws)
            for plat in ("codex", "both"):
                code, _, err = run(["hooks", "--workspace", ws, "--platform", plat, "--apply"])
                self.assertEqual(code, 2, name)
                self.assertIn("安全に埋め込めない", err)
            self.assertEqual(os.listdir(ws), [])  # 何も書かない
            # claude は $CLAUDE_PROJECT_DIR を使うので path を埋め込まない
            code, _, _ = run(["hooks", "--workspace", ws, "--platform", "claude", "--apply"])
            self.assertEqual(code, 0, name)
            cmd = jread(os.path.join(ws, ".claude", "settings.json"))["hooks"]["PreToolUse"][0]["hooks"][0]["command"]
            self.assertNotIn(name, cmd)

    def test_broken_json_exit2_and_no_write(self):
        os.makedirs(os.path.dirname(self.claude))
        with open(self.claude, "w") as f:
            f.write("{broken")
        code, _, err = self.hooks("--apply")
        self.assertEqual(code, 2)
        self.assertEqual(read_text(self.claude), "{broken")
        self.assertFalse(os.path.exists(os.path.join(self.ws, ".simwb")))
        self.assertFalse(os.path.exists(self.codex))


class PlacedHookTest(unittest.TestCase):
    """配置した pbs_guard.py が、元の scripts 無しで単体実行できる。"""

    def test_standalone(self):
        with tempfile.TemporaryDirectory() as d:
            ws = os.path.realpath(d)
            self.assertEqual(run(["hooks", "--workspace", ws, "--platform", "claude", "--apply"])[0], 0)
            hook = os.path.join(ws, ".simwb", "hooks", "pbs_guard.py")

            def call(cmd, *args):
                return subprocess.run([sys.executable, hook, *args], input=json.dumps(
                    {"cwd": ws, "tool_name": "Bash", "tool_input": {"command": cmd}}),
                    capture_output=True, text=True, env={"PATH": os.environ.get("PATH", "")})
            self.assertEqual(call("qselect -u me | xargs qdel").returncode, 2)
            self.assertEqual(call("qselect -u me | xargs qdel", "--checks", "submit").returncode, 0)
            self.assertEqual(call("qdel 12.pbs").returncode, 0)
            self.assertEqual(call("ls").returncode, 0)
            self.assertEqual(call("ls", "--checks", "bogus").returncode, 2)


class InitEnvTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.ws = os.path.realpath(self.tmp.name)
        self.env = os.path.join(self.ws, "environment.yaml")
        self.info = {"scheduler": {"type": "openpbs", "nodes": 3}, "gpu": {"detected_here": [
            {"model": "NVIDIA A100", "compute_cap": "8.0", "memory_mib": "40960", "driver": "535"}]},
            "ca": {"exaca": "not found"}}

    def tearDown(self):
        self.tmp.cleanup()

    def args(self, **kw):
        d = dict(workspace=self.ws, apply=False, force=False, prefix=[], build_dir=[])
        d.update(kw)
        return argparse.Namespace(**d)

    def call(self, **kw):
        out = io.StringIO()
        with redirect_stdout(out):
            simsetup.cmd_init_env(self.args(**kw), self.info)
        return out.getvalue()

    def test_dry_run_then_apply_then_force(self):
        out = self.call()
        self.assertIn("dry-run", out)
        self.assertFalse(os.path.exists(self.env))
        self.call(apply=True)
        text = read_text(self.env)
        self.assertIn("type: \"openpbs\"", text)
        self.assertIn("model: \"NVIDIA A100\"", text)
        self.assertIn("installed_version: \"unknown\"", text)
        self.assertIn("version: \"unknown\"", text)
        with open(self.env, "a") as f:
            f.write("# memo\n")
        out = self.call(apply=True)  # 既存は上書きしない
        self.assertIn("memo", read_text(self.env))
        self.assertIn("--force", out)
        self.call(apply=True, force=True)
        self.assertNotIn("# memo", read_text(self.env))


class CaSetupTest(unittest.TestCase):
    INFO = {"gpu": {"detected_here": [{"model": "A100", "compute_cap": "8.0"}]},
            "ca": {"kokkos_arch_candidates": ["AMPERE80"]}, "network": {"github": True}}

    def a(self, **kw):
        d = dict(exaca_version=None, kokkos_version=None)
        d.update(kw)
        return argparse.Namespace(**d)

    def test_requires_versions(self):
        for kw in ({}, {"exaca_version": "x"}, {"kokkos_version": "y"}):
            with self.assertRaises(SystemExit) as cm, redirect_stderr(io.StringIO()) as err:
                ca_setup.steps(self.INFO, self.a(**kw))
            self.assertEqual(cm.exception.code, 2)
            self.assertIn("version を指定してください", err.getvalue())

    def test_steps_gpu_and_cpu(self):
        st = ca_setup.steps(self.INFO, self.a(exaca_version="EV", kokkos_version="KV"))
        names = [s["name"] for s in st]
        self.assertEqual(names, ["build-ampere80", "smoke-ampere80", "build-omp", "smoke-omp"])
        b = next(s for s in st if s["name"] == "build-ampere80")
        self.assertIn("Kokkos_ARCH_AMPERE80=ON", b["script"])
        self.assertIn("kokkos-ampere80", b["script"])
        self.assertIn("git clone --branch", b["script"])
        self.assertIn("<要設定>", b["script"])
        sm = next(s for s in st if s["name"] == "smoke-ampere80")
        self.assertIn("Inp_DirSolidification.json", sm["script"])
        self.assertIn("ngpus=1", sm["script"])
        for s in st:
            r = subprocess.run(["bash", "-n"], input=s["script"], capture_output=True, text=True)
            self.assertEqual(r.returncode, 0, r.stderr)

    def test_no_gpu_and_no_network(self):
        info = {"gpu": {"detected_here": []}, "ca": {"kokkos_arch_candidates": []}, "network": {"github": False}}
        st = ca_setup.steps(info, self.a(exaca_version="EV", kokkos_version="KV"))
        names = [s["name"] for s in st]
        self.assertEqual(names, ["network", "gpu-not-detected", "build-omp", "smoke-omp"])
        self.assertNotIn("git clone --branch", st[2]["script"])

    def test_unfilled_placeholder_stops_script(self):
        st = ca_setup.steps(self.INFO, self.a(exaca_version="EV", kokkos_version="KV"))
        b = next(s for s in st if s["name"] == "build-omp")
        r = subprocess.run(["bash", "-c", b["script"]], capture_output=True, text=True, env={"PATH": os.environ["PATH"]})
        self.assertEqual(r.returncode, 2)


class RunTest(unittest.TestCase):
    """プラグイン相当の配置（simsetup + ca_setup + 依存）で run を実行。"""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.plug = os.path.join(self.tmp.name, "scripts")
        os.makedirs(self.plug)
        for f in os.listdir(CORE):
            if f.endswith(".py"):
                shutil.copy(os.path.join(CORE, f), self.plug)
        shutil.copy(os.path.join(CA, "ca_setup.py"), self.plug)
        shutil.copy(os.path.join(CA, "ca_env.py"), self.plug)
        os.makedirs(os.path.join(self.tmp.name, "templates"))
        shutil.copy(os.path.join(ROOT, "core", "templates", "environment.yaml"), os.path.join(self.tmp.name, "templates"))
        self.ws = os.path.join(self.tmp.name, "ws")
        os.makedirs(self.ws)

    def tearDown(self):
        self.tmp.cleanup()

    def sh(self, *args):
        env = {"PATH": "/usr/bin:/bin"}  # qstat・nvidia-smi 等が無い環境
        return subprocess.run([sys.executable, os.path.join(self.plug, "simsetup.py"), *args],
                              capture_output=True, text=True, env=env)

    def test_missing_version_exit2_without_output(self):
        r = self.sh("run", "--workspace", self.ws)
        self.assertEqual(r.returncode, 2)
        self.assertIn("version を指定してください", r.stderr)
        self.assertNotIn("plan", r.stdout)
        self.assertEqual(os.listdir(self.ws), [])

    def test_dry_run_apply(self):
        v = ["--exaca-version", "EV", "--kokkos-version", "KV", "--platform", "claude"]
        r = self.sh("run", "--workspace", self.ws, *v)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("dry-run", r.stdout)
        self.assertIn("build-omp", r.stdout)
        self.assertEqual(os.listdir(self.ws), [])
        r = self.sh("run", "--workspace", self.ws, *v, "--apply")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertTrue(os.path.isfile(os.path.join(self.ws, "environment.yaml")))
        self.assertTrue(os.path.isfile(os.path.join(self.ws, ".claude", "settings.json")))
        self.assertTrue(os.path.isfile(os.path.join(self.ws, ".simwb", "setup", "build-omp.sh")))
        # --execute は --apply 必須
        self.assertEqual(self.sh("run", "--workspace", self.ws, *v, "--execute").returncode, 2)
        # --only hooks は種別の version を要求しない
        r = self.sh("run", "--workspace", self.ws, "--only", "hooks", "--platform", "claude")
        self.assertEqual(r.returncode, 0, r.stderr)


if __name__ == "__main__":
    unittest.main()
