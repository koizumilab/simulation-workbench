"""ca_setup.py: version 検証・クォート・smoke の未設定停止。"""
import argparse
import io
import os
import re
import shlex
import stat
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stderr

from helpers import ROOT

sys.path.insert(0, os.path.join(ROOT, "types", "ca", "scripts"))
import ca_setup  # noqa: E402

INFO = {"gpu": {"detected_here": [{"model": "A100", "compute_cap": "8.0"}]},
        "ca": {"kokkos_arch_candidates": ["AMPERE80"]}, "network": {"github": True}}


def ns(ev="v2.1.0", kv="4.3.01"):
    return argparse.Namespace(exaca_version=ev, kokkos_version=kv)


class CaSetupSafety(unittest.TestCase):
    def test_bad_versions_exit2(self):
        for bad in ("v2;touch /tmp/X", "v2 && id", "$(id)", "`id`", "-x", "a b", "v\nx", "a'b", ""):
            for kw in ({"ev": bad}, {"kv": bad}):
                with self.assertRaises(SystemExit) as cm, redirect_stderr(io.StringIO()):
                    ca_setup.steps(INFO, ns(**kw))
                self.assertEqual(cm.exception.code, 2, repr(bad))

    def test_ok_versions_and_quoting(self):
        for ver in ("v2.1.0", "release/1.0", "4.3.01", "main"):
            st = ca_setup.steps(INFO, ns(ev=ver, kv=ver))
            for s in st:
                if s["script"]:
                    r = subprocess.run(["bash", "-n"], input=s["script"], capture_output=True, text=True)
                    self.assertEqual(r.returncode, 0, r.stderr)

    def test_no_injection_in_script(self):
        # 検証をすり抜けた場合の第二層: 生成物中の version は shlex.quote 済み
        a = ns(ev="v2;touch /tmp/X", kv="k")
        script = ca_setup.build_script("omp", "", a, True)
        words = shlex.split(script.split("fetch https://github.com/LLNL/ExaCA.git", 1)[1].split("\n", 1)[0])
        self.assertEqual(words[0], "v2;touch /tmp/X")  # 1 語として扱われる
        self.assertNotRegex(script, r"(?m)^\s*touch\b")

    def test_unsafe_arch_not_embedded(self):
        info = {"gpu": {"detected_here": [{"model": "x"}]}, "ca": {"kokkos_arch_candidates": ["AMPERE80;touch /tmp/X", "AMPERE80"]},
                "network": {"github": True}}
        st = ca_setup.steps(info, ns())
        self.assertFalse(any("touch" in s["script"] for s in st))
        self.assertTrue(any(s["name"] == "build-ampere80" for s in st))

    def test_help_tag_or_branch_only(self):
        ap = argparse.ArgumentParser()
        ca_setup.add_arguments(ap)
        h = ap.format_help()
        self.assertIn("タグまたはブランチ", h)
        self.assertNotIn("hash（必須", h)

    def test_module_bootstrap_present(self):
        s = ca_setup.build_script("omp", "", ns(), True)
        self.assertIn("/etc/profile.d/modules.sh", s)
        self.assertLess(s.index("modules.sh"), s.index("\nmodule load $MODULES"))


class SmokeScript(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.bin = os.path.join(self.tmp.name, "bin")
        os.makedirs(self.bin)
        for n, body in (("module", "exit 0"), ("qsub", f'echo "$@" > {self.tmp.name}/qsub.called')):
            p = os.path.join(self.bin, n)
            with open(p, "w") as f:
                f.write("#!/bin/sh\n" + body + "\n")
            os.chmod(p, 0o755)
        self.script = ca_setup.smoke_script("omp", "", ns())

    def tearDown(self):
        self.tmp.cleanup()

    def run_sh(self, **env):
        e = {"PATH": f"{self.bin}:/usr/bin:/bin", "PREFIX": os.path.join(self.tmp.name, "p"), "MODULES": "gcc", **env}
        return subprocess.run(["bash", "-c", self.script], capture_output=True, text=True, env=e)

    def test_unset_resources_stop_before_qsub(self):
        for env in ({}, {"QUEUE": "q"}, {"NCPUS": "4"}):
            r = self.run_sh(**env)
            self.assertEqual(r.returncode, 2, r.stderr)
            self.assertFalse(os.path.exists(os.path.join(self.tmp.name, "qsub.called")))

    def test_placeholder_left_in_submit_sh_stops(self):
        self.assertIn("grep -q '<要設定>'", self.script)
        self.assertLess(self.script.index("grep -q '<要設定>'"), self.script.index("qsub submit.sh"))

    def test_all_set_submits(self):
        r = self.run_sh(QUEUE="q", NCPUS="4")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertTrue(os.path.exists(os.path.join(self.tmp.name, "qsub.called")))
        with open(os.path.join(self.tmp.name, "p", "smoke-omp", "submit.sh")) as f:
            t = f.read()
        self.assertIn("select=1:ncpus=4:mpiprocs=1", t)
        self.assertNotIn("<要設定>", t)


if __name__ == "__main__":
    unittest.main()
