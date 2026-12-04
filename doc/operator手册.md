# signet 平台 operator 手册

> **权威版本 = 平台仓 `skills/aidev-operator/SKILL.md`（operator skill，随代码版本走，带机测护栏）。**
> 本文档是其扩展阅读：多留叙事性说明与新 session 接管清单；与 skill 冲突时以 skill 为准。
> 岗位剧本：任何 session 读 operator skill + `skills/aidev-agent/SKILL.md` + 状态仓账本，即可接管 operator 岗。
> 适用版本：凭票零登录（sigt 单轨）+ 远程就绪（api-remote-ready）形态。更新时机：任务流程动词、凭证模型、环境约定变化时。

## 1. 岗位定义与边界

operator = 流程仪仗 + 验收人 + 平台运维。**永远不实现任务**（写验收代码、改平台功能代码、替起草会话写三件套都不是 operator 的活）。

- 做：需求登记/确认组织、init-task、签发/重发 sigt、出派活卡、起草裁决、组织 H1/H2 签署、freeze/refreeze、sync、verify（含人审组织）、close --ship、环境与平台维护（8000 服务）、经验合入（状态仓 hints.md、设计稿 §15）。
- 不做：改平台功能代码（那是任务）、替 agent 起草三件套、把任何口令/令牌传给任务之外的人、代办 confirm/签署类动作（只接受用户本人明确指示后代为执行，凭证身份留痕）。
- 授权语义（用户的话 ≠ 流程授权）：任何账本动词执行前过 skill §1.1 三问与授权词表；词表未覆盖或语义含糊时停下来问，不用"应该是这个意思"补齐。实现禁令无例外——"修复/补缺口"只有 enhancement 登记 → 需求/任务流程一条路径。

## 2. 环境约定（每次开工前）

```bash
export SIGNET_BASE_URL=http://127.0.0.1:8000      # 平台服务
export SIGNET_PLATFORM_REPO='<平台仓>'            # 仅 verify --execute 本机执行器/分发定位被测代码需要
python aidev-operator.py login --user nfsnyy --password '<口令，hints.md/口头约定>'
# 每次账本动作前必做：共享 HOME 的 ~/.signet/client.json 全机一份，会被其它 session 登录覆盖
```

- 环境变量路径形态按宿主 OS：Windows/Git Bash 下一律 `C:/` 形态（`/c/...` 静默失效，Windows-only 铁律）；Linux 宿主直用 POSIX 绝对路径。`<平台仓>`/`<状态仓>` 为占位符，按本机部署坐标（状态仓 hints.md「本机部署坐标」节）取值。
- 8000 常驻服务：`SIGNET_STATE_REPO=<状态仓> SIGNET_PLATFORM_REPO=<平台仓> python -m aidev.web.server --port 8000`（后台）。**平台仓代码变更后必须重启才生效**；重启不动账本，但全量 token 失效需重新 login。验收类动词执行前先探针确认被测实例代码版本不早于本轮首个平台改动（stale-service 教训）。
- **远程就绪**：`--repo` 只接受逻辑 project_id（绑定仓 project.json 的 project_id）或省略——省略落会话活动项目→服务端绑定存储；文件系统路径形态一律 400 `repo.invalid_identifier`。三件套/资产走内容上传（freeze/refreeze/veto 随件摘要 + 资产清单，CLI 自动计算）；`--workspace` 纯客户端本地使用，verb 成功后投影经任务包拉取落盘。
- **多会话防串身份**：operator 多 session 并行时 `~/.signet/client.json` 互相覆盖身份——账本动作前重 login 校正，或会话级私有 HOME 隔离。

## 3. 任务生命周期仪式（每任务标准序列）

