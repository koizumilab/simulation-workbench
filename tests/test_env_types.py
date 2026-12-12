import importlib
import os
import sys
import unittest

from helpers import ROOT, write_text

sys.path.insert(0, os.path.join(ROOT, "core", "scripts"))
sys.path.insert(0, os.path.join(ROOT, "lib", "lammps"))
for t in ("dft", "md", "dem", "fem", "cfd", "phasefield"):
    sys.path.insert(0, os.path.join(ROOT, "types", t, "scripts"))
MODS = {p: importlib.import_module(f"{p}_env") for p in ("dft", "md", "dem", "fem", "cfd", "pf")}

LMP = """Large-scale Atomic/Molecular Massively Parallel Simulator - 29 Aug 2024

Installed packages:

GPU GRANULAR KOKKOS MANYBODY

List of individual style options included in this LAMMPS executable
"""


class Args:
    prefix, build_dir = [], []


class EnvTypesTest(unittest.TestCase):
    def test_lammps_help(self):
        import simlammps
        r = simlammps.parse_lammps_help(LMP, ["GPU", "GRANULAR"])
        self.assertEqual(r["version"], "29 Aug 2024")
        self.assertEqual(r["packages"], ["GPU", "GRANULAR", "KOKKOS", "MANYBODY"])
        self.assertTrue(r["has"]["GPU"] and r["has"]["GRANULAR"])
        self.assertEqual(simlammps.parse_lammps_help("", ["GPU"])["packages"], "unknown")
        for p in ("md", "dem"):
            self.assertIn("simlammps", vars(MODS[p]))

    def test_gmx_version(self):
        r = MODS["md"].parse_gmx_version("GROMACS version:    2024.1\nPrecision:          mixed\nMPI library:        thread_mpi\nGPU support:        CUDA\n")
        self.assertEqual(r["version"], "2024.1")
        self.assertEqual(r["gpu_support"], "CUDA")
        self.assertEqual(r["simd"], "unknown")

    def test_dft_env_presence(self):
        r = MODS["dft"].env_presence({"VASP_PP_PATH": "/secret"})
        self.assertEqual(r["VASP_PP_PATH"], "set")
        self.assertEqual(r["ESPRESSO_PSEUDO"], "unset")
        self.assertNotIn("/secret", str(r))

    def test_ccx_version(self):
        self.assertEqual(MODS["fem"].parse_ccx_version("\nThis is Version 2.21\nCalculiX Version 2.21, Copyright"), "2.21")
        self.assertEqual(MODS["fem"].parse_ccx_version(None), "unknown")

    def test_cfd_env_info(self):
        r = MODS["cfd"].env_info({"WM_PROJECT_VERSION": "v2312", "LM_LICENSE_FILE": "x"})
        self.assertEqual(r["WM_PROJECT_VERSION"], "v2312")
        self.assertEqual(r["LM_LICENSE_FILE"], "set")

    def test_path_matches(self):
        import tempfile
        with tempfile.TemporaryDirectory() as d:
            for n in ("Flow3D_hydr", "other"):
                f = os.path.join(d, n)
                write_text(f, "")
                os.chmod(f, 0o755)
            self.assertEqual([os.path.basename(p) for p in MODS["cfd"].path_matches("flow3d", d)], ["Flow3D_hydr"])
            self.assertEqual(MODS["pf"].path_contains("micress", d), [])

    def test_probe_without_tools(self):
        old = os.environ.get("PATH")
        os.environ["PATH"] = "/nonexistent"
        try:
            for p, m in MODS.items():
                info = {"gpu": {"detected_here": []}}
                m.probe(info, Args)
                self.assertIn(p, info)
        finally:
            os.environ["PATH"] = old


if __name__ == "__main__":
    unittest.main()
