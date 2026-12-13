# -*- coding: utf-8 -*-
"""PRD-598/T5 测试（trend #2995）：学习型记忆验收试运行（walk test）。

运行：python -m pytest tests/test_prd598_t5_acceptance.py -q
按 T1 设计 §10 T5 行 + §7 E2 接口：
- walk test：无记忆 agent（纯函数走查器，零状态、两遍逐字节一致）
  仅凭记忆卡完成任务——golden case 在 evaluation/fixtures/memory_walk.json
  （E2 基线，只增不减），问题→期望命中卡 + lesson 必含词（不重犯纠正）；
- 全链真跑：retain 捕获 → draft 卡 → memory_gate 过闸 → promote
  （追加 active 版，模拟 E3 approve 后 apply）→ gate 再过 → recall；
  draft 阶段 recall 不命中（未经裁决不参与，§9-3）；
- 复用加权生效证据：used(verified) 回写后排序翻转、权重数值钉值、
  衰减卡排序靠后但仍可召回（只排序不删卡）；
- 链复跑 T2/T3/T4 测试子进程 exit 0。
零网络；全合成占位。
"""
import json
import subprocess
import sys
import tempfile
import unittest
from datetime import date
from pathlib import Path

SRC = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(SRC))
REPO_DIR = SRC.parent
FIXTURE = REPO_DIR / "evaluation" / "fixtures" / "memory_walk.json"
TODAY = date(2026, 12, 13)

from memory import card_weight, current_cards, memory_dir, recall, retain, used  # noqa: E402
from memory_gate import gate_summary  # noqa: E402


def build_vault(vault: Path, promote: bool = True) -> dict:
    """按真实链路建 vault：retain → draft 卡 →（promote 追加 active 版）。"""
    fx = json.loads(FIXTURE.read_text(encoding="utf-8"))
    for cap in fx["captures"]:
        retain(vault, cap["type"], cap["raw_text"], session="walk-test",
               today=TODAY)
    d = memory_dir(vault)
    rows = []
    for c in fx["cards"]:
        row = dict(c, version=1, status="draft",
                   stats={"reuse_count": 0, "verified_count": 0,
                          "last_used_at": None},
                   volatility="medium",
                   created_at="2026-12-13", updated_at="2026-12-13")
        rows.append(row)
        if promote:  # E3 approve 后 apply：追加 active 版行，旧行不动
            rows.append(dict(row, version=2, status="active"))
    with open(d / "cards.jsonl", "w", encoding="utf-8") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    return fx


def walk(vault: Path, query: str) -> list[dict]:
    """无记忆走查器：只凭 recall 结果行动，零状态。"""
    return recall(vault, query, today=TODAY)