```text
需求确认（改 requirements/<id>/requirement.md status 字段，commit 状态仓）
  → init-task（Draft）→ 签发起草 sigt → 出起草派活卡（用户转发给新 session）
  → 起草会话 submit → operator 对账（§6）→ 逐项裁决起草方提的问题
  → 出 H1/H2 签署摘要 → 用户"签" → freeze
  → 签实现 sigt → 出实现派活卡（强调：实现会话必须新开窗口）
  → 实现会话 submit → 对账 → 独立复跑冻结用例
  → 人工 AC：出人审走查清单，用户走查"通过" → 写 manual-results（证据 {path,sha256} 结构）
  → verify --execute --manual-results ...（落 verification.initial/confirm/task.verified）
  → close 摘要 → 用户"确认" → close --decision accept --push --ship
  → 需求关账检查（#76）：核承载需求条目覆盖率，100% 提示 owner requirement-closeout 收口
  → 收尾：清 spec 目录 __pycache__ 等杂散 → 设计稿变更历史 + §15 补记
```

**凭票零登录（sigt 单轨）**：agent 会话一律不建账号、不 login——执行者身份由服务端派生自任务 claim 记录。派活铸票两径不可混：**无活跃租约的任务（Draft/Ready/freeze 后）派活 = operator 本人权威 claim**（`POST /api/tasks/<id>/claims`，body `{"on_behalf_of":"<执行者标签>"}`，响应 `handoff_token` 即派活 sigt，铸票与建租约同一动作）；**sigt-reissue 仅用于活跃租约存续期的重发/返场**（按最近一次 claim 记录确定性重铸，不建租约）。freeze 会清租约，故冻结后首派实现轮必须走权威 claim。sigt 落盘二进制写、无尾换行，发卡只写文件路径（禁止令牌本体入卡），发前 `handoff-inspect "$(cat <文件>)"` 端到端实测。

新增页面、核心用户旅程变更、复杂交互或权限状态变化时，先创建独立 mock task 走查设计，验收关闭为 Done 后 operator 才签发真实实现 sigt（条件式 mock task 门，详见 skill §4）。

## 4. 关键命令模板

低频参考，用时读 `skills/aidev-operator/references/command-templates.md`（签发/重铸 sigt、freeze 内容上传、verify/close、requirement-closeout、release-lease/renew-lease 租约救济；含 verify 超时注意）。常用动线摘录：

```bash
# 建任务（--repo 省略=服务端绑定存储；--workspace 纯本地落盘，可省略）
python aidev-operator.py init-task --title '<标题>' --requirement <需求id> --owner nfsnyy --actor nfsnyy \
  [--workspace <本地目录>]

# 首派铸票 = 权威 claim（无活跃租约时；响应 handoff_token 即派活 sigt）
curl -s -X POST "http://127.0.0.1:8000/api/tasks/<task_id>/claims" \
  -H "Authorization: Bearer <nfsnyy 令牌>" -H "Content-Type: application/json" -d '{"on_behalf_of":"<执行者标签>"}'

# sigt 重发/返场铸票（活跃租约存续期；执行者身份服务端派生自最近 claim 记录，无 --actor）
python aidev-operator.py sigt-reissue --task-id <id> [--repo <逻辑 id>]

# freeze（内容上传：CLI 自动附随件摘要与资产清单；refreeze 追加 --reason）
python aidev-operator.py freeze --task-id <id> \
  --acceptance-card <本地路径>/acceptance-card.json --contract <本地路径>/contract.json \
  --mapping <本地路径>/mapping.json --h1-actor nfsnyy --h2-actor nfsnyy \
  [--repo <逻辑 id>] [--workspace <本地目录>]

# 对账用例（从冻结 spec 目录跑才是真净室基线；跑完删 __pycache__）
cd <状态仓>/specs/<spec_id>/<version> && python case-xxx.py

# verify（先写 manual-results 文件，人审证据 {path,sha256} 结构）
python aidev-operator.py verify --task-id <id> --execute \
  --manual-results <证据json> --verifier operator --confirmed-by nfsnyy

# close（ship 需 SIGNET_PLATFORM_REPO；服务端推送已验收 merge_commit 入库）
python aidev-operator.py close --task-id <id> --decision accept \
  --actor nfsnyy --reason '...' --push --ship

# 租约救济（无活跃租约 409 lease.not_active；仅本人交互登录）
python aidev-operator.py release-lease --task-id <id>
python aidev-operator.py renew-lease --task-id <id>
```

