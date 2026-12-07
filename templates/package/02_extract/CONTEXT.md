# 02_extract · 抽取工作稿（contract）

## 读什么（输入）

- `01_sources/sources.md`

## 做什么（过程）

- 逐来源抽取知识条目：一条事实一文件，从 `_templates/` 复制对应模板填 frontmatter（source/anchor 必填；quote 类逐字）

## 写什么（输出）

- `output/`：抽取工作稿；定稿条目沉淀到 `shelves/<对应架>/`

## 怎么检查

- 抽取稿 frontmatter 字段齐全、来源在 01 清单内且锚点可定位 → `check.md` 首行 pass；缺字段/锚点对不上 → `fail: <条目>`，不进 03
