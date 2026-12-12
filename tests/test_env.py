import os
import subprocess
import sys
import unittest

from helpers import ROOT, SCRIPT_PATH

sys.path.insert(0, os.path.join(ROOT, "core", "scripts"))
sys.path.insert(0, os.path.join(ROOT, "types", "ca", "scripts"))
import simenv  # noqa: E402
import ca_env  # noqa: E402


class SimenvTest(unittest.TestCase):
    def test_parse_gpu_csv(self):
        g = simenv.parse_gpu_csv("NVIDIA A100-SXM4-40GB, 8.0, 40960 MiB, 535.54\nNVIDIA L40, 8.9, 46068 MiB, 535.54")
        self.assertEqual([x["compute_cap"] for x in g], ["8.0", "8.9"])
        self.assertEqual(g[0]["memory_mib"], "40960")

    def test_parse_pbsnodes(self):
        t = "n1\n    state = free\n    resources_available.ngpus = 4\n    resources_available.gpu_model = a100\nn2\n    resources_available.ngpus = 2\n"
        r = simenv.parse_pbsnodes(t)
        self.assertEqual(r["nodes"], 2)
        self.assertEqual(r["resources_available"]["resources_available.ngpus"], ["4", "2"])

    def test_dump(self):
        out = simenv.dump({"a": 1, "b": {"c": "x y", "d": []}, "e": [{"f": True}], "g": None})
        self.assertIn('a: 1', out)
        self.assertIn('c: "x y"', out)
        self.assertIn("d: []", out)
        self.assertIn("f: true", out)
        self.assertIn("g: null", out)


class CaEnvTest(unittest.TestCase):
    def test_cmake_cache(self):
        t = "CMAKE_BUILD_TYPE:STRING=Release\nCMAKE_INSTALL_PREFIX:PATH=/opt/k\nKokkos_ENABLE_CUDA:BOOL=ON\nKokkos_ENABLE_OPENMP:BOOL=OFF\nKokkos_ARCH_AMPERE80:BOOL=ON\n"
        r = ca_env.parse_cmake_cache(t)
        self.assertEqual(r["kokkos_on"], ["Kokkos_ARCH_AMPERE80", "Kokkos_ENABLE_CUDA"])
        self.assertEqual(r["install_prefix"], "/opt/k")

    def test_arch_candidates_and_unknown_cap(self):
        info = {"gpu": {"detected_here": [{"compute_cap": "8.0"}, {"compute_cap": "8.9"}, {"compute_cap": "12.0"}, {"compute_cap": "99.9"}]}}

        class A:
            prefix, build_dir = [], []
        ca_env.probe(info, A)
        self.assertEqual(info["ca"]["kokkos_arch_candidates"], ["ADA89", "AMPERE80", "BLACKWELL120", "unknown(99.9)"])
        self.assertEqual(info["ca"]["kokkos_min_version"]["ADA89"], "4.0.01")

    def test_script_runs_without_tools(self):
        """qstat・nvidia-smi 等が無くても落ちず YAML を出す（PATH を空に近づける）。"""
        env = {"PATH": "/nonexistent", "PYTHONPATH": SCRIPT_PATH + os.pathsep + os.path.join(ROOT, "types", "ca", "scripts")}
        r = subprocess.run([sys.executable, os.path.join(ROOT, "core", "scripts", "simenv.py")],
                           capture_output=True, text=True, env=env)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("scheduler:", r.stdout)
        self.assertIn("nvidia-smi が無い", r.stdout)


if __name__ == "__main__":
    unittest.main()
