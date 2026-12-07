# -*- coding: utf-8 -*-
"""PRD-597/T5 测试（trend #2989 的 T5 环节）：知识包 ICM 化验收试运行（walk test）。
运行：uv run --with pytest python -m pytest tests/test_prd597_t5_acceptance.py -q
验收（T1 设计 §4 + PRD T5 行）——无记忆 agent 仅凭文件完成定向/行动/汇报：
  - W1 冷启动定向：AGENTS.md + 至多两次读取定位当前任务文件夹；
  - W2 contract 四项齐全（读/做/写/查）+ 反引号路径；
  - W3 只凭磁盘状态（check.md 首行）说清走到哪步；
  - W4 目录不存内容；W5 一事实一归宿；W6 链接+contract 输入路径全解析；
  - W7 单步 contract+输入 ≤ 约 8,000 tokens（字符近似 32,000）；
  - W8 逐卡从包内跟到来源原文（quote 逐字）；
  - 断流演练：坏引用 → fail-close 在磁盘显形（W3 定位停步）→ 修复恢复；
  - 真实试点包真跑（本机 vault 在则跑、两遍结论一致；CI 无 vault 跳过）；
  - 链复跑 T2/T3/T4 子进程 exit 0；设计文档无密钥。
零网络；全合成占位（真实包为真跑证据，不复制进代码库）。
"""
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

MOD_DIR = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(MOD_DIR))
REPO_DIR = MOD_DIR.parent
TPL_NOTE = """---
schema: mindkit-bundle/v1
kind: note
title: 占位事实
source: material/references/src.md
anchor: L2
---
正文（占位）。
"""
TPL_QUOTE = """---
schema: mindkit-bundle/v1
kind: quote
title: 占位引用
source: material/references/src.md
anchor: L3
quote: 第二行：只有脚本能确定性执行。
---
"""

from mindkit_bundle import (  # noqa: E402
    STEP_DIRS, build_index, read_check, resolve_links, run_verify,
    scaffold_bundle, write_check)
from mindkit_bundle_gate import (  # noqa: E402
    catalog_gate, citation_gate, fact_single_home_gate, gate_summary)

VAULT_REAL = Path("/Users/zhang/github/mind-vault")
PKG_REAL = VAULT_REAL / "material" / "packages" / "anticorruption-gates"
W7_CHAR_BUDGET = 32_000            # ≈8,000 tokens（4 字符/token 近似）
W1_READ_BUDGET = 3                 # AGENTS.md + 至多两次读取
_BACKTICK_RE = re.compile(r"`([^`]+)`")


def _mk_vault(root: Path) -> Path:
    vault = root / "vault"
    (vault / "material" / "references").mkdir(parents=True)
    (vault / "material" / "references" / "src.md").write_text(
        "# 来源（占位）\n第一行占位。\n第二行：只有脚本能确定性执行。\n",
        encoding="utf-8")
    (vault / "material" / "packages").mkdir(parents=True)
    (vault / "raw" / "clippings").mkdir(parents=True)
    (vault / "_wiki" / "concepts").mkdir(parents=True)
    return vault


def _build_full_package(vault: Path) -> Path:
    """完整走一遍包内序列（工具化），返回全 pass 状态的包。"""
    bundle = scaffold_bundle(REPO_DIR, vault, "walk-pkg")
    (bundle / "shelves" / "notes" / "n001.md").write_text(
        TPL_NOTE, encoding="utf-8")
    (bundle / "shelves" / "quotes" / "q001.md").write_text(
        TPL_QUOTE, encoding="utf-8")
    s = run_verify(bundle, vault)
    assert s["verdict"] == "pass", s
    for d in STEP_DIRS:
        write_check(bundle / d, "pass", "占位")
    out = bundle / "03_compile" / "output"
    out.mkdir(parents=True, exist_ok=True)
    (out / "mapping.md").write_text(
        "| 条目 | _wiki 目标 | 状态 |\n|---|---|---|\n"
        "| [n001](../../shelves/notes/n001.md) | _wiki/x.md | 待编译 |\n",
        encoding="utf-8")
    report = bundle / "05_report" / "output"
    report.mkdir(parents=True, exist_ok=True)
    (report / "report.md").write_text(
        "# 汇报页（占位）\n\n五步全 pass；溯源见 "
        "[provenance.md](../../04_verify/provenance.md)。\n", encoding="utf-8")
    build_index(bundle)
    return bundle


# ---------- walk test W1–W8（无记忆冷启动：只凭文件，两次读取内定向） ----------

