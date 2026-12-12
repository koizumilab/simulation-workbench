import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "core", "scripts"))
sys.path.insert(0, os.path.join(ROOT, "tests"))
import simcheck  # noqa: E402
import simguard  # noqa: E402
from helpers import read_text, run_type_script, write_text  # noqa: E402
SIMWB = os.path.join(ROOT, "core", "scripts", "simwb.py")
GUARD = os.path.join(ROOT, "core", "scripts", "pbs_guard.py")


def run(args, stdin=None, cwd=None):
    return subprocess.run([sys.executable] + args, input=stdin, capture_output=True, text=True, cwd=cwd)


class SimwbTest(unittest.TestCase):
    def test_gci_celik_example(self):
        # Celik et al. 2008, Table 1: p=1.53, phi_ext=6.1685, GCI_fine=2.2%
        r = run([SIMWB, "gci", "--phi", "6.063", "5.972", "5.863", "--h", "1", "1.5", "2.0"])
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("観測次数 p = 1.53", r.stdout)
        self.assertIn("外挿値 phi_ext = 6.168", r.stdout)
        self.assertIn("GCI_fine = 2.1", r.stdout)

    def test_new_exp_and_status(self):
        with tempfile.TemporaryDirectory() as d:
            r = run([SIMWB, "new-exp", "demo"], cwd=d)
            self.assertEqual(r.returncode, 0, r.stderr)
            r = run([SIMWB, "status", "--no-qstat"], cwd=d)
            self.assertIn("phase=aim", r.stdout)
            exp = os.path.join(d, "experiments", os.listdir(os.path.join(d, "experiments"))[0])
            self.assertTrue(os.path.basename(exp).startswith("exp_"))
            for f in ("metadata.yaml", "README.md"):
                self.assertTrue(os.path.isfile(os.path.join(exp, f)))
            r = run([SIMWB, "new-job", exp, "j01-encut400", "--param", "encut=400"], cwd=d)
            self.assertEqual(r.returncode, 0, r.stderr)
            jy = os.path.join(exp, "jobs", "j01-encut400", "job.yaml")
            with open(jy) as f:
                self.assertIn("params: {encut: 400}", f.read())
            text = Path(jy).read_text().replace("runs: []", 'runs:\n  - run: 1\n    reason: initial\n    pbs_id: "9.pbs"\n    exit_status: 0\n    verdict: pass')
            Path(jy).write_text(text)
            r = run([SIMWB, "status", "--no-qstat"], cwd=d)
            self.assertIn("run=1 pbs=9.pbs exit=0 verdict=pass", r.stdout)
            r = run([SIMWB, "validate"], cwd=d)
            self.assertEqual(r.returncode, 0, r.stdout)
            r = run([SIMWB, "index"], cwd=d)
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertIn(os.path.basename(exp), Path(d, "experiments", "README.md").read_text())


def make_exp(d, phase, required, verification, exp_level="{}", status="passed", extra_job=""):
    """validate 用の最小 exp を作る。verification は job.yaml の verification（フロー形式の行）。"""
    exp = os.path.join(d, "experiments", "exp_20261208-v")
    job = os.path.join(exp, "jobs", "j01-a")
    os.makedirs(job)
    Path(exp, "README.md").write_text("\n".join(["# t", "## 概要", "## 目的", "## 判断ログ", "## 検証", "## 結果", "## 結論"]))
    Path(exp, "metadata.yaml").write_text(f"""id: 20261208-v
type: dft
kind: comparison
phase: {phase}
aim:
  question: q
  qoi: [{{name: E, unit: eV, tolerance: 0.001}}]
  decision: d
design:
  hypothesis: h
  vary: {{a: [1]}}
  fixed: {{}}
  jobs: [j01-a]
verification:
  required: {required}
  exp_level: {exp_level}
""")
    Path(job, "job.yaml").write_text(f"""id: j01-a
status: {status}
runs:
  - run: 1
    verdict: pass
verification:
{verification}
{extra_job}""")
    os.makedirs(os.path.join(job, "runs", "1"))
    return exp


try:
    import yaml  # noqa: F401
    HAVE_YAML = True
except ImportError:
    HAVE_YAML = False


