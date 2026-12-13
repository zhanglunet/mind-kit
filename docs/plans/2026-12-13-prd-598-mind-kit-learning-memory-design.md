# PRD-598/T1：mind-kit 学习型记忆设计草稿（经验沉淀为记忆卡——retain/recall/reflect + 复用加权 + 门禁接口）

> trend issue #2991。来源：2026-12-10 日报（digests/2026-12-10.md，主题「记忆要会学习」），12-11 连庄确认，用户 2026-12-12 采纳立项（T1–T5，trend #2991–#2995）。
> 设计日：2026-12-13 · 目标仓库：zhanglunet/mind-kit
> 状态：**T1 设计草稿，待用户确认。确认前不进 T2。** 仅设计文档（纯加法 .md）；最小实现（T2）、契约校验闸门（T3）、划界断言（T4）、验收试运行（T5）按本设计后续落地。
> 示例全部虚构占位，不出现真实内部主机名、IP、账号或密钥。

## 0. PR 门槛自查（repos.yaml default_pr_gate）

| 门槛 | 落实 |
|---|---|
| require_integration_point | **接入点：经验捕获与复用**——T2 以显式捕获入口（retain）+ 本地查询（recall）接入日常会话；记忆卡入库走现有四道防腐门禁，不开后门 |
| no_missing_channel | 只消费本仓设计与内容库内本地文件；记忆卡本地 JSONL 落盘（内容库），零新外部渠道，不上云 |
| no_duplicate_module | main 上同类模块盘点：方法论包 PRD-539（定做法）/知识包 ICM PRD-597（知识本体组织形态）/准入检查 PRD-562（管进门）/知识巡检 PRD-585（巡已有知识）/决策队列 E3（审批状态机）。**本条只加「动态经验层」**：捕获纠正/决策/排错 → 提炼为记忆卡 → 按复用效果加权复用 |
| impl_requires_devlog | T2~T5 实现 PR 各附 devlog；walk test 留痕 |

## 1. 借鉴对象摘要（许可证）

| 项目 | 许可证与使用方式 |
|---|---|
| hindsightai/hindsight | MIT。借 retain/recall/reflect 三操作、心智模型与决策模型的形态；只借形态，不复用代码文本 |
| Asymptote-Labs/agent-beacon | MIT。借跨 harness 捕获纠正/排错模式、本地优先 JSONL 落盘的形态；只借形态，不复用代码文本 |
| NousResearch/hermes-agent | NOASSERTION（许可证未声明，README 徽章自称 MIT 不采信，以 API 实测为准）。只借自改进学习回路形态，**零代码零文本复用** |

一句话形态：知识库现在是编目很好的图书馆，但 librarian 不记读者纠过什么错。本条给 librarian 加一本工作笔记——用的时候被纠正的错误、拍板过的决策、排过的坑，沉淀为记忆卡，下次换 agent、换会话先查笔记，不重犯。

三条红线（PRD 原文，T4 逐项断言）：本地优先不上云；记忆卡入库走现有四道防腐门禁不开后门；不自动改写 Wiki 正文、不代行裁决（记忆卡只引用、只建议）。

## 2. 落盘位置：内容库，不进代码库

**关键前提（双库设计）：本仓只含代码/工具/文档，不含任何个人内容。** 记忆卡是个人使用经验，落盘在**用户私有内容库**，经软链挂进工作目录；代码库只放：本设计文档、schema 与校验脚本（T2/T3）、捕获/查询 CLI（T2）。

选址（待评审拍板，见 §9）：内容库 `material/memory/`，与六类素材、`material/packages/`（PRD-597 知识包）并列。

- `_wiki/summaries|concepts|entities` 是编译引擎领地、LLM 只读——记忆卡由 LLM 捕获提炼，不能住引擎领地。
- `raw/` 是只读来源——记忆卡不是来源，不能住 raw。
- `_wiki/outputs/` 是单次查询产出回流处——记忆卡是持续保鲜的经验层，不是单次产出，不住。
- `material/` 是 LLM 领地；`memory/` 作为并列位置，不改六类素材与 packages 的现有位置与含义。

目录形态（目标树，T2 落地）：

