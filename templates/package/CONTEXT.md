# {{SLUG}} · 包 contract（CONTEXT.md）

## 读什么（输入）

- `01_sources/sources.md`：本包全部来源清单（内容库相对路径）

## 做什么（过程）

- 五步序列：来源 → 抽取 → 编译对应 → 溯源校验 → 汇报
- 上一步的产物即下一步的输入；交接文件即交接物，不另写交接说明

## 写什么（输出）

- `shelves/`：同形知识卡（notes/quotes/concepts，模板在 `_templates/`）
- 各步 `output/`：本步工作产物
- `04_verify/provenance.md`：溯源对照表（append-only，只追加不改历史行）

## 怎么检查

- 每步 `check.md` 首行 `pass` 或 `fail: <原因>`；fail 停在该步，不得进下一步
- 工具（在代码库根跑）：`python3 scripts/mindkit_bundle.py --vault <内容库> verify --slug {{SLUG}}`
