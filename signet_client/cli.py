"""T21 core-modularization：CLI parser 与命令分发域（自 signet_client.py 整函数搬入）。

职责：parser_for 动词面、run 入口、dispatch_request 分发、land_after_success 投影落地。
T22/REQ-1（AC-03）：login 前先经 EP-02 核对 API 协议版本，不兼容退出 4 并提示
「不兼容」「更新」（不做客户端自动更新）；T22/REQ-2（AC-05）：工作区 sigt 自动附带
只做格式解析，验签一律服务端裁决。仅标准库，不得 import aidev。
"""

import argparse
import json
import sys
from pathlib import Path

from .credentials import (
    inspect_handoff,
    parse_sigt,
    resolve_token,
    store_client_config,
    workspace_handoff_token,
)
from .http import (
    API_VERSION,
    HTTP_EXIT_CODES,
    ClientInputError,
    ServiceUnavailable,
    emit_error,
    emit_unreachable,
    perform,
    resolve_base_url,
)
from .local_verify import run_local_verify
from .projection import handoff_claim, land_projection, pull_package
from .requests import build_request

# #64（T32）：双角色共享动词表——同一动词一处声明、两角色合并注册；后续共享
# 动词（login/sigt-reissue/health/log 及新增）只动本表，不再双分支同步。
SHARED_VERBS = {
    "login": (("user", {"required": True}), ("password", {"required": True})),
    "sigt-reissue": (("task-id", {"required": True}), ("repo", {})),
    "health": (),
    "log": (("repo", {"required": True}), ("task-id", {"required": True})),
}


def _register_shared_verbs(subparsers):
    """#64：按 SHARED_VERBS 声明为两角色合并注册同一 subparser 形貌（参数面
    与现行双分支定义一致；行为等价锚=双 CLI --help 动词集钉值 + sigt-reissue
    硬拒 --actor + T28 冻结案探针 6 复跑〔AC-01〕）。"""
    for verb, options in SHARED_VERBS.items():
        parser = subparsers.add_parser(verb)
        for name, kwargs in options:
            parser.add_argument(f"--{name}", **kwargs)


