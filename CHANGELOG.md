# Changelog

All notable changes to `agy-social-science-monograph` will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [1.3.1] - 2026-12-25

### Added
- Dual-theme `128x128` SVG plugin icon (`assets/logo.svg`) referenced via `"logo": "assets/logo.svg"` in `plugin.json`.
- Strict Antigravity plugin manifest and skill hygiene assertions in `tests/test_skill_pipeline.py` (allowlisted `plugin.json` top-level keys, `<= 3` `suggestedPrompts`, logo asset existence, and removal of obsolete `get_skill_resources` references).

### Changed
- `plugin.json`: aligned with `agy plugin validate --strict` by removing the ignored top-level `"$schema"` key, trimming `suggestedPrompts` from 5 to 3 comprehensive starter prompts, and adding `"logo": "assets/logo.svg"`.
- `skills/social-science-monograph/SKILL.md`: updated `<SKILL_DIR>` resolution to derive directly from the injected `SKILL.md` path (or CLI `[Skill directory: ...]`), added `Cwd` / `with_budget` guidance for `run_workflow`, and generalized resume wording across personal and Workspace/Team quota plans.
- `skills/social-science-monograph/references/orchestration_templates.md`: upgraded the Phase 4 Dynamic Workflows template with explicit `Cwd` / `Args["book_dir"]` handling, unattended sandbox guidance, `tokens_used()` reporting, and optional `with_budget(...)` / `BudgetExceeded` guardrails.
- `install.sh` & `README.md`: prioritized native `agy plugin install` + `agy plugin validate --strict` as the primary installation method and added a non-fatal warning in `install.sh` when a native plugin installation already exists under `~/.gemini/config/plugins/`.

## [1.3.0] - 2026-12-25

### Added
- Shared Markdown parsing and offset-preserving masking module (`skills/social-science-monograph/scripts/md_utils.py`) supporting YAML frontmatter, fenced/inline code, blockquotes, HTML/links, paragraph-bounded balanced quotes, prose paragraph extraction, and balanced `《…》` guillemet span checks.
- Cross-file architecture and empirical evidence validator (`skills/social-science-monograph/scripts/validate_architecture.py`) covering core thesis, concept dictionary, master outline cross-references, `[EV-...]` evidence ID resolution, and CLI flags (`--phase`, `--require-evidence`, `--allow-placeholders`, `--json`, `--out`).
- Structured evidence template (`skills/social-science-monograph/resources/evidence_template.md`) and modular terminology presets under `skills/social-science-monograph/resources/terminology_presets/` (`general_cn_policy.json`, `eco_energy_regional.json`, `law_and_governance.json`).
- GitHub Actions CI workflow (`.github/workflows/ci.yml`) testing Python 3.10, 3.11, and 3.12 with syntax checks, regression tests, and an isolated installer smoke test.
- MIT `LICENSE` and this `CHANGELOG.md`.
- `AGY_SKILLS_DIR` environment variable override in `install.sh` for clean test and custom installations without modifying `$HOME`.
- Expanded regression tests in `tests/test_skill_pipeline.py` covering v1.3.0 modules, flags, edge cases, and fixes.

### Changed
- `compile_book.py`: added YAML frontmatter stripping, heading level shifting, `--ev-mode keep|footnote|strip`, `--cited-only` filtering, and Pandoc `lang=zh-CN` and `--reference-doc` support.
- `init_book_project.py`: added `--upgrade` mode and self-contained scaffolding for `architecture/references/`, `terminology_presets/`, and `evidence_template.md`.
- `book_status.py`: added `prev_section_id` tracking and `review_failed` status counts.
- `orchestration_templates.md`: updated to a sequential Phase 4 loop integrating the review gate and `--compare` conservation check.
- `press_proofread.py`: migrated terminology checks to modular `terminology_presets` and added fast duplicate-candidate pruning.

### Fixed
- `press_proofread.py`: fixed multi-file truncation and `StopIteration` crash, and improved precision across policy cue matching, guillemet handling, quote immunity, and cross-chapter acronym checks.
- `audit_chinese_prose.py`: fixed `B05` sentence-window calculation and citation regex matching, fixed `B07` em-dash splitting, ensured `--out` creates parent directories, and added Chinese numeral and epistemic qualifier conservation checks to `--compare`.
- `verify_section.py`: fixed `--min-chars 0` handling, added `--mark-failed`, applied quote-masked scanning for `forbidden_synonyms`, and added `[EV-...]` evidence verification.

## [1.2.0] - 2026-12-23

### Added
- Editorial proofreading engine (`skills/social-science-monograph/scripts/press_proofread.py`) implementing five-dimensional "三审三校" checks and cross-chapter duplicate detection.
- Editorial proofreading reference guide (`skills/social-science-monograph/references/editorial_proofreading.md`) with dual `academic` and `cn-press` compliance profiles.
- Proofreading and duplicate-detection integration in `verify_section.py`, `init_book_project.py`, `master_outline.schema.json`, `GEMINI.book.md`, and regression tests.

## [1.1.0] - 2026-12-23

### Added
- 5-repo de-AI Chinese academic prose engine (`skills/social-science-monograph/scripts/audit_chinese_prose.py`) with 3-layer auditing, POS/inference checks, quote masking, and X-tier safeguards.
- Chinese prose craft guide (`skills/social-science-monograph/references/chinese_prose_craft.md`) and expanded peer-review rubric (`skills/social-science-monograph/references/peer_review_rubric.md`).
- Automated regression test suite (`tests/test_skill_pipeline.py`) with `ai_heavy_socsci.md` and `human_rigorous_socsci.md` fixtures.

## [1.0.0] - 2026-12-22

### Added
- Initial release of the `social-science-monograph` Book-as-Code skill and plugin (`plugin.json`, `install.sh`, `README.md`).
- Core project pipeline scripts: `init_book_project.py`, `book_status.py`, `verify_section.py`, and `compile_book.py`.
- Architecture schemas and templates: `concept_dictionary.schema.json`, `master_outline.schema.json`, `GEMINI.book.md`, `orchestration_templates.md`, and `peer_review_rubric.md`.
