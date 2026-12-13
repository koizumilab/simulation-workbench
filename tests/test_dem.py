import json
import math
import os
import shutil
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from helpers import ROOT, read_text, run_type_script  # noqa: E402

FX = os.path.join(ROOT, "tests", "fixtures", "dem")


def run(script, *args, **kw):
    return run_type_script("dem", script, args, **kw)


class TimestepTest(unittest.TestCase):
    ARGS = ["--E", "1e8", "--nu", "0.25", "--rho", "2500", "--rmin", "1e-3", "--v", "1.0", "--json"]

    def test_values(self):
        # 手計算: Δt_R = π R sqrt(rho/G)/(0.1631 nu+0.8766) = 2.7077e-5, Hertz t_c = 8.22e-5
        r = run("dem_timestep.py", *self.ARGS)
        self.assertEqual(r.returncode, 0, r.stderr)
        o = json.loads(r.stdout)
        self.assertAlmostEqual(o["dt_rayleigh"] / 2.7077e-5, 1, delta=1e-3)
        self.assertAlmostEqual(o["hertz_tc_minmin"] / 8.22e-5, 1, delta=1e-2)
        self.assertAlmostEqual(o["dt_recommended"], min(0.2 * o["dt_rayleigh"], o["hertz_tc_minmin"] / 20))
        self.assertEqual(o["limited_by"], "hertz")  # 8.22e-5/20 < 0.2*2.71e-5

    def test_dt_judgement(self):
        self.assertEqual(run("dem_timestep.py", *self.ARGS, "--dt", "1e-6").returncode, 0)
        self.assertEqual(run("dem_timestep.py", *self.ARGS, "--dt", "2e-5").returncode, 1)

    def test_linear(self):
        # m* = 5.236e-6, kn = 1e4 -> t_c = π sqrt(m*/kn) = 7.19e-5
        o = json.loads(run("dem_timestep.py", "--E", "1e8", "--nu", "0.25", "--rho", "2500",
                           "--rmin", "1e-3", "--kn", "1e4", "--json").stdout)
        self.assertAlmostEqual(o["linear_tc_minmin"] / 7.19e-5, 1, delta=2e-3)


class NumbersTest(unittest.TestCase):
    def test_inertial(self):
        r = run("dem_numbers.py", "inertial", "--rate", "10", "--d", "1e-3", "--rho", "2500", "--p", "1e4")
        self.assertIn("I = 0.005", r.stdout)  # 10*1e-3*sqrt(0.25)=5e-3
        self.assertIn("密な流れ", r.stdout)
        r = run("dem_numbers.py", "inertial", "--velocity", "1e-3", "--height", "0.1",
                "--d", "1e-3", "--rho", "2500", "--p", "1e4")
        self.assertIn("準静的", r.stdout)

    def test_beverloo(self):
        # 0.58*1500*sqrt(9.81)*(0.02-1.4*0.002)^2.5 -> D0-kd=0.0172
        W = 0.58 * 1500 * math.sqrt(9.81) * 0.0172 ** 2.5
        r = run("dem_numbers.py", "beverloo", "--D0", "0.02", "--d", "0.002", "--rho-bulk", "1500")
        self.assertAlmostEqual(float(r.stdout.split("=")[1].split()[0]) / W, 1, delta=1e-4)

    def test_overlap(self):
        self.assertEqual(run("dem_numbers.py", "overlap", "--delta", "1e-5", "--d", "1e-3").returncode, 0)
        self.assertEqual(run("dem_numbers.py", "overlap", "--delta", "2e-5", "--d", "1e-3").returncode, 1)


class SeedsTest(unittest.TestCase):
    def test_csv(self):
        r = run("dem_seeds.py", "--csv", os.path.join(FX, "seeds.csv"), "--col", "angle", "--tol", "3")
        # mean 32, sd 2, SE 2/sqrt(3)=1.1547, CI = 4.303*SE=4.969
        self.assertIn("mean=32", r.stdout)
        self.assertIn("SE=1.155", r.stdout)
        self.assertIn("±4.969", r.stdout)
        self.assertEqual(r.returncode, 0)

    def test_tol_fail_and_compare(self):
        r = run("dem_seeds.py", "--values", "30", "32", "34", "--tol", "1", "--compare", "40", "41", "42")
        self.assertEqual(r.returncode, 1)
        self.assertIn("有意", r.stdout)
        r = run("dem_seeds.py", "--values", "30", "32", "34", "--compare", "31", "33", "35")
        self.assertIn("有意差なし", r.stdout)


