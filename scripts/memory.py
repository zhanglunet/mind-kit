# -*- coding: utf-8 -*-
"""PRD-598/T2（trend issue #2992）：学习型记忆最小实现。

按 T1 设计（docs/plans/2026-12-13-prd-598-mind-kit-learning-memory-design.md，
PR #64 已合）§2/§3/§4/§6 与 §9 定案落地三命令：

  retain  显式捕获 → 内容库 material/memory/captures.jsonl 追加一行
          （append-only；capture_id=cap-YYYYMMDD-NNN 日内递增）
  recall  本地独立查询（不并入 E1 主检索、不走 LLM）：只读 cards.jsonl
          当前版（同 card_id 最大 version），仅 status=active 参与
          （draft/superseded/retired 不参与，§9-3），按相关度×权重排序
  used    采用回写：追加新版行更新 stats（reuse/verified/last_used_at），
          旧行不动；recall 命中不自动计数（查了不等于用了，§6）

权重（§6 + §9-5 初值，T5 校准）：基础分随 reuse/verified 对数饱和增长
（verified 双倍计），随距 last_used_at 天数按 volatility 保鲜三档半衰期
衰减（high/medium/low = 30/90/365，与 freshness.py PRESETS 同口径）。
加权只排序，不自动删除。

落盘在内容库 material/memory/（§9-1），代码库只放本脚本；_index.md 由
脚本重建（retain/used 后自动刷新），永不手改。reflect 提炼与卡片入库
闸门是 T3，本脚本不产卡、不代行裁决。零网络零子进程。
测试：tests/test_memory.py
"""
from __future__ import annotations

import argparse
import json
import math
import sys
from datetime import date
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))
from searchlib import expand_query, tokenize  # noqa: E402

CAPTURE_TYPES = ("correction", "decision", "pitfall")
# 与 freshness.py PRESETS 同口径（§9-5：权重衰减复用保鲜三档）
HALF_LIFE_DAYS = {"high": 30, "medium": 90, "low": 365}
DEFAULT_HALF_LIFE = HALF_LIFE_DAYS["medium"]


class MemoryError(ValueError):
    """记忆层违规——显形拒绝。"""


def memory_dir(vault: Path) -> Path:
    return Path(vault) / "material" / "memory"


def _read_jsonl(path: Path) -> list[dict[str, Any]]:
    if not path.exists():
        return []
    rows = []
    for i, line in enumerate(
            path.read_text(encoding="utf-8").splitlines(), 1):
        if not line.strip():
            continue
        try:
            rows.append(json.loads(line))
        except json.JSONDecodeError as e:
            raise MemoryError(f"{path.name} 第 {i} 行不是合法 JSON: {e}")
    return rows


def _append_jsonl(path: Path, rec: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "a", encoding="utf-8") as f:
        f.write(json.dumps(rec, ensure_ascii=False) + "\n")


def _parse_day(s: Any) -> date | None:
    if not isinstance(s, str) or not s:
        return None
    try:
        return date.fromisoformat(s[:10])
    except ValueError:
        return None


def retain(vault: Path, type_: str, raw_text: str,
           refs: list[str] | None = None, session: str | None = None,
           file: str | None = None, harness: str | None = None,
           today: date | None = None) -> dict[str, Any]:
    """显式捕获一条原始记录（§4：retain 只进原始层，不直接成卡）。"""
    if type_ not in CAPTURE_TYPES:
        raise MemoryError(
            f"type 必须是 {'/'.join(CAPTURE_TYPES)} 之一，实际 {type_!r}")
    if not raw_text or not raw_text.strip():
        raise MemoryError("raw_text 不能为空")
    today = today or date.today()
    d = memory_dir(vault)
    prefix = f"cap-{today:%Y%m%d}-"
    seq = 0
    for rec in _read_jsonl(d / "captures.jsonl"):
        cid = str(rec.get("capture_id", ""))
        if cid.startswith(prefix):
            try:
                seq = max(seq, int(cid[len(prefix):]))
            except ValueError:
                pass
    source: dict[str, Any] = {"date": today.isoformat()}
    if session:
        source["session"] = session
    if file:
        source["file"] = file
    if not session and not file:
        source["session"] = "manual"
    if harness:  # §9-6：只留字段，不做跨 harness 适配层
        source["harness"] = harness
    rec: dict[str, Any] = {
        "capture_id": f"{prefix}{seq + 1:03d}",
        "type": type_,
        "raw_text": raw_text.strip(),
        "source": source,
        "captured_at": today.isoformat(),
    }
    if refs:
        rec["refs"] = list(refs)
    _append_jsonl(d / "captures.jsonl", rec)
    rebuild_index(vault, today=today)
    return rec


def current_cards(vault: Path) -> list[dict[str, Any]]:
    """cards.jsonl 当前版：同 card_id 取最大 version（§3.2）。"""
    best: dict[str, dict[str, Any]] = {}
    for rec in _read_jsonl(memory_dir(vault) / "cards.jsonl"):
        cid = rec.get("card_id")
        if not cid:
            continue
        if cid not in best or int(rec.get("version", 0)) > int(
                best[cid].get("version", 0)):
            best[cid] = rec
    return [best[k] for k in sorted(best)]


def card_weight(card: dict[str, Any], today: date) -> float:
    """复用加权（§6）：对数饱和 × 半衰期衰减。只排序，不删卡。"""
    stats = card.get("stats") or {}
    reuse = int(stats.get("reuse_count") or 0)
    verified = int(stats.get("verified_count") or 0)
    base = 1.0 + math.log1p(reuse) + 2.0 * math.log1p(verified)
    ref = (_parse_day(stats.get("last_used_at"))
           or _parse_day(card.get("last_confirmed"))
           or _parse_day(card.get("created_at")))
    if ref is None:
        return base
    half = HALF_LIFE_DAYS.get(str(card.get("volatility") or ""),
                              DEFAULT_HALF_LIFE)
    days = max(0, (today - ref).days)
    return base * 0.5 ** (days / half)


