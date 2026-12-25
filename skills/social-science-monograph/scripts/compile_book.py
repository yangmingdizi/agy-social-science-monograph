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

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

import md_utils  # noqa: E402
import validate_architecture  # noqa: E402

CJK_RE = md_utils.CJK_RE
LEADING_H1_H2_RE = re.compile(r"^\s*#{1,2}\s+[^\n]+\n*")
_HEADING_REPLACE_RE = re.compile(r"^([ \t]{0,3})(#{1,6})([ \t]+.+)$")

_EV_ID_CORE = r"EV-[A-Za-z0-9_-]+"
_EV_MULTI_INSIDE = rf"{_EV_ID_CORE}(?:[ \t]*[,，;；、][ \t]*{_EV_ID_CORE})*"
_EV_BRACKETED = rf"\[[ \t]*{_EV_MULTI_INSIDE}[ \t]*\]"
_EV_BRACKETED_LIST = rf"{_EV_BRACKETED}(?:[ \t]*[,，;；、]?[ \t]*{_EV_BRACKETED})*"
_EV_PAREN_WRAPPED = rf"[（(][ \t]*{_EV_BRACKETED_LIST}[ \t]*[）)]"
EV_MARKER_RE = re.compile(
    rf"([ \t]*)(?:{_EV_PAREN_WRAPPED}|{_EV_BRACKETED_LIST})(?!\()([ \t]*)"
)
_PUNCT_NO_LEADING_SPACE = set("。，；：、！？）)”’」』.,;:!?)")


def count_cjk(text: str) -> int:
    return md_utils.count_cjk(text)


def _line_ending_len(line: str) -> int:
    if line.endswith("\r\n"):
        return 2
    if line.endswith(("\n", "\r")):
        return 1
    return 0


def _shift_internal_headings(md_text: str) -> str:
    """Shift section-internal headings outside fenced code blocks so min level becomes H4."""
    lines = md_text.splitlines(keepends=True)

    # Pass 1: find minimum heading level outside fenced code blocks
    min_lvl: int | None = None
    fence_char = ""
    fence_len = 0
    close_re: re.Pattern[str] | None = None
    for line in lines:
        nl_len = _line_ending_len(line)
        body = line[:-nl_len] if nl_len else line
        if fence_len == 0:
            m_open = md_utils.FENCE_OPEN_RE.match(body)
            if m_open:
                fence_str = m_open.group(2)
                fence_char = fence_str[0]
                fence_len = len(fence_str)
                close_re = re.compile(
                    rf"^[ \t]*{re.escape(fence_char)}{{{fence_len},}}[ \t]*$"
                )
                continue
            m_head = md_utils.HEADING_PARSE_RE.match(body)
            if m_head:
                lvl = len(m_head.group(1))
                if min_lvl is None or lvl < min_lvl:
                    min_lvl = lvl
        else:
            if close_re is not None and close_re.match(body):
                fence_len = 0
                fence_char = ""
                close_re = None

    if min_lvl is None or min_lvl > 3:
        return md_text

    delta = 4 - min_lvl

    # Pass 2: shift heading levels outside fenced code blocks (capped at H6)
    out: list[str] = []
    fence_char = ""
    fence_len = 0
    close_re = None
    for line in lines:
        nl_len = _line_ending_len(line)
        body = line[:-nl_len] if nl_len else line
        ending = line[len(body) :]
        if fence_len == 0:
            m_open = md_utils.FENCE_OPEN_RE.match(body)
            if m_open:
                fence_str = m_open.group(2)
                fence_char = fence_str[0]
                fence_len = len(fence_str)
                close_re = re.compile(
                    rf"^[ \t]*{re.escape(fence_char)}{{{fence_len},}}[ \t]*$"
                )
                out.append(line)
                continue
            m_rep = _HEADING_REPLACE_RE.match(body)
            if m_rep:
                new_lvl = min(6, len(m_rep.group(2)) + delta)
                out.append(f"{m_rep.group(1)}{'#' * new_lvl}{m_rep.group(3)}{ending}")
                continue
            out.append(line)
        else:
            out.append(line)
            if close_re is not None and close_re.match(body):
                fence_len = 0
                fence_char = ""
                close_re = None
    return "".join(out)


