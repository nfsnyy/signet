# 辅助开发平台（aidev / signet）

**[English](README.en.md)** | 中文

一套以 Git 状态仓库为权威账本的轻量人机协作开发平台：operator（人）建任务、冻结规格、sync 提案、验收关账；agent（AI）凭任务令牌（sigt）在工作区里 claim、干活、submit 提案。所有状态变更都由 operator 验证后才入账，agent 侧永远不直接改账本。

## 部署前提

- Python 3.11+。
- Git 可用且加入 PATH（状态仓账本依赖 Git 提交与哈希校验）。
- 平台服务依赖 FastAPI 与 uvicorn：`pip install -r requirements.txt`（`aidev/` 核心层仅用标准库，第三方依赖只出现在 `aidev/web/`）。
- 平台本体即本仓库；agent 工作区由客户端经任务包自动落地（`workspaces/`，gitignored），不得位于状态仓内部。

## 快速接入（新客户端三步）

1. **获取薄客户端**：匿名下载版本化 zip 包 `GET /api/client/download`（双角色 CLI 入口 + 公共客户端模块 + 空 workspaces 骨架），解压到本机任意目录。
2. **获取 skill**：从 `/guide` 页面拿到 operator/agent 两份 SKILL.md，放到本机 skills 目录。
3. **按角色取得凭据并开工**：operator 经 `/login` 页面或 CLI `login` 拿会话令牌；agent **凭票零登录**——从 operator 领到任务 sigt 后直接 `claim --handoff`，无需账号、无需 login。

## 服务启动

平台以常驻 HTTP 服务形式运行，CLI 只是薄壳客户端（参数解析 + HTTP 请求 + JSON 透传，不含业务逻辑）：

```bash
python -m aidev.web.server --port 8000                      # 零绑仓启动（新用户推荐）：启动后到 /projects 注册并切换活动项目
python -m aidev.web.server --port 8000 --repo <状态仓路径>   # 可选：绑定默认项目（老部署兼容）；代码变更重启后生效
```

- 启动**不以绑仓为前置**：无 `--repo` 启动后，按引导在 `/projects` 注册项目并切换活动项目即可开工——省略 `repo` 的请求按定稿优先级解析（REQ-11）：显式 `repo` 参数 > sigt 的 repo 声明（凭票请求）> 会话**活动项目**（注册表克隆）> 绑定仓，或按任务 id 在注册表内全局检索（带项目边界）；未绑定宿主无 sigt.repo 且无活动项目时报引导性错误 `repo.no_active_project`。`--repo` 启动参数（或 `SIGNET_STATE_REPO` 环境变量）为**可选**便利项：绑定默认项目的状态仓（无类型语义的「默认项目指针」），老部署兼容；请求带显式 `repo=<project_id>` 时尊重请求，未绑定宿主上显式路径形态 repo 维持老部署本地仓直用语义。注册项目支持远端 URL 与本地路径形态；读路径零网络——页面数据为本地克隆现状，「同步项目」动作（项目页按钮或 `POST /api/projects/{pid}/sync`）显式与远端对齐，上次同步时间见项目详情；顶栏切换器可清除活动项目（清除后省略 repo 回退绑定/引导语义）。平台仓代码变更后**必须重启服务**才生效。
- `SIGNET_PLATFORM_REPO` 与绑定无关：仅供 runner/CLI 定位**被测代码**（平台仓工作副本），服务端不把它当状态仓。
- 存活探针：`GET /api/health` 返回 `{"status": "ok"}`，公开无鉴权。
- 除 `/api/health`、`/api/login`、`/guide`、规范/客户端下载等匿名面外，全部 `/api/*` 端点一律要求凭据：无凭据/坏凭据返回 401 JSON。凭据形态三选一：`Authorization: Bearer` 会话令牌、Bearer PAT（`pat-` 前缀）、sigt 能力令牌（任务绑定面）。
- 全部 API 响应统一信封：`{"ok": true, "result": ...}` 或 `{"ok": false, "error": {"code", "message", "details"}}`。
- 全动词端点见仓库根 `api-catalog.json`；服务同时提供 `/openapi.json`。

## 登录与凭据

