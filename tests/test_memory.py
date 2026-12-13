# -*- coding: utf-8 -*-
"""PRD-598/T2 测试（trend #2992）：学习型记忆最小实现。

运行：python -m pytest tests/test_memory.py -q
覆盖（T1 设计 §2/§3/§4/§6 + §9 定案）：retain 追加捕获（append-only、
capture_id 日内递增、type 封闭词表、溯源 source 含 date+harness 字段）/
recall 独立查询（只读当前版、draft/superseded/retired 不参与、scope 过滤、
权重排序：reuse/verified 对数饱和 + 保鲜三档半衰期衰减）/used 回写 stats
追加新版行（旧行不动）/_index.md 生成（权重排序清单、两跑逐字节一致）/
CLI 三命令。零网络；全合成占位，tmp vault。
"""
import json
import subprocess
import sys
import tempfile
import unittest
from datetime import date
from pathlib import Path

MOD_DIR = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(MOD_DIR))

from memory import (  # noqa: E402
    MemoryError, card_weight, current_cards, memory_dir, recall, rebuild_index,
    retain, used)

TODAY = date(2026, 12, 13)


def make_card(card_id="mem-20261213-001", version=1, status="active",
              title="合并前先看 CI", situation="准备合并 PR 时",
              lesson="CI 红绝不合并，先诊断再等裁决",
              scope=("github",), reuse=0, verified=0, last_used=None,
              volatility="medium", created="2026-12-13"):
    return {
        "card_id": card_id, "version": version, "type": "correction",
        "title": title, "situation": situation, "lesson": lesson,
        "scope": list(scope), "source_captures": ["cap-20261213-001"],
        "status": status,
        "stats": {"reuse_count": reuse, "verified_count": verified,
                  "last_used_at": last_used},
        "volatility": volatility,
        "created_at": created, "updated_at": created,
    }


