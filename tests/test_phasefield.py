import json
import math
import os
import sys
import shutil
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from helpers import ROOT, run_type_script  # noqa: E402

FIX = os.path.join(ROOT, "tests", "fixtures", "phasefield")
TPL = os.path.join(ROOT, "types", "phasefield", "templates")
TYPE = os.path.join(ROOT, "types", "phasefield")


def run(script, *args):
    return run_type_script("phasefield", script, args)


class ParamsTest(unittest.TestCase):
    def params(self, *args):
        r = run("pf_params.py", "--json", *args)
        self.assertEqual(r.returncode, 0, r.stderr)
        return json.loads(r.stdout)

    def test_dw01_tanh(self):
        # σ=√(2κm)/6 = √(36)/6 = 1, a=√(2m/κ)=2 -> W_tanh = 2/a = 1
        p = self.params("--sigma", "1", "--width", "1", "--width-def", "tanh")
        self.assertAlmostEqual(p["kappa"], 3.0)
        self.assertAlmostEqual(p["m"], 6.0)
        self.assertAlmostEqual(p["barrier"], 6 / 16)
        self.assertAlmostEqual(p["widths"]["10-90"], 2 * math.log(3))  # W·ln9
        self.assertAlmostEqual(p["widths"]["slope"], 2.0)

    def test_roundtrip_and_widths(self):
        for model in ("dw01", "dwpm"):
            for wdef in ("tanh", "10-90", "1-99", "slope"):
                p = self.params("--model", model, "--sigma", "0.7", "--width", "1.3", "--width-def", wdef)
                self.assertAlmostEqual(p["widths"][wdef], 1.3)
                q = self.params("--model", model, "--kappa", str(p["kappa"]), "--m", str(p["m"]))
                self.assertAlmostEqual(q["sigma"], 0.7)

    def test_dwpm_analytic(self):
        # f=m/4(1-φ²)², φ=tanh(x/W): m=3σ/(2W), κ=3σW/4
        p = self.params("--model", "dwpm", "--sigma", "1", "--width", "1", "--width-def", "tanh")
        self.assertAlmostEqual(p["m"], 1.5)
        self.assertAlmostEqual(p["kappa"], 0.75)
        self.assertAlmostEqual(p["barrier"], 1.5 / 4)

    def test_dt_and_spinodal(self):
        p = self.params("--sigma", "1", "--width", "1", "--width-def", "tanh", "--dx", "0.25", "--dim", "2",
                        "--L", "1", "--M", "1", "--D", "2", "--c0", "0.5")
        lap = 4 * 2 / 0.25 ** 2
        self.assertAlmostEqual(p["dt_limits"]["AC_explicit"], 2 / (3 * lap + 12))
        self.assertAlmostEqual(p["dt_limits"]["CH_explicit"], 2 / (3 * lap ** 2 + 12 * lap))
        self.assertAlmostEqual(p["dt_limits"]["diffusion_explicit"], 0.25 ** 2 / (2 * 2 * 2))
        self.assertAlmostEqual(p["interface_mobility"], 3.0)
        s = p["spinodal"]  # f''(0.5) = m(2-6+3) = -m = -6, k_m²=6/6=1, ω_max=M f''²/(4κ)=3
        self.assertAlmostEqual(s["fpp_c0"], -6.0)
        self.assertAlmostEqual(s["k_max"], 1.0)
        self.assertAlmostEqual(s["omega_max"], 3.0)
        self.assertAlmostEqual(s["lambda_max"], 2 * math.pi)

    def test_outside_spinodal(self):
        p = self.params("--kappa", "1", "--m", "1", "--M", "1", "--c0", "0.1")
        self.assertFalse(p["spinodal"]["unstable"])

    def test_bad_args(self):
        self.assertNotEqual(run("pf_params.py", "--sigma", "1").returncode, 0)


