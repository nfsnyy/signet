# -*- coding: utf-8 -*-
"""T39/REQ-14 AC-02：signet 本体零回退 + 显式声明新范式 + #105 退役注释 + 计数钉（快速层）。"""
import os
import subprocess
import sys
import unittest
from pathlib import Path

PLATFORM = Path(__file__).parent.parent
CONTRACT_DIR = PLATFORM / "workspaces" / "t39-impl" / "contract"


class SignetGuardTest(unittest.TestCase):
    layer = "quick"

    def test_signet_guard(self):
        """signet 本体零回退守护 + 显式声明新范式 + #105 退役注释 + 计数钉 34→38。"""
        env = dict(os.environ)
        env["SIGNET_PLATFORM_REPO"] = str(PLATFORM)
        env["PYTHONUTF8"] = "1"
        
        result = subprocess.run(
            [sys.executable, "-X", "utf8", "case-conformance-signet-guard.py"],
            cwd=str(CONTRACT_DIR),
            env=env,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=300,
            check=False,
        )
        
        self.assertEqual(result.returncode, 0, f"用例失败:\nstdout: {result.stdout}\nstderr: {result.stderr}")
        self.assertIn('"ok": true', result.stdout, "用例应输出 ok:true")


if __name__ == "__main__":
    unittest.main()
