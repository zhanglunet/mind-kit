# -*- coding: utf-8 -*-
"""PRD-597/T3 测试（trend #2987 的 T3 环节）：知识包契约校验闸门。
运行：uv run --with pytest python -m pytest tests/test_mindkit_bundle_gate.py -q
覆盖（T1 设计 §1.1/§2.3/§3 + 红线 R1/R3）：三原语判定（序列编号+交接、
货架同形、目录不存内容/索引不被手改）、引用溯源 R-引1~R-引4 复核
（逐条可溯源+对不上拒绝入库+append-only）、检查点（每步落盘+词表封闭+
fail 不越级）、事实一归宿（mapping 只放指针）、gate_summary 一票否决。
零网络；全合成占位。
"""
import ast
import sys
import tempfile
import unittest
from pathlib import Path

MOD_DIR = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(MOD_DIR))
MODULE_DIR = MOD_DIR
REPO_DIR = MOD_DIR.parent

from mindkit_bundle import (  # noqa: E402
    STEP_DIRS, append_provenance, build_index, run_verify, scaffold_bundle,
    write_check)
from mindkit_bundle_gate import (  # noqa: E402
    ERROR_CODES, CATALOG_CONTENT, CHECKPOINT_GAP, CITATION_MISSING,
    CITATION_UNVERIFIED, FACT_DUPLICATED, PROVENANCE_DRIFT, SEQ_SHAPE_GAP,
    SHELF_SHAPE_GAP, catalog_gate, checkpoint_gate, citation_gate,
    fact_single_home_gate, gate_summary, provenance_gate, sequence_gate,
    shelf_gate)

NOTE_OK = """---
schema: mindkit-bundle/v1
kind: note
title: 占位事实
source: material/references/src.md
anchor: L2
---
正文（占位）。
"""
QUOTE_OK = """---
schema: mindkit-bundle/v1
kind: quote
title: 占位引用
source: material/references/src.md
anchor: L3
quote: 第二行：只有脚本能确定性执行。
---
"""


def _vault_with_source(root: Path) -> Path:
    vault = root / "vault"
    (vault / "material" / "references").mkdir(parents=True)
    (vault / "material" / "references" / "src.md").write_text(
        "# 来源（占位）\n第一行占位。\n第二行：只有脚本能确定性执行。\n",
        encoding="utf-8")
    (vault / "material" / "packages").mkdir(parents=True)
    return vault


def _bundle(vault: Path, slug: str = "demo-pkg") -> Path:
    bundle = scaffold_bundle(REPO_DIR, vault, slug)
    (bundle / "shelves" / "notes" / "n001.md").write_text(
        NOTE_OK, encoding="utf-8")
    (bundle / "shelves" / "quotes" / "q001.md").write_text(
        QUOTE_OK, encoding="utf-8")
    build_index(bundle)      # 货架有卡后索引按规重建（目录原语：索引随盘面）
    return bundle


def _all_steps_pass(bundle: Path) -> None:
    for d in STEP_DIRS:
        write_check(bundle / d, "pass", "占位")


class TestPrimitives(unittest.TestCase):
    """三原语判定（§1.1）。"""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.vault = _vault_with_source(Path(self._tmp.name))
        self.bundle = _bundle(self.vault)

    def tearDown(self):
        self._tmp.cleanup()

    def test_sequence_ok(self):
        v = sequence_gate(self.bundle)
        self.assertEqual(v["gate"], "pass")

    def test_sequence_missing_handoff(self):
        """序列交接断链：01 产物缺失 → SEQ_SHAPE_GAP。"""
        (self.bundle / "01_sources" / "sources.md").unlink()
        v = sequence_gate(self.bundle)
        self.assertEqual(v["gate"], "block")
        self.assertEqual(v["reasons"][0]["code"], SEQ_SHAPE_GAP)

    def test_sequence_unnumbered_extra_dir(self):
        """无编号文件夹混入序列区 → 不算序列（SEQ_SHAPE_GAP）。"""
        (self.bundle / "99_杂dir").mkdir()
        v = sequence_gate(self.bundle)
        self.assertEqual(v["gate"], "block")

    def test_shelf_ok(self):
        self.assertEqual(shelf_gate(self.bundle)["gate"], "pass")

    def test_shelf_mixed_shape_blocks(self):
        """混形文件同架（note 架里塞 quote 形）→ SHELF_SHAPE_GAP。"""
        (self.bundle / "shelves" / "notes" / "n002.md").write_text(
            QUOTE_OK.replace("kind: quote", "kind: note"), encoding="utf-8")
        v = shelf_gate(self.bundle)
        self.assertEqual(v["gate"], "block")
        self.assertEqual(v["reasons"][0]["code"], SHELF_SHAPE_GAP)

    def test_catalog_ok(self):
        self.assertEqual(catalog_gate(self.bundle)["gate"], "pass")

    def test_catalog_index_hand_edited(self):
        """_index.md 被手改（重建不一致）→ CATALOG_CONTENT。"""
        build_index(self.bundle)
        idx = self.bundle / "_index.md"
        idx.write_text(idx.read_text("utf-8") + "\n手改一行\n", "utf-8")
        v = catalog_gate(self.bundle)
        self.assertEqual(v["gate"], "block")
        self.assertEqual(v["reasons"][0]["code"], CATALOG_CONTENT)

    def test_catalog_agents_stores_content(self):
        """AGENTS.md 超长变正文（>60 行）→ 目录不存内容被拦。"""
        agents = self.bundle / "AGENTS.md"
        agents.write_text(
            agents.read_text("utf-8")
            + "\n" + "\n".join(f"正文行{i}（占位）" for i in range(70)),
            "utf-8")
        v = catalog_gate(self.bundle)
        self.assertEqual(v["gate"], "block")
        self.assertEqual(v["reasons"][0]["code"], CATALOG_CONTENT)


