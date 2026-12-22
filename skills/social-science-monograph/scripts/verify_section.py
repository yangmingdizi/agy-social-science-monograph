#!/usr/bin/env python3
"""Automated Hard-Gate quality verifier for a drafted social science monograph section."""

import argparse
import json
import re
import sys
from pathlib import Path

DEFAULT_FORBIDDEN_PHRASES = [
    "总而言之",
    "综上所述",
    "值得注意的是",
    "不可否认",
    "是一把双刃剑",
    "双刃剑",
    "不仅如此",
    "毋庸置疑",
    "显而易见",
    "不言而喻",
    "在这个瞬息万变的时代",
    "随着社会的发展",
    "随着时代的发展",
    "让我们拭目以待",
    "具有重要意义",
    "具有深远意义",
    "提供了新的视角",
    "注入了新的活力",
    "发人深省",
    "引人深思",
]

CJK_RE = re.compile(r"[\u4e00-\u9fff]")
LIST_LINE_RE = re.compile(r"^\s*(?:[-*+]\s+|\d+[.)、]\s+|[（(]\d+[)）]\s+)")
SUBHEADING_RE = re.compile(r"^\s*#{3,6}\s+")
UNVERIFIED_RE = re.compile(r"\[(?:待核查|待补充|TODO|TBD|CITATION NEEDED)[^\]]*\]", re.IGNORECASE)


def count_cjk(text: str) -> int:
    return len(CJK_RE.findall(text))


