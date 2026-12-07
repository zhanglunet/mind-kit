# 01_sources · 来源清单（contract）

## 读什么（输入）

- 内容库 `raw/` 与 `material/`（quotes/stories/references/cases/frameworks/data）内的来源文件

## 做什么（过程）

- 列出本包引用的全部来源：内容库相对路径 + 一句话说明；不复制来源正文

## 写什么（输出）

- `sources.md`：来源清单——本步产物，也是下一步 `02_extract/` 的输入

## 怎么检查

- 每条来源路径存在且可达 → `check.md` 首行 pass；任一不可达 → `fail: <来源>`，本步不过不进 02