class TestCitationGate(unittest.TestCase):
    """R-引1~R-引3 复核：逐条可溯源；对不上 → 拒绝入库（block）。"""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.vault = _vault_with_source(Path(self._tmp.name))
        self.bundle = _bundle(self.vault)

    def tearDown(self):
        self._tmp.cleanup()

    def test_all_traced_pass(self):
        v = citation_gate(self.bundle, self.vault)
        self.assertEqual(v["gate"], "pass")

    def test_missing_citation_blocks(self):
        """R-引1：卡不带来源引用 → CITATION_MISSING。"""
        (self.bundle / "shelves" / "notes" / "n002.md").write_text(
            NOTE_OK.replace("source: material/references/src.md", "source: ")
            .replace("anchor: L2", "anchor: "), encoding="utf-8")
        v = citation_gate(self.bundle, self.vault)
        self.assertEqual(v["gate"], "block")
        self.assertIn(CITATION_MISSING, [r["code"] for r in v["reasons"]])

    def test_untraceable_blocks(self):
        """R-引2/R-引3：引用对不上源头 → block（拒绝入库）。"""
        (self.bundle / "shelves" / "notes" / "n002.md").write_text(
            NOTE_OK.replace("src.md", "none.md"), encoding="utf-8")
        v = citation_gate(self.bundle, self.vault)
        self.assertEqual(v["gate"], "block")
        self.assertIn(CITATION_UNVERIFIED, [r["code"] for r in v["reasons"]])

    def test_quote_not_verbatim_blocks(self):
        (self.bundle / "shelves" / "quotes" / "q002.md").write_text(
            QUOTE_OK.replace("第二行：只有脚本能确定性执行。", "改过的引用"),
            encoding="utf-8")
        v = citation_gate(self.bundle, self.vault)
        self.assertEqual(v["gate"], "block")


class TestProvenanceGate(unittest.TestCase):
    """R-引4：append-only——历史行被改/被删 → PROVENANCE_DRIFT。"""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.vault = _vault_with_source(Path(self._tmp.name))
        self.bundle = _bundle(self.vault)

    def tearDown(self):
        self._tmp.cleanup()

    def test_append_only_ok(self):
        run_verify(self.bundle, self.vault)
        baseline = (self.bundle / "04_verify" / "provenance.md").read_text(
            "utf-8")
        v = provenance_gate(self.bundle, baseline)
        self.assertEqual(v["gate"], "pass")

    def test_history_rewritten_blocks(self):
        run_verify(self.bundle, self.vault)
        p = self.bundle / "04_verify" / "provenance.md"
        p.write_text("| 篡改 |\n", "utf-8")
        v = provenance_gate(self.bundle, "| entry |")
        self.assertEqual(v["gate"], "block")
        self.assertEqual(v["reasons"][0]["code"], PROVENANCE_DRIFT)

    def test_rows_malformed_blocks(self):
        append_provenance(self.bundle, [])
        (self.bundle / "04_verify" / "provenance.md").write_text(
            "| entry | source | anchor | verdict | reason |\n|---|---|---|"
            "---|---|\n| 只有三列 |\n", "utf-8")
        v = provenance_gate(self.bundle, None)
        self.assertEqual(v["gate"], "block")