class CheckTest(unittest.TestCase):
    def test_ok(self):
        r = run("pf_check.py", os.path.join(FIX, "run_ok"), "--t-end", "5")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        for lv in ("V0", "V1", "V5"):
            self.assertRegex(r.stdout, rf"{lv}: \{{verdict: pass")
        self.assertTrue(r.stdout.startswith("verification:"))

    def test_bad(self):
        r = run("pf_check.py", os.path.join(FIX, "run_bad"), "--t-end", "5")
        self.assertEqual(r.returncode, 1)
        for lv in ("V0", "V1", "V5"):
            self.assertRegex(r.stdout, rf"{lv}: \{{verdict: fail")
        self.assertIn("DIVERGED_FNORM_NAN", r.stdout)
        self.assertIn("終了マーカーなし", r.stdout)
        self.assertIn("failure:", r.stdout)
        self.assertRegex(r.stdout, r"category: numerical")  # nan が最上流の数値層
        self.assertRegex(r.stdout, r"subcategory: nan")

    def test_t_end_not_reached(self):
        r = run("pf_check.py", os.path.join(FIX, "run_ok"), "--t-end", "10")
        self.assertEqual(r.returncode, 1)
        self.assertRegex(r.stdout, r"V0: \{verdict: fail")

    def test_no_energy_and_missing_cols(self):
        r = run("pf_check.py", os.path.join(FIX, "run_bad"), "--no-energy", "--mass-col", "nope")
        self.assertIn("# V5: 組成列 'nope' なし", r.stdout)
        self.assertRegex(r.stdout, r"V5: \{verdict: unknown")

    def test_empty_dir(self):
        with tempfile.TemporaryDirectory() as d:
            r = run("pf_check.py", d)
            self.assertEqual(r.returncode, 0)
            self.assertRegex(r.stdout, r"V0: \{verdict: unknown")
            self.assertRegex(r.stdout, r"V1: \{verdict: unknown")
            self.assertRegex(r.stdout, r"V5: \{verdict: unknown")
            self.assertIn("ログが見つからない", r.stdout)

    def test_threshold_override(self):
        # run_bad の V5 は fail。許容を緩めても V0/V1 の fail は残るが、F 増加の閾値が evidence に出る
        r = run("pf_check.py", os.path.join(FIX, "run_ok"), "--t-end", "5", "--threshold", "V5.mass_rel=1e-30")
        self.assertIn("V5.mass_rel=1e-30 relative[cli]", r.stdout)

    def test_pbs_resource_layer(self):
        with tempfile.TemporaryDirectory() as d:
            shutil.copy(os.path.join(FIX, "run_ok", "log.out"), d)
            Path(d, "pbs.log").write_text("PBS: job killed: walltime 3612 exceeded limit 3600\n")
            r = run("pf_check.py", d, "--t-end", "10")
            self.assertEqual(r.returncode, 1)
            self.assertRegex(r.stdout, r"category: resource")
            self.assertRegex(r.stdout, r"subcategory: timeout")

    def test_missing_run_dir(self):
        self.assertEqual(run("pf_check.py", os.path.join(FIX, "nonexistent")).returncode, 2)


class MicressTest(unittest.TestCase):
    PAT = os.path.join(FIX, "micress_patterns.json")

    def test_default_patterns_unverified(self):
        # 既定の MICRESS パターンでは終了マーカー・ステップ行が未設定 → V0/V1 は unknown（pass/fail に倒さない）
        r = run("pf_check.py", os.path.join(FIX, "micress_ok"))
        self.assertEqual(r.returncode, 0, r.stdout)
        self.assertRegex(r.stdout, r"V0: \{verdict: unknown")
        self.assertRegex(r.stdout, r"V1: \{verdict: unknown")
        self.assertIn("code=micress", r.stdout)

    def test_external_patterns_ok(self):
        r = run("pf_check.py", os.path.join(FIX, "micress_ok"), "--patterns", self.PAT, "--t-end", "5")
        self.assertEqual(r.returncode, 0, r.stdout)
        self.assertRegex(r.stdout, r"V0: \{verdict: pass")
        self.assertRegex(r.stdout, r"V1: \{verdict: pass")

    def test_external_patterns_bad(self):
        r = run("pf_check.py", os.path.join(FIX, "micress_bad"), "--patterns", self.PAT)
        self.assertEqual(r.returncode, 1, r.stdout)
        self.assertRegex(r.stdout, r"V0: \{verdict: fail")
        self.assertRegex(r.stdout, r"category: input")  # 合成 TQ 失敗規則
        self.assertRegex(r.stdout, r"V1: \{verdict: fail")  # 縮小多発・dt 張り付き

    def test_threshold_changes_v1(self):
        r = run("pf_check.py", os.path.join(FIX, "micress_bad"), "--patterns", self.PAT,
                "--threshold", "V1.cutback_frac_max=2", "--threshold", "V1.dt_collapse_ratio=1e-30")
        self.assertRegex(r.stdout, r"V1: \{verdict: pass")

    def test_bad_patterns_file(self):
        self.assertEqual(run("pf_check.py", os.path.join(FIX, "micress_ok"), "--patterns", "/nonexistent.json").returncode, 2)


