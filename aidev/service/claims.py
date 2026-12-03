from datetime import datetime, timedelta, timezone
from pathlib import Path

from .. import projects as project_store
from ..authn import mint_sigt
from ..domain import apply_claim, event_path, lease_is_active, make_event, proposal_base, task_path
from ..errors import AuthorizationError, PlatformError, NotFoundError
from ..gitrepo import commit_paths, ensure_repository
from ..jsonio import append_jsonl, new_id, read_jsonl, utc_now, write_json
from ..taskfile import read_task, write_task
from .ledger import verify_frozen_integrity
from .packages import build_task_package, stamp_events, validate_workspace_pin


def claim(workspace, actor, on_behalf_of):
    workspace = Path(workspace).resolve()
    metadata, _ = read_task(workspace / "task.md")
    if metadata.get("state") != "Ready":
        raise PlatformError("claim.not_ready", "only a Ready task can be claimed", details={"state": metadata.get("state")})
    if lease_is_active(metadata.get("lease")):
        raise PlatformError("claim.lease_active", "task already has an active lease")
    validate_workspace_pin(workspace, metadata)
    proposal_id = new_id("proposal")
    proposal = {
        "proposal_id": proposal_id,
        "task_id": metadata["task_id"],
        "operation": "claim",
        "actor": actor,
        "on_behalf_of": on_behalf_of,
        "created_at": utc_now(),
        "base": proposal_base(metadata),
        "parameters": {},
        "workspace": str(workspace),
        "local_validation": {"result": "passed", "checked_at": utc_now()},
    }
    write_json(workspace / "outbox" / f"{proposal_id}.json", proposal)
    return {"proposal_id": proposal_id, "task_id": metadata["task_id"], "authoritative": False}


def claim_authoritative(repository, task_id, actor, on_behalf_of=None):
    """同步授权模式 claim：直接改写权威账本并签发 handoff 令牌。

    用于携带凭据、不带工作区的编排请求；经典提案模式（claim）保持不变。
    允许 Ready 或 Draft（T6 编排预冻结领取：仅无工作区路径，任务进入
    In Progress 并签发 sigt；带工作区的提案式 claim 仍要求 Ready）。
    T27/REQ-3（#53）：响应在既有六键上恰增 package 一键，与 claim_with_sigt
    任务包同源同构（同一 build_task_package），T18 编排夹具直取
    package.metadata.spec_pin。
    REQ-10/修正案二：受理时记录请求体 on_behalf_of（缺省=凭据身份=签发人）
    于 task.claimed 事件——签发时钉死执行者身份；handoff_token 的 actor 恒为
    凭据身份（claim 与铸票同一动作）。
    """
    repository = ensure_repository(repository)
    path = task_path(repository, task_id)
    if not path.is_file():
        raise PlatformError("task.not_found", f"task does not exist: {task_id}")
    metadata, body = read_task(path)
    if metadata.get("state") not in ("Ready", "Draft"):
        raise PlatformError("claim.not_ready", "only a Ready or Draft task can be claimed", details={"state": metadata.get("state")})
    if lease_is_active(metadata.get("lease")):
        raise PlatformError("claim.lease_active", "task already has an active lease")
    verify_frozen_integrity(repository, metadata, actor, entrypoint="operator")
    delegate = on_behalf_of or actor
    proposal = {
        "proposal_id": new_id("proposal"),
        "task_id": task_id,
        "operation": "claim",
        "actor": actor,
        "on_behalf_of": delegate,
        "created_at": utc_now(),
        "base": proposal_base(metadata),
        "parameters": {},
        "workspace": None,
        "local_validation": {"result": "passed", "checked_at": utc_now()},
    }
    accepted_event, outcome = apply_claim(proposal, metadata, allow_draft=True)
    if accepted_event is None:
        _rejected_event, result = outcome
        raise PlatformError(result.get("code", "claim.rejected"), result.get("reason", "claim was rejected"))
    events_file = event_path(repository)
    write_task(path, metadata, body)
    append_jsonl(events_file, stamp_events(repository, [accepted_event]))
    commit = commit_paths(
        repository,
        [path.relative_to(repository), events_file.relative_to(repository)],
        f"Claim {task_id}",
    )
    return {
        "task_id": task_id,
        "state": metadata["state"],
        "lease": metadata["lease"],
        "handoff_token": mint_sigt(task_id, actor, sigt_repo_field(repository)),
        "package": build_task_package(repository, metadata, body),
        "authoritative": True,
        "commit": commit,
    }


def sigt_repo_field(repository):
    """T17：sigt 的 repo 字段记项目 project_id（逻辑 id）；仓无项目标识时（未初始化
    临时仓/兼容旧形态）回落仓路径字符串。任务解析时校验该字段与任务所属项目一致。"""
    return project_store.project_id_for_repository(repository) or str(Path(repository).resolve())