def walk_w1_locate(bundle: Path) -> tuple[str, int]:
    """W1：AGENTS.md → CONTEXT.md → _index.md（共 ≤3 次读取）定位当前步。"""
    agents = (bundle / "AGENTS.md").read_text(encoding="utf-8")
    reads = 1
    for d in STEP_DIRS:                       # 路由表覆盖全部序列
        assert d in agents, f"AGENTS.md 未路由 {d}"
    ctx = (bundle / "CONTEXT.md").read_text(encoding="utf-8")
    reads += 1
    assert "五步序列" in ctx, "包 contract 未说明序列"
    idx = (bundle / "_index.md").read_text(encoding="utf-8")
    reads += 1
    row = re.search(r"\| (0\d_\w+) \| ([^|]+) \|", idx)
    assert row, "_index.md 无序列表"
    return row.group(1), reads


def walk_w3_current_step(bundle: Path) -> str:
    """W3：只读各步 check.md 首行 → 第一个非 pass 的步 = 当前停点。"""
    for d in STEP_DIRS:
        first = read_check(bundle / d)
        if first != "pass":
            return d
    return STEP_DIRS[-1] + "（全部完成）"


def walk_w2_contracts(bundle: Path) -> list[str]:
    """W2：每步 contract 四项齐全 + ≥1 反引号路径。"""
    problems = []
    for d in STEP_DIRS:
        text = (bundle / d / "CONTEXT.md").read_text(encoding="utf-8")
        for section in ("读什么", "做什么", "写什么", "怎么检查"):
            if section not in text:
                problems.append(f"{d} contract 缺「{section}」")
        if not _BACKTICK_RE.search(text):
            problems.append(f"{d} contract 无反引号路径")
    return problems


def walk_w6_contract_paths(bundle: Path, vault: Path,
                           repo: Path) -> list[str]:
    """W6：contract 反引号路径逐条解析（步内/包内/内容库/代码库四址）。"""
    broken = []
    links = resolve_links(bundle)
    broken += [f"{b['file']} → {b['link']}" for b in links["broken"]]
    for d in STEP_DIRS:
        text = (bundle / d / "CONTEXT.md").read_text(encoding="utf-8")
        for m in _BACKTICK_RE.finditer(text):
            token = m.group(1).rstrip("/")
            if " " in token or "<" in token:
                continue                      # 命令行/散文占位符不是路径
            if token.startswith(("raw", "material", "_wiki")):
                ok = (vault / token).exists()
            else:
                ok = any(base.joinpath(token).resolve().exists() for base in
                         (bundle / d, bundle, repo / "scripts"))
            if not ok:
                broken.append(f"{d}/CONTEXT.md → {token}")
    return broken


def walk_w7_budget(bundle: Path) -> dict[str, int]:
    """W7：每步 contract + 其输入 ≤ 32,000 字符（≈8k tokens）。"""
    inputs = {"01_sources": ["01_sources/sources.md"],
              "02_extract": ["01_sources/sources.md",
                             "02_extract/output/extract.md"],
              "03_compile": ["03_compile/output/mapping.md"],
              "04_verify": ["03_compile/output/mapping.md",
                            "04_verify/provenance.md"],
              "05_report": ["04_verify/provenance.md",
                            "05_report/output/report.md"]}
    sizes = {}
    for d, files in inputs.items():
        total = len((bundle / d / "CONTEXT.md").read_text(encoding="utf-8"))
        for f in files:
            p = bundle / f
            if p.is_file():
                total += len(p.read_text(encoding="utf-8"))
        sizes[d] = total
    return sizes


def walk_all(bundle: Path, vault: Path,
             repo: Path = REPO_DIR) -> dict[str, object]:
    """W1–W8 全套走查（无状态：两次调用结果必须一致）。"""
    w = {}
    step, reads = walk_w1_locate(bundle)
    w["W1"] = {"ok": reads <= W1_READ_BUDGET, "step": step, "reads": reads}
    w["W2"] = {"ok": not walk_w2_contracts(bundle),
               "problems": walk_w2_contracts(bundle)}
    w["W3"] = {"ok": True, "current": walk_w3_current_step(bundle)}
    w["W4"] = {"ok": catalog_gate(bundle)["gate"] == "pass"}
    w["W5"] = {"ok": fact_single_home_gate(bundle)["gate"] == "pass"}
    w["W6"] = {"ok": not walk_w6_contract_paths(bundle, vault, repo),
               "broken": walk_w6_contract_paths(bundle, vault, repo)}
    sizes = walk_w7_budget(bundle)
    w["W7"] = {"ok": all(v <= W7_CHAR_BUDGET for v in sizes.values()),
               "sizes": sizes}
    w["W8"] = {"ok": citation_gate(bundle, vault)["gate"] == "pass"}
    w["walk_pass"] = all(v["ok"] for v in w.values())
    return w


