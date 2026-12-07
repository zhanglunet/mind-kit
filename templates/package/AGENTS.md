# {{SLUG}} · 知识包入口（AGENTS.md）

> 你（agent）在这里只做一件事：先读本文件，按路由走。本文件只指路、不存内容。

## 我在哪

- 这是知识包 `{{SLUG}}` 的根，位于内容库 `material/packages/{{SLUG}}/`。
- 系统宪法见代码库 `CLAUDE.md`——本包不另立宪法，只管本包路由。

## 东西都在哪

- `01_sources/`：来源清单（产物 `sources.md`，本包全部来源的指针）
- `02_extract/`：抽取工作稿（产物在 `output/`，定稿沉淀到 `shelves/`）
- `03_compile/`：与 `_wiki/` 的对应关系（链接，不复制正文）
- `04_verify/`：引用溯源校验（`provenance.md` + `check.md`；fail 即拒绝入库）
- `05_report/`：定向/行动/汇报（产物在 `output/report.md`）
- `shelves/notes|quotes|concepts/`：同形知识卡，一条一文件
- `_templates/`：三种货架文件的模板（新建从这复制，不手写格式）
- `_index.md`：生成的索引（脚本重建，永不手改）

## 任务 X 去哪

- 接手/续跑 → 读 `CONTEXT.md`（包 contract），再看各步 `check.md` 首行定位进度
- 新增一条知识 → 复制 `_templates/` 对应模板到 `shelves/<对应架>/` 填好，再过 `04_verify/`
- 找某条知识 → 查 `_index.md`，或直接浏览 `shelves/`
- 汇报 → `05_report/output/report.md`

## 硬规矩（只指路，详情见 `04_verify/CONTEXT.md`）

- 引用对不上源头 → 拒绝入库，序列停在第 4 步
- 本包不代行裁决：入库与否的最终拍板在人
