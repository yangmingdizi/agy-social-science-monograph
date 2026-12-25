#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Validate Book-as-Code monograph architecture, state schemas, and evidence links.

Pure Python 3.10+ standard library. Can be invoked as a CLI or imported by pipeline scripts.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

import md_utils  # noqa: E402

EV_ID_RE = re.compile(r"\bEV-[A-Za-z0-9_-]+\b")
EV_HEADING_RE = re.compile(
    r"^[ \t]{0,3}(#{2,4})[ \t]+\[?(EV-[A-Za-z0-9_-]+)\]?[ \t:：—-]*(.*)$"
)
EV_BULLET_RE = re.compile(
    r"^[ \t]*[-*+][ \t]+\*\*\[?(EV-[A-Za-z0-9_-]+)\]?\*\*[ \t:：—-]*(.*)$"
)
META_BULLET_RE = re.compile(
    r"^[ \t]*[-*+][ \t]+(?:\*\*|__)?([A-Za-z\u4e00-\u9fff_]+)(?:\*\*|__)?[ \t]*[:：][ \t]*(.+?)[ \t]*$"
)

CONCEPT_ID_RE = re.compile(r"^C[0-9]{2,}$")
SECTION_ID_RE = re.compile(r"^[a-z0-9_]+$")
VALID_ANALYTICAL_LEVELS = {"micro", "meso", "macro", "cross-level"}
VALID_SECTION_STATUSES = {"pending", "drafting", "review_failed", "done"}
VALID_PRESS_PROFILES = {"academic", "cn-press"}

CONCEPT_REQUIRED_FIELDS = (
    "id",
    "term",
    "en_term",
    "definition",
    "analytical_level",
    "boundary_conditions",
    "forbidden_synonyms",
    "first_introduced_in",
)
VOLUME_REQUIRED_FIELDS = ("volume_id", "title", "core_question", "evidence_file")
SECTION_REQUIRED_FIELDS = (
    "order",
    "id",
    "volume_id",
    "chapter_num",
    "chapter_title",
    "section_num",
    "title",
    "target_cn_chars",
    "opening_paradox",
    "dialogue_theories",
    "core_mechanism",
    "key_concepts",
    "required_evidence_ids",
    "bridge_from_prev",
    "bridge_to_next",
    "status",
)

CITATION_KEYS = {"citation", "出处", "文献", "参考文献"}
TYPE_KEYS = {"type", "类型"}
SECTION_KEYS = {"sections", "关联小节"}
_PARA_GAP_RE = re.compile(r"\r?\n[ \t]*\r?\n")
_SENT_SPLIT_RE = re.compile(r"(?<=[。！？!?])\s*|\r?\n+")


def _is_int(value: Any) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def _is_nonempty_str(value: Any) -> bool:
    return isinstance(value, str) and bool(value.strip())


def _is_placeholder_text(text: str) -> bool:
    return "示例占位" in text or "待填入" in text


def _is_placeholder_token(text: str) -> bool:
    return "待定" in text or "示例占位" in text or "待填入" in text


def _split_aligned_lines(text: str) -> list[str]:
    return [line.rstrip("\r") for line in text.split("\n")]


def _parse_block_metadata(
    masked_lines: list[str],
    raw_lines: list[str],
) -> tuple[str, str, list[str]]:
    citation = ""
    ev_type = ""
    sections: list[str] = []
    for m_line, r_line in zip(masked_lines, raw_lines):
        if not META_BULLET_RE.match(m_line):
            continue
        r_match = META_BULLET_RE.match(r_line)
        if not r_match:
            continue
        key = r_match.group(1).strip().lower()
        val = r_match.group(2).strip()
        if key in CITATION_KEYS and not citation:
            citation = val
        elif key in TYPE_KEYS and not ev_type:
            ev_type = val
        elif key in SECTION_KEYS and not sections:
            sections = [
                tok.strip("` ")
                for tok in re.split(r"[,，;；\s]+", val)
                if tok.strip("` ")
            ]
    return citation, ev_type, sections


def _extract_fallback_citation(raw_paragraph: str) -> str:
    for part in _SENT_SPLIT_RE.split(raw_paragraph.strip()):
        cleaned = part.strip()
        if cleaned:
            return cleaned[:160]
    return ""