def load_json(path: Path) -> dict:
    if not path.exists():
        return {}
    return json.loads(path.read_text(encoding="utf-8"))


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Verify pure CJK character count, anti-AI cliches, prose density, and concept alignment."
    )
    parser.add_argument("markdown_file", help="Path to the drafted section Markdown file.")
    parser.add_argument(
        "--workspace",
        default=".",
        help="Root directory of the book workspace (default: current directory).",
    )
    parser.add_argument(
        "--section-id",
        default="",
        help="Section ID in architecture/02_master_outline.json (defaults to filename stem).",
    )
    parser.add_argument(
        "--min-chars",
        type=int,
        default=0,
        help="Minimum pure CJK characters required (defaults to 95%% of outline target_cn_chars, or 4000).",
    )
    parser.add_argument(
        "--max-list-ratio",
        type=float,
        default=0.05,
        help="Maximum allowed ratio of bullet/numbered list + H3-H6 lines to non-empty lines (default: 0.05).",
    )
    parser.add_argument(
        "--allow-unverified",
        action="store_true",
        help="Allow explicit [待核查出处] markers without failing (useful for early exploratory drafts).",
    )
    parser.add_argument(
        "--mark-done",
        action="store_true",
        help="If verification passes, update section status='done' and actual_cn_chars in 02_master_outline.json.",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        help="Emit machine-readable JSON result to stdout.",
    )
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    md_path = Path(args.markdown_file).resolve()
    workspace = Path(args.workspace).resolve()

    if not md_path.exists():
        err = {"pass": False, "errors": [f"File not found: {md_path}"]}
        print(json.dumps(err, ensure_ascii=False) if args.json else f"[FAIL] {err['errors'][0]}")
        return 1

    text = md_path.read_text(encoding="utf-8")
    lines = text.splitlines()
    non_empty_lines = [ln for ln in lines if ln.strip()]
    section_id = args.section_id or md_path.stem

    outline_path = workspace / "architecture" / "02_master_outline.json"
    concepts_path = workspace / "architecture" / "01_concept_dictionary.json"
    custom_blacklist_path = workspace / "architecture" / "forbidden_phrases.txt"

    outline = load_json(outline_path)
    concepts_data = load_json(concepts_path)

    section_meta = None
    for sec in outline.get("sections", []):
        if sec.get("id") == section_id:
            section_meta = sec
            break

    # Determine minimum CJK threshold
    if args.min_chars > 0:
        min_chars = args.min_chars
    elif section_meta and section_meta.get("target_cn_chars"):
        min_chars = int(section_meta["target_cn_chars"] * 0.95)
    else:
        min_chars = 4000

    errors = []
    warnings = []

    # 1. Pure CJK character count check
    cjk_count = count_cjk(text)
    if cjk_count < min_chars:
        deficit = min_chars - cjk_count
        errors.append(
            f"纯汉字字数不足：当前 {cjk_count} 字，硬门禁最低要求 {min_chars} 字（还差 {deficit} 字）。请深化微观机制推演与案例深描，切勿注水。"
        )

    # 2. Forbidden AI cliche check
    forbidden_phrases = list(DEFAULT_FORBIDDEN_PHRASES)
    if custom_blacklist_path.exists():
        extra = [
            ln.strip()
            for ln in custom_blacklist_path.read_text(encoding="utf-8").splitlines()
            if ln.strip() and not ln.strip().startswith("#")
        ]
        forbidden_phrases.extend(extra)

    cliche_hits = []
    for idx, ln in enumerate(lines, start=1):
        for phrase in dict.fromkeys(forbidden_phrases):
            if phrase in ln:
                cliche_hits.append(f"L{idx}: '{phrase}'")
    if cliche_hits:
        errors.append(
            f"命中 AI 套话黑名单（共 {len(cliche_hits)} 处）：{', '.join(cliche_hits[:10])}。请删改为空手直入的实体机制推演。"
        )

    # 3. Structural prose density (anti-list / anti-outline padding)
    total_non_empty = max(1, len(non_empty_lines))
    list_or_subhead_lines = sum(
        1 for ln in non_empty_lines if LIST_LINE_RE.match(ln) or SUBHEADING_RE.match(ln)
    )
    list_ratio = list_or_subhead_lines / total_non_empty
    if list_ratio > args.max_list_ratio:
        errors.append(
            f"碎片化列表/小标题占比超标：当前 {list_ratio:.1%}（{list_or_subhead_lines}/{total_non_empty} 行），上限为 {args.max_list_ratio:.1%}。请将要点列表改写为绵密连贯的学术论证段落。"
        )

    # Check average substantive paragraph length (excluding headings/lists/blockquotes)
    prose_paragraphs = [
        ln.strip()
        for ln in non_empty_lines
        if not ln.lstrip().startswith(("#", ">", "|", "```")) and not LIST_LINE_RE.match(ln)
    ]
    if len(prose_paragraphs) < 8:
        warnings.append(f"正文自然段落数偏少（仅 {len(prose_paragraphs)} 段），请检查段落划分与推演层次。")

    # 4. Concept dictionary alignment & forbidden synonyms
    concept_map = {c.get("term"): c for c in concepts_data.get("core_concepts", []) if c.get("term")}
    for term, cobj in concept_map.items():
        for bad_syn in cobj.get("forbidden_synonyms", []):
            if bad_syn and not bad_syn.startswith("示例") and bad_syn in text:
                errors.append(
                    f"概念漂移违例：正文出现了禁用混同词 '{bad_syn}'，请统一替换为词典标准术语 '{term}'（{cobj.get('id', '')}）。"
                )

    if section_meta:
        missing_concepts = [
            kc
            for kc in section_meta.get("key_concepts", [])
            if kc and not kc.startswith("待定") and kc not in text
        ]
        if missing_concepts:
            errors.append(
                f"缺失本节大纲指定的锚定概念：{', '.join(missing_concepts)}。请确保与总纲核心概念体系咬合。"
            )

        missing_ev = [
            ev
            for ev in section_meta.get("required_evidence_ids", [])
            if ev and ev != "EV-001" and ev not in text
        ]
        if missing_ev:
            warnings.append(
                f"未检测到本节大纲关联的实证编号显式标记（{', '.join(missing_ev)}），请确认是否已实质融入案例并在文末/脚注溯源。"
            )

    # 5. Unverified citation markers check
    unverified_hits = UNVERIFIED_RE.findall(text)
    if unverified_hits and not args.allow_unverified:
        errors.append(
            f"存在 {len(unverified_hits)} 处未核实文献/事实占位符（如 {unverified_hits[0]}）。请检索核实并写入 evidence/ 后替换为真实引文。"
        )
    elif unverified_hits:
        warnings.append(f"存在 {len(unverified_hits)} 处待核查标记，终审前必须清零。")

    passed = len(errors) == 0

    # Optional atomic state update
    if passed and args.mark_done and section_meta is not None:
        section_meta["status"] = "done"
        section_meta["actual_cn_chars"] = cjk_count
        outline_path.write_text(
            json.dumps(outline, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )

    result = {
        "pass": passed,
        "section_id": section_id,
        "file": str(md_path),
        "cjk_chars": cjk_count,
        "min_required_chars": min_chars,
        "list_and_subheading_ratio": round(list_ratio, 4),
        "max_allowed_ratio": args.max_list_ratio,
        "paragraph_count": len(prose_paragraphs),
        "marked_done": bool(passed and args.mark_done and section_meta is not None),
        "errors": errors,
        "warnings": warnings,
    }

    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    else:
        status_tag = "PASS" if passed else "FAIL"
        print(
            f"[{status_tag}] {section_id} | 纯汉字: {cjk_count}/{min_chars} | 列表/小标题率: {list_ratio:.1%} | 段落数: {len(prose_paragraphs)}"
        )
        for e in errors:
            print(f"  [ERROR] {e}")
        for w in warnings:
            print(f"  [WARN]  {w}")

    return 0 if passed else 1


if __name__ == "__main__":
    sys.exit(main())