class MemoryCase(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.vault = Path(self._tmp.name)

    def tearDown(self):
        self._tmp.cleanup()

    def write_cards(self, cards):
        d = memory_dir(self.vault)
        d.mkdir(parents=True, exist_ok=True)
        with open(d / "cards.jsonl", "a", encoding="utf-8") as f:
            for c in cards:
                f.write(json.dumps(c, ensure_ascii=False) + "\n")

    def read_lines(self, name):
        p = memory_dir(self.vault) / name
        return p.read_text(encoding="utf-8").splitlines() if p.exists() else []


class TestRetain(MemoryCase):
    def test_retain_appends_capture_with_schema(self):
        rec = retain(self.vault, "correction", "合并红 CI 被拦下",
                     refs=["_wiki/concepts/ci.md"], session="s-1",
                     harness="claude-code", today=TODAY)
        self.assertEqual(rec["capture_id"], "cap-20261213-001")
        self.assertEqual(rec["type"], "correction")
        self.assertEqual(rec["raw_text"], "合并红 CI 被拦下")
        self.assertEqual(rec["refs"], ["_wiki/concepts/ci.md"])
        self.assertEqual(rec["captured_at"], "2026-12-13")
        self.assertEqual(rec["source"]["date"], "2026-12-13")
        self.assertEqual(rec["source"]["session"], "s-1")
        self.assertEqual(rec["source"]["harness"], "claude-code")
        lines = self.read_lines("captures.jsonl")
        self.assertEqual(len(lines), 1)
        self.assertEqual(json.loads(lines[0])["capture_id"],
                         "cap-20261213-001")

    def test_capture_id_increments_within_day(self):
        retain(self.vault, "decision", "拍板一", today=TODAY)
        rec = retain(self.vault, "pitfall", "坑一", today=TODAY)
        self.assertEqual(rec["capture_id"], "cap-20261213-002")
        rec = retain(self.vault, "pitfall", "坑二", today=date(2026, 12, 14))
        self.assertEqual(rec["capture_id"], "cap-20261214-001")

    def test_retain_is_append_only(self):
        retain(self.vault, "decision", "第一条", today=TODAY)
        before = self.read_lines("captures.jsonl")
        retain(self.vault, "decision", "第二条", today=TODAY)
        after = self.read_lines("captures.jsonl")
        self.assertEqual(after[:len(before)], before)
        self.assertEqual(len(after), len(before) + 1)

    def test_retain_rejects_unknown_type_and_empty_text(self):
        with self.assertRaises(MemoryError):
            retain(self.vault, "note", "x", today=TODAY)
        with self.assertRaises(MemoryError):
            retain(self.vault, "decision", "  ", today=TODAY)
        self.assertEqual(self.read_lines("captures.jsonl"), [])

    def test_retain_lands_under_material_memory(self):
        retain(self.vault, "decision", "落盘位置", today=TODAY)
        self.assertTrue(
            (self.vault / "material" / "memory" / "captures.jsonl").exists())


class TestRecall(MemoryCase):
    def test_recall_returns_active_current_version_only(self):
        self.write_cards([
            make_card(version=1, title="旧版标题"),
            make_card(version=2, title="新版标题"),
            make_card(card_id="mem-20261213-002", status="draft",
                      title="草稿卡 CI"),
            make_card(card_id="mem-20261213-003", status="superseded",
                      title="被取代 CI"),
            make_card(card_id="mem-20261213-004", status="retired",
                      title="已退役 CI"),
        ])
        got = recall(self.vault, "CI", today=TODAY)
        self.assertEqual([c["card_id"] for c in got], ["mem-20261213-001"])
        self.assertEqual(got[0]["title"], "新版标题")

    def test_recall_scope_filter(self):
        self.write_cards([
            make_card(card_id="mem-20261213-001", scope=("github",)),
            make_card(card_id="mem-20261213-002", scope=("feishu",),
                      title="飞书 CI 通知"),
        ])
        got = recall(self.vault, "CI", scope="feishu", today=TODAY)
        self.assertEqual([c["card_id"] for c in got], ["mem-20261213-002"])

    def test_recall_no_match_returns_empty(self):
        self.write_cards([make_card()])
        self.assertEqual(recall(self.vault, "量子计算", today=TODAY), [])

    def test_recall_without_cards_file_returns_empty(self):
        self.assertEqual(recall(self.vault, "CI", today=TODAY), [])

    def test_recall_ranks_by_weight(self):
        self.write_cards([
            make_card(card_id="mem-20261213-001", reuse=0, verified=0),
            make_card(card_id="mem-20261213-002", reuse=5, verified=3,
                      last_used="2026-12-12"),
        ])
        got = recall(self.vault, "CI", today=TODAY)
        self.assertEqual(got[0]["card_id"], "mem-20261213-002")

    def test_recall_does_not_write(self):
        self.write_cards([make_card()])
        before = self.read_lines("cards.jsonl")
        recall(self.vault, "CI", today=TODAY)
        self.assertEqual(self.read_lines("cards.jsonl"), before)


class TestWeight(unittest.TestCase):
    def test_weight_grows_with_reuse_and_verified(self):
        base = card_weight(make_card(), TODAY)
        reused = card_weight(make_card(reuse=3, last_used="2026-12-13"),
                             TODAY)
        verified = card_weight(
            make_card(reuse=3, verified=3, last_used="2026-12-13"), TODAY)
        self.assertGreater(reused, base)
        self.assertGreater(verified, reused)

    def test_weight_decays_by_volatility_half_life(self):
        # high 半衰期 30 天：30 天未用 → 衰减因子约 0.5
        fresh = card_weight(make_card(volatility="high",
                                      last_used="2026-12-13"), TODAY)
        stale = card_weight(make_card(volatility="high",
                                      last_used="2026-11-13"), TODAY)
        self.assertAlmostEqual(stale / fresh, 0.5, places=6)
        # low 半衰期 365 天：同样 30 天衰减远小于 high
        stale_low = card_weight(make_card(volatility="low",
                                          last_used="2026-11-13"), TODAY)
        fresh_low = card_weight(make_card(volatility="low",
                                          last_used="2026-12-13"), TODAY)
        self.assertGreater(stale_low / fresh_low, 0.9)


class TestUsed(MemoryCase):
    def test_used_appends_new_version_with_stats(self):
        self.write_cards([make_card(reuse=1, verified=0)])
        before = self.read_lines("cards.jsonl")
        rec = used(self.vault, "mem-20261213-001", verified=True,
                   today=TODAY)
        self.assertEqual(rec["version"], 2)
        self.assertEqual(rec["stats"]["reuse_count"], 2)
        self.assertEqual(rec["stats"]["verified_count"], 1)
        self.assertEqual(rec["stats"]["last_used_at"], "2026-12-13")
        after = self.read_lines("cards.jsonl")
        self.assertEqual(after[:len(before)], before)  # 旧行不动
        cur = current_cards(self.vault)
        self.assertEqual(cur[0]["version"], 2)

    def test_used_unknown_card_rejected(self):
        with self.assertRaises(MemoryError):
            used(self.vault, "mem-20261213-999", today=TODAY)


class TestIndex(MemoryCase):
    def test_index_lists_active_cards_by_weight(self):
        self.write_cards([
            make_card(card_id="mem-20261213-001", title="低权重卡"),
            make_card(card_id="mem-20261213-002", title="高权重卡",
                      reuse=9, verified=4, last_used="2026-12-12"),
            make_card(card_id="mem-20261213-003", title="草稿卡",
                      status="draft"),
        ])
        retain(self.vault, "decision", "一条捕获", today=TODAY)
        text = rebuild_index(self.vault, today=TODAY)
        self.assertIn("高权重卡", text)
        self.assertIn("低权重卡", text)
        self.assertLess(text.index("高权重卡"), text.index("低权重卡"))
        self.assertNotIn("草稿卡", text)
        on_disk = (memory_dir(self.vault) / "_index.md").read_text(
            encoding="utf-8")
        self.assertEqual(on_disk, text)

    def test_index_deterministic(self):
        self.write_cards([make_card()])
        a = rebuild_index(self.vault, today=TODAY)
        b = rebuild_index(self.vault, today=TODAY)
        self.assertEqual(a, b)

    def test_retain_regenerates_index(self):
        retain(self.vault, "pitfall", "触发索引生成", today=TODAY)
        self.assertTrue((memory_dir(self.vault) / "_index.md").exists())


class TestCli(MemoryCase):
    def run_cli(self, *argv):
        return subprocess.run(
            [sys.executable, str(MOD_DIR / "memory.py"),
             *argv, "--vault", str(self.vault)],
            capture_output=True, text=True)

    def test_cli_retain_recall_used_roundtrip(self):
        r = self.run_cli("retain", "--type", "correction",
                         "CI 红不能合并", "--session", "s-1")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("cap-", r.stdout)
        self.write_cards([make_card()])
        r = self.run_cli("recall", "CI")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("合并前先看 CI", r.stdout)
        r = self.run_cli("used", "mem-20261213-001", "--verified")
        self.assertEqual(r.returncode, 0, r.stderr)
        cur = current_cards(self.vault)
        self.assertEqual(cur[0]["stats"]["verified_count"], 1)

    def test_cli_bad_type_fails(self):
        r = self.run_cli("retain", "--type", "note", "x")
        self.assertNotEqual(r.returncode, 0)


if __name__ == "__main__":
    unittest.main()
