# 04_verify · 引用溯源校验（contract）

## 读什么（输入）

- `03_compile/output/mapping.md` 与 `shelves/` 全部知识卡

## 做什么（过程）

- 逐条核对（R-引1~R-引5）：来源存在、锚点能在来源内定位、quote 逐字一致

## 写什么（输出）

- `provenance.md`：逐条对照表（append-only，只追加、不改历史行）

## 怎么检查

- 全部核对通过 → `check.md` 首行 pass；任一对不上 → `fail: <引用> 对不上 <来源>`——拒绝入库，序列停在本步，不得进 05
