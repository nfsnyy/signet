# -*- coding: utf-8 -*-
"""T39/REQ-14 AC-03：CLI/env 覆盖通道 + 凭据注入唯一通道 + undeclared 硬失败人话化（快速层）。"""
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
CONTRACT_DIR = frozen_cases.case_dir("spec-1d5032be-134e-4913-aa5b-0c923af35adb", "case-conformance-override.py")


class ConformanceOverrideTest(unittest.TestCase):
    layer = "quick"

    def test_conformance_override(self):
        """CLI/env 覆盖通道 + 凭据注入 + undeclared 硬失败人话化。"""
        env = dict(os.environ)
        env["SIGNET_PLATFORM_REPO"] = str(PLATFORM)
        env["PYTHONUTF8"] = "1"
        
        result = subprocess.run(
            [sys.executable, "-X", "utf8", "case-conformance-override.py"],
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