def _paragraph_bounds(text: str, pos: int) -> tuple[int, int]:
    p_start = 0
    n = len(text)
    for m_gap in _PARA_GAP_RE.finditer(text):
        if pos < m_gap.start():
            return p_start, m_gap.start()
        p_start = m_gap.end()
    return p_start, n


def load_evidence_index(workspace: Path) -> dict[str, dict[str, Any]]:
    """Index structured and inline ``EV-*`` entries across ``<workspace>/evidence/*.md``."""
    evidence_dir = workspace / "evidence"
    if not evidence_dir.exists() or not evidence_dir.is_dir():
        return {}

    files_data: list[tuple[Path, str, str, list[str], list[str]]] = []
    for path in sorted(evidence_dir.glob("*.md")):
        try:
            raw = path.read_text(encoding="utf-8")
        except OSError:
            continue
        masked = md_utils.mask_for_prose_structure(raw)
        files_data.append(
            (path, raw, masked, _split_aligned_lines(raw), _split_aligned_lines(masked))
        )

    index: dict[str, dict[str, Any]] = {}

    # Pass 1: structured heading/bullet evidence blocks
    for path, _raw, _masked, raw_lines, masked_lines in files_data:
        rel_file = str(path.relative_to(workspace))
        total = len(masked_lines)
        i = 0
        while i < total:
            m_line = masked_lines[i]
            m_head = EV_HEADING_RE.match(m_line)
            m_bul = EV_BULLET_RE.match(m_line) if not m_head else None
            if not m_head and not m_bul:
                i += 1
                continue

            if m_head:
                start_level = len(m_head.group(1))
                ev_id = m_head.group(2)
                title = m_head.group(3).strip()
                j = i + 1
                while j < total:
                    next_m = masked_lines[j]
                    if EV_HEADING_RE.match(next_m) or EV_BULLET_RE.match(next_m):
                        break
                    h_next = md_utils.HEADING_PARSE_RE.match(next_m)
                    if h_next and len(h_next.group(1)) <= start_level:
                        break
                    j += 1
            else:
                assert m_bul is not None
                ev_id = m_bul.group(1)
                title = m_bul.group(2).strip()
                j = i + 1
                while j < total:
                    next_m = masked_lines[j]
                    if (
                        EV_HEADING_RE.match(next_m)
                        or EV_BULLET_RE.match(next_m)
                        or md_utils.HEADING_PARSE_RE.match(next_m)
                    ):
                        break
                    j += 1

            if ev_id not in index:
                raw_block = "\n".join(raw_lines[i:j]).strip()
                citation, ev_type, sections = _parse_block_metadata(
                    masked_lines[i + 1 : j],
                    raw_lines[i + 1 : j],
                )
                index[ev_id] = {
                    "id": ev_id,
                    "file": rel_file,
                    "line": i + 1,
                    "title": title,
                    "citation": citation,
                    "type": ev_type,
                    "sections": sections,
                    "detail_cjk_chars": md_utils.count_cjk(raw_block),
                    "is_placeholder": _is_placeholder_text(raw_block),
                    "raw_block": raw_block,
                }
            i = j

    # Pass 2: inline fallback for any EV-* ID not yet indexed
    for path, raw, masked, _raw_lines, _masked_lines in files_data:
        rel_file = str(path.relative_to(workspace))
        for match in EV_ID_RE.finditer(masked):
            ev_id = match.group(0)
            if ev_id in index:
                continue
            p_start, p_end = _paragraph_bounds(masked, match.start())
            raw_para = raw[p_start:p_end].strip()
            index[ev_id] = {
                "id": ev_id,
                "file": rel_file,
                "line": masked.count("\n", 0, match.start()) + 1,
                "title": "",
                "citation": _extract_fallback_citation(raw_para),
                "type": "",
                "sections": [],
                "detail_cjk_chars": md_utils.count_cjk(raw_para),
                "is_placeholder": _is_placeholder_text(raw_para),
                "raw_block": raw_para,
            }

    return index


def _load_json_dict(path: Path, label: str, errors: list[str]) -> dict[str, Any] | None:
    if not path.exists():
        errors.append(f"缺失必需文件：{label} ({path})")
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        errors.append(f"{label} JSON 解析失败：{exc}")
        return None
    if not isinstance(data, dict):
        errors.append(f"{label} 顶层必须为 JSON 对象。")
        return None
    return data


