# -*- coding: utf-8 -*-
"""signet 平台探测供给面（T40/REQ-1·REQ-3，D-3 裁决口径载体）。

conformance 引擎零项目先验后，signet 编排语义的特殊供给（{user} 探测账号、
{name} 探测文档、白名单四路等价请求体）全部收归本模块——check_contract 引擎
不 import 本模块；本模块由 local_verify 的 surface.probe_supplies 装载（或
signet 自身缺省 surface 常量指向），经参数注入引擎。

signet_probe_credentials 自 conformance.py re-export（T39/REQ-14 冻结面钉名，
函数级 import 消费保留——hints「历史冻结案钉名面」评估结论=保留）。

本模块为平台侧模块（import aidev.authn 等服务端依赖），不入 client zip
（AIDEV_ENGINE_MEMBERS 零改动，D-3 裁决）；外部项目的 probe_supplies 指向
被测面自有供给模块，经被测 worktree PYTHONPATH 装载。
"""
import hashlib
import secrets
from pathlib import Path

from . import authn
from .conformance import signet_probe_credentials  # T39 钉名 re-export（勿删）
from .jsonio import utc_now

PROBE_DOC_NAME = "hints.md"
PROBE_SIGT_ACTOR = "conformance-probe"
_ACCOUNTS = []


def _probe_account():
    """{user} 探测账号：直建编排账号（债务 #38① 口径随迁 signet 侧）。"""
    alias = f"conf-probe-{secrets.token_hex(4)}"
    users = authn.load_users()
    salt = secrets.token_hex(16)
    users[alias] = {
        "salt": salt,
        "password_hash": authn.password_digest(secrets.token_hex(8), salt),
        "created_at": utc_now(),
        "disabled": False,
    }
    authn.save_users(users)
    _ACCOUNTS.append(alias)
    return alias


def _doc_body(repository):
    """EP-07 等价幂等回写体（base 匹配 + 逐字节不变 → 服务端零副作用）。"""
    if not repository:
        return None
    target = Path(repository) / PROBE_DOC_NAME
    try:
        raw = target.read_bytes()
    except OSError:
        return None
    return {"base_sha256": hashlib.sha256(raw).hexdigest(), "content": raw.decode("utf-8")}


def _cleanup():
    """探测账号事后清理（原 _teardown_probe_accounts 语义随迁）。"""
    if not _ACCOUNTS:
        return
    aliases = list(_ACCOUNTS)
    _ACCOUNTS.clear()
    try:
        users = authn.load_users()
        changed = False
        for alias in aliases:
            if alias in users:
                users.pop(alias)
                changed = True
        if changed:
            authn.save_users(users)
    except Exception:  # noqa: BLE001 —— best-effort，清理失败不影响对账结论
        pass


def _user_create_body():
    """EP-02 建号探测体工厂（每凭据族重新求值）。

    旧白名单 `_probe_body` 在族循环内逐族新建 conf-probe-* 别名，四族共用同一
    具名用户会撞 admin.user_exists 400（第 2 族起）——相对存量基线即新增红（
    零回归违例），故等价体必须以工厂供，保持「一族一号」现行语义。
    """
    alias = f"conf-probe-{secrets.token_hex(4)}"
    _ACCOUNTS.append(alias)
    return {"user": alias, "password": secrets.token_hex(8)}


def signet_probe_supplies(task_id, repository):
    """signet 编排语义供给钩子（surface.probe_supplies 装载目标）。

    返回恰好 {"params","bodies","cleanup"}：params 供 {user}/{name} 占位替换
    （task_id 族由引擎从探测凭据解析，不经此面），bodies 按路径模板供白名单
    四路等价请求体（退役自引擎字面量；建号体为工厂 callable，逐族新建等价
    旧白名单），cleanup 为收尾 callable。
    """
    alias = _probe_account()
    doc = _doc_body(repository)
    bodies = {
        "/api/users": _user_create_body,
        "/api/users/{user}/password": {"password": secrets.token_hex(8)},
        "/api/tasks/{task_id}/sigt": {"actor": PROBE_SIGT_ACTOR},
    }
    if doc is not None:
        bodies["/api/docs/{name}"] = doc
    return {
        "params": {"user": alias, "name": PROBE_DOC_NAME},
        "bodies": bodies,
        "cleanup": _cleanup,
    }
