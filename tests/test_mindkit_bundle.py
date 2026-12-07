# -*- coding: utf-8 -*-
"""PRD-597/T2 测试（trend #2986 的 T2 环节）：mind-kit 知识包 ICM 化最小实现。
运行：uv run --with pytest python -m pytest tests/test_mindkit_bundle.py -q
覆盖（T1 设计 §2/§3 + 红线 R1/R3/R6）：脚手架按 §2.2 目标树落盘/三货架同形
（同一 frontmatter 字段集）/引用溯源 R-引1~R-引5（存在+锚点定位+逐字比对+
fail-close+append-only）/check.md 首行 pass|fail:/链接解析（W6）/索引可重建/
内容库盘点/CLI/AST 零网络零子进程。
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
TPL_DIR = REPO_DIR / "templates" / "package"

from mindkit_bundle import (  # noqa: E402
    CATALOG_FILES, SHELF_KINDS, STEP_DIRS, BundleError, append_provenance,
    build_index, collect_citations, inventory, main, resolve_links,
    run_verify, scaffold_bundle, verify_citation, write_check)


def _mk_vault(root: Path) -> Path:
    """合成内容库骨架（init-vault.sh 的最小子集，仅测试用）。"""
    for d in ("material/references", "material/packages", "raw/clippings",
              "_wiki/concepts", "_wiki/summaries", "writing"):
        (root / d).mkdir(parents=True, exist_ok=True)
    return root


def _mk_source(vault: Path, lines: list[str]) -> str:
    rel = "material/references/src.md"
    (vault / rel).write_text("\n".join(lines) + "\n", encoding="utf-8")
    return rel


class TestScaffold(unittest.TestCase):
    """脚手架：包按 §2.2 目标树落盘；不覆盖已有；slug 合法性。"""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        self.vault = _mk_vault(self.root / "vault")
        self.bundle = self.vault / "material" / "packages" / "demo-pkg"

    def tearDown(self):
        self._tmp.cleanup()

    def test_target_tree_complete(self):
        scaffold_bundle(REPO_DIR, self.vault, "demo-pkg")
        for d in STEP_DIRS:
            self.assertTrue((self.bundle / d).is_dir(), d)
            self.assertTrue((self.bundle / d / "CONTEXT.md").is_file(), d)
            self.assertTrue((self.bundle / d / "check.md").is_file(), d)
        for kind in SHELF_KINDS:
            self.assertTrue((self.bundle / "shelves" / f"{kind}s").is_dir())
        self.assertTrue((self.bundle / "_templates").is_dir())
        for f in CATALOG_FILES:
            self.assertTrue((self.bundle / f).is_file(), f)

    def test_check_seeded_fail_not_run(self):
        """新包每步 check.md 诚实写「fail: 未跑」——状态在磁盘上（W3）。"""
        scaffold_bundle(REPO_DIR, self.vault, "demo-pkg")
        for d in STEP_DIRS:
            first = (self.bundle / d / "check.md").read_text(
                encoding="utf-8").splitlines()[0]
            self.assertTrue(first.startswith("fail:"), (d, first))

    def test_refuses_overwrite(self):
        scaffold_bundle(REPO_DIR, self.vault, "demo-pkg")
        with self.assertRaises(BundleError):
            scaffold_bundle(REPO_DIR, self.vault, "demo-pkg")

    def test_rejects_bad_slug(self):
        for bad in ("Demo", "demo pkg", "../escape", ""):
            with self.assertRaises(BundleError):
                scaffold_bundle(REPO_DIR, self.vault, bad)

    def test_agents_routes_only(self):
        """AGENTS.md 是目录：只路由不存正文（R3）。"""
        scaffold_bundle(REPO_DIR, self.vault, "demo-pkg")
        text = (self.bundle / "AGENTS.md").read_text(encoding="utf-8")
        self.assertIn("demo-pkg", text)
        for d in STEP_DIRS:
            self.assertIn(d, text)
        self.assertLessEqual(len(text.splitlines()), 60)


class TestShelfUniformity(unittest.TestCase):
    """货架同形：同架文件共用同一模板（同一 frontmatter 字段集）。"""

    def test_templates_three_kinds(self):
        for kind in SHELF_KINDS:
            f = TPL_DIR / "_templates" / f"{kind}.md"
            self.assertTrue(f.is_file(), f)

    def test_template_fieldsets(self):
        """三种模板字段集：note/concept 同集；quote 多一个逐字 quote 字段。"""
        from mindkit_bundle import parse_frontmatter
        sets = {}
        for kind in SHELF_KINDS:
            meta, _ = parse_frontmatter(
                (TPL_DIR / "_templates" / f"{kind}.md").read_text("utf-8"))
            sets[kind] = set(meta)
            for req in ("schema", "kind", "title", "source", "anchor"):
                self.assertIn(req, meta, (kind, req))
        self.assertEqual(sets["note"], sets["concept"])
        self.assertEqual(sets["quote"] - sets["note"], {"quote"})


class TestCitationVerify(unittest.TestCase):
    """R-引1~R-引2：来源存在 + 锚点定位 + 引用卡逐字比对。"""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        self.vault = _mk_vault(self.root / "vault")
        self.rel = _mk_source(self.vault, [
            "# 来源（占位）", "第一行占位。", "第二行：只有脚本能确定性执行。"])

    def tearDown(self):
        self._tmp.cleanup()

    def test_pass_line_anchor(self):
        r = verify_citation(self.vault, self.rel, "L3",
                            quote="第二行：只有脚本能确定性执行。")
        self.assertTrue(r["ok"], r)

    def test_source_missing_fails(self):
        r = verify_citation(self.vault, "material/references/none.md", "L1")
        self.assertFalse(r["ok"])

    def test_anchor_out_of_range_fails(self):
        r = verify_citation(self.vault, self.rel, "L99")
        self.assertFalse(r["ok"])

    def test_anchor_bad_format_fails(self):
        r = verify_citation(self.vault, self.rel, "第3行")
        self.assertFalse(r["ok"])

    def test_quote_not_verbatim_fails(self):
        """引用卡逐字比对：改一个字都不行（R-引2）。"""
        r = verify_citation(self.vault, self.rel, "L3", quote="脚本能确定性执行")
        self.assertFalse(r["ok"])

    def test_path_escape_fails(self):
        r = verify_citation(self.vault, "../outside.md", "L1")
        self.assertFalse(r["ok"])

    def test_source_never_modified(self):
        """R-引5：校验只读来源。"""
        before = (self.vault / self.rel).read_bytes()
        verify_citation(self.vault, self.rel, "L3")
        self.assertEqual(before, (self.vault / self.rel).read_bytes())


def _mk_bundle_with_notes(vault: Path, notes: list[tuple[str, str]]) -> Path:
    """按 §2.2 落一个最小包并往货架塞条目：notes = [(frontmatter 正文, 文件名)]。"""
    bundle = vault / "material" / "packages" / "demo-pkg"
    scaffold_bundle(REPO_DIR, vault, "demo-pkg")
    for body, name in notes:
        (bundle / "shelves" / name.split("/")[0] / name.split("/")[1]
         ).write_text(body, encoding="utf-8")
    return bundle


NOTE_TMPL = """---
schema: mindkit-bundle/v1
kind: note
title: 占位事实 {i}
source: {src}
anchor: L2
---
正文（占位）。
"""

QUOTE_TMPL = """---
schema: mindkit-bundle/v1
kind: quote
title: 占位引用 {i}
source: {src}
anchor: L3
quote: 第二行：只有脚本能确定性执行。
---
"""


class TestRunVerify(unittest.TestCase):
    """R-引3/R-引4：逐条核对 → provenance append-only；fail-close 写 check。"""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        self.vault = _mk_vault(self.root / "vault")
        self.rel = _mk_source(self.vault, [
            "# 来源（占位）", "第一行占位。", "第二行：只有脚本能确定性执行。"])

    def tearDown(self):
        self._tmp.cleanup()

    def test_all_pass(self):
        bundle = _mk_bundle_with_notes(self.vault, [
            (NOTE_TMPL.format(i=1, src=self.rel), "notes/n001.md"),
            (QUOTE_TMPL.format(i=1, src=self.rel), "quotes/q001.md")])
        s = run_verify(bundle, self.vault)
        self.assertEqual(s["verdict"], "pass")
        self.assertEqual(s["total"], 2)
        first = (bundle / "04_verify" / "check.md").read_text(
            "utf-8").splitlines()[0]
        self.assertEqual(first, "pass")

    def test_fail_close(self):
        """任一引用对不上 → 拒绝入库：verdict fail，check.md 首行 fail:。"""
        bad = NOTE_TMPL.format(i=2, src="material/references/none.md")
        bundle = _mk_bundle_with_notes(self.vault, [
            (NOTE_TMPL.format(i=1, src=self.rel), "notes/n001.md"),
            (bad, "notes/n002.md")])
        s = run_verify(bundle, self.vault)
        self.assertEqual(s["verdict"], "fail")
        self.assertEqual(len(s["failures"]), 1)
        first = (bundle / "04_verify" / "check.md").read_text(
            "utf-8").splitlines()[0]
        self.assertTrue(first.startswith("fail:"), first)

    def test_provenance_append_only(self):
        """R-引4：provenance.md 只追加不改历史行。"""
        bundle = _mk_bundle_with_notes(self.vault, [
            (NOTE_TMPL.format(i=1, src=self.rel), "notes/n001.md")])
        run_verify(bundle, self.vault)
        before = (bundle / "04_verify" / "provenance.md").read_text("utf-8")
        (bundle / "shelves" / "notes" / "n002.md").write_text(
            NOTE_TMPL.format(i=2, src=self.rel), "utf-8")
        run_verify(bundle, self.vault)
        after = (bundle / "04_verify" / "provenance.md").read_text("utf-8")
        self.assertTrue(after.startswith(before))
        self.assertGreater(len(after), len(before))

    def test_collect_citations_walks_shelves(self):
        bundle = _mk_bundle_with_notes(self.vault, [
            (NOTE_TMPL.format(i=1, src=self.rel), "notes/n001.md"),
            (QUOTE_TMPL.format(i=1, src=self.rel), "quotes/q001.md")])
        entries = list(collect_citations(bundle))
        self.assertEqual(len(entries), 2)
        kinds = {e[1]["kind"] for e in entries}
        self.assertEqual(kinds, {"note", "quote"})

    def test_provenance_entries_resolve(self):
        """回归：provenance 的 entry 路径必须指向包内真实文件（无双前缀）。"""
        bundle = _mk_bundle_with_notes(self.vault, [
            (NOTE_TMPL.format(i=1, src=self.rel), "notes/n001.md")])
        s = run_verify(bundle, self.vault)
        self.assertEqual(s["verdict"], "pass")
        text = (bundle / "04_verify" / "provenance.md").read_text("utf-8")
        rows = [ln for ln in text.splitlines()
                if ln.startswith("|") and not ln.startswith("| entry")
                and not ln.startswith("|---")][1:]
        for row in rows:
            entry = row.split("|")[1].strip()
            self.assertTrue((bundle / entry).is_file(),
                            f"entry 不指向真实文件：{entry}")


class TestLinksAndIndex(unittest.TestCase):
    """W6 链接解析 + 索引可重建（脚本重建，永不手改）。"""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        self.vault = _mk_vault(self.root / "vault")
        self.bundle = _mk_bundle_with_notes(self.vault, [
            (NOTE_TMPL.format(i=1, src="material/references/src.md"),
             "notes/n001.md")])

    def tearDown(self):
        self._tmp.cleanup()

    def test_links_ok_initially(self):
        s = resolve_links(self.bundle)
        self.assertEqual(s["broken"], [])

    def test_broken_link_reported(self):
        target = self.bundle / "05_report" / "output"
        target.mkdir(parents=True, exist_ok=True)
        (target / "report.md").write_text(
            "看 [不存在的](../../shelves/notes/none.md)。\n", "utf-8")
        s = resolve_links(self.bundle)
        self.assertEqual(len(s["broken"]), 1)
        self.assertIn("none.md", s["broken"][0]["link"])

    def test_http_and_anchor_skipped(self):
        target = self.bundle / "05_report" / "output"
        target.mkdir(parents=True, exist_ok=True)
        (target / "report.md").write_text(
            "[外链](https://example.com) [锚](#sec) [好链](../../AGENTS.md)\n",
            "utf-8")
        s = resolve_links(self.bundle)
        self.assertEqual(s["broken"], [])
        self.assertGreaterEqual(s["resolved"], 1)

    def test_index_deterministic(self):
        build_index(self.bundle)
        a = (self.bundle / "_index.md").read_text("utf-8")
        build_index(self.bundle)
        b = (self.bundle / "_index.md").read_text("utf-8")
        self.assertEqual(a, b)
        for d in STEP_DIRS:
            self.assertIn(d, a)
        self.assertIn("notes/n001.md", a)


class TestInventory(unittest.TestCase):
    """内容库盘点（ICM Restructure 第一步：列树/分类/找引用者）。"""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        self.vault = _mk_vault(self.root / "vault")

    def tearDown(self):
        self._tmp.cleanup()

    def test_empty_vault_honest(self):
        s = inventory(self.vault)
        self.assertEqual(s["packages"], [])
        self.assertEqual(s["material_files"], 0)

    def test_lists_packages_and_referencers(self):
        _mk_bundle_with_notes(self.vault, [
            (NOTE_TMPL.format(i=1, src="material/references/src.md"),
             "notes/n001.md")])
        (self.vault / "_wiki" / "concepts" / "c.md").write_text(
            "参见 material/packages/demo-pkg/AGENTS.md\n", "utf-8")
        s = inventory(self.vault)
        self.assertEqual(s["packages"], ["demo-pkg"])
        self.assertEqual(s["referencers"].get("demo-pkg"), 1)


class TestWriteCheck(unittest.TestCase):
    def test_pass_and_fail_first_line(self):
        with tempfile.TemporaryDirectory() as t:
            d = Path(t)
            write_check(d, "pass", "证据（占位）")
            self.assertEqual(
                (d / "check.md").read_text("utf-8").splitlines()[0], "pass")
            write_check(d, "fail", "原因（占位）")
            self.assertEqual(
                (d / "check.md").read_text("utf-8").splitlines()[0],
                "fail: 原因（占位）")


class TestCLI(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        self.vault = _mk_vault(self.root / "vault")
        _mk_source(self.vault, [
            "# 来源（占位）", "第一行占位。", "第二行：只有脚本能确定性执行。"])

    def tearDown(self):
        self._tmp.cleanup()

    def test_init_then_verify_pass(self):
        rc = main(["--vault", str(self.vault), "init", "--slug", "cli-pkg"])
        self.assertEqual(rc, 0)
        bundle = self.vault / "material" / "packages" / "cli-pkg"
        (bundle / "shelves" / "notes" / "n001.md").write_text(
            NOTE_TMPL.format(i=1, src="material/references/src.md"), "utf-8")
        rc = main(["--vault", str(self.vault), "verify", "--slug", "cli-pkg"])
        self.assertEqual(rc, 0)

    def test_verify_fail_close_exit_1(self):
        main(["--vault", str(self.vault), "init", "--slug", "cli-pkg"])
        bundle = self.vault / "material" / "packages" / "cli-pkg"
        (bundle / "shelves" / "notes" / "bad.md").write_text(
            NOTE_TMPL.format(i=1, src="material/references/none.md"), "utf-8")
        rc = main(["--vault", str(self.vault), "verify", "--slug", "cli-pkg"])
        self.assertEqual(rc, 1)

    def test_inventory_cli(self):
        rc = main(["--vault", str(self.vault), "inventory"])
        self.assertEqual(rc, 0)


class TestZeroNetwork(unittest.TestCase):
    """零网络零子进程（AST 钉值）。"""

    def test_no_net_no_subprocess(self):
        tree = ast.parse(
            (MODULE_DIR / "mindkit_bundle.py").read_text(encoding="utf-8"))
        banned = {"urllib", "requests", "socket", "http", "subprocess"}
        for n in ast.walk(tree):
            if isinstance(n, ast.Import):
                for a in n.names:
                    self.assertNotIn(a.name.split(".")[0], banned, a.name)
            elif isinstance(n, ast.ImportFrom) and n.module:
                self.assertNotIn(n.module.split(".")[0], banned, n.module)


if __name__ == "__main__":
    unittest.main()
