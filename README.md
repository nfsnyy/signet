# 辅助开发平台（aidev / signet）

一套以 Git 状态仓库为权威账本的轻量人机协作开发平台：operator（人）建任务、冻结规格、sync 提案、验收关账；agent（AI）凭任务令牌（sigt）在工作区里 claim、干活、submit 提案。所有状态变更都由 operator 验证后才入账，agent 侧永远不直接改账本。

A lightweight human-AI collaborative development platform backed by a Git state repository as the authoritative ledger: the operator (human) creates tasks, freezes specs, syncs proposals, verifies and closes out; agents work in workspaces against per-task capability tokens (sigt) — claiming, implementing, and submitting proposals. No state change enters the ledger without operator verification; agents never write the ledger directly.

## 部署前提 / Prerequisites

- Python 3.11+。
- Git 可用且加入 PATH（状态仓账本依赖 Git 提交与哈希校验）。/ Git available on PATH (the ledger relies on Git commits and hash checks).
- 平台服务依赖 FastAPI 与 uvicorn：`pip install -r requirements.txt`（`aidev/` 核心层仅用标准库，第三方依赖只出现在 `aidev/web/`）。/ The service needs FastAPI and uvicorn: `pip install -r requirements.txt` (the `aidev/` core is stdlib-only; third-party deps live in `aidev/web/` only).
- 平台本体即本仓库；agent 工作区由客户端经任务包自动落地（`workspaces/`，gitignored），不得位于状态仓内部。/ The platform is this repo itself; agent workspaces are materialized from task packages (under `workspaces/`, gitignored) and must not live inside the state repository.

## 快速接入（新客户端三步）/ Quick Start (three steps for a new client)

1. **获取薄客户端**：匿名下载版本化 zip 包 `GET /api/client/download`（双角色 CLI 入口 + 公共客户端模块 + 空 workspaces 骨架），解压到本机任意目录。/ **Get the thin client**: anonymously download the versioned zip at `GET /api/client/download` (both-role CLI entry points + shared client modules + empty workspace skeleton) and unzip it anywhere.
2. **获取 skill**：从 `/guide` 页面拿到 operator/agent 两份 SKILL.md，放到本机 skills 目录。/ **Get the skills**: fetch the operator/agent SKILL.md from the `/guide` page into your local skills directory.
3. **按角色取得凭据并开工**：operator 经 `/login` 页面或 CLI `login` 拿会话令牌；agent **凭票零登录**——从 operator 领到任务 sigt 后直接 `claim --handoff`，无需账号、无需 login。/ **Get credentials by role and start**: the operator logs in via `/login` or CLI `login` for a session token; agents are **zero-login by token** — receive a task sigt from the operator and run `claim --handoff` directly, no account or login needed.

## 服务启动 / Service Startup

平台以常驻 HTTP 服务形式运行，CLI 只是薄壳客户端（参数解析 + HTTP 请求 + JSON 透传，不含业务逻辑）：/ The platform runs as a persistent HTTP service; the CLIs are thin shells (argument parsing + HTTP + JSON passthrough, no business logic):

```bash
python -m aidev.web.server --port 8000 --repo <状态仓路径>   # 显式绑仓，重启后代码变更才生效
python -m aidev.web.server --host 127.0.0.1 --port 8000
```

