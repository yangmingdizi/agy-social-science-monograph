#!/usr/bin/env python3
"""Initialize a Book-as-Code social science monograph workspace."""

import argparse
import json
import math
import shutil
import subprocess
import sys
from pathlib import Path


ALL_SCRIPTS = (
    "md_utils.py",
    "validate_architecture.py",
    "audit_chinese_prose.py",
    "press_proofread.py",
    "verify_section.py",
    "book_status.py",
    "compile_book.py",
)
SCHEMA_FILES = (
    "concept_dictionary.schema.json",
    "master_outline.schema.json",
)


def _sync_tooling(target: Path, script_dir: Path, skill_root: Path, resources_dir: Path) -> list[str]:
    """Copy scripts, schemas, references, and terminology presets into the workspace."""
    updated: list[str] = []

    scripts_dst = target / "scripts"
    schemas_dst = target / "architecture" / "schemas"
    refs_dst = target / "architecture" / "references"
    presets_dst = target / "architecture" / "terminology_presets"
    for d in (scripts_dst, schemas_dst, refs_dst, presets_dst):
        d.mkdir(parents=True, exist_ok=True)

    for helper_name in ALL_SCRIPTS:
        src = script_dir / helper_name
        dst = scripts_dst / helper_name
        if src.exists():
            shutil.copyfile(src, dst)
            dst.chmod(0o755)
            updated.append(f"scripts/{helper_name}")

    for schema_name in SCHEMA_FILES:
        src = resources_dir / schema_name
        dst = schemas_dst / schema_name
        if src.exists():
            shutil.copyfile(src, dst)
            updated.append(f"architecture/schemas/{schema_name}")

    refs_src = skill_root / "references"
    if refs_src.exists():
        for src in sorted(refs_src.glob("*.md")):
            dst = refs_dst / src.name
            shutil.copyfile(src, dst)
            updated.append(f"architecture/references/{src.name}")

    presets_src = resources_dir / "terminology_presets"
    if presets_src.exists():
        for src in sorted(presets_src.glob("*.json")):
            dst = presets_dst / src.name
            shutil.copyfile(src, dst)
            updated.append(f"architecture/terminology_presets/{src.name}")

    return updated


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Scaffold a Book-as-Code workspace for a long-form social science monograph."
    )
    parser.add_argument(
        "--target",
        default=".",
        help="Target directory for the book project (default: current directory).",
    )
    parser.add_argument(
        "--title",
        default="未命名社科专著",
        help="Working title of the monograph.",
    )
    parser.add_argument(
        "--subtitle",
        default="原创理论机制与实证深描",
        help="Working subtitle of the monograph.",
    )
    parser.add_argument(
        "--target-chars",
        type=int,
        default=200000,
        help="Target total pure Chinese (CJK) characters (default: 200000).",
    )
    parser.add_argument(
        "--section-chars",
        type=int,
        default=4200,
        help="Target pure Chinese characters per section module (default: 4200).",
    )
    parser.add_argument(
        "--press-profile",
        choices=["academic", "cn-press"],
        default="academic",
        help="Default proofreading profile stored in 02_master_outline.json (default: academic).",
    )
    parser.add_argument(
        "--terminology-presets",
        default="",
        help="Comma-separated terminology presets to store in 02_master_outline.json (or 'none' for empty list).",
    )
    parser.add_argument(
        "--no-git",
        action="store_true",
        help="Skip initializing a Git repository in the target directory.",
    )
    parser.add_argument(
        "--force",
        action="store_true",
        help="Overwrite existing starter skeleton JSON/MD files in architecture/.",
    )
    parser.add_argument(
        "--upgrade",
        action="store_true",
        help="Upgrade scripts, schemas, references, and terminology presets without overwriting project content.",
    )
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    if args.upgrade and args.force:
        print("[ERROR] --upgrade and --force are mutually exclusive.", file=sys.stderr)
        return 1

    script_dir = Path(__file__).resolve().parent
    skill_root = script_dir.parent
    resources_dir = skill_root / "resources"

    target = Path(args.target).resolve()
    target.mkdir(parents=True, exist_ok=True)

    # Upgrade mode: refresh scripts, schemas, references, and presets only
    if args.upgrade:
        updated_files = _sync_tooling(target, script_dir, skill_root, resources_dir)
        summary = {
            "workspace": str(target),
            "upgraded": True,
            "updated_files": updated_files,
        }
        print(json.dumps(summary, ensure_ascii=False, indent=2))
        return 0

    # Create standard Book-as-Code directory hierarchy
    dirs = [
        target / "architecture" / "summaries",
        target / "architecture" / "schemas",
        target / "architecture" / "references",
        target / "architecture" / "terminology_presets",
        target / "architecture" / "reviews",
        target / "evidence",
        target / "manuscript",
        target / "release",
        target / "scripts",
    ]
    for d in dirs:
        d.mkdir(parents=True, exist_ok=True)

    # 1. Install or merge GEMINI.md constitution
    gemini_src = resources_dir / "GEMINI.book.md"
    gemini_dst = target / "GEMINI.md"
    if gemini_src.exists():
        if not gemini_dst.exists() or args.force:
            shutil.copyfile(gemini_src, gemini_dst)
        else:
            existing = gemini_dst.read_text(encoding="utf-8")
            if "Book-as-Code" not in existing:
                gemini_dst.write_text(
                    existing.rstrip() + "\n\n---\n\n" + gemini_src.read_text(encoding="utf-8"),
                    encoding="utf-8",
                )

    # 2. Copy helper scripts, JSON schemas, references, and terminology presets
    synced_files = _sync_tooling(target, script_dir, skill_root, resources_dir)

    # 3. Copy starter evidence template if absent (or --force)
    evidence_src = resources_dir / "evidence_template.md"
    evidence_dst = target / "evidence" / "vol0_evidence.md"
    installed_evidence: list[str] = []
    if evidence_src.exists():
        if not evidence_dst.exists() or args.force:
            shutil.copyfile(evidence_src, evidence_dst)
        installed_evidence.append("evidence/vol0_evidence.md")

    # 4. Create starter skeleton files if absent
    recommended_sections = max(5, math.ceil(args.target_chars / max(2000, args.section_chars)))

    thesis_path = target / "architecture" / "00_core_thesis.md"
    if not thesis_path.exists() or args.force:
        thesis_path.write_text(
            f"# 《{args.title}：{args.subtitle}》核心理论公理与解释机制\n\n"
            "> 状态：待通过 Phase 1 (`/plan /grill-me` + `/boost`) 压力测试定稿。\n\n"
            "## 1. 核心经验悖论（Empirical Paradox）\n"
            "- [在此填入激发全书的具体历史/制度/社会反常现象]\n\n"
            "## 2. 既有理论范式的解释盲区（Literature Failure）\n"
            "- [点名需要对话与突破的 2-3 个主流理论命题及其隐藏假设]\n\n"
            "## 3. 原创核心机制与公理命题（Original Mechanism & Axioms）\n"
            "- **核心自变量 / 结构条件**：\n"
            "- **微观行动者激励与博弈摩擦**：\n"
            "- **宏观制度/结构涌现结果**：\n\n"
            "## 4. 可证伪边界条件与竞争性解释回应（Scope & Falsifiability）\n"
            "- [明确理论在何种边界条件下失效，以及如何排除内生性/因果倒置]\n",
            encoding="utf-8",
        )

    concepts_path = target / "architecture" / "01_concept_dictionary.json"
    if not concepts_path.exists() or args.force:
        starter_concepts = {
            "book_title": args.title,
            "core_concepts": [
                {
                    "id": "C01",
                    "term": "待定核心概念一",
                    "en_term": "Pending Core Concept I",
                    "definition": "请在 Phase 1 定稿后替换为严格的操作化定义与机制内涵。",
                    "analytical_level": "cross-level",
                    "boundary_conditions": "请注明该概念适用的历史/制度边界条件。",
                    "forbidden_synonyms": ["示例禁用近义词A", "示例模糊口号词B"],
                    "first_introduced_in": "intro_sec01",
                }
            ],
        }
        concepts_path.write_text(
            json.dumps(starter_concepts, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )

    raw_presets = args.terminology_presets.strip()
    terminology_presets: list[str] | None = None
    if raw_presets:
        if raw_presets.lower() == "none":
            terminology_presets = []
        else:
            terminology_presets = [p.strip() for p in raw_presets.split(",") if p.strip()]

    outline_path = target / "architecture" / "02_master_outline.json"
    if not outline_path.exists() or args.force:
        starter_outline = {
            "book_title": args.title,
            "subtitle": args.subtitle,
            "target_total_cn_chars": args.target_chars,
            "press_profile": args.press_profile,
            "recommended_section_count": recommended_sections,
            "volumes": [
                {
                    "volume_id": "vol0",
                    "title": "导论卷：问题意识与理论破局",
                    "core_question": "核心经验悖论是什么？既有范式为何失效？",
                    "evidence_file": "evidence/vol0_evidence.md",
                }
            ],
            "sections": [
                {
                    "order": 1,
                    "id": "intro_sec01",
                    "volume_id": "vol0",
                    "chapter_num": 0,
                    "chapter_title": "导论",
                    "section_num": 1,
                    "title": "经验反常与问题提出（示例占位，请在 Phase 2 扩展为完整模块表）",
                    "target_cn_chars": args.section_chars,
                    "opening_paradox": "待填入具体历史或田野反常切片",
                    "dialogue_theories": ["待填入对话理论范式"],
                    "core_mechanism": "待填入本节推进的核心因果增量",
                    "key_concepts": ["待定核心概念一"],
                    "required_evidence_ids": ["EV-001"],
                    "bridge_from_prev": "全书开篇，直接切入核心经验现场",
                    "bridge_to_next": "引出既有解释框架的系统性失灵",
                    "status": "pending",
                    "actual_cn_chars": 0,
                }
            ],
        }
        if terminology_presets is not None:
            starter_outline["terminology_presets"] = terminology_presets
        outline_path.write_text(
            json.dumps(starter_outline, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )

    gitignore_path = target / ".gitignore"
    if not gitignore_path.exists():
        gitignore_path.write_text(
            "__pycache__/\n*.pyc\n.DS_Store\narchitecture/reviews/*.tmp\n",
            encoding="utf-8",
        )

    if not args.no_git and not (target / ".git").exists():
        subprocess.run(["git", "init"], cwd=target, check=False, stdout=subprocess.DEVNULL)

    summary = {
        "workspace": str(target),
        "title": args.title,
        "press_profile": args.press_profile,
        "target_total_cn_chars": args.target_chars,
        "section_target_cn_chars": args.section_chars,
        "recommended_sections": recommended_sections,
        "installed_files": [
            "GEMINI.md",
            "architecture/00_core_thesis.md",
            "architecture/01_concept_dictionary.json",
            "architecture/02_master_outline.json",
            *installed_evidence,
            *synced_files,
        ],
    }
    if terminology_presets is not None:
        summary["terminology_presets"] = terminology_presets
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
