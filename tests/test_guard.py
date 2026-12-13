"""ガードレール（simguard / simwb guard / pbs_guard / simcheck の YAML・phys / build lint）のテスト。"""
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

SIMWB = os.path.join(ROOT, "core", "scripts", "simwb.py")
HOOK = os.path.join(ROOT, "core", "scripts", "pbs_guard.py")
FX = os.path.join(ROOT, "tests", "fixtures", "guard")
try:
    import yaml  # type: ignore
except ImportError:
    yaml = None


def sh(args, stdin=None):
    return subprocess.run([sys.executable, *args], input=stdin, capture_output=True, text=True)


def make_exp(d, extra_meta="", params="{encut: 400}", phase="input", readme_extra=""):
    exp = os.path.join(d, "experiments", "exp_20261208-g")
    job = os.path.join(exp, "jobs", "j01-a")
    os.makedirs(os.path.join(job, "runs", "1"))
    Path(exp, "README.md").write_text("# t\n## 概要\n## 目的\n## 判断ログ\n" + readme_extra + "## 検証\n## 結果\n## 結論\n")
    Path(exp, "metadata.yaml").write_text(f"""id: 20261208-g
type: dft
kind: comparison
phase: {phase}
aim:
  question: q
  qoi: [{{name: E, unit: eV, tolerance: 0.001, plausible_range: [-10, 0], plausible_source: lit}}]
  decision: d
system: {{code: vasp}}
design:
  hypothesis: h
  vary: {{encut: [400]}}
  fixed: {{}}
  jobs: [j01-a]
verification:
  required: [V0, V1]
{extra_meta}""")
    Path(job, "job.yaml").write_text(f"id: j01-a\nparams: {params}\nstatus: prepared\nruns: []\nverification: {{}}\n")
    return exp


def guard(exp, gate, *extra, core=True, rules="type_rules.json"):
    args = [SIMWB, "guard", exp, "--gate", gate, "--json", "--core-rules", os.path.join(FX, "core_empty.json"),
            "--type-rules", os.path.join(FX, rules), "--scripts-dir", os.path.join(FX, "scripts"), *extra]
    r = sh(args)
    try:
        return r, json.loads(r.stdout)
    except ValueError:
        return r, None


def by_id(res, rid, target=None):
    return [x for x in res["results"] if x["id"] == rid and (target is None or x["target"] == target)][0]


class YamlTest(unittest.TestCase):
    SAMPLE = """a: 1
b: [x, 2, 3.5, true, null, "q # not comment"]   # comment
c: {k: v, n: [1, 2], m: {z: ~}}
l:
- plain
- {k: v}
- name: "q"
  unit: m
  sub:
    - a: b
      c: 2.5
d:
  e: 'it''s'
  f:
    - 1
    - 2
g: 2026-12-08T10:00:00+09:00
h:
runs: []
"""

    def test_parse_subset(self):
        d = simcheck.parse_yaml(self.SAMPLE)
        self.assertEqual(d["b"], ["x", 2, 3.5, True, None, "q # not comment"])
        self.assertEqual(d["c"], {"k": "v", "n": [1, 2], "m": {"z": None}})
        self.assertEqual(d["l"][2], {"name": "q", "unit": "m", "sub": [{"a": "b", "c": 2.5}]})
        self.assertEqual(d["d"], {"e": "it's", "f": [1, 2]})
        self.assertIsNone(d["h"])
        self.assertEqual(d["runs"], [])

    def test_unsupported(self):
        for bad in ("a: |\n  x\n", "a: &x 1\n", "a: [1, 2\nb: 3\n", "a: {k"):
            with self.assertRaises(simcheck.YamlError, msg=bad):
                simcheck.parse_yaml(bad)

    def test_templates_match_pyyaml(self):
        for f in ("metadata.yaml", "job.yaml"):
            text = Path(ROOT, "core", "templates", f).read_text()
            mine = simcheck.parse_yaml(text)
            self.assertTrue(mine)
            if yaml:
                self.assertEqual(mine, yaml.safe_load(text), f)

    @unittest.skipUnless(yaml, "PyYAML が必要")
    def test_sample_matches_pyyaml(self):
        ref = yaml.safe_load(self.SAMPLE)
        ref["g"] = str(ref["g"]) if not isinstance(ref["g"], str) else ref["g"]
        mine = simcheck.parse_yaml(self.SAMPLE)
        for k in ("a", "b", "c", "l", "d", "h", "runs"):
            self.assertEqual(mine[k], ref[k], k)

    def test_load_yaml_file(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "x.yaml")
            Path(p).write_text("a: 1\n")
            self.assertEqual(simcheck.load_yaml(p), {"a": 1})
            self.assertEqual(simcheck._load_yaml(os.path.join(d, "none.yaml")), None)


