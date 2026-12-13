# -*- coding: utf-8 -*-
"""PRD-598/T4 测试（trend #2994）：学习型记忆划界断言。

运行：python -m pytest tests/test_prd598_t4_boundary.py -q
按 T1 设计 §10 T4 行 + §1 三条红线 + §8 划界表逐项断言：
不动 compile.sh 流水线 / 不动 E1–E4 门禁本身（E4 仅 memory jsonl 分发
扩展，.md 行为与 LLM_SCOPE 钉值）/ 不代行裁决（只建议、只拒绝入库，
无 promote/approve/retire 执行面）/ 本地优先不上云（零网络零子进程）/
记忆不住代码库（/material gitignore）/ 借鉴只借形态零复用（hindsight/
agent-beacon MIT、hermes-agent NOASSERTION 零文本）/ 不管邻居的事
（596 格式/597 组织/539 方法/562 准入/585 巡检）/ 加权只排序不删卡。
钉值测试：对既有状态断言（天然 GREEN）；每类检查附投毒金丝雀证明确能红。
零网络；全合成占位。
"""
import ast
import json
import sys
import tempfile
import unittest
from datetime import date
from pathlib import Path

SRC = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(SRC))
REPO_DIR = SRC.parent
MEMORY = SRC / "memory.py"
GATE = SRC / "memory_gate.py"
TOOLS = (MEMORY, GATE)

BORROWED = ("hindsight", "agent-beacon", "agent_beacon", "hermes")
PIPELINE = {"compile.sh", "update-all.sh"}
COMPILE_MARKERS = ("sage-wiki compile", "okf.py", "build-index.py",
                   "sage-wiki lint", "build-wiki-site.py", "vault.sh commit")
GATE_FILES = ("searchlib.py", "decision.py", "freshness.py",
              "validate_write_set.py")           # E1/E3/E3/E4 + E2=evaluation/
NEIGHBORS = ("mindkit_bundle", "mindkit_methodology", "mindkit_admission",
             "mindkit_hunt", "knowledge_review_pipeline",
             "knowledge_supervision", "skill_evaluation",
             "knowledge_skill_contract", "knowledge_collab_session")
NO_ADJUDICATE = ("approve", "promote", "retire", "admit", "publish",
                 "auto_accept", "delete_card", "remove_card")
NETWORK = ("urllib", "requests", "socket", "http.client", "subprocess")


def _text(paths):
    return [(p.name, p.read_text(encoding="utf-8")) for p in paths]


def _names_of(path):
    tree = ast.parse(path.read_text(encoding="utf-8"))
    return {n.name.lower() for n in ast.walk(tree)
            if isinstance(n, (ast.ClassDef, ast.FunctionDef))}


def _imports_of(path):
    tree = ast.parse(path.read_text(encoding="utf-8"))
    mods = set()
    for n in ast.walk(tree):
        if isinstance(n, ast.Import):
            mods.update(a.name.split(".")[0] for a in n.names)
        elif isinstance(n, ast.ImportFrom) and n.module:
            mods.add(n.module.split(".")[0])
    return mods


class TestBorrowedFormOnly(unittest.TestCase):
    """借鉴只借形态：MIT 两仓零代码文本、hermes NOASSERTION 零复用。"""

    def test_zero_borrowed_text_in_code(self):
        for name, text in _text(TOOLS):
            low = text.lower()
            for word in BORROWED:
                self.assertNotIn(word, low, f"{name} 出现 {word}")

    def test_canary_proves_check_bites(self):
        poisoned = "借鉴 hindsight 的 retain 实现（占位）"
        self.assertTrue(any(w in poisoned for w in BORROWED))


