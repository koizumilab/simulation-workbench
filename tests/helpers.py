"""種別スクリプトのテスト用ヘルパー。

    from helpers import run_type_script
    r = run_type_script("dft", "dft_check.py", [run_dir], cwd=None)
    r.returncode, r.stdout, r.stderr

`types/<type>/scripts/<script>` を、`core/scripts`（simcheck.py）と `lib/*/`（simlammps.py など）を PYTHONPATH に足して実行する。
プラグインでは simcheck.py が同居するが、リポジトリ内では別ディレクトリのため。
unittest discover -s tests から実行されるので `from helpers import ...` で import できる。
"""
import json
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CORE_SCRIPTS = os.path.join(ROOT, "core", "scripts")
LIB_DIRS = [os.path.join(ROOT, "lib", d) for d in sorted(os.listdir(os.path.join(ROOT, "lib")))]
SCRIPT_PATH = os.pathsep.join([CORE_SCRIPTS, *LIB_DIRS])


def type_script(type_name, script):
    return os.path.join(ROOT, "types", type_name, "scripts", script)


def run_type_script(type_name, script, args=(), stdin=None, cwd=None, env=None):
    e = dict(os.environ if env is None else env)
    e["PYTHONPATH"] = SCRIPT_PATH + (os.pathsep + e["PYTHONPATH"] if e.get("PYTHONPATH") else "")
    return subprocess.run([sys.executable, type_script(type_name, script), *map(str, args)],
                          input=stdin, capture_output=True, text=True, cwd=cwd, env=e)


def read_text(path, mode="r"):
    with open(path, mode) as f:
        return f.read()


def write_text(path, text):
    with open(path, "w") as f:
        f.write(text)


def load_json(path):
    with open(path) as f:
        return json.load(f)