@unittest.skipUnless(HAVE_YAML, "PyYAML が必要")
class InputsFromTest(unittest.TestCase):
    OK = '  V0: {verdict: pass, evidence: "x"}\n  V1: {verdict: n/a, evidence: ""}'

    def run_with(self, inputs_from, depends_on="[]"):
        with tempfile.TemporaryDirectory() as d:
            exp = make_exp(d, phase="check", required="[V0, V1]", verification=self.OK)
            mp = Path(exp, "metadata.yaml")
            mp.write_text(mp.read_text().replace("  jobs: [j01-a]\n",
                f"  jobs: [j01-a]\n  depends_on: {depends_on}\n  inputs_from: {inputs_from}\n"))
            return run([SIMWB, "validate", "--no-guard", exp])

    def test_ok(self):
        r = self.run_with("[{exp: exp_20261201-m, job: j01, path: runs/1/t.csv}]", "[exp_20261201-m]")
        self.assertEqual(r.returncode, 0, r.stdout)
        self.assertNotIn("inputs_from", r.stdout)

    def test_not_in_depends_on_warns(self):
        r = self.run_with("[{exp: exp_20261201-m, job: j01, path: p}]")
        self.assertEqual(r.returncode, 0, r.stdout)
        self.assertIn("inputs_from", r.stdout)

    def test_missing_path_error(self):
        r = self.run_with("[{exp: exp_20261201-m}]", "[exp_20261201-m]")
        self.assertNotEqual(r.returncode, 0)


class VerdictTest(unittest.TestCase):
    OK = '  V0: {verdict: pass, evidence: "x"}\n  V1: {verdict: n/a, evidence: ""}'

    def validate(self, **kw):
        with tempfile.TemporaryDirectory() as d:
            exp = make_exp(d, **kw)
            return run([SIMWB, "validate", "--no-guard", exp])

    def test_ok(self):
        r = self.validate(phase="analyze", required="[V0, V1]", verification=self.OK)
        self.assertEqual(r.returncode, 0, r.stdout)

    def test_invalid_verdict(self):
        r = self.validate(phase="check", required="[V0, V1]",
                          verification='  V0: {verdict: ok, evidence: "x"}\n  V1: {verdict: pass, evidence: "y"}')
        self.assertEqual(r.returncode, 1, r.stdout)
        self.assertIn("verdict が不正 'ok'", r.stdout)

    def test_empty_evidence_warns(self):
        r = self.validate(phase="check", required="[V0, V1]",
                          verification='  V0: {verdict: pass, evidence: ""}\n  V1: {verdict: pass, evidence: "y"}')
        self.assertEqual(r.returncode, 0, r.stdout)
        self.assertIn("WARN", r.stdout)
        self.assertIn("evidence が空", r.stdout)

    def test_unknown_blocks_analyze(self):
        v = '  V0: {verdict: pass, evidence: "x"}\n  V1: {verdict: unknown, evidence: "手動確認"}'
        self.assertEqual(self.validate(phase="check", required="[V0, V1]", verification=v).returncode, 0)
        r = self.validate(phase="analyze", required="[V0, V1]", verification=v)
        self.assertEqual(r.returncode, 1, r.stdout)
        self.assertIn("V1: verdict=unknown", r.stdout)

    def test_excluded_job_skipped(self):
        v = '  V0: {verdict: fail, evidence: "x"}\n  V1: {verdict: unknown, evidence: ""}'
        r = self.validate(phase="analyze", required="[V0, V1]", verification=v, status="excluded")
        self.assertEqual(r.returncode, 0, r.stdout)

    def test_exp_level_unknown_blocks(self):
        r = self.validate(phase="analyze", required="[V0, V1, V2]", verification=self.OK,
                          exp_level='{V2: {verdict: unknown, evidence: "e"}}')
        self.assertEqual(r.returncode, 1, r.stdout)
        self.assertRegex(r.stdout, r"metadata\.yaml.*V2")

    def test_not_required_unknown_ok(self):
        v = '  V0: {verdict: pass, evidence: "x"}\n  V1: {verdict: pass, evidence: "y"}\n  V5: {verdict: unknown, evidence: ""}'
        r = self.validate(phase="analyze", required="[V0, V1]", verification=v)
        self.assertEqual(r.returncode, 0, r.stdout)