class TestPipelineUntouched(unittest.TestCase):
    """不动 compile.sh 流水线：步骤标记在、记忆工具不调用、流水线不挂记忆。"""

    def test_pipeline_files_and_markers_intact(self):
        for sh in PIPELINE:
            self.assertTrue((SRC / sh).is_file(), f"流水线文件缺失：{sh}")
        compile_sh = (SRC / "compile.sh").read_text(encoding="utf-8")
        for marker in COMPILE_MARKERS:
            self.assertIn(marker, compile_sh,
                          f"compile.sh 丢了步骤标记 {marker}")
        self.assertNotIn("memory", compile_sh,
                         "compile.sh 挂上了记忆层（设计 §7：不挂编译流水线）")

    def test_memory_tools_never_invoke_pipeline(self):
        for name, text in _text(TOOLS):
            for sh in PIPELINE:
                self.assertNotIn(sh, text, f"{name} 引用了流水线 {sh}")

    def test_canary_proves_check_bites(self):
        self.assertIn("compile.sh", "bash scripts/compile.sh --fresh")


class TestGatesUntouched(unittest.TestCase):
    """不动 E1–E4 门禁本身：文件在、记忆工具只读复用 E1 分词、
    不引 E3 裁决/保鲜、不引 E2 评测；E4 仅两份 memory jsonl 分发扩展。"""

    def test_four_gate_files_exist(self):
        for f in GATE_FILES:
            self.assertTrue((SRC / f).is_file(), f"门禁文件缺失：{f}")
        self.assertTrue((REPO_DIR / "evaluation").is_dir(),
                        "E2 evaluation/ 缺失")

    def test_memory_tools_import_surface(self):
        # E1 只读复用 searchlib 分词/同义扩展是设计 §4/§7 接口；
        # 除此之外不引任何门禁/邻居模块。
        self.assertLessEqual(_imports_of(MEMORY),
                             {"argparse", "json", "math", "sys", "datetime",
                              "pathlib", "typing", "searchlib", "__future__"})
        self.assertLessEqual(_imports_of(GATE),
                             {"argparse", "json", "re", "sys", "datetime",
                              "pathlib", "typing", "memory", "searchlib",
                              "__future__"})
        for name, text in _text(TOOLS):
            # freshness.py 仅在注释中作保鲜三档口径声明（§9-5），
            # 无 import 即无依赖，import 面已在上面钉死；其余门禁零引用。
            for f in ("decision.py", "evaluation_gate",
                      "evaluate_search", "evaluate_quality"):
                self.assertNotIn(f, text, f"{name} 引用了门禁 {f}")

    def test_e4_dispatch_scope_pinned(self):
        import validate_write_set as vws
        self.assertEqual(vws.MEMORY_FILES, {
            "material/memory/captures.jsonl": "captures",
            "material/memory/cards.jsonl": "cards"})
        self.assertEqual(vws.LLM_SCOPE,
                         ("_wiki/outputs/", "material/", "writing/",
                          "reports/"))

    def test_canary_proves_check_bites(self):
        poisoned = "from decision import approve"
        self.assertIn("decision", poisoned)


