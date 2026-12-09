import csv
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from helpers import ROOT, run_type_script  # noqa: E402

FIX = os.path.join(ROOT, "tests", "fixtures", "dft")


def run(script, *args):
    return run_type_script("dft", script, args)


def check(name, *extra):
    """dft_check.py を実行し (rc, {レベル: (verdict, evidence)}, stdout) を返す。"""
    r = run("dft_check.py", os.path.join(FIX, name), *extra)
    v = {}
    for ln in r.stdout.splitlines():
        s = ln.strip()
        if s[:2] in ("V0", "V1") and "verdict:" in s:
            v[s[:2]] = (s.split("verdict: ")[1].split(",")[0], s)
    return r.returncode, v, r.stdout


def failure_of(out):
    f = {}
    if "failure:" in out:
        for ln in out.split("failure:")[1].splitlines()[1:]:
            k, _, val = ln.strip().partition(": ")
            f[k] = val.strip('"')
    return f


class DftCheckTest(unittest.TestCase):
    def test_vasp_relax_ok(self):
        rc, v, out = check("vasp_relax_ok", "--fmax", "0.02")
        self.assertEqual(rc, 0)
        self.assertEqual((v["V0"][0], v["V1"][0]), ("pass", "pass"))
        self.assertNotIn("failure:", out)
        self.assertIn("V1.fmax=0.02 eV/Å[cli]", out)

    def test_vasp_default_threshold_applied(self):
        rc, v, out = check("vasp_relax_ok")
        self.assertEqual(rc, 0)
        self.assertIn("V1.fmax=0.02 eV/Å[default]", out)

    def test_threshold_override(self):
        rc, v, out = check("vasp_relax_ok", "--threshold", "V1.fmax=0.001")
        self.assertEqual(rc, 1)
        self.assertEqual(v["V1"][0], "fail")
        f = failure_of(out)
        self.assertEqual((f["category"], f["subcategory"], f["action"]), ("numerical", "nonconvergence", "fix-input"))
        self.assertIn("V1.fmax=0.001 eV/Å[cli]", out)
        # --fmax は別名
        self.assertEqual(check("vasp_relax_ok", "--fmax", "0.001")[0], 1)

    def test_threshold_from_metadata(self):
        with tempfile.TemporaryDirectory() as d:
            run_dir = os.path.join(d, "exp", "jobs", "j01", "runs", "1")
            shutil.copytree(os.path.join(FIX, "vasp_relax_ok"), run_dir)
            Path(d, "exp", "metadata.yaml").write_text("id: x\nverification:\n  thresholds:\n    V1.fmax: 0.001\n")
            r = run("dft_check.py", run_dir)
            self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
            self.assertIn("V1.fmax=0.001 eV/Å[metadata]", r.stdout)

    def test_vasp_ionic_not_converged(self):
        rc, v, out = check("vasp_relax_nsw")
        self.assertEqual(v["V0"][0], "pass")
        self.assertEqual(v["V1"][0], "fail")
        self.assertIn("reached required accuracy", v["V1"][1])
        self.assertEqual(failure_of(out)["category"], "numerical")

    def test_vasp_scf_unconverged_and_mag_lost(self):
        rc, v, out = check("vasp_scf_fail")
        self.assertEqual(v["V1"][0], "fail")
        self.assertIn("EDIFF 未達", v["V1"][1])
        self.assertIn("磁気モーメント消失", v["V1"][1])
        self.assertEqual(failure_of(out)["subcategory"], "nonconvergence")

    def test_vasp_crash(self):
        rc, v, out = check("vasp_crash")
        self.assertEqual(rc, 1)
        self.assertEqual(v["V0"][0], "fail")
        self.assertIn("ZBRENT", v["V0"][1])
        f = failure_of(out)
        self.assertEqual((f["category"], f["subcategory"], f["action"]), ("numerical", "nonconvergence", "fix-input"))
        self.assertIn("OUTCAR:", f["evidence"])

    def test_qe(self):
        self.assertEqual(check("qe_relax_ok")[0], 0)
        rc, v, out = check("qe_relax_maxsteps")
        self.assertEqual((v["V0"][0], v["V1"][0]), ("pass", "fail"))
        self.assertEqual(failure_of(out)["category"], "numerical")
        rc, v, out = check("qe_scf_fail")
        self.assertEqual((v["V0"][0], v["V1"][0]), ("fail", "fail"))
        f = failure_of(out)
        self.assertEqual((f["category"], f["subcategory"]), ("numerical", "nonconvergence"))
        self.assertIn("pw.out:", f["evidence"])
        self.assertEqual(check("qe_scf_ok")[0], 0)

    def test_pbs_walltime_fixture(self):
        rc, v, out = check("vasp_walltime")
        self.assertEqual(rc, 1)
        self.assertEqual(v["V0"][0], "fail")
        f = failure_of(out)
        self.assertEqual((f["category"], f["subcategory"], f["action"]), ("resource", "timeout", "extend"))
        self.assertIn("pbs.log:1", f["evidence"])

    def test_pbs_layer_precedes_app_log(self):
        # exit_status=-1 は scheduler/launch。OUTCAR 内の ZBRENT より上流の層が優先される
        with tempfile.TemporaryDirectory() as d:
            job = os.path.join(d, "exp", "jobs", "j01")
            run_dir = os.path.join(job, "runs", "1")
            shutil.copytree(os.path.join(FIX, "vasp_crash"), run_dir)
            Path(job, "job.yaml").write_text("id: j01\nstatus: failed\nruns:\n  - run: 1\n    exit_status: -1\n")
            r = run("dft_check.py", run_dir)
            self.assertEqual(r.returncode, 1)
            f = failure_of(r.stdout)
            self.assertEqual((f["category"], f["subcategory"], f["action"]), ("scheduler", "launch", "rerun"))

    def test_pbs_memory_qe(self):
        with tempfile.TemporaryDirectory() as d:
            job = os.path.join(d, "exp", "jobs", "j01")
            run_dir = os.path.join(job, "runs", "1")
            shutil.copytree(os.path.join(FIX, "qe_scf_ok"), run_dir)
            os.remove(os.path.join(run_dir, "pw.out"))
            Path(run_dir, "pbs.log").write_text("=>> PBS: job killed: mem 9000000kb exceeded limit 8000000kb\n")
            Path(job, "job.yaml").write_text("id: j01\nstatus: failed\nruns:\n  - run: 1\n    exit_status: 265\n")
            r = run("dft_check.py", run_dir)
            self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
            f = failure_of(r.stdout)
            self.assertEqual((f["category"], f["subcategory"], f["action"]), ("resource", "memory", "fix-resources"))

    def test_yaml_output_shape(self):
        r = run("dft_check.py", os.path.join(FIX, "vasp_relax_ok"))
        lines = r.stdout.splitlines()
        self.assertEqual(lines[0], "verification:")
        self.assertTrue(lines[1].startswith("  V0: {verdict: pass, evidence: \""))

    def test_bad_dir(self):
        self.assertEqual(run("dft_check.py", os.path.join(FIX, "nonexistent")).returncode, 2)

    def test_no_code_detected(self):
        with tempfile.TemporaryDirectory() as d:
            self.assertEqual(run("dft_check.py", d).returncode, 2)