class SeriesTest(unittest.TestCase):
    def test_blockavg_col_name_and_index(self):
        import random
        random.seed(1)
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "t.csv")
            with open(p, "w") as f:
                f.write("time,temp,press\n")
                for i in range(200):
                    f.write(f"{i},{300 + random.random()},{i}\n")
            a = run([SIMWB, "blockavg", p, "--col", "temp"])
            b = run([SIMWB, "blockavg", p, "--col", "1"])
            self.assertEqual(a.returncode, 0, a.stderr)
            self.assertEqual(a.stdout, b.stdout)
            self.assertIn("N=200", a.stdout)
            c = run([SIMWB, "blockavg", p, "--col", "nosuch"])
            self.assertNotEqual(c.returncode, 0)
            # 空白区切り + コメントヘッダ
            q = os.path.join(d, "t.dat")
            with open(q, "w") as f:
                f.write("# Time Cd\n")
                for i in range(100):
                    f.write(f"{i} {1 + (i % 7) * 0.01}\n")
            self.assertEqual(run([SIMWB, "blockavg", q, "--col", "Cd"]).returncode, 0)

    def test_concat(self):
        with tempfile.TemporaryDirectory() as d:
            p1, p2, p3, out = (os.path.join(d, x) for x in ("a.csv", "b.csv", "c.csv", "o.csv"))
            Path(p1).write_text("time,x\n0,1\n1,2\n2,3\n3,4\n")
            Path(p2).write_text("time,x\n2,30\n3,40\n4,50\n")      # t=2 から再開（重複区間は後勝ち）
            Path(p3).write_text("time,y\n5,1\n")
            r = run([SIMWB, "concat", out, p1, p2])
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertEqual(Path(out).read_text().split(), ["time,x", "0,1", "1,2", "2,30", "3,40", "4,50"])
            r = run([SIMWB, "concat", out, p1, p3])
            self.assertNotEqual(r.returncode, 0)
            self.assertIn("一致しません", r.stderr)
            r = run([SIMWB, "concat", out, p1, p2, "--time-col", "time"])
            self.assertEqual(r.returncode, 0, r.stderr)


class GuardTest(unittest.TestCase):
    def hook(self, cmd, cwd):
        return run([GUARD], stdin=json.dumps({"tool_name": "Bash", "cwd": cwd, "tool_input": {"command": cmd}}))

    def test_rules(self):
        with tempfile.TemporaryDirectory() as d:
            exp = os.path.join(d, "experiments", "exp_20261208-a")
            job = os.path.join(exp, "jobs", "j01")
            os.makedirs(job)
            write_text(os.path.join(exp, "metadata.yaml"), "")
            write_text(os.path.join(job, "job.yaml"), "")
            ok = "#!/bin/bash\n#PBS -N a\n#PBS -l select=1:ncpus=4\n#PBS -l walltime=01:00:00\n"
            with open(os.path.join(job, "submit.sh"), "w") as f:
                f.write(ok)
            self.assertEqual(self.hook("cd experiments/exp_20261208-a/jobs/j01 && qsub submit.sh", d).returncode, 2)  # input ゲート未実行
            simguard.save_result(exp, {"gate": "input", "ok": True, "results": [], "fingerprint": simguard.fingerprint(exp, "input")})
            self.assertEqual(self.hook("cd experiments/exp_20261208-a/jobs/j01 && qsub submit.sh", d).returncode, 0)
            with open(os.path.join(job, "submit.sh"), "w") as f:
                f.write("#!/bin/bash\n#PBS -N a\n")
            self.assertEqual(self.hook("cd experiments/exp_20261208-a/jobs/j01 && qsub submit.sh", d).returncode, 2)
            with open(os.path.join(d, "x.pbs"), "w") as f:
                f.write(ok)
            self.assertEqual(self.hook("qsub x.pbs", d).returncode, 2)
            # jobs/<job>/ 直下でも submit.sh 以外の名前は拒否
            with open(os.path.join(job, "job.pbs"), "w") as f:
                f.write(ok)
            self.assertEqual(self.hook("cd experiments/exp_20261208-a/jobs/j01 && qsub job.pbs", d).returncode, 2)
            self.assertEqual(self.hook("qselect -u me | xargs qdel", d).returncode, 2)
            self.assertEqual(self.hook("qdel 12.pbs", d).returncode, 0)


