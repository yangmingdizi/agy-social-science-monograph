#!/usr/bin/env python3
"""Automated Hard-Gate quality verifier for a drafted social science monograph section."""

import argparse
import json
import re
import sys
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

import audit_chinese_prose  # noqa: E402
import md_utils  # noqa: E402
import press_proofread  # noqa: E402
import validate_architecture  # noqa: E402

DEFAULT_FORBIDDEN_PHRASES = list(
    dict.fromkeys(
        audit_chinese_prose.TIER_A_CLICHES + audit_chinese_prose.TIER_A_COLLOQUIAL_BUZZWORDS
    )
)

CJK_RE = md_utils.CJK_RE
LIST_LINE_RE = md_utils.LIST_LINE_RE
SUBHEADING_RE = md_utils.SUBHEADING_H3_H6_RE
UNVERIFIED_RE = re.compile(r"\[(?:待核查|待补充|TODO|TBD|CITATION NEEDED)[^\]]*\]", re.IGNORECASE)


def count_cjk(text: str) -> int:
    return md_utils.count_cjk(text)


def load_json(path: Path) -> dict:
    if not path.exists():
        return {}
    return json.loads(path.read_text(encoding="utf-8"))


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Verify pure CJK character count, anti-AI cliches, prose density, prose score, editorial checks, and concept alignment."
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
        default=None,
        help="Minimum pure CJK characters required (0 disables char hard-gate; defaults to 95%% of outline target_cn_chars, or 4000).",
    )
    parser.add_argument(
        "--max-list-ratio",
        type=float,
        default=0.05,
        help="Maximum allowed ratio of bullet/numbered list + H3-H6 lines to non-empty lines (default: 0.05).",
    )
    parser.add_argument(
        "--min-prose-score",
        type=int,
        default=70,
        help="Minimum Chinese prose de-AI score required (0 disables score hard-gate; default: 70).",
    )
    parser.add_argument(
        "--press-check",
        action="store_true",
        help="Activate strict Mainland publishing-house '三审三校' checks (cn-press profile).",
    )
    parser.add_argument(
        "--allow-unverified",
        action="store_true",
        help="Allow explicit [待核查出处] markers without failing (useful for early exploratory drafts).",
    )
    parser.add_argument(
        "--require-evidence",
        action="store_true",
        help="Fail hard if any cited [EV-...] is absent from evidence/*.md even when evidence/ is empty.",
    )
    parser.add_argument(
        "--mark-done",
        action="store_true",
        help="If verification passes, update section status='done' and actual_cn_chars in 02_master_outline.json.",
    )
    parser.add_argument(
        "--mark-failed",
        action="store_true",
        help="Update section status='review_failed' and actual_cn_chars in 02_master_outline.json (mutually exclusive with --mark-done).",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        help="Emit machine-readable JSON result to stdout.",
    )
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    if args.mark_done and args.mark_failed:
        err = {"pass": False, "errors": ["--mark-done and --mark-failed are mutually exclusive."]}
        print(
            json.dumps(err, ensure_ascii=False) if args.json else f"[ERROR] {err['errors'][0]}",
            file=sys.stdout if args.json else sys.stderr,
        )
        return 1

    md_path = Path(args.markdown_file).resolve()
    workspace = Path(args.workspace).resolve()

    if not md_path.exists():
        err = {"pass": False, "errors": [f"File not found: {md_path}"]}
        print(json.dumps(err, ensure_ascii=False) if args.json else f"[FAIL] {err['errors'][0]}")
        return 1

    text = md_path.read_text(encoding="utf-8")
    structure_masked = md_utils.mask_for_prose_structure(text)
    lexical_masked = md_utils.mask_for_lexical_scan(text)
    non_empty_lines = [
        ln
        for ln in structure_masked.splitlines()
        if ln.strip() and not md_utils.HR_LINE_RE.match(ln)
    ]
    section_id = args.section_id or md_path.stem

    outline_path = workspace / "architecture" / "02_master_outline.json"
    concepts_path = workspace / "architecture" / "01_concept_dictionary.json"

    outline = load_json(outline_path)
    concepts_data = load_json(concepts_path)

    section_meta = None
    for sec in outline.get("sections", []):
        if sec.get("id") == section_id:
            section_meta = sec
            break

    # Determine minimum CJK threshold (0 truly disables the char hard-gate)
    if args.min_chars is not None:
        min_chars = args.min_chars
    elif section_meta and section_meta.get("target_cn_chars"):
        min_chars = int(section_meta["target_cn_chars"] * 0.95)
    else:
        min_chars = 4000

    errors = []
    warnings = []

    # Run empirical Chinese prose audit (handles quote/blockquote masking & workspace configs)
    prose_audit = audit_chinese_prose.audit_text(
        text,
        filename=md_path.name,
        workspace=workspace,
        include_candidates=False,
        max_hits=10,
    )
    tier_a = prose_audit["tier_a_hard_hits"]
    tier_b = prose_audit["tier_b_style_hits"]
    tier_f = prose_audit["tier_f_fingerprints"]
    tier_c = prose_audit["tier_c_distribution"]

    # 1. Pure CJK character count check (excluding YAML frontmatter & code)
    cjk_count = md_utils.count_cjk(structure_masked)
    if min_chars > 0 and cjk_count < min_chars:
        deficit = min_chars - cjk_count
        errors.append(
            f"纯汉字字数不足：当前 {cjk_count} 字，硬门禁最低要求 {min_chars} 字（还差 {deficit} 字）。请深化微观机制推演与案例深描，切勿注水。"
        )

    # 2. Quote/blockquote-masked Tier A forbidden AI cliche & buzzword check
    if tier_a["count"] > 0:
        cliche_hits = [f"L{h['line']}: '{h['phrase']}'" for h in tier_a["hits"][:10]]
        errors.append(
            f"命中 AI 套话/非学术俗语黑名单（共 {tier_a['count']} 处，已豁免引文与 > 引用块）：{', '.join(cliche_hits)}。请删改为空手直入的实体机制推演。"
        )

    # 2b. Prose audit hard-gates (Tier F / B05 / score)
    if tier_f["bold_lead_list_lines"] > 0:
        sample_lines = ", ".join(f"L{it['line']}" for it in tier_f["bold_lead_list_examples"][:5])
        errors.append(
            f"存在粗体引导卡片式列表（{tier_f['bold_lead_list_lines']} 行：{sample_lines}）。请改写为连贯学术论证段落。"
        )

    b05 = tier_b["B05_VAGUE_ATTRIBUTION"]
    if b05["count"] > 0:
        sample_b05 = ", ".join(f"L{ex['line']}: '{ex['match']}'" for ex in b05["examples"][:5])
        errors.append(
            f"命中无源模糊归因 B05_VAGUE_ATTRIBUTION（{b05['count']} 处：{sample_b05}）。请补入具体作者/年份/[EV-...] 证据编号，或删去虚指。"
        )

    if tier_f["straight_quote_cjk_hits"] > 3:
        errors.append(
            f"包裹汉字的半角直引号过多（{tier_f['straight_quote_cjk_hits']} 对，硬门禁上限 3 对）。请运行 audit_chinese_prose.py --fix-quotes 自动修复为全角引号。"
        )
    elif tier_f["straight_quote_cjk_hits"] > 0:
        warnings.append(
            f"检测到 {tier_f['straight_quote_cjk_hits']} 对包裹汉字的半角直引号，建议运行 --fix-quotes 统一为全角引号。"
        )

    if args.min_prose_score > 0 and prose_audit["score"] < args.min_prose_score:
        ss = prose_audit["subscores"]
        errors.append(
            f"中文文气去 AI 分未达标：当前 {prose_audit['score']}/100，最低要求 {args.min_prose_score}（词汇纯净 {ss['lexical_purity']} / 句法自然 {ss['syntactic_naturalness']} / 节奏推进 {ss['rhythm_and_propulsion']} / 学术严谨 {ss['academic_rigor']}）。"
        )

    # 2c. Non-blocking prose warnings (Tier B exceeded excluding B05, em-dash, ultra-long sentences)
    exceeded_tier_b = []
    for rid, info in tier_b.items():
        if info["exceeded"]:
            exceeded_tier_b.append(rid)
            if rid != "B05_VAGUE_ATTRIBUTION":
                warnings.append(
                    f"风格病灶超标 {rid}（{info['label']}）：{info['count']} 处，{info['per_1k_chars']}/千字（阈值 {info['threshold_per_1k']}）。"
                )

    if tier_f["em_dash_warn"]:
        warnings.append(
            f"破折号密度偏高：当前 {tier_f['em_dash_per_1k']}/千字（共 {tier_f['em_dash_count']} 处，建议 ≤ 2.0/千字；若 style_anchor.md 本身高于 2.0/千字则自动豁免）。"
        )

    if tier_c["ultra_long_sentences_gt90"] > 2:
        warnings.append(
            f"超长句（>90 纯汉字）偏多：当前 {tier_c['ultra_long_sentences_gt90']} 句，建议拆分以增强学术呼吸感（遥测提示，不单独触发失败）。"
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

    # Extract substantive prose paragraphs (excluding frontmatter, code, headings, lists, blockquotes, tables, HRs)
    prose_paragraphs = md_utils.extract_prose_paragraphs(text)
    if min_chars >= 1500 and len(prose_paragraphs) < 8:
        warnings.append(f"正文自然段落数偏少（仅 {len(prose_paragraphs)} 段），请检查段落划分与推演层次。")

    # 4. Concept dictionary alignment & quote-masked forbidden synonyms
    concept_map = {c.get("term"): c for c in concepts_data.get("core_concepts", []) if c.get("term")}
    for term, cobj in concept_map.items():
        for bad_syn in cobj.get("forbidden_synonyms", []):
            if bad_syn and not bad_syn.startswith("示例") and bad_syn in lexical_masked:
                errors.append(
                    f"概念漂移违例：正文出现了禁用混同词 '{bad_syn}'，请统一替换为词典标准术语 '{term}'（{cobj.get('id', '')}）。"
                )

    if section_meta:
        missing_concepts = [
            kc
            for kc in section_meta.get("key_concepts", [])
            if kc and not kc.startswith("待定") and kc not in structure_masked
        ]
        if missing_concepts:
            errors.append(
                f"缺失本节大纲指定的锚定概念：{', '.join(missing_concepts)}。请确保与总纲核心概念体系咬合。"
            )

        is_starter_placeholder = (
            "示例占位" in section_meta.get("title", "")
            or section_meta.get("opening_paradox", "").startswith("待填入")
        )
        missing_ev = [
            ev
            for ev in section_meta.get("required_evidence_ids", [])
            if ev and not (ev == "EV-001" and is_starter_placeholder) and ev not in structure_masked
        ]
        if missing_ev:
            warnings.append(
                f"未检测到本节大纲关联的实证编号显式标记（{', '.join(missing_ev)}），请确认是否已实质融入案例并在文末/脚注溯源。"
            )

    # 4b. Cross-check cited [EV-...] IDs against evidence/*.md
    ev_index = validate_architecture.load_evidence_index(workspace)
    has_real_evidence = any(not v.get("is_placeholder") for v in ev_index.values())
    cited_ev_ids = list(dict.fromkeys(validate_architecture.EV_ID_RE.findall(structure_masked)))
    if args.require_evidence or has_real_evidence:
        for ev_id in cited_ev_ids:
            if ev_id not in ev_index:
                errors.append(
                    f"引用了实证库中不存在的证据编号：[{ev_id}]（请先核实写入 evidence/）"
                )

    # 5. Unverified citation markers check
    unverified_hits = UNVERIFIED_RE.findall(structure_masked)
    if unverified_hits and not args.allow_unverified:
        errors.append(
            f"存在 {len(unverified_hits)} 处未核实文献/事实占位符（如 {unverified_hits[0]}）。请检索核实并写入 evidence/ 后替换为真实引文。"
        )
    elif unverified_hits:
        warnings.append(f"存在 {len(unverified_hits)} 处待核查标记，终审前必须清零。")

    # 5b. Publishing-house editorial proofreading ("三审三校")
    press_profile = "cn-press" if (args.press_check or outline.get("press_profile") == "cn-press") else "academic"
    press_res = press_proofread.proofread_text(
        text,
        filename=md_path.name,
        workspace=workspace,
        profile=press_profile,
        section_meta=section_meta,
    )
    p_dims = press_res["dimensions"]
    for item in p_dims["political_safety"]:
        if item["risk"] == "high" and not item["in_quote"]:
            errors.append(
                f"出版合规高风险（{press_profile}）L{item['line']}: '{item['match']}' → 建议 '{item['suggestion']}'（{item['note']}）"
            )
        else:
            warnings.append(
                f"出版合规提示（{item['risk_badge']}/{press_profile}）L{item['line']}: '{item['match']}' → 建议 '{item['suggestion']}'"
            )
    for item in p_dims["terminology_norms"]:
        msg = f"政策术语规范 L{item['line']}: '{item['match']}' → 规范表述 '{item['canonical']}'（{item['note']}）"
        if press_profile == "cn-press":
            errors.append(msg)
        else:
            warnings.append(msg)
    for item in p_dims["ai_monograph_traces"]:
        warnings.append(f"专著级 AI 痕迹（{item['label']}）L{item['line']}: {item['suggestion']}")
    for item in p_dims["logic_and_structure"]:
        warnings.append(f"论证/体例提示（{item['label']}）L{item['line']}: {item['suggestion']}")
    for item in p_dims["orthography_and_punctuation"]:
        warnings.append(f"文字/标点规范（{item['label']}）L{item['line']}: '{item['match']}' — {item['suggestion']}")

    passed = len(errors) == 0

    # Optional atomic state update
    marked_done = False
    marked_failed = False
    if args.mark_failed and section_meta is not None:
        section_meta["status"] = "review_failed"
        section_meta["actual_cn_chars"] = cjk_count
        outline_path.write_text(
            json.dumps(outline, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
        marked_failed = True
    elif passed and args.mark_done and section_meta is not None:
        section_meta["status"] = "done"
        section_meta["actual_cn_chars"] = cjk_count
        outline_path.write_text(
            json.dumps(outline, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
        marked_done = True

    prose_summary = {
        "score": prose_audit["score"],
        "min_prose_score": args.min_prose_score,
        "subscores": prose_audit["subscores"],
        "tier_a_count": tier_a["count"],
        "tier_a_by_phrase": tier_a["by_phrase"],
        "tier_b_exceeded": exceeded_tier_b,
        "tier_b_summary": {
            rid: {
                "count": info["count"],
                "per_1k_chars": info["per_1k_chars"],
                "threshold_per_1k": info["threshold_per_1k"],
                "exceeded": info["exceeded"],
            }
            for rid, info in tier_b.items()
        },
        "tier_f_fingerprints": tier_f,
        "tier_c_distribution": tier_c,
        "x_tier_protected_notes": prose_audit["x_tier_protected_notes"],
    }

    press_summary = {
        "profile": press_profile,
        "assessment": press_res["assessment"],
        "counts": press_res["counts"],
    }

    result = {
        "pass": passed,
        "section_id": section_id,
        "file": str(md_path),
        "cjk_chars": cjk_count,
        "min_required_chars": min_chars,
        "list_and_subheading_ratio": round(list_ratio, 4),
        "max_allowed_ratio": args.max_list_ratio,
        "paragraph_count": len(prose_paragraphs),
        "marked_done": marked_done,
        "marked_failed": marked_failed,
        "errors": errors,
        "warnings": warnings,
        "prose_audit": prose_summary,
        "press_proofreading": press_summary,
    }

    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    else:
        status_tag = "PASS" if passed else "FAIL"
        print(
            f"[{status_tag}] {section_id} | 纯汉字: {cjk_count}/{min_chars} | "
            f"文气分: {prose_audit['score']}/{args.min_prose_score} | "
            f"三审口径: {press_profile} ({press_res['assessment']['political_safety_status']}) | "
            f"列表/小标题率: {list_ratio:.1%} | 段落数: {len(prose_paragraphs)}"
        )
        for e in errors:
            print(f"  [ERROR] {e}")
        for w in warnings:
            print(f"  [WARN]  {w}")

    return 0 if passed else 1


if __name__ == "__main__":
    sys.exit(main())
