# -*- coding: utf-8 -*-
"""frozen_cases：tests/ 结果层 → 权威账本 specs/ 冻结案体的定位助手（T41/REQ-6 形态 A）。

纪律（§15 #109 同族、REQ-6 硬闸）：**结果层（进 git 的测试）不得锚定出生层
（workspaces 草稿）**。wrapper 需要的历史冻结案体一律经本助手从 git 在案源定位，
绝不回落 iteration-1/workspaces/（该根被 .git/info/exclude 排除、clean checkout 必缺席）。

定位口径：
- 账本位置：env SIGNET_STATE_REPO 优先；缺席时兜底平台仓同级 signet-dev-state/
  （仓库兄弟布局，与 tests/helpers.py 的 ROOT 派生同型，不写死绝对路径）。
- 版本选择：数字版本目录取**最新版**（refreeze 升版自动跟随；钉具体版本号=又一种
  会漂移的静态锚）。该案在最新版缺席则逐旧版回退。
- 布局兼容：<spec>/<v>/<file>（T39 系）与 <spec>/<v>/cases/<file>（T40 系）。
找不到即 FileNotFoundError（红得有名字有路径），**绝不猜路径、绝不静默跳过**。
"""
import os
from pathlib import Path

PLATFORM_ROOT = Path(__file__).resolve().parents[1]


def state_repo():
    raw = os.environ.get("SIGNET_STATE_REPO", "").strip()
    if raw:
        return Path(raw)
    sibling = PLATFORM_ROOT.parent / "signet-dev-state"
    if (sibling / "specs").is_dir():
        return sibling
    raise FileNotFoundError(
        "无法定位状态仓 specs/：未设 SIGNET_STATE_REPO，且同级兜底不存在 %s" % sibling)


def case_dir(spec_id, filename=None):
    """返回含该案体的在案目录（<spec>/<v>/ 或 <spec>/<v>/cases/）。"""
    root = state_repo() / "specs" / spec_id
    if not root.is_dir():
        raise FileNotFoundError("在案 spec 目录缺席：%s" % root)
    versions = sorted((p for p in root.iterdir() if p.is_dir() and p.name.isdigit()),
                      key=lambda p: int(p.name), reverse=True)
    for version in versions:
        for candidate in (version / "cases", version):
            if filename is None:
                if candidate.is_dir():
                    return candidate
            elif (candidate / filename).is_file():
                return candidate
    raise FileNotFoundError("在案源找不到案体 %s（spec=%s 已搜版本 %s）"
                            % (filename, spec_id, [v.name for v in versions]))
