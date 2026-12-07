# -*- coding: utf-8 -*-
"""T40/REQ-5 AC-05：外部项目端到端装载链路零抛（http surface+假 SUT）（快速层）。"""
import os
import subprocess
import sys
import unittest
from pathlib import Path

PLATFORM = Path(__file__).resolve().parents[1]
CASES_DIR = PLATFORM / "workspaces" / "t40-draft" / "draft" / "cases"
CASE_FILE = CASES_DIR / "case-external-project-effect-baseline.py"


class T40ExternalProjectEffectBaselineTest(unittest.TestCase):
    layer = "quick"

    def test_test_external_project_effect_baseline(self):
        """外部项目端到端装载链路零抛（http surface+假 SUT）（子进程跑 draft/cases/case-external-project-effect-baseline.py，净室 <45s）。"""
        self.assertTrue(CASE_FILE.is_file(), f"机测锚缺席: {CASE_FILE}")
        env = dict(os.environ)
        env["SIGNET_PLATFORM_REPO"] = str(PLATFORM)
        env["PYTHONUTF8"] = "1"
        result = subprocess.run([sys.executable, "-X", "utf8", CASE_FILE.name],
                                cwd=str(CASES_DIR), env=env, capture_output=True,
                                text=True, encoding="utf-8", errors="replace",
                                timeout=180, check=False)
        self.assertEqual(result.returncode, 0,
                         f"用例失败:\nstdout: {result.stdout}\nstderr: {result.stderr}")
        self.assertIn('"ok": true', result.stdout, "用例应输出 ok:true")


if __name__ == "__main__":
    unittest.main()