- 服务用 `--repo` 启动参数（或 `SIGNET_STATE_REPO` 环境变量）**显式绑定**权威状态仓；请求带显式 `repo`（逻辑 project_id）时尊重请求，否则落到绑定仓。平台仓代码变更后**必须重启服务**才生效。/ The service binds the authoritative state repo explicitly via `--repo` (or `SIGNET_STATE_REPO`); requests carrying an explicit `repo` (logical project_id) take precedence. **Restart the service after any platform code change** — code loads at startup only.
- `SIGNET_PLATFORM_REPO` 与绑定无关：仅供 runner/CLI 定位**被测代码**（平台仓工作副本），服务端不把它当状态仓。/ `SIGNET_PLATFORM_REPO` is unrelated to binding: it only helps the runner/CLI locate the **code under test** (platform repo working copy); the server never treats it as the state repo.
- 存活探针：`GET /api/health` 返回 `{"status": "ok"}`，公开无鉴权。/ Liveness probe: `GET /api/health` returns `{"status": "ok"}`, anonymous.
- 除 `/api/health`、`/api/login`、`/guide`、规范/客户端下载等匿名面外，全部 `/api/*` 端点一律要求凭据：无凭据/坏凭据返回 401 JSON。凭据形态三选一：`Authorization: Bearer` 会话令牌、Bearer PAT（`pat-` 前缀）、sigt 能力令牌（任务绑定面）。/ Except anonymous surfaces (`/api/health`, `/api/login`, `/guide`, norms/client download), all `/api/*` endpoints require credentials — missing/bad credentials get a 401 JSON. Three credential forms: `Authorization: Bearer` session token, Bearer PAT (`pat-` prefix), or a sigt capability token (task-scoped).
- 全部 API 响应统一信封：`{"ok": true, "result": ...}` 或 `{"ok": false, "error": {"code", "message", "details"}}`。/ All API responses use one envelope: `{"ok": true, "result": ...}` or `{"ok": false, "error": {"code", "message", "details"}}`.
- 全动词端点见仓库根 `api-catalog.json`；服务同时提供 `/openapi.json`。/ See `api-catalog.json` at the repo root for all verb endpoints; `/openapi.json` is also served.

## 登录与凭据 / Authentication & Credentials

