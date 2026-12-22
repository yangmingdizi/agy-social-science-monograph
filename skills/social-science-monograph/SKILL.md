---
name: social-science-monograph
description: >-
  Architects, researches, drafts, peer-reviews, and compiles original long-form social science books and monographs (50,000 to 300,000+ Chinese characters) using a Book-as-Code multi-agent pipeline with externalized state memory, adversarial Reviewer #2 stress-testing, automated anti-AI-cliche quality gates, and quota-resilient checkpointing. Trigger when the user wants to write, plan, structure, or resume a social science, humanities, economics, sociology, political science, history, law, or institutional analysis book or monograph. Don't use for short standalone essays, fiction novels, or software API documentation.
---

# Social Science Monograph Engine (`Book-as-Code`)

This skill turns Antigravity (`agy` CLI, App, Web, and IDE) into an industrial-grade academic monograph production engine capable of producing **200,000+ Chinese characters** of original, mechanism-driven social science scholarship without context collapse, concept drift, hallucinated citations, or generic AI textbook prose.

## Core Engineering Invariants

1. **Never Draft a Full Book in One Chat Context**: Decompose the book into ~4,200-character section modules (e.g., `200,000 chars ≈ 48–50 sections`). Every section must be drafted and peer-reviewed in an **isolated subagent or workflow agent turn**, persisting memory exclusively on disk (`architecture/`, `evidence/`, `manuscript/`).
2. **Use Bundled Scripts as Black Boxes**: Do not read full Python script sources unless debugging. Locate `<SKILL_DIR>` from the `[Skill directory: ...]` header above (or fetch via `get_skill_resources` if not mounted locally) and run scripts with `--help` or `--json`. Once initialized, helper scripts live directly in `<workspace>/scripts/`.
3. **Hard-Gate Before Checkpoint**: No section may be marked `"done"` in `architecture/02_master_outline.json` until it passes **both** `python3 scripts/verify_section.py` (exit code `0`) **and** an independent adversarial Reviewer #2 pass (`>= 8/10` across all rubric dimensions).

---

## Mode Routing Decision Tree

Determine the user's current state first:

- ** Path A — Resuming an Existing / Quota-Interrupted Project** (`architecture/02_master_outline.json` already exists):
  1. Run `python3 scripts/book_status.py` immediately to inspect completed CJK characters, volume breakdown, and the exact next incomplete `section_id`.
  2. Do **not** re-interview or overwrite `architecture/`. Jump straight to **Phase 4** starting from `next_pending_section`!
- ** Path B — Starting a New Monograph from Topic or Rough Idea**:
  Execute **Phase 0 → Phase 1 → Phase 2 → Phase 3 → Phase 4 → Phase 5** sequentially.
- ** Path C — Auditing, Polishing, or Compiling Existing Drafts**:
  Run `python3 scripts/verify_section.py manuscript/<id>.md` on target files, or jump to **Phase 5** for global unification and `compile_book.py`.

---

## End-to-End Execution Protocol

### Phase 0: Workspace Scaffolding
Initialize the self-contained Book-as-Code repository (installs `GEMINI.md` constitution, JSON schemas, `verify_section.py`, `book_status.py`, `compile_book.py`, and Git repo):

```bash
python3 <SKILL_DIR>/scripts/init_book_project.py \
  --target <BOOK_DIR> \
  --title "<暂定书名>" \
  --subtitle "<暂定副标题>" \
  --target-chars 200000 \
  --section-chars 4200
```

> *Optional Style Anchor*: Ask the user if they have a 3,000–5,000 character sample of their own academic prose or a benchmark scholar's paper; if provided, save it to `architecture/style_anchor.md`.

---

### Phase 1: Socratic Thesis Extraction & Adversarial Stress-Test
A 200,000-character monograph stands or falls on its core theoretical innovation. Never skip directly to outlining:

1. **Socratic Scoping Interview** (1 question at a time via `ask_question` or direct dialogue, offering sharp theoretical options):
   Extract:
   - **Empirical Paradox**: What concrete historical, institutional, or field anomaly defies conventional wisdom?
   - **Target Paradigms**: Which 2–3 established theories fail to explain this anomaly, and which hidden assumption breaks?
   - **Original Explanatory Mechanism**: What is the micro-foundation (actor incentives, information asymmetry, power friction) linking structure to outcome?
   - **Falsifiable Scope Conditions**: Under what boundary conditions does this theory *stop* holding?
2. **Reviewer #2 Adversarial Stress-Test** (read [peer_review_rubric.md](./references/peer_review_rubric.md) first; use `/boost` if invoked by user, or spawn an adversarial critic subagent):
   Attack the proposed thesis for **tautology/circularity**, **reverse causality/endogeneity**, **old wine in new bottles**, and **over-generalization**.
