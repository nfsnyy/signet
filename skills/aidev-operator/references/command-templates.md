# 关键命令模板（operator）

> 本文件由 SKILL.md §5 外置。冻结/验收/入库动手前读对应小节；环境约定（env 变量、登录）见 SKILL.md §3。

## 签发 sigt（首派 = 权威 claim 即铸票）

权威 claim 与铸票同一动作（REQ-10）：请求体身份键为 `on_behalf_of`（钉执行者标签）；`actor` 由凭据身份决定，请求体不采纳。全新 Draft 任务零 claim 记录时 `sigt-reissue` 409——**首派必须走本路径**（2026-11-30 T25 首派实测成案）。编排式 claim 任务转 In Progress；响应 `handoff_token` 即派活 sigt——第一时间**二进制落盘、无尾换行**存 `workspaces/<任务>/.sigt-<执行者>.txt`，并以 `handoff-inspect "$(cat <文件>)"` 端到端实测后再发卡（卡面只写文件路径，禁止出现令牌本体）。

```bash
curl -s -X POST "http://127.0.0.1:8000/api/tasks/<task_id>/claims" \
  -H "Authorization: Bearer <nfsnyy 令牌>" -H "Content-Type: application/json" -d '{"on_behalf_of":"<执行者标签>"}'
```

## sigt 重铸

首选 CLI：`python aidev-operator.py sigt-reissue --task-id <id> [--repo <逻辑 project_id>]`——执行者身份由服务端派生自最近一次 claim 记录（无 `--actor`；更换执行者走 claim 委托转交通道）。mint_sigt 确定性——令牌丢失/损坏/折行时内容不变重发；**第三参为逻辑 project_id**（签发口径已漂移，状态仓路径形态退役）：

```bash
python -c "from aidev.authn import mint_sigt; \
print(mint_sigt('<task_id>','nfsnyy','<逻辑 project_id>'))"
```

## freeze（内容上传）

CLI 本地读三件套并自动附 card_sha256/contract_sha256/mapping_sha256 随件摘要 + `[{"path","sha256"}]` 资产清单；`--repo` 可省略=服务端绑定存储，逻辑 id 亦可；成功后投影自动经任务包拉取落盘 `--workspace` 本地目录。

```bash
python aidev-operator.py freeze --task-id <id> \
  --acceptance-card <本地路径>/acceptance-card.json --contract <本地路径>/contract.json \
  --mapping <本地路径>/mapping.json --h1-actor nfsnyy --h2-actor nfsnyy \
  [--repo <逻辑 id>] [--workspace <本地目录>]
```

接口类任务冻结（T12 起）：contract 必须携带非空 interfaces 段，缺省/null → `c2.interfaces_missing` 拒冻。判型信号 = task.md frontmatter `interface_class`（建任务/派生时按「新增/变更端点、表单、事件负载」标注，缺省 false）。声明范式（version 1；endpoints 四凭据族 auth 矩阵 + responses.success/rejection 双形态；forms 字段三键 name/type/required；events payload schema 子集 type/required/properties/items/const）与完整示例见 `doc/三件套编写规范.md` §2.1（示例 = T12 冻结契约 spec-fb64d0cb 的 interfaces 段）。

## verify / close

`--repo` 同 freeze：省略=绑定存储，逻辑 id=绑定仓 project_id。

```bash
python aidev-operator.py verify --task-id <id> --execute \
  --manual-results <人审json> --verifier operator --confirmed-by nfsnyy
python aidev-operator.py close --task-id <id> --decision accept \
  --actor nfsnyy --reason '...' --push --ship   # ship 需 SIGNET_PLATFORM_REPO
```

注（#72 修门退役说明，2026-12-01 T30 起）：verify.self_review 的 implementer 判定=优先取最近一次 submit 归因 obo（执行者）——owner 以同身份点确认不再撞门，`--confirmed-by nfsnyy-c` 过渡纪律退役（历史参照）；confirmed_by 仍不得等于执行者（submit obo）与 verifier。

## requirement-closeout（需求关账）

需求收口（#76）：`python aidev-operator.py requirement-closeout --requirement <id> [--repo <逻辑 project_id>]`——结算门同 API：仅 confirmed 且条目覆盖率 100% 翻 closed（不足→`requirement.not_closable`，非 confirmed→`requirement.invalid_state`，均零副作用）；仅本人交互登录可过（sigt/PAT 一律 403 `authz.session_required`）。任务 close 时核承载需求覆盖率，100% 即提示 owner 执行本动词。

注意：verify --execute 服务端净室跑全部冻结案可能数分钟，CLI 默认超时 60s——大任务先 `export SIGNET_REQUEST_TIMEOUT=600`（T22 教训）。

## release-lease / renew-lease（租约救济）

REQ-11 租约救济双动词：对 In Progress 任务的活跃租约做人工干预——`release-lease` 清空活跃租约（落 `lease.released` 事件，actor=操作 operator；典型场景=执行者掉线/换执行者前的清场）；`renew-lease` 将活跃租约 expires_at 顺延 24h（落 `lease.renewed` 事件）。拒止面：无活跃租约一律 **409 `lease.not_active`**；仅本人交互登录可执行——sigt/PAT/编排账号一律 **403**。

```bash
python aidev-operator.py release-lease --task-id <id> [--repo <逻辑 project_id>]
python aidev-operator.py renew-lease --task-id <id> [--repo <逻辑 project_id>]
```