def validate_workspace(
    workspace: Path,
    phase: str = "all",
    require_evidence: bool = False,
    allow_placeholders: bool = False,
) -> dict[str, Any]:
    """Validate monograph architecture files, cross-references, and evidence coverage."""
    ws = Path(workspace).resolve()
    errors: list[str] = []
    warnings: list[str] = []

    def _placeholder(msg: str) -> None:
        if allow_placeholders:
            warnings.append(msg)
        else:
            errors.append(msg)

    # 1. Core thesis
    thesis_path = ws / "architecture" / "00_core_thesis.md"
    if not thesis_path.exists():
        errors.append("缺失必需文件：architecture/00_core_thesis.md")
    else:
        try:
            thesis_text = thesis_path.read_text(encoding="utf-8")
        except OSError as exc:
            errors.append(f"无法读取 architecture/00_core_thesis.md：{exc}")
        else:
            if phase in ("1", "2", "3", "all") and "[在此填入" in thesis_text:
                _placeholder("architecture/00_core_thesis.md 仍包含未替换占位符（[在此填入...）。")

    # 2. Concept dictionary
    concepts_data = _load_json_dict(
        ws / "architecture" / "01_concept_dictionary.json",
        "architecture/01_concept_dictionary.json",
        errors,
    )
    concept_terms: set[str] = set()
    concept_first_refs: list[tuple[str, str]] = []
    concepts_count = 0

    if concepts_data is not None:
        if not _is_nonempty_str(concepts_data.get("book_title")):
            errors.append("01_concept_dictionary.json: book_title 必须为非空字符串。")
        core_concepts = concepts_data.get("core_concepts")
        if not isinstance(core_concepts, list) or not core_concepts:
            errors.append("01_concept_dictionary.json: core_concepts 必须为非空数组。")
        else:
            concepts_count = len(core_concepts)
            seen_cids: set[str] = set()
            seen_terms: set[str] = set()
            for idx, item in enumerate(core_concepts):
                prefix = f"01_concept_dictionary.json core_concepts[{idx}]"
                if not isinstance(item, dict):
                    errors.append(f"{prefix}: 条目必须为对象。")
                    continue
                missing = [f for f in CONCEPT_REQUIRED_FIELDS if f not in item]
                if missing:
                    errors.append(f"{prefix}: 缺少必需字段 {missing}。")
                    continue

                cid = item["id"]
                term = item["term"]
                en_term = item["en_term"]
                definition = item["definition"]
                level = item["analytical_level"]
                boundary = item["boundary_conditions"]
                forbidden = item["forbidden_synonyms"]
                first_in = item["first_introduced_in"]

                if not isinstance(cid, str) or not CONCEPT_ID_RE.match(cid):
                    errors.append(f"{prefix}: id '{cid}' 不符合 ^C[0-9]{{2,}}$ 格式。")
                elif cid in seen_cids:
                    errors.append(f"{prefix}: 重复的 concept id '{cid}'。")
                else:
                    seen_cids.add(cid)

                if not _is_nonempty_str(term):
                    errors.append(f"{prefix}: term 必须为非空字符串。")
                elif term in seen_terms:
                    errors.append(f"{prefix}: 重复的核心概念 term '{term}'。")
                else:
                    seen_terms.add(term)
                    concept_terms.add(term)

                for str_field, val in (
                    ("en_term", en_term),
                    ("definition", definition),
                    ("boundary_conditions", boundary),
                    ("first_introduced_in", first_in),
                ):
                    if not _is_nonempty_str(val):
                        errors.append(f"{prefix}: {str_field} 必须为非空字符串。")

                if level not in VALID_ANALYTICAL_LEVELS:
                    errors.append(
                        f"{prefix}: analytical_level '{level}' 非法，应为 {sorted(VALID_ANALYTICAL_LEVELS)}。"
                    )

                if not isinstance(forbidden, list) or not all(
                    isinstance(x, str) for x in forbidden
                ):
                    errors.append(f"{prefix}: forbidden_synonyms 必须为字符串数组。")
                elif isinstance(term, str) and term in forbidden:
                    errors.append(
                        f"{prefix}: term '{term}' 不可出现在自身的 forbidden_synonyms 中。"
                    )

                if isinstance(first_in, str) and first_in.strip():
                    concept_first_refs.append((str(cid), first_in.strip()))

                for p_field in ("term", "definition", "boundary_conditions", "first_introduced_in"):
                    val = item.get(p_field)
                    if isinstance(val, str) and "待定" in val:
                        _placeholder(f"{prefix}: 字段 {p_field} 仍含占位词“待定”。")

    # 3. Master outline
    outline_data = _load_json_dict(
        ws / "architecture" / "02_master_outline.json",
        "architecture/02_master_outline.json",
        errors,
    )
    volume_ids: set[str] = set()
    volumes_list: list[dict[str, Any]] = []
    sections_list: list[dict[str, Any]] = []
    section_ids: set[str] = set()
    sections_done = 0

    if outline_data is not None:
        if not _is_nonempty_str(outline_data.get("book_title")):
            errors.append("02_master_outline.json: book_title 必须为非空字符串。")
        if not _is_nonempty_str(outline_data.get("subtitle")):
            errors.append("02_master_outline.json: subtitle 必须为非空字符串。")
        target_total = outline_data.get("target_total_cn_chars")
        if not _is_int(target_total) or target_total < 30000:
            errors.append("02_master_outline.json: target_total_cn_chars 必须为 >= 30000 的整数。")

        if "press_profile" in outline_data and outline_data["press_profile"] is not None:
            pf = outline_data["press_profile"]
            if pf not in VALID_PRESS_PROFILES:
                errors.append(
                    f"02_master_outline.json: press_profile '{pf}' 非法，应为 {sorted(VALID_PRESS_PROFILES)}。"
                )

        if (
            "terminology_presets" in outline_data
            and outline_data["terminology_presets"] is not None
        ):
            presets = outline_data["terminology_presets"]
            if not isinstance(presets, list) or not all(
                isinstance(x, str) for x in presets
            ):
                errors.append("02_master_outline.json: terminology_presets 必须为字符串数组。")

        raw_volumes = outline_data.get("volumes")
        if not isinstance(raw_volumes, list) or not raw_volumes:
            errors.append("02_master_outline.json: volumes 必须为非空数组。")
        else:
            for idx, vol in enumerate(raw_volumes):
                prefix = f"02_master_outline.json volumes[{idx}]"
                if not isinstance(vol, dict):
                    errors.append(f"{prefix}: 条目必须为对象。")
                    continue
                missing = [f for f in VOLUME_REQUIRED_FIELDS if f not in vol]
                if missing:
                    errors.append(f"{prefix}: 缺少必需字段 {missing}。")
                    continue
                for f in VOLUME_REQUIRED_FIELDS:
                    if not _is_nonempty_str(vol[f]):
                        errors.append(f"{prefix}: {f} 必须为非空字符串。")
                vid = vol["volume_id"]
                if isinstance(vid, str) and vid.strip():
                    if vid in volume_ids:
                        errors.append(f"{prefix}: 重复的 volume_id '{vid}'。")
                    else:
                        volume_ids.add(vid)
                        volumes_list.append(vol)

        raw_sections = outline_data.get("sections")
        if not isinstance(raw_sections, list):
            errors.append("02_master_outline.json: sections 必须为数组。")
        else:
            if len(raw_sections) == 0:
                errors.append("02_master_outline.json: sections 不可为空。")
            elif len(raw_sections) < 5:
                warnings.append(
                    f"02_master_outline.json: sections 仅有 {len(raw_sections)} 节（Schema 建议不少于 5 节）。"
                )
            seen_orders: set[int] = set()
            for idx, sec in enumerate(raw_sections):
                prefix = f"02_master_outline.json sections[{idx}]"
                if not isinstance(sec, dict):
                    errors.append(f"{prefix}: 条目必须为对象。")
                    continue
                missing = [f for f in SECTION_REQUIRED_FIELDS if f not in sec]
                if missing:
                    errors.append(f"{prefix}: 缺少必需字段 {missing}。")
                    continue

                sections_list.append(sec)
                order = sec["order"]
                sid = sec["id"]
                vid = sec["volume_id"]
                status = sec["status"]
                target_chars = sec["target_cn_chars"]

                if not _is_int(order) or order < 1:
                    errors.append(f"{prefix}: order '{order}' 必须为 >= 1 的整数。")
                elif order in seen_orders:
                    errors.append(f"{prefix}: 重复的 section order {order}。")
                else:
                    seen_orders.add(order)

                if not isinstance(sid, str) or not SECTION_ID_RE.match(sid):
                    errors.append(f"{prefix}: id '{sid}' 不符合 ^[a-z0-9_]+$ 格式。")
                elif sid in section_ids:
                    errors.append(f"{prefix}: 重复的 section id '{sid}'。")
                else:
                    section_ids.add(sid)

                if vid not in volume_ids:
                    errors.append(f"{prefix}: volume_id '{vid}' 未在 volumes 中定义。")

                if not _is_int(sec["chapter_num"]) or sec["chapter_num"] < 0:
                    errors.append(f"{prefix}: chapter_num 必须为 >= 0 的整数。")
                if not _is_int(sec["section_num"]) or sec["section_num"] < 1:
                    errors.append(f"{prefix}: section_num 必须为 >= 1 的整数。")
                if not _is_int(target_chars) or target_chars < 2500:
                    errors.append(
                        f"{prefix}: target_cn_chars '{target_chars}' 必须为 >= 2500 的整数。"
                    )

                if status not in VALID_SECTION_STATUSES:
                    errors.append(
                        f"{prefix}: status '{status}' 非法，应为 {sorted(VALID_SECTION_STATUSES)}。"
                    )
                elif status == "done":
                    sections_done += 1
                    if isinstance(sid, str) and SECTION_ID_RE.match(sid):
                        ms_path = ws / "manuscript" / f"{sid}.md"
                        if not ms_path.exists():
                            errors.append(
                                f"{prefix}: status 为 done 但缺失稿件文件 manuscript/{sid}.md。"
                            )
                        sum_path = ws / "architecture" / "summaries" / f"{sid}_summary.md"
                        if not sum_path.exists():
                            warnings.append(
                                f"{prefix}: status 为 done 但缺失摘要文件 architecture/summaries/{sid}_summary.md。"
                            )

                for list_field in ("dialogue_theories", "key_concepts", "required_evidence_ids"):
                    vals = sec[list_field]
                    if not isinstance(vals, list) or not all(
                        isinstance(x, str) for x in vals
                    ):
                        errors.append(f"{prefix}: {list_field} 必须为字符串数组。")

    # 4. Cross-file integrity (when both JSON files loaded)
    if concepts_data is not None and outline_data is not None:
        for cid, first_in in concept_first_refs:
            if not _is_placeholder_token(first_in) and first_in not in section_ids:
                errors.append(
                    f"交叉引用错误：概念 {cid} 的 first_introduced_in '{first_in}' 未在 sections 中定义。"
                )

        for idx, sec in enumerate(sections_list):
            sid = sec.get("id", f"sections[{idx}]")
            kcs = sec.get("key_concepts")
            if isinstance(kcs, list):
                for kc in kcs:
                    if isinstance(kc, str) and not _is_placeholder_token(kc):
                        if kc not in concept_terms:
                            errors.append(
                                f"交叉引用错误：小节 {sid} 的 key_concepts 含未登记概念 '{kc}'。"
                            )

            for field_name, val in sec.items():
                if isinstance(val, str) and _is_placeholder_text(val):
                    _placeholder(f"02_master_outline.json 小节 {sid} 字段 {field_name} 仍含占位标记。")
                elif isinstance(val, list):
                    for item in val:
                        if isinstance(item, str) and _is_placeholder_text(item):
                            _placeholder(
                                f"02_master_outline.json 小节 {sid} 字段 {field_name} 仍含占位标记。"
                            )
                            break

    # 5. Evidence index & manuscript checks
    manuscript_dir = ws / "manuscript"
    manuscript_files = (
        sorted(manuscript_dir.glob("*.md"))
        if manuscript_dir.exists() and manuscript_dir.is_dir()
        else []
    )
    evidence_index: dict[str, dict[str, Any]] = {}
    real_evidence_entries = 0

    if phase in ("3", "all"):
        evidence_index = load_evidence_index(ws)
        real_evidence_entries = sum(
            1 for entry in evidence_index.values() if not entry["is_placeholder"]
        )
        has_real_evidence = real_evidence_entries > 0

        if require_evidence and not evidence_index:
            errors.append("Phase 3 检查失败：要求提供证据库，但 evidence/*.md 中未索引到任何 EV-* 条目。")
        elif require_evidence and not has_real_evidence:
            _placeholder(
                "Phase 3 检查警告：evidence/*.md 仅含占位证据条目，尚未填入真实可核查证据。"
            )

        if require_evidence or has_real_evidence:
            for vol in volumes_list:
                ev_file = vol["evidence_file"]
                if not (ws / ev_file).exists():
                    errors.append(
                        f"证据文件缺失：volume '{vol['volume_id']}' 引用的 {ev_file} 不存在。"
                    )

            for sec in sections_list:
                sid = sec.get("id", "<unknown>")
                req_ids = sec.get("required_evidence_ids")
                if not isinstance(req_ids, list):
                    continue
                for eid in req_ids:
                    if not isinstance(eid, str) or _is_placeholder_token(eid):
                        continue
                    if eid not in evidence_index:
                        errors.append(
                            f"证据缺失：小节 {sid} 要求的 {eid} 未在 evidence/*.md 中定义。"
                        )
                    elif evidence_index[eid]["detail_cjk_chars"] < 80:
                        warnings.append(
                            f"证据详度偏低：小节 {sid} 要求的 {eid} 仅含 {evidence_index[eid]['detail_cjk_chars']} 字中文描述（建议 >=80 字，完整实证建议 >=150 字）。"
                        )

            for ms_path in manuscript_files:
                try:
                    raw_ms = ms_path.read_text(encoding="utf-8")
                except OSError as exc:
                    warnings.append(f"无法读取稿件 {ms_path.relative_to(ws)}：{exc}")
                    continue
                masked_ms = md_utils.mask_for_prose_structure(raw_ms)
                reported_missing: set[str] = set()
                for match in EV_ID_RE.finditer(masked_ms):
                    eid = match.group(0)
                    if eid not in evidence_index and eid not in reported_missing:
                        reported_missing.add(eid)
                        lineno = masked_ms.count("\n", 0, match.start()) + 1
                        errors.append(
                            f"稿件悬空引用：{ms_path.relative_to(ws)}:{lineno} 引用了未登记的 {eid}。"
                        )

    return {
        "pass": len(errors) == 0,
        "phase": phase,
        "workspace": str(ws),
        "errors": errors,
        "warnings": warnings,
        "stats": {
            "concepts": concepts_count,
            "volumes": len(volumes_list),
            "sections": len(sections_list),
            "sections_done": sections_done,
            "evidence_entries": len(evidence_index),
            "real_evidence_entries": real_evidence_entries,
            "manuscript_files": len(manuscript_files),
        },
    }