```
material/memory/                  # 内容库（私有），经软链挂载
├── captures.jsonl                # 原始捕获记录，append-only，只增不改
├── cards.jsonl                   # 记忆卡，append-only；状态变更追加新版本行，不改旧行
└── _index.md                     # 生成的目录页（脚本重建，永不手改）：卡片清单+权重排序
```

两层分离：**captures 是原始记录**（retain 的落点，粗糙但保真）；**cards 是提炼产物**（reflect 的落点，过检查点才入库）。原始记录永不删除——提炼错了可以重提炼，证据链不断。

## 3. 记忆卡 schema

### 3.1 原始捕获记录（captures.jsonl 一行一条）

| 字段 | 必填 | 说明 |
|---|---|---|
| `capture_id` | 是 | `cap-YYYYMMDD-NNN`，日内递增 |
| `type` | 是 | 三类来源：`correction`（纠正）/ `decision`（决策）/ `pitfall`（排错） |
| `raw_text` | 是 | 原始记录原文：错在哪、拍了什么、坑是什么，保真不润色 |
| `source` | 是 | 溯源对象：`{session, file, date, harness}`，至少 `date` + (`session` 或 `file`) 其一 |
| `refs` | 否 | 关联知识页路径数组（只引用，不覆写） |
| `captured_at` | 是 | ISO 日期 |

### 3.2 记忆卡（cards.jsonl 一行一版）

| 字段 | 必填 | 说明 |
|---|---|---|
| `card_id` | 是 | `mem-YYYYMMDD-NNN`，跨版本不变 |
| `version` | 是 | 整数，从 1 起；同 `card_id` 以最大 version 为当前版 |
| `type` | 是 | `correction` / `decision` / `pitfall`，与来源 capture 一致 |
| `title` | 是 | 一句话标题，recall 结果的第一行 |
| `situation` | 是 | 触发情境：什么情况下这张卡适用 |
| `lesson` | 是 | 提炼后的可复用结论：该怎么做 / 不该怎么做 / 拍板了什么及理由 |
| `scope` | 是 | 适用范围标签数组（如仓库名、任务类型），recall 过滤与排序用 |
| `source_captures` | 是 | 来源 capture_id 数组，**溯源必填，对不上拒绝入库**（T3 钉住） |
| `refs` | 否 | 引用知识页路径数组；引用对不上源头拒绝入库（与 PRD-597 同口径） |
| `status` | 是 | `draft` / `active` / `superseded` / `retired` |
| `supersedes` | 否 | 被本卡取代的旧 card_id（旧卡追加一版标 `superseded`，不删除） |
| `stats` | 是 | `{reuse_count, verified_count, last_used_at}`，加权输入（§6） |
| `volatility` | 否 | `high`/`medium`/`low`，纳入 E3 保鲜复核（§7） |
| `last_confirmed` | 否 | 最近一次人工确认日期，保鲜半衰期起算点 |
| `created_at` / `updated_at` | 是 | ISO 日期 |

设计要点：

- **append-only + 版本行**：状态变更、统计更新、内容修订一律追加新行，旧行不动。git diff 可审计，回滚即忽略新行。
- **溯源必填**：卡片必须能追溯到原始 capture；无来源的「经验」不入库。这是防记忆污染的第一道闸。
- **只引用不覆写**：`refs` 指向 Wiki 页只是指针；记忆卡与 Wiki 正文冲突时，卡片只是建议，改 Wiki 走既有流程（决策队列），卡片不代行裁决。

## 4. retain / recall / reflect 三操作映射

| 操作 | mind-kit 形态 | 落点 |
|---|---|---|
| **retain**（留存） | 显式捕获：`scripts/memory.py retain --type <correction\|decision\|pitfall> "<原文>" [--ref <页路径>]`，追加一行到 captures.jsonl | 内容库 `material/memory/captures.jsonl` |
| **recall**（召回） | 本地查询：`scripts/memory.py recall "<查询>" [--scope <标签>]`，只读 cards.jsonl 当前版，按权重排序返回 title/situation/lesson | 只读，不落盘（命中计数回写 stats 见 §6） |
| **reflect**（反思提炼） | 提炼流程：读未提炼 captures → 生成卡片草稿（status=draft）→ 过 reflect 检查点（§5）→ 提升入库走 E3 决策队列 promote | 内容库 `material/memory/cards.jsonl` |