class ScheilTest(unittest.TestCase):
    TM, K, ML, C0 = 933.0, 0.2, -5.0, 4.0  # TL = 913

    def table(self, d, f):
        p = os.path.join(d, "tab.csv")
        with open(p, "w") as fh:
            fh.write("T fs\n" if False else "T,fs\n")
            for T in (930, 920, 913, 910, 900, 890):
                fh.write(f"{T},{f(T)}\n")
        return p

    def scheil(self, T):
        tl = self.TM + self.ML * self.C0
        return 0.0 if T >= tl else 1 - ((self.TM - T) / (self.TM - tl)) ** (1 / (self.K - 1))

    def lever(self, T):
        tl = self.TM + self.ML * self.C0
        return 0.0 if T >= tl else (tl - T) / ((1 - self.K) * (self.TM - T))

    def args(self, d, p, *extra):
        return ("--csv", p, "--T-col", "T", "--fs-col", "fs", "--tm", self.TM, "--k", self.K, "--ml", self.ML, "--c0", self.C0, *extra)

    def test_analytic_values(self):
        # T=900: (Tm-T)/(Tm-TL)=33/20=1.65, fs=1-1.65^(-1.25)
        self.assertAlmostEqual(self.scheil(900), 1 - 1.65 ** (1 / (0.2 - 1)))
        with tempfile.TemporaryDirectory() as d:
            r = run("pf_scheil.py", d, "--tm", self.TM, "--k", self.K, "--ml", self.ML, "--c0", self.C0, "--curve", "2")
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertIn("TL=913", r.stdout)
            lo = 913 - 0.5 * 20
            self.assertIn(f"fs_scheil={self.scheil(lo):.5f}", r.stdout)
            self.assertIn(f"fs_lever={self.lever(lo):.5f}", r.stdout)

    def test_scheil_pass_and_rmse(self):
        with tempfile.TemporaryDirectory() as d:
            p = self.table(d, self.scheil)
            r = run("pf_scheil.py", d, *self.args(d, p))
            self.assertEqual(r.returncode, 0, r.stdout)
            r = run("pf_scheil.py", d, *self.args(d, p, "--ref", "scheil"))
            self.assertEqual(r.returncode, 0, r.stdout)
            self.assertIn("RMS(scheil)=0", r.stdout)

    def test_mid_value_in_band(self):
        with tempfile.TemporaryDirectory() as d:
            p = self.table(d, lambda T: 0.5 * (self.scheil(T) + self.lever(T)))
            self.assertEqual(run("pf_scheil.py", d, *self.args(d, p)).returncode, 0)

    def test_outside_band_fails(self):
        with tempfile.TemporaryDirectory() as d:
            p = self.table(d, lambda T: min(1.0, self.lever(T) + 0.2) if T < 913 else 0.0)
            r = run("pf_scheil.py", d, *self.args(d, p))
            self.assertEqual(r.returncode, 1, r.stdout)
            self.assertRegex(r.stdout, r"category: physical")
            # 帯の許容を広げると通る
            r = run("pf_scheil.py", d, *self.args(d, p, "--threshold", "V5.scheil_band_tol=0.5"))
            self.assertEqual(r.returncode, 0, r.stdout)

    def test_fl_col_and_export(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "t.txt")
            with open(p, "w") as fh:
                fh.write("# MICRESS-like whitespace table\nT fl\n")
                for T in (910, 900, 890):
                    fh.write(f"{T} {1 - self.scheil(T)}\n")
            out = os.path.join(d, "o.csv")
            r = run("pf_scheil.py", d, "--csv", p, "--T-col", "0", "--fl-col", "fl", "--tm", self.TM, "--k", self.K,
                    "--ml", self.ML, "--c0", self.C0, "--export-csv", out)
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            self.assertTrue(Path(out).read_text().startswith("T,fs"))

    def test_eutectic_cap(self):
        r = run("pf_scheil.py", FIX, "--tm", self.TM, "--k", self.K, "--ml", self.ML, "--c0", self.C0, "--te", "900")
        self.assertEqual(r.returncode, 0)
        self.assertIn(f"fs_Scheil(Te)={self.scheil(900):.4f}", r.stdout)

    def test_bad_input(self):
        self.assertEqual(run("pf_scheil.py", "/nonexistent", "--tm", "1", "--k", "0.2", "--ml", "-1", "--c0", "1").returncode, 2)
        self.assertEqual(run("pf_scheil.py", FIX, "--tm", "1", "--k", "1", "--ml", "-1", "--c0", "1").returncode, 2)
        self.assertEqual(run("pf_scheil.py", FIX, "--tm", "1", "--k", "0.2").returncode, 2)  # 引数不足


