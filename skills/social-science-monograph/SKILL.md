---
name: social-science-monograph
description: >-
  Architects, researches, drafts, peer-reviews, and compiles original long-form social science books and monographs (50,000 to 300,000+ Chinese characters) using a Book-as-Code multi-agent pipeline with externalized state memory, adversarial Reviewer #2 stress-testing, 3-layer Chinese de-AI and POS/rhythm prose auditing (with primary-quote masking, X-tier false-positive safeguards, and information-conserving rewrites), and quota-resilient checkpointing. Trigger when the user wants to write, plan, structure, resume, audit, or de-AI polish a social science, humanities, economics, sociology, political science, history, law, or institutional analysis book or monograph. Don't use for short standalone essays, fiction novels, or software API documentation.
---

# Social Science Monograph Engine (`Book-as-Code`)

Turns Antigravity (`agy` CLI, App, Web, and IDE) into a disciplined academic monograph production engine for **200,000+ Chinese characters** of original, mechanism-driven scholarship—preventing context collapse, concept drift, hallucinated citations, and AI textbook prose.

## Core Engineering Invariants

1. **Never Draft a Full Book in One Chat Context**: Decompose the book into ~4,200-character sections (`200,000 chars ≈ 48–50 sections`). Draft and review every section in an **isolated subagent or workflow turn**, persisting state exclusively on disk (`architecture/`, `evidence/`, `manuscript/`).
2. **Use Bundled Scripts as Black Boxes**: Do not read full Python sources unless debugging. Resolve `<SKILL_DIR>` from the `[Skill directory: ...]` header (or via `get_skill_resources`) and invoke scripts with `--help` or `--json`. After scaffolding, scripts live in `<workspace>/scripts/`.
3. **Hard-Gate & 3-Layer Prose Audit Before Checkpoint**: Never mark a section `"done"` in `architecture/02_master_outline.json` until it passes **both** `verify_section.py` (exit `0`, including `--min-prose-score`, quote/blockquote-masked Tier A checks, bold-lead list & vague-attribution gates) **and** an independent Reviewer #2 pass (`>= 8/10` per dimension plus closed-label semantic, POS/inference, and X-tier checks).
4. **Information Conservation & Primary-Quote Immunity**: Rewrites preserve every number, year, percentage, citation, actor, and epistemic qualifier (`可能`/`部分`/`仅在…时`); never fabricate facts. Primary material in `“…”`/`「…」` or `>` blockquotes is masked from cliché scans, and X-tier scholarly features are never mechanically stripped.

---

## Mode Routing Decision Tree

Identify the user's state first:

- **Path A — Resuming Quota-Interrupted Project** (`architecture/02_master_outline.json` exists):
  1. Run `python3 scripts/book_status.py` to inspect completed CJK chars, volume progress, and `next_pending_section`.
  2. Do **not** re-interview or overwrite `architecture/`. Jump straight to **Phase 4** at `next_pending_section`.
- **Path B — New Monograph from Topic or Rough Idea**:
  Run **Phase 0 → Phase 1 → Phase 2 → Phase 3 → Phase 4 → Phase 5** sequentially.
- **Path C — De-AI Chinese Prose Audit, Surgical Polish & Compilation**:
  For existing drafts or finished manuscripts, follow **Section 4** of [orchestration_templates.md](./references/orchestration_templates.md) (`audit_chinese_prose.py` detect + `--candidates --json` → closed-label semantic & POS/inference audit → minimal-edit rewrite + `--fix-quotes` → `--compare` report & `verify_section.py` gate), then **Phase 5** for `compile_book.py`.

---

## End-to-End Execution Protocol

### Phase 0: Workspace Scaffolding
Initialize the Book-as-Code repository (installs `GEMINI.md` constitution, JSON schemas, `verify_section.py`, `audit_chinese_prose.py`, `book_status.py`, `compile_book.py`, and Git repo):

```bash
python3 <SKILL_DIR>/scripts/init_book_project.py \
  --target <BOOK_DIR> \
  --title "<暂定书名>" \
  --subtitle "<暂定副标题>" \
  --target-chars 200000 \
  --section-chars 4200
```

> *Optional Style Anchor*: Ask if the user has a 3,000–5,000 character sample of their prose or a benchmark scholar's paper; if provided, save it to `architecture/style_anchor.md` (overrides defaults such as the em-dash budget when the author's style uses them heavily).

---

### Phase 1: Socratic Thesis Extraction & Adversarial Stress-Test
1. **Socratic Scoping Interview** (1 question at a time via `ask_question` or direct dialogue):
   Extract **Empirical Paradox**, **Target Paradigms** (2–3 failing theories and broken assumptions), **Original Explanatory Mechanism** (micro-foundations: incentives, information asymmetry, power friction), and **Falsifiable Scope Conditions**.
2. **Reviewer #2 Stress-Test**: Read [peer_review_rubric.md](./references/peer_review_rubric.md); attack the thesis for tautology, reverse causality/endogeneity, old wine in new bottles, and over-generalization (via `/boost` or critic subagent).
3. **Lock Core Axioms & Type-Safe Concept Dictionary**:
   - Save theoretical framework to `architecture/00_core_thesis.md`.
   - Save canonical terms, definitions, English equivalents, scope bounds, and `forbidden_synonyms` to `architecture/01_concept_dictionary.json` (`concept_dictionary.schema.json`).
   - Pause for user sign-off unless running under `/goal` autonomous mode.

---