3. **Lock Core Axioms & Type-Safe Concept Dictionary**:
   - Write the battle-tested theoretical framework to `architecture/00_core_thesis.md`.
   - Write canonical terms, operational definitions, English equivalents, scope boundaries, and `forbidden_synonyms` to `architecture/01_concept_dictionary.json` (conforming to `architecture/schemas/concept_dictionary.schema.json`).
   - Pause briefly for user sign-off on the core thesis and concept dictionary before scaling to 50 sections (unless running under `/goal` autonomous mode).

---

### Phase 2: 50-Section Master State-Machine Blueprint
Expand `architecture/02_master_outline.json` (conforming to `architecture/schemas/master_outline.schema.json`):
- For a ~200,000-character target, structure **Introduction + 3–4 Volumes (10–12 Chapters × 4 Sections each) + Epilogue ≈ 48–50 sections** (`target_cn_chars: 4200` each).
- Every section entry **must** specify a non-overlapping `core_mechanism` (causal increment), concrete `opening_paradox`, `dialogue_theories`, `key_concepts` (exact `term` strings from `01_concept_dictionary.json`), `required_evidence_ids`, `bridge_from_prev`, `bridge_to_next`, and `"status": "pending"`.
- Commit the blueprint: `git add GEMINI.md architecture/ scripts/ && git commit -m "feat(architecture): lock thesis, concept dictionary, and 50-section master outline"`.

---

### Phase 3: Parallel Verified Evidence Bank
Before writing prose, populate `evidence/vol*_evidence.md` with verified literature, historical/institutional cases, and counterexamples so drafting agents never hallucinate sources:
- Read **Section 1** of [orchestration_templates.md](./references/orchestration_templates.md).
- Fan out parallel research subagents (or coordinate via `/swarm` if active), one per volume, followed by an independent fact-checking verifier pass to confirm author/title/year accuracy and empirical granularity.
- Commit verified evidence files to Git.

---

### Phase 4: Quota-Resilient Section Production Loop (The 200k Engine)
Read **Section 2** of [orchestration_templates.md](./references/orchestration_templates.md) and [peer_review_rubric.md](./references/peer_review_rubric.md).

For **every incomplete section** (`status != "done"` in `order` sequence):
1. **Isolated Clean-Context Drafting**:
   Spawn a fresh subagent (or `/run-workflow` stage agent) fed **only**:
   - `GEMINI.md`
   - `architecture/00_core_thesis.md` & `architecture/01_concept_dictionary.json`
   - Previous section's 300-character bridge summary (`architecture/summaries/{prev_id}_summary.md`)
   - Current section's JSON card from `02_master_outline.json`
   - Current volume's verified `evidence/vol*_evidence.md` (and `architecture/style_anchor.md` if present)
   Output: `manuscript/{section_id}.md` (`>= 4,200` pure Chinese characters of dense, four-step mechanism-driven academic prose).
2. **Automated Hard-Gate Check**:
   ```bash
   python3 scripts/verify_section.py manuscript/<section_id>.md --section-id <section_id> --json
   ```
   Checks pure CJK count, AI-cliche blacklist, list/subheading ratio (`<= 5%`), forbidden concept synonyms, required concepts, and unresolved `[待核查]` tags.
3. **Adversarial Reviewer #2 Gate**:
   Spawn an independent Critic subagent scoring the draft against [peer_review_rubric.md](./references/peer_review_rubric.md). If `verify_section.py` fails OR any rubric dimension scores `< 8/10`, send concrete surgical rewrite instructions back to the Drafting agent (iterate up to 3 rounds; never truncate length to dodge critique).
4. **Atomic Checkpoint (Quota-Proof Persistence)**:
   - Distill a 250–350 CJK character causal evolution & open-tension summary into `architecture/summaries/<section_id>_summary.md`.
   - Mark the section done atomically:
     ```bash
     python3 scripts/verify_section.py manuscript/<section_id>.md --section-id <section_id> --mark-done
     ```
   - Commit immediately (`git add manuscript/ architecture/ && git commit -m "feat(manuscript): finalize <section_id>"`).
   - *If model quota expires mid-book, every completed section is safely committed. When quota resets 5 hours later, running `agy -c` and invoking `/social-science-monograph 继续` resumes seamlessly from the very next pending section.*

---

### Phase 5: Chief Editor Global Unification & Compilation
Once `python3 scripts/book_status.py` reports all sections complete:
1. **Cross-Book Coherence Audit**: Read **Section 3** of [orchestration_templates.md](./references/orchestration_templates.md). Have a Chief Editor agent inspect all `architecture/summaries/*_summary.md` together to eliminate cross-chapter case duplication, smooth volume transitions, and verify end-to-end thesis escalation. Re-verify any touched section with `verify_section.py`.
2. **Compile Publication Deliverables**:
   ```bash
   python3 scripts/compile_book.py --formats md,docx,epub
   ```
   Generates `release/book_full.md` (with YAML metadata, hierarchical TOC, full chapters, **Core Original Concept Index**, and **Consolidated Evidence & Bibliography**), `release/compilation_report.json` (exact CJK character audit), and optional `.docx` / `.epub` via Pandoc.
