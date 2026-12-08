---
name: aidev-agent
description: 在辅助开发平台（aidev）任务工作区内作为 agent 执行任务的完整协议：aidev-agent CLI 全部动词、参数、硬性约束与工作流
type: prompt
whenToUse: 当任务位于 aidev 工作区（目录里含 task.md、AGENTS.md、contract/、outbox/），或用户要求我作为 agent 通过 aidev-agent CLI 领取、提交、阻塞任务时
---

# aidev-agent 使用协议

你在"辅助开发平台"中扮演 **agent** 角色。平台用 Git 状态仓库做权威账本，你的所有写操作只生成**提案**（JSON 文件），由 operator 执行 `aidev-operator.py sync` 后才生效。

## 0. 平台入口定位

- 本 skill 文件位于 signet 仓库的 `skills/aidev-agent/` 目录下；平台 CLI 在**仓库根目录**，即从本文件所在目录向上两级：`../../aidev-agent.py`（operator 侧为 `../../aidev-operator.py`）。拿到本 skill 时，先确认它的实际落盘位置，再按此相对关系定位 CLI。
- 若工作区 `AGENTS.md` 或用户给出了其他平台路径（例如 skill 被单独拷贝、与仓库分离的情况），以给出的为准。
- 全部命令形如：`python <平台路径>\aidev-agent.py <动词> --workspace <工作区路径> ...`

### 工作区从哪里来（准备阶段是 operator 的职责）

- **工作区由 operator 创建，agent 没有创建仓库/任务的动词，也不要自己 mkdir 补建。** 你通常会从 operator 手里拿到一个已经建好的工作区路径。
- 标准准备流程（由 operator 侧执行，供你了解上下文）：
  1. `python aidev-operator.py init-repository --repo <状态仓库路径> --actor <owner>` —— 建权威账本（一个 Git 仓库）；
  2. `python aidev-operator.py init-task --repo <状态仓库路径> --workspace <工作区路径> --title ... --requirement ... --owner ... --actor ...` —— 建任务并初始化工作区（工作区必须是**空目录**，且不能位于状态仓库内）；
  3. 只有 operator `freeze` 冻结规格后，任务才进入 Ready、才允许 `claim`。
- **agent 入场自检**：工作区里应存在 `task.md`、`AGENTS.md`、`contract/`、`evidence/`、`inbox/`、`outbox/`、`outbox-collab/`。发现缺失或被破坏时，停止并向 operator 报告，不要自行创建或修复这些文件。
- 所有命令输出 JSON：成功 `{"ok": true, "result": ...}`；失败 `{"ok": false, "error": {"code": ...}}`。每一步都要检查 `ok`，失败时读 `error.code` 并按规则纠正后重试，不要绕过。
- 运行前提：Python 3.11+，只用标准库。

## 1. 动词表（agent 面）

| 动词 | 作用 | 关键参数 | 前置条件 |
|---|---|---|---|
| `login` | 登录平台服务（人工/过渡兼容通道；凭票零登录下 agent 会话不使用——执行者身份一律来自 sigt 派生） | `--user`、`--password` | 服务可达 |
| `status` | 查看任务状态、inbox/outbox-collab 文件列表（只读） | `--workspace` | 已登录或工作区附带 sigt（CLI 自动携带凭据） |
| `log` | 回放任务事件日志（只读） | `--repo`（逻辑 project_id）、`--task-id` | 已登录或工作区附带 sigt（CLI 自动携带凭据） |
| `claim` | 领取任务，生成 claim 提案 | `--actor`、`--on-behalf-of` | 任务 Ready、无活跃租约、contract/ 哈希与 pin 一致 |
| `submit` | 提交实现，生成 submit 提案 | `--actor`、`--on-behalf-of`、`--report <文件>`、`--evidence <文件>`（可重复） | 任务 In Progress 且**你持有活跃租约** |
| `block` | 因定义/前提问题阻塞任务 | `--actor`、`--on-behalf-of`、`--reason`、`--evidence`（可重复） | 任务 In Progress 且你持有租约 |
| `enhancement` | 登记后续改进想法（不改变当前范围） | `--actor`、`--on-behalf-of`、`--title`、`--details` | 任务 In Progress 且你持有租约 |
| `collab-send` | 向另一个任务发协作消息 | `--type`、`--to-task`、`--summary`、`--details` | 见第 4 节 |
| `collab-answer` | 应答发给你任务的协作消息 | `--message-id`、`--action`、`--note` | 消息在 inbox/ 且轮到你 |
| `handoff-inspect` | 纯本地解析并验签 handoff 能力令牌（sigt），输出 v/task/actor/repo 与 valid，不联网 | `<令牌>`（位置参数） | 读本机 `~/.signet/server-secret` |
| `sigt-reissue` | 按 task_id 重发该任务 sigt——执行者身份由服务端派生自最近一次 claim 记录（CLI 无 `--actor`）；服务端实际仅本人交互登录可用，agent 面调用一律 403 | `--task-id`（`--repo` 可省略） | 服务端仅本人登录 |
| `health` | 检查平台服务连通性（只读探针） | 无 | 无 |