### Phase 2: 50-Section Master State-Machine Blueprint
Populate `architecture/02_master_outline.json` (`master_outline.schema.json`):
- For ~200,000 chars: **Introduction + 3–4 Volumes (10–12 Chapters × 4 Sections) + Epilogue ≈ 48–50 sections** (`target_cn_chars: 4200`).
- Every section requires non-overlapping `core_mechanism`, `opening_paradox`, `dialogue_theories`, `key_concepts` (exact `term` strings), `required_evidence_ids`, `bridge_from_prev`, `bridge_to_next`, and `"status": "pending"`.
- Commit: `git add GEMINI.md architecture/ scripts/ && git commit -m "feat(architecture): lock thesis, concept dictionary, and 50-section master outline"`.

---

### Phase 3: Parallel Verified Evidence Bank
Populate `evidence/vol*_evidence.md` before drafting so writers never hallucinate sources:
- Read **Section 1** of [orchestration_templates.md](./references/orchestration_templates.md).
- Fan out parallel research subagents (one per volume, or `/swarm`), then run an independent fact-checking verifier to confirm author/title/year accuracy and empirical granularity. Commit verified evidence files.

---

### Phase 4: Quota-Resilient Section Production Loop (The 200k Engine)
Read **Section 2** of [orchestration_templates.md](./references/orchestration_templates.md), [peer_review_rubric.md](./references/peer_review_rubric.md), and [chinese_prose_craft.md](./references/chinese_prose_craft.md).

For **each incomplete section** (`status != "done"` in `order` sequence):
1. **Isolated Clean-Context Drafting**:
   Spawn a fresh subagent (or `/run-workflow` stage) fed **only** `GEMINI.md`, `00_core_thesis.md`, `01_concept_dictionary.json`, `architecture/summaries/{prev_id}_summary.md`, current section JSON card, current volume `evidence/vol*_evidence.md`, optional `architecture/style_anchor.md`, and [chinese_prose_craft.md](./references/chinese_prose_craft.md). Output `manuscript/{section_id}.md` (`>= 4,200` pure CJK chars of austere, mechanism-driven prose).
2. **Typography Fix, Prose Audit & Hard-Gate Check**:
   ```bash
   python3 scripts/audit_chinese_prose.py manuscript/<section_id>.md --fix-quotes
   python3 scripts/audit_chinese_prose.py manuscript/<section_id>.md --candidates --json
   python3 scripts/verify_section.py manuscript/<section_id>.md --section-id <section_id> --min-prose-score 70 --json
   ```
   Enforces CJK count, quote/blockquote-masked Tier A clichés & corporate buzzwords, list ratio (`<= 5%`), bold-lead lists (`0`), vague attributions (`0`), straight CJK quotes (`<= 3`), concept consistency, unresolved `[待核查]` tags, and prose score (`>= 70`; `0` disables). Tier C rhythm metrics remain telemetry-only; Tier B excesses emit warnings.
3. **Reviewer #2 3-Layer Audit & Information-Conserving Rewrite**:
   Pass the draft and `--candidates --json` summary to an independent Critic subagent scoring against [peer_review_rubric.md](./references/peer_review_rubric.md): Layer 1 (script findings), Layer 2 (4 closed-label semantic checks + POS/inference audit), and Layer 3 (X-tier safeguards & `style_anchor.md` supremacy). If `verify_section.py` fails or any rubric dimension is `< 8/10`, issue surgical, **information-conserving** rewrite instructions (up to 3 rounds; never truncate length or alter verified facts/citations).
4. **Atomic Checkpoint (Quota-Proof Persistence)**:
   - Write a 250–350 CJK char causal summary to `architecture/summaries/<section_id>_summary.md`.
   - Mark done and commit:
     ```bash
     python3 scripts/verify_section.py manuscript/<section_id>.md --section-id <section_id> --min-prose-score 70 --mark-done
     git add manuscript/ architecture/ && git commit -m "feat(manuscript): finalize <section_id>"
     ```
   - *When quota resets after interruption, `agy -c` + `/social-science-monograph 继续` resumes at the next pending section.*

---

### Phase 5: Chief Editor Global Unification, Standalone Polish & Compilation
- **Path C Standalone De-AI Polish**: To audit and polish existing drafts without redrafting, run **Section 4** of [orchestration_templates.md](./references/orchestration_templates.md):
  1. Scan with `audit_chinese_prose.py <file_or_dir> --candidates --json` and keep a baseline copy.
  2. Perform closed-label semantic + POS/inference review; honor X-tier exemptions and flag uncertain edits (`【待确认】`).
  3. Apply minimal, information-conserving edits plus `audit_chinese_prose.py <file> --fix-quotes`.
  4. Generate before/after diff & conservation report and verify regression gate:
     ```bash
     python3 scripts/audit_chinese_prose.py <before.md> --compare <after.md> --out release/polish_report.md
     python3 scripts/verify_section.py <after.md> --min-prose-score 70 --json
     ```
- **Global Unification & Compilation** (once `book_status.py` reports all sections done):
  1. Follow **Section 3** of [orchestration_templates.md](./references/orchestration_templates.md) so a Chief Editor reviews all `architecture/summaries/*_summary.md` to eliminate cross-chapter duplication and align thesis escalation. Re-verify touched sections.
  2. Compile deliverables:
     ```bash
     python3 scripts/compile_book.py --formats md,docx,epub
     ```
     Outputs `release/book_full.md` (metadata, TOC, chapters, Core Concept Index, Consolidated Bibliography), `release/compilation_report.json`, and optional `.docx`/`.epub` via Pandoc.