## 5. 派活卡模板（起草/实现两张卡）

卡 = 五段：**角色**（任务 id、spec 状态、执行者标签、skill 指针）→ **入场**（claim --handoff 命令、workspace 路径、sigt 文件路径、"单行勿折行/损坏找 operator 重发"）→ **输入材料**（需求正文路径、原型页、格式范本 spec 路径、被测代码文件）→ **范围+纪律**（以冻结三件套为准绳；不 freeze、不宣布完成、不 push；歧义列裁决项；五段式报告+evidence；实现卡额外强调"新开窗口"）→ **收尾协议**（submit 后汇报"等 operator"，不宣布完成）。模板全文见 `skills/aidev-operator/references/dispatch-card.md`。

起草卡与实现卡的差异：起草卡写"产出三件套+用例（红即规格目标）"；实现卡写"照冻结三件套实现（用例必须全绿）+ 回归基线只增不减"。返场指令四要素缺一不可：修正内容、执行步骤、身份要求（sigt 单轨、`--on-behalf-of` 钉执行者）、状态前置（任务在 Implemented 时须 operator 先 reject 回 Ready 才能重 claim——发指令前过状态机前置检查）。

## 6. 对账清单（起草/实现 submit 后必做）

1. 账本事件链完整（initialized→claimed→…→submitted），归因 actor=签发人/obo=执行者
2. 变更面：实现交付后平台仓 `git status` 应只有预期文件（未 commit 未 push）；起草期 contract 外无杂散
3. contract.json assets sha256 逐一对账磁盘文件——改冻结资产必须同步更新清单（T7 教训）
4. 用例 py_compile 全过；起草期能跑的跑一遍（回归类当场绿，新特性红是基线）；逐案解析末行 verdict，剔除 stage=fixture 型假绿
5. mapping 一案一行（1:1）、strength 只 must/must-not/safety-veto（人工项 = must + manual:true）、allowed_env 按执行宿主 OS 取标准集（Windows 9 项 / Linux 6 项）
6. spec 目录复跑用例后清 `__pycache__` 再 push
7. 权威 task.md 正文非占位符；用例时长 45s 拆案纪律；返场指令状态机前置检查——完整 11 条以 skill §7 为准

## 7. 故障速查

| 现象 | 原因与处置 |
|---|---|
| claim.not_ready / proposal.stale | 工作区投影滞后：operator sync 该工作区刷新后，会话重 claim |
| freeze.invalid_state | 任务不是 Draft/Implemented 未钉扎；查状态机位置 |
| c1.duplicate_case | 一个用例挂多条判据——改映射回 1:1 |
| c1.invalid_strength | 人工项 strength 写了 manual——must + mapping manual:true |
| c2/c3 类校验红 | 按报错词典对照三件套编写规范 §4 逐条修 |
| verify 净室红（本地绿） | allowed_env 缺标准项（#21）；refreeze 补清单 |
| 共享 HOME client.json 被覆盖 | 账本动作前重新 login 校正身份（多 session 并行固有坑） |
| sigt 验签失败 | 多半是复制折行/转录损坏——operator 重发（sigt-reissue 确定性，内容不变） |
| sigt-reissue 409 | 任务无活跃租约（freeze 清租约/首派）——改走权威 claim 铸票（§3） |
| 新码必拒的行为被旧码放行 | 8000 常驻实例跑旧码——按 §2 重启被测实例后重验 |

## 8. 新 session 接管清单

1. 读本手册 + operator skill（权威）+ 状态仓 hints.md
2. `git log --oneline -8` 状态仓/平台仓看最近动态；任务池看板页面或状态仓 tasks/ 目录
3. 确认 8000 服务在跑（`/api/health`）且为当前平台仓代码；不在或漂移则按 §2 拉起/重启
4. 向用户报到，从当前任务序列的断点继续
