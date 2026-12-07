"""PRD-597/T3（trend issue #2987）：知识包契约校验闸门。

按 T1 设计（docs/plans/2026-12-07-prd-597-mind-kit-icm-design.md）§1.1/§2.3/§3：
  - sequence_gate：序列原语——根下编号文件夹恰为 01~05 且交接文件在位
    （sources.md → 02 输入、output/ → 03/04 输入、provenance.md → 05 输入）；
  - shelf_gate：货架原语——同架同形（frontmatter 字段集一致、kind 与架相符）；
  - catalog_gate：目录原语——AGENTS.md ≤60 行且目录文件不存内容（无知识卡
    frontmatter）；_index.md 与脚本重建不一致即手改显形；
  - citation_gate：R-引1~R-引3——每卡必带引用、逐条溯源、对不上拒绝入库；
  - provenance_gate：R-引4——provenance append-only（历史行被改即 DRIFT）
    且行五列良构、结论词表封闭；
  - checkpoint_gate：检查点——每步 check.md 在位、首行词表封闭（pass/fail:）、
    fail 之后不得出现 pass（停在该步，不越级）；
  - fact_single_home_gate：一事实一归宿——mapping 只放指针（无知识卡形状），
    quote 原文在包内只允许出现一处（其卡自身）；
  - gate_summary：多闸一票否决。
零网络零子进程；示例全虚构占位。
测试：tests/test_mindkit_bundle_gate.py
"""
from __future__ import annotations

import re
from pathlib import Path
from typing import Any

from mindkit_bundle import (
    BUNDLE_SCHEMA, CATALOG_FILES, FRONT_REQUIRED, SHELF_KINDS, STEP_DIRS,
    BundleError, build_index, collect_citations, parse_frontmatter,
    read_check, verify_citation)

GATE_SCHEMA = "mindkit-bundle-gate/v1"
ERROR_CODES = (
    "SEQ_SHAPE_GAP",        # 序列原语不满足（编号/交接/闭合形态）
    "SHELF_SHAPE_GAP",      # 货架原语不满足（混形/kind 不符/frontmatter 坏）
    "CATALOG_CONTENT",      # 目录原语不满足（存内容/超长/索引被手改）
    "CITATION_MISSING",     # R-引1：知识卡不带来源引用
    "CITATION_UNVERIFIED",  # R-引2/3：引用对不上源头 → 拒绝入库
    "PROVENANCE_DRIFT",     # R-引4：留痕被改写/行不良构/词表不封闭
    "CHECKPOINT_GAP",       # 检查点缺失/首行词表不封闭/fail 后越级 pass
    "FACT_DUPLICATED",      # 一事实一归宿被破坏（mapping 存正文/quote 复存）
)
SEQ_SHAPE_GAP, SHELF_SHAPE_GAP, CATALOG_CONTENT = ERROR_CODES[0:3]
CITATION_MISSING, CITATION_UNVERIFIED = ERROR_CODES[3:5]
PROVENANCE_DRIFT, CHECKPOINT_GAP, FACT_DUPLICATED = ERROR_CODES[5:8]

_AGENTS_MAX_LINES = 60
_STEP_RE = re.compile(r"^\d\d_")
_ROOT_ALLOWED = set(STEP_DIRS) | {"shelves", "_templates"} | set(CATALOG_FILES)
_PROV_VERDICTS = ("pass", "fail")


def _fail(code: str, detail: str) -> dict[str, Any]:
    return {"schema": GATE_SCHEMA, "gate": "block",
            "reasons": [{"code": code, "detail": detail}]}


def _pass() -> dict[str, Any]:
    return {"schema": GATE_SCHEMA, "gate": "pass", "reasons": []}