class GuardRunTest(unittest.TestCase):
    def test_pass_fail_unknown_and_exit_code(self):
        with tempfile.TemporaryDirectory() as d:
            exp = make_exp(d)
            r, res = guard(exp, "input")
            self.assertEqual(r.returncode, 1, r.stderr)
            self.assertFalse(res["ok"])
            ok = by_id(res, "dft.fx.job_ok")
            self.assertEqual(ok["status"], "pass")
            self.assertIn("PASS:", ok["evidence"])
            self.assertIn("j01-a", ok["evidence"])                      # {job_dir} 展開
            self.assertEqual(by_id(res, "dft.fx.job_fail")["status"], "fail")
            self.assertEqual(by_id(res, "dft.fx.exp_unknown")["status"], "unknown")   # exit 2
            self.assertEqual(by_id(res, "dft.fx.warn_fail")["status"], "fail")        # warn は止めない
            self.assertEqual(by_id(res, "dft.fx.crash")["status"], "unknown")         # その他の exit も unknown
            self.assertEqual(by_id(res, "dft.fx.manual")["status"], "unknown")        # ack 無し
            saved = json.loads(Path(exp, ".guard", "input.json").read_text())
            self.assertEqual(saved["gate"], "input")
            self.assertIn("type", saved["rules_sha256"])
            self.assertIn("metadata", saved["fingerprint"])

    def test_human_table(self):
        with tempfile.TemporaryDirectory() as d:
            exp = make_exp(d)
            r = sh([SIMWB, "guard", exp, "--gate", "input", "--core-rules", os.path.join(FX, "core_empty.json"),
                    "--type-rules", os.path.join(FX, "type_rules.json"), "--scripts-dir", os.path.join(FX, "scripts")])
            self.assertEqual(r.returncode, 1)
            self.assertIn("[FAIL] error dft.fx.job_fail @j01-a", r.stdout)
            self.assertIn("[PASS] error dft.fx.job_ok @j01-a", r.stdout)

    def test_ack_and_waiver(self):
        guardrails = """guardrails:
  acks:
    - {id: dft.fx.manual, target: exp, by: tester, date: 2026-12-09, note: "確認済み"}
  waivers:
    - {id: dft.fx.job_fail, target: j01-a, reason: "意図的", by: tester, date: 2026-12-09}
    - {id: dft.fx.exp_unknown, reason: "判定対象外", by: tester, date: 2026-12-09}
"""
        with tempfile.TemporaryDirectory() as d:
            exp = make_exp(d, extra_meta=guardrails)
            r, res = guard(exp, "input")
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            self.assertTrue(res["ok"])
            self.assertEqual(by_id(res, "dft.fx.manual")["status"], "ack")
            self.assertEqual(by_id(res, "dft.fx.job_fail")["status"], "waived")
            self.assertIn("意図的", by_id(res, "dft.fx.job_fail")["evidence"])
            # README に rule id が無い → WARN
            self.assertTrue(any("dft.fx.job_fail" in w and "README" in w for w in res["warnings"]))
        with tempfile.TemporaryDirectory() as d:
            exp = make_exp(d, extra_meta=guardrails, readme_extra="- 2026-12-09 [input] dft.fx.job_fail dft.fx.exp_unknown を waive — 意図的\n")
            r, res = guard(exp, "input")
            self.assertEqual(r.returncode, 0)
            self.assertFalse([w for w in res["warnings"] if "README" in w])

    def test_incomplete_ack_and_waiver_are_invalid(self):
        bad = """guardrails:
  acks: [{id: dft.fx.manual, by: tester}]
  waivers: [{id: dft.fx.job_fail, reason: x}]
"""
        with tempfile.TemporaryDirectory() as d:
            exp = make_exp(d, extra_meta=bad)
            r, res = guard(exp, "input")
            self.assertEqual(by_id(res, "dft.fx.manual")["status"], "unknown")
            self.assertEqual(by_id(res, "dft.fx.job_fail")["status"], "fail")
            self.assertEqual(r.returncode, 1)

    def test_params_and_meta_placeholders(self):
        with tempfile.TemporaryDirectory() as d:
            exp = make_exp(d)
            r, res = guard(exp, "check")
            self.assertIn("args=400|vasp", by_id(res, "dft.fx.params")["evidence"])
            m = by_id(res, "dft.fx.params_missing")
            self.assertEqual(m["status"], "unknown")
            self.assertIn("nosuch が未定義", m["evidence"])
            rd = by_id(res, "dft.fx.run_dir")
            self.assertEqual(rd["status"], "pass")
            self.assertTrue(rd["target"].endswith("runs/1"))
            self.assertIn("runs/1", rd["evidence"])

    def test_partial_job_does_not_set_gate(self):
        with tempfile.TemporaryDirectory() as d:
            exp = make_exp(d)
            guard(exp, "input", "--job", "j01-a")
            self.assertTrue(os.path.isfile(os.path.join(exp, ".guard", "input.partial.json")))
            self.assertFalse(os.path.isfile(os.path.join(exp, ".guard", "input.json")))

    def test_bad_rules_exit_2(self):
        with tempfile.TemporaryDirectory() as d:
            exp = make_exp(d)
            bad = os.path.join(d, "bad.json")
            Path(bad).write_text(json.dumps({"rules": [{"id": "x.y", "gate": "nope", "severity": "x", "summary": "s", "check": {}}]}))
            r = sh([SIMWB, "guard", exp, "--gate", "input", "--core-rules", os.path.join(FX, "core_empty.json"), "--type-rules", bad])
            self.assertEqual(r.returncode, 2)
            r = sh([SIMWB, "guard", os.path.join(d, "none"), "--gate", "input"])
            self.assertEqual(r.returncode, 2)

    def test_real_core_rules(self):
        """同梱の core/guardrails.json: 組み込み判定が動き、manual は ack 待ち。"""
        with tempfile.TemporaryDirectory() as d:
            exp = make_exp(d, phase="design")
            r = sh([SIMWB, "guard", exp, "--gate", "design", "--json", "--type-rules", os.path.join(FX, "type_rules.json")])
            res = json.loads(r.stdout)
            self.assertEqual(by_id(res, "core.design.qoi_tolerance")["status"], "pass")
            self.assertEqual(by_id(res, "core.design.jobs_registered")["status"], "pass")
            self.assertEqual(by_id(res, "core.design.plausible_declared")["status"], "pass")
            self.assertEqual(by_id(res, "core.design.question_single")["status"], "unknown")
            self.assertEqual(r.returncode, 1)
            self.assertEqual(by_id(res, "core.design.numerical_basis")["status"], "fail")   # warn
            self.assertTrue(by_id(res, "core.design.numerical_basis")["severity"] == "warn")

    def test_adopted_match(self):
        with tempfile.TemporaryDirectory() as d:
            up = os.path.join(d, "experiments", "exp_20261201-up")
            os.makedirs(up)
            Path(up, "metadata.yaml").write_text("id: 20261201-up\ntype: dft\nkind: convergence\nconclusion:\n  adopted: {encut: 520}\n")
            exp = make_exp(d, phase="input")
            mp = Path(exp, "metadata.yaml")
            mp.write_text(mp.read_text().replace("  jobs: [j01-a]\n", "  jobs: [j01-a]\n  depends_on: [exp_20261201-up]\n"))
            r = sh([SIMWB, "guard", exp, "--gate", "input", "--json", "--type-rules", os.path.join(FX, "type_rules.json"),
                    "--scripts-dir", os.path.join(FX, "scripts")])
            res = json.loads(r.stdout)
            m = by_id(res, "core.input.adopted_match")
            self.assertEqual(m["status"], "fail")        # params.encut 400 != 520
            self.assertIn("520", m["evidence"])
            self.assertEqual(by_id(res, "core.input.adopted_recorded")["status"], "pass")
            jp = Path(exp, "jobs", "j01-a", "job.yaml")
            jp.write_text(jp.read_text().replace("encut: 400", "encut: 520"))
            r = sh([SIMWB, "guard", exp, "--gate", "input", "--json", "--type-rules", os.path.join(FX, "type_rules.json"),
                    "--scripts-dir", os.path.join(FX, "scripts")])
            self.assertEqual(by_id(json.loads(r.stdout), "core.input.adopted_match")["status"], "pass")