def collect_expired_leases(repository, changed_tasks, new_events):
    tasks_directory = repository / "tasks"
    if not tasks_directory.is_dir():
        return
    for path in sorted(tasks_directory.glob("*/task.md")):
        task_id = path.parent.name
        if task_id in changed_tasks:
            metadata, body = changed_tasks[task_id]
        else:
            metadata, body = read_task(path)
        lease = metadata.get("lease")
        if lease and not lease_is_active(lease):
            metadata["lease"] = None
            metadata["updated_at"] = utc_now()
            new_events.append(make_event(
                "lease.expired",
                task_id,
                lease["claimed_by"],
                metadata["owner"],
                metadata["state"],
                metadata["state"],
                proposal_id=lease.get("proposal_id"),
                payload={"lease": lease},
                entrypoint="agent",
            ))
            changed_tasks[task_id] = (metadata, body)


def last_claim_event(repository, task_id):
    """最近一次 task.claimed 事件（无记录则 None）——REQ-10 身份派生源。"""
    for event in reversed(read_jsonl(event_path(repository))):
        if event.get("task_id") == task_id and event.get("event_type") == "task.claimed":
            return event
    return None


def last_claim_delegate(repository, task_id):
    """最近一次 task.claimed 的执行者（on_behalf_of 优先，缺省 actor）——sigt 续期判定键。"""
    event = last_claim_event(repository, task_id)
    if event is None:
        return None
    return event.get("on_behalf_of") or event.get("actor")


def release_lease(repository, task_id, actor):
    """REQ-11/裁定-4（E-03）：operator 租约救济——释放活跃租约，落 lease.released
    事件（actor=操作 operator），任务租约清空。无活跃租约一律拒（lease.not_active，
    零副作用）。"""
    repository = ensure_repository(repository)
    path = task_path(repository, task_id)
    if not path.is_file():
        raise PlatformError("task.not_found", f"task does not exist: {task_id}")
    metadata, body = read_task(path)
    lease = metadata.get("lease")
    if not lease or not lease_is_active(lease):
        raise PlatformError("lease.not_active", "task has no active lease to release",
                            exit_code=3, details={"state": metadata.get("state")})
    metadata["lease"] = None
    metadata["updated_at"] = utc_now()
    event = make_event(
        "lease.released",
        task_id,
        actor,
        actor,
        metadata.get("state"),
        metadata.get("state"),
        proposal_id=lease.get("proposal_id"),
        payload={"lease": lease},
        entrypoint="operator",
    )
    events_file = event_path(repository)
    write_task(path, metadata, body)
    append_jsonl(events_file, stamp_events(repository, [event]))
    commit = commit_paths(
        repository,
        [path.relative_to(repository), events_file.relative_to(repository)],
        f"Release lease {task_id}",
    )
    return {"task_id": task_id, "lease": None, "released": True,
            "authoritative": True, "commit": commit}


def renew_lease(repository, task_id, actor):
    """REQ-11/裁定-4（E-03）：operator 租约救济——续期活跃租约（expires_at 顺延
    24h），落 lease.renewed 事件（actor=操作 operator）。无活跃租约一律拒
    （lease.not_active，零副作用）。"""
    repository = ensure_repository(repository)
    path = task_path(repository, task_id)
    if not path.is_file():
        raise PlatformError("task.not_found", f"task does not exist: {task_id}")
    metadata, body = read_task(path)
    lease = metadata.get("lease")
    if not lease or not lease_is_active(lease):
        raise PlatformError("lease.not_active", "task has no active lease to renew",
                            exit_code=3, details={"state": metadata.get("state")})
    previous_expiry = lease.get("expires_at")
    lease["expires_at"] = (datetime.now(timezone.utc) + timedelta(hours=24)).isoformat(timespec="milliseconds").replace("+00:00", "Z")
    metadata["lease"] = lease
    metadata["updated_at"] = utc_now()
    event = make_event(
        "lease.renewed",
        task_id,
        actor,
        actor,
        metadata.get("state"),
        metadata.get("state"),
        proposal_id=lease.get("proposal_id"),
        payload={"lease": lease, "previous_expires_at": previous_expiry},
        entrypoint="operator",
    )
    events_file = event_path(repository)
    write_task(path, metadata, body)
    append_jsonl(events_file, stamp_events(repository, [event]))
    commit = commit_paths(
        repository,
        [path.relative_to(repository), events_file.relative_to(repository)],
        f"Renew lease {task_id}",
    )
    return {"task_id": task_id, "lease": lease, "lease_expires_at": lease["expires_at"],
            "renewed": True, "authoritative": True, "commit": commit}