class DftExtractTest(unittest.TestCase):
    def test_vasp(self):
        q = json.loads(run("dft_extract.py", os.path.join(FIX, "vasp_relax_ok")).stdout)
        self.assertEqual(q["natoms"], 2)
        self.assertAlmostEqual(q["energy_free_eV"], -10.251, places=6)
        self.assertAlmostEqual(q["energy_sigma0_eV"], -10.2505, places=6)
        self.assertAlmostEqual(q["max_force_eV_A"], 0.005, places=6)
        self.assertAlmostEqual(q["net_force_eV_A"], 0.0, places=6)
        self.assertEqual(q["stress_kbar"][:3], [-0.5, -0.5, -0.5])
        self.assertEqual(q["ionic_steps"], 3)
        self.assertAlmostEqual(q["magmom_total"], 2.0)

    def test_qe_units(self):
        q = json.loads(run("dft_extract.py", os.path.join(FIX, "qe_relax_ok")).stdout)
        self.assertAlmostEqual(q["energy_eV"], -55.25 * 13.605693123, places=4)
        self.assertAlmostEqual(q["max_force_eV_A"], 0.0004 * 25.711, places=3)
        self.assertAlmostEqual(q["pressure_kbar"], -1.5)
        self.assertAlmostEqual(q["volume_A3"], 270 * 0.148185, places=2)


