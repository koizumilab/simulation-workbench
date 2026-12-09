import json
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from helpers import ROOT, run_type_script  # noqa: E402

FX = os.path.join(ROOT, "tests", "fixtures", "fem")


def run(script, *args):
    return run_type_script("fem", script, args)


def write(d, name, text):
    with open(os.path.join(d, name), "w") as f:
        f.write(text)


class FemCheckTest(unittest.TestCase):
    def test_abaqus_ok(self):
        with tempfile.TemporaryDirectory() as d:
            csv = os.path.join(d, "inc.csv")
            r = run("fem_check.py", os.path.join(FX, "abaqus_ok"), "--inc-csv", csv, "--exit-status", "0")
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            self.assertIn("V0: {verdict: pass", r.stdout)
            self.assertIn("V1: {verdict: pass", r.stdout)
            self.assertIn("カットバック 1 回", r.stdout)
            self.assertIn("最大反復 9", r.stdout)
            self.assertEqual(len(open(csv).read().splitlines()), 6)

    def test_abaqus_fail(self):
        r = run("fem_check.py", os.path.join(FX, "abaqus_fail"))
        self.assertEqual(r.returncode, 1)
        self.assertIn("V0: {verdict: fail", r.stdout)
        self.assertIn("V1: {verdict: fail", r.stdout)
        self.assertIn("numerical singularity", r.stdout)
        self.assertIn("failure:", r.stdout)
        self.assertIn("category: input", r.stdout)       # 特異（要確認）が打切りより根本原因
        self.assertIn("subcategory: parameter", r.stdout)

    def test_moose(self):
        r = run("fem_check.py", os.path.join(FX, "moose"))
        self.assertEqual(r.returncode, 0, r.stdout)
        self.assertIn("2 solve", r.stdout)
        r = run("fem_check.py", os.path.join(FX, "moose_bad"))
        self.assertEqual(r.returncode, 1)
        self.assertIn("DIVERGED_LINE_SEARCH", r.stdout)
        self.assertIn("category: numerical", r.stdout)
        self.assertIn("subcategory: nonconvergence", r.stdout)
        self.assertIn("action: fix-input", r.stdout)
        self.assertIn("run.log:", r.stdout)               # evidence にファイル:行

    def test_exit_status_fail(self):
        r = run("fem_check.py", os.path.join(FX, "moose"), "--exit-status", "271")
        self.assertEqual(r.returncode, 1)
        self.assertIn("V0: {verdict: fail", r.stdout)
        self.assertIn("V1: {verdict: unknown", r.stdout)
        self.assertIn("category: scheduler", r.stdout)
        self.assertIn("subcategory: terminated", r.stdout)

    def test_pbs_layers(self):
        cases = [("PBS: job killed: walltime 3612 exceeded limit 3600", "271", "resource", "timeout", "extend"),
                 ("PBS: job killed: mem 9000kb exceeded limit 8000kb", "137", "resource", "memory", "fix-resources"),
                 ("Unable to checkout license", "1", "resource", "license", "rerun")]
        for line, es, cat, sub, act in cases:
            with tempfile.TemporaryDirectory() as d:
                write(d, "run.log", "Time Step 1, time = 0.5, dt = 0.5\n 0 Nonlinear |R| = 1.0e+02\n")
                write(d, "pbs.log", line + "\n")
                r = run("fem_check.py", d, "--exit-status", es)
                self.assertEqual(r.returncode, 1, r.stdout)
                self.assertIn(f"category: {cat}", r.stdout)
                self.assertIn(f"subcategory: {sub}", r.stdout)
                self.assertIn(f"action: {act}", r.stdout)
                self.assertIn("pbs.log:1:", r.stdout)

    def test_license_in_app_log(self):
        # Exit_status!=0 のとき、アプリのログ中の license 失敗も resource/license にする
        with tempfile.TemporaryDirectory() as d:
            write(d, "run.log", "Nonlinear |R|\nFlexLM: Unable to checkout feature\n")
            r = run("fem_check.py", d, "--exit-status", "1")
            self.assertEqual(r.returncode, 1, r.stdout)
            self.assertIn("subcategory: license", r.stdout)

    def test_abaqus_distortion_and_nan(self):
        with tempfile.TemporaryDirectory() as d:
            write(d, "m.sta", "\n THE ANALYSIS HAS NOT BEEN COMPLETED\n")
            write(d, "m.msg", " ***ERROR: EXCESSIVE DISTORTION AT A TOTAL OF 3 INTEGRATION POINTS\n")
            r = run("fem_check.py", d)
            self.assertEqual(r.returncode, 1)
            self.assertIn("category: numerical", r.stdout)
            self.assertIn("subcategory: instability", r.stdout)
        with tempfile.TemporaryDirectory() as d:
            write(d, "run.log", " 0 Nonlinear |R| = 1.0e+00\n Nonlinear solve did not converge due to DIVERGED_FNORM_NAN\n"
                                " Solve Did NOT Converge!\n")
            r = run("fem_check.py", d)
            self.assertIn("subcategory: nan", r.stdout)

    def test_failure_absent_on_pass(self):
        r = run("fem_check.py", os.path.join(FX, "moose"), "--exit-status", "0")
        self.assertEqual(r.returncode, 0)
        self.assertNotIn("failure:", r.stdout)

    def test_threshold_override_cutback(self):
        base = os.path.join(FX, "abaqus_ok")
        r = run("fem_check.py", base)
        self.assertIn("V1.cutback_ratio_warn=0.1[default]", r.stdout)
        r = run("fem_check.py", base, "--threshold", "V1.cutback_ratio_warn=0.9")
        self.assertNotIn("カットバック率", r.stdout)
        r = run("fem_check.py", base, "--threshold", "V1.cutback_ratio_warn=0.01")
        self.assertIn("V1.cutback_ratio_warn=0.01[cli]", r.stdout)
        self.assertIn("カットバック率", r.stdout)

    def test_v1_unknown_exit0(self):
        # CalculiX は V1 を自動判定しない → verdict: unknown、fail がないので exit 0
        with tempfile.TemporaryDirectory() as d:
            with open(os.path.join(d, "ccx.log"), "w") as f:
                f.write("CalculiX Version 2.21\n Job finished\n")
            r = run("fem_check.py", d)
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            self.assertIn("V0: {verdict: pass", r.stdout)
            self.assertIn("V1: {verdict: unknown", r.stdout)
            self.assertNotIn("null", r.stdout)

    def test_missing_run_dir(self):
        self.assertEqual(run("fem_check.py", os.path.join(FX, "nonexistent")).returncode, 2)

    def test_unknown(self):
        with tempfile.TemporaryDirectory() as d:
            self.assertEqual(run("fem_check.py", d).returncode, 2)