class TestWalkTestHermetic(unittest.TestCase):
    """合成全 pass 包上走全套 W1–W8。"""

    def test_full_walk_passes(self):
        with tempfile.TemporaryDirectory() as t:
            vault = _mk_vault(Path(t))
            bundle = _build_full_package(vault)
            w = walk_all(bundle, vault)
            self.assertTrue(w["walk_pass"], w)

    def test_walk_is_stateless_reproducible(self):
        """可复核：无记忆冷启动两遍走查结论一致。"""
        with tempfile.TemporaryDirectory() as t:
            vault = _mk_vault(Path(t))
            bundle = _build_full_package(vault)
            self.assertEqual(walk_all(bundle, vault),
                             walk_all(bundle, vault))


class TestStreamBreakDrill(unittest.TestCase):
    """断流演练：坏引用 → fail-close 磁盘显形 → 定位停步 → 修复恢复。"""

    def test_break_locate_recover(self):
        with tempfile.TemporaryDirectory() as t:
            vault = _mk_vault(Path(t))
            bundle = _build_full_package(vault)
            self.assertEqual(walk_w3_current_step(bundle),
                             "05_report（全部完成）")
            (bundle / "shelves" / "notes" / "bad.md").write_text(
                TPL_NOTE.replace("src.md", "none.md"), encoding="utf-8")
            s = run_verify(bundle, vault)
            self.assertEqual(s["verdict"], "fail")          # fail-close
            self.assertEqual(
                walk_w3_current_step(bundle), "04_verify")  # 磁盘可见停点
            w = walk_all(bundle, vault)
            self.assertFalse(w["W8"]["ok"])                 # 溯源走不通
            (bundle / "shelves" / "notes" / "bad.md").unlink()
            s = run_verify(bundle, vault)
            self.assertEqual(s["verdict"], "pass")          # 修复恢复
            self.assertEqual(walk_w3_current_step(bundle),
                             "05_report（全部完成）")


@unittest.skipUnless(PKG_REAL.is_dir(), "本机试点包不在（CI 跳过真跑）")
class TestRealPackageWalk(unittest.TestCase):
    """真实试点包 anticorruption-gates 真跑（非占位；R4 无记忆前提）。"""

    def test_real_walk_all_pass(self):
        w = walk_all(PKG_REAL, VAULT_REAL)
        self.assertTrue(w["walk_pass"], w)

    def test_real_walk_twice_identical(self):
        self.assertEqual(walk_all(PKG_REAL, VAULT_REAL),
                         walk_all(PKG_REAL, VAULT_REAL))

    def test_real_gate_summary_pass(self):
        self.assertEqual(gate_summary(PKG_REAL, VAULT_REAL)["gate"], "pass")


class TestChainRerun(unittest.TestCase):
    """链复跑：T2/T3/T4 测试子进程 exit 0。"""

    def test_rerun_t2_t3_t4(self):
        out = subprocess.run(
            [sys.executable, "-m", "pytest", "-q",
             "tests/test_mindkit_bundle.py",
             "tests/test_mindkit_bundle_gate.py",
             "tests/test_prd597_t4_boundary.py"],
            cwd=REPO_DIR, capture_output=True, text=True)
        self.assertEqual(out.returncode, 0, out.stdout[-800:])


class TestDocsNoSecrets(unittest.TestCase):
    """R7：设计文档/devlog/模板无密钥（拼接 needle）。"""

    def test_no_secrets(self):
        needles = ("password=", "api_key=", "secret=", "token=",
                   "AKIA", "BEGIN PRIVATE KEY")
        files = [REPO_DIR / "docs" / "plans"
                 / "2026-12-07-prd-597-mind-kit-icm-design.md",
                 *sorted((REPO_DIR / "docs" / "devlog").glob(
                     "2026-12-08-prd-597-*.md")),
                 *sorted((REPO_DIR / "templates" / "package").rglob("*.md"))]
        for f in files:
            text = f.read_text(encoding="utf-8")
            for needle in needles:
                self.assertNotIn(needle, text, f"{f.name} 含 {needle}")


if __name__ == "__main__":
    unittest.main()