def parser_for(role):
    parser = argparse.ArgumentParser(prog=f"aidev-{role}")
    subparsers = parser.add_subparsers(dest="command", required=True)
    _register_shared_verbs(subparsers)
    if role == "operator":
        repository = subparsers.add_parser("init-repository")
        repository.add_argument("--repo")
        repository.add_argument("--actor", required=True)
        repository.add_argument("--name")
        repository.add_argument("--owner")
        task = subparsers.add_parser("init-task")
        task.add_argument("--repo")
        task.add_argument("--workspace", required=True)
        task.add_argument("--title", required=True)
        task.add_argument("--requirement", required=True)
        task.add_argument("--owner", required=True)
        task.add_argument("--actor", required=True)
        freeze = subparsers.add_parser("freeze")
        freeze.add_argument("--repo")
        freeze.add_argument("--task-id", required=True)
        freeze.add_argument("--workspace")
        freeze.add_argument("--acceptance-card", required=True)
        freeze.add_argument("--contract", required=True)
        freeze.add_argument("--mapping", required=True)
        freeze.add_argument("--operation-source")
        freeze.add_argument("--h1-actor", required=True)
        freeze.add_argument("--h2-actor", required=True)
        freeze.add_argument("--push", action="store_true")
        refreeze = subparsers.add_parser("refreeze")
        refreeze.add_argument("--repo")
        refreeze.add_argument("--task-id", required=True)
        refreeze.add_argument("--workspace")
        refreeze.add_argument("--acceptance-card", required=True)
        refreeze.add_argument("--contract", required=True)
        refreeze.add_argument("--mapping", required=True)
        refreeze.add_argument("--operation-source")
        refreeze.add_argument("--h1-actor", required=True)
        refreeze.add_argument("--h2-actor", required=True)
        refreeze.add_argument("--reason", required=True)
        refreeze.add_argument("--push", action="store_true")
        verify = subparsers.add_parser("verify")
        verify.add_argument("--repo")
        verify.add_argument("--task-id", required=True)
        verify.add_argument("--results")
        verify.add_argument("--execute", action="store_true",
                            help="本机执行冻结用例并上传结果/证据（T24/REQ-6 新语义：服务端净室已退役）")
        verify.add_argument("--evidence", action="append",
                            help="results 模式随件上传的证据文件（按 filename 与 results 引用匹配，可重复）")
        verify.add_argument("--manual-results")
        verify.add_argument("--review-report")
        verify.add_argument("--reverify", action="store_true",
                            help="已 Verified 项目任务在新 main 基点显式重跑全部验收门（源 commit 不变）")
        verify.add_argument("--conformance-surface",
                            help="运行时覆盖契约 surface 声明（JSON 字符串，kind=asgi/http）")
        verify.add_argument("--conformance-user-token",
                            help="运行时注入 user_token 探测凭据（覆盖契约 credentials 钩子产出）")
        verify.add_argument("--verifier", required=True)
        verify.add_argument("--confirmed-by", required=True)
        verify.add_argument("--push", action="store_true")
        reject = subparsers.add_parser("reject")
        reject.add_argument("--repo")
        reject.add_argument("--task-id", required=True)
        reject.add_argument("--category", choices=["implementation", "input"], required=True)
        reject.add_argument("--reason", required=True)
        reject.add_argument("--actor", required=True)
        reject.add_argument("--workspace")
        reject.add_argument("--push", action="store_true")
        close = subparsers.add_parser("close")
        close.add_argument("--repo")
        close.add_argument("--task-id", required=True)
        close.add_argument("--decision", choices=["accept", "reject"], required=True)
        close.add_argument("--actor", required=True)
        close.add_argument("--reason")
        close.add_argument("--push", action="store_true")
        close.add_argument("--ship", action="store_true", help="close 后由服务端推送已验收 merge_commit 入库（T24/REQ-7：本机零 git 副作用）")
        void = subparsers.add_parser("void")
        void.add_argument("--repo")
        void.add_argument("--task-id", required=True)
        void.add_argument("--reason", choices=["definition-defect", "cancel", "specification-invalidated"], required=True)
        void.add_argument("--actor", required=True)
        void.add_argument("--push", action="store_true")
        adjudicate = subparsers.add_parser("adjudicate")
        adjudicate.add_argument("--repo")
        adjudicate.add_argument("--task-id", required=True)
        adjudicate.add_argument("--category", choices=["implementation", "definition"], required=True)
        adjudicate.add_argument("--reason", required=True)
        adjudicate.add_argument("--actor", required=True)
        adjudicate.add_argument("--workspace")
        adjudicate.add_argument("--push", action="store_true")
        sync = subparsers.add_parser("sync")
        sync.add_argument("--repo")
        sync.add_argument("--workspace", action="append", required=True)
        sync.add_argument("--actor", required=True)
        sync.add_argument("--push", action="store_true")
        veto = subparsers.add_parser("veto")
        veto.add_argument("--repo")
        veto.add_argument("--actor", required=True)
        veto.add_argument("--task-id")
        veto.add_argument("--veto-id")
        veto.add_argument("--acceptance-card")
        veto.add_argument("--contract")
        veto.add_argument("--mapping")
        veto.add_argument("--reason")
        veto.add_argument("--self-approve-ack")
        veto.add_argument("--propose", action="store_true")
        veto.add_argument("--approve", action="store_true")
        veto.add_argument("--reject", action="store_true")
        veto.add_argument("--withdraw", action="store_true")
        veto.add_argument("--list", action="store_true")
        veto.add_argument("--push", action="store_true")
        inbox = subparsers.add_parser("inbox")
        inbox.add_argument("--repo")
        inbox.add_argument("--task-id")
        # T23/REQ-5（AC-07）：远程 operator 日常生命周期动词面——全部经授权远程
        # 通道（仅本人登录可用），随客户端 zip 同步携带。
        user_create = subparsers.add_parser("user-create")
        user_create.add_argument("--user", required=True)
        user_create.add_argument("--password", required=True)
        user_disable = subparsers.add_parser("user-disable")
        user_disable.add_argument("--user", required=True)
        user_reset = subparsers.add_parser("user-reset-password")
        user_reset.add_argument("--user", required=True)
        user_reset.add_argument("--password", required=True)
        subparsers.add_parser("user-list")
        doc_get = subparsers.add_parser("doc-get")
        doc_get.add_argument("--name", required=True)
        doc_put = subparsers.add_parser("doc-put")
        doc_put.add_argument("--name", required=True)
        doc_put.add_argument("--file", required=True)
        doc_put.add_argument("--base-sha256")
        # #76（T32）：operator 需求关账仪仗——结算门同 API（confirmed+条目
        # 覆盖率 100% 翻 closed，服务端裁决，仅本人交互登录可过）。
        requirement_closeout = subparsers.add_parser("requirement-closeout")
        requirement_closeout.add_argument("--requirement", required=True)
        requirement_closeout.add_argument("--repo")
        # REQ-11/裁定-4（E-03/§15 #22）：operator 租约救济双动词——服务端单端点
        # 动作体 POST /api/tasks/{id}/lease（release/renew），仅本人交互登录可过。
        release_lease_parser = subparsers.add_parser("release-lease")
        release_lease_parser.add_argument("--task-id", required=True)
        release_lease_parser.add_argument("--repo")
        renew_lease_parser = subparsers.add_parser("renew-lease")
        renew_lease_parser.add_argument("--task-id", required=True)
        renew_lease_parser.add_argument("--repo")
    else:
        inspect_parser = subparsers.add_parser("handoff-inspect")
        inspect_parser.add_argument("token")
        claim_parser = subparsers.add_parser("claim")
        claim_parser.add_argument("--handoff", metavar="SIGT",
                                  help="handoff 令牌会话启动：格式解析后交服务端验签裁决，幂等接管并落地任务包")
        claim_parser.add_argument("--workspace", required=True)
        claim_parser.add_argument("--actor")
        claim_parser.add_argument("--on-behalf-of")
        submit_parser = subparsers.add_parser("submit")
        submit_parser.add_argument("--workspace", required=True)
        submit_parser.add_argument("--actor")
        submit_parser.add_argument("--on-behalf-of")
        submit_parser.add_argument("--report", required=True)
        submit_parser.add_argument("--evidence", action="append", required=True)
        block_parser = subparsers.add_parser("block")
        block_parser.add_argument("--workspace", required=True)
        block_parser.add_argument("--actor")
        block_parser.add_argument("--on-behalf-of")
        block_parser.add_argument("--reason", required=True)
        block_parser.add_argument("--evidence", action="append", required=True)
        enhancement_parser = subparsers.add_parser("enhancement")
        enhancement_parser.add_argument("--workspace", required=True)
        enhancement_parser.add_argument("--actor")
        enhancement_parser.add_argument("--on-behalf-of")
        enhancement_parser.add_argument("--title", required=True)
        enhancement_parser.add_argument("--details", required=True)
        status_parser = subparsers.add_parser("status")
        status_parser.add_argument("--workspace", required=True)
        collab_send_parser = subparsers.add_parser("collab-send")
        collab_send_parser.add_argument("--workspace", required=True)
        collab_send_parser.add_argument("--actor")
        collab_send_parser.add_argument("--on-behalf-of")
        collab_send_parser.add_argument("--type", choices=["in-spec-request", "definition-doubt", "new-scope"], required=True)
        collab_send_parser.add_argument("--to-task", required=True)
        collab_send_parser.add_argument("--summary", required=True)
        collab_send_parser.add_argument("--details", required=True)
        collab_answer_parser = subparsers.add_parser("collab-answer")
        collab_answer_parser.add_argument("--workspace", required=True)
        collab_answer_parser.add_argument("--actor")
        collab_answer_parser.add_argument("--on-behalf-of")
        collab_answer_parser.add_argument("--message-id", required=True)
        collab_answer_parser.add_argument("--action", choices=["accept", "reject", "counter", "escalate", "close"], required=True)
        collab_answer_parser.add_argument("--note")
        # REQ-10 修正案二：sigt-reissue 与 operator 面同构暴露于 agent CLI——
        # #64 起由 SHARED_VERBS 合并注册；服务端仍只认本人交互登录，sigt/PAT 一律
        # 403 authz.operator_only；执行者身份由服务端按最近一次 task.claimed 记录
        # 派生，故无 --actor 参数。
    return parser