class FitTest(unittest.TestCase):
    def test_profile(self):
        r = run("pf_fit.py", "profile", os.path.join(FIX, "profile.csv"), "--kappa", "3", "--m", "6",
                "--sigma", "1", "--dx", "0.1")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("W(tanh)=1 ", r.stdout)
        self.assertIn("x0=0.25", r.stdout)
        self.assertIn("W/dx=10", r.stdout)
        rel = float(r.stdout.split("相対差=")[1].split()[0])
        self.assertLess(abs(rel), 0.005)  # 有限差分・打切りの誤差

    def test_coarsen(self):
        r = run("pf_fit.py", "coarsen", os.path.join(FIX, "coarsen.csv"), "--n", "3")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("n=3 固定: R^n = K t + R0^n  K=2 ", r.stdout)
        self.assertIn("R0^n=1(", r.stdout)

    def test_coarsen_area_shrink(self):
        # 2D 円の収縮: R² = R0² - 2 L κ t -> K = -2·1·3 = -6
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "a.csv")
            with open(p, "w") as f:
                f.write("time,area_eta\n")
                for t in range(0, 11):
                    f.write(f"{t + 1},{math.pi * (100 - 6.0 * (t + 1)):.10f}\n")
            r = run("pf_fit.py", "coarsen", p, "--area-col", "area_eta", "--n", "2", "--windows", "1")
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertIn("K=-6 ", r.stdout)


class TemplateTest(unittest.TestCase):
    def test_templates_balanced(self):
        for name in ("moose_allen_cahn.i", "moose_cahn_hilliard.i"):
            text = Path(TPL, name).read_text()
            body = "\n".join(l.split("#")[0] for l in text.splitlines())
            self.assertEqual(body.count("["), body.count("]"), name)
            for k in ("total_F", "[Postprocessors]", "[Executioner]", "checkpoint"):
                self.assertIn(k, text, name)
        self.assertIn("total_c", Path(TPL, "moose_cahn_hilliard.i").read_text())

    def test_micress_checklist(self):
        t = Path(TPL, "micress", "dri_checklist.md").read_text()
        for k in ("熱力学データ連携", "核生成", "温度場", "restart"):
            self.assertIn(k, t)


