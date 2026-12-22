#!/usr/bin/env python3
"""Compile completed monograph sections into a full publication-ready manuscript with TOC, Concept Index, and Bibliography."""

import argparse
import datetime as dt
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

CJK_RE = re.compile(r"[\u4e00-\u9fff]")
LEADING_H1_H2_RE = re.compile(r"^\s*#{1,2}\s+[^\n]+\n*")


def count_cjk(text: str) -> int:
    return len(CJK_RE.findall(text))


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Assemble all monograph sections into release/book_full.md and optional docx/epub formats."
    )
    parser.add_argument(
        "--workspace",
        default=".",
        help="Root directory of the book workspace (default: current directory).",
    )
    parser.add_argument(
        "--output-name",
        default="book_full",
        help="Base filename under release/ without extension (default: book_full).",
    )
    parser.add_argument(
        "--allow-partial",
        action="store_true",
        help="Compile available sections even if some outline sections are still pending.",
    )
    parser.add_argument(
        "--formats",
        default="md",
        help="Comma-separated output formats: md,docx,epub (docx/epub require pandoc on PATH).",
    )
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    workspace = Path(args.workspace).resolve()
    outline_path = workspace / "architecture" / "02_master_outline.json"
    concepts_path = workspace / "architecture" / "01_concept_dictionary.json"
    manuscript_dir = workspace / "manuscript"
    evidence_dir = workspace / "evidence"
    release_dir = workspace / "release"
    release_dir.mkdir(parents=True, exist_ok=True)

    if not outline_path.exists():
        print(f"[ERROR] Missing {outline_path}", file=sys.stderr)
        return 1

    outline = json.loads(outline_path.read_text(encoding="utf-8"))
    concepts_data = (
        json.loads(concepts_path.read_text(encoding="utf-8")) if concepts_path.exists() else {}
    )

    book_title = outline.get("book_title", "未命名社科专著")
    subtitle = outline.get("subtitle", "")
    volumes = {v["volume_id"]: v for v in outline.get("volumes", []) if "volume_id" in v}
    sections = sorted(outline.get("sections", []), key=lambda s: s.get("order", 0))

    missing = []
    for sec in sections:
        md_file = manuscript_dir / f"{sec['id']}.md"
        if not md_file.exists():
            missing.append(sec["id"])

    if missing and not args.allow_partial:
        print(
            f"[ERROR] 仍有 {len(missing)} 个模块尚未生成正文（如 {', '.join(missing[:5])}）。若需生成阶段预览本，请加 --allow-partial。",
            file=sys.stderr,
        )
        return 1

    toc_lines = ["## 目录\n"]
    body_blocks = []
    chapter_stats = {}
    concept_occurrences = {
        c["term"]: [] for c in concepts_data.get("core_concepts", []) if c.get("term")
    }

    seen_volumes = set()
    seen_chapters = set()
    total_body_cjk = 0

    for sec in sections:
        sid = sec["id"]
        vid = sec.get("volume_id", "")
        cnum = sec.get("chapter_num", 0)
        ctitle = sec.get("chapter_title", "")
        snum = sec.get("section_num", 1)
        stitle = sec.get("title", "")

        if vid and vid not in seen_volumes and vid in volumes:
            seen_volumes.add(vid)
            v_heading = volumes[vid].get("title", vid)
            toc_lines.append(f"- **{v_heading}**")
            body_blocks.append(f"\n\n# {v_heading}\n")
            if volumes[vid].get("core_question"):
                body_blocks.append(f"> **本卷核心问题**：{volumes[vid]['core_question']}\n")

        ch_key = (vid, cnum, ctitle)
        if ch_key not in seen_chapters:
            seen_chapters.add(ch_key)
            ch_label = f"第{cnum}章 {ctitle}" if cnum > 0 else ctitle
            toc_lines.append(f"  - **{ch_label}**")
            body_blocks.append(f"\n\n## {ch_label}\n")
            chapter_stats[ch_label] = {"sections": 0, "cjk_chars": 0}
        else:
            ch_label = f"第{cnum}章 {ctitle}" if cnum > 0 else ctitle

        sec_label = f"{cnum}.{snum} {stitle}" if cnum > 0 else f"{snum}. {stitle}"
        toc_lines.append(f"    - {sec_label}")

        md_file = manuscript_dir / f"{sid}.md"
        if md_file.exists():
            raw = md_file.read_text(encoding="utf-8").strip()
            cleaned = LEADING_H1_H2_RE.sub("", raw, count=1).strip()
            sec_cjk = count_cjk(cleaned)
            total_body_cjk += sec_cjk
            chapter_stats[ch_label]["sections"] += 1
            chapter_stats[ch_label]["cjk_chars"] += sec_cjk

            for term in concept_occurrences:
                if term in cleaned:
                    concept_occurrences[term].append(sec_label)

            body_blocks.append(f"\n### {sec_label}\n\n{cleaned}\n")
        else:
            body_blocks.append(f"\n### {sec_label}\n\n> *[本节待撰稿: {sid}]*\n")

    # Build Concept Index Appendix
    appendix_blocks = []
    core_concepts = concepts_data.get("core_concepts", [])
    if core_concepts:
        appendix_blocks.append("\n\n# 附录一：核心原创概念与分析术语索引\n")
        for c in core_concepts:
            term = c.get("term", "")
            if term.startswith("待定"):
                continue
            en_term = c.get("en_term", "")
            defn = c.get("definition", "")
            bcond = c.get("boundary_conditions", "")
            occ = concept_occurrences.get(term, [])
            occ_str = "；".join(occ[:8]) + (f" 等共 {len(occ)} 节" if len(occ) > 8 else "")
            appendix_blocks.append(
                f"### {term}（{en_term}）\n\n"
                f"**操作化定义**：{defn}\n\n"
                f"**适用边界条件**：{bcond}\n\n"
                f"**主要出现章节**：{occ_str or '全书通论'}\n"
            )

    # Build Consolidated Evidence & Bibliography Appendix
    ev_files = sorted(evidence_dir.glob("*.md"))
    if ev_files:
        appendix_blocks.append("\n\n# 附录二：实证史料与参考文献总目\n")
        for evf in ev_files:
            content = evf.read_text(encoding="utf-8").strip()
            if content:
                cleaned_ev = LEADING_H1_H2_RE.sub("", content, count=1).strip()
                appendix_blocks.append(f"\n## 来源卷档：`{evf.stem}`\n\n{cleaned_ev}\n")

    full_title = f"{book_title}：{subtitle}" if subtitle else book_title
    header = (
        f"---\n"
        f"title: \"{full_title}\"\n"
        f"date: \"{dt.date.today().isoformat()}\"\n"
        f"---\n\n"
        f"# {full_title}\n\n"
    )

    full_markdown = (
        header
        + "\n".join(toc_lines)
        + "\n\n---\n"
        + "\n".join(body_blocks)
        + "\n".join(appendix_blocks)
    )

    md_out = release_dir / f"{args.output_name}.md"
    md_out.write_text(full_markdown, encoding="utf-8")

    total_doc_cjk = count_cjk(full_markdown)
    exported_files = [str(md_out)]

    requested_formats = {f.strip().lower() for f in args.formats.split(",") if f.strip()}
    pandoc_bin = shutil.which("pandoc")
    for fmt in ("docx", "epub"):
        if fmt in requested_formats:
            if not pandoc_bin:
                print(f"[WARN] 未检测到 pandoc，跳过 {fmt} 导出（Markdown 总稿已生成）。", file=sys.stderr)
                continue
            out_file = release_dir / f"{args.output_name}.{fmt}"
            cmd = [pandoc_bin, str(md_out), "-o", str(out_file), "--toc", "--toc-depth=3"]
            res = subprocess.run(cmd, capture_output=True, text=True)
            if res.returncode == 0:
                exported_files.append(str(out_file))
            else:
                print(f"[WARN] pandoc 导出 {fmt} 失败: {res.stderr.strip()}", file=sys.stderr)

    report = {
        "book_title": full_title,
        "compiled_at": dt.datetime.now().isoformat(timespec="seconds"),
        "body_pure_cjk_chars": total_body_cjk,
        "total_with_appendices_cjk_chars": total_doc_cjk,
        "target_cjk_chars": outline.get("target_total_cn_chars", 200000),
        "sections_compiled": len(sections) - len(missing),
        "sections_missing": missing,
        "chapter_breakdown": chapter_stats,
        "exported_files": exported_files,
    }
    report_out = release_dir / "compilation_report.json"
    report_out.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
