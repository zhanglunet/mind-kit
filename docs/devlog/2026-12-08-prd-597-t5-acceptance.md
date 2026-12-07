# PRD-597/T5 devlog：知识包 ICM 化验收试运行（walk test）

> trend issue #2989 · 分支 feat/prd-597-t5-acceptance · 日期 2026-12-08
> 设计依据：docs/plans/2026-12-07-prd-597-mind-kit-icm-design.md §4（W1–W8）

## 目标 + 计划（开工前写）

- 目标：walk test W1–W8 脚本化落成可复核验收——无记忆 agent 仅凭文件完成定向/行动/汇报；真实试点包真跑全过；断流演练证 fail-close 在磁盘显形；链复跑 T2/T3/T4；文档无密钥。
- 计划：tests/test_prd597_t5_acceptance.py（walk_all 无状态走查器 + 合成全 pass 包走全套 + 断流演练 + 真实包 skipUnless 真跑 + 链复跑子进程 + 无密钥扫描）→ 全量回归 → devlog。

## 无记忆前提（红线 R4）

走查器 walk_all 为纯函数零状态：只凭包内文件推进（AGENTS.md → CONTEXT.md → _index.md 共 3 次读取定向；各步 check.md 首行定位），不带任何会话记忆、不注入上下文；两遍调用结论逐字节一致（test_walk_is_stateless_reproducible / test_real_walk_twice_identical 钉值）。有记忆 agent 的走通不算——本验收从头到尾无记忆。

## 验证证据

- **先红后绿**：首跑 2 红（W6 抓到走查器自身两处解析缺口——`<对应架>` 散文占位被当路径、`_wiki` 无尾斜杠形式漏匹配；合成夹具缺 `_wiki/` 与 05 汇报页产物）→ 修走查器与夹具 → 8/8 绿。W6 先抓走查器的错再放行，正是走查该有的样子。
- **真实试点包 anticorruption-gates 真跑（非占位）**：W1–W8 全过——
  - W1 定向：3 次读取（预算 ≤3）定位当前步；
  - W2 契约：五步 contract 四项齐全、反引号路径在位，零问题；
  - W3 定位：只凭 check.md 首行 → `05_report（全部完成）`；
  - W4 目录不存内容 / W5 一事实一归宿：过闸；
  - W6 链接+contract 输入路径：0 broken；
  - W7 单步预算：五步 554/877/1,261/2,149/1,770 字符，全部 ≤32,000（≈8k tokens）；
  - W8 溯源：9 卡逐条跟到来源原文（3 条 quote 逐字）；
  - 两遍结论一致；gate_summary 过全闸。
- **断流演练**：注入坏引用卡 → run_verify fail-close（check.md 首行 fail）→ W3 只凭磁盘定位停点=04_verify → W8 溯源走不通 → 删卡重验恢复 pass、停点回到 05——拒绝入库与恢复均磁盘可见。
- **链复跑**：T2+T3+T4 测试子进程 exit 0。
- **无密钥**：T1 设计文档 + 本链 devlog + 全部模板，六类敏感形状（口令/键值/私密/令牌/云密钥前缀/私钥头）needle 扫描零命中（needle 字面不落本文，防自指误报）。
- 本地全量：tests/test_prd597_t5_acceptance.py 8/8（真实包 3 条在本机执行；CI 无 vault 自动 skip，合成夹具保底同套断言）。

## Superpowers 自检

①测试先行 ✅（走查器先红后绿）②系统化 ✅（W1–W8 逐条对 T1 §4 表）③简单第一 ✅（纯函数走查零新依赖）④证据非声称 ✅（真实包全量 JSON 结论留痕）。

## 偏差

无。T5 验收通过，PRD-597 链 T1~T5 全部收官。