def _match_score(card: dict[str, Any], q_terms: set[str]) -> float:
    text = " ".join(str(card.get(k) or "") for k in
                    ("title", "situation", "lesson"))
    text += " " + " ".join(card.get("scope") or [])
    toks = set(tokenize(text))
    return float(len(q_terms & toks))


def recall(vault: Path, query: str, scope: str | None = None,
           limit: int = 10, today: date | None = None) -> list[dict[str, Any]]:
    """本地独立查询（§9-2）：仅 active 当前版，相关度×权重排序。只读。"""
    today = today or date.today()
    q_terms = set(tokenize(expand_query(query)))
    scored = []
    for card in current_cards(vault):
        if card.get("status") != "active":
            continue
        if scope and scope not in (card.get("scope") or []):
            continue
        m = _match_score(card, q_terms)
        if m <= 0:
            continue
        scored.append((m * card_weight(card, today), card["card_id"], card))
    scored.sort(key=lambda t: (-t[0], t[1]))
    return [c for _, _, c in scored[:limit]]


def used(vault: Path, card_id: str, verified: bool = False,
         today: date | None = None) -> dict[str, Any]:
    """采用回写（§6）：追加新版行更新 stats，旧行不动。"""
    today = today or date.today()
    cur = {c["card_id"]: c for c in current_cards(vault)}
    if card_id not in cur:
        raise MemoryError(f"卡片不存在: {card_id}")
    rec = json.loads(json.dumps(cur[card_id]))  # 深拷贝，不污染读出结果
    stats = rec.setdefault("stats", {})
    stats["reuse_count"] = int(stats.get("reuse_count") or 0) + 1
    if verified:
        stats["verified_count"] = int(stats.get("verified_count") or 0) + 1
    stats["last_used_at"] = today.isoformat()
    rec["version"] = int(rec.get("version", 1)) + 1
    rec["updated_at"] = today.isoformat()
    _append_jsonl(memory_dir(vault) / "cards.jsonl", rec)
    rebuild_index(vault, today=today)
    return rec


def rebuild_index(vault: Path, today: date | None = None) -> str:
    """生成 _index.md（§2：脚本重建，永不手改）：active 卡按权重排序。"""
    today = today or date.today()
    d = memory_dir(vault)
    captures = _read_jsonl(d / "captures.jsonl")
    cards = [c for c in current_cards(vault) if c.get("status") == "active"]
    cards.sort(key=lambda c: (-card_weight(c, today), c["card_id"]))
    lines = [
        "# 记忆卡索引（脚本生成，勿手改）",
        "",
        f"- 原始捕获：{len(captures)} 条（captures.jsonl，append-only）",
        f"- active 记忆卡：{len(cards)} 张（cards.jsonl 当前版）",
        "",
        "| 权重 | card_id | type | 标题 | scope | reuse/verified |",
        "|---|---|---|---|---|---|",
    ]
    for c in cards:
        stats = c.get("stats") or {}
        lines.append(
            f"| {card_weight(c, today):.3f} | {c['card_id']} "
            f"| {c.get('type', '')} | {c.get('title', '')} "
            f"| {', '.join(c.get('scope') or [])} "
            f"| {stats.get('reuse_count', 0)}/{stats.get('verified_count', 0)} |")
    text = "\n".join(lines) + "\n"
    d.mkdir(parents=True, exist_ok=True)
    (d / "_index.md").write_text(text, encoding="utf-8")
    return text


def main(argv: list[str] | None = None) -> int:
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--vault", default=None,
                        help="内容库根（默认仓库根；material/memory 在其下）")
    ap = argparse.ArgumentParser(description="学习型记忆（PRD-598/T2）")
    sub = ap.add_subparsers(dest="cmd", required=True)

    p = sub.add_parser("retain", parents=[common], help="显式捕获一条原始记录")
    p.add_argument("--type", required=True, choices=CAPTURE_TYPES)
    p.add_argument("text")
    p.add_argument("--ref", action="append", default=[],
                   help="关联知识页路径（可重复，只引用不覆写）")
    p.add_argument("--session", default=None)
    p.add_argument("--file", default=None)
    p.add_argument("--harness", default=None)

    p = sub.add_parser("recall", parents=[common], help="本地查询 active 记忆卡")
    p.add_argument("query")
    p.add_argument("--scope", default=None)
    p.add_argument("--limit", type=int, default=10)

    p = sub.add_parser("used", parents=[common], help="采用回写 stats")
    p.add_argument("card_id")
    p.add_argument("--verified", action="store_true",
                   help="采用后已验证有效")

    args = ap.parse_args(argv)
    vault = (Path(args.vault) if args.vault
             else Path(__file__).resolve().parent.parent)
    try:
        if args.cmd == "retain":
            rec = retain(vault, args.type, args.text, refs=args.ref,
                         session=args.session, file=args.file,
                         harness=args.harness)
            print(rec["capture_id"])
        elif args.cmd == "recall":
            for c in recall(vault, args.query, scope=args.scope,
                            limit=args.limit):
                print(f"[{c['card_id']}] {c.get('title', '')}")
                print(f"  情境：{c.get('situation', '')}")
                print(f"  结论：{c.get('lesson', '')}")
        elif args.cmd == "used":
            rec = used(vault, args.card_id, verified=args.verified)
            print(f"{rec['card_id']} v{rec['version']} "
                  f"reuse={rec['stats']['reuse_count']} "
                  f"verified={rec['stats']['verified_count']}")
    except MemoryError as e:
        print(f"error: {e}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
