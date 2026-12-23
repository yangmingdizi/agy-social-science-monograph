#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Empirical Chinese de-AI prose auditor, typography fixer, and diff tool.

Adapted for long-form Chinese social science monographs (Book-as-Code) from:
- ZhongQuinnKing/yuchi (quote/blockquote masking, rhythm CV, dash budgets, quote fixing)
- larashero3-dotcom/lieflat-less-ai-tone (tiered A/B/C/F/X detection, MTLD, semantic candidates, diffing)
- ditingdapeng/ThinkingLearning (POS verb-parallel-object collocation candidate extraction)

Pure Python 3 standard library. Can be invoked as a CLI or imported by verify_section.py.
"""

import argparse
import difflib
import json
import re
import statistics
import sys
from collections import Counter
from pathlib import Path
from typing import Any

EXTS = {".md", ".txt"}

CJK_RE = re.compile(r"[\u4e00-\u9fff]")
YAML_FRONTMATTER_RE = re.compile(r"\A---[ \t]*\r?\n.*?\r?\n---[ \t]*(?:\r?\n|\Z)", re.S)
FENCE_OPEN_RE = re.compile(r"^([ \t]*)(`{3,}|~{3,})")
BLOCKQUOTE_LINE_RE = re.compile(r"^[ \t]*>.*$")
HEADING_LINE_RE = re.compile(r"^[ \t]{0,3}#{1,6}[ \t]+")
TABLE_LINE_RE = re.compile(r"^[ \t]*\|")
LIST_LINE_RE = re.compile(r"^[ \t]*(?:[-*+]|\d+[.)、]|[（(]\d+[)）])[ \t]+")
BOLD_LEAD_LIST_RE = re.compile(r"^[ \t]*(?:[-*+]|\d+[.)])[ \t]+\*\*[^*\n]+\*\*[ \t]*[：:]")

# Tier A: Zero-risk summary/filler cliches and non-academic colloquial/corporate buzzwords.
TIER_A_CLICHES = [
    "总而言之",
    "综上所述",
    "值得注意的是",
    "不可否认",
    "毋庸置疑",
    "显而易见",
    "不言而喻",
    "双刃剑",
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

TIER_A_COLLOQUIAL_BUZZWORDS = [
    "说白了",
    "老实说",
    "不得不说",
    "赋能",
    "抓手",
    "打通闭环",
    "组合拳",
]

# Tier B rule definitions: (rule_id, label, threshold_per_1k, advice)
TIER_B_META = {
    "B01_PUFFERY_CONTRAST": (
        "翻案抬轿腔",
        0.8,
        "直接正面陈述机制与判断；仅在实质概念纠偏时保留极少数对举。",
    ),
    "B02_NOMINALIZATION": (
        "冗余动名词化",
        1.5,
        "删去「进行/实现对/加以」空壳，还原及物动词直驱宾语。",
    ),
    "B03_PASSIVE_TRANSLATIONESE": (
        "欧化被动式",
        0.8,
        "拆掉「被…所…」框架，恢复汉语主动语序或受事主语句。",
    ),
    "B04_COPULA_AVOIDANCE": (
        "系动词回避",
        0.6,
        "去掉「作为…载体/缩影/扮演角色/构成底色」，直接交代制度功能与因果。",
    ),
    "B05_VAGUE_ATTRIBUTION": (
        "无源模糊归因",
        0.0,
        "硬红线：补入具体作者、年份、页码或 [EV-...] 证据编号，否则删去。",
    ),
    "B06_GRANDIOSE_PUFFERY": (
        "宏大抒情虚饰",
        0.2,
        "剥离「里程碑/画卷/生命力」等赞词，改为可核查的经验变化。",
    ),
    "B07_DE_CHAIN_OVERLOAD": (
        "「的」字链/长无标点分句",
        0.8,
        "拆分「的」≥4或超55字无标点分句，将前置定语后置为独立短句。",
    ),
    "B08_ENUMERATION_PILEUP": (
        "四项及以上顿号堆砌",
        1.0,
        "上位概括或按机制层次拆成因果分句，避免机械罗列。",
    ),
    "B09_CONCLUSION_COLON": (
        "结论宣告式冒号",
        0.5,
        "删去「核心在于：/本质是：」报幕壳，让判断句直接落地。",
    ),
}

TIER_B_REGEX = {
    "B01_PUFFERY_CONTRAST": re.compile(
        r"(?:不是|并非)[^。！？；\n]{1,40}而是"
        r"|(?:不只是|不仅是|不仅仅是)[^。！？；\n]{1,40}更是"
        r"|与其说[^。！？；\n]{1,40}不如说"
        r"|看似[^。！？；\n]{1,35}实则"
    ),
    "B02_NOMINALIZATION": re.compile(
        r"进行[^，。！？；\n]{0,14}的?(?:分析|探讨|研究|构建|考察|审视|重塑|解构|梳理)"
        r"|实现对[^，。！？；\n]{1,18}的"
        r"|加以(?:分析|考察|解决)"
    ),
    "B03_PASSIVE_TRANSLATIONESE": re.compile(
        r"被[^，。！？；\n]{1,16}所[\u4e00-\u9fff]{1,4}"
    ),
    "B04_COPULA_AVOIDANCE": re.compile(
        r"作为[^，。！？；\n]{1,20}的(?:载体|缩影|体现|抓手)"
        r"|(?:扮演|充当)着?[^，。！？；\n]{0,14}的角色"
        r"|构成了[^，。！？；\n]{1,18}的底色"
    ),
    "B06_GRANDIOSE_PUFFERY": re.compile(
        r"标志着[^。！？\n]{0,20}里程碑"
        r"|折射出[^。！？\n]{0,20}时代"
        r"|彰显了[^。！？\n]{0,18}(?:活力|生命力|张力)"
        r"|勾勒出[^。！？\n]{0,20}图景"
        r"|交织成[^。！？\n]{0,20}画卷"
    ),
    "B08_ENUMERATION_PILEUP": re.compile(
        r"[^，。！？；：、\n]{1,16}(?:、[^，。！？；：、\n]{1,16}){3,}"
    ),
    "B09_CONCLUSION_COLON": re.compile(
        r"(?:核心|关键|本质|真相|现实|问题|逻辑|结论)(?:在于|是|则是|便是)[：:]"
    ),
}

B05_TRIGGER_RE = re.compile(
    r"有学者(?:指出|认为)|研究(?:表明|显示)|普遍认为|众所周知"
)
# Matches scholarly citations nearby (EV tag, numeric footnote, or parenthetical with year/comma/source marker).
NEARBY_CITATION_RE = re.compile(
    r"\[EV-[A-Za-z0-9_-]+\]"
    r"|\[\^[^\]]+\]"
    r"|\[\d+(?:[-,，\s]+\d+)*\]"
    r"|（[^（）\n]{1,80}(?:\d{4}|et\s+al\.?|见|引自|转引|同上|第\d+页|卷|期)[^（）\n]{0,40}）"
    r"|\([^()\n]{1,80}(?:\d{4}|et\s+al\.?|see|cited|p{1,2}\.)[^()\n]{0,40}\)"
    r"|（[^（）\n]{1,24}[，,][^（）\n]{1,24}）"
)

CONNECTOR_RE = re.compile(r"因此|然而|此外|与此同时|换言之|事实上|进一步而言")
LEADING_CONNECTOR_RE = re.compile(
    r"^\s*(然而|因此|此外|与此同时|换言之|事实上|进一步而言|但是|不过|于是|所以|由此可见|相比之下|反过来|同样|进一步说|另一方面|换句话说|也就是说|这意味着|这表明|这说明|值得注意的是|更重要的是|问题在于|关键在于)[，,、]?"
)

# X-tier protected academic patterns (never auto-flagged as AI cliches)
X_ORDINAL_HEADING_RE = re.compile(
    r"^[ \t]{0,3}#{1,6}[ \t]*(?:[一二三四五六七八九十百]+[、.．]|[0-9]+[.、．](?!\d)|[（(][一二三四五六七八九十0-9]+[）)]|第[一二三四五六七八九十0-9]+[章节编卷部分])[ \t]*"
)
X_MEANING_MARKER_RE = re.compile(r"这意味着|这表明|这说明")

# POS verb + objA + conj + objB candidate pattern
ACADEMIC_VERBS = (
    "提升|提高|降低|缩短|延长|强化|加强|削弱|促进|推动|阻碍|抑制|激发|化解|缓解|消除|解决|"
    "改善|优化|完善|重塑|构建|建立|形成|打破|拓展|扩大|缩小|增加|减少|控制|规范|约束|调节|"
    "协调|整合|保障|维护|实现|完成|深化|加快|放缓|压缩|释放|巩固|培育|打造|落实|执行|承担|"
    "提供|满足|引发|导致|造成|带来|产生|放大|吸收|消化|转化|剥离|转移|分配|配置|重构|修复|"
    "激活|覆盖|贯穿|承载|彰显|体现|折射|揭示|回应|应对|克服|规避|承受|面临|聚焦|依托|借助|"
    "采用|运用|利用|遵循|坚持|把握|理解|解释|阐明|论证|证实|验证|反驳|检验|考察|审视|评估|"
    "衡量|界定|区分|梳理|概括|总结|提炼"
)
POS_COLLOC_RE = re.compile(
    rf"(?P<verb>{ACADEMIC_VERBS})(?:了|着|过)?"
    r"(?P<obj_a>[^，。！？；：、（）()《》“”「」『』\s]{2,14}?)"
    r"(?P<conj>以及|和|与|及)"
    r"(?P<obj_b>[^，。！？；：、（）()《》“”「」『』\s]{2,14})"
)

CLAUSE_SPLIT_RE = re.compile(r"[，。！？；：、（）()《》【】\n]+")
SENT_SPLIT_RE = re.compile(r"[。！？!?]+")

CAND_CAPS = {
    "paragraphs_for_renaming": 60,
    "paragraph_transitions": 60,
    "colon_sentences": 80,
    "isomorphic_triplets": 60,
    "pos_collocation_candidates": 80,
}

# Patterns protected during typography / straight-quote checks and fixing
PROTECT_NON_PROSE_RE = re.compile(
    r"<!--.*?-->"
    r"|!\[[^\]]*\]\([^)\n]*\)"
    r"|\[[^\]]*\]\([^)\n]*\)"
    r"|^[ \t]*\[[^\]]+\]:[ \t]*\S+.*$"
    r"|<https?://[^>\n]+>"
    r"|</?[A-Za-z][A-Za-z0-9-]*(?:\s+[^>\n]*)?/?>"
    r"|https?://[^\s<>)\]]+",
    re.S | re.M,
)

# Information conservation regexes
EV_TAG_RE = re.compile(r"\[[^\]]*\bEV-[A-Za-z0-9_-]+[^\]]*\]")
EV_ID_RE = re.compile(r"\bEV-[A-Za-z0-9_-]+\b")
CN_PAREN_CIT_RE = re.compile(
    r"（([^（）\n]{1,120})）"
)
EN_PAREN_CIT_RE = re.compile(
    r"\(([^()\n]{1,120})\)"
)
CIT_YEAR_RE = re.compile(r"(?<!\d)(?:1[5-9]\d{2}|20\d{2})[a-z]?(?!\d)")
YEAR_TOKEN_RE = re.compile(r"(?<!\d)((?:1[5-9]\d{2}|20\d{2})(?:年代|年)?)(?!\d)")
PCT_TOKEN_RE = re.compile(r"\d+(?:\.\d+)?\s*[%％]")
COMMA_NUM_RE = re.compile(r"(?<!\d)\d{1,3}(?:,\d{3})+(?:\.\d+)?(?!\d)")
DECIMAL_NUM_RE = re.compile(r"(?<!\d)\d+\.\d+(?!\d)")
UNIT_NUM_RE = re.compile(
    r"(?<!\d)\d+(?:\.\d+)?(?:万|亿|千|百|元|美元|人民币|人|户|家|个|项|次|倍|例|篇|卷|条|起|公里|千米|米|亩|吨|公斤|千克|小时|天|个月|周年|岁|名|位|种|类|层|座|所|批|笔|股|成)"
)
INT_TOKEN_RE = re.compile(r"(?<![A-Za-z0-9_.\-])\d{2,}(?![A-Za-z0-9_.\-])")

_WORD_CHAR_RE = re.compile(r"[A-Za-z0-9]")


def count_cjk(text: str) -> int:
    return len(CJK_RE.findall(text))


def _blank_preserving_newlines(segment: str) -> str:
    return "".join("\n" if ch == "\n" else " " for ch in segment)


def _line_number_at(text: str, offset: int) -> int:
    return text.count("\n", 0, offset) + 1


def _excerpt_around(text: str, start: int, end: int, pad: int = 18) -> str:
    lo = max(0, start - pad)
    hi = min(len(text), end + pad)
    # Keep excerpt on a single line for readability
    snippet = text[lo:hi].replace("\n", " ").strip()
    return snippet


def _mask_frontmatter_and_code(text: str) -> str:
    """Mask YAML frontmatter, fenced code blocks, and inline code spans preserving offsets/newlines."""
    chars = list(text)
    n = len(chars)

    # 1. YAML frontmatter
    m_yaml = YAML_FRONTMATTER_RE.match(text)
    if m_yaml:
        for i in range(m_yaml.start(), m_yaml.end()):
            if chars[i] != "\n":
                chars[i] = " "

    # 2. Fenced code blocks (line-by-line tracking)
    pos = 0
    fence_char = ""
    fence_len = 0
    for line in text.splitlines(keepends=True):
        stripped_end = line.rstrip("\r\n")
        if fence_len == 0:
            m_open = FENCE_OPEN_RE.match(stripped_end)
            if m_open:
                fence_str = m_open.group(2)
                fence_char = fence_str[0]
                fence_len = len(fence_str)
                for i in range(pos, pos + len(stripped_end)):
                    if chars[i] != "\n":
                        chars[i] = " "
        else:
            for i in range(pos, pos + len(stripped_end)):
                if chars[i] != "\n":
                    chars[i] = " "
            m_close = re.match(
                rf"^[ \t]*{re.escape(fence_char)}{{{fence_len},}}[ \t]*$",
                stripped_end,
            )
            if m_close:
                fence_len = 0
                fence_char = ""
        pos += len(line)

    # 3. Inline code spans (supports variable backtick counts; stays within non-blank text)
    i = 0
    while i < n:
        if chars[i] == "`":
            j = i
            while j < n and chars[j] == "`":
                j += 1
            tick_len = j - i
            close_pat = "`" * tick_len
            k = j
            found = -1
            while k <= n - tick_len:
                if chars[k] == "\n" and k + 1 < n and chars[k + 1] == "\n":
                    break
                if "".join(chars[k : k + tick_len]) == close_pat:
                    # Ensure exact run length
                    after = k + tick_len
                    if after >= n or chars[after] != "`":
                        found = after
                        break
                    while k < n and chars[k] == "`":
                        k += 1
                    continue
                k += 1
            if found != -1:
                for p in range(i, found):
                    if chars[p] != "\n":
                        chars[p] = " "
                i = found
                continue
            i = j
            continue
        i += 1

    return "".join(chars)


def _mask_blockquotes(text: str) -> str:
    """Mask Markdown '>' blockquote lines preserving newlines and offsets."""
    out = []
    for line in text.splitlines(keepends=True):
        nl_len = 2 if line.endswith("\r\n") else (1 if line.endswith(("\n", "\r")) else 0)
        body = line[:-nl_len] if nl_len else line
        ending = line[len(body) :]
        if BLOCKQUOTE_LINE_RE.match(body):
            out.append(" " * len(body) + ending)
        else:
            out.append(line)
    return "".join(out)


def _mask_html_and_links(text: str) -> str:
    """Mask HTML tags/comments, markdown link targets, and URLs preserving offsets/newlines."""
    chars = list(text)
    for m in PROTECT_NON_PROSE_RE.finditer(text):
        for i in range(m.start(), m.end()):
            if chars[i] != "\n":
                chars[i] = " "
    return "".join(chars)


def _mask_quoted_pairs(text: str, pair_map: dict[str, str]) -> str:
    """Mask balanced quoted spans (e.g. “…” / 「…」 / 『…』) within paragraphs.

    Paragraph-bounding guarantees an unclosed quote typo cannot swallow the rest of a chapter.
    """
    chars = list(text)
    close_to_open = {v: k for k, v in pair_map.items()}
    n = len(chars)
    pos = 0
    while pos < n:
        # Find paragraph boundary (blank line)
        m_gap = re.search(r"\r?\n[ \t]*\r?\n", text[pos:])
        end = pos + m_gap.start() if m_gap else n
        stacks: dict[str, list[int]] = {op: [] for op in pair_map}
        spans: list[tuple[int, int]] = []
        for idx in range(pos, end):
            ch = chars[idx]
            if ch in pair_map:
                stacks[ch].append(idx)
            elif ch in close_to_open:
                op = close_to_open[ch]
                if stacks[op]:
                    start_idx = stacks[op].pop()
                    spans.append((start_idx, idx + 1))
        for s_idx, e_idx in spans:
            for k in range(s_idx, e_idx):
                if chars[k] != "\n":
                    chars[k] = " "
        pos = pos + m_gap.end() if m_gap else n
    return "".join(chars)


def mask_for_lexical_scan(text: str) -> str:
    """Mask YAML frontmatter, fenced/inline code, HTML/links, > blockquotes, and “…”/「…」/『…』."""
    masked = _mask_frontmatter_and_code(text)
    masked = _mask_blockquotes(masked)
    masked = _mask_html_and_links(masked)
    masked = _mask_quoted_pairs(masked, {"“": "”", "「": "」", "『": "』"})
    return masked


def mask_for_attribution_scan(text: str) -> str:
    """Mask frontmatter/code/blockquotes/quotes, while preserving citations (…) / （…） / [EV-…]."""
    masked = _mask_frontmatter_and_code(text)
    masked = _mask_blockquotes(masked)
    masked = _mask_quoted_pairs(masked, {"“": "”", "「": "」", "『": "』"})
    return masked


def mask_for_prose_structure(text: str) -> str:
    """Mask YAML frontmatter and code spans/fences only (keeps prose, quotes, headings aligned)."""
    return _mask_frontmatter_and_code(text)


def load_workspace_blacklist(workspace: Path | None) -> list[str]:
    if not workspace:
        return []
    path = workspace / "architecture" / "forbidden_phrases.txt"
    if not path.exists():
        return []
    phrases = []
    for ln in path.read_text(encoding="utf-8", errors="ignore").splitlines():
        s = ln.strip()
        if s and not s.startswith("#"):
            phrases.append(s)
    return phrases


def _count_em_dashes_in_masked(text: str) -> int:
    return mask_for_lexical_scan(text).count("——")


def get_style_anchor_em_dash_rate(workspace: Path | None) -> float | None:
    """Return em-dash density per 1k CJK chars in architecture/style_anchor.md, if present."""
    if not workspace:
        return None
    anchor_path = workspace / "architecture" / "style_anchor.md"
    if not anchor_path.exists():
        return None
    raw = anchor_path.read_text(encoding="utf-8", errors="ignore")
    masked = mask_for_lexical_scan(raw)
    cjk = count_cjk(mask_for_prose_structure(raw))
    if cjk <= 0:
        return None
    return round(masked.count("——") / (cjk / 1000.0), 3)


def _find_protected_ranges(text: str) -> list[tuple[int, int]]:
    """Return sorted non-overlapping ranges for YAML, fenced code, inline code, links, HTML tags."""
    ranges: list[tuple[int, int]] = []
    n = len(text)

    # 1. YAML frontmatter
    m_yaml = YAML_FRONTMATTER_RE.match(text)
    if m_yaml:
        ranges.append((m_yaml.start(), m_yaml.end()))

    # 2. Fenced code blocks
    pos = 0
    fence_char = ""
    fence_len = 0
    fence_start = -1
    for line in text.splitlines(keepends=True):
        stripped_end = line.rstrip("\r\n")
        if fence_len == 0:
            m_open = FENCE_OPEN_RE.match(stripped_end)
            if m_open:
                fs = m_open.group(2)
                fence_char = fs[0]
                fence_len = len(fs)
                fence_start = pos
        else:
            m_close = re.match(
                rf"^[ \t]*{re.escape(fence_char)}{{{fence_len},}}[ \t]*$",
                stripped_end,
            )
            if m_close:
                ranges.append((fence_start, pos + len(line)))
                fence_len = 0
                fence_char = ""
                fence_start = -1
        pos += len(line)
    if fence_len > 0 and fence_start >= 0:
        ranges.append((fence_start, n))

    # Merge ranges helper
    def _merge(rs: list[tuple[int, int]]) -> list[tuple[int, int]]:
        if not rs:
            return []
        rs_sorted = sorted(rs)
        merged = [rs_sorted[0]]
        for s, e in rs_sorted[1:]:
            ps, pe = merged[-1]
            if s <= pe:
                merged[-1] = (ps, max(pe, e))
            else:
                merged.append((s, e))
        return merged

    merged = _merge(ranges)

    # Helper to iterate unprotected gaps
    def _unprotected_gaps(base_ranges: list[tuple[int, int]]) -> list[tuple[int, int]]:
        gaps = []
        cursor = 0
        for s, e in base_ranges:
            if cursor < s:
                gaps.append((cursor, s))
            cursor = max(cursor, e)
        if cursor < n:
            gaps.append((cursor, n))
        return gaps

    # 3. Inline code spans inside unprotected gaps
    extra: list[tuple[int, int]] = []
    for gs, ge in _unprotected_gaps(merged):
        i = gs
        while i < ge:
            if text[i] == "`":
                j = i
                while j < ge and text[j] == "`":
                    j += 1
                tick_len = j - i
                close_pat = "`" * tick_len
                k = j
                found = -1
                while k <= ge - tick_len:
                    if text[k] == "\n" and k + 1 < ge and text[k + 1] == "\n":
                        break
                    if text[k : k + tick_len] == close_pat:
                        after = k + tick_len
                        if after >= ge or text[after] != "`":
                            found = after
                            break
                        while k < ge and text[k] == "`":
                            k += 1
                        continue
                    k += 1
                if found != -1:
                    extra.append((i, found))
                    i = found
                    continue
                i = j
                continue
            i += 1
    merged = _merge(merged + extra)

    # 4. HTML comments/tags, Markdown links, reference definitions, autolinks, URLs
    extra = []
    for gs, ge in _unprotected_gaps(merged):
        chunk = text[gs:ge]
        for m in PROTECT_NON_PROSE_RE.finditer(chunk):
            extra.append((gs + m.start(), gs + m.end()))
    merged = _merge(merged + extra)
    return merged


def _convert_quotes_on_line(
    line_chars: list[str],
    protected_mask: list[bool],
    line_offset: int,
    full_text: str,
) -> tuple[list[tuple[int, int, str]], int]:
    """Find straight ASCII double/single quote pairs wrapping CJK on a line.

    Returns (replacements_as_(abs_start, abs_end, new_str), unmatched_count).
    """
    n = len(line_chars)
    # Build line view where protected bytes remain addressable via mask
    replacements: list[tuple[int, int, str]] = []
    unmatched = 0

    for quote_char, open_cjk, close_cjk in (('"', "“", "”"), ("'", "‘", "’")):
        positions: list[int] = []
        for idx in range(n):
            if protected_mask[line_offset + idx]:
                continue
            if line_chars[idx] != quote_char:
                continue
            if idx > 0 and line_chars[idx - 1] == "\\":
                continue
            if quote_char == "'":
                # Skip English apostrophes (e.g. Weber's, don't, O'Connor)
                prev_ch = line_chars[idx - 1] if idx > 0 else ""
                next_ch = line_chars[idx + 1] if idx + 1 < n else ""
                if _WORD_CHAR_RE.match(prev_ch) and _WORD_CHAR_RE.match(next_ch):
                    continue
                # Also skip trailing possessive s' (e.g. Keynes' theory)
                if prev_ch.lower() == "s" and idx >= 2 and _WORD_CHAR_RE.match(line_chars[idx - 2]) and (not next_ch or next_ch.isspace()):
                    continue
            positions.append(idx)

        if len(positions) % 2 == 1:
            unmatched += 1
        for k in range(0, len(positions) - 1, 2):
            p_open, p_close = positions[k], positions[k + 1]
            inner_chars = [
                line_chars[m]
                for m in range(p_open + 1, p_close)
                if not protected_mask[line_offset + m]
            ]
            if any(CJK_RE.match(ch) for ch in inner_chars):
                replacements.append((line_offset + p_open, line_offset + p_open + 1, open_cjk))
                replacements.append((line_offset + p_close, line_offset + p_close + 1, close_cjk))
    return replacements, unmatched


def fix_straight_quotes(text: str) -> tuple[str, dict[str, Any]]:
    """Safely convert straight ASCII \"...\" / '...' wrapping CJK characters to “…” / ‘…’.

    Preserves YAML frontmatter, fenced code, inline code, Markdown links, URLs, and HTML tags.
    """
    n = len(text)
    protected_ranges = _find_protected_ranges(text)
    protected_mask = [False] * n
    for s, e in protected_ranges:
        for i in range(s, e):
            protected_mask[i] = True

    chars = list(text)
    all_reps: list[tuple[int, int, str]] = []
    double_pairs = 0
    single_pairs = 0
    unmatched = 0
    hit_lines: list[dict[str, Any]] = []

    offset = 0
    for line_no, line in enumerate(text.splitlines(keepends=True), start=1):
        nl_len = 2 if line.endswith("\r\n") else (1 if line.endswith(("\n", "\r")) else 0)
        body_len = len(line) - nl_len
        line_chars = chars[offset : offset + body_len]
        reps, bad = _convert_quotes_on_line(line_chars, protected_mask, offset, text)
        unmatched += bad
        if reps:
            d_cnt = sum(1 for _, _, ch in reps if ch == "“")
            s_cnt = sum(1 for _, _, ch in reps if ch == "‘")
            double_pairs += d_cnt
            single_pairs += s_cnt
            hit_lines.append(
                {
                    "line": line_no,
                    "pairs": d_cnt + s_cnt,
                    "excerpt": line.rstrip("\r\n").strip()[:80],
                }
            )
            all_reps.extend(reps)
        offset += len(line)

    for s, e, new_ch in all_reps:
        chars[s] = new_ch

    stats = {
        "double_quote_pairs_converted": double_pairs,
        "single_quote_pairs_converted": single_pairs,
        "total_pairs_converted": double_pairs + single_pairs,
        "unmatched_quote_lines": unmatched,
        "lines": hit_lines,
    }
    return "".join(chars), stats


def _extract_prose_paragraphs(text: str) -> list[tuple[int, str]]:
    """Return [(start_line_no, joined_paragraph_text)] for non-code/non-heading/non-quote/non-list blocks."""
    masked = mask_for_prose_structure(text)
    blocks: list[tuple[int, str]] = []
    cur: list[str] = []
    cur_start = 0
    cur_skip = False
    for line_no, line in enumerate(masked.splitlines(), start=1):
        raw_s = line.strip()
        if not raw_s:
            if cur and not cur_skip:
                blocks.append((cur_start, "".join(cur)))
            cur, cur_start, cur_skip = [], 0, False
            continue
        is_non_prose = bool(
            HEADING_LINE_RE.match(line)
            or BLOCKQUOTE_LINE_RE.match(line)
            or TABLE_LINE_RE.match(line)
            or LIST_LINE_RE.match(line)
        )
        if not cur:
            cur_start = line_no
            cur_skip = is_non_prose
        elif is_non_prose:
            if not cur_skip and cur:
                blocks.append((cur_start, "".join(cur)))
            cur, cur_start, cur_skip = [], 0, False
            continue
        if not cur_skip:
            cur.append(raw_s)
    if cur and not cur_skip:
        blocks.append((cur_start, "".join(cur)))
    return [(ln, body) for ln, body in blocks if count_cjk(body) > 0]


def _split_sentences(para: str) -> list[str]:
    return [s.strip() for s in SENT_SPLIT_RE.split(para) if count_cjk(s) >= 2]


def _mtld_approx(bigrams: list[str], threshold: float = 0.72, min_len: int = 10) -> int | None:
    if len(bigrams) < min_len * 4:
        return None

    def pass_factors(seq: list[str]) -> float:
        factors, types, count = 0.0, set(), 0
        for tok in seq:
            count += 1
            types.add(tok)
            if count >= min_len and len(types) / count <= threshold:
                factors += 1.0
                types, count = set(), 0
        if count:
            factors += (1.0 - len(types) / count) / (1.0 - threshold)
        return max(factors, 1e-9)

    f = pass_factors(bigrams)
    r = pass_factors(bigrams[::-1])
    return round(len(bigrams) / 2.0 * (1.0 / f + 1.0 / r))


def _sentence_signature(sent: str) -> tuple[int, bool, bool, int]:
    return (
        sent.count("，"),
        ("：" in sent or ":" in sent),
        ("（" in sent or "(" in sent),
        count_cjk(sent) // 15,
    )


def _extract_doc_candidates(text: str, filename: str) -> dict[str, list[dict[str, Any]]]:
    rename: list[dict[str, Any]] = []
    cohesion: list[dict[str, Any]] = []
    colon: list[dict[str, Any]] = []
    iso3: list[dict[str, Any]] = []
    pos_colloc: list[dict[str, Any]] = []

    prose_blocks = _extract_prose_paragraphs(text)
    # 1. Paragraphs >= 100 CJK chars for 同义重命名 closed-label check
    for ln, body in prose_blocks:
        cjk = count_cjk(body)
        if cjk >= 100:
            rename.append({"file": filename, "line": ln, "cjk_chars": cjk, "para": body})

    # 2. Adjacent paragraph transitions
    for idx in range(len(prose_blocks) - 1):
        _, prev_body = prose_blocks[idx]
        next_ln, next_body = prose_blocks[idx + 1]
        prev_sents = _split_sentences(prev_body)
        next_sents = _split_sentences(next_body)
        prev_tail = prev_sents[-1] if prev_sents else prev_body[-60:]
        next_head = next_sents[0] if next_sents else next_body[:60]
        m_conn = LEADING_CONNECTOR_RE.match(next_head)
        cohesion.append(
            {
                "file": filename,
                "line": next_ln,
                "prev_tail": prev_tail,
                "next_head": next_head,
                "leading_connector": m_conn.group(1) if m_conn else None,
            }
        )

    # 3. Non-quote, non-heading, non-list colon sentences
    lexical_masked = mask_for_lexical_scan(text)
    raw_lines = text.splitlines()
    masked_lines = lexical_masked.splitlines()
    for line_no, (raw_ln, m_ln) in enumerate(zip(raw_lines, masked_lines), start=1):
        if (
            not m_ln.strip()
            or HEADING_LINE_RE.match(raw_ln)
            or LIST_LINE_RE.match(raw_ln)
            or BLOCKQUOTE_LINE_RE.match(raw_ln)
            or TABLE_LINE_RE.match(raw_ln)
        ):
            continue
        for m in re.finditer(r"([^：:，。！？\n]{2,30})[：:]([^\n]{2,60})", m_ln):
            before = raw_ln[m.start(1) : m.end(1)].strip()
            after = raw_ln[m.start(2) : m.end(2)].strip()
            if count_cjk(before) >= 1 and count_cjk(after) >= 2:
                colon.append(
                    {
                        "file": filename,
                        "line": line_no,
                        "colon_before": before,
                        "colon_after": after[:60],
                        "sentence": raw_ln.strip()[:140],
                    }
                )

    # 4. Adjacent 3-sentence isomorphic triplets
    for ln, body in prose_blocks:
        sents = [s for s in _split_sentences(body) if count_cjk(s) >= 10]
        for i in range(len(sents) - 2):
            trio = sents[i : i + 3]
            sigs = [_sentence_signature(s) for s in trio]
            lens = [count_cjk(s) for s in trio]
            same_sig = all(sg == sigs[0] for sg in sigs) and sigs[0][0] >= 1
            same_lead = (
                len(trio[0]) >= 2
                and len(trio[1]) >= 2
                and len(trio[2]) >= 2
                and trio[0][:2] == trio[1][:2] == trio[2][:2]
                and count_cjk(trio[0][:2]) == 2
            )
            tight_len = (max(lens) - min(lens) <= 8) and min(sigs[k][0] for k in range(3)) >= 1
            if same_sig or same_lead or tight_len:
                cue = (
                    "identical_signature"
                    if same_sig
                    else ("identical_lead_bigram" if same_lead else "parallel_length_and_clauses")
                )
                iso3.append(
                    {
                        "file": filename,
                        "line": ln,
                        "cue": cue,
                        "cjk_lengths": lens,
                        "sents": trio,
                    }
                )

    # 5. POS collocation candidates: verb + objA + 和/与/及/以及 + objB
    for line_no, (raw_ln, m_ln) in enumerate(zip(raw_lines, masked_lines), start=1):
        if (
            not m_ln.strip()
            or HEADING_LINE_RE.match(raw_ln)
            or BLOCKQUOTE_LINE_RE.match(raw_ln)
            or TABLE_LINE_RE.match(raw_ln)
        ):
            continue
        for m in POS_COLLOC_RE.finditer(m_ln):
            obj_a = m.group("obj_a").strip()
            obj_b = m.group("obj_b").strip()
            # Filter out noise where objects lack CJK substance or look like clause boundaries
            if count_cjk(obj_a) < 2 or count_cjk(obj_b) < 2:
                continue
            if any(bad in obj_a for bad in ("不", "却", "则", "但", "而", "是")):
                if len(obj_a) > 6:
                    continue
            pos_colloc.append(
                {
                    "file": filename,
                    "line": line_no,
                    "verb": m.group("verb"),
                    "obj_a": obj_a,
                    "conj": m.group("conj"),
                    "obj_b": obj_b,
                    "span": raw_ln[m.start() : m.end()],
                    "sentence": raw_ln.strip()[:140],
                }
            )

    return {
        "paragraphs_for_renaming": rename,
        "paragraph_transitions": cohesion,
        "colon_sentences": colon,
        "isomorphic_triplets": iso3,
        "pos_collocation_candidates": pos_colloc,
    }


def _cap_candidates(all_c: dict[str, list[dict[str, Any]]]) -> dict[str, Any]:
    meta: dict[str, Any] = {}
    truncated: dict[str, int] = {}
    out: dict[str, Any] = {}
    total_kept = 0
    for key, cap in CAND_CAPS.items():
        items = all_c[key]
        meta[f"n_{key}"] = len(items)
        if len(items) > cap:
            truncated[key] = cap
            step = len(items) / cap
            items = [items[int(i * step)] for i in range(cap)]
        out[key] = items
        total_kept += len(items)
    meta["n_candidates"] = total_kept
    meta["truncated"] = truncated or False
    out["meta"] = meta
    return out


def _scan_tier_a(
    raw_text: str,
    masked_text: str,
    filename: str,
    custom_phrases: list[str],
) -> list[dict[str, Any]]:
    hits: list[dict[str, Any]] = []
    seen_spans: set[tuple[int, int]] = set()
    phrase_specs: list[tuple[str, str]] = []
    seen_phrases: set[str] = set()

    for p in TIER_A_CLICHES:
        if p not in seen_phrases:
            phrase_specs.append((p, "cliche"))
            seen_phrases.add(p)
    for p in TIER_A_COLLOQUIAL_BUZZWORDS:
        if p not in seen_phrases:
            phrase_specs.append((p, "colloquial_or_buzzword"))
            seen_phrases.add(p)
    for p in custom_phrases:
        if p not in seen_phrases:
            phrase_specs.append((p, "workspace_forbidden"))
            seen_phrases.add(p)

    # Match longer phrases first so sub-phrases don't double-count the same span
    phrase_specs.sort(key=lambda item: -len(item[0]))
    for phrase, cat in phrase_specs:
        start = 0
        while True:
            idx = masked_text.find(phrase, start)
            if idx == -1:
                break
            end = idx + len(phrase)
            if not any(s <= idx and end <= e for s, e in seen_spans):
                seen_spans.add((idx, end))
                hits.append(
                    {
                        "file": filename,
                        "line": _line_number_at(masked_text, idx),
                        "phrase": phrase,
                        "category": cat,
                        "context": _excerpt_around(raw_text, idx, end, pad=16),
                    }
                )
            start = end
    hits.sort(key=lambda h: (h["line"], h["phrase"]))
    return hits


def _scan_tier_b_doc(
    raw_text: str,
    lexical_masked: str,
    attribution_masked: str,
    filename: str,
) -> dict[str, list[dict[str, Any]]]:
    found: dict[str, list[dict[str, Any]]] = {rid: [] for rid in TIER_B_META}

    # Standard regex rules on lexical_masked
    for rid, rx in TIER_B_REGEX.items():
        if rid == "B09_CONCLUSION_COLON":
            # Explicitly exclude heading lines
            offset = 0
            for line_no, (raw_ln, m_ln) in enumerate(
                zip(raw_text.splitlines(keepends=True), lexical_masked.splitlines(keepends=True)),
                start=1,
            ):
                if not HEADING_LINE_RE.match(raw_ln):
                    for m in rx.finditer(m_ln):
                        found[rid].append(
                            {
                                "file": filename,
                                "line": line_no,
                                "match": raw_ln[m.start() : m.end()],
                                "context": _excerpt_around(raw_ln.rstrip("\r\n"), m.start(), m.end(), pad=16),
                            }
                        )
                offset += len(raw_ln)
        else:
            for m in rx.finditer(lexical_masked):
                found[rid].append(
                    {
                        "file": filename,
                        "line": _line_number_at(lexical_masked, m.start()),
                        "match": m.group(0).replace("\n", " "),
                        "context": _excerpt_around(raw_text, m.start(), m.end(), pad=16),
                    }
                )

    # B05_VAGUE_ATTRIBUTION (requires checking citation overlap within +-25 chars in same paragraph)
    for m in B05_TRIGGER_RE.finditer(attribution_masked):
        para_start = attribution_masked.rfind("\n\n", 0, m.start())
        para_start = 0 if para_start == -1 else para_start + 2
        para_end = attribution_masked.find("\n\n", m.end())
        para_end = len(attribution_masked) if para_end == -1 else para_end
        win_start = max(para_start, m.start() - 25)
        win_end = min(para_end, m.end() + 25)
        para_text = attribution_masked[para_start:para_end]
        rel_win_start = win_start - para_start
        rel_win_end = win_end - para_start
        has_citation = any(
            not (cm.end() <= rel_win_start or cm.start() >= rel_win_end)
            for cm in NEARBY_CITATION_RE.finditer(para_text)
        )
        if not has_citation:
            found["B05_VAGUE_ATTRIBUTION"].append(
                {
                    "file": filename,
                    "line": _line_number_at(attribution_masked, m.start()),
                    "match": m.group(0),
                    "context": _excerpt_around(raw_text, m.start(), m.end(), pad=22),
                }
            )

    # B07_DE_CHAIN_OVERLOAD: clause >= 4 的 or unpunctuated CJK clause > 55 CJK chars
    for line_no, (raw_ln, m_ln) in enumerate(
        zip(raw_text.splitlines(), lexical_masked.splitlines()), start=1
    ):
        if (
            not m_ln.strip()
            or HEADING_LINE_RE.match(raw_ln)
            or TABLE_LINE_RE.match(raw_ln)
            or BLOCKQUOTE_LINE_RE.match(raw_ln)
        ):
            continue
        for clause_m in CLAUSE_SPLIT_RE.split(m_ln):
            c = clause_m.strip()
            if not c:
                continue
            de_cnt = c.count("的")
            cjk_len = count_cjk(c)
            if de_cnt >= 4 or cjk_len > 55:
                reason = f"的×{de_cnt}" if de_cnt >= 4 else f"无标点{cjk_len}字"
                found["B07_DE_CHAIN_OVERLOAD"].append(
                    {
                        "file": filename,
                        "line": line_no,
                        "match": c[:40] + ("…" if len(c) > 40 else ""),
                        "reason": reason,
                        "context": c[:60],
                    }
                )

    return found


def _compute_scores(
    tier_a_count: int,
    tier_a_per_1k: float,
    tier_b: dict[str, dict[str, Any]],
    tier_f: dict[str, Any],
) -> tuple[int, dict[str, int]]:
    """Compute transparent 0..100 score and 4 subscores.

    Tier C telemetry metrics (sentence_len_cv, uniform_paragraph_triplets, etc.)
    intentionally have ZERO weight here so they can never cause a score hard-fail.
    """
    # 1. lexical_purity (30%): Tier A cliches/buzzwords + B06 grandiose puffery
    b06 = tier_b["B06_GRANDIOSE_PUFFERY"]
    lex_deduct = min(100.0, tier_a_count * 12.0 + tier_a_per_1k * 6.0)
    if b06["count"] > 0:
        b06_excess = max(0.0, b06["per_1k_chars"] - b06["threshold_per_1k"])
        lex_deduct += min(40.0, b06["count"] * 8.0 + b06_excess * 15.0)
    lexical_purity = max(0, round(100.0 - lex_deduct))

    # 2. syntactic_naturalness (30%): B01, B02, B03, B04, B07 excess over threshold
    syn_deduct = 0.0
    weights = {
        "B01_PUFFERY_CONTRAST": (22.0, 2.0),
        "B02_NOMINALIZATION": (18.0, 0.0),
        "B03_PASSIVE_TRANSLATIONESE": (22.0, 0.0),
        "B04_COPULA_AVOIDANCE": (24.0, 3.0),
        "B07_DE_CHAIN_OVERLOAD": (16.0, 0.0),
    }
    for rid, (excess_w, count_w) in weights.items():
        info = tier_b[rid]
        excess = max(0.0, info["per_1k_chars"] - info["threshold_per_1k"])
        if excess > 0:
            syn_deduct += min(38.0, excess * excess_w + info["count"] * count_w)
    syntactic_naturalness = max(0, round(100.0 - syn_deduct))

    # 3. rhythm_and_propulsion (20%): B08, B09, em_dash excess (if not exempted), straight quotes, extreme semicolons
    rhy_deduct = 0.0
    for rid, ex_w in (("B08_ENUMERATION_PILEUP", 14.0), ("B09_CONCLUSION_COLON", 20.0)):
        info = tier_b[rid]
        excess = max(0.0, info["per_1k_chars"] - info["threshold_per_1k"])
        if excess > 0:
            rhy_deduct += min(35.0, excess * ex_w)
    if tier_f["em_dash_warn"]:
        dash_excess = max(0.0, tier_f["em_dash_per_1k"] - tier_f["em_dash_threshold_per_1k"])
        rhy_deduct += min(30.0, dash_excess * 12.0)
    if tier_f["semicolon_per_1k"] > 3.5:
        rhy_deduct += min(15.0, (tier_f["semicolon_per_1k"] - 3.5) * 5.0)
    if tier_f["straight_quote_cjk_hits"] > 0:
        rhy_deduct += min(25.0, tier_f["straight_quote_cjk_hits"] * 2.0)
    rhythm_and_propulsion = max(0, round(100.0 - rhy_deduct))

    # 4. academic_rigor (20%): B05 vague attribution + bold-lead list lines
    rig_deduct = min(100.0, tier_b["B05_VAGUE_ATTRIBUTION"]["count"] * 25.0)
    rig_deduct += min(60.0, tier_f["bold_lead_list_lines"] * 10.0)
    academic_rigor = max(0, round(100.0 - rig_deduct))

    total = round(
        0.30 * lexical_purity
        + 0.30 * syntactic_naturalness
        + 0.20 * rhythm_and_propulsion
        + 0.20 * academic_rigor
    )
    subscores = {
        "lexical_purity": lexical_purity,
        "syntactic_naturalness": syntactic_naturalness,
        "rhythm_and_propulsion": rhythm_and_propulsion,
        "academic_rigor": academic_rigor,
    }
    return max(0, min(100, total)), subscores


def _audit_docs(
    docs: list[tuple[str, str]],
    workspace: Path | None = None,
    include_candidates: bool = False,
    max_hits: int = 10,
) -> dict[str, Any]:
    custom_phrases = load_workspace_blacklist(workspace)
    anchor_dash_rate = get_style_anchor_em_dash_rate(workspace)

    total_cjk = 0
    tier_a_hits: list[dict[str, Any]] = []
    tier_b_hits_raw: dict[str, list[dict[str, Any]]] = {rid: [] for rid in TIER_B_META}

    em_dash_count = 0
    semicolon_count = 0
    straight_quote_hits = 0
    straight_quote_examples: list[dict[str, Any]] = []
    bold_lead_lines = 0
    bold_lead_examples: list[dict[str, Any]] = []

    sent_lens: list[int] = []
    ultra_long_count = 0
    ultra_long_examples: list[dict[str, Any]] = []
    short_breath_count = 0
    uniform_triplets = 0
    connector_count = 0
    all_bigrams: list[str] = []

    x_ordinal_headings = 0
    x_meaning_markers = 0
    x_body_questions = 0

    cand_acc: dict[str, list[dict[str, Any]]] = {k: [] for k in CAND_CAPS}

    for filename, raw_text in docs:
        prose_masked = mask_for_prose_structure(raw_text)
        lexical_masked = mask_for_lexical_scan(raw_text)
        attribution_masked = mask_for_attribution_scan(raw_text)

        total_cjk += count_cjk(prose_masked)

        # Tier A
        tier_a_hits.extend(_scan_tier_a(raw_text, lexical_masked, filename, custom_phrases))

        # Tier B
        doc_b = _scan_tier_b_doc(raw_text, lexical_masked, attribution_masked, filename)
        for rid, items in doc_b.items():
            tier_b_hits_raw[rid].extend(items)

        # Tier F fingerprints
        em_dash_count += lexical_masked.count("——")
        semicolon_count += lexical_masked.count("；")

        _, q_stats = fix_straight_quotes(raw_text)
        straight_quote_hits += q_stats["total_pairs_converted"]
        for item in q_stats["lines"]:
            straight_quote_examples.append(
                {"file": filename, "line": item["line"], "pairs": item["pairs"], "excerpt": item["excerpt"]}
            )

        for line_no, m_ln in enumerate(lexical_masked.splitlines(), start=1):
            if BOLD_LEAD_LIST_RE.match(m_ln):
                bold_lead_lines += 1
                bold_lead_examples.append(
                    {"file": filename, "line": line_no, "excerpt": m_ln.strip()[:80]}
                )

        # Tier C telemetry
        connector_count += len(CONNECTOR_RE.findall(lexical_masked))
        prose_blocks = _extract_prose_paragraphs(raw_text)
        para_lens: list[int] = []
        for ln, body in prose_blocks:
            p_cjk = count_cjk(body)
            if p_cjk >= 30:
                para_lens.append(p_cjk)
            # Bigrams for MTLD approximation
            only_cjk = "".join(CJK_RE.findall(body))
            if len(only_cjk) >= 2:
                all_bigrams.extend(only_cjk[i : i + 2] for i in range(len(only_cjk) - 1))
            # Sentence metrics
            for raw_s in re.findall(r"[^。！？!?]+[。！？!?]?", body):
                s_cjk = count_cjk(raw_s)
                if s_cjk < 2:
                    continue
                sent_lens.append(s_cjk)
                if s_cjk > 90:
                    ultra_long_count += 1
                    ultra_long_examples.append(
                        {
                            "file": filename,
                            "line": ln,
                            "cjk_chars": s_cjk,
                            "excerpt": raw_s.strip()[:60] + ("…" if len(raw_s.strip()) > 60 else ""),
                        }
                    )
                elif s_cjk <= 18:
                    short_breath_count += 1
                if raw_s.rstrip().endswith(("？", "?")):
                    x_body_questions += 1

        # Uniform paragraph triplets (3 consecutive prose paragraphs >= 30 CJK chars within +-15 CJK chars)
        for i in range(len(para_lens) - 2):
            window = para_lens[i : i + 3]
            if max(window) - min(window) <= 15:
                uniform_triplets += 1

        # X-tier protected notes
        for ln_txt in prose_masked.splitlines():
            if X_ORDINAL_HEADING_RE.match(ln_txt):
                x_ordinal_headings += 1
        x_meaning_markers += len(X_MEANING_MARKER_RE.findall(lexical_masked))

        # Optional semantic candidates
        if include_candidates:
            doc_c = _extract_doc_candidates(raw_text, filename)
            for k in CAND_CAPS:
                cand_acc[k].extend(doc_c[k])

    kk = total_cjk / 1000.0 if total_cjk > 0 else 1.0

    # Assemble Tier A
    by_phrase = dict(Counter(h["phrase"] for h in tier_a_hits).most_common())
    tier_a_obj = {
        "count": len(tier_a_hits),
        "per_1k_chars": round(len(tier_a_hits) / kk, 3) if total_cjk > 0 else 0.0,
        "by_phrase": by_phrase,
        "hits": tier_a_hits[:max_hits],
        "total_hits_recorded": len(tier_a_hits),
    }

    # Assemble Tier B
    tier_b_obj: dict[str, dict[str, Any]] = {}
    for rid, (label, th, advice) in TIER_B_META.items():
        items = tier_b_hits_raw[rid]
        per_1k = round(len(items) / kk, 3) if total_cjk > 0 else 0.0
        exceeded = (len(items) > 0) and (per_1k > th)
        tier_b_obj[rid] = {
            "label": label,
            "count": len(items),
            "per_1k_chars": per_1k,
            "threshold_per_1k": th,
            "exceeded": exceeded,
            "advice": advice,
            "examples": items[:max_hits],
        }

    # Assemble Tier F
    em_dash_per_1k = round(em_dash_count / kk, 3) if total_cjk > 0 else 0.0
    semicolon_per_1k = round(semicolon_count / kk, 3) if total_cjk > 0 else 0.0
    em_dash_exempted = bool(anchor_dash_rate is not None and anchor_dash_rate > 2.0)
    tier_f_obj = {
        "em_dash_count": em_dash_count,
        "em_dash_per_1k": em_dash_per_1k,
        "em_dash_threshold_per_1k": 2.0,
        "style_anchor_found": anchor_dash_rate is not None,
        "style_anchor_em_dash_per_1k": anchor_dash_rate,
        "em_dash_exempted": em_dash_exempted,
        "em_dash_warn": bool(em_dash_per_1k > 2.0 and not em_dash_exempted),
        "semicolon_count": semicolon_count,
        "semicolon_per_1k": semicolon_per_1k,
        "straight_quote_cjk_hits": straight_quote_hits,
        "straight_quote_cjk_examples": straight_quote_examples[:max_hits],
        "bold_lead_list_lines": bold_lead_lines,
        "bold_lead_list_examples": bold_lead_examples[:max_hits],
    }

    # Assemble Tier C telemetry
    sent_count = len(sent_lens)
    sent_mean = round(statistics.mean(sent_lens), 2) if sent_lens else 0.0
    sent_cv = (
        round(statistics.pstdev(sent_lens) / sent_mean, 3)
        if sent_count >= 2 and sent_mean > 0
        else 0.0
    )
    tier_c_obj = {
        "sentence_count": sent_count,
        "sentence_len_mean": sent_mean,
        "sentence_len_cv": sent_cv,
        "ultra_long_sentences_gt90": ultra_long_count,
        "ultra_long_sentence_examples": ultra_long_examples[:max_hits],
        "short_breath_sentences_le18": short_breath_count,
        "uniform_paragraph_triplets": uniform_triplets,
        "connector_per_1k": round(connector_count / kk, 3) if total_cjk > 0 else 0.0,
        "mtld_approx": _mtld_approx(all_bigrams),
    }

    # X-tier protected notes
    x_notes = {
        "ordinal_headings": x_ordinal_headings,
        "substantive_meaning_markers": x_meaning_markers,
        "body_research_questions": x_body_questions,
        "note": "以上 X 级特征经实证检验属学术常见写法，不计为 AI 腔，切勿机械删除。",
    }

    score, subscores = _compute_scores(
        tier_a_obj["count"], tier_a_obj["per_1k_chars"], tier_b_obj, tier_f_obj
    )

    result: dict[str, Any] = {
        "files": [f for f, _ in docs],
        "file_count": len(docs),
        "cjk_chars": total_cjk,
        "small_sample": total_cjk < 500,
        "score": score,
        "subscores": subscores,
        "tier_a_hard_hits": tier_a_obj,
        "tier_b_style_hits": tier_b_obj,
        "tier_f_fingerprints": tier_f_obj,
        "tier_c_distribution": tier_c_obj,
        "x_tier_protected_notes": x_notes,
    }
    if include_candidates:
        result["semantic_candidates"] = _cap_candidates(cand_acc)
    return result


def audit_text(
    text: str,
    filename: str = "<string>",
    workspace: Path | None = None,
    include_candidates: bool = False,
    max_hits: int = 10,
) -> dict[str, Any]:
    return _audit_docs(
        [(filename, text)],
        workspace=workspace,
        include_candidates=include_candidates,
        max_hits=max_hits,
    )


def audit_path(
    target: Path,
    workspace: Path | None = None,
    include_candidates: bool = False,
    max_hits: int = 10,
) -> dict[str, Any]:
    docs: list[tuple[str, str]] = []
    if target.is_file():
        docs.append((target.name, target.read_text(encoding="utf-8", errors="ignore")))
    else:
        for f in sorted(target.rglob("*")):
            if not f.is_file() or f.suffix.lower() not in EXTS:
                continue
            rel = f.relative_to(target)
            if any(part.startswith((".", "_")) for part in rel.parts):
                continue
            docs.append((str(rel), f.read_text(encoding="utf-8", errors="ignore")))
    if not docs:
        raise FileNotFoundError(f"未在 {target} 找到 .md/.txt 文件")
    return _audit_docs(
        docs,
        workspace=workspace,
        include_candidates=include_candidates,
        max_hits=max_hits,
    )


def _extract_info_tokens(text: str) -> dict[str, Counter[str]]:
    """Extract verifiable anchors (years, percentages, numbers, citations) for conservation auditing."""
    # Exclude YAML frontmatter and code fences/inline code so formatting metadata isn't treated as prose facts.
    cleaned = mask_for_prose_structure(text)

    ev_ids: Counter[str] = Counter()
    ev_spans: list[tuple[int, int]] = []
    for m in EV_TAG_RE.finditer(cleaned):
        ev_spans.append((m.start(), m.end()))
        for eid in EV_ID_RE.findall(m.group(0)):
            ev_ids[eid] += 1

    # Blank out EV tags before extracting author-year and numeric tokens
    chars = list(cleaned)
    for s, e in ev_spans:
        for i in range(s, e):
            if chars[i] != "\n":
                chars[i] = " "
    no_ev = "".join(chars)

    author_year: Counter[str] = Counter()
    for rx in (CN_PAREN_CIT_RE, EN_PAREN_CIT_RE):
        for m in rx.finditer(no_ev):
            inner = m.group(1).strip()
            if not CIT_YEAR_RE.search(inner):
                continue
            # Split compound citations on semicolons so rearranging them won't cause false positives
            parts = [p.strip() for p in re.split(r"[；;]", inner) if p.strip()]
            for part in parts:
                if CIT_YEAR_RE.search(part):
                    norm = re.sub(r"\s+", "", part).replace(",", "，")
                    author_year[norm] += 1

    # Percentages
    percentages: Counter[str] = Counter()
    consumed: list[tuple[int, int]] = []
    for m in PCT_TOKEN_RE.finditer(no_ev):
        tok = re.sub(r"\s+", "", m.group(0)).replace("％", "%")
        percentages[tok] += 1
        consumed.append((m.start(), m.end()))

    # Years
    years: Counter[str] = Counter()
    for m in YEAR_TOKEN_RE.finditer(no_ev):
        if any(s <= m.start() and m.end() <= e for s, e in consumed):
            continue
        raw_y = m.group(1)
        years[raw_y] += 1
        consumed.append((m.start(), m.end()))

    # Numbers (comma numbers, decimals, numbers with units, remaining >=2-digit integers)
    numbers: Counter[str] = Counter()
    for rx in (COMMA_NUM_RE, UNIT_NUM_RE, DECIMAL_NUM_RE, INT_TOKEN_RE):
        for m in rx.finditer(no_ev):
            if any(not (m.end() <= s or m.start() >= e) for s, e in consumed):
                continue
            # Ignore markdown ordered list numbers at start of line
            line_start = no_ev.rfind("\n", 0, m.start()) + 1
            if re.fullmatch(r"\s*", no_ev[line_start : m.start()]) and no_ev[m.end() : m.end() + 1] in (".", "、", ")"):
                continue
            norm = m.group(0).replace(",", "").strip()
            numbers[norm] += 1
            consumed.append((m.start(), m.end()))

    return {
        "years": years,
        "percentages": percentages,
        "numbers": numbers,
        "citations_author_year": author_year,
        "citations_ev": ev_ids,
    }


def _counter_diff(before: Counter[str], after: Counter[str]) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    missing = []
    for tok, b_cnt in sorted(before.items()):
        a_cnt = after.get(tok, 0)
        if a_cnt == 0:
            missing.append({"token": tok, "before": b_cnt, "after": 0})
        elif a_cnt < b_cnt:
            missing.append({"token": tok, "before": b_cnt, "after": a_cnt})
    added = []
    for tok, a_cnt in sorted(after.items()):
        b_cnt = before.get(tok, 0)
        if a_cnt > b_cnt:
            added.append({"token": tok, "before": b_cnt, "after": a_cnt})
    return missing, added


def compare_texts(
    before_text: str,
    after_text: str,
    before_name: str = "before.md",
    after_name: str = "after.md",
    workspace: Path | None = None,
) -> dict[str, Any]:
    b_res = audit_text(before_text, filename=before_name, workspace=workspace, max_hits=10)
    a_res = audit_text(after_text, filename=after_name, workspace=workspace, max_hits=10)

    b_tok = _extract_info_tokens(before_text)
    a_tok = _extract_info_tokens(after_text)

    # For years, allow "2020年" to match "2020" by checking bare 4-digit year fallback as well
    def _year_diff(bc: Counter[str], ac: Counter[str]) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
        b_norm = Counter(re.sub(r"年$", "", k) for k in bc.elements())
        a_norm = Counter(re.sub(r"年$", "", k) for k in ac.elements())
        return _counter_diff(b_norm, a_norm)

    miss_years, add_years = _year_diff(b_tok["years"], a_tok["years"])
    miss_pct, add_pct = _counter_diff(b_tok["percentages"], a_tok["percentages"])
    miss_num, add_num = _counter_diff(b_tok["numbers"], a_tok["numbers"])
    miss_cit_ay, add_cit_ay = _counter_diff(
        b_tok["citations_author_year"], a_tok["citations_author_year"]
    )
    miss_cit_ev, add_cit_ev = _counter_diff(b_tok["citations_ev"], a_tok["citations_ev"])

    total_disappeared = sum(
        1
        for group in (miss_years, miss_pct, miss_num, miss_cit_ay, miss_cit_ev)
        for item in group
        if item["after"] == 0
    )
    total_decreased = sum(
        1
        for group in (miss_years, miss_pct, miss_num, miss_cit_ay, miss_cit_ev)
        for item in group
        if item["after"] > 0
    )

    tier_b_deltas = {}
    for rid in TIER_B_META:
        bi = b_res["tier_b_style_hits"][rid]
        ai = a_res["tier_b_style_hits"][rid]
        tier_b_deltas[rid] = {
            "count_delta": ai["count"] - bi["count"],
            "per_1k_delta": round(ai["per_1k_chars"] - bi["per_1k_chars"], 3),
        }

    deltas = {
        "cjk_chars": a_res["cjk_chars"] - b_res["cjk_chars"],
        "score": a_res["score"] - b_res["score"],
        "subscores": {
            k: a_res["subscores"][k] - b_res["subscores"][k] for k in b_res["subscores"]
        },
        "tier_a_count": a_res["tier_a_hard_hits"]["count"] - b_res["tier_a_hard_hits"]["count"],
        "tier_b": tier_b_deltas,
        "em_dash_per_1k": round(
            a_res["tier_f_fingerprints"]["em_dash_per_1k"]
            - b_res["tier_f_fingerprints"]["em_dash_per_1k"],
            3,
        ),
        "semicolon_per_1k": round(
            a_res["tier_f_fingerprints"]["semicolon_per_1k"]
            - b_res["tier_f_fingerprints"]["semicolon_per_1k"],
            3,
        ),
        "straight_quote_cjk_hits": (
            a_res["tier_f_fingerprints"]["straight_quote_cjk_hits"]
            - b_res["tier_f_fingerprints"]["straight_quote_cjk_hits"]
        ),
        "bold_lead_list_lines": (
            a_res["tier_f_fingerprints"]["bold_lead_list_lines"]
            - b_res["tier_f_fingerprints"]["bold_lead_list_lines"]
        ),
    }

    conservation = {
        "conservation_ok": total_disappeared == 0 and total_decreased == 0,
        "total_disappeared": total_disappeared,
        "total_decreased": total_decreased,
        "missing_years": miss_years,
        "missing_percentages": miss_pct,
        "missing_numbers": miss_num,
        "missing_citations_author_year": miss_cit_ay,
        "missing_citations_ev": miss_cit_ev,
        "added_years": add_years,
        "added_percentages": add_pct,
        "added_numbers": add_num,
        "added_citations_author_year": add_cit_ay,
        "added_citations_ev": add_cit_ev,
    }

    return {
        "before_file": before_name,
        "after_file": after_name,
        "before": b_res,
        "after": a_res,
        "deltas": deltas,
        "information_conservation": conservation,
    }


def _arrow(b: float | int, a: float | int, better: str = "low") -> str:
    if b == a:
        return "→"
    if better == "low":
        return "↓(改善)" if a < b else "↑(恶化)"
    if better == "high":
        return "↑(改善)" if a > b else "↓(恶化)"
    return "↑" if a > b else "↓"


def format_report(r: dict[str, Any], max_hits: int = 10) -> str:
    out = [
        f"中文学术文本去 AI 腔审计报告 | 文件: {r['file_count']} | 纯汉字: {r['cjk_chars']} | 综合分: {r['score']}/100",
    ]
    ss = r["subscores"]
    out.append(
        f"分项得分：词汇纯净 {ss['lexical_purity']} | 句法自然 {ss['syntactic_naturalness']} | "
        f"节奏推进 {ss['rhythm_and_propulsion']} | 学术严谨 {ss['academic_rigor']}"
    )
    if r["small_sample"]:
        out.append("提示：纯汉字不足 500 字，密度指标仅供参考。")
    out.append("")

    # Tier A
    ta = r["tier_a_hard_hits"]
    out.append(f"[Tier A 硬红线] 命中 {ta['count']} 处（{ta['per_1k_chars']}/千字，已豁免引文与 > 引用块）")
    for h in ta["hits"][:max_hits]:
        out.append(f"  - {h['file']}:L{h['line']} [{h['category']}] '{h['phrase']}'  {h['context']}")
    out.append("")

    # Tier B
    out.append("[Tier B 风格病灶]")
    for rid, info in r["tier_b_style_hits"].items():
        flag = "⚠超标" if info["exceeded"] else "正常"
        out.append(
            f"  - {rid} ({info['label']}): {info['count']} 处 | {info['per_1k_chars']}/千字 "
            f"(阈值 {info['threshold_per_1k']}) [{flag}]"
        )
        if info["count"] > 0:
            out.append(f"      改法：{info['advice']}")
            for ex in info["examples"][: min(max_hits, 5)]:
                extra = f" [{ex['reason']}]" if "reason" in ex else ""
                out.append(f"      · {ex['file']}:L{ex['line']}{extra} {ex['match']}")
    out.append("")

    # Tier F
    tf = r["tier_f_fingerprints"]
    dash_note = "（已按 style_anchor.md 豁免）" if tf["em_dash_exempted"] else ("（⚠ > 2.0/千字）" if tf["em_dash_warn"] else "")
    out.append("[Tier F 标点与排版指纹]")
    out.append(f"  - 破折号 ——：{tf['em_dash_count']} 处（{tf['em_dash_per_1k']}/千字）{dash_note}")
    out.append(f"  - 分号 ；：{tf['semicolon_count']} 处（{tf['semicolon_per_1k']}/千字）")
    out.append(f"  - 包裹汉字的直引号：{tf['straight_quote_cjk_hits']} 对（可用 --fix-quotes 自动修复）")
    out.append(f"  - 粗体引导卡片列表行：{tf['bold_lead_list_lines']} 行")
    out.append("")

    # Tier C
    tc = r["tier_c_distribution"]
    out.append("[Tier C 节奏与分布遥测（仅供参考，绝不单独触发硬失败）]")
    out.append(
        f"  - 句数 {tc['sentence_count']} | 均长 {tc['sentence_len_mean']} 字 | 句长 CV {tc['sentence_len_cv']} | "
        f"超长句(>90字) {tc['ultra_long_sentences_gt90']} | 短句(≤18字) {tc['short_breath_sentences_le18']}"
    )
    out.append(
        f"  - 等长连续三段(±15字) {tc['uniform_paragraph_triplets']} 组 | "
        f"显性连接词 {tc['connector_per_1k']}/千字 | MTLD粗估 {tc['mtld_approx']}"
    )
    out.append("")

    # X-tier
    xn = r["x_tier_protected_notes"]
    out.append("[X 级反误伤保护]")
    out.append(
        f"  - 序数小标题 {xn['ordinal_headings']} 处 | 实质「这意味着/表明/说明」{xn['substantive_meaning_markers']} 处 | "
        f"正文研究追问 {xn['body_research_questions']} 处"
    )
    out.append(f"  - {xn['note']}")
    return "\n".join(out)


def _inline_diff_md(a: str, b: str) -> str:
    sm = difflib.SequenceMatcher(None, a, b, autojunk=False)
    parts = []
    for tag, i1, i2, j1, j2 in sm.get_opcodes():
        if tag == "equal":
            parts.append(a[i1:i2])
        elif tag == "delete":
            parts.append(f"<del>{a[i1:i2]}</del>")
        elif tag == "insert":
            parts.append(f"<ins>{b[j1:j2]}</ins>")
        else:
            parts.append(f"<del>{a[i1:i2]}</del><ins>{b[j1:j2]}</ins>")
    return "".join(parts)


def format_compare_report(comp: dict[str, Any], before_text: str = "", after_text: str = "") -> str:
    b, a, d, ic = comp["before"], comp["after"], comp["deltas"], comp["information_conservation"]
    lines = [
        "# 中文社科专著去 AI 腔 · 前后对比与信息守恒报告",
        "",
        f"- 改前：`{comp['before_file']}`（纯汉字 {b['cjk_chars']}，综合分 {b['score']}/100）",
        f"- 改后：`{comp['after_file']}`（纯汉字 {a['cjk_chars']}，综合分 {a['score']}/100，变化 {d['score']:+d}）",
        f"- 字数变化：{d['cjk_chars']:+d} 字",
        "",
        "## 一、核心指标前后对比",
        "",
        "| 指标 | 改前 | 改后 | 变化 |",
        "|---|---:|---:|---|",
        f"| 综合分 | {b['score']} | {a['score']} | {_arrow(b['score'], a['score'], 'high')} |",
        f"| Tier A 硬红线命中 | {b['tier_a_hard_hits']['count']} | {a['tier_a_hard_hits']['count']} | {_arrow(b['tier_a_hard_hits']['count'], a['tier_a_hard_hits']['count'], 'low')} |",
        f"| 破折号/千字 | {b['tier_f_fingerprints']['em_dash_per_1k']} | {a['tier_f_fingerprints']['em_dash_per_1k']} | {_arrow(b['tier_f_fingerprints']['em_dash_per_1k'], a['tier_f_fingerprints']['em_dash_per_1k'], 'low')} |",
        f"| 分号/千字 | {b['tier_f_fingerprints']['semicolon_per_1k']} | {a['tier_f_fingerprints']['semicolon_per_1k']} | {_arrow(b['tier_f_fingerprints']['semicolon_per_1k'], a['tier_f_fingerprints']['semicolon_per_1k'], 'none')} |",
        f"| 汉字直引号 | {b['tier_f_fingerprints']['straight_quote_cjk_hits']} | {a['tier_f_fingerprints']['straight_quote_cjk_hits']} | {_arrow(b['tier_f_fingerprints']['straight_quote_cjk_hits'], a['tier_f_fingerprints']['straight_quote_cjk_hits'], 'low')} |",
        f"| 粗体引导列表行 | {b['tier_f_fingerprints']['bold_lead_list_lines']} | {a['tier_f_fingerprints']['bold_lead_list_lines']} | {_arrow(b['tier_f_fingerprints']['bold_lead_list_lines'], a['tier_f_fingerprints']['bold_lead_list_lines'], 'low')} |",
    ]
    for rid, info in TIER_B_META.items():
        bi = b["tier_b_style_hits"][rid]
        ai = a["tier_b_style_hits"][rid]
        lines.append(
            f"| {rid} ({info[0]}) /千字 | {bi['per_1k_chars']} ({bi['count']}) | {ai['per_1k_chars']} ({ai['count']}) | {_arrow(bi['per_1k_chars'], ai['per_1k_chars'], 'low')} |"
        )
    lines.append("")

    # Information Conservation Audit
    lines.append("## 二、信息守恒审计（数字 / 年份 / 百分比 / 引文）")
    lines.append("")
    if ic["conservation_ok"]:
        lines.append("PASS：改前全部年份、百分比、关键数字与引文锚点在改后稿中均完整保留。")
    else:
        lines.append(
            f"WARN：检测到信息流失风险（完全消失 {ic['total_disappeared']} 项，频次减少 {ic['total_decreased']} 项）。"
        )
        labels = [
            ("missing_citations_ev", "缺失/减少 `[EV-...]` 证据编号"),
            ("missing_citations_author_year", "缺失/减少（作者，年份）引文"),
            ("missing_years", "缺失/减少年份"),
            ("missing_percentages", "缺失/减少百分比"),
            ("missing_numbers", "缺失/减少数字"),
        ]
        for key, label in labels:
            items = ic[key]
            if items:
                lines.append(f"\n### {label}")
                for it in items:
                    status = "完全消失" if it["after"] == 0 else f"减少 {it['before']}→{it['after']}"
                    lines.append(f"- `{it['token']}`（{status}）")

    # Compact added summary
    added_total = sum(
        len(ic[k])
        for k in (
            "added_years",
            "added_percentages",
            "added_numbers",
            "added_citations_author_year",
            "added_citations_ev",
        )
    )
    if added_total:
        lines.append(f"\n新增事实/引文标记共 {added_total} 项（请人工核查均来自 evidence/，严禁模型补写虚构数据）。")

    if before_text and after_text:
        p0 = [p for p in re.split(r"\n\s*\n", before_text) if p.strip()]
        p1 = [p for p in re.split(r"\n\s*\n", after_text) if p.strip()]
        sm = difflib.SequenceMatcher(None, p0, p1, autojunk=False)
        diff_parts = []
        changed = 0
        for tag, i1, i2, j1, j2 in sm.get_opcodes():
            if tag == "equal":
                continue
            changed += 1
            if changed > 30:
                diff_parts.append("……（差异段落较多，已省略后续块）")
                break
            if tag == "delete":
                diff_parts.extend(f"<del>{p}</del>" for p in p0[i1:i2])
            elif tag == "insert":
                diff_parts.extend(f"<ins>{p}</ins>" for p in p1[j1:j2])
            elif tag == "replace":
                for pa, pb in zip(p0[i1:i2], p1[j1:j2]):
                    diff_parts.append(_inline_diff_md(pa, pb))
                for p in p0[i1 + (j2 - j1) : i2]:
                    diff_parts.append(f"<del>{p}</del>")
                for p in p1[j1 + (i2 - i1) : j2]:
                    diff_parts.append(f"<ins>{p}</ins>")
        if diff_parts:
            lines.extend(["", "## 三、改动段落对照（`<del>`删 / `<ins>`增）", ""])
            lines.append("\n\n".join(diff_parts))

    return "\n".join(lines) + "\n"


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Empirical Chinese academic de-AI auditor, quote fixer, and conservation comparator."
    )
    parser.add_argument("target", help="Markdown/text file or directory to audit.")
    parser.add_argument(
        "--workspace",
        default=".",
        help="Book workspace root containing optional architecture/forbidden_phrases.txt and style_anchor.md.",
    )
    parser.add_argument("--json", action="store_true", help="Emit machine-readable JSON output.")
    parser.add_argument(
        "--candidates",
        action="store_true",
        help="Include semantic_candidates (renaming, transitions, colons, iso3, POS collocations) in JSON.",
    )
    parser.add_argument("--out", default="", help="Optional output file path.")
    parser.add_argument(
        "--max-hits",
        type=int,
        default=10,
        help="Maximum example hits listed per rule (default: 10).",
    )
    parser.add_argument(
        "--fix-quotes",
        action="store_true",
        help="Convert straight ASCII \"...\"/'...' wrapping CJK characters to “…”/‘…’ in-place.",
    )
    parser.add_argument(
        "--compare",
        default="",
        help="Path to after.md to run before/after metric deltas and Information Conservation Audit.",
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

    # Mode 1: --fix-quotes
    if args.fix_quotes:
        if not target.is_file():
            msg = "--fix-quotes 仅支持单个文件。"
            print(json.dumps({"error": msg}, ensure_ascii=False) if args.json else f"[ERROR] {msg}", file=sys.stderr)
            return 1
        with target.open("r", encoding="utf-8", newline="") as f:
            orig = f.read()
        fixed, stats = fix_straight_quotes(orig)
        out_path = Path(args.out) if args.out else target
        with out_path.open("w", encoding="utf-8", newline="") as f:
            f.write(fixed)
        payload = {"file": str(out_path), **stats}
        if args.json:
            print(json.dumps(payload, ensure_ascii=False, indent=2))
        else:
            print(
                f"[FIX-QUOTES] {out_path} | 双引号 {stats['double_quote_pairs_converted']} 对 | "
                f"单引号 {stats['single_quote_pairs_converted']} 对 | 奇数未配对行 {stats['unmatched_quote_lines']}"
            )
        return 0

    # Mode 2: --compare
    if args.compare:
        after_path = Path(args.compare)
        if not target.is_file() or not after_path.is_file():
            msg = "--compare 模式要求改前与改后均为有效文件。"
            print(json.dumps({"error": msg}, ensure_ascii=False) if args.json else f"[ERROR] {msg}", file=sys.stderr)
            return 1
        before_text = target.read_text(encoding="utf-8", errors="ignore")
        after_text = after_path.read_text(encoding="utf-8", errors="ignore")
        comp = compare_texts(
            before_text, after_text, before_name=target.name, after_name=after_path.name, workspace=workspace
        )
        if args.json:
            rendered = json.dumps(comp, ensure_ascii=False, indent=2)
        else:
            rendered = format_compare_report(comp, before_text=before_text, after_text=after_text)
        if args.out:
            Path(args.out).write_text(rendered + ("" if rendered.endswith("\n") else "\n"), encoding="utf-8")
            if not args.json:
                ic = comp["information_conservation"]
                print(
                    f"[COMPARE] 报告已写入 {args.out} | 综合分 {comp['before']['score']}→{comp['after']['score']} "
                    f"| 信息守恒: {'PASS' if ic['conservation_ok'] else 'WARN'}"
                )
        else:
            print(rendered)
        return 0

    # Mode 3: Audit (with optional --candidates)
    result = audit_path(
        target,
        workspace=workspace,
        include_candidates=args.candidates,
        max_hits=args.max_hits,
    )
    if args.json or args.candidates:
        rendered = json.dumps(result, ensure_ascii=False, indent=2)
    else:
        rendered = format_report(result, max_hits=args.max_hits)

    if args.out:
        Path(args.out).write_text(rendered + ("" if rendered.endswith("\n") else "\n"), encoding="utf-8")
        if not args.json:
            print(f"[AUDIT] 结果已写入 {args.out} | 纯汉字 {result['cjk_chars']} | 综合分 {result['score']}/100")
    else:
        print(rendered)
    return 0


if __name__ == "__main__":
    sys.exit(main())