class WalkCase(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.vault = Path(self._tmp.name)
        self.fx = build_vault(self.vault)

    def tearDown(self):
        self._tmp.cleanup()


class TestWalkGoldenCases(WalkCase):
    def test_fixture_is_e2_baseline(self):
        self.assertEqual(self.fx["schema_version"], "eval-memory-walk-1")
        self.assertGreaterEqual(len(self.fx["cases"]), 5)

    def test_gate_passes_full_chain(self):
        self.assertEqual(gate_summary(self.vault),
                         {"gate": "pass", "reasons": []})

    def test_walk_cases_hit_expected_card(self):
        for case in self.fx["cases"]:
            hits = walk(self.vault, case["query"])
            if case.get("expect_no_results"):
                self.assertEqual(hits, [], case["id"])
                continue
            self.assertTrue(hits, case["id"])
            self.assertEqual(hits[0]["card_id"], case["expected_top1"],
                             case["id"])
            if "forbidden_top1" in case:
                self.assertNotEqual(hits[0]["card_id"],
                                    case["forbidden_top1"], case["id"])
            for token in case.get("lesson_must_contain", []):
                self.assertIn(token, hits[0]["lesson"],
                              f"{case['id']} lesson 缺「{token}」")

    def test_walk_is_stateless_reproducible(self):
        for case in self.fx["cases"]:
            first = [c["card_id"] for c in walk(self.vault, case["query"])]
            second = [c["card_id"] for c in walk(self.vault, case["query"])]
            self.assertEqual(first, second, case["id"])

    def test_draft_stage_not_recallable(self):
        with tempfile.TemporaryDirectory() as t:
            vault = Path(t)
            build_vault(vault, promote=False)
            self.assertEqual(gate_summary(vault)["gate"], "pass")
            self.assertEqual(walk(vault, "PR 检查红了能合并吗"), [],
                             "draft 卡参与了 recall（§9-3 违规）")


class TestReuseWeightEvidence(unittest.TestCase):
    def _two_card_vault(self, vault: Path):
        d = memory_dir(vault)
        d.mkdir(parents=True)

        def card(n, title, lesson):
            return {"card_id": f"mem-20261213-{n:03d}", "version": 1,
                    "type": "pitfall", "title": title, "situation": "部署时",
                    "lesson": lesson, "scope": ["deploy"],
                    "source_captures": [f"cap-20261213-{n:03d}"],
                    "status": "active",
                    "stats": {"reuse_count": 0, "verified_count": 0,
                              "last_used_at": None},
                    "volatility": "medium",
                    "created_at": "2026-12-13", "updated_at": "2026-12-13"}

        rows = [card(1, "部署备份甲", "部署前备份配置"),
                card(2, "部署备份乙", "部署后备份日志")]
        (d / "cards.jsonl").write_text(
            "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows),
            encoding="utf-8")

    def test_verified_reuse_flips_ranking(self):
        with tempfile.TemporaryDirectory() as t:
            vault = Path(t)
            self._two_card_vault(vault)
            before = [c["card_id"] for c in recall(vault, "部署 备份",
                                                   today=TODAY)]
            self.assertEqual(before,
                             ["mem-20261213-001", "mem-20261213-002"])
            used(vault, "mem-20261213-002", verified=True, today=TODAY)
            used(vault, "mem-20261213-002", verified=True, today=TODAY)
            after = [c["card_id"] for c in recall(vault, "部署 备份",
                                                  today=TODAY)]
            self.assertEqual(after,
                             ["mem-20261213-002", "mem-20261213-001"],
                             "复用加权未生效：verified 回写后排序未翻转")
            weights = {c["card_id"]: card_weight(c, TODAY)
                       for c in current_cards(vault)}
            # §6 初值钉值：1 + log1p(2) + 2·log1p(2) ≈ 4.296；未用卡 = 1.0
            self.assertAlmostEqual(weights["mem-20261213-002"], 4.296,
                                   places=3)
            self.assertAlmostEqual(weights["mem-20261213-001"], 1.0,
                                   places=6)

    def test_decayed_card_ranks_last_but_recallable(self):
        with tempfile.TemporaryDirectory() as t:
            vault = Path(t)
            self._two_card_vault(vault)
            # 把甲卡改成陈年 high 卡（追加新版）：衰减近零应排乙之后
            d = memory_dir(vault)
            old = dict(current_cards(vault)[0], version=2,
                       volatility="high", created_at="2020-01-01",
                       stats={"reuse_count": 0, "verified_count": 0,
                              "last_used_at": "2020-01-01"})
            with open(d / "cards.jsonl", "a", encoding="utf-8") as f:
                f.write(json.dumps(old, ensure_ascii=False) + "\n")
            hits = [c["card_id"] for c in recall(vault, "部署 备份",
                                                 today=TODAY)]
            self.assertEqual(hits, ["mem-20261213-002", "mem-20261213-001"])


class TestChainRerun(unittest.TestCase):
    def test_t2_t3_t4_chain_green(self):
        r = subprocess.run(
            [sys.executable, "-m", "pytest", "-q",
             "tests/test_memory.py", "tests/test_memory_gate.py",
             "tests/test_prd598_t4_boundary.py"],
            capture_output=True, text=True, cwd=str(REPO_DIR))
        self.assertEqual(r.returncode, 0, r.stdout[-2000:] + r.stderr[-500:])


if __name__ == "__main__":
    unittest.main()