def _format_human_report(result: dict[str, Any]) -> str:
    status_label = "PASS" if result["pass"] else "FAIL"
    stats = result["stats"]
    lines = [
        f"[{status_label}] Architecture Validation (phase={result['phase']})",
        f"Workspace: {result['workspace']}",
        (
            f"Stats: concepts={stats['concepts']}, volumes={stats['volumes']}, "
            f"sections={stats['sections']} (done={stats['sections_done']}), "
            f"evidence={stats['evidence_entries']} (real={stats['real_evidence_entries']}), "
            f"manuscripts={stats['manuscript_files']}"
        ),
    ]
    if result["errors"]:
        lines.append(f"Errors ({len(result['errors'])}):")
        for err in result["errors"]:
            lines.append(f"  - {err}")
    if result["warnings"]:
        lines.append(f"Warnings ({len(result['warnings'])}):")
        for warn in result["warnings"]:
            lines.append(f"  - {warn}")
    return "\n".join(lines)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Validate Book-as-Code monograph architecture, schemas, and evidence index."
    )
    parser.add_argument(
        "--workspace",
        default=".",
        help="Path to the monograph workspace root (default: current directory).",
    )
    parser.add_argument(
        "--phase",
        choices=["1", "2", "3", "all"],
        default="all",
        help="Validation phase gate to enforce (default: all).",
    )
    parser.add_argument(
        "--require-evidence",
        action="store_true",
        help="Fail if evidence/*.md lacks indexed evidence entries.",
    )
    parser.add_argument(
        "--allow-placeholders",
        action="store_true",
        help="Downgrade remaining template placeholder markers from errors to warnings.",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        help="Output the validation report as JSON.",
    )
    parser.add_argument(
        "--out",
        default="",
        help="Optional output path to save the JSON report.",
    )
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    result = validate_workspace(
        Path(args.workspace),
        phase=args.phase,
        require_evidence=args.require_evidence,
        allow_placeholders=args.allow_placeholders,
    )
    payload = json.dumps(result, ensure_ascii=False, indent=2) + "\n"
    if args.out:
        out_path = Path(args.out)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(payload, encoding="utf-8")

    if args.json:
        sys.stdout.write(payload)
    else:
        print(_format_human_report(result))

    return 0 if result["pass"] else 1


if __name__ == "__main__":
    sys.exit(main())