class CheckTest(unittest.TestCase):
    def make(self, name, logfile, pbs=None):
        d = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, d)
        shutil.copy(os.path.join(FX, logfile), os.path.join(d, name))
        if pbs:
            shutil.copy(os.path.join(FX, pbs), os.path.join(d, "pbs.log"))
        return d

    def test_ok_liggghts(self):
        d = self.make("log.liggghts", "log.ok")
        r = run("dem_check.py", d)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("V0: {verdict: pass", r.stdout)
        self.assertIn("V1: {verdict: pass", r.stdout)
        self.assertIn("max=0.18", r.stdout)
        self.assertIn("code=liggghts", r.stdout)
        self.assertIn("V1.rayleigh_ratio_max=0.3[default]", r.stdout)

    def test_threshold_override_cli(self):
        d = self.make("log.liggghts", "log.ok")
        r = run("dem_check.py", d, "--threshold", "V1.rayleigh_ratio_max=0.1")
        self.assertEqual(r.returncode, 1)
        self.assertIn("V1: {verdict: fail", r.stdout)
        self.assertIn("[cli]", r.stdout)
        self.assertIn("category: numerical", r.stdout)
        self.assertIn("subcategory: instability", r.stdout)
        self.assertIn("action: fix-input", r.stdout)

    def test_threshold_override_metadata(self):
        exp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, exp)
        run_dir = os.path.join(exp, "jobs", "j01", "runs", "1")
        os.makedirs(run_dir)
        shutil.copy(os.path.join(FX, "log.ok"), os.path.join(run_dir, "log.liggghts"))
        with open(os.path.join(exp, "metadata.yaml"), "w") as f:
            f.write("verification:\n  thresholds:\n    V1.rayleigh_ratio_max: 0.1\n")
        r = run("dem_check.py", run_dir)
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        self.assertIn("[metadata]", r.stdout)

    def test_v0_fail_nan_lost(self):
        d = self.make("log.liggghts", "log.bad")
        r = run("dem_check.py", d)
        self.assertEqual(r.returncode, 1)
        self.assertIn("V0: {verdict: fail", r.stdout)
        self.assertIn("Lost atoms", r.stdout)
        self.assertIn("終了マーカー", r.stdout)
        self.assertIn("subcategory: nan", r.stdout)       # nan が Lost atoms より先に出ている

    def test_no_log_exit2(self):
        with tempfile.TemporaryDirectory() as d:
            self.assertEqual(run("dem_check.py", d).returncode, 2)
        self.assertEqual(run("dem_check.py", "/nonexistent/run").returncode, 2)

    def test_unknown_v1_liggghts(self):
        d = self.make("log.liggghts", "log.ok")
        r = run("dem_check.py", d, "--ts-cols", "x", "y")
        self.assertIn("V1: {verdict: unknown", r.stdout)
        self.assertEqual(r.returncode, 0)

    # ---- LAMMPS
    def test_lammps_ok_dt_ratio(self):
        d = self.make("log.lammps", "log.lammps.ok")
        r = run("dem_check.py", d, "--dt-rayleigh", "1e-4")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("code=lammps", r.stdout)
        self.assertIn("V0: {verdict: pass", r.stdout)
        self.assertIn("V1: {verdict: pass", r.stdout)       # Δt=1e-5 → 0.1
        self.assertIn("Δt/Δt_R max=0.1", r.stdout)
        self.assertIn("Dangerous builds max=0", r.stdout)

    def test_lammps_dt_from_materials(self):
        d = self.make("log.lammps", "log.lammps.ok")
        mat = ["--E", "1e8", "--nu", "0.25", "--rho", "2500", "--rmin", "1e-3"]   # Δt_R=2.7e-5 → 0.37
        r = run("dem_check.py", d, *mat)
        self.assertEqual(r.returncode, 1)
        self.assertIn("V1: {verdict: fail", r.stdout)
        r = run("dem_check.py", d, *mat, "--threshold", "V1.rayleigh_ratio_max=0.5")
        self.assertEqual(r.returncode, 0)

    def test_lammps_v1_unknown_without_dt_rayleigh(self):
        d = self.make("log.lammps", "log.lammps.ok")
        r = run("dem_check.py", d)
        self.assertEqual(r.returncode, 0)
        self.assertIn("V1: {verdict: unknown", r.stdout)

    def test_lammps_lost_atoms(self):
        d = self.make("log.lammps", "log.lammps.lost")
        r = run("dem_check.py", d, "--code", "lammps")
        self.assertEqual(r.returncode, 1)
        self.assertIn("V0: {verdict: fail", r.stdout)
        self.assertIn("category: numerical", r.stdout)
        self.assertIn("subcategory: instability", r.stdout)
        self.assertIn("log.lammps:11:", r.stdout)

    def test_lammps_syntax_error(self):
        d = self.make("log.lammps", "log.lammps.syntax")
        r = run("dem_check.py", d)
        self.assertEqual(r.returncode, 1)
        self.assertIn("category: input", r.stdout)
        self.assertIn("subcategory: syntax", r.stdout)

    def test_lammps_walltime_exceeded(self):
        d = self.make("log.lammps", "log.lammps.walltime", pbs="pbs.walltime")
        r = run("dem_check.py", d, "--exit-status", "271")
        self.assertEqual(r.returncode, 1)
        self.assertIn("category: resource", r.stdout)
        self.assertIn("subcategory: timeout", r.stdout)
        self.assertIn("action: extend", r.stdout)
        self.assertIn("終了マーカー", r.stdout)

    def test_walltime_exit_status_from_job_yaml(self):
        exp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, exp)
        job = os.path.join(exp, "jobs", "j01")
        run_dir = os.path.join(job, "runs", "1")
        os.makedirs(run_dir)
        shutil.copy(os.path.join(FX, "log.lammps.walltime"), os.path.join(run_dir, "log.lammps"))
        shutil.copy(os.path.join(FX, "pbs.walltime"), os.path.join(run_dir, "pbs.log"))
        with open(os.path.join(job, "job.yaml"), "w") as f:
            f.write("runs:\n  - run: 1\n    exit_status: 271\n")
        r = run("dem_check.py", run_dir)
        self.assertIn("subcategory: timeout", r.stdout)

    def test_truncated_without_cause_is_unknown(self):
        d = self.make("log.lammps", "log.lammps.walltime")
        r = run("dem_check.py", d)
        self.assertEqual(r.returncode, 1)
        self.assertIn("category: unknown", r.stdout)

    def test_v5_ke_ratio(self):
        d = self.make("log.lammps", "log.lammps.ok")
        base = ["--dt-rayleigh", "1e-4", "--ke-col", "KinEng"]
        r = run("dem_check.py", d, *base, "--e-ref", "1")          # 3e-5 <= 1e-4
        self.assertIn("V5: {verdict: pass", r.stdout)
        r = run("dem_check.py", d, *base, "--e-ref", "1e-2")       # 3e-3 > 1e-4
        self.assertEqual(r.returncode, 1)
        self.assertIn("V5: {verdict: fail", r.stdout)
        self.assertIn("action: extend", r.stdout)


