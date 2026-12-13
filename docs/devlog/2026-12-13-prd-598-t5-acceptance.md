# PRD-598/T5 devlog：学习型记忆验收试运行（walk test）

> trend issue #2995 · 分支 feat/prd-598-t5-acceptance · 日期 2026-12-13
> 设计依据：docs/plans/2026-12-13-prd-598-mind-kit-learning-memory-design.md §6/§7/§10 T5 行

## 目标 + 计划（开工前写）

- 目标：walk test——无记忆 agent 仅凭记忆卡完成真实任务且不重犯已记录纠正；复用加权生效证据（§9-5 初值校准结论）；case 沉淀进 E2 基线。
- 计划：①探针实测 recall 命中/干扰分离/权重翻转（定 fixture 前先验证行为，不凑数）→ ②evaluation/fixtures/memory_walk.json golden case + tests/test_prd598_t5_acceptance.py → ③全量回归 → ④证据落本 devlog。

## 无记忆前提

走查器 walk() 为纯函数零状态：只凭 vault 内落盘文件经 recall 取卡，不带会话记忆、不注入上下文；两遍调用结论逐字节一致（test_walk_is_stateless_reproducible 钉值）。全链真跑：retain 捕获 → draft 卡 → memory_gate 过闸 → promote 追加 active 版（模拟 E3 approve 后 apply）→ gate 再过 → recall；draft 阶段 recall 零命中（§9-3 未经裁决不参与，行为钉值）。

## 验证证据

- **探针先行**（定断言前实测）：5 条查询命中——「PR 检查红了能合并吗」→ mem-001（干扰卡 mem-004 第二）；「调试时把令牌打到日志里看」→ mem-002；「日报候选直接立项开工」→ mem-003；「合并完怎么汇报」→ mem-004（同 scope 干扰分离正确，mem-001 未抢首位）；不存在实体零命中。权重探针：同相关度两卡初始按 card_id 序，乙卡 used(verified)×2 后排序翻转，权重 1.0 → 4.296。
- **golden case 沉淀 E2**：evaluation/fixtures/memory_walk.json（schema eval-memory-walk-1，4 捕获/4 卡/5 case，含干扰对与不存在实体；lesson_must_contain 钉「不重犯」结论词）。基线只增不减，runner 为本验收测试。
- **验收测试 8/8**：fixture 基线形态、gate 全链 pass、5 case 期望命中+必含词、无状态可复现、draft 不可召回、verified 复用翻转排序+权重钉值（1+log1p(2)+2·log1p(2)≈4.296，未用卡 1.0）、衰减卡排末位但仍可召回、T2/T3/T4 链复跑子进程 exit 0。
- **全量回归**：除 tests/test_install_hooks.py 2 条本机环境既有失败外全过，CI 为准。

## 权重初值校准结论（§9-5）

初值行为合理，**本期不调整**：2 次 verified 采用即翻转同相关度排序（加权有实际影响力）；对数饱和使权重增长递减（防单卡垄断）；保鲜三档衰减使陈年 high 卡排末位但不消失（只排序不删卡）。真实使用数据（内容库 captures/cards 积累）尚无样本，参数再校准等真实复用统计出现后另行评估——如实声明：本结论基于合成 walk 证据，非生产数据。

## Superpowers 自检

①测试先行 ✅（探针→fixture→断言）②系统化 ✅（逐条对应 §6/§7/§10）③简单第一 ✅（纯函数走查零新依赖）④证据非声称 ✅（探针原始输出+钉值）。

## 偏差

- 无。验收通过，PRD-598 链 T1~T5 全部收官。reflect 提炼仍为手动流程（§9-4 定案），本期无自动提炼命令，卡片草稿由 agent 手写过闸——与设计一致，非缺口。