def claim_with_sigt(repository, task_id, actor, on_behalf_of=None, sigt_repo=None):
    """sigt 幂等接管 + 续期：直接改写权威账本并提交，响应携带完整任务包。

    REQ-10 收敛后只保留一条写路径——In Progress 且活跃租约且
    claimed_by==sigt.actor：
    - 委托人与最近一次 claim 一致 → 续期（lease.renewed 事件，expires_at 顺延 24h）；
    - 委托不一致 → 委托转交（新 task.claimed，执行者归因）。
    无活跃租约（Ready 无租约、Draft、Void/Done、租约过期未被清收）一律
    403 claim.not_claimed 零副作用；无租约重 claim 与 Draft 抢占两条旧路径删除。
    AC-16 委托流归因：事件 actor=签发人（问责锁定），on_behalf_of=执行者
    （请求体声明优先，缺省回落最近一次 claim 记录的 obo——凭票零登录归因）。
    T17：sigt 的 repo 字段（项目 project_id 或兼容的仓路径）必须与任务所属项目
    一致，不符即拒（403 authz.project_denied，零副作用）。
    """
    repository = ensure_repository(repository)
    if sigt_repo is not None:
        expected = {sigt_repo_field(repository), str(Path(repository).resolve())}
        if sigt_repo not in expected:
            raise AuthorizationError(
                "authz.project_denied",
                f"sigt 绑定项目 {sigt_repo} 与任务所属项目不符",
                details={"sigt_project": sigt_repo, "task_project": sigt_repo_field(repository)},
            )
    path = task_path(repository, task_id)
    if not path.is_file():
        raise PlatformError("task.not_found", f"task does not exist: {task_id}")
    metadata, body = read_task(path)
    state = metadata.get("state")
    lease = metadata.get("lease") or {}
    now = datetime.now(timezone.utc)
    events = []
    takeover = False
    verify_frozen_integrity(repository, metadata, actor, entrypoint="agent")
    if state == "In Progress" and lease_is_active(lease):
        if lease.get("claimed_by") != actor:
            raise PlatformError("claim.lease_active", "task already has an active lease held by another actor")
        if on_behalf_of is None:
            # REQ-10/修正案二：缺省回落最近一次 claim 记录的 obo（替代回落 sigt.actor）。
            claim_event = last_claim_event(repository, task_id)
            on_behalf_of = (claim_event.get("on_behalf_of") or claim_event.get("actor")) if claim_event else actor
        if last_claim_delegate(repository, task_id) != on_behalf_of:
            # 委托转交：同签发人令牌换一个执行者接管——落新的 task.claimed 事件（执行者归因）。
            takeover = True
        else:
            previous_expiry = lease.get("expires_at")
            lease["expires_at"] = (now + timedelta(hours=24)).isoformat(timespec="milliseconds").replace("+00:00", "Z")
            metadata["lease"] = lease
            metadata["updated_at"] = utc_now()
            events.append(make_event(
                "lease.renewed",
                task_id,
                actor,
                on_behalf_of,
                "In Progress",
                "In Progress",
                payload={"lease": lease, "previous_expires_at": previous_expiry},
                entrypoint="agent",
            ))
    if not events:
        if not takeover:
            raise AuthorizationError(
                "claim.not_claimed",
                "sigt 出示于无活跃租约的任务，一律拒收（无租约重 claim 与 Draft 抢占通道已删除）",
                details={"state": state},
            )
        metadata["lease"] = {
            "claimed_by": actor,
            "claimed_at": now.isoformat(timespec="milliseconds").replace("+00:00", "Z"),
            "expires_at": (now + timedelta(hours=24)).isoformat(timespec="milliseconds").replace("+00:00", "Z"),
            "proposal_id": None,
        }
        metadata["state"] = "In Progress"
        metadata["updated_at"] = utc_now()
        events.append(make_event(
            "task.claimed",
            task_id,
            actor,
            on_behalf_of,
            "In Progress",
            "In Progress",
            payload={"lease": metadata["lease"]},
            entrypoint="agent",
        ))
    write_task(path, metadata, body)
    events_file = event_path(repository)
    append_jsonl(events_file, stamp_events(repository, events))
    commit = commit_paths(
        repository,
        [path.relative_to(repository), events_file.relative_to(repository)],
        f"Reclaim {task_id}",
    )
    return {
        "task_id": task_id,
        "state": metadata["state"],
        "lease": metadata["lease"],
        "lease_expires_at": metadata["lease"]["expires_at"],
        "package": build_task_package(repository, metadata, body),
        "authoritative": True,
        "commit": commit,
    }