class TestCheckpointGate(unittest.TestCase):
    """检查点：每步落盘、首行词表封闭、fail 不越级。"""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.vault = _vault_with_source(Path(self._tmp.name))
        self.bundle = _bundle(self.vault)

    def tearDown(self):
        self._tmp.cleanup()

    def test_all_pass_ok(self):
        _all_steps_pass(self.bundle)
        self.assertEqual(checkpoint_gate(self.bundle)["gate"], "pass")

    def test_missing_check_blocks(self):
        (self.bundle / "03_compile" / "check.md").unlink()
        v = checkpoint_gate(self.bundle)
        self.assertEqual(v["gate"], "block")
        self.assertEqual(v["reasons"][0]["code"], CHECKPOINT_GAP)

    def test_open_vocab_blocks(self):
        """首行不是 pass/fail: → 词表不封闭，拦。"""
        _all_steps_pass(self.bundle)
        (self.bundle / "02_extract" / "check.md").write_text(
            "大概没问题\n", "utf-8")
        v = checkpoint_gate(self.bundle)
        self.assertEqual(v["gate"], "block")

    def test_pass_after_fail_blocks(self):
        """前步 fail 后步 pass → 越级，拦（fail 停在该步）。"""
        _all_steps_pass(self.bundle)
        write_check(self.bundle / "02_extract", "fail", "占位原因")
        v = checkpoint_gate(self.bundle)
        self.assertEqual(v["gate"], "block")
        self.assertIn(CHECKPOINT_GAP, [r["code"] for r in v["reasons"]])


class TestFactSingleHome(unittest.TestCase):
    """R3/§2.3：一事实一归宿——mapping 只放指针；quote 正文不在包内复存。"""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.vault = _vault_with_source(Path(self._tmp.name))
        self.bundle = _bundle(self.vault)

    def tearDown(self):
        self._tmp.cleanup()

    def test_pointer_mapping_ok(self):
        out = self.bundle / "03_compile" / "output"
        out.mkdir(parents=True, exist_ok=True)
        (out / "mapping.md").write_text(
            "| 条目 | _wiki 目标 | 状态 |\n|---|---|---|\n"
            "| [n001](../../shelves/notes/n001.md) | _wiki/x.md | 待编译 |\n",
            "utf-8")
        self.assertEqual(fact_single_home_gate(self.bundle)["gate"], "pass")

    def test_mapping_copies_body_blocks(self):
        """mapping 里复制条目正文（frontmatter 形状）→ FACT_DUPLICATED。"""
        out = self.bundle / "03_compile" / "output"
        out.mkdir(parents=True, exist_ok=True)
        (out / "mapping.md").write_text(NOTE_OK, encoding="utf-8")
        v = fact_single_home_gate(self.bundle)
        self.assertEqual(v["gate"], "block")
        self.assertEqual(v["reasons"][0]["code"], FACT_DUPLICATED)

    def test_quote_duplicated_in_report_blocks(self):
        """quote 原文被复抄进汇报页 → 同一事实存两处，拦。"""
        out = self.bundle / "05_report" / "output"
        out.mkdir(parents=True, exist_ok=True)
        (out / "report.md").write_text(
            "汇报（占位）：第二行：只有脚本能确定性执行。\n", "utf-8")
        v = fact_single_home_gate(self.bundle)
        self.assertEqual(v["gate"], "block")


class TestGateSummary(unittest.TestCase):
    """多闸一票否决 + 全过放行。"""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.vault = _vault_with_source(Path(self._tmp.name))
        self.bundle = _bundle(self.vault)

    def tearDown(self):
        self._tmp.cleanup()

    def test_clean_package_passes(self):
        run_verify(self.bundle, self.vault)
        _all_steps_pass(self.bundle)
        out = self.bundle / "03_compile" / "output"
        out.mkdir(parents=True, exist_ok=True)
        (out / "mapping.md").write_text(
            "| 条目 | _wiki 目标 | 状态 |\n|---|---|---|\n"
            "| [n001](../../shelves/notes/n001.md) | _wiki/x.md | 待编译 |\n",
            "utf-8")
        build_index(self.bundle)          # check 首行已变，索引按规重建后再过闸
        s = gate_summary(self.bundle, self.vault)
        self.assertEqual(s["gate"], "pass", s["reasons"])

    def test_one_veto_blocks(self):
        run_verify(self.bundle, self.vault)
        _all_steps_pass(self.bundle)
        (self.bundle / "shelves" / "notes" / "bad.md").write_text(
            NOTE_OK.replace("src.md", "none.md"), encoding="utf-8")
        s = gate_summary(self.bundle, self.vault)
        self.assertEqual(s["gate"], "block")
        codes = {r["code"] for r in s["reasons"]}
        self.assertIn(CITATION_UNVERIFIED, codes)
        self.assertTrue(codes <= set(ERROR_CODES))


class TestZeroNetwork(unittest.TestCase):
    def test_no_net_no_subprocess(self):
        tree = ast.parse(
            (MODULE_DIR / "mindkit_bundle_gate.py").read_text("utf-8"))
        banned = {"urllib", "requests", "socket", "http", "subprocess"}
        for n in ast.walk(tree):
            if isinstance(n, ast.Import):
                for a in n.names:
                    self.assertNotIn(a.name.split(".")[0], banned, a.name)
            elif isinstance(n, ast.ImportFrom) and n.module:
                self.assertNotIn(n.module.split(".")[0], banned, n.module)


if __name__ == "__main__":
    unittest.main()
