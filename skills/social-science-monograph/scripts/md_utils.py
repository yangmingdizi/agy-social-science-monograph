#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Shared Markdown masking, offset-preserving scanning, and CJK utilities.

Pure Python 3.10+ standard library module shared by monograph auditing,
proofreading, architecture validation, and verification scripts.
"""

from __future__ import annotations

import re

CJK_RE = re.compile(r"[\u4e00-\u9fff]")
YAML_FRONTMATTER_RE = re.compile(
    r"\A---[ \t]*\r?\n.*?\r?\n---[ \t]*(?:\r?\n|\Z)",
    re.S,
)
FENCE_OPEN_RE = re.compile(r"^([ \t]*)(`{3,}|~{3,})")
HR_LINE_RE = re.compile(r"^[ \t]{0,3}(?:(?:-\s*){3,}|(?:\*\s*){3,}|(?:_\s*){3,})$")
HEADING_LINE_RE = re.compile(r"^[ \t]{0,3}#{1,6}[ \t]+")
HEADING_PARSE_RE = re.compile(r"^[ \t]{0,3}(#{1,6})[ \t]+(.+?)[ \t]*$")
SUBHEADING_H3_H6_RE = re.compile(r"^[ \t]{0,3}#{3,6}[ \t]+")
BLOCKQUOTE_LINE_RE = re.compile(r"^[ \t]*>.*$")
TABLE_LINE_RE = re.compile(r"^[ \t]*\|")
LIST_LINE_RE = re.compile(r"^[ \t]*(?:[-*+]|\d+[.)、]|[（(]\d+[)）])[ \t]+")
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

DEFAULT_QUOTE_PAIRS: dict[str, str] = {"“": "”", "「": "」", "『": "』"}
_PARA_GAP_RE = re.compile(r"\r?\n[ \t]*\r?\n")


def _line_ending_len(line: str) -> int:
    if line.endswith("\r\n"):
        return 2
    if line.endswith(("\n", "\r")):
        return 1
    return 0


def _is_blank_line_break(chars: list[str], idx: int, n: int) -> bool:
    """Return True if idx begins a blank-line separator (LF/CRLF + optional WS + LF/CR)."""
    if chars[idx] == "\r" and idx + 1 < n and chars[idx + 1] == "\n":
        p = idx + 2
    elif chars[idx] == "\n":
        p = idx + 1
    else:
        return False
    while p < n and chars[p] in (" ", "\t"):
        p += 1
    return p < n and chars[p] in ("\n", "\r")


def strip_yaml_frontmatter(text: str) -> str:
    """Remove a leading YAML frontmatter block if present."""
    match = YAML_FRONTMATTER_RE.match(text)
    if match:
        return text[match.end() :]
    return text


def mask_frontmatter_and_code(text: str) -> str:
    """Replace YAML frontmatter, fenced code blocks, and inline code spans with spaces.

    Preserves exact string length, character offsets, and line endings (``\\n`` / ``\\r\\n``).
    """
    chars = list(text)
    n = len(chars)

    # 1. YAML frontmatter
    m_yaml = YAML_FRONTMATTER_RE.match(text)
    if m_yaml:
        for i in range(m_yaml.start(), m_yaml.end()):
            if chars[i] not in ("\n", "\r"):
                chars[i] = " "

    # 2. Fenced code blocks (scan post-frontmatter text so YAML content cannot open a fence)
    pos = 0
    fence_char = ""
    fence_len = 0
    close_re: re.Pattern[str] | None = None
    for line in "".join(chars).splitlines(keepends=True):
        nl_len = _line_ending_len(line)
        body = line[:-nl_len] if nl_len else line
        if fence_len == 0:
            m_open = FENCE_OPEN_RE.match(body)
            if m_open:
                fence_str = m_open.group(2)
                fence_char = fence_str[0]
                fence_len = len(fence_str)
                close_re = re.compile(
                    rf"^[ \t]*{re.escape(fence_char)}{{{fence_len},}}[ \t]*$"
                )
                for i in range(pos, pos + len(body)):
                    chars[i] = " "
        else:
            for i in range(pos, pos + len(body)):
                chars[i] = " "
            if close_re is not None and close_re.match(body):
                fence_len = 0
                fence_char = ""
                close_re = None
        pos += len(line)

    # 3. Inline code spans (variable backtick length, cannot cross a blank line)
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
                if _is_blank_line_break(chars, k, n):
                    break
                if "".join(chars[k : k + tick_len]) == close_pat:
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
                    if chars[p] not in ("\n", "\r"):
                        chars[p] = " "
                i = found
                continue
            i = j
            continue
        i += 1

    return "".join(chars)


def mask_blockquotes(text: str) -> str:
    """Mask Markdown ``>`` blockquote lines with spaces, preserving line endings and offsets."""
    out: list[str] = []
    for line in text.splitlines(keepends=True):
        nl_len = _line_ending_len(line)
        body = line[:-nl_len] if nl_len else line
        ending = line[len(body) :]
        if BLOCKQUOTE_LINE_RE.match(body):
            out.append(" " * len(body) + ending)
        else:
            out.append(line)
    return "".join(out)


def mask_html_and_links(text: str) -> str:
    """Mask HTML comments/tags, Markdown links/images, and URLs preserving newlines and offsets."""
    chars = list(text)
    for match in PROTECT_NON_PROSE_RE.finditer(text):
        for i in range(match.start(), match.end()):
            if chars[i] not in ("\n", "\r"):
                chars[i] = " "
    return "".join(chars)


def mask_quoted_pairs(
    text: str,
    pair_map: dict[str, str] | None = None,
) -> str:
    """Mask balanced quoted spans within each paragraph using stacks.

    Paragraph-bounding guarantees an unclosed quote cannot swallow later paragraphs.
    Preserves line endings and exact character offsets.
    """
    active_map = DEFAULT_QUOTE_PAIRS if pair_map is None else pair_map
    if not active_map:
        return text
    chars = list(text)
    close_to_open = {close_ch: open_ch for open_ch, close_ch in active_map.items()}
    n = len(chars)
    pos = 0
    while pos < n:
        m_gap = _PARA_GAP_RE.search(text, pos)
        end = m_gap.start() if m_gap else n
        stacks: dict[str, list[int]] = {op: [] for op in active_map}
        spans: list[tuple[int, int]] = []
        for idx in range(pos, end):
            ch = chars[idx]
            if ch in active_map:
                stacks[ch].append(idx)
            elif ch in close_to_open:
                op = close_to_open[ch]
                if stacks[op]:
                    start_idx = stacks[op].pop()
                    spans.append((start_idx, idx + 1))
        for s_idx, e_idx in spans:
            for k in range(s_idx, e_idx):
                if chars[k] not in ("\n", "\r"):
                    chars[k] = " "
        pos = m_gap.end() if m_gap else n
    return "".join(chars)


def mask_for_prose_structure(text: str) -> str:
    """Mask YAML frontmatter and fenced/inline code only (keeps prose, headings, quotes aligned)."""
    return mask_frontmatter_and_code(text)


def mask_for_lexical_scan(text: str) -> str:
    """Mask frontmatter/code, blockquotes, HTML/links, and balanced quoted spans."""
    masked = mask_frontmatter_and_code(text)
    masked = mask_blockquotes(masked)
    masked = mask_html_and_links(masked)
    masked = mask_quoted_pairs(masked)
    return masked


def mask_for_attribution_scan(text: str) -> str:
    """Mask frontmatter/code, blockquotes, and balanced quotes while keeping citations intact."""
    masked = mask_frontmatter_and_code(text)
    masked = mask_blockquotes(masked)
    masked = mask_quoted_pairs(masked)
    return masked


def count_cjk(text: str, mask_structure: bool = False) -> int:
    """Count CJK Unified Ideographs (U+4E00..U+9FFF), optionally masking frontmatter and code."""
    target = mask_for_prose_structure(text) if mask_structure else text
    return len(CJK_RE.findall(target))


def extract_prose_paragraphs(text: str, join_sep: str = "") -> list[tuple[int, str]]:
    """Extract contiguous body-prose paragraphs containing CJK characters.

    Skips YAML frontmatter, fenced/inline code, blank lines, headings, blockquotes,
    tables, list items, and horizontal rules. Returns ``[(start_line_1indexed, body)]``.
    """
    masked = mask_for_prose_structure(text)
    paragraphs: list[tuple[int, str]] = []
    cur_lines: list[str] = []
    cur_start = 1

    def _flush() -> None:
        nonlocal cur_lines
        if not cur_lines:
            return
        body = join_sep.join(cur_lines)
        if count_cjk(body) > 0:
            paragraphs.append((cur_start, body))
        cur_lines = []

    for lineno, line in enumerate(masked.splitlines(), start=1):
        stripped = line.strip()
        if not stripped:
            _flush()
            continue
        if (
            HEADING_LINE_RE.match(line)
            or BLOCKQUOTE_LINE_RE.match(line)
            or TABLE_LINE_RE.match(line)
            or LIST_LINE_RE.match(line)
            or HR_LINE_RE.match(line)
        ):
            _flush()
            continue
        if not cur_lines:
            cur_start = lineno
        cur_lines.append(stripped)

    _flush()
    return paragraphs


def is_inside_guillemets(text: str, start: int, end: int) -> bool:
    """Return True if ``[start, end)`` falls inside a balanced ``《…》`` span in its paragraph.

    Paragraph-bounded stack scanning handles nested ``《…〈…〉…》`` and ``《…《…》…》``
    while preventing an unclosed ``《`` from affecting subsequent paragraphs.
    """
    n = len(text)
    if start < 0 or end > n or start > end:
        return False

    p_start = 0
    p_end = n
    for m_gap in _PARA_GAP_RE.finditer(text):
        if start < m_gap.start():
            p_end = m_gap.start()
            break
        if start < m_gap.end():
            return False
        p_start = m_gap.end()

    if end > p_end:
        return False

    stack: list[int] = []
    for idx in range(p_start, p_end):
        ch = text[idx]
        if ch == "《":
            stack.append(idx)
        elif ch == "》" and stack:
            s_idx = stack.pop()
            e_idx = idx + 1
            if s_idx <= start and end <= e_idx:
                return True
    return False