def land_after_success(role, arguments, payload, base_url, token):
    """REQ-3/AC-09：operator 侧动词成功后自行拉取任务包并落地投影——服务端已删除
    全部 client 工作区写面；--workspace 自此纯客户端本地使用。返回退出码或 None。"""
    command = arguments.command
    repo = getattr(arguments, "repo", None)

    def pull(task_id):
        return pull_package(base_url, task_id, token=token, repo=repo)

    try:
        if command == "init-task":
            workspace = getattr(arguments, "workspace", None)
            task_id = (payload.get("result") or {}).get("task_id")
            if not workspace or not task_id:
                return None
            target = Path(workspace)
            if target.exists() and any(target.iterdir()):
                raise ClientInputError("workspace.not_empty", "agent workspace must be empty")
            land_projection(target, pull(task_id), token=token, repo=repo)
            return None
        if command in ("freeze", "refreeze", "reject", "adjudicate"):
            workspace = getattr(arguments, "workspace", None)
            task_id = getattr(arguments, "task_id", None)
            if not workspace or not task_id:
                return None
            land_projection(Path(workspace), pull(task_id), token=token, repo=repo)
            return None
        if command == "sync":
            for workspace in list(getattr(arguments, "workspace", None) or []):
                tasks = []
                outbox = Path(workspace) / "outbox"
                if outbox.is_dir():
                    for path in sorted(outbox.glob("*.json")):
                        try:
                            proposal = json.loads(path.read_text(encoding="utf-8"))
                        except (OSError, ValueError):
                            continue
                        task_id = proposal.get("task_id") if isinstance(proposal, dict) else None
                        if task_id and task_id not in tasks:
                            tasks.append(task_id)
                for task_id in tasks:
                    land_projection(Path(workspace), pull(task_id), token=token, repo=repo)
            return None
    except ClientInputError as error:
        return emit_error(error.code, error.message, error.details, error.exit_code)
    return None