class DftConvTest(unittest.TestCase):
    def test_csv(self):
        dirs = [os.path.join(FIX, "conv", "encut%d" % n) for n in (600, 300, 500, 400)]
        r = run("dft_conv.py", "--x", "ENCUT", *dirs)
        self.assertEqual(r.returncode, 0, r.stderr)
        rows = list(csv.DictReader(io.StringIO(r.stdout)))
        self.assertEqual([float(x["x"]) for x in rows], [300, 400, 500, 600])
        self.assertAlmostEqual(float(rows[0]["dE_vs_finest_meV_per_atom"]), -10.0, places=3)
        self.assertEqual(float(rows[-1]["dE_vs_finest_meV_per_atom"]), 0)
        self.assertTrue(all(x["V0"] == "pass" and x["V1"] == "pass" for x in rows))

    def test_kmesh_and_simwb_conv(self):
        d = os.path.join(FIX, "conv", "encut300")
        r = run("dft_conv.py", "--x", "kmesh", d)
        self.assertEqual(float(list(csv.DictReader(io.StringIO(r.stdout)))[0]["x"]), 64)
        dirs = [os.path.join(FIX, "conv", "encut%d" % n) for n in (300, 400, 500, 600)]
        out = run("dft_conv.py", "--x", "ENCUT", *dirs).stdout
        with tempfile.NamedTemporaryFile("w", suffix=".csv", delete=False) as f:
            f.write(out)
        try:
            s = subprocess.run([sys.executable, os.path.join(ROOT, "core", "scripts", "simwb.py"), "conv", f.name,
                                "--x", "x", "--y", "energy_per_atom_eV", "--tol", "0.001"], capture_output=True, text=True)
            self.assertEqual(s.returncode, 0, s.stderr)
            self.assertIn("最初に", s.stdout)
        finally:
            os.unlink(f.name)


class DftPotcheckTest(unittest.TestCase):
    """合成フィクスチャ（ヘッダのみの POTCAR / UPF）。ENMAX・カットオフの値は試験用で実在の PP と無関係。"""

    def pot(self, name, *extra):
        r = run("dft_potcheck.py", os.path.join(FIX, name), *extra)
        return r.returncode, r.stdout

    def test_vasp_ok(self):
        rc, out = self.pot("pot_vasp_ok")
        self.assertEqual(rc, 0, out)
        self.assertIn("V5: {verdict: pass", out)
        self.assertIn("V5.encut_enmax_factor=1.0[default]", out)

    def test_vasp_threshold_override(self):
        rc, out = self.pot("pot_vasp_ok", "--threshold", "V5.encut_enmax_factor=2")
        self.assertEqual(rc, 1)
        self.assertEqual(failure_of(out)["category"], "input")

    def test_vasp_bad(self):
        rc, out = self.pot("pot_vasp_bad")
        self.assertEqual(rc, 1)
        f = failure_of(out)
        self.assertEqual((f["category"], f["subcategory"], f["action"]), ("input", "parameter", "fix-input"))
        for s in ("元素順が不一致", "生成汎関数が混在", "ENCUT が下限"):
            self.assertIn(s, out)
        self.assertIn("V5.encut_enmax_factor_cellrelax=1.3", out)

    def test_qe_ok(self):
        rc, out = self.pot("pot_qe_ok")
        self.assertEqual(rc, 0, out)
        self.assertIn("wfc_cutoff=45", out)

    def test_qe_bad(self):
        rc, out = self.pot("pot_qe_bad")
        self.assertEqual(rc, 1)
        for s in ("element=Fe が不一致", "生成汎関数が混在", "ecutwfc が PP 推奨未満", "ecutrho/ecutwfc が下限未満"):
            self.assertIn(s, out)

    def test_qe_missing_pp(self):
        rc, out = self.pot("pot_qe_ok", "--pseudo-dir", "/nonexistent")
        self.assertEqual(rc, 1)
        self.assertEqual(failure_of(out)["subcategory"], "missing_file")

    def test_bad_input(self):
        self.assertEqual(self.pot("nonexistent")[0], 2)
        with tempfile.TemporaryDirectory() as d:
            self.assertEqual(run("dft_potcheck.py", d).returncode, 2)


