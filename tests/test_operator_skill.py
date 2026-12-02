import re
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SKILL_PATH = ROOT / "skills" / "aidev-operator" / "SKILL.md"
STANDARD_ENV_WINDOWS = [
    "PATH", "SYSTEMROOT", "SYSTEMDRIVE", "WINDIR",
    "USERPROFILE", "HOMEDRIVE", "HOMEPATH", "TEMP", "TMP",
]
STANDARD_ENV_LINUX = ["PATH", "HOME", "USER", "LANG", "LC_ALL", "TMPDIR"]

sys.path.insert(0, str(ROOT / "tests"))
from test_skill import cli_verbs, parse_frontmatter  # noqa: E402


def documented_operator_verbs(body):
    verbs = set()
    in_section = False
    for line in body.splitlines():
        if line.startswith("## "):
            in_section = line.startswith("## 2.")
            continue
        if in_section:
            stripped = line.strip()
            if stripped.startswith("| `"):
                first_cell = stripped.split("|")[1].strip()
                verbs.add(first_cell.strip("`").strip())
    return verbs


class OperatorSkillComplianceTests(unittest.TestCase):
    layer = "quick"

    @classmethod
    def setUpClass(cls):
        if not SKILL_PATH.is_file():
            raise AssertionError(f"skill file missing: {SKILL_PATH}")
        cls.text = SKILL_PATH.read_text(encoding="utf-8")
        cls.fields, cls.body = parse_frontmatter(cls.text)

    def test_frontmatter_required_fields(self):
        self.assertEqual("aidev-operator", self.fields.get("name"))
        self.assertEqual("aidev-operator", SKILL_PATH.parent.name)
        self.assertTrue(self.fields.get("description"), "description is required for directory-form skills")

    def test_frontmatter_type_and_when_to_use(self):
        self.assertIn(self.fields.get("type", "prompt"), {"prompt", "inline", "flow"})
        self.assertTrue(self.fields.get("whenToUse"), "whenToUse is required so the model can auto-invoke the skill")

    def test_body_not_empty(self):
        self.assertGreater(len(self.body.strip()), 500)

    def test_never_implement_boundary(self):
        self.assertIn("永远不实现任务", self.body)


