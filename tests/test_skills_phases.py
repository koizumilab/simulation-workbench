"""skill ↔ phase の整合（scripts/build.py の SKILLS と core/references/phases.md）。"""
import importlib.util
import os
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
spec = importlib.util.spec_from_file_location("build", os.path.join(ROOT, "scripts", "build.py"))
build = importlib.util.module_from_spec(spec)
spec.loader.exec_module(build)


class SkillPhases(unittest.TestCase):
    def test_phase_values(self):
        for n, ph, _ in build.SKILLS:
            self.assertTrue(ph is None or ph in build.SKILL_PHASES, n)

    def test_no_plan_experiment(self):
        self.assertNotIn("plan-experiment", [n for n, _, _ in build.SKILLS])
        self.assertFalse(os.path.exists(os.path.join(ROOT, "core", "skills", "plan-experiment")))
        for p in (os.path.join(ROOT, "plugins", pf, f"sim-{t}", "skills", "plan-experiment")
                  for pf in build.PLATFORMS for t in ("ca", "dft")):
            self.assertFalse(os.path.exists(p), p)

    def test_phase_none_only_route_record(self):
        self.assertEqual(sorted(n for n, ph, _ in build.SKILLS if ph is None), ["record-experiment", "route-experiment"])

    def test_phases_md_lists_every_phase_skill(self):
        self.assertEqual(build.lint_skill_phases(), [])

    def test_design_phase_split(self):
        ph = {n: p for n, p, _ in build.SKILLS}
        self.assertEqual((ph["design-aim"], ph["collect-properties"], ph["define-system"], ph["design-conditions"]),
                         ("aim", "system", "system", "design"))

    def test_lint_detects_skill_in_two_phases(self):
        orig = build.read
        text = orig(os.path.join(ROOT, "core", "references", "phases.md")).replace(
            "| design | design-conditions |", "| design | design-conditions, design-aim |")
        build.read = lambda p: text if p.endswith("phases.md") else orig(p)
        try:
            errs = build.lint_skill_phases()
        finally:
            build.read = orig
        self.assertTrue(any("2 phase" in e for e in errs), errs)


if __name__ == "__main__":
    unittest.main()