def make_run(d, exit_status=None, log=None, exp_job=True):
    """experiments/exp_x/jobs/j01/runs/1 を作り run_dir を返す。job.yaml に exit_status を書く。"""
    job = os.path.join(d, "experiments", "exp_20261208-x", "jobs", "j01")
    run_dir = os.path.join(job, "runs", "1")
    os.makedirs(run_dir)
    es = "null" if exit_status is None else exit_status
    Path(job, "job.yaml").write_text(f"id: j01\nstatus: finished\nruns:\n  - run: 1\n    reason: initial\n    exit_status: {es}\n")
    if log is not None:
        Path(run_dir, "pbs.log").write_text(log)
    return run_dir


class SimcheckTest(unittest.TestCase):
    def test_emit_and_exit_codes(self):
        import io
        buf = io.StringIO()
        vs = [simcheck.Verdict("V0", "pass", 'a "q"\nb'), simcheck.Verdict("V1", "unknown", "x")]
        self.assertEqual(simcheck.emit(vs, out=buf), 0)
        self.assertTrue(buf.getvalue().startswith("verification:\n  V0: {verdict: pass, evidence: \"a \\\"q\\\" b\"}"))
        buf = io.StringIO()
        f = simcheck.Failure("resource", "timeout", "d", "e")
        self.assertEqual(simcheck.emit([simcheck.Verdict("V0", "fail", "x")], f, out=buf), 1)
        self.assertIn("failure:", buf.getvalue())
        self.assertIn("action: extend", buf.getvalue())
        # fail なのに failure 無し → unknown を補う
        buf = io.StringIO()
        simcheck.emit([simcheck.Verdict("V0", "fail", "x")], out=buf)
        self.assertIn("category: unknown", buf.getvalue())
        with self.assertRaises(ValueError):
            simcheck.Verdict("V0", "ok")
        with self.assertRaises(ValueError):
            simcheck.Failure("resource", "nosuch")
        with self.assertRaises(ValueError):
            simcheck.Failure("bogus")

    def test_bad_input_exit2(self):
        r = run([os.path.join(ROOT, "core", "scripts", "simcheck.py"), "classify", "/nonexistent-run-dir"])
        self.assertEqual(r.returncode, 2)

    def classify(self, **kw):
        with tempfile.TemporaryDirectory() as d:
            return simcheck.classify_pbs(make_run(d, **kw))

    def test_classify_pbs(self):
        c = self.classify(exit_status=-1)
        self.assertEqual((c.category, c.subcategory, c.action), ("scheduler", "launch", "rerun"))
        c = self.classify(exit_status=271, log="=>> PBS: job killed: walltime 3612 exceeded limit 3600\n")
        self.assertEqual((c.category, c.subcategory, c.action), ("resource", "timeout", "extend"))
        self.assertIn("pbs.log:1", c.evidence)
        c = self.classify(exit_status=265, log="=>> PBS: job killed: mem 9000000kb exceeded limit 8000000kb\n")
        self.assertEqual((c.category, c.subcategory, c.action), ("resource", "memory", "fix-resources"))
        c = self.classify(exit_status=1, log="write error: No space left on device\n")
        self.assertEqual(c.subcategory, "disk")
        c = self.classify(exit_status=1, log="Disk quota exceeded\n")
        self.assertEqual(c.subcategory, "disk")
        c = self.classify(exit_status=1, log="Failed to checkout license feature abc\n")
        self.assertEqual((c.subcategory, c.action), ("license", "rerun"))
        self.assertIn("要確認", c.detail)
        c = self.classify(exit_status=137, log="line 9: 123 Killed mpirun a.out\n")
        self.assertEqual(c.subcategory, "memory")
        self.assertIn("要確認", c.detail)
        c = self.classify(exit_status=271, log="nothing special\n")
        self.assertEqual((c.category, c.subcategory, c.action), ("scheduler", "terminated", "report"))
        self.assertIsNone(self.classify(exit_status=0, log="No space left on device\n"))   # 正常終了ならログを見ない
        self.assertIsNone(self.classify(exit_status=1, log="all fine\n"))
        self.assertIsNone(self.classify(exit_status=None))

    def test_classify_explicit_exit_status(self):
        with tempfile.TemporaryDirectory() as d:
            run_dir = make_run(d, exit_status=None, log="")
            c = simcheck.classify_pbs(run_dir, exit_status=-3)
            self.assertEqual(c.subcategory, "launch")

    def test_thresholds_layers(self):
        with tempfile.TemporaryDirectory() as d:
            td = os.path.join(d, "thresholds.json")
            Path(td).write_text(json.dumps({"_c": "x", "V1.a": {"value": 0.9, "unit": "", "source": "s"},
                                            "V5.b": {"value": 1e-4, "unit": "rel", "source": "s"}}))
            th = simcheck.load_thresholds(td)
            self.assertEqual((th["V1.a"], th.sources["V1.a"]), (0.9, "default"))
            self.assertNotIn("_c", th)
            md = os.path.join(d, "metadata.yaml")
            Path(md).write_text("id: x\nverification:\n  required: [V0]\n  thresholds:\n    V1.a: 0.8  # 理由\n    V9.zz: 3\n")
            th = simcheck.load_thresholds(td, md)
            self.assertEqual((th["V1.a"], th.sources["V1.a"]), (0.8, "metadata"))
            self.assertTrue(any("V9.zz" in w for w in th.warnings))
            th = simcheck.load_thresholds(td, md, ["V1.a=0.5", "V5.b=2e-3"])
            self.assertEqual((th["V1.a"], th.sources["V1.a"]), (0.5, "cli"))
            self.assertEqual(th["V5.b"], 2e-3)
            self.assertIn("V1.a=0.5[cli]", th.fmt("V1.a"))
            self.assertIn("V5.b=0.002 rel[cli]", th.fmt("V5.b"))
            # 解釈できない metadata は無視して WARN
            Path(md).write_text("verification:\n  thresholds: &anchor\n    V1.a: {value: 0.1}\n")
            th = simcheck.load_thresholds(td, md)
            if th.sources["V1.a"] == "default":
                self.assertTrue(th.warnings)
            # 既定ファイルが無くても落ちない
            self.assertTrue(simcheck.load_thresholds(os.path.join(d, "none.json")).warnings)

    def test_validate_schema(self):
        sch = {"type": "object", "required": ["code", "n"],
               "properties": {"code": {"type": "string", "enum": ["vasp", "qe"]},
                              "n": {"type": "integer", "minimum": 1, "maximum": 10},
                              "k": {"type": "array", "items": {"type": "number"}},
                              "x": {"type": ["number", "null"]}}}
        ok = {"code": "vasp", "n": 3, "k": [1, 2.5], "x": None}
        self.assertEqual(simcheck.validate_schema(ok, sch), [])
        e = simcheck.validate_schema({"code": "abc", "n": 11, "k": [1, "a"], "x": "s"}, sch)
        self.assertEqual(len(e), 4, e)
        self.assertTrue(any("enum" in x for x in e) and any("maximum" in x for x in e))
        self.assertIn("必須", simcheck.validate_schema({"code": "vasp"}, sch)[0])
        self.assertTrue(simcheck.validate_schema({"code": "vasp", "n": True}, sch))   # bool は integer でない
        self.assertTrue(simcheck.validate_schema([], sch))


