# -*- coding: utf-8 -*-
"""PRD-598/T3 测试（trend #2993）：记忆契约校验闸门 + E4 写集接入。

运行：python -m pytest tests/test_memory_gate.py -q
覆盖（T1 设计 §3 schema / §5.2 reflect 检查点 / §7 E4 接口）：
schema 校验（captures/cards 字段齐全、词表封闭、id 形态）/ 溯源校验
（source_captures 对得上、refs 路径存在，对不上拒绝入库）/ append-only
不变量（旧行未被改写、id 唯一、version 递增）/ reflect 检查点脚本化
（三段齐全、lesson 非原文复述、类型守恒、一 capture 一卡、同 scope
重复卡建议合并）/ E4 validate_write_set 对 material/memory/*.jsonl 的
分发（.md 既有行为不动）。零网络；全合成占位，tmp vault。
"""
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

MOD_DIR = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(MOD_DIR))

from memory_gate import gate_summary, reflect_problems  # noqa: E402
import validate_write_set as vws  # noqa: E402

CAP = {
    "capture_id": "cap-20261213-001", "type": "correction",
    "raw_text": "昨天把红着的流水线直接合了，结果回滚了半天",
    "source": {"date": "2026-12-13", "session": "demo"},
    "captured_at": "2026-12-13",
}


def make_card(**over):
    card = {
        "card_id": "mem-20261213-001", "version": 1, "type": "correction",
        "title": "合并前先看 CI", "situation": "准备合并 PR 时",
        "lesson": "CI 红绝不合并，先诊断根因再等裁决",
        "scope": ["github"], "source_captures": ["cap-20261213-001"],
        "status": "active",
        "stats": {"reuse_count": 0, "verified_count": 0,
                  "last_used_at": None},
        "volatility": "medium",
        "created_at": "2026-12-13", "updated_at": "2026-12-13",
    }
    card.update(over)
    return card


