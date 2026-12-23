---
name: social-science-monograph
description: >-
  Architects, researches, drafts, peer-reviews, proofreads, and compiles original long-form Chinese social science and policy monographs (50,000–300,000+ chars) using a Book-as-Code multi-agent pipeline with externalized state memory, Reviewer #2 stress-testing, 3-layer Chinese de-AI and POS/rhythm auditing (quote masking, X-tier safeguards, information-conserving rewrites), publishing-house "三审三校" editorial proofreading (dual academic/cn-press compliance, policy terminology, logic/policy checks, cross-chapter duplicate detection), and quota-resilient checkpointing. Trigger when writing, planning, resuming, auditing, proofreading, or de-AI polishing a social science, humanities, economics, sociology, political science, history, law, or policy research book. Don't use for short standalone essays, fiction novels, or software API documentation.
---

# Social Science Monograph Engine (`Book-as-Code`)

Turns Antigravity (`agy` CLI, App, Web, and IDE) into an academic and publishing-grade monograph production engine for **200,000+ Chinese characters**—preventing context collapse, concept drift, hallucinated citations, AI textbook prose, and editorial/compliance defects.

## Core Engineering Invariants

1. **Never Draft a Full Book in One Chat Context**: Decompose the book into ~4,200-character sections (`200,000 chars ≈ 48–50 sections`). Draft and review every section in an **isolated subagent or workflow turn**, persisting state exclusively on disk (`architecture/`, `evidence/`, `manuscript/`).
2. **Use Bundled Scripts as Black Boxes**: Do not read full Python sources unless debugging. Resolve `<SKILL_DIR>` from `[Skill directory: ...]` (or via `get_skill_resources`) and invoke scripts with `--help` or `--json`. After scaffolding, scripts live in `<workspace>/scripts/`.
3. **Hard-Gate, 3-Layer Prose & Editorial Audit Before Checkpoint**: Never mark a section `"done"` in `architecture/02_master_outline.json` until it passes **both** `verify_section.py` (exit `0`, covering `--min-prose-score`, quote/blockquote-masked Tier A checks, bold-lead lists, vague attribution, and `--press-check` / `press_profile` compliance) **and** an independent Reviewer #2 pass (`>= 8/10` per dimension plus closed-label semantic, POS/inference, and X-tier checks).
4. **Information Conservation & Primary-Quote Immunity**: Rewrites preserve every number, year, percentage, citation, actor, and epistemic qualifier (`可能`/`部分`/`仅在…时`); never fabricate facts. Primary material in `“…”`/`「…」` or `>` blockquotes is masked from cliché scans, and X-tier scholarly features are never mechanically stripped.

---

## Mode Routing Decision Tree

- **Path A — Resuming Quota-Interrupted Project** (`architecture/02_master_outline.json` exists):
  Run `python3 scripts/book_status.py` to inspect progress and `next_pending_section`. Do **not** overwrite `architecture/`; jump straight to **Phase 4**.
- **Path B — New Monograph from Topic or Rough Idea**:
  Run **Phase 0 → Phase 1 → Phase 2 → Phase 3 → Phase 4 → Phase 5** sequentially.
- **Path C — De-AI Polish, Press Proofreading (`三审三校`), Duplicate Check & Compilation**:
  For existing drafts/manuscripts, run **Section 4** (de-AI polish) and/or **Section 5** (`press_proofread.py` five-dimension editorial audit & `--check-duplicates`) of [orchestration_templates.md](./references/orchestration_templates.md), then **Phase 5** for `compile_book.py`.

---

## End-to-End Execution Protocol

### Phase 0: Workspace Scaffolding
Initializes `GEMINI.md`, JSON schemas, `audit_chinese_prose.py`, `press_proofread.py`, `verify_section.py`, `book_status.py`, `compile_book.py`, and Git repo (`--press-profile cn-press` for Mainland publishing compliance):

```bash
python3 <SKILL_DIR>/scripts/init_book_project.py \
  --target <BOOK_DIR> --title "<暂定书名>" --subtitle "<暂定副标题>" \
  --target-chars 200000 --section-chars 4200 --press-profile academic
```

> *Optional Style Anchor*: Save a 3,000–5,000 char author sample to `architecture/style_anchor.md` (overrides defaults such as the em-dash budget).

### Phase 1: Socratic Thesis Extraction & Adversarial Stress-Test
1. **Socratic Scoping Interview** (1 question at a time via `ask_question` or dialogue): extract **Empirical Paradox**, **Target Paradigms**, **Original Explanatory Mechanism**, and **Falsifiable Scope Conditions**.
2. **Reviewer #2 Stress-Test**: Read [peer_review_rubric.md](./references/peer_review_rubric.md); challenge the thesis for tautology, reverse causality, old wine in new bottles, and over-generalization (`/boost` or critic subagent).
3. **Lock Axioms & Concept Dictionary**: Write `architecture/00_core_thesis.md` and `architecture/01_concept_dictionary.json` (`concept_dictionary.schema.json`). Pause for sign-off unless in `/goal` mode.