class FailureValidateTest(unittest.TestCase):
    JOB = """id: j01-a
status: failed
runs:
  - run: 1
    verdict: fail
    diagnosis: "d"
{failure}verification:
  V0: {{verdict: fail, evidence: "e"}}
"""

    def validate(self, failure, schema=None, params="{}", system=None, phase="check"):
        with tempfile.TemporaryDirectory() as d:
            exp = make_exp(d, phase=phase, required="[V0, V1]", verification="  V0: {verdict: pass, evidence: x}")
            job = Path(exp, "jobs", "j01-a", "job.yaml")
            text = self.JOB.format(failure=failure).replace("id: j01-a", f"id: j01-a\nparams: {params}")
            job.write_text(text)
            args = [SIMWB, "validate", "--no-guard", exp]
            if schema is not None:
                sp = os.path.join(d, "schema.json")
                Path(sp).write_text(json.dumps(schema))
                args += ["--schema", sp]
            if system is not None:
                m = Path(exp, "metadata.yaml")
                m.write_text(m.read_text() + f"system: {system}\n")
            return run(args)

    def test_missing_category_is_error(self):
        r = self.validate("")
        self.assertEqual(r.returncode, 1, r.stdout)
        self.assertIn("failure.category", r.stdout)

    def test_bad_category_is_error(self):
        r = self.validate("    failure: {category: oops, subcategory: x, evidence: e, action: report}\n")
        self.assertEqual(r.returncode, 1, r.stdout)
        self.assertIn("failure.category", r.stdout)

    def test_ok_failure(self):
        r = self.validate("    failure: {category: resource, subcategory: timeout, detail: d, evidence: e, action: extend}\n")
        self.assertEqual(r.returncode, 0, r.stdout)

    def test_bad_action_and_subcategory(self):
        r = self.validate("    failure: {category: resource, subcategory: nosuch, evidence: e, action: nap}\n")
        self.assertEqual(r.returncode, 1, r.stdout)
        self.assertIn("failure.action が不正", r.stdout)
        self.assertIn("subcategory", r.stdout)   # WARN
        r = self.validate("    failure: {category: input, evidence: \"\", action: fix-input}\n")
        self.assertEqual(r.returncode, 0, r.stdout)
        self.assertIn("failure.evidence が空", r.stdout)

    def test_schema_params_and_system(self):
        f = "    failure: {category: input, evidence: e, action: fix-input}\n"
        schema = {"system": {"type": "object", "required": ["code"]},
                  "params": {"type": "object", "properties": {"encut": {"type": "number", "minimum": 100}}},
                  "qoi_names": ["total_energy"]}
        r = self.validate(f, schema=schema, params="{encut: 50}", system="{code: vasp}")
        self.assertEqual(r.returncode, 1, r.stdout)  # PyYAML 無しでも simcheck.load_yaml で検査される
        self.assertIn("params.encut", r.stdout)
        self.assertIn("minimum", r.stdout)
        self.assertIn("推奨名", r.stdout)      # qoi 'E' は推奨名にない（WARN）
        r = self.validate(f, schema=schema, params="{encut: 500}", system="{code: vasp}")
        self.assertEqual(r.returncode, 0, r.stdout)
        r = self.validate(f, schema=schema, params="{encut: 500}", system="{}")
        self.assertEqual(r.returncode, 1, r.stdout)
        self.assertIn("system.code", r.stdout)