def _transform_ev_markers(
    md_text: str,
    ev_mode: str,
    used_footnotes: list[str],
    used_footnotes_set: set[str],
) -> str:
    """Transform [EV-...] citation markers outside code blocks/spans using offset-preserving mask."""
    if ev_mode == "keep":
        return md_text

    masked = md_utils.mask_frontmatter_and_code(md_text)
    matches = list(EV_MARKER_RE.finditer(masked))
    if not matches:
        return md_text

    parts: list[str] = []
    cursor = 0
    n = len(md_text)

    for m in matches:
        start, end = m.start(), m.end()
        lead, trail = m.group(1), m.group(2)
        raw_match = md_text[start:end]
        core_match = raw_match[len(lead) : len(raw_match) - len(trail) if trail else len(raw_match)]

        # In strip mode, drop dangling separator right before a bare [EV-...] inside mixed parens
        adj_start = start
        if ev_mode == "strip" and not core_match.startswith(("（", "(")):
            left_slice = md_text[cursor:start]
            right_slice = md_text[end:]
            m_sep = re.search(r"[ \t]*[,，;；][ \t]*$", left_slice)
            if m_sep and re.match(r"^[）)]", right_slice):
                adj_start = cursor + m_sep.start()

        parts.append(md_text[cursor:adj_start])

        prev_ch = md_text[adj_start - 1] if adj_start > 0 else ""
        next_ch = md_text[end] if end < n else ""

        if ev_mode == "footnote":
            ids = list(dict.fromkeys(validate_architecture.EV_ID_RE.findall(core_match)))
            for eid in ids:
                if eid not in used_footnotes_set:
                    used_footnotes_set.add(eid)
                    used_footnotes.append(eid)
            replacement = "".join(f"[^{eid}]" for eid in ids)
            if trail and next_ch and next_ch not in ("\n", "\r") and next_ch not in _PUNCT_NO_LEADING_SPACE:
                if next_ch.isascii() and next_ch.isalnum():
                    replacement += trail
            parts.append(replacement)
        else:  # strip
            if (
                (lead or trail)
                and prev_ch.isascii()
                and prev_ch.isalnum()
                and next_ch.isascii()
                and next_ch.isalnum()
            ):
                parts.append(" ")
            elif prev_ch == "|" and next_ch == "|":
                parts.append(" ")
            else:
                parts.append("")

        cursor = end

    parts.append(md_text[cursor:])
    return "".join(parts)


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
    parser.add_argument(
        "--ev-mode",
        choices=["keep", "footnote", "strip"],
        default="keep",
        help="How to render [EV-...] evidence markers in compiled body prose (default: keep).",
    )
    parser.add_argument(
        "--cited-only",
        action="store_true",
        help="Render only cited evidence entries in Appendix II bibliography.",
    )
    parser.add_argument(
        "--reference-doc",
        default="",
        help="Optional .docx reference template path passed to Pandoc (--reference-doc=...).",
    )
    parser.add_argument(
        "--strict-export",
        action="store_true",
        help="Return exit code 1 if any requested docx/epub export fails or pandoc is missing.",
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
    ev_index = validate_architecture.load_evidence_index(workspace)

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
    cited_ev_order: list[str] = []
    cited_ev_seen: set[str] = set()
    used_footnotes: list[str] = []
    used_footnotes_set: set[str] = set()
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
        ch_label = f"第{cnum}章 {ctitle}" if cnum > 0 else ctitle
        if ch_key not in seen_chapters:
            seen_chapters.add(ch_key)
            toc_lines.append(f"  - **{ch_label}**")
            body_blocks.append(f"\n\n## {ch_label}\n")
            chapter_stats[ch_label] = {"sections": 0, "cjk_chars": 0}

        sec_label = f"{cnum}.{snum} {stitle}" if cnum > 0 else f"{snum}. {stitle}"
        toc_lines.append(f"    - {sec_label}")

        md_file = manuscript_dir / f"{sid}.md"
        if md_file.exists():
            raw = md_file.read_text(encoding="utf-8")
            cleaned = md_utils.strip_yaml_frontmatter(raw).strip()
            cleaned = LEADING_H1_H2_RE.sub("", cleaned, count=1).strip()
            cleaned = _shift_internal_headings(cleaned)

            masked_sec = md_utils.mask_for_prose_structure(cleaned)
            for eid in validate_architecture.EV_ID_RE.findall(masked_sec):
                if eid not in cited_ev_seen:
                    cited_ev_seen.add(eid)
                    cited_ev_order.append(eid)

            rendered = _transform_ev_markers(
                cleaned, args.ev_mode, used_footnotes, used_footnotes_set
            )

            sec_cjk = md_utils.count_cjk(cleaned, mask_structure=True)
            total_body_cjk += sec_cjk
            chapter_stats[ch_label]["sections"] += 1
            chapter_stats[ch_label]["cjk_chars"] += sec_cjk

            for term in concept_occurrences:
                if term in masked_sec:
                    concept_occurrences[term].append(sec_label)

            body_blocks.append(f"\n### {sec_label}\n\n{rendered}\n")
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
    has_real_ev = any(not v.get("is_placeholder") for v in ev_index.values())
    active_ev_index = (
        {k: v for k, v in ev_index.items() if not v.get("is_placeholder")}
        if has_real_ev
        else ev_index
    )
    if args.cited_only:
        bib_ids = [eid for eid in cited_ev_order if eid in active_ev_index]
    else:
        bib_ids = sorted(active_ev_index.keys())

    seen_citations: set[str] = set()
    bib_lines: list[str] = []
    for eid in bib_ids:
        cit = (active_ev_index[eid].get("citation") or "").strip()
        if not cit or cit in seen_citations:
            continue
        seen_citations.add(cit)
        bib_lines.append(f"- **[{eid}]** {cit}")

    ev_files = sorted(evidence_dir.glob("*.md")) if evidence_dir.exists() else []
    include_raw_notes = not (args.ev_mode == "strip" or args.cited_only)

    if bib_lines or (ev_files and include_raw_notes):
        appendix_blocks.append("\n\n# 附录二：实证史料与参考文献总目\n")
        if bib_lines:
            appendix_blocks.append("\n## 参考文献与实证档案索引\n\n" + "\n".join(bib_lines) + "\n")
        if include_raw_notes and ev_files:
            for evf in ev_files:
                raw_ev = evf.read_text(encoding="utf-8")
                content = md_utils.strip_yaml_frontmatter(raw_ev).strip()
                if content:
                    cleaned_ev = LEADING_H1_H2_RE.sub("", content, count=1).strip()
                    appendix_blocks.append(f"\n## 来源卷档：`{evf.stem}`\n\n{cleaned_ev}\n")
    elif args.cited_only and cited_ev_order:
        appendix_blocks.append(
            "\n\n# 附录二：实证史料与参考文献总目\n\n> *（未在实证库中检出已登记的被引文献条目）*\n"
        )

    footnote_block = ""
    if args.ev_mode == "footnote" and used_footnotes:
        fn_lines = []
        for eid in used_footnotes:
            info = ev_index.get(eid)
            ref_text = (info.get("citation") or info.get("title") or eid) if info else eid
            ref_text = " ".join(ref_text.splitlines()).strip()
            fn_lines.append(f"[^{eid}]: {ref_text}")
        footnote_block = "\n\n" + "\n\n".join(fn_lines) + "\n"

    full_title = f"{book_title}：{subtitle}" if subtitle else book_title
    header = (
        f"---\n"
        f"title: {json.dumps(full_title, ensure_ascii=False)}\n"
        f"date: {json.dumps(dt.date.today().isoformat(), ensure_ascii=False)}\n"
        f"---\n\n"
        f"# {full_title}\n\n"
    )

    full_markdown = (
        header
        + "\n".join(toc_lines)
        + "\n\n---\n"
        + "\n".join(body_blocks)
        + "\n".join(appendix_blocks)
        + footnote_block
    )

    md_out = release_dir / f"{args.output_name}.md"
    md_out.write_text(full_markdown, encoding="utf-8")

    total_doc_cjk = md_utils.count_cjk(full_markdown, mask_structure=True)
    exported_files = [str(md_out)]
    export_warnings: list[str] = []

    requested_formats = {f.strip().lower() for f in args.formats.split(",") if f.strip()}
    pandoc_bin = shutil.which("pandoc")
    ref_doc_path: Path | None = None
    if args.reference_doc:
        candidate = Path(args.reference_doc).expanduser().resolve()
        if candidate.exists():
            ref_doc_path = candidate
        elif "docx" in requested_formats:
            warn_msg = f"指定的 --reference-doc 不存在：{candidate}"
            export_warnings.append(warn_msg)
            print(f"[WARN] {warn_msg}", file=sys.stderr)

    for fmt in ("docx", "epub"):
        if fmt in requested_formats:
            if not pandoc_bin:
                warn_msg = f"未检测到 pandoc，跳过 {fmt} 导出（Markdown 总稿已生成）。"
                export_warnings.append(warn_msg)
                print(f"[WARN] {warn_msg}", file=sys.stderr)
                continue
            if fmt == "docx" and args.reference_doc and ref_doc_path is None:
                continue
            out_file = release_dir / f"{args.output_name}.{fmt}"
            cmd = [
                pandoc_bin,
                str(md_out),
                "-o",
                str(out_file),
                "--toc",
                "--toc-depth=3",
                "--metadata=lang:zh-CN",
            ]
            if fmt == "docx" and ref_doc_path is not None:
                cmd.append(f"--reference-doc={ref_doc_path}")
            res = subprocess.run(cmd, capture_output=True, text=True)
            if res.returncode == 0:
                exported_files.append(str(out_file))
            else:
                warn_msg = f"pandoc 导出 {fmt} 失败: {res.stderr.strip()}"
                export_warnings.append(warn_msg)
                print(f"[WARN] {warn_msg}", file=sys.stderr)

    report = {
        "book_title": full_title,
        "compiled_at": dt.datetime.now().isoformat(timespec="seconds"),
        "body_pure_cjk_chars": total_body_cjk,
        "total_with_appendices_cjk_chars": total_doc_cjk,
        "target_cjk_chars": outline.get("target_total_cn_chars", 200000),
        "sections_compiled": len(sections) - len(missing),
        "sections_missing": missing,
        "ev_mode": args.ev_mode,
        "cited_only": bool(args.cited_only),
        "cited_evidence_ids": cited_ev_order,
        "chapter_breakdown": chapter_stats,
        "exported_files": exported_files,
        "export_warnings": export_warnings,
    }
    report_out = release_dir / "compilation_report.json"
    report_out.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    print(json.dumps(report, ensure_ascii=False, indent=2))
    if args.strict_export and export_warnings:
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