def sequence_gate(bundle_root: Path) -> dict[str, Any]:
    """序列原语：编号文件夹恰为 01~05，交接文件即交接物。"""
    numbered = sorted(p.name for p in bundle_root.iterdir()
                     if p.is_dir() and _STEP_RE.match(p.name))
    if numbered != list(STEP_DIRS):
        return _fail(SEQ_SHAPE_GAP, f"编号文件夹应为 {list(STEP_DIRS)}，"
                     f"实为 {numbered}")
    for p in bundle_root.iterdir():
        if p.name not in _ROOT_ALLOWED:
            return _fail(SEQ_SHAPE_GAP, f"包根出现形态外条目：{p.name}")
    handoffs = ("01_sources/sources.md", "02_extract/output",
                "03_compile/output", "04_verify/provenance.md")
    for h in handoffs:
        if not (bundle_root / h).exists():
            return _fail(SEQ_SHAPE_GAP, f"序列交接物缺失：{h}")
    return _pass()


def shelf_gate(bundle_root: Path) -> dict[str, Any]:
    """货架原语：同架同形——同一 frontmatter 字段集、kind 与架相符。"""
    for kind in SHELF_KINDS:
        expected = set(FRONT_REQUIRED)
        if kind == "quote":
            expected = expected | {"quote"}
        shelf = bundle_root / "shelves" / f"{kind}s"
        if not shelf.is_dir():
            return _fail(SHELF_SHAPE_GAP, f"货架缺失：shelves/{kind}s")
        for f in sorted(shelf.rglob("*.md")):
            try:
                meta, _ = parse_frontmatter(
                    f.read_text(encoding="utf-8"))
            except BundleError as e:
                return _fail(SHELF_SHAPE_GAP, f"{f.name}：{e}")
            if set(meta) != expected:
                return _fail(SHELF_SHAPE_GAP,
                             f"{f.name} 字段集 {sorted(meta)} ≠ 模板 "
                             f"{sorted(expected)}（混形不得同架）")
            if meta.get("kind") != kind:
                return _fail(SHELF_SHAPE_GAP,
                             f"{f.name} kind={meta.get('kind')} 与架 {kind} 不符")
    return _pass()


def catalog_gate(bundle_root: Path) -> dict[str, Any]:
    """目录原语：只路由不存内容；_index.md 永不手改（重建即比对）。"""
    agents = bundle_root / "AGENTS.md"
    if not agents.is_file():
        return _fail(CATALOG_CONTENT, "缺 AGENTS.md")
    n_lines = len(agents.read_text(encoding="utf-8").splitlines())
    if n_lines > _AGENTS_MAX_LINES:
        return _fail(CATALOG_CONTENT,
                     f"AGENTS.md {n_lines} 行 > {_AGENTS_MAX_LINES} 行，"
                     "目录应只路由，内容须移入货架")
    for name in ("AGENTS.md", "CONTEXT.md"):
        text = (bundle_root / name).read_text(encoding="utf-8")
        if text.lstrip().startswith("---") or BUNDLE_SCHEMA in text:
            return _fail(CATALOG_CONTENT, f"{name} 存了知识卡形状的内容")
    idx = bundle_root / "_index.md"
    if not idx.is_file():
        return _fail(CATALOG_CONTENT, "缺 _index.md")
    before = idx.read_text(encoding="utf-8")
    rebuilt = build_index(bundle_root)      # 生成物重建合法，手改在此显形
    if before != rebuilt:
        return _fail(CATALOG_CONTENT, "_index.md 与脚本重建不一致（被手改）")
    return _pass()


def citation_gate(bundle_root: Path,
                  vault_root: Path) -> dict[str, Any]:
    """R-引1~R-引3：每卡必带引用；逐条溯源；对不上 → 拒绝入库。"""
    for rel, meta in collect_citations(bundle_root):
        if not meta.get("source") or not meta.get("anchor"):
            return _fail(CITATION_MISSING,
                         f"shelves/{rel} 不带来源引用（source/anchor）")
        quote = meta.get("quote") if meta.get("kind") == "quote" else None
        r = verify_citation(vault_root, meta["source"], meta["anchor"], quote)
        if not r["ok"]:
            return _fail(CITATION_UNVERIFIED,
                         f"shelves/{rel}：{r['reason']}——拒绝入库")
    return _pass()