class GateIntegrationTest(unittest.TestCase):
    def validate(self, exp, *extra):
        return sh([SIMWB, "validate", exp, *extra])

    def test_validate_requires_crossed_gates_and_detects_stale(self):
        with tempfile.TemporaryDirectory() as d:
            exp = make_exp(d, phase="run")
            r = self.validate(exp)
            self.assertEqual(r.returncode, 1, r.stdout)
            self.assertIn("design ゲートが未実行", r.stdout)
            self.assertIn("input ゲートが未実行", r.stdout)
            self.assertEqual(self.validate(exp, "--no-guard").returncode, 0)
            # 全ルールを通す（空ルールのゲート）
            for g in ("design", "input"):
                r = sh([SIMWB, "guard", exp, "--gate", g, "--core-rules", os.path.join(FX, "core_empty.json"),
                        "--type-rules", os.path.join(FX, "core_empty.json")])
                self.assertEqual(r.returncode, 0, r.stderr + r.stdout)
            r = self.validate(exp)
            self.assertEqual(r.returncode, 0, r.stdout)
            self.assertNotIn("stale", r.stdout)
            st = sh([SIMWB, "status", "--no-qstat", exp])
            self.assertIn("design=ok input=ok check=- analyze=-", st.stdout)
            # phase / status / runs の更新では stale にならない
            mp = Path(exp, "metadata.yaml")
            mp.write_text(mp.read_text().replace("phase: run", "phase: check"))
            jp = Path(exp, "jobs", "j01-a", "job.yaml")
            jp.write_text(jp.read_text().replace("status: prepared", "status: finished"))
            r = self.validate(exp, "--no-guard")
            self.assertNotIn("stale", r.stdout)
            # params を変えると stale（WARN。ERROR ではない）
            jp.write_text(jp.read_text().replace("encut: 400", "encut: 500"))
            r = self.validate(exp, "--no-guard")
            self.assertIn("stale", r.stdout)
            self.assertEqual(r.returncode, 0)
            self.assertIn("input=stale", sh([SIMWB, "status", "--no-qstat", exp]).stdout)

    def test_failed_gate_is_error(self):
        with tempfile.TemporaryDirectory() as d:
            exp = make_exp(d, phase="run")
            guard(exp, "input")          # fail する
            sh([SIMWB, "guard", exp, "--gate", "design", "--core-rules", os.path.join(FX, "core_empty.json"),
                "--type-rules", os.path.join(FX, "core_empty.json")])
            r = self.validate(exp)
            self.assertEqual(r.returncode, 1)
            self.assertIn("input ゲートが不合格", r.stdout)

    def test_hook_denies_without_or_stale_input_gate(self):
        with tempfile.TemporaryDirectory() as d:
            exp = make_exp(d)
            job = os.path.join(exp, "jobs", "j01-a")
            Path(job, "submit.sh").write_text("#!/bin/bash\n#PBS -N a\n#PBS -l select=1:ncpus=4\n#PBS -l walltime=01:00:00\n")
            cmd = f"cd {job} && qsub submit.sh"
            hook = lambda: sh([HOOK], stdin=json.dumps({"tool_name": "Bash", "cwd": d, "tool_input": {"command": cmd}}))
            r = hook()
            self.assertEqual(r.returncode, 2)
            self.assertIn("simwb.py guard", r.stderr)
            guard(exp, "input")                       # 不合格の結果
            r = hook()
            self.assertEqual(r.returncode, 2)
            self.assertIn("不合格", r.stderr)
            for g in ("input",):
                sh([SIMWB, "guard", exp, "--gate", g, "--core-rules", os.path.join(FX, "core_empty.json"),
                    "--type-rules", os.path.join(FX, "core_empty.json")])
            self.assertEqual(hook().returncode, 0)
            # status / runs の更新・submit.sh の run 番号編集は許可
            jp = Path(job, "job.yaml")
            jp.write_text(jp.read_text().replace("status: prepared", "status: ready"))
            Path(job, "submit.sh").write_text(Path(job, "submit.sh").read_text() + "# run 1\n")
            self.assertEqual(hook().returncode, 0)
            # input ファイルや params の変更は stale → 拒否
            Path(job, "POSCAR").write_text("x")
            r = hook()
            self.assertEqual(r.returncode, 2)
            self.assertIn("stale", r.stderr)