class DftGuardTest(unittest.TestCase):
    def g(self, sub, path, *extra):
        r = run("dft_guard.py", sub, path, *extra)
        return r.returncode, r.stdout

    def mk_exp(self, d, meta, jobs, dep_meta=None):
        """experiments/exp_a（jobs: {job: {ファイル名: 内容}}）と任意の依存 exp_c を作る。exp_a の絶対パスを返す。"""
        exp = os.path.join(d, "experiments", "exp_a")
        Path(exp).mkdir(parents=True)
        Path(exp, "metadata.yaml").write_text(meta)
        for j, files in jobs.items():
            jd = Path(exp, "jobs", j, "runs", "1")
            jd.mkdir(parents=True)
            Path(exp, "jobs", j, "job.yaml").write_text("id: %s\n" % j)
            for k, v in files.items():
                (jd / k).write_text(v)
        if dep_meta is not None:
            Path(d, "experiments", "exp_c").mkdir()
            Path(d, "experiments", "exp_c", "metadata.yaml").write_text(dep_meta)
        return exp

    def test_pp_rules(self):
        ok, bad, qbad = (os.path.join(FIX, n) for n in ("pot_vasp_ok", "pot_vasp_bad", "pot_qe_bad"))
        for sub in ("pp-encut", "pp-order", "pp-functional"):
            self.assertEqual(self.g(sub, ok)[0], 0, sub)
            self.assertEqual(self.g(sub, bad)[0], 1, sub)
            self.assertEqual(self.g(sub, qbad)[0], 1, sub)
        self.assertIn("ENCUT が下限", self.g("pp-encut", bad)[1])
        self.assertEqual(self.g("pp-encut", bad, "--threshold", "V5.encut_enmax_factor_cellrelax=0.5")[0], 0)
        self.assertEqual(self.g("pp-encut", os.path.join(FIX, "nonexistent"))[0], 2)

    def test_magnetic_soc_smearing(self):
        with tempfile.TemporaryDirectory() as d:
            run_dir = os.path.join(d, "r")
            shutil.copytree(os.path.join(FIX, "pot_vasp_ok"), run_dir)
            self.assertEqual(self.g("magnetic-ispin", run_dir)[0], 1)
            Path(run_dir, "INCAR").write_text("ENCUT = 520\nISPIN = 2\nISMEAR = -5\nNSW = 10\n")
            self.assertEqual(self.g("magnetic-ispin", run_dir)[0], 0)
            self.assertEqual(self.g("smearing", run_dir)[0], 1)
            Path(run_dir, "INCAR").write_text("ISMEAR = 1\nNSW = 10\n")
            self.assertEqual(self.g("smearing", run_dir)[0], 0)
            # 硬い元素: POTCAR が無い段階は elements.json の下限、ある場合は n/a（pp-encut が正）
            self.assertEqual(self.g("hard-encut", run_dir)[0], 0)
            os.remove(os.path.join(run_dir, "POTCAR"))
            Path(run_dir, "INCAR").write_text("ENCUT = 300\n")
            self.assertEqual(self.g("hard-encut", run_dir)[0], 1)
            Path(run_dir, "INCAR").write_text("ENCUT = 450\n")
            self.assertEqual(self.g("hard-encut", run_dir)[0], 0)
            self.assertEqual(self.g("semicore", run_dir)[0], 2)   # POTCAR なし

    def test_semicore(self):
        with tempfile.TemporaryDirectory() as d:
            for name, pot, rc in (("a", "Li", 1), ("b", "Li_sv", 0), ("c", "Fe_pv", 0)):
                run_dir = os.path.join(d, name)
                Path(run_dir).mkdir()
                Path(run_dir, "POTCAR").write_text(" PAW_PBE %s 06Sep2000\n   TITEL  = PAW_PBE %s 06Sep2000\n   ENMAX  =  200.0; ENMIN = 150.0 eV\n End of Dataset\n" % (pot, pot))
                self.assertEqual(self.g("semicore", run_dir)[0], rc, pot)

    def test_exp_level_element_rules(self):
        base = "id: a\nsystem:\n  structure: {source: MP, formula: %s}\n  spin: {polarized: false, soc: false}\n"
        with tempfile.TemporaryDirectory() as d:
            exp = self.mk_exp(d, base % "PbTe", {"j01": {"INCAR": "ENCUT = 500\n"}})
            self.assertEqual(self.g("soc-record", exp)[0], 1)
            Path(exp, "README.md").write_text("判断ログ: SOC は軽い QoI のため省略\n")
            self.assertEqual(self.g("soc-record", exp)[0], 0)
            Path(exp, "metadata.yaml").write_text(base % "Al")
            self.assertEqual(self.g("soc-record", exp)[0], 0)
            Path(exp, "metadata.yaml").write_text(base % "LiH")
            self.assertEqual(self.g("hydrogen-zpe", exp)[0], 1)
            Path(exp, "README.md").write_text("ZPE は 0.5*sum(hv) で補正する\n")
            self.assertEqual(self.g("hydrogen-zpe", exp)[0], 0)
            Path(exp, "metadata.yaml").write_text(base % "Fe")      # 金属単体は O/F が無いので U 記録は不要
            self.assertEqual(self.g("hubbard-record", exp)[0], 0)

    def test_qe_magnetic_smearing(self):
        with tempfile.TemporaryDirectory() as d:
            shutil.copytree(os.path.join(FIX, "pot_qe_ok"), os.path.join(d, "r"))
            self.assertEqual(self.g("magnetic-ispin", os.path.join(d, "r"))[0], 1)   # Fe, nspin 未指定
            self.assertEqual(self.g("smearing", os.path.join(d, "r"))[0], 0)

    def test_adopted_match(self):
        meta = "id: a\ndesign:\n  vary: {}\n  depends_on: [exp_c]\n"
        dep = "id: c\nconclusion:\n  adopted: {encut: 520}\n"
        with tempfile.TemporaryDirectory() as d:
            exp = self.mk_exp(d, meta, {"j01": {"INCAR": "ENCUT = 520\n"}, "j02": {"INCAR": "ENCUT = 400\n"}}, dep)
            self.assertEqual(self.g("adopted-match", os.path.join(exp, "jobs", "j01"))[0], 0)
            rc, out = self.g("adopted-match", os.path.join(exp, "jobs", "j02"))
            self.assertEqual(rc, 1)
            self.assertIn("encut=400", out)
            self.assertEqual(self.g("adopted-match", os.path.join(exp, "jobs", "j02"), "--threshold", "V5.adopted_match_rel_tol=0.5")[0], 0)
            Path(exp, "metadata.yaml").write_text("id: a\ndesign:\n  vary: {encut: [400, 520]}\n  depends_on: [exp_c]\n")
            self.assertEqual(self.g("adopted-match", os.path.join(exp, "jobs", "j02"))[0], 0)   # vary は除外
        with tempfile.TemporaryDirectory() as d:
            exp = self.mk_exp(d, meta, {"j01": {"INCAR": "ENCUT = 520\n"}}, "id: c\nconclusion:\n  summary: x\n")
            self.assertEqual(self.g("adopted-match", os.path.join(exp, "jobs", "j01"))[0], 2)   # 採用値の記録なし
        with tempfile.TemporaryDirectory() as d:
            exp = self.mk_exp(d, "id: a\ndesign:\n  depends_on: []\n", {"j01": {"INCAR": "ENCUT = 520\n"}})
            self.assertEqual(self.g("adopted-match", os.path.join(exp, "jobs", "j01"))[0], 0)

    def test_hubbard(self):
        with tempfile.TemporaryDirectory() as d:
            exp = self.mk_exp(d, "id: a\nsystem:\n  structure: {source: MP, formula: Fe2O3}\n  hubbard_u: {}\n",
                              {"j01": {"INCAR": "LDAU = .TRUE.\n"}, "j02": {"INCAR": "ENCUT = 500\n"}})
            self.assertEqual(self.g("hubbard-record", exp)[0], 1)
            self.assertEqual(self.g("hubbard-mix", exp)[0], 1)
            Path(exp, "metadata.yaml").write_text("id: a\nsystem:\n  structure: {source: MP, formula: Fe2O3}\n  hubbard_u: {Fe: {L: 2, U: 4.0}}\n")
            self.assertEqual(self.g("hubbard-record", exp)[0], 0)
            Path(exp, "metadata.yaml").write_text("id: a\nsystem:\n  structure: {source: MP, formula: Al}\n")
            self.assertEqual(self.g("hubbard-record", exp)[0], 0)
            Path(exp, "jobs", "j02", "runs", "1", "INCAR").write_text("LDAU = .TRUE.\n")
            self.assertEqual(self.g("hubbard-mix", exp)[0], 0)