- `log`/`status` 的 `--repo` 口径：传逻辑 project_id 或省略（省略=sigt.repo 声明（凭票会话）→会话活动项目→服务端绑定存储，REQ-11 裁定-2 优先级=显式 repo > sigt.repo > 活动项目 > 绑定默认；未绑定宿主无活动项目且无 sigt.repo 时报引导性错误 `repo.no_active_project`）；文件系统路径形态服务端一律 400 `repo.invalid_identifier`（未绑定宿主老部署直用除外）。写动词（submit/block/enhancement/collab）凭票通道同口径——sigt 携 repo 声明即权威通道，workspace 字段纯客户端本地、不出网。活动项目可经 `/projects` 切换或清除活动项目（清除后回退绑定/引导语义）；读路径零网络，与远端对齐走显式「同步项目」动作（`POST /api/projects/{pid}/sync`）。

operator 面动词（`init-repository/init-task/freeze/refreeze/sync/verify/reject/close/ship/void/adjudicate/veto/inbox/login/user-create/user-disable/user-reset-password/user-list/doc-get/doc-put/requirement-closeout/release-lease/renew-lease`）**不是你用的**，不要尝试调用。

## 1.1 凭票零登录（REQ-10 起）

- **凭票零登录**：agent 会话一律 sigt 单轨——不 login、不建号、不读任何本地登录缓存身份；执行者身份一律派生自任务 claim 记录（claim 受理时签发钉死），任何凭据不得携带调用方自由填写的身份字段。
- 平台 API 的凭据面：`/api/health` 与 `/api/login` 匿名可达，其余端点要求凭据（交互会话 Bearer / 能力令牌 sigt）。CLI 携 sigt 时自动以 sigt 附带、不发 Bearer。
- 服务端归因口径（T28 起）：`actor` 由凭据身份决定（`--actor` 仅保留签名兼容，请求体不采纳）；`on_behalf_of` 采纳请求体声明——CLI 显式 `--on-behalf-of` 优先，缺省回落本机登录缓存身份，皆无则省略。**凭票零登录会话务必显式传 `--on-behalf-of <执行者标签>`**：省略即回落共享 HOME 登录缓存身份（串身份实害）。
- 凭据纪律：handoff 令牌只在本机、本工作区内使用，绝不外发；`handoff-inspect` 只读本机 secret，不联网。

## 1.2 handoff 令牌会话启动（claim --handoff）

- 从 operator 拿到 sigt 后（凭票零登录：**无任何先登录步骤**），入场第一步：`python <平台路径>\aidev-agent.py claim --handoff <sigt> --workspace <工作区目录>`。`--handoff` 与 `handoff-inspect` 的令牌参数支持 `@<文件>` 间接读取（剥首尾空白，与传本体等价；文件缺失/不可读报 `sigt.file_missing` exit 2）——派活卡 `$(cat …)` 与 `@文件` 两种形态皆可（#75-CLI，T32）。CLI 先在**本地预检**验签（复算 HMAC，不发任何请求；坏令牌在指向死端口时也会被拒绝），通过后向服务端幂等接管任务，并把完整任务包落地工作区：`task.md`、`AGENTS.md`、`contract/` 三件套与全部资产（逐项校验 sha256）、`.signet-token`、状态仓根 `hints.md`（有则注入）。
- **工作区自动附带**：含 `.signet-token` 的工作区执行 `status` / `submit` 等动词时，CLI 自动以 sigt 附带（无需 `--handoff`、`--actor`）；`submit` 走服务端直回流，状态立即 Implemented。每轮循环先 `status`；被拒或状态与预期不符时先 `log` 读事件链再决定。
- **重 claim（幂等续作）**：同 actor 持 sigt 重跑 claim = 接管 + 续期（`lease.renewed` 事件、`expires_at` 顺延 24h）；换 actor 必须先由 operator 释放租约，令牌不会越权接管他人租约。
- **返场**：reject 后若工作区投影未刷新、提案 stale（`proposal.stale` / `proposal.spec_pin_mismatch`），处置 = 请 operator sync 后重 claim；不得手改 `task.md` 强推。

## 2. 工作区纪律（硬性约束，违反会被拒绝或作废）

1. **不得直接修改** `task.md`、`AGENTS.md`、`contract/` 下任何文件；任务状态只能经提案 + operator sync 变更。
2. `contract/` 是冻结规格副本，claim/submit 时平台会校验其 SHA-256 与 spec_pin 一致，篡改会报 `claim.spec_hash_mismatch`。
3. 提案不是权威状态：`claim` 后若 operator 未 sync，你本地 task.md 不会变 In Progress；先 `status` 确认（必要时请 operator sync）。
4. 租约 24 小时过期；只有租约持有者（你的 `--actor`）能 submit/block/enhancement，否则 `*.lease_owner_mismatch`。
5. `--actor` 必须是合法别名：`^[a-z0-9][a-z0-9\-*]{0,63}$`（如 `agent-kimi`）；禁止真实姓名、邮箱、大写、空格。`--on-behalf-of` 填执行者标签（派活卡给定，如 `agent-t31`）——非任务 owner。
6. 所有写命令可重入：同一条提案重复 sync 不会产生重复事件，提案文件留在 outbox/ 属正常。