class OperatorSkillDriftTests(unittest.TestCase):
    layer = "quick"

    @classmethod
    def setUpClass(cls):
        cls.text = SKILL_PATH.read_text(encoding="utf-8")
        _, cls.body = parse_frontmatter(cls.text)
        # T23：skill 文档面 = 正文 + references/（低频参考瘦身外移后的完整断言面；
        # token 被从文档面删除仍红，断言强度不降）。
        references_dir = SKILL_PATH.parent / "references"
        cls.doc_face = cls.body + "\n" + "\n".join(
            path.read_text(encoding="utf-8") for path in sorted(references_dir.glob("*.md"))
        )

    def test_operator_verbs_match_cli(self):
        implemented = cli_verbs("operator")
        documented = documented_operator_verbs(self.body)
        self.assertEqual(implemented, documented, "skill verb table must match the CLI operator verbs exactly")

    def test_agent_verbs_flagged_as_not_operator_usable(self):
        line = next((line for line in self.body.splitlines() if "agent 面动词" in line), "")
        agent_only = cli_verbs("agent") - cli_verbs("operator")
        for verb in sorted(agent_only):
            self.assertIn(verb, line, f"agent verb {verb} must be listed as not usable by the operator")

    def test_standard_allowed_env_documented(self):
        # T34/#87 防漂移锚：allowed_env 按执行宿主 OS 取标准集——Windows 9 项不回退 +
        # Linux 6 项新钉（并入既有用例——方法计数钉 13，新增方法会破钉扎计数）。
        for name in STANDARD_ENV_WINDOWS + STANDARD_ENV_LINUX:
            self.assertIn(name, self.body)
        self.assertIn("`PATH/HOME/USER/LANG/LC_ALL/TMPDIR`", self.body)
        self.assertIn("按执行宿主 OS", self.body)

    def test_ceremony_commands_documented(self):
        for token in ("--h1-actor", "--manual-results", "--on-behalf-of", "close --decision accept", "refreeze"):
            self.assertIn(token, self.body)
        # T31/#68① 防漂移锚：需求动词显式钉 repo=project_id 提示（并入既有用例）。
        for token in ("需求动词", "活动项目"):
            self.assertIn(token, self.body)
        # T32/#76 防漂移锚：需求关账仪仗动词 + 结算门 + 组卡/收官检查条目
        # （并入既有用例——方法计数钉 13，新增方法会破钉扎计数）。
        for token in ("requirement-closeout", "需求关账检查", "条目覆盖率"):
            self.assertIn(token, self.body)
        # T33/#80 防漂移锚：未绑定宿主语义注记在场 + 绑定启动命令保留
        # （并入既有用例——方法计数钉 13）。
        for token in ("未绑定", "活动项目", "SIGNET_STATE_REPO=<状态仓>"):
            self.assertIn(token, self.body)

    def test_sigt_machinery_documented(self):
        for token in ("/claims", "mint_sigt", "handoff_token", "单行勿折行"):
            self.assertIn(token, self.doc_face)
        # T31/#65 防漂移锚：签发节 on_behalf_of 身份键 + 首派引导 + 重铸逻辑 project_id
        # 口径 + :42 修门退役注记（并入既有用例——方法计数钉 13，新增方法会破钉扎计数）。
        for token in ("on_behalf_of", "首派", "无尾换行", "逻辑 project_id", "过渡纪律退役"):
            self.assertIn(token, self.doc_face)
        self.assertNotIn('{"actor":"nfsnyy"}', self.doc_face)

    def test_card_template_sections_documented(self):
        for token in ("角色", "入场", "输入材料", "收尾协议"):
            self.assertIn(token, self.doc_face)
        # REQ-10/AC-06：派活/返场卡身份要求 sigt 单轨锚在场（新纪律）。
        self.assertIn("sigt 单轨", self.doc_face)
        # T31/#73/#75 防漂移锚：人审账号面规划 + $(cat) 命令替换形态（并入既有用例）。
        for token in ("人审账号面规划", "$(cat"):
            self.assertIn(token, self.doc_face)
        # T32/#76 防漂移锚：command-templates 需求关账模板节在场（并入既有用例）。
        for token in ("requirement-closeout", "requirement.not_closable"):
            self.assertIn(token, self.doc_face)

    def test_reconcile_checklist_documented(self):
        for token in ("一案一行", "sha256", "__pycache__"):
            self.assertIn(token, self.body)
        # T26/REQ-2 layering_wording 防漂移锚：§7.10 分层口径落定措辞
        # （并入既有用例——快速层 34 案钉扎，新增测试方法会破钉扎计数）。
        layering_wording = ("快速层全绿 + 集成层影响面关联子集", "定时/发布/重大核心变更")
        for token in layering_wording:
            self.assertIn(token, self.body)
        self.assertNotIn("随 #54 立项后修订三件套编写规范", self.body)

    def test_freeze_door_semantics_documented(self):
        self.assertIn("Implemented 未钉扎", self.body)

    def test_remote_ready_revision_documented(self):
        # api-remote-ready（REQ-5/AC-11）同步修订：单机假设旧锚消失，远程就绪
        # 表述（repo 逻辑 id + card_sha256 内容上传摘要）落地。
        for marker in ("单机假设声明（api-remote-ready 落地前）", "仅当 CLI 与服务同机",
                       "freeze --repo <状态仓> --task-id", "CWD 必须在 contract/ 上级"):
            self.assertNotIn(marker, self.body)
        for marker in ("repo 逻辑 id", "card_sha256"):
            self.assertIn(marker, self.body)


if __name__ == "__main__":
    unittest.main()