class DftPhysicalTest(unittest.TestCase):
    def g(self, sub, path, *extra):
        r = run("dft_guard.py", sub, path, *extra)
        return r.returncode, r.stdout

    def an(self, d, name, text):
        os.makedirs(os.path.join(d, "analysis"), exist_ok=True)
        Path(d, "analysis", name).write_text(text)

    def test_qoi_csv(self):
        r = run("dft_extract.py", os.path.join(FIX, "vasp_relax_ok"), "--csv")
        rows = list(csv.DictReader(io.StringIO(r.stdout)))
        self.assertEqual(float(rows[0]["volume_per_atom_A3"]), 16.0)
        self.assertEqual(float(rows[0]["net_force_eV_A"]), 0.0)

    def test_phonon(self):
        with tempfile.TemporaryDirectory() as d:
            self.an(d, "phonon_freqs.csv", "freq_THz\n0.001\n-0.01\n3.2\n")
            self.assertEqual(self.g("phonon", d)[0], 0)
            self.an(d, "phonon_freqs.csv", "freq_THz\n0.0\n-1.5\n3.2\n")
            self.assertEqual(self.g("phonon", d)[0], 1)
            self.assertEqual(self.g("phonon", d, "--threshold", "V5.phonon_imag_tol=2")[0], 0)
        with tempfile.TemporaryDirectory() as d:
            self.assertEqual(self.g("phonon", d)[0], 2)

    def test_born(self):
        with tempfile.TemporaryDirectory() as d:
            self.an(d, "elastic.csv", "c11,c12,c44\n110,60,30\n")
            self.assertEqual(self.g("born", d)[0], 0)
            self.an(d, "elastic.csv", "c11,c12,c44\n50,60,30\n")     # C11 < |C12|
            self.assertEqual(self.g("born", d)[0], 1)
            self.an(d, "elastic.csv", "c11,c12,c44\n110,60,-5\n")
            self.assertEqual(self.g("born", d)[0], 1)
            self.an(d, "elastic.csv", "c12\n60\n")
            self.assertEqual(self.g("born", d)[0], 2)

    def bm(self, v, v0=16.5, b0=0.6, bp=4.5, e0=-8.0):
        x = (v0 / v) ** (2.0 / 3)
        return e0 + 9 * v0 * b0 / 16 * ((x - 1) ** 3 * bp + (x - 1) ** 2 * (6 - 4 * x))

    def test_eos(self):
        vs = [16.5 * (0.94 + 0.02 * i) for i in range(7)]
        csv_ok = "volume_A3,energy_eV\n" + "".join("%g,%.10f\n" % (v, self.bm(v)) for v in vs)
        with tempfile.TemporaryDirectory() as d:
            self.an(d, "eos.csv", csv_ok)
            rc, out = self.g("eos", d)
            self.assertEqual(rc, 0, out)
            self.assertIn("B0=96.1", out)       # 0.6 eV/A^3 = 96.13 GPa
            # 極小が範囲外（体積が全て大きい側）
            big = "volume_A3,energy_eV\n" + "".join("%g,%.10f\n" % (v, self.bm(v)) for v in [16.5 * (1.1 + 0.02 * i) for i in range(7)])
            self.an(d, "eos.csv", big)
            self.assertEqual(self.g("eos", d)[0], 1)
            self.an(d, "eos.csv", csv_ok)
            self.assertEqual(self.g("eos", d, "--threshold", "V5.eos_bprime_max=3")[0], 1)
            self.an(d, "eos.csv", "volume_A3,energy_eV\n1,1\n2,2\n")
            self.assertEqual(self.g("eos", d)[0], 2)

    def test_electron_count_vasp(self):
        with tempfile.TemporaryDirectory() as d:
            shutil.copytree(os.path.join(FIX, "pot_vasp_ok"), os.path.join(d, "r"))
            r = os.path.join(d, "r")
            Path(r, "OUTCAR").write_text("   NELECT =      20.0000    total number of electrons; NUPDOWN=  0\n")
            self.assertEqual(self.g("electron-count", r)[0], 0)      # Fe_pv 14 + O 6
            Path(r, "OUTCAR").write_text("   NELECT =      21.0000    total number of electrons\n")
            self.assertEqual(self.g("electron-count", r)[0], 1)
            Path(r, "INCAR").write_text("ENCUT = 520\nNELECT = 21\n")
            self.assertEqual(self.g("electron-count", r)[0], 0)      # 荷電系を明示
            os.remove(os.path.join(r, "OUTCAR"))
            self.assertEqual(self.g("electron-count", r)[0], 2)

    def test_electron_count_qe(self):
        with tempfile.TemporaryDirectory() as d:
            r = os.path.join(d, "r")
            shutil.copytree(os.path.join(FIX, "pot_qe_ok"), r)
            pw = Path(r, "pw.in")
            pw.write_text(pw.read_text().replace("K_POINTS", "ATOMIC_POSITIONS crystal\n Fe 0 0 0\n O 0.5 0.5 0.5\nK_POINTS"))
            Path(r, "pw.out").write_text("     number of electrons       =        12.00\n")   # UPF z_valence=6.0 x 2
            self.assertEqual(self.g("electron-count", r)[0], 0)
            Path(r, "pw.out").write_text("     number of electrons       =        13.00\n")
            self.assertEqual(self.g("electron-count", r)[0], 1)

    def test_magmom(self):
        with tempfile.TemporaryDirectory() as d:
            exp = os.path.join(d, "exp")
            run_dir = os.path.join(exp, "jobs", "j01", "runs", "1")
            shutil.copytree(os.path.join(FIX, "vasp_relax_ok"), run_dir)       # 総磁気モーメント 2.0
            Path(exp, "metadata.yaml").write_text("id: a\nsystem:\n  spin: {polarized: true, total_magmom: 2.0}\n")
            self.assertEqual(self.g("magmom", run_dir)[0], 0)
            Path(exp, "metadata.yaml").write_text("id: a\nsystem:\n  spin: {polarized: true, total_magmom: 0.0}\n")
            self.assertEqual(self.g("magmom", run_dir)[0], 1)
            Path(exp, "metadata.yaml").write_text("id: a\nsystem:\n  spin: {polarized: false}\n")
            self.assertEqual(self.g("magmom", run_dir)[0], 1)
            Path(exp, "metadata.yaml").write_text("id: a\nsystem:\n  spin: {polarized: true}\n")
            self.assertEqual(self.g("magmom", run_dir)[0], 2)

    def test_symmetry_without_spglib(self):
        try:
            import spglib  # noqa: F401
            self.skipTest("spglib あり")
        except ImportError:
            self.assertEqual(self.g("symmetry", os.path.join(FIX, "pot_vasp_ok"))[0], 2)


