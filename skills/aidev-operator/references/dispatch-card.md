# 派活卡模板（operator）

> 本文件由 SKILL.md §6 外置。出派活卡前读本文件；对账与返场前置检查见 SKILL.md §7。

卡 = **角色**（任务 id、spec 状态、执行者标签、skill 指针、实现卡加粗"必须新开 session"）→ **入场**（sigt 文件路径 `workspaces/<任务>/.sigt-<执行者>.txt`（卡面禁止出现令牌本体）+ `claim --handoff "$(cat workspaces/<任务>/.sigt-<执行者>.txt)" --workspace <路径> --on-behalf-of <标签>` 命令——`--handoff` 只收令牌本体，统一 `$(cat …)` 命令替换形态，禁止传文件路径或 `< 文件` 重定向、"单行勿折行/验签失败找 operator 重发勿自行拼接"）→ **输入材料**（需求正文路径、原型页、格式范本 spec 路径、被测代码文件清单）→ **范围+纪律**（以冻结三件套/任务标题为准绳；不 freeze、不宣布完成、不 push；歧义列裁决项等 operator；五段式报告 + evidence）→ **收尾协议**（submit 后汇报"等 operator"，不宣布完成）。operator 侧动词参数示例一律用逻辑 id 或省略（路径形态 repo 已被服务端拒绝，400 repo.invalid_identifier）。

- 起草卡：产出三件套 + 用例；新特性用例"红即规格目标"，回归类当场绿；py_compile 全过。
- 实现卡：照冻结三件套实现；用例全绿才算完；全量回归基线只增不减。
- 人审账号面规划（#73，T30 修门后语义）：verify.self_review 的 implementer=最近一次 submit 归因 obo（即执行 agent）——组卡时按执行 agent 规划人审账号面：verifier ≠ confirmed_by ≠ 执行者（submit obo）；confirmed_by 可由 owner 本人担任（修门后同身份点确认不撞门，nfsnyy-c 过渡纪律退役）。卡面"范围+纪律"节写明本任务 verifier/confirmed_by 安排。

**返场指令四要素**（SKILL.md §7.9 前置检查通过后发出）：修正内容、执行步骤、身份要求（凭票入场：sigt 单轨、无 login、无 agent 账号；签返场 sigt 时 `--on-behalf-of` 钉执行者）、状态前置（任务非 Ready 时先由 operator reject，或写明"卡住等 operator reject"）。
