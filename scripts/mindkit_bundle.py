"""PRD-597/T2（trend issue #2986）：mind-kit 知识包 ICM 化最小实现。

按 T1 设计（docs/plans/2026-12-07-prd-597-mind-kit-icm-design.md）落地：
  - scaffold_bundle：按 §2.2 目标树落盘一个知识包（编号序列 01~05 +
    目录 AGENTS.md/_index.md + 货架 shelves/ + 工厂 _templates/）；
  - verify_citation / run_verify：引用溯源 R-引1~R-引5（来源存在、锚点
    定位、quote 逐字比对；任一对不上 fail-close 拒绝入库）；
  - append_provenance：04_verify/provenance.md append-only 留痕；
  - resolve_links：walk test W6 的链接解析检查；
  - build_index：_index.md 脚本重建（永不手改）；
  - inventory：内容库盘点（ICM Restructure 第一步：列树/分类/找引用者）；
  - CLI：main() --vault {inventory,init,verify,links,index} --slug。
零网络零子进程；示例全虚构占位。知识包落内容库，不住代码库（R6）。
测试：tests/test_mindkit_bundle.py
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any

BUNDLE_SCHEMA = "mindkit-bundle/v1"
STEP_DIRS = ("01_sources", "02_extract", "03_compile", "04_verify",
             "05_report")
SHELF_KINDS = ("note", "quote", "concept")
CATALOG_FILES = ("AGENTS.md", "CONTEXT.md", "_index.md")
FRONT_REQUIRED = ("schema", "kind", "title", "source", "anchor")
CHECK_NOT_RUN = "fail: 未跑"
_ANCHOR_RE = re.compile(r"^L([0-9]+)$")
_SLUG_RE = re.compile(r"^[a-z0-9][a-z0-9-]{0,63}$")
_MD_LINK_RE = re.compile(r"\[[^\]]*\]\(([^)\s]+)\)")
_SKIP_LINK_PREFIX = ("http://", "https://", "mailto:")


class BundleError(ValueError):
    """知识包形态/校验违规——显形拒绝。"""


# ---------- frontmatter ----------

def parse_frontmatter(text: str) -> tuple[dict[str, str], str]:
    """解析扁平 `key: value` frontmatter（两行 `---` 之间），返回 (meta, 正文)。

    刻意不引 YAML：字段集封闭、值单行，手写解析即可确定性覆盖。
    """
    lines = text.splitlines()
    if not lines or lines[0].strip() != "---":
        raise BundleError("缺 frontmatter 起始行 ---")
    meta: dict[str, str] = {}
    end = -1
    for i in range(1, len(lines)):
        line = lines[i]
        if line.strip() == "---":
            end = i
            break
        if ":" not in line:
            continue
        key, _, value = line.partition(":")
        meta[key.strip()] = value.strip()
    if end < 0:
        raise BundleError("frontmatter 未闭合（缺结束 ---）")
    return meta, "\n".join(lines[end + 1:])


def _shelf_files(bundle_root: Path):
    """货架上的知识卡：shelves/<架>/<文件>.md（_templates 不在货架，不收）。"""
    shelves = bundle_root / "shelves"
    if not shelves.is_dir():
        return
    for f in sorted(shelves.rglob("*.md")):
        yield f.relative_to(bundle_root).as_posix(), f


def collect_citations(bundle_root: Path):
    """收集货架全部知识卡的引用信息：yield (相对路径, meta)。

    frontmatter 缺失/不闭合的文件以空 meta 产出（由 run_verify 判 fail）。
    """
    for rel, path in _shelf_files(bundle_root):
        try:
            meta, _ = parse_frontmatter(path.read_text(encoding="utf-8"))
        except BundleError:
            meta = {}
        yield rel, meta


# ---------- 引用溯源（R-引1~R-引5） ----------

def verify_citation(vault_root: Path, source: str, anchor: str,
                    quote: str | None = None) -> dict[str, Any]:
    """核对单条引用：来源存在 + 锚点定位 +（quote 卡）逐字比对。只读来源。"""
    def bad(reason: str) -> dict[str, Any]:
        return {"ok": False, "reason": reason}

    if (not source or source.startswith(("/", "../"))
            or "/../" in source or Path(source).is_absolute()):
        return bad(f"来源路径不合法：{source}")
    src = vault_root / source
    if not src.is_file():
        return bad(f"来源不存在：{source}")
    m = _ANCHOR_RE.match(anchor or "")
    if not m:
        return bad(f"锚点格式不合法（应为 L<行号>）：{anchor}")
    n = int(m.group(1))
    text = src.read_text(encoding="utf-8")
    lines = text.splitlines()
    if n < 1 or n > len(lines):
        return bad(f"锚点越界：{source}:{anchor}（来源共 {len(lines)} 行）")
    if quote is not None:
        if lines[n - 1].strip() != quote.strip():
            return bad(f"引用非逐字：{source}:{anchor}")
    return {"ok": True, "reason": "来源存在、锚点定位、逐字一致"
            if quote is not None else "来源存在、锚点定位"}


def run_verify(bundle_root: Path,
               vault_root: Path) -> dict[str, Any]:
    """全货架逐条溯源 → provenance 落痕 + 04_verify/check.md（fail-close）。"""
    rows: list[dict[str, str]] = []
    for rel, meta in collect_citations(bundle_root):
        missing = [k for k in FRONT_REQUIRED if not meta.get(k)]
        if meta.get("kind") == "quote" and not meta.get("quote"):
            missing.append("quote")
        if meta and meta.get("schema") != BUNDLE_SCHEMA:
            missing.append("schema 值不符")
        if missing:
            rows.append({"entry": f"shelves/{rel}", "source": meta.get(
                "source", ""), "anchor": meta.get("anchor", ""),
                "verdict": "fail", "reason": "缺字段：" + "、".join(missing)})
            continue
        quote = meta.get("quote") if meta.get("kind") == "quote" else None
        r = verify_citation(vault_root, meta["source"], meta["anchor"], quote)
        rows.append({"entry": f"shelves/{rel}", "source": meta["source"],
                     "anchor": meta["anchor"],
                     "verdict": "pass" if r["ok"] else "fail",
                     "reason": r["reason"]})
    append_provenance(bundle_root, rows)
    failures = [r for r in rows if r["verdict"] == "fail"]
    verdict = "fail" if failures else "pass"
    detail = (f"{len(failures)} 条引用对不上源头，拒绝入库："
              + "；".join(f"{f['entry']}（{f['reason']}）" for f in failures)
              ) if failures else f"全部 {len(rows)} 条引用核对通过"
    write_check(bundle_root / "04_verify", verdict, detail)
    return {"verdict": verdict, "total": len(rows),
            "passed": len(rows) - len(failures), "failed": len(failures),
            "failures": failures}


def append_provenance(bundle_root: Path, rows: list[dict[str, str]]) -> None:
    """R-引4：provenance.md append-only——表头只写一次，行只追加。"""
    path = bundle_root / "04_verify" / "provenance.md"
    if not path.exists():
        path.write_text(
            "| entry | source | anchor | verdict | reason |\n"
            "|---|---|---|---|---|\n", encoding="utf-8")
    with path.open("a", encoding="utf-8") as fh:
        for r in rows:
            cells = " | ".join(
                str(r.get(k, "")).replace("|", "\\|").replace("\n", " ")
                for k in ("entry", "source", "anchor", "verdict", "reason"))
            fh.write(f"| {cells} |\n")


# ---------- check 落盘 ----------

def write_check(step_dir: Path, verdict: str, detail: str = "") -> None:
    """check.md：首行 pass / fail: <原因>（状态在磁盘上，W3）。"""
    step_dir.mkdir(parents=True, exist_ok=True)
    first = "pass" if verdict == "pass" else f"fail: {detail}"
    (step_dir / "check.md").write_text(
        f"{first}\n\n{detail}\n", encoding="utf-8")


def read_check(step_dir: Path) -> str:
    """读某步 check.md 首行（缺文件返回 fail: 未落检查点）。"""
    p = step_dir / "check.md"
    if not p.is_file():
        return "fail: 未落检查点"
    return p.read_text(encoding="utf-8").splitlines()[0].strip()


# ---------- 链接解析（W6）与索引 ----------

def resolve_links(bundle_root: Path) -> dict[str, Any]:
    """包内全部 markdown 链接逐条解析（相对本文件；外链/纯锚点跳过）。"""
    resolved, broken = 0, []
    for md in sorted(bundle_root.rglob("*.md")):
        rel = md.relative_to(bundle_root).as_posix()
        for match in _MD_LINK_RE.finditer(md.read_text(encoding="utf-8")):
            link = match.group(1)
            if link.startswith(_SKIP_LINK_PREFIX) or link.startswith("#"):
                continue
            target = link.split("#", 1)[0]
            if not target:
                continue
            ok = (md.parent / target).resolve().exists()
            if ok:
                resolved += 1
            else:
                broken.append({"file": rel, "link": link, "reason": "不存在"})
    return {"total": resolved + len(broken), "resolved": resolved,
            "broken": broken}


def build_index(bundle_root: Path) -> str:
    """重建 _index.md（确定性：无时间戳、排序稳定；永不手改）。"""
    lines = ["# _index.md（生成的索引——脚本重建，永不手改）", "",
             "重建：`python3 scripts/mindkit_bundle.py --vault <内容库> "
             "index --slug <包名>`", "", "## 序列", "",
             "| 步骤 | check 首行 |", "|---|---|"]
    for d in STEP_DIRS:
        lines.append(f"| {d} | {read_check(bundle_root / d)} |")
    lines += ["", "## 货架", ""]
    for kind in SHELF_KINDS:
        shelf = bundle_root / "shelves" / f"{kind}s"
        files = sorted(
            f.relative_to(shelf).as_posix()
            for f in shelf.rglob("*.md")) if shelf.is_dir() else []
        lines.append(f"- {kind}s/：{len(files)} 条")
        lines.extend(f"  - {kind}s/{f}" for f in files)
    text = "\n".join(lines) + "\n"
    (bundle_root / "_index.md").write_text(text, encoding="utf-8")
    return text


# ---------- 脚手架与盘点 ----------

def scaffold_bundle(repo_root: Path, vault_root: Path, slug: str) -> Path:
    """按 §2.2 目标树落盘新包（不覆盖已有；不动存量内容）。"""
    if not _SLUG_RE.match(slug or ""):
        raise BundleError(f"slug 不合法（小写字母/数字/连字符）：{slug}")
    bundle = vault_root / "material" / "packages" / slug
    if bundle.exists():
        raise BundleError(f"包已存在，不覆盖：{bundle}")
    tpl_root = repo_root / "templates" / "package"
    if not tpl_root.is_dir():
        raise BundleError(f"包模板缺失：{tpl_root}")
    bundle.mkdir(parents=True)
    for src in sorted(tpl_root.rglob("*")):
        dst = bundle / src.relative_to(tpl_root)
        if src.is_dir():
            dst.mkdir(exist_ok=True)
            continue
        text = src.read_text(encoding="utf-8").replace("{{SLUG}}", slug)
        dst.parent.mkdir(parents=True, exist_ok=True)
        dst.write_text(text, encoding="utf-8")
    for kind in SHELF_KINDS:                      # 货架与各步 output/
        (bundle / "shelves" / f"{kind}s").mkdir(parents=True, exist_ok=True)
    for d in ("02_extract", "03_compile", "05_report"):
        (bundle / d / "output").mkdir(parents=True, exist_ok=True)
    (bundle / "01_sources" / "sources.md").write_text(
        "| 来源（内容库相对路径） | 说明 |\n|---|---|\n", encoding="utf-8")
    for d in STEP_DIRS:                           # 检查点：诚实「未跑」
        write_check(bundle / d, "fail", "未跑")
    append_provenance(bundle, [])
    build_index(bundle)
    return bundle


def inventory(vault_root: Path) -> dict[str, Any]:
    """内容库盘点（ICM Restructure 第一步）：列树/分类/找引用者。只读。"""
    packages_dir = vault_root / "material" / "packages"
    packages = sorted(p.name for p in packages_dir.iterdir()) if (
        packages_dir.is_dir()) else []
    material_files = sum(
        1 for f in (vault_root / "material").rglob("*")
        if f.is_file() and f.name != ".gitkeep" and packages_dir not in
        f.parents) if (vault_root / "material").is_dir() else 0
    referencers: dict[str, int] = {}
    scan_dirs = [vault_root / d for d in ("_wiki", "writing", "reports")]
    for slug in packages:
        needle = f"material/packages/{slug}"
        count = 0
        for base in scan_dirs:
            if not base.is_dir():
                continue
            for f in base.rglob("*.md"):
                if needle in f.read_text(encoding="utf-8"):
                    count += 1
        referencers[slug] = count
    return {"packages": packages, "material_files": material_files,
            "referencers": referencers}


# ---------- CLI ----------

def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="mind-kit 知识包 ICM 化（PRD-597）")
    parser.add_argument("--vault", required=True, help="内容库根目录")
    sub = parser.add_subparsers(dest="cmd", required=True)
    for name in ("init", "verify", "links", "index"):
        sp = sub.add_parser(name)
        sp.add_argument("--slug", required=True)
    sub.add_parser("inventory")
    args = parser.parse_args(argv)
    vault = Path(args.vault).resolve()
    repo = Path(__file__).resolve().parents[1]

    if args.cmd == "inventory":
        print(json.dumps(inventory(vault), ensure_ascii=False, indent=2))
        return 0
    bundle = vault / "material" / "packages" / args.slug
    if args.cmd == "init":
        scaffold_bundle(repo, vault, args.slug)
        print(f"已落盘：{bundle}")
        return 0
    if not bundle.is_dir():
        print(f"✗ 包不存在：{bundle}", file=sys.stderr)
        return 2
    if args.cmd == "verify":
        s = run_verify(bundle, vault)
        print(json.dumps(s, ensure_ascii=False, indent=2))
        return 0 if s["verdict"] == "pass" else 1
    if args.cmd == "links":
        s = resolve_links(bundle)
        print(json.dumps(s, ensure_ascii=False, indent=2))
        return 0 if not s["broken"] else 1
    if args.cmd == "index":
        build_index(bundle)
        print(f"已重建：{bundle / '_index.md'}")
        return 0
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