class ConfigTest(unittest.TestCase):
    def load(self, n):
        return json.loads(Path(TYPE, n).read_text())

    def test_type_and_schema(self):
        self.assertTrue(self.load("type.json")["codes"].startswith("MICRESS"))
        sch = self.load("schema.json")
        self.assertIn("micress", sch["system"]["properties"]["code"]["properties"]["name"]["enum"])
        self.assertTrue(sch["qoi_names"])

    def test_thresholds_shape(self):
        for k, v in self.load("thresholds.json").items():
            if k.startswith("_"):
                continue
            self.assertRegex(k, r"^V[0-7]\.[a-z0-9_]+$")
            self.assertIn("value", v)
            self.assertTrue(v.get("source"), k)

    def test_guardrails_reference_existing(self):
        th = self.load("thresholds.json")
        g = self.load("guardrails.json")["rules"]
        self.assertEqual(len({r["id"] for r in g}), len(g))
        for r in g:
            self.assertIn(r["gate"], ("design", "input", "check", "analyze"))
            self.assertIn(r["severity"], ("error", "warn"))
            c = r["check"]
            if "script" in c:
                self.assertTrue(Path(TYPE, "scripts", c["script"]).is_file())
            elif "builtin" in c:
                self.assertRegex(c["builtin"], r"^phys\.(finite|range|nonneg|sum_to|balance|monotone|regime|plausible)$")
                self.assertTrue(c["file"] and c["columns"])
                for k in ("tol", "min", "max"):
                    if isinstance(c.get(k), str):
                        self.assertIn(c[k], th, c[k])
            else:
                self.assertTrue(c["manual"])
        self.assertIn("pf_guard.py", {r["check"].get("script") for r in g})
        for key in ("V2.interface_cells_min", "V1.dt_margin_max", "V5.mass_rel", "V4.thermal_grid_ratio_max"):
            self.assertIn(key, th)