def dispatch_request(role, arguments, sigt, sigt_payload):
    if role == "agent" and sigt is None:
        workspace = getattr(arguments, "workspace", None)
        token = workspace_handoff_token(workspace) if workspace else None
        if token:
            sigt = token
            # T22/REQ-2（AC-05）：工作区 sigt 自动附带只做格式解析——客户端不持有
            # 服务端密钥，令牌真实性由服务端裁决（伪造/越权一律服务端 401/403）。
            sigt_payload, code, message = parse_sigt(token)
            if code:
                return emit_error(code, message + "（工作区 .signet-token 解析失败）", {}, 2)
    try:
        method, path, fields, files = build_request(role, arguments, sigt_payload)
    except ClientInputError as error:
        return emit_error(error.code, error.message, error.details, error.exit_code)
    base_url = resolve_base_url()
    token = None if arguments.command == "login" or sigt else resolve_token()
    try:
        status, payload = perform(method, base_url + path, fields=fields, files=files, role=role, token=token, sigt=sigt)
    except ServiceUnavailable as error:
        return emit_unreachable(error)
    if arguments.command == "login" and status == 200 and isinstance(payload, dict) and payload.get("ok"):
        result = payload.get("result") or {}
        store_client_config(base_url, result.get("token"), result.get("user"))
        print(json.dumps(payload, ensure_ascii=True, sort_keys=True))
        return 0
    if isinstance(payload, dict) and payload.get("ok") is True and "result" in payload:
        landing = land_after_success(role, arguments, payload, base_url, token)
        if landing is not None:
            return landing
        print(json.dumps(payload, ensure_ascii=True, sort_keys=True))
        return 0
    if isinstance(payload, dict) and payload.get("ok") is False and isinstance(payload.get("error"), dict):
        error = payload["error"]
        print(json.dumps(payload, ensure_ascii=True, sort_keys=True))
        return HTTP_EXIT_CODES.get(status, 4)
    if status == 200 and isinstance(payload, dict):
        print(json.dumps({"ok": True, "result": payload}, ensure_ascii=True, sort_keys=True))
        return 0
    error = payload.get("error") if isinstance(payload, dict) else None
    if isinstance(error, dict) and isinstance(error.get("code"), str):
        return emit_error(error["code"], error.get("message") or "", error.get("details") or {}, HTTP_EXIT_CODES.get(status, 4))
    message = json.dumps(payload, ensure_ascii=True) if payload is not None else f"HTTP {status}"
    return emit_error("request.invalid", message[:500], {}, 2 if status in (400, 409, 422) else 4)