class FemBalanceTest(unittest.TestCase):
    def test_energy(self):
        r = run("fem_balance.py", "energy", os.path.join(FX, "energy_ok.csv"), "--quasi-static")
        self.assertEqual(r.returncode, 0, r.stdout)
        r = run("fem_balance.py", "energy", os.path.join(FX, "energy_bad.csv"), "--quasi-static")
        self.assertEqual(r.returncode, 1)
        self.assertIn("ALLAE/ALLIE", r.stdout)
        self.assertIn("category: physical", r.stdout)
        self.assertIn("subcategory: conservation", r.stdout)
        self.assertIn("V5.allae_allie_max=0.05[default]", r.stdout)

    def test_energy_threshold_override(self):
        bad = os.path.join(FX, "energy_bad.csv")
        r = run("fem_balance.py", "energy", bad, "--threshold", "V5.allae_allie_max=0.5",
                "--threshold", "V5.etotal_drift_rel=1", "--threshold", "V5.allke_allie_max=1")
        self.assertEqual(r.returncode, 0, r.stdout)
        self.assertIn("[cli]", r.stdout)

    def test_energy_no_allae_unknown(self):
        with tempfile.TemporaryDirectory() as d:
            write(d, "e.csv", "Time,ALLIE,ALLKE,ALLWK\n0,0,0,0\n1,10,0.1,10.1\n")
            r = run("fem_balance.py", "energy", os.path.join(d, "e.csv"))
            self.assertEqual(r.returncode, 2)
            self.assertIn("V5: {verdict: unknown", r.stdout)

    def test_bad_input(self):
        self.assertEqual(run("fem_balance.py", "energy", os.path.join(FX, "nope.csv")).returncode, 2)
        self.assertEqual(run("fem_balance.py", "reaction", "--reactions", "1", "--applied", "0").returncode, 2)

    def test_reaction(self):
        self.assertEqual(run("fem_balance.py", "reaction", "--reactions", "-600", "-400.2", "--applied", "1000").returncode, 0)
        r = run("fem_balance.py", "reaction", "--reactions", "-900", "--applied", "1000")
        self.assertEqual(r.returncode, 1)
        self.assertIn("subcategory: conservation", r.stdout)
        r = run("fem_balance.py", "reaction", "--reactions", "-900", "--applied", "1000",
                "--threshold", "V5.reaction_balance_rel=0.2")
        self.assertEqual(r.returncode, 0)