def provenance_gate(bundle_root: Path,
                    baseline: str | None = None) -> dict[str, Any]:
    """R-引4：append-only——现文必以历史文为前缀；行五列良构、词表封闭。"""
    path = bundle_root / "04_verify" / "provenance.md"
    if not path.is_file():
        return _fail(PROVENANCE_DRIFT, "缺 04_verify/provenance.md")
    current = path.read_text(encoding="utf-8")
    if baseline is not None and not current.startswith(baseline):
        return _fail(PROVENANCE_DRIFT, "历史行被改写或删除（append-only 破坏）")
    lines = [ln for ln in current.splitlines() if ln.startswith("|")]
    if len(lines) < 2 or not lines[1].startswith("|---"):
        return _fail(PROVENANCE_DRIFT, "缺表头分隔行")
    for ln in lines[2:]:
        cells = [c.strip() for c in ln.split("|")[1:-1]]
        if len(cells) != 5:
            return _fail(PROVENANCE_DRIFT, f"行非五列：{ln[:40]}…")
        if cells[3] not in _PROV_VERDICTS:
            return _fail(PROVENANCE_DRIFT, f"结论词表不封闭：{cells[3]}")
    return _pass()


def checkpoint_gate(bundle_root: Path) -> dict[str, Any]:
    """检查点：每步落盘、首行词表封闭、fail 之后不得 pass（不越级）。"""
    failed_seen = False
    for d in STEP_DIRS:
        step = bundle_root / d
        if not (step / "check.md").is_file():
            return _fail(CHECKPOINT_GAP, f"{d} 缺检查点 check.md")
        first = read_check(step)
        if first != "pass" and not first.startswith("fail:"):
            return _fail(CHECKPOINT_GAP, f"{d} check 首行词表不封闭：{first}")
        if first.startswith("fail:") or first.startswith("fail："):
            failed_seen = True
        elif first == "pass" and failed_seen:
            return _fail(CHECKPOINT_GAP,
                         f"{d} pass 越级（前序步骤 fail 应停在该步）")
    return _pass()


def fact_single_home_gate(bundle_root: Path) -> dict[str, Any]:
    """一事实一归宿：mapping 只放指针；quote 原文包内唯一。"""
    mapping = bundle_root / "03_compile" / "output" / "mapping.md"
    if mapping.is_file():
        text = mapping.read_text(encoding="utf-8")
        if text.lstrip().startswith("---") or BUNDLE_SCHEMA in text:
            return _fail(FACT_DUPLICATED,
                         "mapping.md 复制了知识卡正文（应只放指针链接）")
    quotes: list[tuple[str, str]] = []
    for rel, meta in collect_citations(bundle_root):
        if meta.get("kind") == "quote" and meta.get("quote"):
            quotes.append((rel, meta["quote"]))
    files = [p for p in bundle_root.rglob("*.md")]
    for owner, quote in quotes:
        hits = [p.relative_to(bundle_root).as_posix() for p in files
                if quote in p.read_text(encoding="utf-8")]
        if len(hits) != 1 or hits[0] != owner:
            return _fail(FACT_DUPLICATED,
                         f"quote 原文出现于 {hits}，一事实一归宿被破坏")
    return _pass()


def gate_summary(bundle_root: Path, vault_root: Path,
                 provenance_baseline: str | None = None) -> dict[str, Any]:
    """多闸一票否决：任一 block 即 block，reasons 汇总。"""
    reasons: list[dict[str, str]] = []
    for verdict in (sequence_gate(bundle_root),
                    shelf_gate(bundle_root),
                    catalog_gate(bundle_root),
                    citation_gate(bundle_root, vault_root),
                    provenance_gate(bundle_root, provenance_baseline),
                    checkpoint_gate(bundle_root),
                    fact_single_home_gate(bundle_root)):
        reasons.extend(verdict["reasons"])
    return {"schema": GATE_SCHEMA,
            "gate": "block" if reasons else "pass", "reasons": reasons}