- **账号存储**：服务端数据目录 `~/.signet/`（不进 git）持有 `users.json`（PBKDF2 口令散列）、`server-secret`（HMAC 密钥，0600，惰性生成）、`pats.json`（PAT 吊销表）与 `service-audit.jsonl`（管理审计，追加写）。新建账号下一次登录即认可，无需重启。
- **会话令牌**：CLI `login` 成功后写入 `~/.signet/client.json`，此后 CLI 动词自动以 Bearer 携带；浏览器登录持有 HttpOnly + SameSite=Lax cookie。会话存内存表，**服务重启即失效**。
- **PAT（个人访问令牌）**：`pat-<b64url(json{v,user,scope,obo,exp[,project_id]})>-<hmac256-32hex>`，与会话同构的能力令牌。签发面：页面 `/settings/pats` 或 `POST /api/pats`（可选 scope 能力集、obo 执行者标签、过期时刻、项目绑定）；吊销 `POST /api/pats/{pat_id}/revoke` 立即生效。PAT 无状态签名，**服务重启不失效**；带 scope 的端点会校验 `authz.pat_scope_denied`。
- **身份归因（REQ-10/T28 后语义）**：`actor` 由凭据决定（请求体不采纳）；`on_behalf_of` **记录请求体声明**（钉执行者标签），缺省回落本机登录缓存身份——凭票零登录会话**务必显式传** `--on-behalf-of`，否则共享 HOME 下会串身份。事件链归因以这两条为准。
- **sigt（任务能力令牌）**：`sigt-<b64url(json{v,task,actor,repo})>-<hmac256-32hex>`；权威 claim 的响应经 `handoff_token` 字段当场签发，重发走 `sigt-reissue`（执行者身份服务端派生自最近一次 claim 记录，无自由 `--actor`）。agent 全程**凭票零登录**；sigt 只做 claim 之后的操作（续租/submit/sync/证据），无活跃租约一律 403。`aidev-agent.py handoff-inspect <令牌>` 纯本地解析展示（未验签标注，真实性由服务端裁决）。
- **REQ-10 安全模型**：权威 claim 是人的动作——只接受人本人授权主体（owner/operator 交互会话或其 PAT），编排账号标签（`agent-*`/`spec-*` 前缀）一律 403 `authz.claim_human_only`；sigt 是 claim 的产物，身份一律从 claim 记录派生。
- **身份锁定**：签名伪造或篡改一律 401；sigt 调 operator 面端点一律 403；sigt 任务与路径 task_id 不一致一律 403。

### 凭据纪律

- CLI 令牌、PAT、会话 cookie 与 sigt 只在本机本工作区内使用，**永不外发**（不贴进聊天、不进 git、不写进交付物）。
- 派活卡只写 sigt **文件路径**（`workspaces/<任务>/.sigt-<执行者>.txt`），卡面禁止出现令牌本体；`claim --handoff`/`handoff-inspect` 收 `@<文件>` 间接或令牌本体，不收裸路径。
- `server-secret`、`users.json`、`pats.json` 只存在于服务端数据目录，绝不进入 git。

## CLI 入口

仓库根目录三个入口脚本，动词面严格划分、互不越权：

- `python aidev-agent.py <动词>` —— **agent 面**：`status` / `log` / `health`（只读），`claim` / `submit` / `block` / `enhancement` / `collab-send` / `collab-answer` / `sigt-reissue`（写操作，经 sigt 或 outbox 提案通道），`handoff-inspect`（本地验签/解析），`login`（兼容入口；零登录单轨下不需要）。
- `python aidev-operator.py <动词>` —— **operator 面**：`login` / `init-repository` / `init-task` / `freeze` / `refreeze` / `sync` / `verify` / `reject` / `close` / `void` / `adjudicate` / `veto` / `inbox` / `log` / `health` / `sigt-reissue` / `doc-get` / `doc-put` / `user-create` / `user-disable` / `user-reset-password` / `user-list` / `requirement-closeout`。
- `python aidev-admin.py <动词>` —— **管理面**（本机）：`create-user` / `disable-user` / `reset-password` / `list-users`。

CLI 以如下顺序确定服务地址：

1. 环境变量 `SIGNET_BASE_URL`（如 `http://127.0.0.1:8000`）。
2. `~/.signet/client.json` 中的 `base_url`。
3. 默认 `http://127.0.0.1:8000`。

`--repo` 参数只接受**逻辑 project_id** 或省略——省略按定稿优先级解析（REQ-11）：sigt 的 repo 声明（凭票请求）> 会话活动项目 > 服务端绑定仓（未绑定宿主两皆无时报引导性错误 `repo.no_active_project`）；绑定宿主上文件系统路径形态一律 400 `repo.invalid_identifier`，未绑定宿主维持老部署本地仓直用。operator 租约救济双动词 `release-lease`/`renew-lease`（REQ-11）经单端点动作体 `POST /api/tasks/{id}/lease`（release 落 lease.released、renew 落 lease.renewed 顺延 24h，仅本人交互登录）。