class FemMeshTest(unittest.TestCase):
    def test_h_and_gci_cmd(self):
        r = run("fem_mesh_h.py", "--vol", "100", "--dim", "2", "--n", "400", "1600", "6400",
                "--phi", "3.21", "3.12", "3.09", "--order", "2", "--qoi", "stress")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("--h 0.125 0.25 0.5 --p-theory 2", r.stdout)
        self.assertIn("simwb.py gci --phi 3.09 3.12 3.21", r.stdout)

    def test_inp_count(self):
        r = run("fem_mesh_h.py", "--vol", "3", "--dim", "1", "--inp", os.path.join(FX, "mesh.inp"))
        self.assertIn("3", r.stdout.splitlines()[1])


class FemOrderTest(unittest.TestCase):
    def test_order(self):
        a = ["order", "--h", "0.4", "0.2", "0.1", "--expect", "2"]
        self.assertEqual(run("fem_order.py", *a, "--err", "1.6e-2", "4e-3", "1e-3").returncode, 0)
        r = run("fem_order.py", *a, "--err", "1.6e-2", "8e-3", "4e-3")
        self.assertEqual(r.returncode, 1)
        self.assertIn("category: physical", r.stdout)
        self.assertIn("subcategory: nonphysical", r.stdout)
        self.assertEqual(run("fem_order.py", *a, "--err", "1.6e-2", "8e-3", "4e-3",
                             "--threshold", "V6.mms_order_tol=1.5").returncode, 0)
        self.assertEqual(run("fem_order.py", "order", "--h", "0.4", "0.2", "--err", "1", "2", "--expect", "2").returncode, 2)

    def test_patch(self):
        self.assertEqual(run("fem_order.py", "patch", "--err", "1e-12").returncode, 0)
        self.assertEqual(run("fem_order.py", "patch", "--err", "1e-3").returncode, 1)
        self.assertEqual(run("fem_order.py", "patch", "--err", "1e-3", "--threshold", "V6.patch_test_tol=1e-2").returncode, 0)


class FemSchemaThresholdTest(unittest.TestCase):
    def test_files_valid(self):
        sys.path.insert(0, os.path.join(ROOT, "core", "scripts"))
        import simcheck as sc
        d = os.path.join(ROOT, "types", "fem")
        th = json.load(open(os.path.join(d, "thresholds.json")))
        for k, e in th.items():
            self.assertRegex(k, r"^V[0-7]\.[a-z0-9_]+$")
            self.assertTrue(e["source"])
        sch = sc.load_schema(os.path.join(d, "schema.json"))
        system = {"geometry": {"units": "mm-N-s-MPa"}, "materials": [{"name": "steel", "model": "linear_elastic"}],
                  "analysis": {"type": "static", "solver": "implicit", "nonlinear_geometry": False},
                  "code": {"name": "Abaqus", "version": "2024"}}
        self.assertEqual(sc.validate_schema(system, sch["system"]), [])
        system["analysis"]["solver"] = "magic"
        self.assertTrue(sc.validate_schema(system, sch["system"]))
        self.assertEqual(sc.validate_schema({"h": 0.5, "element_order": 2, "mass_scaling": 1e-6}, sch["params"]), [])