- **账号存储**：服务端数据目录 `~/.signet/`（不进 git）持有 `users.json`（PBKDF2 口令散列）、`server-secret`（HMAC 密钥，0600，惰性生成）、`pats.json`（PAT 吊销表）与 `service-audit.jsonl`（管理审计，追加写）。新建账号下一次登录即认可，无需重启。/ **Account store**: the server data dir `~/.signet/` (never in git) holds `users.json` (PBKDF2 password hashes), `server-secret` (HMAC key, 0600, lazily created), `pats.json` (PAT revocation list) and `service-audit.jsonl` (admin audit, append-only). New accounts are valid on next login; no restart needed.
- **会话令牌**：CLI `login` 成功后写入 `~/.signet/client.json`，此后 CLI 动词自动以 Bearer 携带；浏览器登录持有 HttpOnly + SameSite=Lax cookie。会话存内存表，**服务重启即失效**。/ **Session tokens**: CLI `login` writes `~/.signet/client.json`; subsequent verbs carry it as Bearer automatically. Browser login holds an HttpOnly + SameSite=Lax cookie. Sessions live in an in-memory table and **die on service restart**.
- **PAT（个人访问令牌）**：`pat-<b64url(json{v,user,scope,obo,exp[,project_id]})>-<hmac256-32hex>`，与会话同构的能力令牌。签发面：页面 `/settings/pats` 或 `POST /api/pats`（可选 scope 能力集、obo 执行者标签、过期时刻、项目绑定）；吊销 `POST /api/pats/{pat_id}/revoke` 立即生效。PAT 无状态签名，**服务重启不失效**；带 scope 的端点会校验 `authz.pat_scope_denied`。/ **PATs (personal access tokens)**: `pat-<b64url(json{v,user,scope,obo,exp[,project_id]})>-<hmac256-32hex>` — capability tokens isomorphic to sessions. Issue via the `/settings/pats` page or `POST /api/pats` (optional scope set, obo executor label, expiry, project binding); revoke via `POST /api/pats/{pat_id}/revoke` (instant). PATs are statelessly signed and **survive service restarts**; scope-gated endpoints enforce `authz.pat_scope_denied`.
- **身份归因（REQ-10/T28 后语义）**：`actor` 由凭据决定（请求体不采纳）；`on_behalf_of` **记录请求体声明**（钉执行者标签），缺省回落本机登录缓存身份——凭票零登录会话**务必显式传** `--on-behalf-of`，否则共享 HOME 下会串身份。事件链归因以这两条为准。/ **Attribution (post REQ-10/T28)**: `actor` is determined by the credential (request body ignored); `on_behalf_of` **records the request body's declaration** (executor label), falling back to the local login cache when absent — zero-login token sessions **must pass** `--on_behalf_of` explicitly, or a shared HOME silently cross-contaminates identity. The event chain attributes by these two fields.
- **sigt（任务能力令牌）**：`sigt-<b64url(json{v,task,actor,repo})>-<hmac256-32hex>`；权威 claim 的响应经 `handoff_token` 字段当场签发，重发走 `sigt-reissue`（执行者身份服务端派生自最近一次 claim 记录，无自由 `--actor`）。agent 全程**凭票零登录**；sigt 只做 claim 之后的操作（续租/submit/sync/证据），无活跃租约一律 403。`aidev-agent.py handoff-inspect <令牌>` 纯本地解析展示（未验签标注，真实性由服务端裁决）。/ **sigt (task capability token)**: `sigt-<b64url(json{v,task,actor,repo})>-<hmac256-32hex>`; an authoritative claim issues it in the `handoff_token` response, reissue goes through `sigt-reissue` (executor derived server-side from the latest claim record, no free `--actor`). Agents run **zero-login by token** throughout; sigts only operate after a claim (renew/submit/sync/evidence) — without an active lease, 403. `aidev-agent.py handoff-inspect <token>` parses locally (unverified flag; the server decides truth).
- **REQ-10 安全模型**：权威 claim 是人的动作——只接受人本人授权主体（owner/operator 交互会话或其 PAT），编排账号标签（`agent-*`/`spec-*` 前缀）一律 403 `authz.claim_human_only`；sigt 是 claim 的产物，身份一律从 claim 记录派生。/ **REQ-10 security model**: authoritative claim is a human action — only human principals (owner/operator interactive sessions or their PATs) are accepted; orchestration account labels (`agent-*`/`spec-*` prefixes) get 403 `authz.claim_human_only`. A sigt is a product of a claim; its identity is always derived from the claim record.
- **身份锁定**：签名伪造或篡改一律 401；sigt 调 operator 面端点一律 403；sigt 任务与路径 task_id 不一致一律 403。/ **Identity lock**: forged or tampered signatures always 401; sigts calling operator-facing endpoints always 403; sigt task vs path task_id mismatch always 403.

### 凭据纪律 / Credential Discipline

- CLI 令牌、PAT、会话 cookie 与 sigt 只在本机本工作区内使用，**永不外发**（不贴进聊天、不进 git、不写进交付物）。/ CLI tokens, PATs, session cookies and sigts are used only on the local machine in the local workspace — **never sent anywhere else** (no chat pasting, no git, no deliverables).
- 派活卡只写 sigt **文件路径**（`workspaces/<任务>/.sigt-<执行者>.txt`），卡面禁止出现令牌本体；`claim --handoff`/`handoff-inspect` 收 `@<文件>` 间接或令牌本体，不收裸路径。/ Dispatch cards carry only the sigt **file path**; the token itself never appears on the card. `claim --handoff`/`handoff-inspect` accept `@<file>` indirection or the raw token, never a bare path.
- `server-secret`、`users.json`、`pats.json` 只存在于服务端数据目录，绝不进入 git。/ `server-secret`, `users.json` and `pats.json` live only in the server data dir and never enter git.

## CLI 入口 / CLI Entry Points

仓库根目录三个入口脚本，动词面严格划分、互不越权：/ Three entry scripts at the repo root with strictly separated verb surfaces:

- `python aidev-agent.py <动词>` —— **agent 面**：`status` / `log` / `health`（只读），`claim` / `submit` / `block` / `enhancement` / `collab-send` / `collab-answer` / `sigt-reissue`（写操作，经 sigt 或 outbox 提案通道），`handoff-inspect`（本地验签/解析），`login`（兼容入口；零登录单轨下不需要）。/ **agent side**: `status` / `log` / `health` (read-only), `claim` / `submit` / `block` / `enhancement` / `collab-send` / `collab-answer` / `sigt-reissue` (writes, via sigt or outbox proposals), `handoff-inspect` (local parse/verify), `login` (compatibility; unnecessary on the zero-login track).
- `python aidev-operator.py <动词>` —— **operator 面**：`login` / `init-repository` / `init-task` / `freeze` / `refreeze` / `sync` / `verify` / `reject` / `close` / `void` / `adjudicate` / `veto` / `inbox` / `log` / `health` / `sigt-reissue` / `doc-get` / `doc-put` / `user-create` / `user-disable` / `user-reset-password` / `user-list` / `requirement-closeout`。/ **operator side**: `login` / `init-repository` / `init-task` / `freeze` / `refreeze` / `sync` / `verify` / `reject` / `close` / `void` / `adjudicate` / `veto` / `inbox` / `log` / `health` / `sigt-reissue` / `doc-get` / `doc-put` / `user-create` / `user-disable` / `user-reset-password` / `user-list` / `requirement-closeout`.
- `python aidev-admin.py <动词>` —— **管理面**（本机）：`create-user` / `disable-user` / `reset-password` / `list-users`。/ **admin side** (local machine): `create-user` / `disable-user` / `reset-password` / `list-users`.

CLI 以如下顺序确定服务地址：/ The CLI resolves the service address in this order:

1. 环境变量 `SIGNET_BASE_URL`（如 `http://127.0.0.1:8000`）。/ Env var `SIGNET_BASE_URL`.
2. `~/.signet/client.json` 中的 `base_url`。/ `base_url` in `~/.signet/client.json`.
3. 默认 `http://127.0.0.1:8000`。/ Default `http://127.0.0.1:8000`.

`--repo` 参数只接受**逻辑 project_id** 或省略（省略落服务端绑定仓）；文件系统路径形态一律 400 `repo.invalid_identifier`。/ The `--repo` argument accepts only a **logical project_id** or omission (omission falls to the server-bound repo); filesystem path forms get 400 `repo.invalid_identifier`.

## 任务生命周期 / Task Lifecycle

```text
init-task（Draft）→ operator 权威 claim（铸票 sigt）→ 派活卡 → agent claim --handoff（零登录）
  → 起草三件套 submit → operator 对账/裁决 → owner 签署 → freeze（三件套钉扎）
  → 实现 submit → operator 对账 → 冻结用例本机净室执行 → 人工项走查 → verify
  → close --accept --ship（服务端推送入库）
```

- **三件套**：task-draft.md + acceptance-card.json + contract.json + mapping.json，随 freeze 内容寻址钉扎（逐件 sha256 校验）。/ **The spec trio**: task-draft.md + acceptance-card.json + contract.json + mapping.json, content-addressed and pinned at freeze (per-file sha256 checks).
- **verify 双形态**：`--execute` 本机净室执行冻结用例（临时执行目录 + allowed_env 白名单环境 + 自建被测实例，服务端净室已退役）；`--results` 上传 operator 亲跑的结果文档与证据（逐件 sha256）。safety-veto 案随附 operator 亲跑 manual_rerun。/ **verify dual mode**: `--execute` runs frozen cases in a local cleanroom (temp exec dir + `allowed_env` whitelist + self-spawned instances; the server-side cleanroom was retired); `--results` uploads operator-run result documents and evidence (per-file sha256). safety-veto cases require an operator-rerun `manual_rerun`.
- **close --ship**：已验收任务由服务端 clone 合入目标分支并推送（builtin 项目无 code_repo 时走带外落地，shipped `commit_hash=null` 范式）。/ **close --ship**: verified tasks are merged and pushed by the server-side clone (builtin projects without a `code_repo` land out-of-band, the shipped `commit_hash=null` pattern).
- **需求收口**：`requirement-closeout`（CLI/页面同门）——status=confirmed 且条目覆盖率 100% 时翻 closed，落 `requirement.closed` 事件（逐条清单）。/ **Requirement closeout**: `requirement-closeout` (CLI/page) — flips a requirement to `closed` when status is `confirmed` and entry coverage is 100%, recording a `requirement.closed` event with the entry list.

