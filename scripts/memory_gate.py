# -*- coding: utf-8 -*-
"""PRD-598/T3（trend issue #2993）：学习型记忆契约校验闸门。

按 T1 设计 §3/§5.2/§7 把记忆层规则落成可执行闸门，坏卡拦在入库前：

  SCHEMA_GAP         §3 schema：字段齐全、词表封闭（type/status/volatility）、
                     id 形态（cap-/mem-YYYYMMDD-NNN）、stats 非负
  TRACE_MISSING      §5.2-1 溯源：source_captures 逐个对得上 captures.jsonl，
                     当前版卡 refs 路径在内容库存在；对不上拒绝入库
  APPEND_ONLY_DRIFT  §3 append-only 不变量：旧行未被改写（base 前缀校验）、
                     capture_id 唯一、卡 version 逐行递增不重复
  REFLECT_GAP        §5.2 reflect 检查点（确定性可执行部分）：lesson 非
                     原文复述（token Jaccard ≥0.85）、类型守恒、一 capture
                     只提炼一张卡
  DUPLICATE_CARD     §5.2-3：同 scope 且 lesson 实质重复（Jaccard ≥0.8）
                     → 建议合并，不新增平行卡

reflect 检查点只套当前版 draft/active 卡（superseded/retired 已退出，
不回头追责）；draft 提升 active 前可用 --card 单卡预检。结论冲突的
语义判定不在确定性脚本范围，走 E3 决策队列人工裁决，本闸门不代行。

E4 接入：validate_write_set.py 对 material/memory/{captures,cards}.jsonl
分发到本闸门（scope 只校变更文件，base 取 git HEAD 版做前缀校验）；
.md 既有校验行为不变。零网络零子进程（本模块）。
测试：tests/test_memory_gate.py
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from datetime import date
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))
from memory import CAPTURE_TYPES, memory_dir  # noqa: E402
from searchlib import tokenize  # noqa: E402

CARD_STATUSES = ("draft", "active", "superseded", "retired")
VOLATILITIES = ("high", "medium", "low")
CAP_ID_RE = re.compile(r"^cap-\d{8}-\d{3,}$")
CARD_ID_RE = re.compile(r"^mem-\d{8}-\d{3,}$")
RESTATE_JACCARD = 0.85   # §5.2-2：lesson 与原文相似度阈值（T3 定）
DUPLICATE_JACCARD = 0.8  # §5.2-3：同 scope 重复卡阈值（T3 定）
FILES = {"captures": "captures.jsonl", "cards": "cards.jsonl"}


def _is_day(s: Any) -> bool:
    if not isinstance(s, str) or not s:
        return False
    try:
        date.fromisoformat(s[:10])
        return True
    except ValueError:
        return False


def _nonempty_str(v: Any) -> bool:
    return isinstance(v, str) and bool(v.strip())


def _load(vault: Path) -> dict[str, dict[str, Any]]:
    """读两份 jsonl 原文与解析行；坏行记 SCHEMA_GAP 并跳过该行后续校验。"""
    out: dict[str, dict[str, Any]] = {}
    d = memory_dir(vault)
    for kind, name in FILES.items():
        p = d / name
        text = p.read_text(encoding="utf-8") if p.is_file() else ""
        rows, problems = [], []
        for i, line in enumerate(text.splitlines(), 1):
            if not line.strip():
                continue
            try:
                rec = json.loads(line)
            except json.JSONDecodeError as e:
                problems.append(f"SCHEMA_GAP: {name} 第 {i} 行不是合法 JSON: {e}")
                continue
            if not isinstance(rec, dict):
                problems.append(f"SCHEMA_GAP: {name} 第 {i} 行不是 JSON 对象")
                continue
            rows.append(rec)
        out[kind] = {"text": text, "rows": rows, "problems": problems}
    return out


def _capture_schema(rec: dict[str, Any]) -> list[str]:
    p, cid = [], rec.get("capture_id")
    if not (isinstance(cid, str) and CAP_ID_RE.match(cid)):
        p.append(f"capture_id 形态应为 cap-YYYYMMDD-NNN，实际 {cid!r}")
    if rec.get("type") not in CAPTURE_TYPES:
        p.append(f"type 必须是 {'/'.join(CAPTURE_TYPES)} 之一，"
                 f"实际 {rec.get('type')!r}")
    if not _nonempty_str(rec.get("raw_text")):
        p.append("raw_text 不能为空")
    src = rec.get("source")
    if not isinstance(src, dict) or not _is_day(src.get("date")) \
            or not (src.get("session") or src.get("file")):
        p.append("source 须含 date + (session 或 file) 溯源")
    if not _is_day(rec.get("captured_at")):
        p.append("captured_at 须为 ISO 日期")
    if "refs" in rec and not (isinstance(rec["refs"], list)
                              and all(isinstance(r, str) for r in rec["refs"])):
        p.append("refs 须为路径字符串数组")
    return [f"SCHEMA_GAP: captures {cid}: {x}" for x in p]


def _card_schema(rec: dict[str, Any]) -> list[str]:
    p, cid = [], rec.get("card_id")
    if not (isinstance(cid, str) and CARD_ID_RE.match(cid)):
        p.append(f"card_id 形态应为 mem-YYYYMMDD-NNN，实际 {cid!r}")
    v = rec.get("version")
    if not isinstance(v, int) or isinstance(v, bool) or v < 1:
        p.append(f"version 须为 ≥1 整数，实际 {v!r}")
    if rec.get("type") not in CAPTURE_TYPES:
        p.append(f"type 必须是 {'/'.join(CAPTURE_TYPES)} 之一，"
                 f"实际 {rec.get('type')!r}")
    for k in ("title", "situation", "lesson"):
        if not _nonempty_str(rec.get(k)):
            p.append(f"{k} 不能为空（§5.2-2 三段齐全）")
    scope = rec.get("scope")
    if not (isinstance(scope, list) and scope
            and all(_nonempty_str(s) for s in scope)):
        p.append("scope 须为非空标签数组")
    sc = rec.get("source_captures")
    if not (isinstance(sc, list) and sc
            and all(isinstance(s, str) for s in sc)):
        p.append("source_captures 溯源必填且非空")
    if rec.get("status") not in CARD_STATUSES:
        p.append(f"status 必须是 {'/'.join(CARD_STATUSES)} 之一，"
                 f"实际 {rec.get('status')!r}")
    stats = rec.get("stats")
    if not isinstance(stats, dict):
        p.append("stats 须为对象 {reuse_count, verified_count, last_used_at}")
    else:
        for k in ("reuse_count", "verified_count"):
            n = stats.get(k)
            if not isinstance(n, int) or isinstance(n, bool) or n < 0:
                p.append(f"stats.{k} 须为 ≥0 整数，实际 {n!r}")
        lua = stats.get("last_used_at")
        if lua is not None and not _is_day(lua):
            p.append(f"stats.last_used_at 须为 ISO 日期或 null，实际 {lua!r}")
    if "volatility" in rec and rec["volatility"] not in VOLATILITIES:
        p.append(f"volatility 必须是 {'/'.join(VOLATILITIES)} 之一")
    for k in ("created_at", "updated_at"):
        if not _is_day(rec.get(k)):
            p.append(f"{k} 须为 ISO 日期")
    if "refs" in rec and not (isinstance(rec["refs"], list)
                              and all(isinstance(r, str) for r in rec["refs"])):
        p.append("refs 须为路径字符串数组")
    return [f"SCHEMA_GAP: cards {cid}: {x}" for x in p]


def _append_only(data: dict[str, dict[str, Any]],
                 base: dict[str, str | None] | None,
                 scope: set[str]) -> list[str]:
    p = []
    base = base or {}
    for kind in scope:
        prev = base.get(kind)
        if prev and not data[kind]["text"].startswith(prev):
            p.append(f"APPEND_ONLY_DRIFT: {FILES[kind]} 旧行被改写或删除"
                     "（append-only，只增不改）")
    if "captures" in scope:
        seen: set[str] = set()
        for rec in data["captures"]["rows"]:
            cid = rec.get("capture_id")
            if cid in seen:
                p.append(f"APPEND_ONLY_DRIFT: capture_id 重复 {cid}")
            seen.add(cid)
    if "cards" in scope:
        last: dict[str, int] = {}
        for rec in data["cards"]["rows"]:
            cid, v = rec.get("card_id"), rec.get("version")
            if not isinstance(cid, str) or not isinstance(v, int):
                continue
            if cid in last and v <= last[cid]:
                p.append(f"APPEND_ONLY_DRIFT: {cid} version 未递增"
                         f"（{last[cid]} → {v}），状态变更须追加新版行")
            last[cid] = max(v, last.get(cid, 0))
    return p


def _current_cards(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    best: dict[str, dict[str, Any]] = {}
    for rec in rows:
        cid = rec.get("card_id")
        if not isinstance(cid, str):
            continue
        if cid not in best or int(rec.get("version") or 0) > int(
                best[cid].get("version") or 0):
            best[cid] = rec
    return [best[k] for k in sorted(best)]


def _jaccard(a: str, b: str) -> float:
    ta, tb = set(tokenize(a)), set(tokenize(b))
    if not ta or not tb:
        return 0.0
    return len(ta & tb) / len(ta | tb)


def _reflect(data: dict[str, dict[str, Any]], vault: Path,
             only_card: str | None = None) -> list[str]:
    """§5.2 reflect 检查点（当前版 draft/active）+ 溯源 refs 存在性。"""
    p: list[str] = []
    captures = {r["capture_id"]: r for r in data["captures"]["rows"]
                if isinstance(r.get("capture_id"), str)}
    current = [c for c in _current_cards(data["cards"]["rows"])
               if c.get("status") in ("draft", "active")]
    # 一 capture 一卡（§5.2-4）
    owners: dict[str, list[str]] = {}
    for c in current:
        for cap in c.get("source_captures") or []:
            owners.setdefault(cap, []).append(c["card_id"])
    for cap, cards in sorted(owners.items()):
        if len(set(cards)) > 1 and (only_card is None
                                    or only_card in cards):
            p.append(f"REFLECT_GAP: {cap} 被多张卡引用 {sorted(set(cards))}"
                     "，一条 capture 只提炼一张卡（一对多须拆 capture）")
    for c in current:
        if only_card is not None and c["card_id"] != only_card:
            continue
        for cap_id in c.get("source_captures") or []:
            cap = captures.get(cap_id)
            if cap is None:
                continue  # 溯源缺失归 TRACE_MISSING，不重复报
            if c.get("type") != cap.get("type"):
                p.append(f"REFLECT_GAP: {c['card_id']} type={c.get('type')}"
                         f" 与来源 {cap_id} type={cap.get('type')} 不一致"
                         "（类型守恒）")
            sim = _jaccard(str(c.get("lesson") or ""),
                           str(cap.get("raw_text") or ""))
            if sim >= RESTATE_JACCARD:
                p.append(f"REFLECT_GAP: {c['card_id']} lesson 与来源原文"
                         f"相似度 {sim:.2f} ≥ {RESTATE_JACCARD}，是复述不是"
                         "提炼（lesson 须为可执行结论）")
        for ref in c.get("refs") or []:
            if not (vault / ref).exists():
                p.append(f"TRACE_MISSING: {c['card_id']} refs 路径不存在"
                         f" {ref}，引用对不上源头拒绝入库")
    # 同 scope 重复卡（§5.2-3）
    for i, a in enumerate(current):
        for b in current[i + 1:]:
            if only_card is not None and only_card not in (
                    a["card_id"], b["card_id"]):
                continue
            if not set(a.get("scope") or []) & set(b.get("scope") or []):
                continue
            sim = _jaccard(str(a.get("lesson") or ""),
                           str(b.get("lesson") or ""))
            if sim >= DUPLICATE_JACCARD:
                p.append(f"DUPLICATE_CARD: {a['card_id']} 与 {b['card_id']}"
                         f" 同 scope 且 lesson 相似度 {sim:.2f}，建议合并"
                         "（新版追加、旧卡 superseded），不新增平行卡")
    return p


def _trace(data: dict[str, dict[str, Any]]) -> list[str]:
    """source_captures 逐行对得上（captures append-only，缺失即真损坏）。"""
    known = {r.get("capture_id") for r in data["captures"]["rows"]}
    p = []
    for rec in data["cards"]["rows"]:
        for cap in rec.get("source_captures") or []:
            if cap not in known:
                p.append(f"TRACE_MISSING: {rec.get('card_id')} "
                         f"v{rec.get('version')} 来源 {cap} 不在 "
                         "captures.jsonl，溯源对不上拒绝入库")
    return p


def gate_summary(vault: Path, base: dict[str, str | None] | None = None,
                 scope: set[str] | None = None) -> dict[str, Any]:
    """契约闸门一票否决：任一 reasons 非空即 fail。

    scope 限定 schema/append-only 只校变更文件（E4 写集口径）；
    溯源与 reflect 在 cards 变更时跑（captures 单独变更时，删除由
    append-only 前缀校验拦）。base 为变更前文件原文（append-only 前缀）。
    """
    vault = Path(vault)
    scope = set(FILES) if scope is None else set(scope)
    data = _load(vault)
    reasons: list[str] = []
    for kind in ("captures", "cards"):
        if kind in scope:
            reasons += data[kind]["problems"]
    if "captures" in scope:
        for rec in data["captures"]["rows"]:
            reasons += _capture_schema(rec)
    if "cards" in scope:
        for rec in data["cards"]["rows"]:
            reasons += _card_schema(rec)
        reasons += _trace(data)
        reasons += _reflect(data, vault)
    reasons += _append_only(data, base, scope)
    return {"gate": "pass" if not reasons else "fail", "reasons": reasons}


def reflect_problems(vault: Path, card_id: str) -> list[str]:
    """单卡 reflect 检查点预检（draft 提升 active 前，§5.2）。"""
    vault = Path(vault)
    data = _load(vault)
    current = {c["card_id"]: c
               for c in _current_cards(data["cards"]["rows"])}
    if card_id not in current:
        raise ValueError(f"卡片不存在: {card_id}")
    problems = _card_schema(current[card_id])
    known = {r.get("capture_id") for r in data["captures"]["rows"]}
    for cap in current[card_id].get("source_captures") or []:
        if cap not in known:
            problems.append(f"TRACE_MISSING: {card_id} 来源 {cap} 不在 "
                            "captures.jsonl，溯源对不上拒绝入库")
    problems += _reflect(data, vault, only_card=card_id)
    return problems


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="记忆契约校验闸门（PRD-598/T3）")
    ap.add_argument("--vault", default=None, help="内容库根")
    ap.add_argument("--card", default=None,
                    help="只跑单卡 reflect 检查点（promote 前预检）")
    ap.add_argument("--base-captures", default=None,
                    help="变更前 captures.jsonl 路径（append-only 前缀校验）")
    ap.add_argument("--base-cards", default=None,
                    help="变更前 cards.jsonl 路径")
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args(argv)
    vault = (Path(args.vault) if args.vault
             else Path(__file__).resolve().parent.parent)
    if args.card:
        try:
            problems = reflect_problems(vault, args.card)
        except ValueError as e:
            print(f"error: {e}", file=sys.stderr)
            return 2
        result = {"gate": "pass" if not problems else "fail",
                  "reasons": problems}
    else:
        base: dict[str, str | None] = {}
        for kind, path in (("captures", args.base_captures),
                           ("cards", args.base_cards)):
            base[kind] = (Path(path).read_text(encoding="utf-8")
                          if path else None)
        result = gate_summary(vault, base=base)
    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=1))
    elif result["reasons"]:
        for r in result["reasons"]:
            print(f"✗ {r}")
        print(f"—— 记忆闸门:fail（{len(result['reasons'])} 条）")
    else:
        print("✓ 记忆闸门:pass")
    return 0 if result["gate"] == "pass" else 1


if __name__ == "__main__":
    raise SystemExit(main())