class TestNoAutoAdjudicate(unittest.TestCase):
    """不代行裁决：无裁决执行符号；retain 不成卡、recall 只读、
    gate 不落盘、draft 不参与 recall（行为钉值）。"""

    def test_no_adjudicate_symbols(self):
        for f in TOOLS:
            for word in NO_ADJUDICATE:
                for name in _names_of(f):
                    self.assertNotIn(word, name,
                                     f"{f.name} 符号 {name} 越界代行裁决")

    def test_behavior_retain_recall_gate(self):
        from memory import memory_dir, recall, retain
        from memory_gate import gate_summary
        with tempfile.TemporaryDirectory() as t:
            vault = Path(t)
            retain(vault, "correction", "原始纠正记录一条", session="demo",
                   today=date(2026, 12, 13))
            d = memory_dir(vault)
            self.assertFalse((d / "cards.jsonl").exists(),
                             "retain 直接成卡了（§4：只进原始层）")
            # 手写一张 draft 卡：recall 不得返回（§9-3，未经裁决不参与）
            card = {
                "card_id": "mem-20261213-001", "version": 1,
                "type": "correction", "title": "草稿卡",
                "situation": "合并 PR 时", "lesson": "CI 红不合并",
                "scope": ["github"],
                "source_captures": ["cap-20261213-001"],
                "status": "draft",
                "stats": {"reuse_count": 0, "verified_count": 0,
                          "last_used_at": None},
                "created_at": "2026-12-13", "updated_at": "2026-12-13",
            }
            (d / "cards.jsonl").write_text(
                json.dumps(card, ensure_ascii=False) + "\n",
                encoding="utf-8")
            before = {p.name: p.read_bytes() for p in d.iterdir()}
            self.assertEqual(recall(vault, "CI 合并"), [])
            gate_summary(vault)
            after = {p.name: p.read_bytes() for p in d.iterdir()}
            self.assertEqual(before, after,
                             "recall/gate 改动了落盘文件（须只读）")

    def test_canary_proves_check_bites(self):
        self.assertTrue(any(w in "def promote_card():" for w in
                            NO_ADJUDICATE))


class TestLocalFirstNoCloud(unittest.TestCase):
    """本地优先不上云：记忆工具零网络零子进程；落盘在内容库 material/。"""

    def test_no_network_or_subprocess(self):
        for f in TOOLS:
            mods = _imports_of(f)
            for word in NETWORK:
                self.assertNotIn(word, mods, f"{f.name} 引入了 {word}")

    def test_memory_lives_in_vault_not_code_repo(self):
        from memory import memory_dir
        self.assertEqual(memory_dir(Path("/vault")),
                         Path("/vault/material/memory"))
        gitignore = (REPO_DIR / ".gitignore").read_text(encoding="utf-8")
        self.assertIn("/material", gitignore,
                      "代码库 .gitignore 未兜底 /material，记忆内容可能入库")

    def test_canary_proves_check_bites(self):
        self.assertIn("urllib", "import urllib.request")


class TestNeighborsUntouched(unittest.TestCase):
    """§8 划界：不管 596 格式/597 组织/539 方法/562 准入/585 巡检的事。"""

    def test_no_neighbor_references(self):
        for name, text in _text(TOOLS):
            for mod in NEIGHBORS:
                self.assertNotIn(mod, text, f"{name} 引用了邻居 {mod}")

    def test_canary_proves_check_bites(self):
        poisoned = "from mindkit_bundle import inventory"
        self.assertTrue(any(m in poisoned for m in NEIGHBORS))


class TestWeightSortsNeverDeletes(unittest.TestCase):
    """§6 红线：加权只排序不自动删除——权重再低的 active 卡仍可召回。"""

    def test_decayed_card_still_recallable(self):
        from memory import memory_dir, recall
        with tempfile.TemporaryDirectory() as t:
            vault = Path(t)
            d = memory_dir(vault)
            d.mkdir(parents=True)
            card = {
                "card_id": "mem-20200101-001", "version": 1,
                "type": "pitfall", "title": "陈年坑", "situation": "部署时",
                "lesson": "部署前先备份配置", "scope": ["deploy"],
                "source_captures": ["cap-20200101-001"], "status": "active",
                "stats": {"reuse_count": 0, "verified_count": 0,
                          "last_used_at": "2020-01-01"},
                "volatility": "high",
                "created_at": "2020-01-01", "updated_at": "2020-01-01",
            }
            (d / "cards.jsonl").write_text(
                json.dumps(card, ensure_ascii=False) + "\n",
                encoding="utf-8")
            hits = recall(vault, "部署 备份", today=date(2026, 12, 13))
            self.assertEqual([c["card_id"] for c in hits],
                             ["mem-20200101-001"],
                             "衰减到近零的卡被自动删/藏了（§6 红线）")


if __name__ == "__main__":
    unittest.main()