## 状态仓与提交协议 / State Repo & Commit Protocol

- **权威副本在远端**：任务状态账本是一个 Git 仓库，权威状态以服务端绑定仓为准；各工作区里的 `task.md` 等文件只是账本的投影，可能滞后。/ **The authoritative copy is remote**: the task ledger is a Git repository; the server-bound repo is authoritative, and workspace `task.md` files are projections that may lag.
- **agent 动作 = 提案 → sync 验证入库**：agent 写操作只生成 outbox 提案；operator `sync` 校验规格 pin、租约归属与状态前置后事件入库。enhancement 提案受理窗口=登记时任务 In Progress 且 sync 时任务未飞（In Progress/Implemented）。携带凭据的权威 claim 由服务端同步执行（立即生效并签发 sigt），不经 outbox。/ **Agent action = proposal → sync verification**: agent writes only create outbox proposals; operator `sync` validates spec pins, lease ownership and state preconditions before ledger events. Enhancement acceptance window: task In Progress at registration and not flown at sync (In Progress/Implemented). Credential-bearing authoritative claims execute synchronously server-side (immediate effect + sigt issuance), bypassing outbox.
- **工具永不全量 add**：`sync` 等命令只提交已登记提案文件与规定路径，绝不 `git add -A`。/ **Never bulk-add**: `sync` and friends commit only registered proposal files and declared paths — never `git add -A`.

## 适用范围与威胁模型 / Scope & Threat Model

- **适用范围**：单人 operator 的本地信任域——同一台机器上，operator 与若干 agent 协作完成开发任务；多项目=多状态仓实例（不同端口各绑一仓）。/ **Scope**: a single-operator local trust domain — one machine, an operator plus several agents; multiple projects = multiple state-repo instances (one port-bound server each).
- **身份与授权**：登录账号签发会话令牌与 PAT，sigt 以 HMAC 绑定任务与 actor，事件归因以凭据身份为准；签名伪造或篡改 401，越权 403。/ **Identity & authorization**: accounts issue session tokens and PATs; sigts bind task and actor via HMAC; the event chain attributes by credential identity; forged/tampered signatures 401, overreach 403.
- **不防恶意本机用户**：协议防误操作、凭据伪造与流程绕过；拿到 `~/.signet/` 与本机账号口令的本机用户等同于该用户本人。接入网络或多人共用前，需叠加 HTTPS 反向代理与更细粒度权限（PAT scope 已是第一步）。/ **Not hostile-local-user resistant**: the protocol guards against misuse, credential forgery and process bypass; a local user with `~/.signet/` and an account password *is* that user. Before network exposure or multi-user sharing, add an HTTPS reverse proxy and finer-grained permissions (PAT scopes are the first step).

## 环境自检 / Environment Check

`python scripts/check_env.py` 输出本机环境摘要（JSON）：Python 版本、Git 版本、仓库根 `project.json` 中的 `project_id`。`--require-version X.Y` 可要求最低 Python 版本。仓库根定位顺序：`SIGNET_PLATFORM_REPO` 优先，否则取脚本所在仓库根。/ `python scripts/check_env.py` prints a local environment summary (JSON): Python version, Git version, and the `project_id` from `project.json`. `--require-version X.Y` enforces a minimum Python. Repo root resolution: `SIGNET_PLATFORM_REPO` first, else the script's repo root.