class DftGuardrailsTest(unittest.TestCase):
    def test_guardrails_json(self):
        th = json.loads(Path(os.path.join(ROOT, "types", "dft", "thresholds.json")).read_text())
        g = json.loads(Path(os.path.join(ROOT, "types", "dft", "guardrails.json")).read_text())
        ids = [r["id"] for r in g["rules"]]
        self.assertEqual(len(ids), len(set(ids)))
        subs = set()
        for r in g["rules"]:
            self.assertTrue(r["id"].startswith("dft."))
            self.assertIn(r["gate"], ("design", "input", "check", "analyze"))
            self.assertIn(r["severity"], ("error", "warn"))
            self.assertIn(r.get("scope", "job"), ("exp", "job"))
            self.assertTrue(r["summary"])
            self.assertTrue(os.path.isfile(os.path.join(ROOT, "types", "dft", r["ref"].split("#")[0])), r["ref"])
            c = r["check"]
            if "script" in c:
                self.assertTrue(os.path.isfile(os.path.join(ROOT, "types", "dft", "scripts", c["script"])))
                self.assertIn(c["args"][1], ("{exp_dir}",) if r.get("scope") == "exp" else ("{job_dir}", "{run_dir}"), r["id"])
                subs.add(c["args"][0])
            elif "builtin" in c:
                self.assertRegex(c["builtin"], r"^phys\.(finite|range|nonneg|sum_to|balance|monotone|regime|plausible)$")
                self.assertTrue(c["file"].startswith("{exp_dir}/" if r.get("scope") == "exp" else "{run_dir}/"), r["id"])
                self.assertTrue(c["columns"])
                keys = [v for k, v in c.items() if k in ("tol", "min", "max") and isinstance(v, str)]
                for k in keys:     # 閾値は thresholds.json のキー
                    self.assertIn(k, th, r["id"])
            else:
                self.assertTrue(c["manual"])
        # すべてのサブコマンドがルールから使われ、--help が通る
        self.assertEqual(subs, {"pp-encut", "pp-order", "pp-functional", "magnetic-ispin", "soc-record", "smearing",
                                "adopted-match", "hubbard-record", "hubbard-mix", "hard-encut", "semicore", "hydrogen-zpe",
                                "electron-count", "symmetry", "magmom", "phonon", "born", "eos"})
        # 閾値キーが thresholds.json に実在
        self.assertIn("V5.adopted_match_rel_tol", th)
        el = json.loads(Path(os.path.join(ROOT, "types", "dft", "elements.json")).read_text())
        for k in ("magnetic", "hubbard_u_candidates", "heavy_soc", "hard", "semicore_recommended", "hydrogen"):
            self.assertTrue(el[k]["elements"] and el[k]["source"], k)