class GuardTest(unittest.TestCase):
    META = """id: exp_x
design:
  depends_on: [exp_thermal]
system:
  free_energy: {coupling: linearized, thermodynamic_database: shared/db.tdb, database_hash: abc, linearization_range: {t_min: 800, t_max: 950}}
  temperature_field: {mode: external_file, t_start: 940, t_end: 850, file: shared/T.dat, file_hash: %s, thermal_grid_dx: 50, interp_space: linear, interp_time: linear}
"""

    def make(self, d, meta, params="  dx: 5\n  interface_width_cells: 4\n"):
        exp = os.path.join(d, "exp_x")
        job = os.path.join(exp, "jobs", "j01")
        os.makedirs(os.path.join(job, "runs", "1"))
        Path(exp, "metadata.yaml").write_text(meta)
        Path(job, "job.yaml").write_text("id: j01\nparams:\n" + params)
        return exp, job

    def g(self, sub, d, *extra):
        return run("pf_guard.py", sub, d, *extra)

    def test_job_rules(self):
        with tempfile.TemporaryDirectory() as d:
            exp, job = self.make(d, self.META % ("0" * 64))
            self.assertEqual(self.g("cells", job).returncode, 0)
            self.assertEqual(self.g("cells", job, "--threshold", "V2.interface_cells_min=6").returncode, 1)
            self.assertEqual(self.g("dt-margin", job).returncode, 2)  # 未記録 = unknown
            self.assertEqual(self.g("thermal-ratio", job).returncode, 0)  # 50/5 = 10 <= 10
            self.assertEqual(self.g("thermal-ratio", job, "--threshold", "V4.thermal_grid_ratio_max=5").returncode, 1)
            self.assertEqual(self.g("domain", job).returncode, 2)

    def test_exp_rules(self):
        with tempfile.TemporaryDirectory() as d:
            exp, job = self.make(d, self.META % ("0" * 64))
            for sub in ("thermo-recorded", "linearization", "thermal-record", "thermal-upstream", "frozen"):
                self.assertEqual(self.g(sub, exp).returncode, 0, sub + self.g(sub, exp).stdout)
            # 温度範囲が線形化範囲外
            Path(exp, "metadata.yaml").write_text((self.META % ("0" * 64)).replace("t_end: 850", "t_end: 700"))
            self.assertEqual(self.g("linearization", exp).returncode, 1)

    def test_upstream_hash_and_missing(self):
        with tempfile.TemporaryDirectory() as d:
            exp, job = self.make(d, self.META % "notahash")
            self.assertEqual(self.g("thermal-upstream", exp).returncode, 1)
            os.makedirs(os.path.join(exp, "shared"))
            Path(exp, "shared", "T.dat").write_bytes(b"abc")
            import hashlib
            good = hashlib.sha256(b"abc").hexdigest()
            Path(exp, "metadata.yaml").write_text(self.META % good)
            self.assertEqual(self.g("thermal-upstream", exp).returncode, 0)
            Path(exp, "metadata.yaml").write_text(self.META % ("1" * 64))
            self.assertEqual(self.g("thermal-upstream", exp).returncode, 1)
            Path(exp, "metadata.yaml").write_text((self.META % good).replace("depends_on: [exp_thermal]", "depends_on: []"))
            self.assertEqual(self.g("thermal-upstream", exp).returncode, 1)

    def test_frozen_requires_basis(self):
        with tempfile.TemporaryDirectory() as d:
            meta = "system:\n  temperature_field: {mode: gradient, thermal_source: flow3d_exp1}\n"
            exp, job = self.make(d, meta)
            self.assertEqual(self.g("frozen", exp).returncode, 1)
            Path(exp, "metadata.yaml").write_text(meta.replace("}", ", frozen_basis: G-R const within 1 cell}"))
            self.assertEqual(self.g("frozen", exp).returncode, 0)

    def test_run_rules(self):
        self.assertEqual(self.g("energy", os.path.join(FIX, "run_ok")).returncode, 0)
        self.assertEqual(self.g("mass", os.path.join(FIX, "run_ok")).returncode, 0)
        self.assertEqual(self.g("mass", os.path.join(FIX, "run_ok"), "--mass-col", "nope").returncode, 2)
        with tempfile.TemporaryDirectory() as d:
            Path(d, "x.csv").write_text("time,total_F,total_c\n0,1,0.5\n1,1.1,0.5\n")
            self.assertEqual(self.g("energy", d).returncode, 1)
            Path(d, "x.csv").write_text("time,total_F,total_c\n0,1,0.5\n1,0.9,0.6\n")
            self.assertEqual(self.g("mass", d).returncode, 1)

    def test_bad_dir(self):
        self.assertEqual(self.g("cells", "/nonexistent").returncode, 2)

    def test_dt_diffusion(self):
        with tempfile.TemporaryDirectory() as d:
            exp, job = self.make(d, "id: x\n", "  dt_scheme: explicit\n  dt: 0.01\n  dx: 0.1\n  dimension: 2\n  diffusion_max: 1\n")
            # 0.5·0.01/(2·2·1) = 1.25e-3 < 0.01 -> fail
            self.assertEqual(self.g("dt-diffusion", job).returncode, 1)
            self.assertEqual(self.g("dt-diffusion", job, "--threshold", "V1.dt_safety_factor=10").returncode, 0)
            exp, job = self.make(d + "/b", "id: x\n", "  dt_scheme: auto\n  dt: 1\n  dx: 0.1\n  dimension: 2\n  diffusion_max: 1\n")
            self.assertEqual(self.g("dt-diffusion", job).returncode, 2)  # auto は dt_max を要求
            exp, job = self.make(d + "/c", "id: x\n", "  dt_scheme: implicit\n")
            self.assertEqual(self.g("dt-diffusion", job).returncode, 0)

    def test_anisotropy(self):
        with tempfile.TemporaryDirectory() as d:
            def run_(eps, n):
                exp, job = self.make(os.path.join(d, f"{eps}{n}"), "id: x\n", f"  anisotropy_strength: {eps}\n  anisotropy_symmetry: {n}\n")
                return self.g("anisotropy", job).returncode
            self.assertEqual(run_(0.05, 4), 0)   # < 1/15 = 0.0667
            self.assertEqual(run_(0.07, 4), 1)
            self.assertEqual(run_(0.02, 6), 0)   # 6 回の限界 1/35 = 0.0286
            self.assertEqual(run_(0.03, 6), 1)

    def test_nucleus_radius(self):
        with tempfile.TemporaryDirectory() as d:
            # 3D: r* = 2σ/ΔG = 2·0.2/4e6.. 無次元に r*=2·1/10=0.2
            mk = lambda r0, sub: self.make(os.path.join(d, sub), "id: x\n", f"  nucleus_radius: {r0}\n  interface_energy: 1\n  driving_force: 10\n  dimension: 3\n")[1]
            self.assertEqual(self.g("nucleus-radius", mk(0.3, "a")).returncode, 0)
            self.assertEqual(self.g("nucleus-radius", mk(0.1, "b")).returncode, 1)

    def test_domain_diffusion(self):
        with tempfile.TemporaryDirectory() as d:
            mk = lambda w, sub: self.make(os.path.join(d, sub), "id: x\n", f"  domain_width: {w}\n  diffusion_liquid: 1\n  growth_velocity_estimate: 1\n")[1]
            self.assertEqual(self.g("domain-diffusion", mk(4, "a")).returncode, 0)  # 4 >= 3·1
            self.assertEqual(self.g("domain-diffusion", mk(2, "b")).returncode, 1)

    def test_solidus(self):
        with tempfile.TemporaryDirectory() as d:
            meta = "system:\n  free_energy: {solidus: 850}\n  temperature_field: {mode: cooling_rate, t_start: 940}\n"
            exp, job = self.make(d, meta, "  cooling_rate: 10\n  end_time: 5\n")
            self.assertEqual(self.g("solidus", job).returncode, 1)  # 940-50=890 > 850
            Path(job, "job.yaml").write_text("id: j01\nparams:\n  cooling_rate: 10\n  end_time: 10\n")
            self.assertEqual(self.g("solidus", job).returncode, 0)  # 840 <= 850

    TDB = """$ test
 ELEMENT AL FCC_A1 26.98 4577.3 28.322 !
 ELEMENT CU FCC_A1 63.54 5004.1 33.15 !
 ELEMENT VA VACUUM 0 0 0 !
 PHASE LIQUID % 1 1 !
 PHASE FCC_A1 % 2 1 1 !
 PHASE AL2CU % 2 2 1 !
 CONSTITUENT AL2CU :AL:CU: !
 CONSTITUENT FCC_A1 :AL,CU:VA: !
 FUNCTION GHSER 298.15 -7976 + 137*T; 700 Y -11276 + 223*T; 933 N !
 FUNCTION GB 200 -10 + T; 1000 N !
 PARAMETER TC(FCC_A1,CU:VA;0) 298.15 +1; 6000 N !
"""
    MET = """system:
  model:
    components: [Al, Cu, C]
    phases: [LIQUID, FCC_A1, AL2CU]
    partition_coefficients: {Cu: 0.02, Al: 0.5}
    interactions:
      - {pair: LIQUID-FCC_A1, sigma: 0.1, mobility: 1}
      - {pair: LIQUID-AL2CU, sigma: 0.1, mobility: null}
  free_energy: {thermodynamic_database: shared/db.tdb}
  temperature_field: {mode: gradient, t_start: 900, t_end: 400}
"""

    def tdb_exp(self, d, meta=None):
        exp, job = self.make(d, meta or self.MET)
        os.makedirs(os.path.join(exp, "shared"))
        Path(exp, "shared", "db.tdb").write_text(self.TDB)
        return exp

    def test_tdb_coverage_and_range(self):
        with tempfile.TemporaryDirectory() as d:
            exp = self.tdb_exp(d)
            r = self.g("tdb-coverage", exp)
            self.assertEqual(r.returncode, 1, r.stdout)  # C が TDB にない
            self.assertIn("'C'", r.stdout)
            Path(exp, "metadata.yaml").write_text(self.MET.replace("[Al, Cu, C]", "[Al, Cu]"))
            self.assertEqual(self.g("tdb-coverage", exp).returncode, 0)
            # FUNCTION 範囲: GHSER [298.15, 933], GB [200, 1000] -> 共通 [298.15, 933]。400..900 は内側
            self.assertEqual(self.g("tdb-range", exp).returncode, 0)
            Path(exp, "metadata.yaml").write_text(self.MET.replace("t_end: 400", "t_end: 250").replace("[Al, Cu, C]", "[Al, Cu]"))
            self.assertEqual(self.g("tdb-range", exp).returncode, 1)

    def test_dri_patterns_swappable(self):
        with tempfile.TemporaryDirectory() as d:
            exp = self.tdb_exp(d, "system:\n  free_energy: {thermodynamic_database: shared/db.tdb}\n")
            self.assertEqual(self.g("tdb-coverage", exp).returncode, 2)  # 情報なし = unknown
            Path(d, "x.dri").write_text("SYNTH-ELEM Al Cu\nSYNTH-PHASE LIQUID FCC_A1\n")
            Path(d, "pat.json").write_text(json.dumps({"elements": "^SYNTH-ELEM (.*)$", "phases": "^SYNTH-PHASE (.*)$"}))
            r = self.g("tdb-coverage", exp, "--dri", os.path.join(d, "x.dri"), "--dri-patterns", os.path.join(d, "pat.json"))
            self.assertEqual(r.returncode, 0, r.stdout)

    def test_interaction_coverage(self):
        with tempfile.TemporaryDirectory() as d:
            exp = self.tdb_exp(d)
            r = self.g("interaction-coverage", exp)
            self.assertEqual(r.returncode, 1, r.stdout)
            self.assertIn("AL2CU-LIQUID", r.stdout.upper().replace("LIQUID-AL2CU", "AL2CU-LIQUID"))
            self.assertIn("AL2CU-FCC_A1", r.stdout.upper().replace("FCC_A1-AL2CU", "AL2CU-FCC_A1"))

    def test_elements(self):
        with tempfile.TemporaryDirectory() as d:
            exp = self.tdb_exp(d)
            r = self.g("elements", exp)
            self.assertEqual(r.returncode, 1, r.stdout)
            for k in ("C']", "k < ", "AL2CU", "磁性"):
                self.assertIn(k, r.stdout)
            ok = self.MET.replace("    components:", "    interstitial_treatment: dt を D_C で制約。準平衡は不要と判断\n    trapping_note: Cu の k が小さい。W/Δx で確認\n"
                                  "    line_compound_treatment: AL2CU は化学量論相として固定組成\n    magnetic_note: 線形化は Tc を避けた範囲\n    components:")
            Path(exp, "metadata.yaml").write_text(ok)
            self.assertEqual(self.g("elements", exp).returncode, 0)

    def test_scheil_guard(self):
        with tempfile.TemporaryDirectory() as d:
            tm, k, ml, c0 = 933.0, 0.2, -5.0, 4.0
            exp, job = self.make(d, f"system:\n  free_energy: {{lin_tm: {tm}, lin_k: {k}, lin_ml: {ml}, c0: {c0}}}\n")
            run_dir = os.path.join(job, "runs", "1")
            tl = tm + ml * c0
            with open(os.path.join(run_dir, "tab.csv"), "w") as f:
                f.write("T,fs\n")
                for T in (910, 900, 890):
                    f.write(f"{T},{1 - ((tm - T) / (tm - tl)) ** (1 / (k - 1))}\n")
            self.assertEqual(self.g("scheil", run_dir).returncode, 0)
            with open(os.path.join(run_dir, "tab.csv"), "w") as f:
                f.write("T,fs\n910,0.9\n900,0.95\n")
            self.assertEqual(self.g("scheil", run_dir).returncode, 1)
            Path(exp, "metadata.yaml").write_text("id: x\n")
            self.assertEqual(self.g("scheil", run_dir).returncode, 2)


if __name__ == "__main__":
    unittest.main()
