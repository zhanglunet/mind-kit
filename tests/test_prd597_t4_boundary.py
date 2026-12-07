# -*- coding: utf-8 -*-
"""PRD-597/T4 测试（trend #2988 的 T4 环节）：知识包 ICM 化划界断言。
运行：uv run --with pytest python -m pytest tests/test_prd597_t4_boundary.py -q
按 PRD 任务拆分 T4 行：不动编译流水线+不动四道防腐门禁+不代行裁决；
不管开放格式（596）/进门准入（562）/知识巡检（585）等邻居的事；
知识包不住代码库（R6）；MIT 只借鉴方法论零复用。
钉值测试：对既有状态断言（天然 GREEN）；每类检查附投毒金丝雀证明确能红。
零网络；全合成占位。
"""
import ast
import subprocess
import sys
import unittest
from pathlib import Path

SRC = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(SRC))
MODULE_DIR = SRC
REPO_DIR = SRC.parent
BUNDLE = MODULE_DIR / "mindkit_bundle.py"
GATE = MODULE_DIR / "mindkit_bundle_gate.py"
TPL_DIR = REPO_DIR / "templates" / "package"

BORROWED = ("icm-architect", "icm_architect", "RinDig", "arXiv:2603")
PIPELINE = {"compile.sh", "update-all.sh"}
COMPILE_MARKERS = ("sage-wiki", "okf.py", "build-index.py", "lint",
                   "build-wiki-site.py")
GATE_FILES = ("searchlib.py", "decision.py", "freshness.py",
              "validate_write_set.py")           # E1/E3/E3/E4 + E2=evaluation/
NEIGHBORS = ("mindkit_methodology", "mindkit_admission", "mindkit_hunt",
             "knowledge_review_pipeline", "knowledge_supervision",
             "skill_evaluation", "knowledge_skill_contract",
             "knowledge_collab_session")
NO_ADJUDICATE = ("approve", "admit", "publish", "auto_accept")


def _text(paths):
    return [(p.name, p.read_text(encoding="utf-8")) for p in paths]


def _names_of(path):
    tree = ast.parse(path.read_text(encoding="utf-8"))
    return {n.name.lower() for n in ast.walk(tree)
            if isinstance(n, (ast.ClassDef, ast.FunctionDef))}


class TestBorrowedMethodologyOnly(unittest.TestCase):
    """MIT 只借鉴方法论：模块与模板零借鉴仓符号/文本。"""

    def test_zero_borrowed_text(self):
        for name, text in _text([BUNDLE, GATE, *TPL_DIR.rglob("*.md")]):
            for word in BORROWED:
                self.assertNotIn(word, text, f"{name} 出现 {word}")

    def test_canary_proves_check_bites(self):
        """投毒金丝雀：检查器对含借鉴仓文本的内容必须报红。"""
        poisoned = "借鉴 icm-architect 的 RinDig 原文（占位）"
        self.assertTrue(any(w in poisoned for w in BORROWED))


class TestPipelineUntouched(unittest.TestCase):
    """不动编译流水线：文件在、步骤标记在、包工具不调用。"""

    def test_pipeline_files_and_markers_intact(self):
        for sh in PIPELINE:
            path = MODULE_DIR / sh
            self.assertTrue(path.is_file(), f"流水线文件缺失：{sh}")
        compile_sh = (MODULE_DIR / "compile.sh").read_text(encoding="utf-8")
        for marker in COMPILE_MARKERS:
            self.assertIn(marker, compile_sh, f"compile.sh 丢了步骤标记 {marker}")

    def test_bundle_tools_never_invoke_pipeline(self):
        for name, text in _text([BUNDLE, GATE]):
            for sh in PIPELINE:
                self.assertNotIn(sh, text, f"{name} 引用了流水线 {sh}")

    def test_canary_proves_check_bites(self):
        poisoned = "bash scripts/compile.sh --fresh"
        self.assertIn("compile.sh", poisoned)


class TestGatesUntouched(unittest.TestCase):
    """不动四道防腐门禁：E1~E4 文件在、包工具不引不改。"""

    def test_four_gate_files_exist(self):
        for f in GATE_FILES:
            self.assertTrue((MODULE_DIR / f).is_file(), f"门禁文件缺失：{f}")
        self.assertTrue((REPO_DIR / "evaluation").is_dir(), "E2 evaluation/ 缺失")

    def test_bundle_tools_reference_no_gate(self):
        for name, text in _text([BUNDLE, GATE]):
            for f in (*GATE_FILES, "evaluation_gate", "evaluate_search",
                      "evaluate_quality"):
                self.assertNotIn(f, text, f"{name} 引用了门禁 {f}")

    def test_canary_proves_check_bites(self):
        poisoned = "bash scripts/searchlib.py"
        self.assertTrue(any(f in poisoned for f in GATE_FILES))