class GateCase(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.vault = Path(self._tmp.name)
        self.mem = self.vault / "material" / "memory"
        self.mem.mkdir(parents=True)

    def tearDown(self):
        self._tmp.cleanup()

    def write(self, name, rows):
        text = "".join(
            (r if isinstance(r, str) else json.dumps(r, ensure_ascii=False))
            + "\n" for r in rows)
        (self.mem / name).write_text(text, encoding="utf-8")
        return text

    def reasons(self, **kw):
        return gate_summary(self.vault, **kw)["reasons"]

    def assert_code(self, code, **kw):
        rs = self.reasons(**kw)
        self.assertTrue(any(r.startswith(code) for r in rs),
                        f"期望 {code}，实际 {rs}")


class TestCleanPass(GateCase):
    def test_empty_memory_dir_passes(self):
        self.assertEqual(gate_summary(self.vault),
                         {"gate": "pass", "reasons": []})

    def test_traced_active_card_passes(self):
        self.write("captures.jsonl", [CAP])
        self.write("cards.jsonl", [make_card()])
        self.assertEqual(gate_summary(self.vault)["gate"], "pass")

    def test_refs_existing_path_passes(self):
        page = self.vault / "material" / "note.md"
        page.write_text("# 占位\n", encoding="utf-8")
        self.write("captures.jsonl", [dict(CAP, refs=["material/note.md"])])
        self.write("cards.jsonl", [make_card(refs=["material/note.md"])])
        self.assertEqual(gate_summary(self.vault)["gate"], "pass")


class TestSchema(GateCase):
    def test_bad_json_line(self):
        self.write("captures.jsonl", ["{不是 json"])
        self.assert_code("SCHEMA_GAP")

    def test_capture_bad_type_and_id_shape(self):
        self.write("captures.jsonl",
                   [dict(CAP, capture_id="x1", type="idea")])
        self.assert_code("SCHEMA_GAP")

    def test_capture_source_needs_date_and_session_or_file(self):
        self.write("captures.jsonl", [dict(CAP, source={"harness": "x"})])
        self.assert_code("SCHEMA_GAP")

    def test_card_missing_source_captures(self):
        self.write("captures.jsonl", [CAP])
        card = make_card()
        del card["source_captures"]
        self.write("cards.jsonl", [card])
        self.assert_code("SCHEMA_GAP")

    def test_card_bad_status_version_stats(self):
        self.write("captures.jsonl", [CAP])
        self.write("cards.jsonl", [make_card(
            status="live", version=0,
            stats={"reuse_count": -1, "verified_count": 0,
                   "last_used_at": None})])
        self.assert_code("SCHEMA_GAP")

    def test_card_empty_scope_and_lesson(self):
        self.write("captures.jsonl", [CAP])
        self.write("cards.jsonl", [make_card(scope=[], lesson="  ")])
        self.assert_code("SCHEMA_GAP")


class TestTrace(GateCase):
    def test_source_capture_not_found_rejected(self):
        self.write("captures.jsonl", [CAP])
        self.write("cards.jsonl",
                   [make_card(source_captures=["cap-20261213-999"])])
        self.assert_code("TRACE_MISSING")

    def test_refs_path_missing_rejected(self):
        self.write("captures.jsonl", [CAP])
        self.write("cards.jsonl", [make_card(refs=["material/不存在.md"])])
        self.assert_code("TRACE_MISSING")


class TestAppendOnly(GateCase):
    def test_pure_append_passes(self):
        base = self.write("captures.jsonl", [CAP])
        cap2 = dict(CAP, capture_id="cap-20261213-002",
                    raw_text="另一条原始记录")
        self.write("captures.jsonl", [CAP, cap2])
        self.assertEqual(
            gate_summary(self.vault, base={"captures": base})["gate"],
            "pass")

    def test_edited_old_line_drifts(self):
        base = self.write("captures.jsonl", [CAP])
        self.write("captures.jsonl",
                   [dict(CAP, raw_text="被改写过的原文")])
        self.assert_code("APPEND_ONLY_DRIFT", base={"captures": base})

    def test_duplicate_capture_id_drifts(self):
        self.write("captures.jsonl", [CAP, CAP])
        self.assert_code("APPEND_ONLY_DRIFT")

    def test_card_version_not_increasing_drifts(self):
        self.write("captures.jsonl", [CAP])
        self.write("cards.jsonl",
                   [make_card(version=2), make_card(version=2)])
        self.assert_code("APPEND_ONLY_DRIFT")


class TestReflectCheckpoint(GateCase):
    def test_lesson_restating_raw_text_rejected(self):
        self.write("captures.jsonl", [CAP])
        self.write("cards.jsonl", [make_card(lesson=CAP["raw_text"])])
        self.assert_code("REFLECT_GAP")

    def test_type_mismatch_rejected(self):
        self.write("captures.jsonl", [CAP])
        self.write("cards.jsonl", [make_card(type="decision")])
        self.assert_code("REFLECT_GAP")

    def test_one_capture_one_card(self):
        self.write("captures.jsonl", [CAP])
        other = make_card(card_id="mem-20261213-002", title="另一张",
                          lesson="完全不同的结论内容在这里")
        self.write("cards.jsonl", [make_card(), other])
        self.assert_code("REFLECT_GAP")

    def test_duplicate_lesson_same_scope_suggests_merge(self):
        cap2 = dict(CAP, capture_id="cap-20261213-002",
                    raw_text="又一次差点合了没过检查的分支")
        self.write("captures.jsonl", [CAP, cap2])
        dup = make_card(card_id="mem-20261213-002",
                        source_captures=["cap-20261213-002"],
                        lesson="CI 红绝不合并，先诊断根因再等裁决！")
        self.write("cards.jsonl", [make_card(), dup])
        self.assert_code("DUPLICATE_CARD")

    def test_draft_card_also_checked(self):
        self.write("captures.jsonl", [CAP])
        self.write("cards.jsonl",
                   [make_card(status="draft", lesson=CAP["raw_text"])])
        self.assert_code("REFLECT_GAP")

    def test_superseded_current_version_not_reflect_checked(self):
        self.write("captures.jsonl", [CAP])
        self.write("cards.jsonl", [make_card(
            status="superseded", lesson=CAP["raw_text"])])
        self.assertEqual(gate_summary(self.vault)["gate"], "pass")

    def test_reflect_problems_single_card(self):
        self.write("captures.jsonl", [CAP])
        self.write("cards.jsonl", [make_card()])
        self.assertEqual(
            reflect_problems(self.vault, "mem-20261213-001"), [])
        # 追加新版（lesson 退化为原文复述）后当前版过不了检查点
        with open(self.mem / "cards.jsonl", "a", encoding="utf-8") as f:
            f.write(json.dumps(
                make_card(lesson=CAP["raw_text"], version=2),
                ensure_ascii=False) + "\n")
        probs = reflect_problems(self.vault, "mem-20261213-001")
        self.assertTrue(any(p.startswith("REFLECT_GAP") for p in probs),
                        probs)


class TestScopeLimit(GateCase):
    def test_captures_scope_ignores_card_problems(self):
        self.write("captures.jsonl", [CAP])
        self.write("cards.jsonl", [make_card(status="live")])
        self.assertEqual(
            gate_summary(self.vault, scope={"captures"})["gate"], "pass")
        self.assertEqual(gate_summary(self.vault)["gate"], "fail")


class TestCli(GateCase):
    def run_cli(self, *args):
        return subprocess.run(
            [sys.executable, str(MOD_DIR / "memory_gate.py"),
             "--vault", str(self.vault), *args],
            capture_output=True, text=True)

    def test_cli_pass_and_fail_exit_codes(self):
        self.write("captures.jsonl", [CAP])
        self.write("cards.jsonl", [make_card()])
        self.assertEqual(self.run_cli().returncode, 0)
        self.write("cards.jsonl",
                   [make_card(source_captures=["cap-20261213-999"])])
        r = self.run_cli()
        self.assertEqual(r.returncode, 1)
        self.assertIn("TRACE_MISSING", r.stdout)

    def test_cli_card_checkpoint(self):
        self.write("captures.jsonl", [CAP])
        self.write("cards.jsonl", [make_card()])
        self.assertEqual(
            self.run_cli("--card", "mem-20261213-001").returncode, 0)
        self.assertEqual(
            self.run_cli("--card", "mem-不存在").returncode, 2)


class TestWriteSetIntegration(GateCase):
    def test_check_page_dispatches_memory_jsonl(self):
        self.write("captures.jsonl", [CAP])
        self.write("cards.jsonl",
                   [make_card(source_captures=["cap-20261213-999"])])
        status, problems = vws.check_page(
            self.vault, "material/memory/cards.jsonl")
        self.assertEqual(status, "checked")
        self.assertTrue(any("TRACE_MISSING" in p for p in problems),
                        problems)

    def test_check_page_clean_memory_passes(self):
        self.write("captures.jsonl", [CAP])
        self.write("cards.jsonl", [make_card()])
        status, problems = vws.check_page(
            self.vault, "material/memory/cards.jsonl")
        self.assertEqual((status, problems), ("checked", []))

    def test_porcelain_includes_memory_jsonl_only(self):
        out = (" M material/memory/cards.jsonl\0"
               " M material/memory/captures.jsonl\0"
               " M material/other.jsonl\0"
               " M material/note.md\0")
        paths = vws._parse_porcelain_z(out)
        self.assertIn("material/memory/cards.jsonl", paths)
        self.assertIn("material/memory/captures.jsonl", paths)
        self.assertNotIn("material/other.jsonl", paths)
        self.assertIn("material/note.md", paths)


if __name__ == "__main__":
    unittest.main()
