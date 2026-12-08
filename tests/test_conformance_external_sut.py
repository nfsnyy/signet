# -*- coding: utf-8 -*-
"""T39/REQ-14 AC-01：外部 SUT conformance asgi surface（快速层）。"""
import os
import subprocess
import sys
import unittest
from pathlib import Path
try:
    from tests import frozen_cases
except ImportError:  # 直接以脚本方式跑时 sys.path[0]=tests/
    import frozen_cases

PLATFORM = Path(__file__).parent.parent
CONTRACT_DIR = frozen_cases.case_dir("spec-1d5032be-134e-4913-aa5b-0c923af35adb", "case-conformance-external-sut.py")


class ExternalSutConformanceTest(unittest.TestCase):
    layer = "quick"

    def test_external_sut_asgi_surface(self):
        """外部 SUT asgi surface 探测全绿 + bootstrap 零 signet 特化字面量。"""
        env = dict(os.environ)
        env["SIGNET_PLATFORM_REPO"] = str(PLATFORM)
        env["PYTHONUTF8"] = "1"
        
        result = subprocess.run(
            [sys.executable, "-X", "utf8", "case-conformance-external-sut.py"],
            cwd=str(CONTRACT_DIR),
            env=env,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=120,
            check=False,
        )
        
        self.assertEqual(result.returncode, 0, f"用例失败:\nstdout: {result.stdout}\nstderr: {result.stderr}")
        self.assertIn('"ok": true', result.stdout, "用例应输出 ok:true")


if __name__ == "__main__":
    unittest.main()