映射原则：

- **retain 只进原始层**，不直接成卡。捕获要轻（一条命令），提炼要严（过检查点）——轻重分离，捕获入口才有人用。
- **recall 不走 LLM**：复用 E1 本地检索栈思路（BM25 + CJK bigram + 同义扩展，`searchlib.py` 通道），秒级返回。记忆卡是**独立索引源**，默认不混入 Wiki 主检索，避免经验层污染知识检索；是否提供合并查询见 §9 开放问题。
- **reflect 不自动入库**：草稿提升为 active 必须过决策队列（审批与执行分离，E3 既有机制），reflect 只产草稿和建议，不代行裁决。

## 5. 捕获点与 reflect 规则

### 5.1 捕获点（先显式，不做全自动监听）

| 捕获点 | type | 时机 |
|---|---|---|
| 会话中被纠正 | `correction` | 用户或评审指出错误当下，顺手 retain 一条 |
| 决策拍板 | `decision` | 决策队列 approve 时可顺带 retain（`decision.py approve` 后提示，不自动执行） |
| 排错收尾 | `pitfall` | 故障定位/修复完成后，记根因与绕法 |
| 手动补记 | 三类皆可 | 任何时候一条命令补记 |

非目标重申：不做全自动会话监听捕获（隐私与噪声）；自动化留待后续 PRD，先显式捕获验证价值。

### 5.2 reflect 规则与检查点

reflect 把原始记录提炼成卡，**提炼不过不入库**。检查点（T3 以脚本+测试钉住，确定性可执行部分）：

1. **溯源齐全**：`source_captures` 非空且每个 capture_id 在 captures.jsonl 中存在；`refs` 每个路径在内容库中存在。对不上 → 拒绝。
2. **三段齐全**：`situation` / `lesson` / `scope` 非空；lesson 必须是可执行结论，不是原始记录的复述（长度与相似度启发式，T3 定阈值）。
3. **去重与冲突**：与既有 active 卡同 scope 且 lesson 实质重复 → 建议合并（新版追加、旧卡 superseded），不新增平行卡；与既有卡结论冲突 → 两卡都标待裁决，走决策队列，reflect 不自行裁决。
4. **类型守恒**：卡片 type 与来源 capture type 一致；一条 capture 只提炼一张卡（一对多须拆 capture 后重提炼）。

人工检查点：草稿卡提升 active 走 E3 决策队列 `promote` 类型，用户 approve 后才 apply（追加 active 版行）。reflect 的产出在 approve 前只是 draft，不参与 recall 排序（或参与但明确标注 draft，见 §9）。

## 6. 复用加权与衰减

- **加权只排序，不自动删除**（PRD 红线）。权重决定 recall 返回顺序，不决定卡片生死。
- 权重输入：`reuse_count`（被 recall 命中并实际采用的次数）、`verified_count`（采用后被验证有效的次数）、`last_used_at`（最近采用日期）。
- 权重形态（T2 定初值，T5 用 walk test 证据校准）：基础分随 reuse/verified 增长（对数饱和，防单卡垄断），随距 `last_used_at` 的天数按半衰期衰减（与 E3 保鲜半衰期同口径：volatility high/medium/low = 30/90/365 天）。
- **计数回写**：recall 命中不自动计数（查了不等于用了）；采用方显式 `memory.py used <card_id> [--verified]` 回写 stats（追加新版行）。计数造假面小，且 append-only 可审计。
- **降权与退役须人工**：权重再低也不自动删卡；`retired` 状态变更走决策队列。被新卡 supersede 的旧卡自动退出 recall 默认结果（status 过滤），但记录保留。

## 7. 门禁接口（走现有四道，不开后门）

| 门禁 | 记忆层如何走 |
|---|---|
| **E1 本地检索** `searchlib.py` | recall 复用其分词/融合通道，记忆卡独立索引源；索引按输入指纹自动失效重建（既有机制） |
| **E2 评测回归** `evaluation/` | T5 walk test case 沉淀为 golden case（问题 → 期望命中的卡 / 不重犯的纠正）；基线只增不减 |
| **E3 决策队列 + 保鲜** `decision.py` / `freshness.py` | 卡片 promote/retire/merge 走决策队列状态机；卡片带 `volatility`+`last_confirmed` 纳入保鲜复核，只提示不擅改 |
| **E4 写集校验** `validate_write_set.py` | `material/memory/` 纳入 LLM_SCOPE；提交前对变更行跑 schema 校验（T3 `memory_gate.py`）：字段齐全、溯源对得上、append-only 不变量（旧行未被改写）；坏卡拦在入库前，带既有逃生舱 |