## 任务生命周期

```text
init-task（Draft）→ operator 权威 claim（铸票 sigt）→ 派活卡 → agent claim --handoff（零登录）
  → 起草三件套 submit → operator 对账/裁决 → owner 签署 → freeze（三件套钉扎）
  → 实现 submit → operator 对账 → 冻结用例本机净室执行 → 人工项走查 → verify
  → close --accept --ship（服务端推送入库）
```

- **三件套**：task-draft.md + acceptance-card.json + contract.json + mapping.json，随 freeze 内容寻址钉扎（逐件 sha256 校验）。
- **verify 双形态**：`--execute` 本机净室执行冻结用例（临时执行目录 + allowed_env 白名单环境 + 自建被测实例，服务端净室已退役）；`--results` 上传 operator 亲跑的结果文档与证据（逐件 sha256）。safety-veto 案随附 operator 亲跑 manual_rerun。
- **close --ship**：已验收任务由服务端 clone 合入目标分支并推送（builtin 项目无 code_repo 时走带外落地，shipped `commit_hash=null` 范式）。
- **需求收口**：`requirement-closeout`（CLI/页面同门）——status=confirmed 且条目覆盖率 100% 时翻 closed，落 `requirement.closed` 事件（逐条清单）。

## 状态仓与提交协议

- **权威副本在远端**：任务状态账本是一个 Git 仓库，权威状态以服务端绑定仓为准；各工作区里的 `task.md` 等文件只是账本的投影，可能滞后。
- **agent 动作 = 提案 → sync 验证入库**：agent 写操作只生成 outbox 提案；operator `sync` 校验规格 pin、租约归属与状态前置后事件入库。enhancement 提案受理窗口=登记时任务 In Progress 且 sync 时任务未飞（In Progress/Implemented）。携带凭据的权威 claim 由服务端同步执行（立即生效并签发 sigt），不经 outbox。
- **工具永不全量 add**：`sync` 等命令只提交已登记提案文件与规定路径，绝不 `git add -A`。

## 多项目（单实例）/ Multi-Project

- **项目页 `/projects`**：项目注册（name + state_repo 账本仓 + code_repo 被开发代码仓 + ship 推送凭据；state_repo/code_repo 支持远端 URL 与本地路径形态；state_repo 须为无账本仓——含 project.json 的既有账本仓硬拒 project.existing_ledger，迁移走专门通道）、凭据管理、停用/启用、**同步项目**（`/projects/{pid}/sync`，显式与远端对齐）、**顶栏活动项目切换器**（`/projects/{pid}/switch`，可清除活动项目）。注册与配置**只认本人登录**（页面表单或 `POST /api/projects`）。
- **定位语义**：显式 `repo=<project_id>` 直达该项目；省略 repo 时先活动/绑定仓，再按任务 id 检索注册表内服务端克隆。项目边界恒生效：PAT 仅限其绑定项目（跨项目 403 `authz.project_denied`），停用项目一律 409 `project.disabled`。
- **服务端持有**：注册表 `~/.signet/projects.json` + 每项目状态仓克隆 `~/.signet/clones/` + code 凭据（GIT_ASKPASS 衍生，fail-closed）。
- `init-repository` 是低层建账本动词（T0 期语义）；新项目的正路是项目页注册。

## 适用范围与威胁模型

- **适用范围**：单人 operator 的本地信任域——同一台机器上，operator 与若干 agent 协作完成开发任务；**多项目=单实例注册表分流**（见下节），不限端口数。
- **身份与授权**：登录账号签发会话令牌与 PAT，sigt 以 HMAC 绑定任务与 actor，事件归因以凭据身份为准；签名伪造或篡改 401，越权 403。
- **不防恶意本机用户**：协议防误操作、凭据伪造与流程绕过；拿到 `~/.signet/` 与本机账号口令的本机用户等同于该用户本人。接入网络或多人共用前，需叠加 HTTPS 反向代理与更细粒度权限（PAT scope 已是第一步）。

## 环境自检

`python scripts/check_env.py` 输出本机环境摘要（JSON）：Python 版本、Git 版本、仓库根 `project.json` 中的 `project_id`。`--require-version X.Y` 可要求最低 Python 版本。仓库根定位顺序：`SIGNET_PLATFORM_REPO` 优先，否则取脚本所在仓库根。