class FemExtractTest(unittest.TestCase):
    def test_stiffness_peak(self):
        r = run("fem_extract.py", os.path.join(FX, "lc.csv"), "--x", "disp", "--y", "force",
                "--stiffness", "0.6", "--peak", "--col", "force", "--stat", "last")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("stiffness: 100", r.stdout)
        self.assertIn("force_peak: 35", r.stdout)
        self.assertIn("disp_at_peak: 0.4", r.stdout)


def have_yaml():
    try:
        import yaml  # noqa: F401
        return True
    except ImportError:
        return False


def make_exp(root, meta, params=None):
    """exp_dir/metadata.yaml と jobs/j1/job.yaml を作り (exp_dir, job_dir) を返す。"""
    import textwrap
    job = os.path.join(root, "jobs", "j1")
    os.makedirs(job)
    write(root, "metadata.yaml", textwrap.dedent(meta))
    write(job, "job.yaml", "id: j1\nparams: " + json.dumps(params or {}) + "\nruns: []\n")
    return root, job


META = """
kind: comparison
system:
  geometry: {units: "%s"}
  materials:
    - {name: steel, model: linear_elastic, params: {density: %s}, source: "%s"}
design:
  depends_on: [%s]
  fixed: {h_converged: 0.5}
"""


class GuardrailsTest(unittest.TestCase):
    def test_definitions(self):
        d = os.path.join(ROOT, "types", "fem")
        rules = json.load(open(os.path.join(d, "guardrails.json")))["rules"]
        ids = [r["id"] for r in rules]
        self.assertEqual(len(ids), len(set(ids)))
        th = json.load(open(os.path.join(d, "thresholds.json")))
        for r in rules:
            self.assertRegex(r["id"], r"^fem\.[a-z_]+\.[a-z_0-9]+$")
            self.assertIn(r["gate"], ("design", "input", "check", "analyze"))
            self.assertIn(r["severity"], ("error", "warn"))
            self.assertIn(r.get("scope", "job"), ("exp", "job"))
            self.assertTrue(r["summary"] and r["ref"])
            c = r["check"]
            self.assertIn(set(c) - {"min", "max", "tol"}, ({"script", "args"}, {"manual"}, {"builtin", "file", "columns"}))
            if "builtin" in c:
                self.assertIn(c["builtin"], ["phys." + k for k in "finite range nonneg sum_to balance monotone regime plausible".split()])
                self.assertTrue(c["columns"] and c["file"].startswith("{"))
                if "tol" in c:
                    self.assertIn(c["tol"], th)
            if "script" in c:
                self.assertTrue(os.path.isfile(os.path.join(d, "scripts", c["script"])), c)
                for a in c["args"]:
                    for ph in __import__("re").findall(r"\{(\w+)\}", a):
                        self.assertIn(ph, ("exp_dir", "job_dir", "run_dir", "workspace"))
            elif "manual" in c:
                self.assertTrue(c["manual"])
            for k in __import__("re").findall(r"V\d\.[a-z_0-9]+", r["summary"]):
                self.assertIn(k, th)

    def test_patch_csv(self):
        with tempfile.TemporaryDirectory() as d:
            write(d, "patch.csv", "ERR\n1e-12\n3e-13\n")
            self.assertEqual(run("fem_order.py", "patch", "--csv", os.path.join(d, "patch.csv")).returncode, 0)
            write(d, "patch.csv", "ERR\n1e-3\n")
            self.assertEqual(run("fem_order.py", "patch", "--csv", os.path.join(d, "patch.csv")).returncode, 1)
            self.assertEqual(run("fem_order.py", "patch", "--csv", os.path.join(d, "x.csv")).returncode, 2)
            self.assertEqual(run("fem_order.py", "patch").returncode, 2)

    def test_balance_scripts_via_rules(self):
        with tempfile.TemporaryDirectory() as d:
            write(d, "energy.csv", open(os.path.join(FX, "energy_bad.csv")).read())
            write(d, "reaction.csv", "RF,APPLIED\n-500,500\n-999.5,1000\n")
            self.assertEqual(run("fem_balance.py", "energy", os.path.join(d, "energy.csv"), "--run-dir", d).returncode, 1)
            self.assertEqual(run("fem_balance.py", "reaction", "--csv", os.path.join(d, "reaction.csv"), "--run-dir", d).returncode, 0)
            write(d, "reaction.csv", "RF,APPLIED\n-900,1000\n")
            self.assertEqual(run("fem_balance.py", "reaction", "--csv", os.path.join(d, "reaction.csv")).returncode, 1)
            self.assertEqual(run("fem_balance.py", "reaction", "--csv", os.path.join(d, "none.csv")).returncode, 2)

    def test_locking_no_yaml_needed(self):
        with tempfile.TemporaryDirectory() as d:
            _, job = make_exp(d, META % ("mm-N-s-MPa", "7.85e-9", "x", "e0"), {"element_type": "C3D8", "element_order": 1})
            r = run("fem_guard.py", "locking", job)
            self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
            self.assertIn("C3D8", r.stdout)

    @unittest.skipUnless(have_yaml(), "PyYAML が必要")
    def test_guard_scripts(self):
        with tempfile.TemporaryDirectory() as d:
            exp, job = make_exp(d, META % ("mm-N-s-MPa", "7.85e-9", "JIS G 3101", "e0"), {"h": 0.5, "element_type": "C3D20R"})
            self.assertEqual(run("fem_guard.py", "locking", job).returncode, 0)
            self.assertEqual(run("fem_guard.py", "units", exp).returncode, 0)
            self.assertEqual(run("fem_guard.py", "sources", exp).returncode, 0)
            self.assertEqual(run("fem_guard.py", "depends-h", job).returncode, 0)
        with tempfile.TemporaryDirectory() as d:
            exp, job = make_exp(d, META % ("mm-N-s-MPa", "7850", "", ""), {"h": 1.0, "element_order": 1, "integration": "full"})
            r = run("fem_guard.py", "units", exp)
            self.assertEqual(r.returncode, 1, r.stdout)
            self.assertIn("V0.density_tonne_mm3_max=", r.stdout)
            self.assertEqual(run("fem_guard.py", "units", exp, "--threshold", "V0.density_tonne_mm3_max=1e5").returncode, 0)
            self.assertEqual(run("fem_guard.py", "sources", exp).returncode, 1)
            self.assertEqual(run("fem_guard.py", "locking", job).returncode, 1)
            r = run("fem_guard.py", "depends-h", job)           # depends_on が空
            self.assertEqual(r.returncode, 1)
        with tempfile.TemporaryDirectory() as d:
            exp, job = make_exp(d, META % ("mm-N-s-MPa", "7.85e-9", "x", "e0"), {"h": 1.0})
            self.assertEqual(run("fem_guard.py", "depends-h", job).returncode, 1)   # 粗い
        with tempfile.TemporaryDirectory() as d:
            exp, job = make_exp(d, META % ("", "7.85e-9", "x", "e0"), {})
            self.assertEqual(run("fem_guard.py", "units", exp).returncode, 2)        # 単位系未記録
            self.assertEqual(run("fem_guard.py", "depends-h", job).returncode, 2)    # h なし
        self.assertEqual(run("fem_guard.py", "units", os.path.join(FX, "none")).returncode, 2)


if __name__ == "__main__":
    unittest.main()