class HelpersTest(unittest.TestCase):
    def test_run_type_script_sees_simcheck(self):
        with tempfile.TemporaryDirectory() as d:
            # 種別スクリプトの代わりに types/ 配下の既存スクリプトを PYTHONPATH 付きで起動できること
            scripts = [(t, f) for t in os.listdir(os.path.join(ROOT, "types"))
                       for f in (os.listdir(os.path.join(ROOT, "types", t, "scripts"))
                                 if os.path.isdir(os.path.join(ROOT, "types", t, "scripts")) else [])
                       if f.endswith("_check.py")]
            t, f = scripts[0]
            r = run_type_script(t, f, [os.path.join(d, "no-such-dir")])
            self.assertEqual(r.returncode, 2, r.stderr)


class BuildTest(unittest.TestCase):
    def test_build_check(self):
        # 他テストが plugins/*/scripts に作る __pycache__ / .pyc は無視される
        cache = os.path.join(ROOT, "plugins", "claude", "sim-ca", "scripts", "__pycache__")
        existed = os.path.isdir(cache)
        os.makedirs(cache, exist_ok=True)
        stray = os.path.join(cache, "zz_stray.cpython-314.pyc")
        Path(stray).write_bytes(b"")
        try:
            r = run([os.path.join(ROOT, "scripts", "build.py"), "--check"])
        finally:
            os.remove(stray)
            if not existed:
                os.rmdir(cache)
        self.assertEqual(r.returncode, 0, r.stderr)


if __name__ == "__main__":
    unittest.main()