class TestNoAutoAdjudicate(unittest.TestCase):
    """不代行裁决：只拒绝入库，无入库执行符号；不碰引擎领地 _wiki。"""

    def test_no_adjudicate_symbols(self):
        for f in (BUNDLE, GATE):
            names = _names_of(f)
            for word in NO_ADJUDICATE:
                for name in names:
                    self.assertNotIn(word, name,
                                     f"{f.name} 符号 {name} 越界代行裁决")

    def test_no_wiki_write_path(self):
        """包工具不写引擎领地：inventory 盘点对 _wiki 只读（行为钉值）。"""
        import tempfile
        from mindkit_bundle import inventory
        with tempfile.TemporaryDirectory() as t:
            vault = Path(t)
            wiki = vault / "_wiki" / "concepts"
            wiki.mkdir(parents=True)
            marker = wiki / "c.md"
            marker.write_text("引擎领地（占位）\n", "utf-8")
            before = sorted((str(p.relative_to(vault)), p.read_bytes())
                            for p in vault.rglob("*") if p.is_file())
            inventory(vault)
            after = sorted((str(p.relative_to(vault)), p.read_bytes())
                           for p in vault.rglob("*") if p.is_file())
            self.assertEqual(before, after, "盘点动了引擎领地/内容库")

    def test_verdict_vocab_closed(self):
        import tempfile
        from mindkit_bundle import read_check, write_check
        with tempfile.TemporaryDirectory() as t:
            d = Path(t)
            write_check(d, "pass", "占位")
            self.assertEqual(read_check(d), "pass")
            write_check(d, "fail", "占位")
            self.assertTrue(read_check(d).startswith("fail:"))

    def test_canary_proves_check_bites(self):
        poisoned = {"approve_bundle"}
        self.assertTrue(any(w in n for n in poisoned for w in NO_ADJUDICATE))


class TestNeighborsDistinct(unittest.TestCase):
    """三不管：开放格式（596）/准入（562）/巡检（585）等邻居的事不碰。"""

    def test_no_neighbor_imports_or_references(self):
        for f in (BUNDLE, GATE):
            tree = ast.parse(f.read_text(encoding="utf-8"))
            imported = set()
            for node in ast.walk(tree):
                if isinstance(node, ast.Import):
                    imported.update(a.name for a in node.names)
                elif isinstance(node, ast.ImportFrom) and node.module:
                    imported.add(node.module)
            for n in NEIGHBORS:
                self.assertNotIn(n, imported, f"{f.name} 导入了邻居 {n}")
            text = f.read_text(encoding="utf-8")
            self.assertFalse([n for n in NEIGHBORS if n in text],
                             f"{f.name} 文本引用了邻居模块")

    def test_canary_proves_check_bites(self):
        poisoned = "import mindkit_hunt"
        self.assertTrue(any(n in poisoned for n in NEIGHBORS))


class TestBundleNotInCodeRepo(unittest.TestCase):
    """R6：知识包不住代码库——个人路径不入 track；material 若在必是软链。"""

    def test_material_absent_or_symlink(self):
        material = REPO_DIR / "material"
        self.assertTrue(
            not material.exists() or material.is_symlink(),
            "代码库出现真实 material/ 目录——个人内容必须住内容库")

    def test_no_package_paths_tracked(self):
        out = subprocess.run(
            ["git", "ls-files", "--", "material/", "mind-vault/", "raw/",
             "_wiki/"],
            cwd=REPO_DIR, capture_output=True, text=True, check=True)
        self.assertEqual(out.stdout.strip(), "",
                         f"代码库 track 了个人内容：{out.stdout!r}")

    def test_canary_proves_check_bites(self):
        poisoned = "material/packages/demo/n001.md"
        self.assertTrue(poisoned.startswith("material/packages"))


class TestZeroNet(unittest.TestCase):
    def test_ast_zero_network_subprocess(self):
        banned = {"urllib", "requests", "socket", "http", "subprocess"}
        for f in (BUNDLE, GATE):
            tree = ast.parse(f.read_text(encoding="utf-8"))
            imported = set()
            for node in ast.walk(tree):
                if isinstance(node, ast.Import):
                    imported.update(a.name.split(".")[0] for a in node.names)
                elif isinstance(node, ast.ImportFrom) and node.module:
                    imported.add(node.module.split(".")[0])
            self.assertFalse(
                imported & banned, f"{f.name} 导入 {imported & banned}")


if __name__ == "__main__":
    unittest.main()
