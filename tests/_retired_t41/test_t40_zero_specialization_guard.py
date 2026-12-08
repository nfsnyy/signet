# -*- coding: utf-8 -*-
"""test_t40_zero_specialization_guard（T41 退役归档件，§15 #109）。

本件不再进 quick 收集面，保留于此供追溯与按需复跑。
"""
"""T40/REQ-4 AC-06：零特判结构守卫（AST 字面量/白名单退役/计数钉）（快速层）。"""
import os
import subprocess
import sys
import unittest
from pathlib import Path

PLATFORM = Path(__file__).resolve().parents[1]
CASES_DIR = PLATFORM / "workspaces" / "t40-draft" / "draft" / "cases"
CASE_FILE = CASES_DIR / "case-zero-specialization-guard.py"


class T40ZeroSpecializationGuardTest(unittest.TestCase):
    layer = "quick"

    def test_test_zero_specialization_guard(self):
        """零特判结构守卫（AST 字面量/白名单退役/计数钉）（子进程跑 draft/cases/case-zero-specialization-guard.py，净室 <45s）。"""
        self.assertTrue(CASE_FILE.is_file(), f"机测锚缺席: {CASE_FILE}")
        env = dict(os.environ)
        env["SIGNET_PLATFORM_REPO"] = str(PLATFORM)
        env["PYTHONUTF8"] = "1"
        result = subprocess.run([sys.executable, "-X", "utf8", CASE_FILE.name],
                                cwd=str(CASES_DIR), env=env, capture_output=True,
                                text=True, encoding="utf-8", errors="replace",
                                timeout=300, check=False)
        self.assertEqual(result.returncode, 0,
                         f"用例失败:\nstdout: {result.stdout}\nstderr: {result.stderr}")
        self.assertIn('"ok": true', result.stdout, "用例应输出 ok:true")


if __name__ == "__main__":
    unittest.main()

# ── 退役注记（T41 / §15 #109，2026-12-07）────────────────────────────
# 本件原住 tests/ 快速层，现移出收集面归档于此：tests/_retired_t41/ 不放
# __init__.py，unittest.discover 不收集该目录，故不再进 quick 计数面。
# 退役理由：案体钉值过期——案体内嵌的「全仓 quick collect 等值断言」属
#   绝对全局计数钉禁用反模式（§2.5 / §15 #109：跨规格互斥，
#   任何任务往 tests/ 加案即打红本钉案，修一钉埋一钉）。
#   钉值过期不代表案体有误：两案体在 specs/ 冻结目录零触碰（REQ-5）。
# 职能承接：防漏交职能由自证锚承接（新范式=本规格自身案集合，
#   案数 + 案体 sha256 集合，可 contract.assets/mapping 可机械对账）。
# 复跑指引：需要该历史案体时从 specs/ 冻结目录按原样直跑（只读取证允许），
#   或按需重新纳入某规格自身案集合的自证锚案。
# ──────────────────────────────────────────────────────────────────
