# -*- coding: utf-8 -*-
"""T39/REQ-14 AC-04：surface 键 c2 schema 良构/拒止全集 + 编写规范同步（快速层）。"""
import os
import subprocess
import sys
import unittest
from pathlib import Path

PLATFORM = Path(__file__).parent.parent
CONTRACT_DIR = PLATFORM / "workspaces" / "t39-impl" / "contract"


class SurfaceSchemaC2Test(unittest.TestCase):
    layer = "quick"

    def test_surface_schema_c2(self):
        """surface 键 c2 schema 校验 + 编写规范同步。"""
        env = dict(os.environ)
        env["SIGNET_PLATFORM_REPO"] = str(PLATFORM)
        env["PYTHONUTF8"] = "1"
        
        result = subprocess.run(
            [sys.executable, "-X", "utf8", "case-surface-schema-c2.py"],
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
