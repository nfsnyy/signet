# -*- coding: utf-8 -*-
"""T40/REQ-1 AC-04：{user}/{name} 编排供给面 parity（供给通道+签名钉）（快速层）。"""
import os
import subprocess
import sys
import unittest
from pathlib import Path
try:
    from tests import frozen_cases
except ImportError:  # 直接以脚本方式跑时 sys.path[0]=tests/
    import frozen_cases

PLATFORM = Path(__file__).resolve().parents[1]
CASES_DIR = frozen_cases.case_dir("spec-36b34c92-f195-4a46-901b-64d33b836902", "case-signet-orchestration-parity.py")
CASE_FILE = CASES_DIR / "case-signet-orchestration-parity.py"


class T40SignetOrchestrationParityTest(unittest.TestCase):
    layer = "quick"

    def test_test_signet_orchestration_parity(self):
        """{user}/{name} 编排供给面 parity（供给通道+签名钉）（子进程跑 draft/cases/case-signet-orchestration-parity.py，净室 <45s）。"""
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