def ensure_api_compatible():
    """REQ-1/AC-03：登录前与服务器版本接口（EP-02）核对 API 协议版本。

    服务器申报版本与客户端一致时返回 None 放行；不一致即拒绝继续：退出码
    钉 4，输出明确提示「不兼容」与「更新」。首版不做客户端自动更新
    （自更新属独立 enhancement）。
    """
    base_url = resolve_base_url()
    try:
        status, payload = perform("GET", base_url + "/api/client/version")
    except ServiceUnavailable as error:
        return emit_unreachable(error)
    result = payload.get("result") if isinstance(payload, dict) else None
    server_version = result.get("api_version") if isinstance(result, dict) else None
    if status == 200 and isinstance(server_version, int) and server_version == API_VERSION:
        return None
    if status == 200 and isinstance(server_version, int):
        code = "client.api_incompatible"
        message = (
            f"客户端与服务器 API 协议版本不兼容（客户端 {API_VERSION}，服务器 {server_version}）："
            "请更新客户端包后重试"
        )
    else:
        code = "client.version_probe_failed"
        message = f"无法核对服务器 API 协议版本（HTTP {status}）：请更新客户端包或联系平台运维"
    print(json.dumps(
        {"ok": False, "error": {"code": code, "message": message, "details": {}}},
        ensure_ascii=False,
    ))
    return 4

def _resolve_at_file(value):
    """#75（T32）：@文件间接读取——claim --handoff / handoff-inspect 的令牌参数
    前缀 @ 表示从文件读取（剥首尾空白，兼容无尾换行与 $(cat) 带尾换行两种落盘
    形态）；文件缺失/不可读给清晰客户端错误（sigt.file_missing），不得当令牌解析。"""
    if not (isinstance(value, str) and value.startswith("@")):
        return value
    path = Path(value[1:])
    try:
        return path.read_text(encoding="utf-8").strip()
    except OSError as error:
        raise ClientInputError("sigt.file_missing", f"handoff 令牌文件不存在或不可读: {path}") from error


def run(role, argv=None):
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, OSError, ValueError):
            pass
    parser = parser_for(role)
    arguments = parser.parse_args(argv)
    if arguments.command == "handoff-inspect":
        try:
            token = _resolve_at_file(arguments.token)
        except ClientInputError as error:
            return emit_error(error.code, error.message, error.details, error.exit_code)
        return inspect_handoff(token)
    if arguments.command == "login":
        incompatible = ensure_api_compatible()
        if incompatible is not None:
            return incompatible
    if role == "agent" and arguments.command == "claim" and getattr(arguments, "handoff", None):
        try:
            arguments.handoff = _resolve_at_file(arguments.handoff)
        except ClientInputError as error:
            return emit_error(error.code, error.message, error.details, error.exit_code)
        return handoff_claim(arguments)
    if role == "operator" and arguments.command == "verify" and getattr(arguments, "execute", False):
        # T24/REQ-6（AC-01）：verify --execute 语义迁移为 operator 本机执行+上传
        # （服务端 execute=true 一律 400 verify.execute_retired）。
        return run_local_verify(arguments)
    return dispatch_request(role, arguments, sigt=None, sigt_payload=None)
