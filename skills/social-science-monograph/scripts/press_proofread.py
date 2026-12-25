#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Publishing-house editorial proofreading ("三审三校") and duplicate detector.

Integrates editorial workflows from changan-proofreading for Chinese social science
and policy research monographs:
1. Political safety & publishing compliance (dual-profile: academic vs cn-press)
2. Monograph-specific AI traces (definition flood, fence-sitting, transition clusters)
3. Party/government & policy terminology norms (+ optional custom_terminology.json)
4. Argumentation structure, policy-recommendation feasibility & epilogue check
5. Orthography, statistical numerals, book-title guillemets, and punctuation norms
6. Cross-chapter duplicate content detection (paragraphs, statistical claims, [EV-...] cases)

Pure Python 3 standard library. Can be invoked as a CLI or imported by verify_section.py.
"""

import argparse
import difflib
import json
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

SCRIPT_DIR = Path(__file__).resolve().parent
SKILL_ROOT = SCRIPT_DIR.parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

import audit_chinese_prose as acp  # noqa: E402
import md_utils  # noqa: E402

CJK_RE = md_utils.CJK_RE
HEADING_RE = md_utils.HEADING_PARSE_RE
SUBHEADING_H3_H6_RE = md_utils.SUBHEADING_H3_H6_RE
EV_ID_RE = re.compile(r"EV-[A-Za-z0-9_-]+")

# ---------------------------------------------------------------------------
# Dimension 1: Political safety & publishing compliance
# ---------------------------------------------------------------------------
# Tuple: (pattern, risk_level, academic_active, suggestion, note)
POLITICAL_RULES: list[tuple[str, str, bool, str, str]] = [
    # Unambiguous high-risk proper-noun / sovereignty errors (active in both profiles)
    (r"习总(?![裁理结])", "high", True, "习近平总书记 / 总书记", "领导人称谓不规范，禁止使用非正式简称“习总”。"),
    (r"习思想", "high", True, "习近平新时代中国特色社会主义思想", "核心政治理论严禁简写为“习思想”。"),
    (
        r"习近平(?!新时代中国特色社会主义)思想",
        "high",
        True,
        "习近平新时代中国特色社会主义思想",
        "须使用完整官方表述，不可截断简写。",
    ),
    (r"台湾国", "high", True, "中国台湾地区 / 台湾省", "严重违背一个中国原则，必须修改。"),
    (r"台湾政府", "high", True, "台湾当局 / 中国台湾地区有关部门", "正式出版物中须使用“台湾当局”等规范表述。"),
    # High-risk strictly under Mainland press profile (cn-press)
    (r"一党专政", "high", False, "中国特色社会主义制度 / 中国共产党领导的多党合作和政治协商制度", "中国语境正式出版物禁用定性词。"),
    (r"中国崩溃论", "high", False, "删改或置于批判性文献辨析框架内", "严禁以肯定口径使用“中国崩溃论”叙事。"),
    # Medium-risk under cn-press (may be legitimate analytical terms in international academic mode)
    (r"普世价值", "medium", False, "全人类共同价值 / 人类共同价值观（批判性讨论时须加引号）", "建议区分并规范表述，避免直接以西方话语作标尺。"),
    (r"宪政", "medium", False, "法治 / 依宪治国（若属历史/比较法概念须加引号界定）", "中国语境政策专著建议规范为法治表述。"),
    (r"威权体制", "medium", False, "依官方制度表述改写，或核查比较政治语境边界", "中国语境正式出版物慎用，易引发政治审读风险。"),
    (r"个人崇拜", "medium", False, "审慎核查历史语境与指涉对象", "易引发政治审读歧义，建议结合官方定性核实。"),
    (r"上访", "medium", False, "信访 / 依法信访", "正式政策专著建议统一使用“信访”。"),
    (r"维权", "medium", False, "依法维护合法权益", "正式政策文本建议使用完整规范表述。"),
    (r"维稳", "medium", False, "社会稳定 / 社会治理", "正式政策专著建议规范为“社会治理”或“维护社会稳定”。"),
    (r"经济下行|经济萧条|失业率高企", "medium", False, "经济承压 / 经济结构调整 / 就业结构优化", "宏观经济表述建议核查官方统计口径与审慎措辞。"),
    (r"房地产危机", "medium", False, "房地产市场深度调整", "建议采用当前政策主流表述。"),
    (r"老龄化危机", "medium", False, "老龄化挑战 / 积极应对人口老龄化", "建议采用中性建设性政策表述。"),
    (
        r"(?<!人类)(?<!学术)(?<!知识)(?<!科学)(?<!民族)(?<!区域)(?<!命运)(?<!利益)(?<!道德)(?<!语言)(?<!实践)命运共同体",
        "medium",
        False,
        "人类命运共同体",
        "核心外交与政治概念首次及正式引用时须加“人类”二字。",
    ),
    # Low-risk style preference under cn-press
    (r"雾霾", "low", False, "大气污染 / 重污染天气", "正式政策与生态文明报告建议使用“大气污染”。"),
]

COMPILED_POLITICAL_RULES: list[tuple[re.Pattern[str], str, bool, str, str]] = [
    (re.compile(pat), risk, acad_active, suggestion, note)
    for pat, risk, acad_active, suggestion, note in POLITICAL_RULES
]

# ---------------------------------------------------------------------------
# Dimension 2: Monograph-specific AI traces (changan ai-trace-removal.md)
# ---------------------------------------------------------------------------
DEF_PATTERN_RE = re.compile(
    r"(?P<term>[\u4e00-\u9fffA-Za-z0-9“”\"‘’]{2,18})(?:是指|指的是|是[^，。；\n]{2,22}(?:的总称|的统称))"
    r"|所谓(?P<term2>[\u4e00-\u9fffA-Za-z0-9“”\"‘’]{2,16})[，,]?是指"
)

FENCE_SITTING_RE = re.compile(
    r"各有其合理性|应综合考量各方因素|需(?:要)?辩证看待|既要看到[^。！？\n]{2,35}又要看到|各有千秋"
)
SOFT_HEDGE_RE = re.compile(r"在一定程度上|从某种意义上说|某种程度上")

TRANSITION_CLICHE_TERMS = ["由此可见", "不难发现", "总体而言", "在此基础上", "从某种意义上说"]
VAGUE_POLICY_VERBS_RE = re.compile(r"助力|打造")

# ---------------------------------------------------------------------------
# Dimension 3: Policy & party-government terminology norms (modular presets)
# ---------------------------------------------------------------------------
# Single source of truth lives in resources/terminology_presets/*.json
DEFAULT_PRESETS: list[str] = ["general_cn_policy", "eco_energy_regional"]
TERMINOLOGY_RULES: list[tuple[str, str, str]] = []
ACRONYM_EXPANSIONS: list[tuple[str, str, str]] = []

# ---------------------------------------------------------------------------
# Dimension 4: Logic, structure, policy recommendations & epilogue
# ---------------------------------------------------------------------------
DATA_TOKEN_RE = re.compile(r"\d+(?:\.\d+)?%|\d{2,}(?:\.\d+)?(?:亿元|万元|万人|亿|万|个百分点|亩|吨|倍)")
JUMP_CONCLUSION_RE = re.compile(r"由此可见|因此可以说|这充分说明|这足以证明")
CAUSAL_MECHANISM_CUE_RE = re.compile(r"因为|由于|机制|激励|约束|导致|迫使|通过|借助|进而|促使|博弈|成本")

POLICY_HEADING_CUE_RE = re.compile(r"政策建议|对策建议|改革建议|治理对策|制度建议|路径选择|推进路径")
POLICY_SLOGAN_RE = re.compile(r"加强顶层设计|健全法律法规|深化体制改革|加大宣传力度|完善体制机制")
NON_AGENCY_WORDS_RE = re.compile(
    r"全局|局部|内部|外部|全部|部分|大局|布局|格局|结局|破局|困局|变局|时局|残局|开局|终局|"
    r"干部|头部|底部|中部|东部|西部|南部|北部|深部|"
    r"有关部门|相关部门|各部门|本部门|多部门|跨部门|两部门|三部门|部委|部门|"
    r"部署|部位|部落|部队|办法|办理|举办|创办|开办|承办|督办|置办|采办|经办|查办|"
    r"包办|协办|操办|申办|停办|试办|局面|局势|局限|委托|委派|委任|原委|委屈|委婉|委曲|委靡"
)
POLICY_CONCRETE_CUE_RE = re.compile(
    r"由[^\s，。；]{1,12}(?:负责|牵头|统筹|执行)|"
    r"国务院|财政|地方政府|县政府|市政府|省政府|法院|人大|企业|协会|街道|乡镇|村委会|"
    r"20\d{2}年|年前|年内|月底|季度|分阶段|试点|预算|专项债|考核|问责|补贴|税率|立法|修订"
)
POLICY_AGENCY_RE = re.compile(
    r"(?:(?:发展改革|生态环境|自然资源|民政|教育|卫健|卫生健康|住建|住房城乡建设|交通|交通运输|"
    r"农业农村|水利|应急|应急管理|市场监管|工信|工业和信息化|科技|公安|司法|文旅|商务|审计|统计|"
    r"税务|人社|医保|能源|林业|林草|发改|财政|组织|宣传|纪检|网信|数据|气象|海事|铁路|民航|邮政|药监|"
    r"中央|地方|省|市|县|区)(?:部|委|厅|局|办|署)"
    r"|(?<![有相各本多跨两三])[\u4e00-\u9fff]{2,6}(?:部|委|厅|局|办|署))"
)


def _has_concrete_policy_cue(sentence: str) -> bool:
    """Return True if a policy-recommendation sentence specifies a concrete actor, agency, timeframe, or tool."""
    if POLICY_CONCRETE_CUE_RE.search(sentence):
        return True
    stripped = NON_AGENCY_WORDS_RE.sub(" ", sentence)
    return bool(POLICY_AGENCY_RE.search(stripped))

EPILOGUE_HEADING_CUE_RE = re.compile(r"结语|结论与展望|研究结论|尾声")
LIMITATION_CUE_RE = re.compile(r"局限|边界|不足|有待|未来研究|后续研究|未能覆盖|尚需")

# ---------------------------------------------------------------------------
# Dimension 5: Orthography, numerals & punctuation
# ---------------------------------------------------------------------------
ENUM_CONJ_RE = re.compile(r"、\s*(?:和|与|以及|及)(?=[\u4e00-\u9fff“‘])")
STAT_PERCENT_CN_RE = re.compile(
    r"百分之(?:\d+(?:\.\d+)?|[一二三四五六七八九十百]+(?:点[一二三四五六七八九零]+)?)"
)
BARE_LAW_PLAN_RE = re.compile(
    r"(?<!《)(?:中华人民共和国[\u4e00-\u9fff]{2,20}(?:法|条例)|国民经济和社会发展第[一二三四五六七八九十]+个五年规划(?:纲要)?)"
)

# Duplicate detection helpers
DUP_PCT_RE = re.compile(r"\d+\.\d+%")
DUP_UNIT_RE = re.compile(r"\d+(?:\.\d+)?(?:亿元|万人|万亩|万吨|个百分点)")


def _line_of(text: str, pos: int) -> int:
    return text.count("\n", 0, pos) + 1


def _snippet(text: str, start: int, end: int, pad: int = 18) -> str:
    lo = max(0, start - pad)
    hi = min(len(text), end + pad)
    return text[lo:hi].replace("\n", " ").strip()


def _load_json(path: Path) -> Any:
    if not path.exists():
        return {}
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}


def _resolve_active_presets(
    workspace: Path | None,
    explicit_presets: list[str] | None = None,
) -> list[str]:
    if explicit_presets is not None:
        raw: Any = explicit_presets
    elif workspace:
        outline = _load_json(workspace / "architecture" / "02_master_outline.json")
        if isinstance(outline, dict) and "terminology_presets" in outline and outline["terminology_presets"] is not None:
            op = outline["terminology_presets"]
            if isinstance(op, list):
                raw = op
            elif isinstance(op, str):
                raw = [] if op.strip().lower() in ("", "none") else [p.strip() for p in op.split(",") if p.strip()]
            else:
                raw = DEFAULT_PRESETS
        else:
            raw = DEFAULT_PRESETS
    else:
        raw = DEFAULT_PRESETS

    seen: set[str] = set()
    active: list[str] = []
    for item in raw:
        name = str(item).strip()
        if not name or name.lower() == "none" or name in seen:
            continue
        seen.add(name)
        active.append(name)
    return active


def _resolve_preset_path(name: str, workspace: Path | None) -> Path | None:
    if "/" in name or "\\" in name or ".." in name:
        return None
    filename = name if name.endswith(".json") else f"{name}.json"
    if workspace:
        ws_path = workspace / "architecture" / "terminology_presets" / filename
        if ws_path.is_file():
            return ws_path
    builtin_path = SKILL_ROOT / "resources" / "terminology_presets" / filename
    if builtin_path.is_file():
        return builtin_path
    return None


def _load_terminology_bundle(
    workspace: Path | None,
    explicit_presets: list[str] | None = None,
) -> tuple[list[str], list[tuple[re.Pattern[str], str, str, bool]], list[tuple[str, str, str]]]:
    """Load and compile terminology rules and acronym expansions from presets and custom_terminology.json."""
    active_presets = _resolve_active_presets(workspace, explicit_presets)
    raw_rules: list[tuple[str, str, str, str, bool]] = []
    raw_acronyms: list[tuple[str, str, str]] = []

    def _append_rule(item: dict[str, Any], default_note: str) -> None:
        bad = str(item.get("pattern") or item.get("wrong") or "").strip()
        good = str(item.get("canonical") or item.get("suggestion") or "").strip()
        note = str(item.get("note") or default_note).strip()
        if not (bad and good):
            return
        is_regex = bool(item.get("is_regex", False))
        scan_keep_quotes = bool(item.get("scan_keep_quotes", False))
        pat = bad if is_regex else re.escape(bad)
        raw_rules.append((bad, pat, good, note, scan_keep_quotes))

    def _append_acronym(item: dict[str, Any]) -> None:
        abbr = str(item.get("abbr") or "").strip()
        full_zh = str(item.get("full_zh") or "").strip()
        canonical = str(item.get("canonical") or "").strip()
        if abbr and full_zh and canonical:
            raw_acronyms.append((abbr, full_zh, canonical))

    # 1. Load active presets (workspace override takes precedence over built-in resources)
    for preset_name in active_presets:
        p_path = _resolve_preset_path(preset_name, workspace)
        if not p_path:
            print(f"[WARN] 未找到术语预设文件：{preset_name}.json", file=sys.stderr)
            continue
        pdata = _load_json(p_path)
        if not isinstance(pdata, dict):
            continue
        for item in pdata.get("rules", []):
            if isinstance(item, dict):
                _append_rule(item, f"术语预设（{preset_name}）。")
        for item in pdata.get("acronym_expansions", []):
            if isinstance(item, dict):
                _append_acronym(item)

    # 2. Append workspace custom_terminology.json rules, acronym_expansions, and disabled_patterns
    disabled_patterns: set[str] = set()
    if workspace:
        custom_path = workspace / "architecture" / "custom_terminology.json"
        cdata = _load_json(custom_path)
        if isinstance(cdata, dict):
            raw_disabled = cdata.get("disabled_patterns", [])
            if isinstance(raw_disabled, list):
                disabled_patterns = {str(x).strip() for x in raw_disabled if str(x).strip()}
            if "rules" in cdata:
                entries = cdata["rules"]
                if isinstance(entries, list):
                    for item in entries:
                        if isinstance(item, dict):
                            _append_rule(item, "项目自定义术语规范。")
                elif isinstance(entries, dict):
                    for bad, good in entries.items():
                        if bad and isinstance(good, str):
                            raw_rules.append((str(bad), re.escape(str(bad)), good, "项目自定义术语规范。", False))
            else:
                for bad, good in cdata.items():
                    if bad not in ("acronym_expansions", "disabled_patterns") and isinstance(good, str):
                        raw_rules.append((str(bad), re.escape(str(bad)), good, "项目自定义术语规范。", False))
            raw_custom_acronyms = cdata.get("acronym_expansions", [])
            if isinstance(raw_custom_acronyms, list):
                for item in raw_custom_acronyms:
                    if isinstance(item, dict):
                        _append_acronym(item)
        elif isinstance(cdata, list):
            for item in cdata:
                if isinstance(item, dict):
                    _append_rule(item, "项目自定义术语规范。")

    compiled_rules: list[tuple[re.Pattern[str], str, str, bool]] = []
    for raw_pat, pat, canonical, note, scan_keep_quotes in raw_rules:
        if raw_pat in disabled_patterns or pat in disabled_patterns or canonical in disabled_patterns:
            continue
        try:
            rx = re.compile(pat)
        except re.error as exc:
            print(f"[WARN] 无效术语正则 '{pat}': {exc}", file=sys.stderr)
            continue
        compiled_rules.append((rx, canonical, note, scan_keep_quotes))

    filtered_acronyms: list[tuple[str, str, str]] = []
    seen_abbrs: set[str] = set()
    for abbr, full_zh, canonical in raw_acronyms:
        if abbr in disabled_patterns or canonical in disabled_patterns or abbr in seen_abbrs:
            continue
        seen_abbrs.add(abbr)
        filtered_acronyms.append((abbr, full_zh, canonical))

    return active_presets, compiled_rules, filtered_acronyms


def _resolve_profile(workspace: Path | None, explicit_profile: str | None) -> str:
    if explicit_profile in ("academic", "cn-press"):
        return explicit_profile
    if workspace:
        outline = _load_json(workspace / "architecture" / "02_master_outline.json")
        if isinstance(outline, dict):
            pf = outline.get("press_profile")
            if pf in ("academic", "cn-press"):
                return pf
    return "academic"


def proofread_text(
    text: str,
    filename: str = "<string>",
    workspace: Path | None = None,
    profile: str = "academic",
    section_meta: dict[str, Any] | None = None,
    max_hits: int | None = 15,
    presets: list[str] | None = None,
    expanded_acronyms: set[str] | None = None,
) -> dict[str, Any]:
    """Run all 5 publishing-house editorial dimensions on a single document."""
    is_press = profile == "cn-press"
    unlimited = max_hits is None or max_hits <= 0
    no_code_text = md_utils.mask_for_prose_structure(text)
    cjk_chars = len(CJK_RE.findall(no_code_text))

    # Masked views:
    # - unquoted_prose: masks YAML, code, HTML/links, > blockquotes, and balanced quotes
    # - no_code_text: masks YAML and code only (for political_safety so we can tell in_quote)
    # - no_code_no_bq: masks YAML, code, > blockquotes, and HTML/links (keeps balanced quotes intact)
    unquoted_prose = md_utils.mask_for_lexical_scan(text)
    no_code_no_bq = md_utils.mask_html_and_links(md_utils.mask_blockquotes(no_code_text))

    # Identify concepts formally introduced in this section (exempt from definition_flood)
    exempt_def_terms: set[str] = set()
    section_id = (section_meta or {}).get("id") or Path(filename).stem
    if workspace:
        concepts_data = _load_json(workspace / "architecture" / "01_concept_dictionary.json")
        if isinstance(concepts_data, dict):
            for cobj in concepts_data.get("core_concepts", []):
                if isinstance(cobj, dict) and cobj.get("first_introduced_in") == section_id and cobj.get("term"):
                    cleaned_term = str(cobj["term"]).strip()
                    if cleaned_term:
                        exempt_def_terms.add(cleaned_term)

    # ------------------------------------------------------------------
    # Dim 1: Political safety & publishing compliance
    # ------------------------------------------------------------------
    political_findings: list[dict[str, Any]] = []
    for rx, risk, acad_active, suggestion, note in COMPILED_POLITICAL_RULES:
        if not is_press and not acad_active:
            continue
        for m in rx.finditer(no_code_text):
            in_quote = unquoted_prose[m.start() : m.end()].strip() == ""
            political_findings.append(
                {
                    "file": filename,
                    "line": _line_of(text, m.start()),
                    "risk": risk,
                    "risk_badge": {"high": "🔴", "medium": "🟡", "low": "💡"}[risk],
                    "match": m.group(0),
                    "in_quote": in_quote,
                    "suggestion": suggestion,
                    "note": note + ("（位于引文/引用块内，请人工核实引用语境）" if in_quote else ""),
                    "excerpt": _snippet(text, m.start(), m.end()),
                }
            )
    political_findings.sort(
        key=lambda x: (
            {"high": 0, "medium": 1, "low": 2}[x["risk"]],
            0 if not x["in_quote"] else 1,
            x["file"],
            x["line"],
        )
    )

    # ------------------------------------------------------------------
    # Dim 2: Monograph-specific AI traces
    # ------------------------------------------------------------------
    ai_findings: list[dict[str, Any]] = []

    # 2a. Definition flood
    def_hits = []
    for m in DEF_PATTERN_RE.finditer(unquoted_prose):
        term = (m.group("term") or m.group("term2") or "").strip("“”\"‘’ ")
        if any(term == ex or term.endswith(ex) or ex in term for ex in exempt_def_terms):
            continue
        def_hits.append({"line": _line_of(text, m.start()), "match": m.group(0), "excerpt": _snippet(text, m.start(), m.end())})
    if len(def_hits) >= 3:
        ai_findings.append(
            {
                "file": filename,
                "type": "definition_flood",
                "label": "定义句泛滥",
                "count": len(def_hits),
                "line": def_hits[0]["line"],
                "examples": def_hits[:5],
                "suggestion": "除本书首次界定的原创概念外，专业熟知术语直接投入论证，删除教科书式“X是指……”重复定义。",
            }
        )

    # 2b. Fence-sitting / over-neutrality
    fs_hits = [
        {"line": _line_of(text, m.start()), "match": m.group(0), "excerpt": _snippet(text, m.start(), m.end())}
        for m in FENCE_SITTING_RE.finditer(unquoted_prose)
    ]
    hedge_hits = [
        {"line": _line_of(text, m.start()), "match": m.group(0), "excerpt": _snippet(text, m.start(), m.end())}
        for m in SOFT_HEDGE_RE.finditer(unquoted_prose)
    ]
    if fs_hits or len(hedge_hits) >= 3:
        combined = fs_hits + (hedge_hits if len(hedge_hits) >= 3 else [])
        ai_findings.append(
            {
                "file": filename,
                "type": "fence_sitting",
                "label": "情感中立过度/骑墙和稀泥",
                "count": len(combined),
                "line": combined[0]["line"],
                "examples": combined[:5],
                "suggestion": "删去“各有其合理性/应综合考量”等折中套话，亮明证据支撑的因果判断；必要限定仅保留一次精确条件。",
            }
        )

    # 2c. Chapter/section-level transition cliché cluster
    trans_counts: Counter[str] = Counter()
    trans_examples: list[dict[str, Any]] = []
    for term in TRANSITION_CLICHE_TERMS:
        for m in re.finditer(re.escape(term), unquoted_prose):
            trans_counts[term] += 1
            trans_examples.append({"line": _line_of(text, m.start()), "match": term, "excerpt": _snippet(text, m.start(), m.end())})
    clustered_terms = {k: v for k, v in trans_counts.items() if v >= 3}
    total_trans = sum(trans_counts.values())
    if clustered_terms or total_trans >= 5:
        detail = "、".join(f"{k}({v}次)" for k, v in (clustered_terms or dict(trans_counts.most_common(5))).items())
        ai_findings.append(
            {
                "file": filename,
                "type": "transition_cliche_cluster",
                "label": "过渡套语扎堆",
                "count": total_trans,
                "line": trans_examples[0]["line"] if trans_examples else 1,
                "detail": detail,
                "examples": trans_examples[:6],
                "suggestion": f"单节过渡套语频次过高（{detail}）。删除“由此可见/不难发现”后若逻辑仍通即彻底删去，不通则补足机制推导。",
            }
        )

    # 2d. Subheading over-density
    subhead_lines = [
        lineno
        for lineno, ln in enumerate(no_code_text.splitlines(), start=1)
        if SUBHEADING_H3_H6_RE.match(ln)
    ]
    if len(subhead_lines) >= 3 and cjk_chars > 0 and (cjk_chars / len(subhead_lines)) < 350:
        ai_findings.append(
            {
                "file": filename,
                "type": "subheading_overdensity",
                "label": "小标题切割过密",
                "count": len(subhead_lines),
                "line": subhead_lines[0],
                "avg_chars_per_subheading": round(cjk_chars / len(subhead_lines), 1),
                "suggestion": f"共 {len(subhead_lines)} 个三级以下小标题，平均每 {cjk_chars // len(subhead_lines)} 字切割一次；建议合并小节恢复学术论述纵深。",
            }
        )

    # 2e. Vague policy verbs (助力/打造)
    vpv_hits = [
        {"line": _line_of(text, m.start()), "match": m.group(0), "excerpt": _snippet(text, m.start(), m.end())}
        for m in VAGUE_POLICY_VERBS_RE.finditer(unquoted_prose)
    ]
    if len(vpv_hits) >= 2:
        ai_findings.append(
            {
                "file": filename,
                "type": "vague_policy_verbs",
                "label": "虚化政策动词（助力/打造）",
                "count": len(vpv_hits),
                "line": vpv_hits[0]["line"],
                "examples": vpv_hits[:5],
                "suggestion": "将偏宣传/口语的“助力/打造”替换为具体机制动词（如“补贴/降低/压缩/重组/设立”）。",
            }
        )

    # ------------------------------------------------------------------
    # Dim 3: Policy & party-government terminology norms
    # ------------------------------------------------------------------
    term_findings: list[dict[str, Any]] = []
    active_presets, compiled_term_rules, active_acronyms = _load_terminology_bundle(workspace, presets)
    for rx, canonical, note, scan_keep_quotes in compiled_term_rules:
        scan_buf = no_code_no_bq if scan_keep_quotes else unquoted_prose
        for m in rx.finditer(scan_buf):
            if scan_keep_quotes and unquoted_prose[m.start() : m.end()].strip() == "":
                continue
            term_findings.append(
                {
                    "file": filename,
                    "line": _line_of(text, m.start()),
                    "match": m.group(0),
                    "canonical": canonical,
                    "note": note,
                    "excerpt": _snippet(text, m.start(), m.end()),
                }
            )
    # First-occurrence acronym/shorthand expansion checks (supports cross-chapter tracking)
    for abbr, full_zh, canonical in active_acronyms:
        if expanded_acronyms is not None and abbr in expanded_acronyms:
            continue
        if full_zh in no_code_text:
            if expanded_acronyms is not None:
                expanded_acronyms.add(abbr)
            continue
        m_abbr = re.search(re.escape(abbr), unquoted_prose)
        if m_abbr:
            term_findings.append(
                {
                    "file": filename,
                    "line": _line_of(text, m_abbr.start()),
                    "match": abbr,
                    "canonical": canonical,
                    "note": f"首次出现“{abbr}”未给出规范全称“{full_zh}”。",
                    "excerpt": _snippet(text, m_abbr.start(), m_abbr.end()),
                }
            )
    term_findings.sort(key=lambda x: x["line"])

    # ------------------------------------------------------------------
    # Dim 4: Logic, structure, policy recommendations & epilogue
    # ------------------------------------------------------------------
    logic_findings: list[dict[str, Any]] = []
    paragraphs = md_utils.extract_prose_paragraphs(text, join_sep="\n")
    headings_text = " ".join(
        m.group(2) for ln in no_code_text.splitlines() if (m := HEADING_RE.match(ln))
    )
    context_title = f"{filename} {(section_meta or {}).get('title', '')} {(section_meta or {}).get('chapter_title', '')} {headings_text}"
    is_policy_section = bool(POLICY_HEADING_CUE_RE.search(context_title))
    is_epilogue = section_id.startswith("epilogue") or bool(EPILOGUE_HEADING_CUE_RE.search(context_title))

    micro_paras: list[dict[str, Any]] = []
    for p_line, p_text in paragraphs:
        p_cjk = len(CJK_RE.findall(p_text))
        if p_cjk > 650:
            logic_findings.append(
                {
                    "file": filename,
                    "type": "long_paragraph",
                    "label": "超长段落（>650 字）",
                    "line": p_line,
                    "cjk_chars": p_cjk,
                    "excerpt": p_text[:36] + "……",
                    "suggestion": f"该段 {p_cjk} 字，建议在逻辑转折点拆分为 250–450 字的紧凑自然段。",
                }
            )
        elif 0 < p_cjk < 80:
            micro_paras.append({"line": p_line, "cjk_chars": p_cjk, "excerpt": p_text[:36]})

        # Data-dump jump without mechanism analysis
        data_hits = DATA_TOKEN_RE.findall(p_text)
        if (
            len(data_hits) >= 4
            and JUMP_CONCLUSION_RE.search(p_text)
            and not CAUSAL_MECHANISM_CUE_RE.search(p_text)
        ):
            logic_findings.append(
                {
                    "file": filename,
                    "type": "data_dump_jump",
                    "label": "数据堆积直接跳结论",
                    "line": p_line,
                    "data_count": len(data_hits),
                    "excerpt": p_text[:40] + "……",
                    "suggestion": f"本段罗列了 {len(data_hits)} 项数值却缺少因果推演即跳向结论，须补足数据背后的制度约束与行动者机制。",
                }
            )

        # Policy-recommendation empty macro slogan check (check enclosing sentence for actor/timeframe cues)
        if is_policy_section:
            for sm in POLICY_SLOGAN_RE.finditer(p_text):
                sent_start = max(p_text.rfind(ch, 0, sm.start()) for ch in "。！？；") + 1
                next_ends = [p_text.find(ch, sm.end()) for ch in "。！？；"]
                valid_ends = [e for e in next_ends if e != -1]
                sent_end = min(valid_ends) + 1 if valid_ends else len(p_text)
                sentence = p_text[sent_start:sent_end]
                if not _has_concrete_policy_cue(sentence):
                    logic_findings.append(
                        {
                            "file": filename,
                            "type": "empty_policy_slogan",
                            "label": "空泛政策建议（缺主体/路径）",
                            "line": p_line,
                            "match": sm.group(0),
                            "excerpt": _snippet(p_text, sm.start(), sm.end()),
                            "suggestion": "对策建议须写清“谁来做（具体部门/主体）+ 何时做/分几步 + 资金或制度工具”，避免空喊宏观口号。",
                        }
                    )

    if len(micro_paras) >= 4:
        logic_findings.append(
            {
                "file": filename,
                "type": "fragmented_paragraphs",
                "label": "碎段偏多（<80 字段落 ≥4 段）",
                "line": micro_paras[0]["line"],
                "count": len(micro_paras),
                "suggestion": f"检测到 {len(micro_paras)} 段不足 80 字，专著正文宜保持连贯展开，检查是否存在论证单薄或过度切段。",
            }
        )

    if is_epilogue and cjk_chars >= 200 and not LIMITATION_CUE_RE.search(no_code_text):
        logic_findings.append(
            {
                "file": filename,
                "type": "epilogue_missing_limitations",
                "label": "结语缺失研究局限性反思",
                "line": 1,
                "suggestion": "专著结语除凝练核心发现外，应诚实陈述样本/理论边界、研究局限性与未来可检验方向。",
            }
        )

    # ------------------------------------------------------------------
    # Dim 5: Orthography, numerals & punctuation
    # ------------------------------------------------------------------
    ortho_findings: list[dict[str, Any]] = []
    for m in ENUM_CONJ_RE.finditer(unquoted_prose):
        ortho_findings.append(
            {
                "file": filename,
                "type": "pause_before_conjunction",
                "label": "顿号与连词连用",
                "line": _line_of(text, m.start()),
                "match": m.group(0),
                "suggestion": "并列最后两项之间已有“和/与/以及”时，去掉前面的顿号（、）。",
                "excerpt": _snippet(text, m.start(), m.end()),
            }
        )
    for m in STAT_PERCENT_CN_RE.finditer(unquoted_prose):
        tok = m.group(0)
        if tok == "百分之百":
            continue
        ortho_findings.append(
            {
                "file": filename,
                "type": "stat_percent_format",
                "label": "百分比统计数字格式不规范",
                "line": _line_of(text, m.start()),
                "match": tok,
                "suggestion": "统计指标与精确百分比统一使用阿拉伯数字加“%”（如 35%），勿混用“百分之35”或统计语境的“百分之五”。",
                "excerpt": _snippet(text, m.start(), m.end()),
            }
        )
    for m in BARE_LAW_PLAN_RE.finditer(no_code_no_bq):
        if md_utils.is_inside_guillemets(no_code_no_bq, m.start(), m.end()):
            continue
        ortho_findings.append(
            {
                "file": filename,
                "type": "missing_book_title_marks",
                "label": "法规/规划全称缺少书名号",
                "line": _line_of(text, m.start()),
                "match": m.group(0),
                "suggestion": f"正式法律、条例与五年规划全称须加书名号：《{m.group(0)}》。",
                "excerpt": _snippet(text, m.start(), m.end()),
            }
        )
    ortho_findings.sort(key=lambda x: x["line"])

    high_count = sum(1 for f in political_findings if f["risk"] == "high" and not f["in_quote"])
    high_quoted = sum(1 for f in political_findings if f["risk"] == "high" and f["in_quote"])
    med_count = sum(1 for f in political_findings if f["risk"] == "medium")
    low_count = sum(1 for f in political_findings if f["risk"] == "low")

    if high_count > 0:
        safety_status = "🔴建议修改"
    elif med_count > 0 or high_quoted > 0:
        safety_status = "🟡需关注"
    else:
        safety_status = "🟢无风险"

    if high_count > 0 or (is_press and term_findings):
        publishability = "待修改后可出版"
    elif len(ai_findings) >= 2 or len(logic_findings) >= 2 or med_count > 0:
        publishability = "建议较大修改"
    else:
        publishability = "基本可出版"

    full_dims = {
        "political_safety": political_findings,
        "ai_monograph_traces": ai_findings,
        "terminology_norms": term_findings,
        "logic_and_structure": logic_findings,
        "orthography_and_punctuation": ortho_findings,
    }
    pol_limit = None if unlimited else max(max_hits, sum(1 for x in political_findings if x["risk"] == "high"))
    sliced_dims = {
        "political_safety": political_findings if pol_limit is None else political_findings[:pol_limit],
        "ai_monograph_traces": ai_findings if unlimited else ai_findings[:max_hits],
        "terminology_norms": term_findings if unlimited else term_findings[:max_hits],
        "logic_and_structure": logic_findings if unlimited else logic_findings[:max_hits],
        "orthography_and_punctuation": ortho_findings if unlimited else ortho_findings[:max_hits],
    }

    return {
        "files": [filename],
        "file_count": 1,
        "profile": profile,
        "terminology_presets": active_presets,
        "cjk_chars": cjk_chars,
        "assessment": {
            "political_safety_status": safety_status,
            "publishability": publishability,
            "high_risk_unquoted": high_count,
            "high_risk_in_quote": high_quoted,
            "medium_risk": med_count,
            "low_risk": low_count,
        },
        "counts": {k: len(v) for k, v in full_dims.items()},
        "dimensions": sliced_dims,
        "truncated": {k: len(full_dims[k]) > len(sliced_dims[k]) for k in full_dims},
        "max_hits": max_hits,
        "duplicates": None,
    }


def _char_ngrams(s: str, n: int = 3) -> set[str]:
    clean = "".join(CJK_RE.findall(s))
    if len(clean) < n:
        return {clean} if clean else set()
    return {clean[i : i + n] for i in range(len(clean) - n + 1)}


def detect_duplicates(docs: list[tuple[str, str]], max_items: int | None = 30) -> dict[str, Any]:
    """Detect near-duplicate paragraphs, repeated statistical claims, and repeated [EV-...] cases."""
    lim = None if (max_items is None or max_items <= 0) else max_items
    # 1. Paragraphs >= 90 CJK chars across files (and non-adjacent within same file)
    paras: list[dict[str, Any]] = []
    for fname, text in docs:
        for idx, (lineno, ptext) in enumerate(md_utils.extract_prose_paragraphs(text, join_sep="\n")):
            cjk = "".join(CJK_RE.findall(ptext))
            if len(cjk) >= 90:
                paras.append(
                    {
                        "file": fname,
                        "line": lineno,
                        "idx": idx,
                        "cjk": cjk,
                        "ngrams": _char_ngrams(cjk, 3),
                        "excerpt": ptext[:45] + "……",
                    }
                )

    near_dups: list[dict[str, Any]] = []
    for i in range(len(paras)):
        for j in range(i + 1, len(paras)):
            pa, pb = paras[i], paras[j]
            if pa["file"] == pb["file"] and abs(pa["idx"] - pb["idx"]) <= 1:
                continue
            la, lb = len(pa["cjk"]), len(pb["cjk"])
            if (2 * min(la, lb)) / max(1, la + lb) < 0.52:
                continue
            ga, gb = pa["ngrams"], pb["ngrams"]
            if not ga or not gb:
                continue
            inter = len(ga & gb)
            union = len(ga | gb)
            jaccard = inter / union if union else 0.0
            if jaccard < 0.35:
                continue
            ratio = difflib.SequenceMatcher(None, pa["cjk"], pb["cjk"], autojunk=False).ratio()
            if ratio >= 0.52:
                near_dups.append(
                    {
                        "type": "段落近似",
                        "severity": "高度重复" if ratio >= 0.72 else "部分重复",
                        "similarity": round(ratio, 3),
                        "jaccard_3gram": round(jaccard, 3),
                        "location_a": f"{pa['file']}:L{pa['line']}",
                        "excerpt_a": pa["excerpt"],
                        "location_b": f"{pb['file']}:L{pb['line']}",
                        "excerpt_b": pb["excerpt"],
                        "suggestion": "保留论证最充分的一处，另一处删除或转为交叉呼应与机制深化。",
                    }
                )
    near_dups.sort(key=lambda x: x["similarity"], reverse=True)

    # 2. Repeated statistical data claims across >= 2 distinct files
    data_files: dict[str, set[str]] = defaultdict(set)
    # 3. Repeated [EV-...] cases across distinct files
    ev_all_files: dict[str, set[str]] = defaultdict(set)
    ev_body_files: dict[str, set[str]] = defaultdict(set)

    for fname, text in docs:
        cleaned = md_utils.mask_for_prose_structure(text)
        stem = Path(fname).stem.lower()
        is_bookend = stem.startswith(("intro", "epilogue", "preface", "conclusion"))
        for rx in (DUP_PCT_RE, DUP_UNIT_RE):
            for tok in rx.findall(cleaned):
                data_files[tok].add(fname)
        for ev_id in EV_ID_RE.findall(cleaned):
            ev_all_files[ev_id].add(fname)
            if not is_bookend:
                ev_body_files[ev_id].add(fname)

    repeated_data = [
        {
            "type": "数据重复",
            "token": tok,
            "files": sorted(files),
            "file_count": len(files),
            "suggestion": "确认是否必要多章复引；若仅作背景交代，建议首引详述、后章用“详见前文”回指。",
        }
        for tok, files in sorted(data_files.items())
        if len(files) >= 2
    ]

    repeated_cases = []
    for ev_id, all_files in sorted(ev_all_files.items()):
        body_files = ev_body_files.get(ev_id, set())
        if len(body_files) >= 2 or len(all_files) >= 3:
            repeated_cases.append(
                {
                    "type": "案例重复",
                    "evidence_id": ev_id,
                    "files": sorted(all_files),
                    "file_count": len(all_files),
                    "suggestion": "核查该案例在多章中是否承担不同分析切面；若属重复消费，请替换为 evidence/ 中其他案例。",
                }
            )

    return {
        "files_scanned": len(docs),
        "near_duplicate_paragraphs": near_dups if lim is None else near_dups[:lim],
        "repeated_data_claims": repeated_data if lim is None else repeated_data[:lim],
        "repeated_cases": repeated_cases if lim is None else repeated_cases[:lim],
        "summary": {
            "near_duplicate_paragraphs": len(near_dups),
            "repeated_data_claims": len(repeated_data),
            "repeated_cases": len(repeated_cases),
        },
    }


def proofread_path(
    target: Path,
    workspace: Path | None = None,
    profile: str = "academic",
    check_duplicates: bool = False,
    max_hits: int | None = 15,
    presets: list[str] | None = None,
) -> dict[str, Any]:
    docs: list[tuple[str, str]] = []
    if target.is_file():
        docs.append((target.name, target.read_text(encoding="utf-8", errors="ignore")))
    else:
        for f in sorted(target.rglob("*")):
            if not f.is_file() or f.suffix.lower() not in acp.EXTS:
                continue
            rel = f.relative_to(target)
            if any(part.startswith((".", "_")) for part in rel.parts):
                continue
            docs.append((str(rel), f.read_text(encoding="utf-8", errors="ignore")))
    if not docs:
        raise FileNotFoundError(f"未在 {target} 找到 .md/.txt 文件")

    outline = _load_json((workspace or Path(".")).resolve() / "architecture" / "02_master_outline.json")
    sec_by_id = (
        {s.get("id"): s for s in outline.get("sections", []) if isinstance(s, dict) and s.get("id")}
        if isinstance(outline, dict)
        else {}
    )

    def _doc_sort_key(item: tuple[str, str]) -> tuple[int, float, str]:
        rel_str = item[0]
        sec = sec_by_id.get(Path(rel_str).stem)
        if isinstance(sec, dict) and sec.get("order") is not None:
            try:
                return (0, float(sec["order"]), rel_str)
            except (TypeError, ValueError):
                pass
        return (1, 0.0, rel_str)

    docs.sort(key=_doc_sort_key)
    active_presets = _resolve_active_presets(workspace, presets)

    if len(docs) == 1 and not check_duplicates:
        fname, txt = docs[0]
        sec_meta = sec_by_id.get(Path(fname).stem)
        return proofread_text(
            txt,
            filename=fname,
            workspace=workspace,
            profile=profile,
            section_meta=sec_meta,
            max_hits=max_hits,
            presets=active_presets,
        )

    agg_dims: dict[str, list[dict[str, Any]]] = {
        "political_safety": [],
        "ai_monograph_traces": [],
        "terminology_norms": [],
        "logic_and_structure": [],
        "orthography_and_punctuation": [],
    }
    total_cjk = 0
    high_u = high_q = med_r = low_r = 0
    seen_expanded: set[str] = set()

    for fname, txt in docs:
        sec_meta = sec_by_id.get(Path(fname).stem)
        r = proofread_text(
            txt,
            filename=fname,
            workspace=workspace,
            profile=profile,
            section_meta=sec_meta,
            max_hits=None,
            presets=active_presets,
            expanded_acronyms=seen_expanded,
        )
        total_cjk += r["cjk_chars"]
        high_u += r["assessment"]["high_risk_unquoted"]
        high_q += r["assessment"]["high_risk_in_quote"]
        med_r += r["assessment"]["medium_risk"]
        low_r += r["assessment"]["low_risk"]
        for k in agg_dims:
            agg_dims[k].extend(r["dimensions"][k])

    agg_dims["political_safety"].sort(
        key=lambda x: (
            {"high": 0, "medium": 1, "low": 2}[x["risk"]],
            0 if not x["in_quote"] else 1,
            x["file"],
            x["line"],
        )
    )

    counts = {k: len(v) for k, v in agg_dims.items()}
    is_press = profile == "cn-press"
    if high_u > 0:
        safety_status = "🔴建议修改"
    elif med_r > 0 or high_q > 0:
        safety_status = "🟡需关注"
    else:
        safety_status = "🟢无风险"

    if high_u > 0 or (is_press and counts["terminology_norms"] > 0):
        publishability = "待修改后可出版"
    elif counts["ai_monograph_traces"] >= 2 or counts["logic_and_structure"] >= 2 or med_r > 0:
        publishability = "建议较大修改"
    else:
        publishability = "基本可出版"

    unlimited = max_hits is None or max_hits <= 0
    pol_limit = None if unlimited else max(max_hits, sum(1 for x in agg_dims["political_safety"] if x["risk"] == "high"))
    sliced_dims: dict[str, list[dict[str, Any]]] = {}
    for k, items in agg_dims.items():
        if k == "political_safety":
            sliced_dims[k] = items if pol_limit is None else items[:pol_limit]
        else:
            sliced_dims[k] = items if unlimited else items[:max_hits]

    dups = detect_duplicates(docs, max_items=max_hits) if (check_duplicates or len(docs) > 1) else None

    return {
        "files": [f for f, _ in docs],
        "file_count": len(docs),
        "profile": profile,
        "terminology_presets": active_presets,
        "cjk_chars": total_cjk,
        "assessment": {
            "political_safety_status": safety_status,
            "publishability": publishability,
            "high_risk_unquoted": high_u,
            "high_risk_in_quote": high_q,
            "medium_risk": med_r,
            "low_risk": low_r,
        },
        "counts": counts,
        "dimensions": sliced_dims,
        "truncated": {k: len(agg_dims[k]) > len(sliced_dims[k]) for k in agg_dims},
        "max_hits": max_hits,
        "duplicates": dups,
    }


def format_editorial_report(result: dict[str, Any]) -> str:
    """Render structured Chang'an Press 5-dimension + duplicate editorial report in Markdown."""
    a = result["assessment"]
    c = result["counts"]
    d = result["dimensions"]
    trunc_map = result.get("truncated") or {}
    dups = result.get("duplicates")
    scope = (
        f"{result['files'][0]}（{result['cjk_chars']:,} 纯汉字）"
        if result["file_count"] == 1
        else f"{result['file_count']} 个文件（合计 {result['cjk_chars']:,} 纯汉字）"
    )
    lines = [
        "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━",
        "书稿三审三校综合审校报告",
        f"审校范围：{scope}",
        f"审校口径：`{result['profile']}`（{'内地出版严格口径' if result['profile'] == 'cn-press' else '国际/理论学术默认口径'}）",
        "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━",
        "",
        "【出版风险评估】",
        f"- 政治安全：{a['political_safety_status']}",
        f"- 整体可出版性：{a['publishability']}",
        "",
        "【问题统计】",
        f"- 政治安全问题：{c['political_safety']} 条（高风险非引文 {a['high_risk_unquoted']} 条 / 引文内 {a['high_risk_in_quote']} 条 / 中风险 {a['medium_risk']} 条 / 低风险 {a['low_risk']} 条）",
        f"- AI 文体痕迹：{c['ai_monograph_traces']} 处",
        f"- 术语规范问题：{c['terminology_norms']} 处",
        f"- 逻辑结构问题：{c['logic_and_structure']} 处",
        f"- 文字表达与标点规范：{c['orthography_and_punctuation']} 处",
    ]
    if dups:
        ds = dups["summary"]
        lines.append(
            f"- 跨章重复内容：近似段落 {ds['near_duplicate_paragraphs']} 组 / 重复数据 {ds['repeated_data_claims']} 项 / 重复案例 {ds['repeated_cases']} 项"
        )

    priorities: list[str] = []
    if a["high_risk_unquoted"] > 0:
        first = next((x for x in d["political_safety"] if x["risk"] == "high" and not x["in_quote"]), None)
        if first:
            priorities.append(f"优先修正政治安全高风险项（如 `{first['file']}:L{first['line']}` 的“{first['match']}” → “{first['suggestion']}”）。")
    if c["terminology_norms"] > 0 and d["terminology_norms"]:
        first = d["terminology_norms"][0]
        priorities.append(f"统一政策/规划术语规范（如 `{first['file']}:L{first['line']}` 的“{first['match']}” → “{first['canonical']}”）。")
    if c["ai_monograph_traces"] > 0 and d["ai_monograph_traces"]:
        first = d["ai_monograph_traces"][0]
        priorities.append(f"清除专著级 AI 痕迹：{first['label']}（`{first['file']}:L{first['line']}`）。")
    if c["logic_and_structure"] > 0 and d["logic_and_structure"]:
        first = d["logic_and_structure"][0]
        priorities.append(f"补强论证/对策闭环：{first['label']}（`{first['file']}:L{first['line']}`）。")
    if dups and sum(dups["summary"].values()) > 0:
        priorities.append("核查并消解跨章节近似段落、重复数据或重复案例。")
    if not priorities:
        priorities.append("未检出显著出版级硬伤，建议结合 Reviewer #2 语义盲审完成终校。")

    lines.extend(["", "【优先处理项】"])
    for idx, p in enumerate(priorities[:5], start=1):
        lines.append(f"{idx}. {p}")

    def _append_truncation_notice(dim_key: str) -> None:
        if trunc_map.get(dim_key):
            lines.append(f"（展示前 {len(d[dim_key])} / 共 {c[dim_key]} 条，传 --max-hits 0 查看全量）")

    # Detailed dimension listings
    if d["political_safety"]:
        lines.extend(["", "## 一、政治安全审查"])
        _append_truncation_notice("political_safety")
        for it in d["political_safety"]:
            lines.append(
                f"- 【政治安全】{it['risk_badge']} `{it['file']}:L{it['line']}` 原文：`{it['match']}` → 建议：{it['suggestion']}（{it['note']}）"
            )
    if d["ai_monograph_traces"]:
        lines.extend(["", "## 二、专著级 AI 文体痕迹诊断"])
        _append_truncation_notice("ai_monograph_traces")
        for it in d["ai_monograph_traces"]:
            lines.append(f"- 【AI痕迹】`{it['file']}:L{it['line']}` **{it['label']}**（{it['count']} 处）— {it['suggestion']}")
    if d["terminology_norms"]:
        lines.extend(["", "## 三、政策术语规范核查"])
        _append_truncation_notice("terminology_norms")
        for it in d["terminology_norms"]:
            lines.append(
                f"- 【术语规范】`{it['file']}:L{it['line']}` `{it['match']}` → 规范表述：`{it['canonical']}`（{it['note']}）"
            )
    if d["logic_and_structure"]:
        lines.extend(["", "## 四、论证结构与对策逻辑审查"])
        _append_truncation_notice("logic_and_structure")
        for it in d["logic_and_structure"]:
            lines.append(f"- 【逻辑结构】`{it['file']}:L{it['line']}` **{it['label']}** — {it['suggestion']}")
    if d["orthography_and_punctuation"]:
        lines.extend(["", "## 五、文字、数字与标点规范"])
        _append_truncation_notice("orthography_and_punctuation")
        for it in d["orthography_and_punctuation"]:
            lines.append(f"- 【文字表达】`{it['file']}:L{it['line']}` **{it['label']}** `{it['match']}` — {it['suggestion']}")
    if dups and sum(dups["summary"].values()) > 0:
        lines.extend(["", "## 六、跨章重复内容检测"])
        for p in dups["near_duplicate_paragraphs"]:
            lines.append(
                f"- 【重复内容·段落近似/{p['severity']}】相似度 {p['similarity']} | A: `{p['location_a']}` / B: `{p['location_b']}` — {p['suggestion']}"
            )
        for item in dups["repeated_data_claims"]:
            lines.append(
                f"- 【重复内容·数据重复】`{item['token']}` 出现于 {item['file_count']} 个文件（{', '.join(item['files'])}）"
            )
        for item in dups["repeated_cases"]:
            lines.append(
                f"- 【重复内容·案例重复】`[{item['evidence_id']}]` 出现于 {item['file_count']} 个文件（{', '.join(item['files'])}）"
            )

    summary_verdict = (
        "存在高风险表述，须清零后方可进入三校定稿。"
        if a["high_risk_unquoted"] > 0
        else (
            "政治安全无硬伤，建议按术语、专著 AI 痕迹与论证逻辑清单完成定点精修后终审。"
            if sum(c.values()) > 0
            else "五维体例审查通过，具备良好的出版规范基础。"
        )
    )
    lines.extend(["", "【总体评价】", summary_verdict, "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━", ""])
    return "\n".join(lines)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Publishing-house '三审三校' editorial proofreader and cross-chapter duplicate detector."
    )
    parser.add_argument("target", help="Markdown/text file or directory to proofread.")
    parser.add_argument(
        "--workspace",
        default=".",
        help="Book workspace root (reads optional 02_master_outline.json, 01_concept_dictionary.json, custom_terminology.json).",
    )
    parser.add_argument(
        "--profile",
        choices=["academic", "cn-press"],
        default=None,
        help="Compliance profile: academic (default) or cn-press (strict Mainland publishing checks).",
    )
    parser.add_argument(
        "--press-check",
        action="store_true",
        help="Shorthand alias for --profile cn-press.",
    )
    parser.add_argument(
        "--presets",
        default=None,
        help="Comma-separated terminology presets (e.g. general_cn_policy,law_and_governance) or 'none' to disable built-in presets.",
    )
    parser.add_argument(
        "--check-duplicates",
        action="store_true",
        help="Run cross-chapter duplicate paragraph, statistical claim, and [EV-...] case checks.",
    )
    parser.add_argument("--json", action="store_true", help="Emit machine-readable JSON output.")
    parser.add_argument("--out", default="", help="Optional output file path.")
    parser.add_argument(
        "--max-hits",
        type=int,
        default=15,
        help="Maximum findings listed per dimension (default: 15; 0 for unlimited).",
    )
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    target = Path(args.target)
    workspace = Path(args.workspace).resolve()
    if not target.exists():
        msg = f"路径不存在：{target}"
        print(json.dumps({"error": msg}, ensure_ascii=False) if args.json else f"[ERROR] {msg}", file=sys.stderr)
        return 1

    profile = "cn-press" if args.press_check else _resolve_profile(workspace, args.profile)
    presets: list[str] | None = None
    if args.presets is not None:
        raw_p = args.presets.strip()
        if raw_p.lower() == "none" or raw_p == "":
            presets = []
        else:
            presets = [p.strip() for p in raw_p.split(",") if p.strip()]
    max_hits = None if args.max_hits <= 0 else args.max_hits

    result = proofread_path(
        target,
        workspace=workspace,
        profile=profile,
        check_duplicates=args.check_duplicates,
        max_hits=max_hits,
        presets=presets,
    )
    rendered = json.dumps(result, ensure_ascii=False, indent=2) if args.json else format_editorial_report(result)
    if args.out:
        out_path = Path(args.out)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(rendered + ("" if rendered.endswith("\n") else "\n"), encoding="utf-8")
        if not args.json:
            print(
                f"[PRESS-PROOFREAD] 报告已写入 {out_path} | 口径: {profile} | "
                f"政治安全: {result['assessment']['political_safety_status']} | 可出版性: {result['assessment']['publishability']}"
            )
    else:
        print(rendered)
    return 0


if __name__ == "__main__":
    sys.exit(main())
