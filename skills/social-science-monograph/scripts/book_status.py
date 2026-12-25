#!/usr/bin/env python3
"""Inspect Book-as-Code monograph progress and identify the exact resume point after quota resets."""

import argparse
import json
import sys
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

import md_utils  # noqa: E402

CJK_RE = md_utils.CJK_RE


def count_cjk(text: str) -> int:
    return md_utils.count_cjk(text, mask_structure=True)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Display monograph completion metrics and next pending module for seamless quota-reset resumption."
    )
    parser.add_argument(
        "--workspace",
        default=".",
        help="Root directory of the book workspace (default: current directory).",
    )
    parser.add_argument(
        "--next-only",
        action="store_true",
        help="Print only the next incomplete section object as JSON (exits 0 if found, 2 if all done).",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        help="Output full status dashboard as machine-readable JSON.",
    )
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    workspace = Path(args.workspace).resolve()
    outline_path = workspace / "architecture" / "02_master_outline.json"
    manuscript_dir = workspace / "manuscript"
    summaries_dir = workspace / "architecture" / "summaries"

    if not outline_path.exists():
        msg = f"Master outline not found at {outline_path}. Run init_book_project.py first."
        print(json.dumps({"error": msg}) if (args.json or args.next_only) else f"[ERROR] {msg}")
        return 1

    outline = json.loads(outline_path.read_text(encoding="utf-8"))
    sections = sorted(outline.get("sections", []), key=lambda s: s.get("order", 0))
    target_total = outline.get("target_total_cn_chars", 200000)

    done_sections = []
    pending_sections = []
    sections_failed = 0
    sections_drafting = 0
    missing_summaries = []
    total_actual_cjk = 0
    volume_stats = {}

    for idx, sec in enumerate(sections):
        sid = sec.get("id", "")
        vid = sec.get("volume_id", "default")
        status = sec.get("status")
        md_file = manuscript_dir / f"{sid}.md"
        summary_file = summaries_dir / f"{sid}_summary.md"

        file_cjk = (
            md_utils.count_cjk(md_file.read_text(encoding="utf-8"), mask_structure=True)
            if md_file.exists()
            else 0
        )
        total_actual_cjk += file_cjk

        vstat = volume_stats.setdefault(
            vid, {"done": 0, "total": 0, "cjk_chars": 0, "target_chars": 0}
        )
        vstat["total"] += 1
        vstat["cjk_chars"] += file_cjk
        vstat["target_chars"] += sec.get("target_cn_chars", 4200)

        if status == "review_failed":
            sections_failed += 1
        elif status == "drafting":
            sections_drafting += 1

        is_done = status == "done" and md_file.exists()
        if is_done:
            vstat["done"] += 1
            done_sections.append(sid)
            if not summary_file.exists():
                missing_summaries.append(sid)
        else:
            prev_section_id = sections[idx - 1].get("id") if idx > 0 else None
            prev_summary_path = (
                f"architecture/summaries/{prev_section_id}_summary.md"
                if prev_section_id
                else None
            )
            prev_summary_exists = (
                (summaries_dir / f"{prev_section_id}_summary.md").exists()
                if prev_section_id
                else False
            )
            pending_sections.append(
                {
                    **sec,
                    "on_disk_file_exists": md_file.exists(),
                    "on_disk_cjk_chars": file_cjk,
                    "summary_exists": summary_file.exists(),
                    "prev_section_id": prev_section_id,
                    "prev_summary_path": prev_summary_path,
                    "prev_summary_exists": prev_summary_exists,
                }
            )

    next_section = pending_sections[0] if pending_sections else None

    if args.next_only:
        if next_section is None:
            print(json.dumps({"all_done": True}, ensure_ascii=False))
            return 2
        print(json.dumps(next_section, ensure_ascii=False, indent=2))
        return 0

    pct_chars = round((total_actual_cjk / max(1, target_total)) * 100, 1)
    pct_sections = round((len(done_sections) / max(1, len(sections))) * 100, 1)

    report = {
        "book_title": outline.get("book_title", ""),
        "workspace": str(workspace),
        "sections_done": len(done_sections),
        "sections_failed": sections_failed,
        "sections_drafting": sections_drafting,
        "sections_total": len(sections),
        "sections_progress_pct": pct_sections,
        "missing_summaries": missing_summaries,
        "actual_cjk_chars": total_actual_cjk,
        "target_cjk_chars": target_total,
        "chars_progress_pct": pct_chars,
        "all_done": next_section is None,
        "next_pending_section": next_section,
        "volume_breakdown": volume_stats,
    }

    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
        return 0

    bar_len = 24
    filled = min(bar_len, int(round(bar_len * total_actual_cjk / max(1, target_total))))
    bar = "█" * filled + "░" * (bar_len - filled)

    print(f"📚 《{report['book_title']}》 工程进度看板")
    print(f"   字数进度: [{bar}] {total_actual_cjk:,} / {target_total:,} 纯汉字 ({pct_chars}%)")
    print(
        f"   模块进度: {len(done_sections)} / {len(sections)} 节已通过硬门禁并定稿 ({pct_sections}%)"
        f" | 审校失败: {sections_failed} | 撰稿中: {sections_drafting}"
    )
    if missing_summaries:
        print(f"   缺失衔接摘要 (done 节): {', '.join(missing_summaries)}")
    print("\n   分卷统计:")
    for vid, vs in volume_stats.items():
        print(
            f"     - {vid}: {vs['done']}/{vs['total']} 节完成 | {vs['cjk_chars']:,} / {vs['target_chars']:,} 字"
        )

    if next_section:
        prev_path = next_section["prev_summary_path"]
        if prev_path:
            prev_status = "已存在" if next_section["prev_summary_exists"] else "缺失"
            prev_line = f"{prev_path} ({prev_status})"
        else:
            prev_line = "(无，本书首节)"
        print("\n🔄 断点续跑锚点 (Next Resume Target):")
        print(
            f"   下一待完成模块: [{next_section['id']}] 第{next_section['chapter_num']}章·第{next_section['section_num']}节 《{next_section['title']}》"
        )
        print(
            f"   磁盘草稿状态: {'已存在草稿 (' + str(next_section['on_disk_cjk_chars']) + ' 字，待审修)' if next_section['on_disk_file_exists'] else '尚未动笔'}"
            f" | 当前状态: {next_section.get('status', 'pending')}"
        )
        print(f"   前置衔接摘要: {prev_line}")
    else:
        print("\n✅ 全书所有模块均已定稿！可运行 python3 scripts/compile_book.py 执行终审合卷。")

    return 0


if __name__ == "__main__":
    sys.exit(main())