### Phase 2: 50-Section Master State-Machine Blueprint
Populate `architecture/02_master_outline.json` (`master_outline.schema.json`): **Introduction + 3–4 Volumes (10–12 Chapters × 4 Sections) + Epilogue ≈ 48–50 sections** (`target_cn_chars: 4200`). Each entry specifies non-overlapping `core_mechanism`, `opening_paradox`, `dialogue_theories`, `key_concepts`, `required_evidence_ids`, `bridge_from_prev`, `bridge_to_next`, and `"status": "pending"`. Commit blueprint to Git.

### Phase 3: Parallel Verified Evidence Bank
Populate `evidence/vol*_evidence.md` via parallel research subagents (or `/swarm`) plus an independent fact-checking verifier (**Section 1** of [orchestration_templates.md](./references/orchestration_templates.md)) so writers never hallucinate sources. Commit verified evidence.

### Phase 4: Quota-Resilient Section Production Loop (The 200k Engine)
Read **Section 2** of [orchestration_templates.md](./references/orchestration_templates.md), [peer_review_rubric.md](./references/peer_review_rubric.md), [chinese_prose_craft.md](./references/chinese_prose_craft.md), and [editorial_proofreading.md](./references/editorial_proofreading.md).

For **each incomplete section** (`status != "done"` in `order` sequence):
1. **Isolated Clean-Context Drafting**: Spawn a fresh subagent (or `/run-workflow` stage) fed **only** `GEMINI.md`, `00_core_thesis.md`, `01_concept_dictionary.json`, `architecture/summaries/{prev_id}_summary.md`, current section JSON card, volume `evidence/vol*_evidence.md`, optional `style_anchor.md`, and [chinese_prose_craft.md](./references/chinese_prose_craft.md). Write `manuscript/{section_id}.md` (`>= 4,200` pure CJK chars).
2. **Typography Fix, Prose Audit, Press Check & Hard-Gate**:
   ```bash
   python3 scripts/audit_chinese_prose.py manuscript/<section_id>.md --fix-quotes
   python3 scripts/audit_chinese_prose.py manuscript/<section_id>.md --candidates --json
   python3 scripts/verify_section.py manuscript/<section_id>.md --section-id <section_id> --min-prose-score 70 [--press-check] --json
   ```
   Enforces CJK count, masked Tier A clichés, list ratio (`<= 5%`), bold-lead lists (`0`), vague attributions (`0`), straight CJK quotes (`<= 3`), concept consistency, `[待核查]` tags, prose score (`>= 70`; `0` disables), and `press_proofread.py` safety/terminology checks (`cn-press` via `--press-check` or `press_profile`).
3. **Reviewer #2 3-Layer Audit & Information-Conserving Rewrite**: Pass draft + `--candidates --json` summary to an independent Critic scoring against [peer_review_rubric.md](./references/peer_review_rubric.md) (script findings + 4 closed-label semantic checks + POS/inference audit + X-tier safeguards). If failed or any dimension `< 8/10`, run surgical, **information-conserving** rewrites (up to 3 rounds).
4. **Atomic Checkpoint**: Write 250–350 CJK char causal summary to `architecture/summaries/<section_id>_summary.md`, run `verify_section.py ... --mark-done`, and `git commit`. *After quota resets, `agy -c` + `/social-science-monograph 继续` resumes at the next pending section.*

### Phase 5: Global Unification, Editorial Proofreading (`三审三校`) & Compilation
- **Path C De-AI Polish** (**Section 4** of [orchestration_templates.md](./references/orchestration_templates.md)): scan with `audit_chinese_prose.py --candidates --json` → closed-label/POS review (`【待确认】` vs safe edits, honoring X-tier) → minimal rewrite + `--fix-quotes` → `audit_chinese_prose.py <before> --compare <after> --out release/polish_report.md` + `verify_section.py`.
- **Path C Press Proofreading & Cross-Chapter Duplicate Check** (**Section 5** of [orchestration_templates.md](./references/orchestration_templates.md) & [editorial_proofreading.md](./references/editorial_proofreading.md)):
  ```bash
  python3 scripts/press_proofread.py manuscript/ --workspace . [--press-check] --check-duplicates --out release/editorial_proofreading_report.md
  ```
  Audits political safety (`🔴/🟡/💡`), monograph AI traces (definition flood, fence-sitting, transition clusters), policy terminology (`custom_terminology.json`), policy-recommendation feasibility/epilogue limits, orthography/numerals, and cross-chapter duplicates (paragraphs, data, `[EV-...]` cases).
- **Global Unification & Compilation** (once all sections are `"done"`): Chief Editor reviews all `architecture/summaries/*_summary.md` (**Section 3** of [orchestration_templates.md](./references/orchestration_templates.md)), re-verifies touched sections, then compiles:
  ```bash
  python3 scripts/compile_book.py --formats md,docx,epub
  ```
  Outputs `release/book_full.md` (metadata, TOC, chapters, Concept Index, Consolidated Bibliography), `release/compilation_report.json`, and optional `.docx`/`.epub` via Pandoc.