class HookChecksArgTest(unittest.TestCase):
    PAYLOAD = json.dumps({"tool_name": "Bash", "cwd": "/", "tool_input": {"command": "ls"}})

    def test_invalid_checks_are_config_errors(self):
        for args in (["--checks", ""], ["--checks="], ["--checks", "submit,"], ["--checks", "bogus"],
                     ["--checks", "submit,bogus"], ["--checks"], ["--checks", ","]):
            r = sh([HOOK, *args], stdin=self.PAYLOAD)
            self.assertEqual(r.returncode, 2, args)  # fail-closed
            self.assertIn("設定エラー", r.stderr, args)

    def test_valid_checks(self):
        for args in ([], ["--checks", "submit"], ["--checks=delete"], ["--checks", "submit,delete"]):
            self.assertEqual(sh([HOOK, *args], stdin=self.PAYLOAD).returncode, 0, args)


class PhysTest(unittest.TestCase):
    def table(self, d, name, text):
        p = os.path.join(d, name)
        Path(p).write_text(text)
        return p

    def test_read_table(self):
        with tempfile.TemporaryDirectory() as d:
            p = self.table(d, "t.dat", "# t x y\n0 1 N/A  # c\n1 2 5\n2 nan 6\nfoo bar baz\n")
            t = simcheck.read_table(p, ["x", "y"])
            self.assertEqual(t["x"][:2], [1.0, 2.0])
            self.assertTrue(t["y"][0] != t["y"][0])   # N/A -> NaN
            self.assertEqual(t.skipped, 1)
            self.assertEqual(simcheck.read_table(self.table(d, "n.csv", "1,2\n3,4\n"), ["1"])["c1"], [2.0, 4.0])
            with self.assertRaises(ValueError):
                simcheck.read_table(p, ["nosuch"])
            with self.assertRaises(ValueError):
                simcheck.read_table(os.path.join(d, "none.csv"))

    def test_parquet_roundtrip_or_hint(self):
        try:
            import duckdb  # noqa: F401
        except ImportError:
            duckdb = None
        try:
            import pyarrow  # noqa: F401
        except ImportError:
            pyarrow = None
        with tempfile.TemporaryDirectory() as d:
            csv = self.table(d, "t.csv", "t,x\n0,1\n1,2\n2,3\n")
            pq = os.path.join(d, "t.parquet")
            if duckdb is None:
                Path(pq).write_bytes(b"PAR1")
                with self.assertRaises(ValueError) as cm:
                    simcheck.read_table(pq)
                self.assertIn("uv add duckdb", str(cm.exception))
                return
            if pyarrow is None:
                with self.assertRaises(ValueError) as cm:
                    simcheck.write_parquet(pq, {"x": [1.0]})
                self.assertIn("uv add pyarrow", str(cm.exception))
                return
            r = subprocess.run([sys.executable, os.path.join(ROOT, "core/scripts/simwb.py"), "parquet", csv],
                               capture_output=True, text=True)
            self.assertEqual(r.returncode, 0, r.stderr)
            t = simcheck.read_table(pq, ["x"])
            self.assertEqual(t["x"], [1.0, 2.0, 3.0])
            self.assertEqual(simcheck.read_parquet(pq, ["t"], where="x >= 2")["t"], [1.0, 2.0])
            with self.assertRaises(ValueError):
                simcheck.read_table(pq, ["nosuch"])

    def test_pure_functions(self):
        c = lambda **k: {n: v for n, v in k.items()}
        self.assertTrue(simcheck.phys_finite(c(a=[1, 2]))[0])
        self.assertFalse(simcheck.phys_finite(c(a=[1, float("inf")]))[0])
        self.assertTrue(simcheck.phys_range(c(a=[0, 1]), 0, 1)[0])
        self.assertFalse(simcheck.phys_range(c(a=[0, 1.001]), 0, 1)[0])
        self.assertTrue(simcheck.phys_range(c(a=[0, 1.001]), 0, 1, tol=0.01)[0])
        self.assertTrue(simcheck.phys_range(c(a=[0, 1.05]), 0, 1, tol=0.1, tol_mode="rel")[0])
        self.assertFalse(simcheck.phys_range(c(a=[0.0]), 0, None, lo_excl=True)[0])
        self.assertFalse(simcheck.phys_nonneg(c(a=[-1e-3]))[0])
        self.assertTrue(simcheck.phys_nonneg(c(a=[-1e-9]), tol=1e-6)[0])
        self.assertFalse(simcheck.phys_nonneg(c(a=[0.0]), strict=True)[0])
        self.assertTrue(simcheck.phys_sum_to(c(a=[.5, .3], b=[.5, .7]), 1, 1e-9)[0])
        self.assertFalse(simcheck.phys_sum_to(c(a=[.5, .3], b=[.5, .6]), 1, 1e-3)[0])
        self.assertTrue(simcheck.phys_balance([[10, 10]], [[9.9, 9.95]], [[0.1, 0.05]], 1e-6, per_row=True)[0])
        self.assertFalse(simcheck.phys_balance([[10, 10]], [[9.0, 9.0]], [], 1e-3, per_row=True)[0])
        ok, ev = simcheck.phys_balance([[1, 1, 1]], [[1, 1, 1]], [], 1e-6, time=[0, 1, 2])
        self.assertTrue(ok, ev)
        self.assertTrue(simcheck.phys_monotone([5, 4, 4, 3], "decreasing")[0])
        self.assertFalse(simcheck.phys_monotone([5, 4, 4.5], "decreasing", 0.01)[0])
        self.assertTrue(simcheck.phys_monotone([5, 4, 4.01], "decreasing", 0.01)[0])
        self.assertTrue(simcheck.phys_monotone([4, 5, 3], "decreasing", 0.0, time=[1, 0, 2])[0])   # 時刻順 5,4,3
        self.assertTrue(simcheck.phys_plausible([1.2], 1, 2)[0])
        self.assertFalse(simcheck.phys_plausible([3.0], 1, 2)[0])

    def test_cli_exit_codes_and_format(self):
        with tempfile.TemporaryDirectory() as d:
            p = self.table(d, "t.csv", "phi\n0.2\n1.2\n")
            cli = os.path.join(ROOT, "core", "scripts", "simcheck.py")
            r = sh([cli, "phys", "range", p, "--columns", "phi", "--min", "0", "--max", "1"])
            self.assertEqual(r.returncode, 1)
            self.assertTrue(r.stdout.startswith("FAIL: "))
            r = sh([cli, "phys", "range", p, "--columns", "phi", "--max", "2"])
            self.assertEqual((r.returncode, r.stdout.startswith("PASS: ")), (0, True))
            r = sh([cli, "phys", "range", p, "--columns", "nosuch"])
            self.assertEqual(r.returncode, 2)
            self.assertTrue(r.stdout.startswith("UNKNOWN: "))

    def test_guard_result_and_emit_guard(self):
        import io
        for ok, code, label in ((True, 0, "PASS"), (False, 1, "FAIL"), (None, 2, "UNKNOWN")):
            buf, old = io.StringIO(), sys.stdout
            sys.stdout = buf
            try:
                rc = simcheck.guard_result(ok, "要約\n根拠")
            finally:
                sys.stdout = old
            self.assertEqual(rc, code)
            self.assertEqual(buf.getvalue(), f"{label}: 要約\n根拠\n")
        V = simcheck.Verdict
        for vs, code, label in (([V("V0", "pass", "a"), V("V1", "n/a", "b")], 0, "PASS"),
                                ([V("V0", "pass", "a"), V("V1", "unknown", "b")], 2, "UNKNOWN"),
                                ([V("V0", "fail", "a"), V("V1", "unknown", "b")], 1, "FAIL")):
            buf = io.StringIO()
            self.assertEqual(simcheck.emit(vs, out=buf, guard=True), code)
            self.assertTrue(buf.getvalue().startswith(label + ": "), buf.getvalue())
            self.assertIn("verification:", buf.getvalue())
        self.assertEqual(simcheck.emit([V("V0", "unknown", "x")], out=io.StringIO()), 0)   # 従来どおり

    def guard_phys(self, d, rules, files, extra_meta="", gate="check"):
        exp = make_exp(d, extra_meta=extra_meta, phase=gate)
        rd = os.path.join(exp, "jobs", "j01-a", "runs", "1")
        for n, t in files.items():
            Path(rd, n).write_text(t)
        rp = os.path.join(d, "rules.json")
        Path(rp).write_text(json.dumps({"rules": rules}))
        r = sh([SIMWB, "guard", exp, "--gate", gate, "--json", "--core-rules", os.path.join(FX, "core_empty.json"), "--type-rules", rp])
        return r, json.loads(r.stdout)

    def rule(self, name, **chk):
        return {"id": f"dft.phys.{name}", "gate": "check", "severity": "error", "summary": name,
                "check": dict({"builtin": f"phys.{name.split('_')[0]}", "file": "{run_dir}/t.csv"}, **chk)}

    def test_builtin_kinds(self):
        rules = [
            self.rule("finite_ok", columns=["a"]),
            self.rule("range_bad", columns=["a"], min=0, max=1),
            self.rule("range_tolkey", columns=["a"], min=0, max=0.5, tol="V1.fmax"),      # thresholds.json の dft キー（0.02）
            self.rule("nonneg_ok", columns=["a"]),
            self.rule("sum_ok", columns=["a", "b"], target=1, tol=1e-9),
            self.rule("monotone_ok", columns=["f"], direction="decreasing", tol=0.0),
            self.rule("balance_ok", **{"in": ["a"], "out": ["b"], "per_row": True, "tol": 1.0}),
            self.rule("range_nofile", columns=["a"], min=0, max=1),
        ]
        rules[-1]["check"]["file"] = "{run_dir}/none*.csv"
        rules[6]["check"]["builtin"] = "phys.balance"
        rules[4]["check"]["builtin"] = "phys.sum_to"
        rules[3]["check"]["builtin"] = "phys.nonneg"
        rules[0]["check"]["builtin"] = "phys.finite"
        with tempfile.TemporaryDirectory() as d:
            r, res = self.guard_phys(d, rules, {"t.csv": "a,b,f\n0.5,0.5,3\n0.4,0.6,2\n0.51,0.49,1\n"})
            st = {x["id"].split(".")[-1]: x["status"] for x in res["results"]}
            self.assertEqual(st["finite_ok"], "pass")
            self.assertEqual(st["range_bad"], "pass")          # 0.4–0.51 は [0,1] 内
            self.assertEqual(st["range_tolkey"], "pass")       # 0.51 <= 0.5 + 0.02
            self.assertEqual(st["nonneg_ok"], "pass")
            self.assertEqual(st["sum_ok"], "pass")
            self.assertEqual(st["monotone_ok"], "pass")
            self.assertEqual(st["balance_ok"], "pass")
            self.assertEqual(st["range_nofile"], "unknown")
            self.assertIn("ファイルなし", by_id(res, "dft.phys.range_nofile")["evidence"])

    def test_builtin_fail_cases_and_unknown_tolkey(self):
        rules = [dict(self.rule("range_x", columns=["a"], min=0, max=0.3), id="dft.phys.r_fail"),
                 dict(self.rule("range_x", columns=["a"], min=0, max=1, tol="V9.nosuch"), id="dft.phys.r_nokey"),
                 dict(self.rule("monotone_x", columns=["f"], direction="decreasing", tol=0.0), id="dft.phys.m_fail"),
                 dict(self.rule("finite_x", columns=["a"]), id="dft.phys.f_fail"),
                 dict(self.rule("range_x", columns=["zzz"], min=0, max=1), id="dft.phys.r_nocol")]
        rules[2]["check"]["builtin"] = "phys.monotone"
        rules[3]["check"]["builtin"] = "phys.finite"
        with tempfile.TemporaryDirectory() as d:
            r, res = self.guard_phys(d, rules, {"t.csv": "a,f\n0.5,1\n0.4,2\nnan,1\n"})
            st = {x["id"].split(".")[-1]: x["status"] for x in res["results"]}
            self.assertEqual(st["r_fail"], "fail")
            self.assertEqual(st["r_nokey"], "unknown")
            self.assertEqual(st["m_fail"], "fail")
            self.assertEqual(st["f_fail"], "fail")
            self.assertEqual(st["r_nocol"], "unknown")

    def test_when_regime_plausible_glob(self):
        rules = [
            {"id": "dft.phys.when_na", "gate": "check", "severity": "error", "summary": "s",
             "check": {"builtin": "phys.range", "file": "{run_dir}/t.csv", "columns": ["a"], "min": 100, "max": 200,
                       "when": {"meta": "system.code", "equals": "lammps"}}},
            {"id": "dft.phys.when_in", "gate": "check", "severity": "error", "summary": "s",
             "check": {"builtin": "phys.range", "file": "{run_dir}/t.csv", "columns": ["a"], "min": 100, "max": 200,
                       "when": {"meta": "system.code", "in": ["vasp", "qe"]}}},
            {"id": "dft.phys.regime", "gate": "check", "severity": "error", "summary": "s",
             "check": {"builtin": "phys.regime", "file": "{run_dir}/t.csv", "columns": ["a"], "regime": "Ma"}},
            {"id": "dft.phys.regime_undef", "gate": "check", "severity": "error", "summary": "s",
             "check": {"builtin": "phys.regime", "file": "{run_dir}/t.csv", "columns": ["a"], "regime": "Re"}},
            {"id": "dft.phys.plaus", "gate": "check", "severity": "error", "summary": "s",
             "check": {"builtin": "phys.plausible", "file": "{run_dir}/q.csv", "qoi": "E"}},
            {"id": "dft.phys.plaus_undef", "gate": "check", "severity": "error", "summary": "s",
             "check": {"builtin": "phys.plausible", "file": "{run_dir}/q.csv", "qoi": "nosuch"}},
            {"id": "dft.phys.glob", "gate": "check", "severity": "error", "summary": "s",
             "check": {"builtin": "phys.range", "file": "{run_dir}/g*.csv", "columns": ["a"], "min": 0, "max": 1}},
            {"id": "dft.phys.meta_bound", "gate": "check", "severity": "error", "summary": "s",
             "check": {"builtin": "phys.range", "file": "{run_dir}/t.csv", "columns": ["a"], "min": 0, "max_meta": "design.fixed.limit"}},
        ]
        meta = "  regime: {Ma: [0, 0.3]}\n"
        with tempfile.TemporaryDirectory() as d:
            exp = make_exp(d, phase="check")
            mp = Path(exp, "metadata.yaml")
            mp.write_text(mp.read_text().replace("  fixed: {}\n", "  fixed: {limit: 0.5}\n  regime: {Ma: [0, 0.3]}\n"))
            rd = os.path.join(exp, "jobs", "j01-a", "runs", "1")
            Path(rd, "t.csv").write_text("a\n0.1\n0.2\n")
            Path(rd, "q.csv").write_text("E\n-3.5\n")
            Path(rd, "g1.csv").write_text("a\n0.5\n")
            Path(rd, "g2.csv").write_text("a\n1.5\n")
            rp = os.path.join(d, "rules.json")
            Path(rp).write_text(json.dumps({"rules": rules}))
            r = sh([SIMWB, "guard", exp, "--gate", "check", "--json", "--core-rules", os.path.join(FX, "core_empty.json"), "--type-rules", rp])
            res = json.loads(r.stdout)
            st = {x["id"].split(".")[-1]: x for x in res["results"]}
            self.assertEqual(st["when_na"]["status"], "pass")
            self.assertIn("不適用", st["when_na"]["evidence"])
            self.assertEqual(st["when_in"]["status"], "fail")          # 適用され範囲外
            self.assertEqual(st["regime"]["status"], "pass")
            self.assertEqual(st["regime_undef"]["status"], "unknown")
            self.assertEqual(st["plaus"]["status"], "pass")
            self.assertEqual(st["plaus_undef"]["status"], "unknown")
            self.assertIn("plausible_range", st["plaus_undef"]["evidence"])
            self.assertEqual(st["glob"]["status"], "fail")             # g2.csv が範囲外
            self.assertIn("g2.csv", st["glob"]["evidence"])
            self.assertEqual(st["meta_bound"]["status"], "pass")

    def test_core_finite_and_qoi_plausible(self):
        with tempfile.TemporaryDirectory() as d:
            exp = make_exp(d, phase="check")
            rd = os.path.join(exp, "jobs", "j01-a", "runs", "1")
            Path(rd, "thermo.csv").write_text("t,T\n0,300\n1,nan\n")
            r = sh([SIMWB, "guard", exp, "--gate", "check", "--json", "--type-rules", os.path.join(FX, "core_empty.json")])
            res = json.loads(r.stdout)
            self.assertEqual(by_id(res, "core.check.finite")["status"], "fail")
            Path(rd, "thermo.csv").write_text("t,T\n0,300\n1,310\n")
            res = json.loads(sh([SIMWB, "guard", exp, "--gate", "check", "--json", "--type-rules", os.path.join(FX, "core_empty.json")]).stdout)
            self.assertEqual(by_id(res, "core.check.finite")["status"], "pass")
            os.makedirs(os.path.join(exp, "analysis"))
            Path(exp, "analysis", "qoi.csv").write_text("E\n-3.5\n")
            res = json.loads(sh([SIMWB, "guard", exp, "--gate", "analyze", "--json", "--type-rules", os.path.join(FX, "core_empty.json")]).stdout)
            self.assertEqual(by_id(res, "core.analyze.qoi_plausible")["status"], "pass")
            Path(exp, "analysis", "qoi.csv").write_text("E\n12\n")
            res = json.loads(sh([SIMWB, "guard", exp, "--gate", "analyze", "--json", "--type-rules", os.path.join(FX, "core_empty.json")]).stdout)
            self.assertEqual(by_id(res, "core.analyze.qoi_plausible")["status"], "fail")
            self.assertEqual(by_id(res, "core.analyze.checks_passed")["status"], "fail")