## 3. submit 报告格式（最容易被拒的地方）

`--report` 指向的 JSON 必须**恰好**包含以下五个段，多一段少一段都会 `submit.invalid_report`：

```json
{
  "implemented": "做了什么（非空字符串）",
  "executed": [{"command": ["python", "--version"], "output": "运行输出（非空）"}],
  "not_executed": [{"item": "未运行项", "reason": "原因"}],
  "deviations": [{"...": "与验收卡的偏差说明，可为空列表"}],
  "collaboration_requests": [{"message_id": "msg-...", "status": "open"}]
}
```

- `--evidence` 至少一个非空文件，每个证据会被记录路径 + SHA-256。
- `collaboration_requests` 里列的 `message_id` 必须是已 sync 归档、且与本任务相关的协作消息，否则提案被 `submit.collaboration_unknown` 拒绝；没有协作请求就放空列表 `[]`。

## 4. 协作消息规则

低频参考，需要发/答协作消息时读 **`references/collaboration.md`**（三类消息语义、两轮还价限制、人工拷贝路由、交接旅程实操）。

## 5. 标准工作流

```text
读 AGENTS.md + contract/ 三件套（验收卡/契约/映射）明确验收标准
  → status 确认 Ready → claim
  → 请 operator sync（提案生效，工作区刷新为 In Progress，获得租约）
  → 在代码仓库干活、运行验证、攒证据文件
  → submit（报告 + 证据）
  → 若定义有问题：先 block（带证据），再视情况 collab-send
  → operator verify/close 后任务关闭；终态(Void/Done)任务不可再 claim
```

先读 `AGENTS.md` 与冻结三件套再动手；不确定能否做某事时，优先用 `block` 提出问题而不是猜。

## 6. 收尾协议（自验环境、收尾与反哺纪律）

### 6.1 自验环境（完成定义）

- 验收卡 verify_notes 的字面环境就是完成定义，逐条对齐后再宣布做完：`SIGNET_STATE_REPO` = **可弃置克隆**（可弃置的状态仓克隆；编排会真实写入，绝不用开发主仓）、`SIGNET_PLATFORM_REPO` = 平台仓工作副本（runner 仅用它定位被测代码）、`SIGNET_BASE_URL` = 被测服务自引用（机器用例由服务端执行，取服务端进程环境）；服务端进程环境须自带三者，默认端口 8000 须空闲。
- 双变量分工：STATE 变量绑定服务端（唯一权威账本），PLATFORM 变量只给 runner/CLI 定位代码——写反会静默失效。
- 环境变量路径形态按宿主 OS：Windows/Git Bash 下必须 `C:/` 形态（`/c/...` 不转换、静默失效，Windows-only 铁律），命令行参数两种形态皆可；Linux 宿主直用 POSIX 绝对路径（`/...`）。

### 6.2 收尾

- 回归口径分层：自验与收尾的回归默认=快速层全绿 + 集成层影响面关联子集；全量集成层仅在定时/发布/重大核心变更时跑；除非卡面另有钉名，自验与收尾不得自行扩为全量回归。
- 收尾必须关闭自己起的全部服务进程（先按端口定位 PID 再杀，注意别只杀掉包装 shell）、清理编排残留（临时工作区、临时 HOME）。
- 中断或收尾前在工作区写 `handoff.md` 交接摘要：进展 / 下一步 / 环境残留，供接续者（或返场的自己）入场直读。
- **计数钉纪律（§15 #109，T41 起）**：回归守护自证一律钉**本规格自身案集合**（案数 + 案体 sha256 集合，声明于 contract.assets/mapping 可机械对账）；**绝对全局计数钉**（`tests.run quick --collect-only` 全仓总数等值断言）属**禁用反模式**——它对他规格加案必然误伤（跨规格互斥）。全仓 collect 现值只作**观察注记**记录，不得写成断言目标。详见三件套编写规范 §2.5、operator skill §7.12。


### 6.3 反哺（双通道，勿混）

- **经验教训**（后辈该怎么干活）→ 写工作区 `hints-proposal.md`（随手记，一条一行），submit 后由 operator 验收时评审合入状态仓 `hints.md`。
- **改进点**（平台/项目该怎么改）→ 用 `enhancement` 动词登记，进 backlog 容器，operator 分拣。
- **范围闸（#47）**：只能按冻结三件套实现与自验。发现合约外缺口时，记录证据并用 `enhancement` 登记，可给人分类建议；不得自行扩实现、把派活建议当契约或以新缺口拒绝提交。是否属于当前范围由人裁定；确需纳入时等待 operator 完成起草/refreeze，再按新 pin 执行。
- 入场必读：状态仓根 `hints.md`（随任务包注入工作区）是本项目环境级经验的唯一入口；动手前先读。

交接旅程实操见 `references/collaboration.md` 附录（真人端到端四步）。