不动 compile.sh 七步：记忆层不挂进编译流水线。reflect 触发是独立手动命令（节奏见 §9），compile.sh 第 ⑤ 步 decision check 与第 ⑦ 步 vault.sh commit 的写集校验会自然覆盖记忆文件——这是接口，不是改动。

## 8. 划界表

| 相邻 PRD | 它管什么 | 本条（PRD-598）管什么 | 边界判定 |
|---|---|---|---|
| PRD-596 开放格式知识底座 skill 包（等拍板） | 格式层：agent 以什么格式读写知识 | 动态经验层：经验怎么沉淀、加权、复用 | 596 定格式，598 定经验生命周期；598 的 JSONL 是内部落盘格式，不冒充开放格式 |
| PRD-597 知识包 ICM 化 | 静态组织形态：知识本体怎么组织（编号序列+目录+货架） | 使用中产生的纠正/决策/排错 | 597 管知识本体，598 管经验笔记；记忆卡可引用知识包内页面（refs），不进包内货架 |
| PRD-539 知识方法论包 | 方法论层：定做法 | 记经验：做法执行中被纠正了什么 | 方法论是先验规则，记忆卡是后验经验；卡片与方法论冲突时走决策队列，不自动改方法论 |
| PRD-562 知识技能准入检查 | 管进门：知识/技能准入规则 | 记忆卡作为又一个入库者走门禁 | 562 定准入规则，598 不改规则、只遵守；卡片 schema 校验是 E4 写集校验的扩展，不是新准入 |
| PRD-585 知识巡检 | 巡已有知识：存量体检 | reflect 只提炼新经验 | 585 巡存量，598 沉淀增量；卡片保鲜借 E3 freshness 机制，不等于巡检 |

一句话：596 是格式、597 是组织、539 是方法、562 是门卫、585 是巡逻，**598 是 librarian 的工作笔记**——只记使用经验，只建议不裁决。

## 9. 开放问题（待用户拍板）

1. **落盘目录**：`material/memory/`（本设计建议）还是 `_wiki/outputs/memory/`？前者与 packages 并列、语义是持续保鲜层；后者与查询回流同住但语义偏单次产出。
2. **recall 与主检索关系**：记忆卡独立查询（本设计默认）还是并入 E1 主检索做合并排序？合并方便但有经验污染知识检索的风险。
3. **draft 卡是否参与 recall**：不参与（干净，但提炼到 approve 之间经验不可用）还是参与并标注 draft（可用但未经裁决）。
4. **reflect 触发节奏**：纯手动命令，还是在日报/周报流程里加一步提示（不挂 compile.sh）？捕获量小的时候手动足够。
5. **权重参数初值**：reuse/verified 权重比、衰减半衰期是否直接复用保鲜三档（30/90/365）？T2 先给初值，T5 校准，是否接受。
6. **跨 harness 捕获格式**：agent-beacon 的跨 harness 形态是否本期就预留 `source.harness` 之外的适配层？本设计只留字段，不做适配。

## 10. 后续任务接口（T2–T5 按本设计）

- **T2 最小实现**：`scripts/memory.py`（retain/recall/used 三命令）+ 内容库 `material/memory/` 落盘（JSONL append-only）+ `_index.md` 生成。测试先行，附 devlog。
- **T3 契约校验闸门**：`scripts/memory_gate.py` schema/溯源/append-only 校验，接入 E4 写集校验；reflect 检查点脚本化。附 devlog。
- **T4 划界断言**：不动 compile.sh 七步、不动 E1–E4 门禁本身、不代行裁决（卡片只建议）、不上云，逐项以测试断言。附 devlog。
- **T5 验收试运行**：walk test——无记忆 agent 仅凭记忆卡完成真实任务且不重犯已记录纠正；复用加权生效证据；case 沉淀进 E2 基线。附 devlog。

**T1 门禁：本设计待用户确认，确认后才进 T2。**