class LintAndRenderTest(unittest.TestCase):
    def test_lint_rules(self):
        base = {"gate": "input", "severity": "error", "summary": "s"}
        L = lambda rules, th=None: simguard.lint_rules(rules, ("dft.",), "t.json", th)
        self.assertEqual(L([dict(base, id="dft.a.b", check={"manual": "x"})]), [])
        self.assertTrue(L([dict(base, id="md.a.b", check={"manual": "x"})]))                      # 接頭辞
        self.assertTrue(L([dict(base, id="dft.a.b", check={"manual": "x"})] * 2))                  # 重複
        self.assertTrue(L([dict(base, id="dft.a.b", gate="x", check={"manual": "x"})]))
        self.assertTrue(L([dict(base, id="dft.a.b", severity="x", check={"manual": "x"})]))
        self.assertTrue(L([dict(base, id="dft.a.b", scope="x", check={"manual": "x"})]))
        self.assertTrue(L([dict(base, id="dft.a.b", check={"manual": "x", "script": "y"})]))      # 複数
        self.assertTrue(L([dict(base, id="dft.a.b", check={})]))
        self.assertTrue(L([dict(base, id="dft.a.b", check={"builtin": "nosuch"})]))
        self.assertTrue(L([dict(base, id="dft.a.b", scope="exp", check={"script": "x.py", "args": ["{job_dir}"]})]))
        self.assertTrue(L([dict(base, id="dft.a.b", scope="exp", check={"script": "x.py", "args": ["{params.k}"]})]))
        self.assertEqual(L([dict(base, id="dft.a.b", check={"script": "x.py", "args": ["{run_dir}", "{params.k}", "{meta.a.b}"]})]), [])
        ph = lambda **c: [dict(base, id="dft.a.b", check=dict({"builtin": "phys.range", "file": "{run_dir}/x.csv"}, **c))]
        self.assertEqual(L(ph(min=0, max=1, tol="V1.fmax"), {"V1.fmax"}), [])
        self.assertTrue(L(ph(bogus=1)))                                 # 未知の引数
        self.assertTrue(L(ph(min="V1.fmax")))                           # min は数値
        self.assertTrue(L(ph(tol="V9.nosuch"), {"V1.fmax"}))            # 閾値キーが無い
        self.assertTrue(L(ph(min_key="V9.nosuch"), {"V1.fmax"}))
        self.assertTrue(L([dict(base, id="dft.a.b", check={"builtin": "phys.monotone", "file": "x", "direction": "nonincreasing"})]))
        self.assertTrue(L([dict(base, id="dft.a.b", check={"builtin": "phys.sum_to", "file": "x", "value": 1})]))
        self.assertTrue(L([dict(base, id="dft.a.b", check={"builtin": "phys.range"})]))             # file 無し
        self.assertTrue(L([dict(base, id="dft.a.b", check={"builtin": "phys.nosuch", "file": "x"})]))

    def test_core_rules_lint_clean(self):
        rules = json.loads(Path(ROOT, "core", "guardrails.json").read_text())["rules"]
        self.assertEqual(simguard.lint_rules(rules, ("core.",), "core/guardrails.json"), [])
        for r in rules:
            ref = r.get("ref", "").split("#")[0]
            self.assertTrue(os.path.isfile(os.path.join(ROOT, "core", "references", ref)), (r["id"], ref))

    def test_render(self):
        with tempfile.TemporaryDirectory() as d:
            exp = make_exp(d, params="{encut: 400, kmesh: [4, 4, 4]}")
            mp = Path(exp, "metadata.yaml")
            mp.write_text(mp.read_text().replace("  fixed: {}\n", "  fixed: {sigma: 0.05}\n  render: [{template: INCAR.tmpl, output: INCAR}]\n"))
            tmpl = os.path.join(exp, "INCAR.tmpl")
            Path(tmpl).write_text("ENCUT = {{encut}}\nSIGMA = {{ sigma }}\nK = {{kmesh}}\n# {{job_id}}\n")
            job = os.path.join(exp, "jobs", "j01-a")
            out = os.path.join(job, "INCAR")
            r = sh([SIMWB, "render", tmpl, job, "-o", out])
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertEqual(Path(out).read_text(), "ENCUT = 400\nSIGMA = 0.05\nK = 4 4 4\n# j01-a\n")
            Path(d, "bad.tmpl").write_text("{{nosuch}}")
            r = sh([SIMWB, "render", os.path.join(d, "bad.tmpl"), job])
            self.assertEqual(r.returncode, 2)
            self.assertIn("nosuch", r.stderr)


if __name__ == "__main__":
    unittest.main()