class DftSchemaTest(unittest.TestCase):
    def test_schema_and_thresholds_load(self):
        sys.path.insert(0, os.path.join(ROOT, "core", "scripts"))
        import simcheck
        sch = simcheck.load_schema(os.path.join(ROOT, "types", "dft", "schema.json"))
        system = {"structure": {"source": "MP-134", "formula": "Al", "natoms": 4}, "code": {"name": "VASP", "version": "6.4"},
                  "functional": "PBE", "pseudopotential": {"set": "PBE.54"}, "spin": {"polarized": False}}
        self.assertEqual(simcheck.validate_schema(system, sch["system"]), [])
        self.assertTrue(simcheck.validate_schema(dict(system, functional="PBE0x"), sch["system"]))
        self.assertTrue(simcheck.validate_schema({"code": {"name": "VASP"}}, sch["system"]))
        self.assertEqual(simcheck.validate_schema({"encut": 520, "kmesh": [8, 8, 8], "sigma": 0.05}, sch["params"]), [])
        self.assertTrue(simcheck.validate_schema({"encut": 5}, sch["params"]))
        th = simcheck.load_thresholds(os.path.join(ROOT, "types", "dft", "thresholds.json"))
        self.assertEqual(th["V1.fmax"], 0.02)
        self.assertEqual(th.warnings, [])


if __name__ == "__main__":
    unittest.main()