class GuardTest(unittest.TestCase):
    META = """system:
  code: {name: lammps, version: "29Aug2024"}
  contact_model: hertz-mindlin
  container_size: 0.04
  particles: {shape: sphere, rmin: 0.001, rmax: 0.001, d50: 0.002, density: 2500}
design:
  fixed: {E: 1.0e+8, nu: 0.25, quasistatic: true, e_ref: 1.0, loading_rate: 1.0e-3, confining_pressure: 1.0e+4}
verification:
  required: [V0, V1, V3]
"""

    def exp(self, meta=None, job_yaml="id: j01\nparams: {timestep: 1.0e-5}\nseed: 1\n"):
        d = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, d)
        with open(os.path.join(d, "metadata.yaml"), "w") as f:
            f.write(meta or self.META)
        job = os.path.join(d, "jobs", "j01")
        os.makedirs(os.path.join(job, "runs", "1"))
        with open(os.path.join(job, "job.yaml"), "w") as f:
            f.write(job_yaml)
        return d, job

    def test_dt_ratio(self):
        d, job = self.exp()
        r = run("dem_guard.py", "dt_ratio", job)          # Δt_R=2.7e-5 → 0.369 > 0.3
        self.assertEqual(r.returncode, 1, r.stdout)
        r = run("dem_guard.py", "dt_ratio", job, "--threshold", "V1.rayleigh_ratio_max=0.5")
        self.assertEqual(r.returncode, 0, r.stdout)
        self.assertIn("[cli]", r.stdout)

    def test_dt_ratio_direct_and_unknown(self):
        d, job = self.exp(job_yaml="id: j01\nparams: {timestep_ratio: 0.1}\n")
        self.assertEqual(run("dem_guard.py", "dt_ratio", job).returncode, 0)
        d, job = self.exp(meta="system:\n  code: {name: lammps}\n", job_yaml="id: j01\nparams: {}\n")
        r = run("dem_guard.py", "dt_ratio", job)
        self.assertEqual(r.returncode, 2)
        self.assertIn("unknown", r.stdout)

    def test_contact_pairs(self):
        d, job = self.exp()
        inp = os.path.join(job, "in.test")
        with open(inp, "w") as f:
            f.write("create_box 2 box\npair_style granular\npair_coeff 1 1 hertz/material 1e8 1 0.25\n"
                    "pair_coeff 2 2 hertz/material 1e8 1 0.25\n")
        r = run("dem_guard.py", "contact_pairs", job)
        self.assertEqual(r.returncode, 1, r.stdout)       # (1,2) 未定義
        self.assertIn("(1, 2)", r.stdout)
        with open(inp, "w") as f:
            f.write("create_box 2 box\npair_style granular\npair_coeff * * hertz/material 1e8 1 0.25\n")
        self.assertEqual(run("dem_guard.py", "contact_pairs", job).returncode, 0)
        with open(inp, "w") as f:
            f.write("create_box 2 reg\nfix m3 all property/global coefficientRestitution peratomtypepair 2 0.5 0.5 0.5\n")
        self.assertEqual(run("dem_guard.py", "contact_pairs", job).returncode, 1)   # 2x2 に値 3 個
        os.remove(inp)
        self.assertEqual(run("dem_guard.py", "contact_pairs", job).returncode, 2)

    def test_box_ratio(self):
        d, _ = self.exp()
        self.assertEqual(run("dem_guard.py", "box_ratio", d).returncode, 0)     # 0.04/0.002=20
        r = run("dem_guard.py", "box_ratio", d, "--threshold", "V4.box_to_particle_ratio_min=30")
        self.assertEqual(r.returncode, 1)

    def test_seed_count(self):
        d, _ = self.exp()
        r = run("dem_guard.py", "seed_count", d)            # job 1 本 → 1 < 3
        self.assertEqual(r.returncode, 1, r.stdout)
        self.assertEqual(run("dem_guard.py", "seed_count", d, "--threshold", "V3.n_seeds_min=1").returncode, 0)
        d2, _ = self.exp(meta=self.META.replace("[V0, V1, V3]", "[V0, V1]"))
        self.assertEqual(run("dem_guard.py", "seed_count", d2).returncode, 0)

    def test_inertial(self):
        d, job = self.exp()
        r = run("dem_guard.py", "inertial", job)            # 1e-3*2e-3*sqrt(2500/1e4)=1e-6
        self.assertEqual(r.returncode, 0, r.stdout)
        r = run("dem_guard.py", "inertial", job, "--threshold", "V5.inertial_number_max=1e-8")
        self.assertEqual(r.returncode, 1)
        d, job = self.exp(meta=self.META.replace("quasistatic: true", "quasistatic: false"))
        self.assertIn("対象外", run("dem_guard.py", "inertial", job).stdout)

    def test_dangerous(self):
        d, job = self.exp()
        run_dir = os.path.join(job, "runs", "1")
        shutil.copy(os.path.join(FX, "log.lammps.ok"), os.path.join(run_dir, "log.lammps"))
        self.assertEqual(run("dem_guard.py", "dangerous_builds", run_dir).returncode, 0)
        shutil.copy(os.path.join(FX, "log.lammps.lost"), os.path.join(run_dir, "log.lammps"))
        self.assertEqual(run("dem_guard.py", "dangerous_builds", run_dir).returncode, 2)

    def write_csv(self, job, name, text):
        os.makedirs(os.path.join(job, "analysis"), exist_ok=True)
        with open(os.path.join(job, "analysis", name + ".csv"), "w") as f:
            f.write(text)

    def test_stress_match(self):
        d, job = self.exp()
        self.assertEqual(run("dem_guard.py", "stress_match", job).returncode, 2)      # CSV なし
        self.write_csv(job, "stress_match", "sigma_wall,sigma_lw\n100,102\n200,198\n")
        self.assertEqual(run("dem_guard.py", "stress_match", job).returncode, 0)
        self.write_csv(job, "stress_match", "sigma_wall,sigma_lw\n100,130\n")
        r = run("dem_guard.py", "stress_match", job)
        self.assertEqual(r.returncode, 1, r.stdout)
        r = run("dem_guard.py", "stress_match", job, "--threshold", "V5.stress_match_rel=0.5")
        self.assertEqual(r.returncode, 0)

    def test_energy_balance(self):
        d, job = self.exp()
        self.write_csv(job, "energy_balance", "w_ext,e_kin,e_elastic,d_fric,d_damp\n1,0,0.5,0.2,0.3\n10,0.1,5,2,2.9\n")
        self.assertEqual(run("dem_guard.py", "energy_balance", job).returncode, 0)       # 10 vs 10.0
        self.write_csv(job, "energy_balance", "w_ext,e_kin,e_elastic,d_fric,d_damp\n10,0.1,5,2,1\n")
        self.assertEqual(run("dem_guard.py", "energy_balance", job).returncode, 1)

    def test_unbalanced_force(self):
        d, job = self.exp()
        self.write_csv(job, "unbalanced_force", "step,unbalanced_ratio\n1,0.5\n2,1e-4\n")
        self.assertEqual(run("dem_guard.py", "unbalanced_force", job).returncode, 0)
        self.write_csv(job, "unbalanced_force", "step,unbalanced_ratio\n1,0.5\n2,0.1\n")
        self.assertEqual(run("dem_guard.py", "unbalanced_force", job).returncode, 1)

    def test_csv_exports_for_builtin_rules(self):
        d = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, d)
        shutil.copy(os.path.join(FX, "log.lammps.ok"), os.path.join(d, "log.lammps"))
        out = os.path.join(d, "thermo.csv")
        r = run("dem_check.py", d, "--dt-rayleigh", "1e-4", "--ke-col", "KinEng", "--e-ref", "1", "--export-csv", out)
        self.assertEqual(r.returncode, 0, r.stderr)
        rows = read_text(out).splitlines()
        self.assertEqual(rows[0].split(",")[-1], "ke_ratio")
        self.assertAlmostEqual(float(rows[-1].split(",")[-1]), 3e-5)
        pk = os.path.join(d, "packing.csv")
        run("dem_packing.py", os.path.join(FX, "dump.packing"), "--frame", "0", "--csv", pk)
        hdr, vals = read_text(pk).splitlines()
        self.assertIn("phi", hdr.split(","))
        self.assertAlmostEqual(float(vals.split(",")[hdr.split(",").index("phi")]), math.pi / 6, places=4)
        ic = os.path.join(d, "inertial.csv")
        run("dem_numbers.py", "inertial", "--rate", "10", "--d", "1e-3", "--rho", "2500", "--p", "1e4", "--csv", ic)
        self.assertAlmostEqual(float(read_text(ic).splitlines()[1].split(",")[1]), 5e-3)
        qc = os.path.join(d, "qoi.csv")
        run("dem_triaxial.py", os.path.join(FX, "triaxial.csv"), "--eps", "eps_a", "--s1", "sigma_1", "--s3", "sigma_3",
            "--epsv", "eps_v", "--smooth", "1", "--out-csv", qc)
        self.assertIn("peak_friction_angle", read_text(qc).splitlines()[0])

    def test_guardrails_json_consistent(self):
        with open(os.path.join(ROOT, "types", "dem", "guardrails.json")) as f:
            g = json.load(f)
        with open(os.path.join(ROOT, "types", "dem", "thresholds.json")) as f:
            th = json.load(f)
        ids = [x["id"] for x in g["rules"]]
        self.assertEqual(len(ids), len(set(ids)))
        for x in g["rules"]:
            self.assertIn(x["gate"], ("design", "input", "check", "analyze"))
            self.assertIn(x["severity"], ("error", "warn"))
            kinds = [k for k in ("script", "manual", "builtin") if k in x["check"]]
            self.assertEqual(len(kinds), 1, x["id"])
            if "builtin" in x["check"]:
                self.assertTrue(x["check"]["builtin"].startswith("phys."))
                self.assertTrue(x["check"]["file"].startswith(("{run_dir}/", "{job_dir}/")))
                self.assertTrue(x["check"]["columns"])
                if "tol" in x["check"]:
                    self.assertIn(x["check"]["tol"], th)
            if "script" in x["check"]:
                self.assertTrue(os.path.isfile(os.path.join(ROOT, "types", "dem", "scripts", x["check"]["script"])))
        self.assertTrue(all(k.split(".")[0].startswith("V") for k in th))
        self.assertTrue(any("builtin" in x["check"] for x in g["rules"]))


class SchemaTest(unittest.TestCase):
    def test_schema_validates_samples(self):
        import sys
        sys.path.insert(0, os.path.join(ROOT, "core", "scripts"))
        import simcheck as sc
        schema = sc.load_schema(os.path.join(ROOT, "types", "dem", "schema.json"))
        ok = {"code": {"name": "lammps", "version": "unknown"}, "contact_model": "hertz-mindlin", "particles": {"shape": "sphere", "rmin": 1e-3}}
        self.assertEqual(sc.validate_schema(ok, schema["system"]), [])
        bad = dict(ok, code={"name": "foo"})
        self.assertTrue(sc.validate_schema(bad, schema["system"]))
        self.assertTrue(sc.validate_schema({"timestep_ratio": 2}, schema["params"]))
        self.assertEqual(sc.validate_schema({"timestep_ratio": 0.2, "seed": 3, "e": 0.5}, schema["params"]), [])


class PackingTest(unittest.TestCase):
    def test_cubic(self):
        r = run("dem_packing.py", os.path.join(FX, "dump.packing"), "--frame", "0")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn(f"φ={math.pi / 6:.4f}", r.stdout)  # 8 球 / 体積 8
        self.assertIn("Z=3.000", r.stdout)
        self.assertIn("contacts=12", r.stdout)
        self.assertIn("max=0%", r.stdout)

    def test_overlap_frame(self):
        r = run("dem_packing.py", os.path.join(FX, "dump.packing"))
        self.assertIn("mean=1%", r.stdout)  # δ=0.01, d_min=1

    def test_rattler(self):
        r = run("dem_packing.py", os.path.join(FX, "dump.packing"), "--frame", "0", "--rattler-min", "4")
        self.assertIn("Z_mech=0.000", r.stdout)  # 全粒子 3 接触 < 4 → 反復除去で全滅


class TriaxialTest(unittest.TestCase):
    def test_values(self):
        r = run("dem_triaxial.py", os.path.join(FX, "triaxial.csv"), "--eps", "eps_a", "--s1", "sigma_1",
                "--s3", "sigma_3", "--epsv", "eps_v", "--smooth", "1")
        self.assertEqual(r.returncode, 0, r.stderr)
        v = {l.split(" = ")[0]: float(l.split(" = ")[1]) for l in r.stdout.splitlines()}
        self.assertAlmostEqual(v["q_peak"], 180)
        self.assertAlmostEqual(v["phi_peak_deg"], math.degrees(math.asin(180 / 380)), places=4)
        self.assertAlmostEqual(v["phi_res_deg"], math.degrees(math.asin(160 / 360)), places=4)
        self.assertAlmostEqual(v["E50"], 1e4)  # q=100 >= 90 at eps=0.01
        self.assertAlmostEqual(v["dev_dea_min"], -0.3, places=6)


if __name__ == "__main__":
    unittest.main()
