#!/usr/bin/env python3
"""Standalone stdlib verification suite for the social-science-monograph skill pipeline."""

import ast
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
SKILL_ROOT = REPO_ROOT / "skills" / "social-science-monograph"
SCRIPTS_DIR = SKILL_ROOT / "scripts"
REFERENCES_DIR = SKILL_ROOT / "references"
RESOURCES_DIR = SKILL_ROOT / "resources"
FIXTURES_DIR = Path(__file__).resolve().parent / "fixtures"

AI_FIXTURE = FIXTURES_DIR / "ai_heavy_socsci.md"
HUMAN_FIXTURE = FIXTURES_DIR / "human_rigorous_socsci.md"

ALL_SCRIPTS = (
    "md_utils.py",
    "validate_architecture.py",
    "audit_chinese_prose.py",
    "press_proofread.py",
    "verify_section.py",
    "book_status.py",
    "compile_book.py",
)

EXPECTED_REPO_URLS = [
    "https://github.com/ditingdapeng/ThinkingLearning/tree/main/chinese-pos-expression-audit",
    "https://github.com/op7418/Humanizer-zh",
    "https://github.com/MrGeDiao/shuorenhua",
    "https://github.com/ZhongQuinnKing/yuchi",
    "https://github.com/larashero3-dotcom/lieflat-less-ai-tone",
]

EXPECTED_TIER_B_PREFIXES = [f"B0{i}_" for i in range(1, 10)]

EXPECTED_CANDIDATE_KEYS = [
    "paragraphs_for_renaming",
    "paragraph_transitions",
    "colon_sentences",
    "isomorphic_triplets",
    "pos_collocation_candidates",
]

CLOSED_LABELS = [
    "0组",
    "1组",
    "2组",
    "3组及以上",
    "表面有连接词实际关系不清",
    "明确承接",
    "有关但转换突然",
    "主题跳转缺少说明",
    "引语或人物发言",
    "标题时间比例元数据",
    "定义或解释",
    "空转提示",
    "结论提示",
    "其他正文冒号",
    "高度同构",
    "部分同构",
    "只有词语重复句法不同",
    "只有语义并列句法不同",
    "无同构关系",
]

MD_LINK_RE = re.compile(r"\[[^\]]+\]\(([^)]+)\)")
FENCED_BLOCK_RE = re.compile(r"```([^\n`]*)\n(.*?)```", re.DOTALL)


def run_py(script_path: Path, args: list[str], cwd: Path | None = None) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, str(script_path), *args],
        cwd=str(cwd or REPO_ROOT),
        capture_output=True,
        text=True,
        encoding="utf-8",
    )


def strip_fenced_code(text: str) -> str:
    return FENCED_BLOCK_RE.sub("", text)


def parse_simple_frontmatter(text: str) -> dict[str, str]:
    match = re.match(r"^---\r?\n(.*?)\r?\n---\r?\n", text, re.DOTALL)
    if not match:
        return {}
    data: dict[str, str] = {}
    current_key = None
    for line in match.group(1).splitlines():
        kv = re.match(r"^([A-Za-z0-9_-]+):\s*(.*)$", line)
        if kv and not line.startswith((" ", "\t")):
            current_key = kv.group(1)
            val = kv.group(2).strip()
            if val in (">", "|", ">-", "|-"):
                data[current_key] = ""
            else:
                data[current_key] = val.strip('"').strip("'")
        elif current_key and line.startswith((" ", "\t")):
            sep = " " if data[current_key] else ""
            data[current_key] += sep + line.strip()
    return data


def count_hits(value) -> int:
    if isinstance(value, (list, tuple, set)):
        return len(value)
    if isinstance(value, dict):
        if "count" in value and isinstance(value["count"], int):
            return value["count"]
        return len(value)
    if isinstance(value, int):
        return value
    return 0


class TestSkillPipeline(unittest.TestCase):
    def test_01_skill_md_bounds_and_links(self):
        skill_md = SKILL_ROOT / "SKILL.md"
        self.assertTrue(skill_md.exists(), "Missing SKILL.md")
        raw = skill_md.read_text(encoding="utf-8")
        lines = raw.splitlines()
        byte_len = len(raw.encode("utf-8"))

        self.assertLess(len(lines), 500, f"SKILL.md too long: {len(lines)} lines")
        self.assertLess(byte_len, 24000, f"SKILL.md too large: {byte_len} bytes")
        self.assertNotIn("get_skill_resources", raw, "SKILL.md should not reference removed get_skill_resources tool")

        fm = parse_simple_frontmatter(raw)
        self.assertIn("name", fm, "SKILL.md frontmatter missing 'name'")
        self.assertIn("description", fm, "SKILL.md frontmatter missing 'description'")
        self.assertEqual(fm["name"], "social-science-monograph")
        self.assertLessEqual(len(fm["name"]), 64, f"name too long: {len(fm['name'])}")
        self.assertGreater(len(fm["description"]), 0, "description is empty")
        self.assertLessEqual(len(fm["description"]), 1024, f"description too long: {len(fm['description'])}")

        # Check all relative markdown links across SKILL.md and references/*.md
        md_files = [skill_md, *sorted(REFERENCES_DIR.glob("*.md"))]
        broken_links: list[str] = []
        for md_file in md_files:
            content = strip_fenced_code(md_file.read_text(encoding="utf-8"))
            for match in MD_LINK_RE.finditer(content):
                target = match.group(1).strip()
                if not target or target.startswith(("http://", "https://", "mailto:", "file://", "#")):
                    continue
                target_no_anchor = target.split("#", 1)[0].split("?", 1)[0].strip()
                if not target_no_anchor:
                    continue
                resolved = (md_file.parent / target_no_anchor).resolve()
                if not resolved.exists():
                    broken_links.append(f"{md_file.relative_to(REPO_ROOT)} -> {target}")

        self.assertEqual(broken_links, [], f"Broken relative markdown links: {broken_links}")

    def test_02_plugin_json_and_schemas(self):
        plugin_path = REPO_ROOT / "plugin.json"
        self.assertTrue(plugin_path.exists(), "Missing plugin.json")
        plugin = json.loads(plugin_path.read_text(encoding="utf-8"))
        allowed_plugin_keys = {
            "name",
            "description",
            "logo",
            "suggestedPrompts",
            "displayName",
            "version",
            "author",
            "homepage",
            "repository",
            "disabled",
        }
        unknown_keys = set(plugin.keys()) - allowed_plugin_keys
        self.assertEqual(unknown_keys, set(), f"Unsupported plugin.json top-level keys: {unknown_keys}")
        prompts = plugin.get("suggestedPrompts", [])
        self.assertIsInstance(prompts, list)
        self.assertGreaterEqual(len(prompts), 1, "plugin.json should define at least 1 suggestedPrompt")
        self.assertLessEqual(len(prompts), 3, f"plugin.json suggestedPrompts exceeds Antigravity limit of 3: {len(prompts)}")
        logo_rel = plugin.get("logo", "")
        self.assertEqual(logo_rel, "assets/logo.svg", f"Expected plugin.json logo 'assets/logo.svg', got {logo_rel!r}")
        self.assertTrue((REPO_ROOT / logo_rel).exists(), f"Missing plugin logo file: {logo_rel}")
        ver = plugin.get("version", "")
        self.assertRegex(ver, r"^\d+\.\d+\.\d+$", f"plugin.json version is not valid SemVer: {ver!r}")
        self.assertGreaterEqual(
            tuple(map(int, ver.split("."))),
            (1, 3, 0),
            f"Expected plugin.json version >= 1.3.0, got {ver}",
        )
        readme_text = (REPO_ROOT / "README.md").read_text(encoding="utf-8")
        changelog_path = REPO_ROOT / "CHANGELOG.md"
        self.assertTrue(changelog_path.exists(), "Missing CHANGELOG.md")
        changelog_text = changelog_path.read_text(encoding="utf-8")
        self.assertIn(ver, readme_text, f"Version {ver} missing from README.md")
        self.assertIn(ver, changelog_text, f"Version {ver} missing from CHANGELOG.md")

        for schema_name in ("concept_dictionary.schema.json", "master_outline.schema.json"):
            schema_path = RESOURCES_DIR / schema_name
            self.assertTrue(schema_path.exists(), f"Missing schema: {schema_name}")
            schema_obj = json.loads(schema_path.read_text(encoding="utf-8"))
            self.assertIsInstance(schema_obj, dict)
            self.assertIn("$schema", schema_obj)
            self.assertIn("properties", schema_obj)

    def test_03_reference_manuals_and_templates(self):
        craft_path = REFERENCES_DIR / "chinese_prose_craft.md"
        rubric_path = REFERENCES_DIR / "peer_review_rubric.md"
        orch_path = REFERENCES_DIR / "orchestration_templates.md"
        gemini_path = RESOURCES_DIR / "GEMINI.book.md"

        for p in (craft_path, rubric_path, orch_path, gemini_path):
            self.assertTrue(p.exists(), f"Missing required reference/resource file: {p}")

        craft_text = craft_path.read_text(encoding="utf-8")
        self.assertGreater(len(craft_text.splitlines()), 150, "chinese_prose_craft.md looks unexpectedly short")
        # Verify coverage of core concepts from all 5 reference repos
        for kw in ("yuchi", "Humanizer-zh", "shuorenhua", "lieflat", "chinese-pos-expression-audit"):
            self.assertIn(kw.lower(), craft_text.lower(), f"chinese_prose_craft.md missing reference to {kw}")

        rubric_text = rubric_path.read_text(encoding="utf-8")
        missing_labels = [lbl for lbl in CLOSED_LABELS if lbl not in rubric_text]
        self.assertEqual(missing_labels, [], f"peer_review_rubric.md missing closed labels: {missing_labels}")

        # Verify 6 surgical rewrite examples (案例/示例/例/症状 1..6)
        example_markers = re.findall(r"(?m)^#{2,4}\s*.*?(?:案例|示例|例|症状)\s*[1-6一二三四五六]", rubric_text)
        self.assertGreaterEqual(
            len(example_markers),
            6,
            f"Expected at least 6 rewrite example headings in peer_review_rubric.md, found {len(example_markers)}: {example_markers}",
        )

        # Verify every fenced python block in orchestration_templates.md parses via ast.parse
        orch_text = orch_path.read_text(encoding="utf-8")
        py_blocks = [
            code
            for lang, code in FENCED_BLOCK_RE.findall(orch_text)
            if lang.strip().lower() in ("python", "py")
        ]
        self.assertGreater(len(py_blocks), 0, "orchestration_templates.md should contain a fenced python workflow block")
        for idx, code in enumerate(py_blocks, start=1):
            try:
                ast.parse(code)
            except SyntaxError as exc:
                self.fail(f"Python snippet #{idx} in orchestration_templates.md failed ast.parse: {exc}")

        gemini_text = gemini_path.read_text(encoding="utf-8")
        self.assertIn("Book-as-Code", gemini_text, "GEMINI.book.md lost Book-as-Code marker")

    def test_04_readme_lists_all_five_repo_urls(self):
        readme_text = (REPO_ROOT / "README.md").read_text(encoding="utf-8")
        missing = [url for url in EXPECTED_REPO_URLS if url not in readme_text]
        self.assertEqual(missing, [], f"README.md missing reference repo URLs: {missing}")

    def test_05_init_book_project_scaffolds_all_files(self):
        init_script = SCRIPTS_DIR / "init_book_project.py"
        self.assertTrue(init_script.exists(), "Missing init_book_project.py")
        with tempfile.TemporaryDirectory() as tmp:
            ws = Path(tmp) / "book_ws"
            res = run_py(init_script, ["--target", str(ws), "--title", "测试专著", "--no-git"])
            self.assertEqual(res.returncode, 0, f"init_book_project.py failed: {res.stderr}\n{res.stdout}")

            summary = json.loads(res.stdout)
            expected_files = [
                "GEMINI.md",
                "architecture/00_core_thesis.md",
                "architecture/01_concept_dictionary.json",
                "architecture/02_master_outline.json",
                "evidence/vol0_evidence.md",
                *(f"scripts/{name}" for name in ALL_SCRIPTS),
                *(f"architecture/schemas/{p.name}" for p in sorted(RESOURCES_DIR.glob("*.schema.json"))),
                *(f"architecture/references/{p.name}" for p in sorted(REFERENCES_DIR.glob("*.md"))),
                *(
                    f"architecture/terminology_presets/{p.name}"
                    for p in sorted((RESOURCES_DIR / "terminology_presets").glob("*.json"))
                ),
            ]
            installed = summary.get("installed_files", [])
            for rel in expected_files:
                self.assertTrue((ws / rel).exists(), f"Scaffold missing {rel}")
                self.assertIn(rel, installed, f"installed_files missing {rel}")

            self.assertTrue(list((ws / "architecture" / "references").glob("*.md")), "No references scaffolded")
            self.assertTrue(
                list((ws / "architecture" / "terminology_presets").glob("*.json")),
                "No terminology presets scaffolded",
            )
            self.assertFalse(
                (ws / "architecture" / "style_anchor.md").exists(),
                "init_book_project.py must NOT create a dummy architecture/style_anchor.md",
            )

    def test_06_audit_chinese_prose_ai_heavy(self):
        audit_script = SCRIPTS_DIR / "audit_chinese_prose.py"
        self.assertTrue(audit_script.exists(), "Missing audit_chinese_prose.py")
        self.assertTrue(AI_FIXTURE.exists(), "Missing ai_heavy_socsci.md fixture")

        res = run_py(audit_script, [str(AI_FIXTURE), "--json", "--candidates"])
        self.assertEqual(res.returncode, 0, f"audit_chinese_prose.py failed: {res.stderr}\n{res.stdout}")
        data = json.loads(res.stdout)

        self.assertGreater(count_hits(data.get("tier_a_hard_hits")), 0, "Expected non-empty tier_a_hard_hits")

        tier_b = data.get("tier_b_style_hits", {})
        self.assertIsInstance(tier_b, dict)
        for prefix in EXPECTED_TIER_B_PREFIXES:
            matched_keys = [k for k in tier_b if k.startswith(prefix)]
            self.assertTrue(matched_keys, f"Missing Tier B rule starting with {prefix}; got {list(tier_b.keys())}")
            rule_obj = tier_b[matched_keys[0]]
            self.assertGreater(
                rule_obj.get("count", 0),
                0,
                f"Expected Tier B rule {matched_keys[0]} to trigger on ai_heavy_socsci.md, got {rule_obj}",
            )

        tier_f = data.get("tier_f_fingerprints", {})
        self.assertGreater(tier_f.get("bold_lead_list_lines", 0), 0, "Expected bold_lead_list_lines > 0")
        self.assertGreater(tier_f.get("straight_quote_cjk_hits", 0), 0, "Expected straight_quote_cjk_hits > 0")
        self.assertGreater(tier_f.get("em_dash_per_1k", 0.0), 2.0, "Expected em_dash_per_1k > 2.0")

        self.assertLess(data.get("score", 100), 70, f"Expected ai_heavy score < 70, got {data.get('score')}")

        candidates = data.get("semantic_candidates", {})
        self.assertIsInstance(candidates, dict)
        for key in EXPECTED_CANDIDATE_KEYS:
            self.assertIn(key, candidates, f"semantic_candidates missing key {key}")
            self.assertGreater(len(candidates[key]), 0, f"semantic_candidates[{key}] should be non-empty")

    def test_07_audit_chinese_prose_human_rigorous(self):
        audit_script = SCRIPTS_DIR / "audit_chinese_prose.py"
        self.assertTrue(HUMAN_FIXTURE.exists(), "Missing human_rigorous_socsci.md fixture")

        res = run_py(audit_script, [str(HUMAN_FIXTURE), "--json"])
        self.assertEqual(res.returncode, 0, f"audit_chinese_prose.py failed: {res.stderr}\n{res.stdout}")
        data = json.loads(res.stdout)

        self.assertEqual(
            count_hits(data.get("tier_a_hard_hits")),
            0,
            f"Quoted/blockquoted Tier A words must be masked! Got: {data.get('tier_a_hard_hits')}",
        )
        tier_f = data.get("tier_f_fingerprints", {})
        self.assertEqual(tier_f.get("bold_lead_list_lines", -1), 0, "Expected bold_lead_list_lines == 0")

        tier_b = data.get("tier_b_style_hits", {})
        b05_keys = [k for k in tier_b if k.startswith("B05_")]
        self.assertTrue(b05_keys, f"Missing B05 rule key in {list(tier_b.keys())}")
        self.assertEqual(tier_b[b05_keys[0]].get("count", -1), 0, f"Expected B05 == 0, got {tier_b[b05_keys[0]]}")

        self.assertGreaterEqual(data.get("score", 0), 75, f"Expected human fixture score >= 75, got {data.get('score')}")
        self.assertTrue(data.get("x_tier_protected_notes"), "Expected non-empty x_tier_protected_notes")

    def test_08_fix_quotes_and_compare_information_conservation(self):
        audit_script = SCRIPTS_DIR / "audit_chinese_prose.py"
        with tempfile.TemporaryDirectory() as tmp:
            tmp_dir = Path(tmp)
            copy_md = tmp_dir / "ai_copy.md"
            shutil.copyfile(AI_FIXTURE, copy_md)

            fix_res = run_py(audit_script, [str(copy_md), "--fix-quotes"])
            self.assertEqual(fix_res.returncode, 0, f"--fix-quotes failed: {fix_res.stderr}\n{fix_res.stdout}")
            fixed_text = copy_md.read_text(encoding="utf-8")

            # CJK straight quotes in body prose converted to Chinese curly quotes
            self.assertIn("“核心机制”", fixed_text)
            self.assertIn("“治理效能”", fixed_text)
            self.assertIn("‘基层减负’", fixed_text)
            self.assertNotIn('"核心机制"', fixed_text)
            self.assertNotIn("'基层减负'", fixed_text)

            # Protected zones preserved verbatim
            self.assertIn('topic: "数字化转型"', fixed_text, "YAML frontmatter quotes were corrupted")
            self.assertIn(
                'config = {"mode": "digital_trace", "threshold": 0.375}',
                fixed_text,
                "Fenced code block quotes were corrupted",
            )
            self.assertIn('`"内联代码"`', fixed_text, "Inline code quotes were corrupted")
            self.assertIn(
                '[研究说明](https://example.org/doc?mode="strict")',
                fixed_text,
                "Markdown link quotes were corrupted",
            )
            self.assertIn(
                '<span data-label="标签">示例文本</span>',
                fixed_text,
                "HTML tag attribute quotes were corrupted",
            )

            # --compare Information Conservation Audit
            dropped_md = tmp_dir / "ai_dropped.md"
            modified = AI_FIXTURE.read_text(encoding="utf-8")
            modified = modified.replace("37.5%", "部分").replace("（周雪光，2017）", "")
            dropped_md.write_text(modified, encoding="utf-8")

            cmp_res = run_py(
                audit_script,
                [str(AI_FIXTURE), "--compare", str(dropped_md), "--json"],
            )
            self.assertEqual(cmp_res.returncode, 0, f"--compare --json failed: {cmp_res.stderr}\n{cmp_res.stdout}")

            parsed_cmp = json.loads(cmp_res.stdout)
            self.assertIsInstance(parsed_cmp, dict)
            info_cons = parsed_cmp.get("information_conservation", {})
            self.assertFalse(info_cons.get("conservation_ok", True), f"Expected conservation_ok=False: {info_cons}")
            self.assertIn("37.5%", cmp_res.stdout, f"--compare JSON did not flag missing 37.5%: {cmp_res.stdout}")
            self.assertTrue(
                ("周雪光" in cmp_res.stdout) or ("2017" in cmp_res.stdout),
                f"--compare JSON did not flag missing citation （周雪光，2017）: {cmp_res.stdout}",
            )

            report_out = tmp_dir / "compare_report.md"
            report_res = run_py(
                audit_script,
                [str(AI_FIXTURE), "--compare", str(dropped_md), "--out", str(report_out)],
            )
            self.assertEqual(report_res.returncode, 0, f"--compare --out failed: {report_res.stderr}\n{report_res.stdout}")
            self.assertTrue(report_out.exists(), "--compare --out did not write report file")
            report_text = report_out.read_text(encoding="utf-8")
            self.assertIn("37.5%", report_text)
            self.assertIn("周雪光", report_text)

    def test_09_verify_section_and_style_anchor_exemption(self):
        init_script = SCRIPTS_DIR / "init_book_project.py"
        verify_script = SCRIPTS_DIR / "verify_section.py"
        status_script = SCRIPTS_DIR / "book_status.py"
        compile_script = SCRIPTS_DIR / "compile_book.py"

        with tempfile.TemporaryDirectory() as tmp:
            ws = Path(tmp) / "book_ws"
            res = run_py(init_script, ["--target", str(ws), "--title", "数字留痕研究", "--no-git"])
            self.assertEqual(res.returncode, 0, res.stderr)

            # 1. Fail ai_heavy_socsci.md (exit code 1)
            fail_res = run_py(
                verify_script,
                [str(AI_FIXTURE), "--workspace", str(ws), "--min-chars", "1000", "--json"],
            )
            self.assertEqual(fail_res.returncode, 1, f"Expected verify_section.py to fail ai_heavy, got {fail_res.returncode}")
            fail_data = json.loads(fail_res.stdout)
            self.assertFalse(fail_data.get("pass"))
            self.assertIsInstance(fail_data.get("prose_audit"), dict)

            # 2. Pass human_rigorous_socsci.md with --mark-done
            sec_dst = ws / "manuscript" / "intro_sec01.md"
            shutil.copyfile(HUMAN_FIXTURE, sec_dst)
            pass_res = run_py(
                verify_script,
                [str(sec_dst), "--workspace", str(ws), "--section-id", "intro_sec01", "--mark-done", "--json"],
            )
            self.assertEqual(
                pass_res.returncode,
                0,
                f"Expected verify_section.py to pass human fixture: {pass_res.stdout}\n{pass_res.stderr}",
            )
            pass_data = json.loads(pass_res.stdout)
            self.assertTrue(pass_data.get("pass"))
            self.assertTrue(pass_data.get("marked_done"))
            self.assertIsInstance(pass_data.get("prose_audit"), dict)

            outline = json.loads((ws / "architecture" / "02_master_outline.json").read_text(encoding="utf-8"))
            sec_entry = next(s for s in outline["sections"] if s["id"] == "intro_sec01")
            self.assertEqual(sec_entry["status"], "done")
            self.assertGreaterEqual(sec_entry["actual_cn_chars"], 4300)

            # 3. Style anchor exemption check for em-dash > 2.0/1k
            heavy_em = ws / "manuscript" / "em_test.md"
            human_text = HUMAN_FIXTURE.read_text(encoding="utf-8")
            heavy_em_text = human_text + "\n\n" + "，".join(
                f"制度层面的摩擦{i}——此处暂作补充说明" for i in range(1, 14)
            ) + "。\n"
            heavy_em.write_text(heavy_em_text, encoding="utf-8")

            no_anchor_res = run_py(
                verify_script,
                [str(heavy_em), "--workspace", str(ws), "--min-chars", "1000", "--json"],
            )
            no_anchor_data = json.loads(no_anchor_res.stdout)
            no_anchor_warnings = " ".join(no_anchor_data.get("warnings", []))
            self.assertTrue(
                ("破折号" in no_anchor_warnings) or ("em_dash" in no_anchor_warnings.lower()) or ("——" in no_anchor_warnings),
                f"Expected em-dash warning without style_anchor.md, got warnings: {no_anchor_data.get('warnings')}",
            )

            anchor_path = ws / "architecture" / "style_anchor.md"
            anchor_path.write_text(
                "样本一——制度分析中的句法顿挫——在这里并非修饰，而是节奏切换——正如田野笔记所示——结构约束始终在场——不容回避。\n",
                encoding="utf-8",
            )
            with_anchor_res = run_py(
                verify_script,
                [str(heavy_em), "--workspace", str(ws), "--min-chars", "1000", "--json"],
            )
            with_anchor_data = json.loads(with_anchor_res.stdout)
            anchor_warnings = " ".join(with_anchor_data.get("warnings", []))
            anchor_warn_suppressed = (
                not any(("破折号" in w or "——" in w) for w in with_anchor_data.get("warnings", []))
                or ("豁免" in anchor_warnings)
                or ("style_anchor" in anchor_warnings)
                or ("exempt" in anchor_warnings.lower())
            )
            self.assertTrue(
                anchor_warn_suppressed,
                f"Expected style_anchor.md to suppress/exempt em-dash warning, got warnings: {with_anchor_data.get('warnings')}",
            )

            # 4. book_status.py and compile_book.py end-to-end
            status_res = run_py(status_script, ["--workspace", str(ws), "--json"])
            self.assertEqual(status_res.returncode, 0, f"book_status.py failed: {status_res.stderr}")
            status_data = json.loads(status_res.stdout)
            self.assertEqual(status_data.get("sections_done"), 1)
            self.assertTrue(status_data.get("all_done"))

            next_res = run_py(status_script, ["--workspace", str(ws), "--next-only"])
            self.assertEqual(next_res.returncode, 2, f"Expected --next-only exit 2 when all done, got {next_res.returncode}")

            compile_res = run_py(compile_script, ["--workspace", str(ws)])
            self.assertEqual(compile_res.returncode, 0, f"compile_book.py failed: {compile_res.stderr}")
            book_full = ws / "release" / "book_full.md"
            comp_report = ws / "release" / "compilation_report.json"
            self.assertTrue(book_full.exists(), "Missing release/book_full.md")
            self.assertTrue(comp_report.exists(), "Missing release/compilation_report.json")
            report_data = json.loads(comp_report.read_text(encoding="utf-8"))
            self.assertEqual(report_data.get("sections_compiled"), 1)
            self.assertGreaterEqual(report_data.get("body_pure_cjk_chars", 0), 4300)

    def test_10_press_proofread_five_dimensions_and_profiles(self):
        press_script = SCRIPTS_DIR / "press_proofread.py"
        verify_script = SCRIPTS_DIR / "verify_section.py"
        init_script = SCRIPTS_DIR / "init_book_project.py"
        self.assertTrue(press_script.exists(), "Missing press_proofread.py")

        sample = """# 第五章 政策建议与治理转型

本文认为习思想与台湾政府的做法均值得探讨，且部分县市面对上访与威权体制标签存在压力。

能源转型是指旧路径的退出。数字治理是指平台化的考核。地方债务是指隐性负债。不同学者的主张各有其合理性，由此可见需要辩证看待。由此可见改革任重道远。由此可见制度约束很强。

我们需要推动中国特色现代化与新型质态生产力，制定双碳战略，并在财政、人事、和考核上达成百分之35的效率提升。针对基层摩擦，必须加强顶层设计。
"""
        with tempfile.TemporaryDirectory() as tmp:
            tmp_dir = Path(tmp)
            ws = tmp_dir / "ws"
            run_py(init_script, ["--target", str(ws), "--title", "政策专著", "--press-profile", "academic", "--no-git"])
            bad_doc = ws / "manuscript" / "ch05_policy.md"
            bad_doc.write_text(sample, encoding="utf-8")

            # 1. Academic profile: high-risk + terminology + AI traces + policy slogan + ortho caught; medium terms NOT flagged
            acad_res = run_py(press_script, [str(bad_doc), "--workspace", str(ws), "--profile", "academic", "--json"])
            self.assertEqual(acad_res.returncode, 0, acad_res.stderr)
            acad = json.loads(acad_res.stdout)
            pol_matches = {x["match"] for x in acad["dimensions"]["political_safety"]}
            self.assertIn("习思想", pol_matches)
            self.assertIn("台湾政府", pol_matches)
            self.assertNotIn("上访", pol_matches)
            self.assertNotIn("威权体制", pol_matches)

            term_matches = {x["match"] for x in acad["dimensions"]["terminology_norms"]}
            for bad_term in ("中国特色现代化", "新型质态生产力", "双碳战略"):
                self.assertIn(bad_term, term_matches, f"Missing terminology hit {bad_term}: {term_matches}")

            ai_types = {x["type"] for x in acad["dimensions"]["ai_monograph_traces"]}
            for t in ("definition_flood", "fence_sitting", "transition_cliche_cluster"):
                self.assertIn(t, ai_types, f"Missing AI monograph trace {t}: {ai_types}")

            logic_types = {x["type"] for x in acad["dimensions"]["logic_and_structure"]}
            self.assertIn("empty_policy_slogan", logic_types)

            ortho_types = {x["type"] for x in acad["dimensions"]["orthography_and_punctuation"]}
            self.assertIn("pause_before_conjunction", ortho_types)
            self.assertIn("stat_percent_format", ortho_types)

            # 2. cn-press profile (--press-check) enables medium-risk findings & markdown report template
            press_res = run_py(press_script, [str(bad_doc), "--workspace", str(ws), "--press-check", "--json"])
            self.assertEqual(press_res.returncode, 0, press_res.stderr)
            press_data = json.loads(press_res.stdout)
            press_pol = {x["match"] for x in press_data["dimensions"]["political_safety"]}
            self.assertIn("上访", press_pol)
            self.assertIn("威权体制", press_pol)

            report_out = tmp_dir / "editorial_report.md"
            md_res = run_py(press_script, [str(bad_doc), "--workspace", str(ws), "--press-check", "--out", str(report_out)])
            self.assertEqual(md_res.returncode, 0, md_res.stderr)
            report_text = report_out.read_text(encoding="utf-8")
            for marker in ("【出版风险评估】", "【问题统计】", "【优先处理项】", "【总体评价】"):
                self.assertIn(marker, report_text)

            # 3. verify_section.py --press-check fails bad_doc, while human_rigorous_socsci.md passes cleanly
            vf_bad = run_py(verify_script, [str(bad_doc), "--workspace", str(ws), "--min-chars", "50", "--press-check", "--json"])
            self.assertEqual(vf_bad.returncode, 1)
            vf_bad_json = json.loads(vf_bad.stdout)
            self.assertIn("press_proofreading", vf_bad_json)
            self.assertFalse(vf_bad_json["pass"])

            human_dst = ws / "manuscript" / "intro_sec01.md"
            shutil.copyfile(HUMAN_FIXTURE, human_dst)
            vf_ok = run_py(verify_script, [str(human_dst), "--workspace", str(ws), "--section-id", "intro_sec01", "--press-check", "--json"])
            self.assertEqual(vf_ok.returncode, 0, f"human fixture failed --press-check: {vf_ok.stdout}")
            self.assertIn("press_proofreading", json.loads(vf_ok.stdout))

            human_press = run_py(press_script, [str(human_dst), "--workspace", str(ws), "--press-check", "--json"])
            self.assertEqual(human_press.returncode, 0, human_press.stderr)
            human_press_data = json.loads(human_press.stdout)
            self.assertEqual(
                sum(human_press_data["counts"].values()),
                0,
                f"Expected zero press_proofread findings on human fixture, got: {human_press_data['counts']} / {human_press_data['dimensions']}",
            )

    def test_11_cross_chapter_duplicate_detection(self):
        press_script = SCRIPTS_DIR / "press_proofread.py"
        shared_para = (
            "在财政分权与属地问责的双重约束之下，县乡政府在常规年度往往优先把有限资源投入能够迅速形成可见度并便于向上汇报的项目之中，"
            "而将周期漫长、外部性强且难以即时量化的基础制度建设推迟到下一任期。这种跨期激励扭曲在样本地区呈现出高度稳定的结构性特征。"
        )
        ch1 = f"# 第一章 历史背景\n\n{shared_para}\n\n2022年统计显示地方专项债覆盖率达到42.8%，相关机制详见案例档案 [EV-201]。\n"
        ch2 = f"# 第二章 制度演化\n\n{shared_para}\n\n另一份复核记录同样提到覆盖率为42.8%，并再次引用了同一个核心案例 [EV-201]。\n"

        with tempfile.TemporaryDirectory() as tmp:
            ms_dir = Path(tmp) / "manuscript"
            ms_dir.mkdir()
            (ms_dir / "ch01_sec01.md").write_text(ch1, encoding="utf-8")
            (ms_dir / "ch02_sec01.md").write_text(ch2, encoding="utf-8")

            res = run_py(press_script, [str(ms_dir), "--check-duplicates", "--json"])
            self.assertEqual(res.returncode, 0, res.stderr)
            data = json.loads(res.stdout)
            dups = data.get("duplicates", {})
            self.assertGreaterEqual(dups["summary"]["near_duplicate_paragraphs"], 1)
            self.assertTrue(any(d["token"] == "42.8%" for d in dups["repeated_data_claims"]))
            self.assertTrue(any(c["evidence_id"] == "EV-201" for c in dups["repeated_cases"]))

    def test_12_press_proofread_multifile_counts_and_no_stopiteration(self):
        press_script = SCRIPTS_DIR / "press_proofread.py"
        with tempfile.TemporaryDirectory() as tmp:
            tmp_dir = Path(tmp)
            ms_dir = tmp_dir / "manuscript"
            ms_dir.mkdir()
            (ms_dir / "ch01.md").write_text("上访 " * 16 + "。\n", encoding="utf-8")
            (ms_dir / "ch02.md").write_text("习思想在本文中出现。\n", encoding="utf-8")

            res = run_py(press_script, [str(ms_dir), "--press-check", "--json"])
            self.assertEqual(res.returncode, 0, f"press_proofread.py failed: {res.stderr}\n{res.stdout}")
            data = json.loads(res.stdout)
            self.assertEqual(data["counts"]["political_safety"], 17, f"Unexpected counts: {data['counts']}")
            self.assertEqual(data["assessment"]["high_risk_unquoted"], 1, f"Unexpected assessment: {data['assessment']}")
            pol_items = data["dimensions"]["political_safety"]
            self.assertTrue(pol_items, "political_safety list should not be empty")
            self.assertEqual(pol_items[0]["match"], "习思想", f"High-risk item not sorted first: {pol_items[:3]}")
            self.assertTrue(data["truncated"]["political_safety"], f"Expected truncated=True: {data['truncated']}")

            report_out = tmp_dir / "multi_report.md"
            md_res = run_py(press_script, [str(ms_dir), "--press-check", "--out", str(report_out)])
            self.assertEqual(md_res.returncode, 0, f"press_proofread.py --out crashed: {md_res.stderr}\n{md_res.stdout}")
            report_text = report_out.read_text(encoding="utf-8")
            self.assertIn("习思想", report_text)
            self.assertIn("展示前", report_text)
            self.assertIn("--max-hits 0", report_text)

    def test_13_b05_sentence_window_and_citation_precision(self):
        audit_script = SCRIPTS_DIR / "audit_chinese_prose.py"
        with tempfile.TemporaryDirectory() as tmp:
            tmp_dir = Path(tmp)

            cited = tmp_dir / "cited.md"
            cited.write_text(
                "研究表明，在财政分权与属地问责并存的县域治理结构之中，基层往往优先满足可量化考核指标（周雪光，2017）。\n",
                encoding="utf-8",
            )
            r_cited = run_py(audit_script, [str(cited), "--json"])
            self.assertEqual(r_cited.returncode, 0, r_cited.stderr)
            d_cited = json.loads(r_cited.stdout)
            b05_key = next(k for k in d_cited["tier_b_style_hits"] if k.startswith("B05_"))
            self.assertEqual(d_cited["tier_b_style_hits"][b05_key]["count"], 0, d_cited["tier_b_style_hits"][b05_key])

            uncited = tmp_dir / "uncited.md"
            uncited.write_text(
                "研究表明，这一现象（例如，在东部与西部地区）普遍存在。\n",
                encoding="utf-8",
            )
            r_uncited = run_py(audit_script, [str(uncited), "--json"])
            self.assertEqual(r_uncited.returncode, 0, r_uncited.stderr)
            d_uncited = json.loads(r_uncited.stdout)
            self.assertEqual(d_uncited["tier_b_style_hits"][b05_key]["count"], 1, d_uncited["tier_b_style_hits"][b05_key])

            em_dash = tmp_dir / "em_dash_b07.md"
            clause_a = "基层部门面对上级考核压力与日常巡查的繁杂任务往往会优先留存纸质的备查记录"
            clause_b = "地方财政收支约束与项目资金的分配周期又进一步强化了基层的短期化避责倾向"
            em_dash.write_text(f"{clause_a}——{clause_b}。\n", encoding="utf-8")
            r_b07 = run_py(audit_script, [str(em_dash), "--json"])
            self.assertEqual(r_b07.returncode, 0, r_b07.stderr)
            d_b07 = json.loads(r_b07.stdout)
            b07_key = next(k for k in d_b07["tier_b_style_hits"] if k.startswith("B07_"))
            self.assertEqual(d_b07["tier_b_style_hits"][b07_key]["count"], 0, d_b07["tier_b_style_hits"][b07_key])

            merged = tmp_dir / "merged_b07.md"
            merged.write_text(f"{clause_a}以及{clause_b}。\n", encoding="utf-8")
            r_merged = run_py(audit_script, [str(merged), "--json"])
            self.assertEqual(r_merged.returncode, 0, r_merged.stderr)
            d_merged = json.loads(r_merged.stdout)
            self.assertGreaterEqual(d_merged["tier_b_style_hits"][b07_key]["count"], 1)

    def test_14_press_proofread_precision_and_presets(self):
        press_script = SCRIPTS_DIR / "press_proofread.py"
        with tempfile.TemporaryDirectory() as tmp:
            ws = Path(tmp) / "ws"
            (ws / "architecture").mkdir(parents=True)
            ms_dir = ws / "manuscript"
            ms_dir.mkdir(parents=True)

            # 1. empty_policy_slogan catches non-agency phrases (全局/内部)
            policy_doc = ms_dir / "ch05_policy.md"
            policy_doc.write_text(
                "# 第五章 政策建议\n\n"
                "面向未来，必须加强顶层设计，统筹全局发展。同时深化体制改革，破解内部矛盾。\n",
                encoding="utf-8",
            )
            r_pol = run_py(press_script, [str(policy_doc), "--workspace", str(ws), "--json"])
            self.assertEqual(r_pol.returncode, 0, r_pol.stderr)
            d_pol = json.loads(r_pol.stdout)
            logic_types = {x["type"] for x in d_pol["dimensions"]["logic_and_structure"]}
            self.assertIn("empty_policy_slogan", logic_types, d_pol["dimensions"]["logic_and_structure"])

            # 2. exempt_def_terms exempts concept introduced in first_introduced_in
            concepts = {
                "book_title": "测试书目",
                "core_concepts": [
                    {
                        "id": "C01",
                        "term": "防御性留痕均衡",
                        "en_term": "Defensive Trace Equilibrium",
                        "definition": "一种博弈均衡。",
                        "analytical_level": "meso",
                        "boundary_conditions": "县乡科层。",
                        "forbidden_synonyms": [],
                        "first_introduced_in": "ch01_sec01",
                    }
                ],
            }
            (ws / "architecture" / "01_concept_dictionary.json").write_text(
                json.dumps(concepts, ensure_ascii=False, indent=2),
                encoding="utf-8",
            )
            ch01_sec01 = ms_dir / "ch01_sec01.md"
            ch01_sec01.write_text(
                "本文提出的防御性留痕均衡是指一种博弈均衡。另外A概念是指甲。另外B概念是指乙。\n",
                encoding="utf-8",
            )
            r_def = run_py(press_script, [str(ch01_sec01), "--workspace", str(ws), "--json"])
            self.assertEqual(r_def.returncode, 0, r_def.stderr)
            d_def = json.loads(r_def.stdout)
            ai_types = {x["type"] for x in d_def["dimensions"]["ai_monograph_traces"]}
            self.assertNotIn("definition_flood", ai_types, d_def["dimensions"]["ai_monograph_traces"])

            # 3. Cross-chapter acronym EOD模式 expanded in ch01, reused in ch02
            eod_dir = Path(tmp) / "eod_ms"
            eod_dir.mkdir()
            (eod_dir / "ch01.md").write_text(
                "本文探讨生态环境导向的开发（EOD）模式，即EOD模式的融资逻辑。\n",
                encoding="utf-8",
            )
            (eod_dir / "ch02.md").write_text(
                "在第二章案例中，EOD模式面临回报周期过长的制约。\n",
                encoding="utf-8",
            )
            r_eod = run_py(press_script, [str(eod_dir), "--workspace", str(ws), "--json"])
            self.assertEqual(r_eod.returncode, 0, r_eod.stderr)
            d_eod = json.loads(r_eod.stdout)
            eod_hits = [x for x in d_eod["dimensions"]["terminology_norms"] if "EOD" in x.get("match", "")]
            self.assertEqual(eod_hits, [], f"Cross-chapter EOD模式 should not be flagged: {eod_hits}")

            # 4. Direct quote immunity for 十四五规划 vs unquoted prose
            q_doc = ms_dir / "quote_test.md"
            q_doc.write_text("受访干部回忆：“我们当年推动了十四五规划的编制。”\n", encoding="utf-8")
            r_q = run_py(press_script, [str(q_doc), "--workspace", str(ws), "--json"])
            self.assertEqual(r_q.returncode, 0, r_q.stderr)
            q_terms = {x["match"] for x in json.loads(r_q.stdout)["dimensions"]["terminology_norms"]}
            self.assertNotIn("十四五规划", q_terms)

            uq_doc = ms_dir / "unquoted_test.md"
            uq_doc.write_text("本文讨论十四五规划的影响。\n", encoding="utf-8")
            r_uq = run_py(press_script, [str(uq_doc), "--workspace", str(ws), "--json"])
            self.assertEqual(r_uq.returncode, 0, r_uq.stderr)
            uq_terms = {x["match"] for x in json.loads(r_uq.stdout)["dimensions"]["terminology_norms"]}
            self.assertIn("十四五规划", uq_terms)

            # 5. Long guillemet title is not flagged for missing_book_title_marks
            law_doc = ms_dir / "law_title.md"
            law_doc.write_text(
                "国务院印发了《国务院办公厅关于深入贯彻落实中华人民共和国环境保护法实施细则的意见》。\n",
                encoding="utf-8",
            )
            r_law = run_py(press_script, [str(law_doc), "--workspace", str(ws), "--json"])
            self.assertEqual(r_law.returncode, 0, r_law.stderr)
            law_ortho = {x["type"] for x in json.loads(r_law.stdout)["dimensions"]["orthography_and_punctuation"]}
            self.assertNotIn("missing_book_title_marks", law_ortho)

            # 6. --presets general_cn_policy flags 中国特色现代化 and ignores 氢气产业
            preset_doc = ms_dir / "preset_test.md"
            preset_doc.write_text("本文推动中国特色现代化与氢气产业的发展。\n", encoding="utf-8")
            r_pre = run_py(
                press_script,
                [str(preset_doc), "--workspace", str(ws), "--presets", "general_cn_policy", "--json"],
            )
            self.assertEqual(r_pre.returncode, 0, r_pre.stderr)
            pre_terms = {x["match"] for x in json.loads(r_pre.stdout)["dimensions"]["terminology_norms"]}
            self.assertIn("中国特色现代化", pre_terms)
            self.assertNotIn("氢气产业", pre_terms)

    def test_15_verify_section_min_chars_zero_masking_ev_and_mark_failed(self):
        init_script = SCRIPTS_DIR / "init_book_project.py"
        verify_script = SCRIPTS_DIR / "verify_section.py"
        with tempfile.TemporaryDirectory() as tmp:
            ws = Path(tmp) / "ws"
            res = run_py(init_script, ["--target", str(ws), "--title", "核验测试", "--no-git"])
            self.assertEqual(res.returncode, 0, res.stderr)

            # Configure real concept with forbidden synonym and non-placeholder section metadata
            concepts_path = ws / "architecture" / "01_concept_dictionary.json"
            concepts = json.loads(concepts_path.read_text(encoding="utf-8"))
            concepts["core_concepts"][0].update(
                {
                    "term": "防御性留痕均衡",
                    "forbidden_synonyms": ["无效折腾"],
                }
            )
            concepts_path.write_text(json.dumps(concepts, ensure_ascii=False, indent=2), encoding="utf-8")

            outline_path = ws / "architecture" / "02_master_outline.json"
            outline = json.loads(outline_path.read_text(encoding="utf-8"))
            outline["sections"][0].update(
                {
                    "title": "经验反常与问题提出",
                    "opening_paradox": "平台数字化改造后基层台账总量反而上升。",
                    "key_concepts": ["防御性留痕均衡"],
                    "required_evidence_ids": ["EV-001"],
                }
            )
            outline_path.write_text(json.dumps(outline, ensure_ascii=False, indent=2), encoding="utf-8")

            # 1. --min-chars 0 passes a clean ~50-CJK-char snippet
            snippet = ws / "manuscript" / "snippet.md"
            snippet.write_text(
                "县级部门将考核结果与影像上传直接挂钩后，乡镇干部为了规避抽查风险而持续追加台账记录，最终形成防御性留痕均衡。\n",
                encoding="utf-8",
            )
            r_zero = run_py(
                verify_script,
                [str(snippet), "--workspace", str(ws), "--min-chars", "0", "--json"],
            )
            self.assertEqual(r_zero.returncode, 0, f"--min-chars 0 failed: {r_zero.stdout}\n{r_zero.stderr}")
            d_zero = json.loads(r_zero.stdout)
            self.assertTrue(d_zero["pass"])
            self.assertEqual(d_zero["min_required_chars"], 0)

            # 2. forbidden_synonyms inside direct quotes or blockquotes do NOT error; bare prose DOES error
            quoted_syn = ws / "manuscript" / "quoted_syn.md"
            quoted_syn.write_text(
                "受访村支书抱怨说：“这就是典型的无效折腾。”\n\n"
                "> 档案记录写道：基层对所谓无效折腾反应强烈。\n\n"
                "本文以防御性留痕均衡解释这一结果。\n",
                encoding="utf-8",
            )
            r_qsyn = run_py(verify_script, [str(quoted_syn), "--workspace", str(ws), "--min-chars", "0", "--json"])
            self.assertEqual(r_qsyn.returncode, 0, f"Quoted forbidden synonym wrongly failed: {r_qsyn.stdout}")

            bare_syn = ws / "manuscript" / "bare_syn.md"
            bare_syn.write_text("这一现象在县域内部构成了持续的无效折腾，反映了防御性留痕均衡。\n", encoding="utf-8")
            r_bsyn = run_py(verify_script, [str(bare_syn), "--workspace", str(ws), "--min-chars", "0", "--json"])
            self.assertEqual(r_bsyn.returncode, 1, f"Bare forbidden synonym should fail: {r_bsyn.stdout}")
            self.assertIn("无效折腾", r_bsyn.stdout)

            # 3. Non-placeholder section missing EV-001 triggers warning
            sec_file = ws / "manuscript" / "intro_sec01.md"
            sec_file.write_text(
                "平台改造后基层干部持续保留纸质备查卷宗，逐步锁定在防御性留痕均衡之中。\n",
                encoding="utf-8",
            )
            r_miss_ev = run_py(
                verify_script,
                [str(sec_file), "--workspace", str(ws), "--section-id", "intro_sec01", "--min-chars", "0", "--json"],
            )
            d_miss_ev = json.loads(r_miss_ev.stdout)
            self.assertTrue(
                any("EV-001" in w for w in d_miss_ev.get("warnings", [])),
                f"Expected missing EV-001 warning, got: {d_miss_ev.get('warnings')}",
            )

            # 4. Real evidence [EV-101] enables hallucinated [EV-999] hard error
            (ws / "evidence" / "vol0_evidence.md").write_text(
                "### [EV-101] L县效能办回访记录\n"
                "- **citation**: L县效能办. 基层减负专项回访通报[Z]. 2020.\n"
                "- **type**: archive\n"
                "- **sections**: intro_sec01\n\n"
                "该份通报详细记录了全镇二十三个行政村在政务巡查电子化改造后的台账数量变化与工作群增减过程，确认线上打卡并未取代纸质卷宗。\n",
                encoding="utf-8",
            )
            sec_file.write_text(
                "L县回访数据证实了防御性留痕均衡 [EV-101]，但另有一则来源不明的记录 [EV-999]。\n",
                encoding="utf-8",
            )
            r_halluc = run_py(
                verify_script,
                [str(sec_file), "--workspace", str(ws), "--section-id", "intro_sec01", "--min-chars", "0", "--mark-failed", "--json"],
            )
            self.assertEqual(r_halluc.returncode, 1, f"Hallucinated EV-999 should fail: {r_halluc.stdout}")
            d_halluc = json.loads(r_halluc.stdout)
            self.assertFalse(d_halluc["pass"])
            self.assertTrue(any("EV-999" in e for e in d_halluc.get("errors", [])), d_halluc.get("errors"))

            # 5. --mark-failed updates status == "review_failed", actual_cn_chars, and emits marked_failed: True
            self.assertTrue(d_halluc.get("marked_failed"), d_halluc)
            updated_outline = json.loads(outline_path.read_text(encoding="utf-8"))
            sec_meta = updated_outline["sections"][0]
            self.assertEqual(sec_meta["status"], "review_failed")
            self.assertGreater(sec_meta.get("actual_cn_chars", 0), 0)

    def test_16_validate_architecture_and_workspace_upgrade(self):
        init_script = SCRIPTS_DIR / "init_book_project.py"
        validate_script = SCRIPTS_DIR / "validate_architecture.py"
        with tempfile.TemporaryDirectory() as tmp:
            ws = Path(tmp) / "ws"
            res = run_py(init_script, ["--target", str(ws), "--title", "架构验证专著", "--no-git"])
            self.assertEqual(res.returncode, 0, res.stderr)

            # Broken workspace: undefined key_concepts, invalid first_introduced_in, missing EV ID in real evidence mode
            (ws / "architecture" / "00_core_thesis.md").write_text(
                "# 核心论点\n\n数字化留痕在问责压力下会催生防御性共谋均衡。\n",
                encoding="utf-8",
            )
            (ws / "evidence" / "vol0_evidence.md").write_text(
                "### [EV-101] 田野访谈档案\n"
                "- **citation**: 周雪光. 中国国家治理的制度逻辑[M]. 北京: 三联书店, 2017.\n"
                "- **type**: literature\n"
                "- **sections**: intro_sec01\n\n"
                "系统阐述了上下级控制权分配与基层共谋行为的结构性逻辑，为本文剖析数字留痕背景下的避责激励提供了核心分析基准与比较视野。\n",
                encoding="utf-8",
            )
            concepts_path = ws / "architecture" / "01_concept_dictionary.json"
            broken_concepts = {
                "book_title": "架构验证专著",
                "core_concepts": [
                    {
                        "id": "C01",
                        "term": "防御性留痕均衡",
                        "en_term": "Defensive Trace Equilibrium",
                        "definition": "高频督查与问责并存下的低效稳定状态。",
                        "analytical_level": "cross-level",
                        "boundary_conditions": "适用于因果模糊且问责刚性的治理任务。",
                        "forbidden_synonyms": ["无效折腾"],
                        "first_introduced_in": "nonexistent_sec",
                    }
                ],
            }
            concepts_path.write_text(json.dumps(broken_concepts, ensure_ascii=False, indent=2), encoding="utf-8")

            outline_path = ws / "architecture" / "02_master_outline.json"
            outline = json.loads(outline_path.read_text(encoding="utf-8"))
            outline["sections"][0].update(
                {
                    "title": "经验反常与问题提出",
                    "opening_paradox": "台账总量在电子化后翻倍。",
                    "dialogue_theories": ["控制权理论"],
                    "core_mechanism": "避责激励驱动双轨留痕。",
                    "key_concepts": ["未定义概念"],
                    "required_evidence_ids": ["EV-404"],
                }
            )
            outline_path.write_text(json.dumps(outline, ensure_ascii=False, indent=2), encoding="utf-8")

            r_bad = run_py(validate_script, ["--workspace", str(ws), "--phase", "all", "--json"])
            self.assertEqual(r_bad.returncode, 1, f"Expected validation failure: {r_bad.stdout}")
            d_bad = json.loads(r_bad.stdout)
            self.assertFalse(d_bad["pass"])
            err_joined = "\n".join(d_bad["errors"])
            self.assertIn("nonexistent_sec", err_joined)
            self.assertIn("未定义概念", err_joined)
            self.assertIn("EV-404", err_joined)

            # Fix all 3 issues -> exit 0, pass == True
            broken_concepts["core_concepts"][0]["first_introduced_in"] = "intro_sec01"
            concepts_path.write_text(json.dumps(broken_concepts, ensure_ascii=False, indent=2), encoding="utf-8")
            outline["sections"][0]["key_concepts"] = ["防御性留痕均衡"]
            outline["sections"][0]["required_evidence_ids"] = ["EV-101"]
            outline_path.write_text(json.dumps(outline, ensure_ascii=False, indent=2), encoding="utf-8")

            r_ok = run_py(validate_script, ["--workspace", str(ws), "--phase", "all", "--json"])
            self.assertEqual(r_ok.returncode, 0, f"Expected validation pass: {r_ok.stdout}\n{r_ok.stderr}")
            d_ok = json.loads(r_ok.stdout)
            self.assertTrue(d_ok["pass"])

            # --upgrade restores mutated script while preserving custom thesis & outline verbatim
            status_dst = ws / "scripts" / "book_status.py"
            status_dst.write_text("# MUTATED SCRIPT\n", encoding="utf-8")
            custom_thesis = "# 自定义核心论点\n\n这里是不可覆盖的用户正文。\n"
            thesis_path = ws / "architecture" / "00_core_thesis.md"
            thesis_path.write_text(custom_thesis, encoding="utf-8")
            custom_outline_raw = outline_path.read_text(encoding="utf-8")

            r_upg = run_py(init_script, ["--target", str(ws), "--upgrade"])
            self.assertEqual(r_upg.returncode, 0, f"--upgrade failed: {r_upg.stderr}\n{r_upg.stdout}")
            d_upg = json.loads(r_upg.stdout)
            self.assertTrue(d_upg.get("upgraded"))
            self.assertEqual(
                status_dst.read_text(encoding="utf-8"),
                (SCRIPTS_DIR / "book_status.py").read_text(encoding="utf-8"),
            )
            self.assertEqual(thesis_path.read_text(encoding="utf-8"), custom_thesis)
            self.assertEqual(outline_path.read_text(encoding="utf-8"), custom_outline_raw)

    def test_17_compile_book_frontmatter_heading_shift_ev_modes_and_status(self):
        init_script = SCRIPTS_DIR / "init_book_project.py"
        compile_script = SCRIPTS_DIR / "compile_book.py"
        status_script = SCRIPTS_DIR / "book_status.py"
        with tempfile.TemporaryDirectory() as tmp:
            ws = Path(tmp) / "ws"
            res = run_py(init_script, ["--target", str(ws), "--title", "合卷测试专著", "--no-git"])
            self.assertEqual(res.returncode, 0, res.stderr)

            (ws / "evidence" / "vol0_evidence.md").write_text(
                "### [EV-101]\n"
                "- **citation**: 周雪光. 中国国家治理的制度逻辑[M]. 2017.\n"
                "- **type**: literature\n"
                "- **sections**: sec01\n\n"
                "控制权理论框架与基层治理逻辑的核心论证材料。\n",
                encoding="utf-8",
            )

            outline_path = ws / "architecture" / "02_master_outline.json"
            outline = json.loads(outline_path.read_text(encoding="utf-8"))
            outline["sections"] = [
                {
                    "order": 1,
                    "id": "sec01",
                    "volume_id": "vol0",
                    "chapter_num": 1,
                    "chapter_title": "理论基础",
                    "section_num": 1,
                    "title": "控制权视角",
                    "target_cn_chars": 3000,
                    "opening_paradox": "考核越紧越易变通。",
                    "dialogue_theories": ["控制权理论"],
                    "core_mechanism": "风险转移。",
                    "key_concepts": [],
                    "required_evidence_ids": ["EV-101"],
                    "bridge_from_prev": "开篇。",
                    "bridge_to_next": "引出第二节。",
                    "status": "done",
                    "actual_cn_chars": 80,
                },
                {
                    "order": 2,
                    "id": "sec02",
                    "volume_id": "vol0",
                    "chapter_num": 1,
                    "chapter_title": "理论基础",
                    "section_num": 2,
                    "title": "执行偏差",
                    "target_cn_chars": 3000,
                    "opening_paradox": "双轨留痕长期并存。",
                    "dialogue_theories": ["项目制"],
                    "core_mechanism": "避责均衡。",
                    "key_concepts": [],
                    "required_evidence_ids": [],
                    "bridge_from_prev": "承接第一节。",
                    "bridge_to_next": "引出第三节。",
                    "status": "review_failed",
                    "actual_cn_chars": 0,
                },
                {
                    "order": 3,
                    "id": "sec03",
                    "volume_id": "vol0",
                    "chapter_num": 1,
                    "chapter_title": "理论基础",
                    "section_num": 3,
                    "title": "边界条件",
                    "target_cn_chars": 3000,
                    "opening_paradox": "邻县并未内卷。",
                    "dialogue_theories": ["容错机制"],
                    "core_mechanism": "横向监督。",
                    "key_concepts": [],
                    "required_evidence_ids": [],
                    "bridge_from_prev": "承接第二节。",
                    "bridge_to_next": "收束。",
                    "status": "pending",
                    "actual_cn_chars": 0,
                },
            ]
            outline_path.write_text(json.dumps(outline, ensure_ascii=False, indent=2), encoding="utf-8")

            sec01_md = (
                "---\n"
                "id: sec01\n"
                "status: done\n"
                "---\n"
                "# 控制权视角\n\n"
                "## 一、内部小节\n\n"
                "既有研究揭示了组织内部的共谋激励（周雪光，2017）[EV-101]。\n\n"
                "```python\n"
                "# comment\n"
                "x = 1\n"
                "```\n"
            )
            (ws / "manuscript" / "sec01.md").write_text(sec01_md, encoding="utf-8")

            # 1. Default compile_book.py (--allow-partial)
            r_def = run_py(compile_script, ["--workspace", str(ws), "--allow-partial"])
            self.assertEqual(r_def.returncode, 0, r_def.stderr)
            book_def = (ws / "release" / "book_full.md").read_text(encoding="utf-8")
            self.assertNotIn("status: done", book_def)
            self.assertNotIn("\n# 控制权视角\n", book_def)
            self.assertIn("### 1.1 控制权视角", book_def)
            self.assertIn("#### 一、内部小节", book_def)
            self.assertIn("# comment", book_def)
            self.assertIn("周雪光. 中国国家治理的制度逻辑[M]. 2017.", book_def)

            # 2. --ev-mode footnote --cited-only
            r_fn = run_py(
                compile_script,
                ["--workspace", str(ws), "--allow-partial", "--ev-mode", "footnote", "--cited-only", "--output-name", "book_fn"],
            )
            self.assertEqual(r_fn.returncode, 0, r_fn.stderr)
            book_fn = (ws / "release" / "book_fn.md").read_text(encoding="utf-8")
            self.assertIn("[^EV-101]", book_fn)
            self.assertIn("[^EV-101]: 周雪光. 中国国家治理的制度逻辑[M]. 2017.", book_fn)

            # 3. --ev-mode strip --cited-only
            r_strip = run_py(
                compile_script,
                ["--workspace", str(ws), "--allow-partial", "--ev-mode", "strip", "--cited-only", "--output-name", "book_strip"],
            )
            self.assertEqual(r_strip.returncode, 0, r_strip.stderr)
            book_strip = (ws / "release" / "book_strip.md").read_text(encoding="utf-8")
            self.assertNotIn("[EV-101]", book_strip.split("# 附录二")[0])
            self.assertIn("（周雪光，2017）", book_strip)

            # 4. book_status.py --json
            r_stat = run_py(status_script, ["--workspace", str(ws), "--json"])
            self.assertEqual(r_stat.returncode, 0, r_stat.stderr)
            d_stat = json.loads(r_stat.stdout)
            self.assertEqual(d_stat["sections_failed"], 1)
            self.assertEqual(d_stat["missing_summaries"], ["sec01"])
            nxt = d_stat["next_pending_section"]
            self.assertEqual(nxt["id"], "sec02")
            self.assertEqual(nxt["prev_section_id"], "sec01")
            self.assertEqual(nxt["prev_summary_path"], "architecture/summaries/sec01_summary.md")
            self.assertFalse(nxt["prev_summary_exists"])

    def test_18_audit_out_mkdir_compare_conservation_and_install_sh(self):
        audit_script = SCRIPTS_DIR / "audit_chinese_prose.py"
        install_sh = REPO_ROOT / "install.sh"
        with tempfile.TemporaryDirectory() as tmp:
            tmp_dir = Path(tmp)

            # 1. --out auto-creates nested parent directories
            nested_out = tmp_dir / "nonexistent" / "nested" / "dir" / "report.md"
            r_out = run_py(audit_script, [str(AI_FIXTURE), "--out", str(nested_out)])
            self.assertEqual(r_out.returncode, 0, f"--out nested mkdir failed: {r_out.stderr}\n{r_out.stdout}")
            self.assertTrue(nested_out.exists(), "Nested report file was not created")

            # 2. --compare Chinese numerals, epistemic qualifiers, and citation year non-double-counting
            before_md = tmp_dir / "before.md"
            after_md = tmp_dir / "after.md"
            before_md.write_text(
                "涉及十七个乡镇、超过六成样本，可能与激励错配有关（周雪光，2017）。\n",
                encoding="utf-8",
            )
            after_md.write_text(
                "涉及多个乡镇、超过部分样本，必然与激励错配有关（周雪光，2017）。\n",
                encoding="utf-8",
            )
            r_cmp = run_py(audit_script, [str(before_md), "--compare", str(after_md), "--json"])
            self.assertEqual(r_cmp.returncode, 0, f"--compare failed: {r_cmp.stderr}\n{r_cmp.stdout}")
            d_cmp = json.loads(r_cmp.stdout)
            ic = d_cmp["information_conservation"]
            self.assertFalse(ic["conservation_ok"], ic)
            miss_cn = {x["token"] for x in ic["missing_chinese_numerals"]}
            self.assertIn("十七个", miss_cn)
            self.assertIn("六成", miss_cn)
            self.assertTrue(ic["qualifier_drift_warn"], ic)
            miss_qual = {x["token"] for x in ic["missing_epistemic_qualifiers"]}
            self.assertIn("可能", miss_qual)

            # Verify citation year 2017 is NOT double-counted in years when citation is dropped
            no_cit_md = tmp_dir / "no_cit.md"
            no_cit_md.write_text("涉及十七个乡镇、超过六成样本，可能与激励错配有关。\n", encoding="utf-8")
            r_cit = run_py(audit_script, [str(before_md), "--compare", str(no_cit_md), "--json"])
            self.assertEqual(r_cit.returncode, 0, r_cit.stderr)
            ic_cit = json.loads(r_cit.stdout)["information_conservation"]
            self.assertFalse(ic_cit["conservation_ok"], ic_cit)
            self.assertTrue(
                any("周雪光" in x["token"] and "2017" in x["token"] for x in ic_cit["missing_citations_author_year"]),
                ic_cit,
            )
            self.assertEqual(ic_cit["missing_years"], [], f"Citation year 2017 was double-counted in years: {ic_cit}")

            # 3. install.sh with AGY_SKILLS_DIR leaves real $HOME untouched
            real_skill_dir = Path.home() / ".gemini" / "config" / "skills" / "social-science-monograph"
            existed_before = real_skill_dir.exists()
            mtime_before = real_skill_dir.stat().st_mtime_ns if existed_before else None

            fake_skills_dir = tmp_dir / "agy_skills"
            env = {**os.environ, "AGY_SKILLS_DIR": str(fake_skills_dir)}
            r_inst = subprocess.run(
                [str(install_sh)],
                cwd=str(REPO_ROOT),
                env=env,
                capture_output=True,
                text=True,
                encoding="utf-8",
            )
            self.assertEqual(r_inst.returncode, 0, f"install.sh failed: {r_inst.stderr}\n{r_inst.stdout}")
            installed_root = fake_skills_dir / "social-science-monograph"
            self.assertTrue((installed_root / "SKILL.md").exists(), "Installed SKILL.md missing")
            for script_name in ALL_SCRIPTS:
                sp = installed_root / "scripts" / script_name
                self.assertTrue(sp.exists(), f"Missing installed script {script_name}")
                self.assertTrue(os.access(sp, os.X_OK), f"Installed script not executable: {script_name}")

            self.assertEqual(real_skill_dir.exists(), existed_before, "install.sh touched real $HOME!")
            if existed_before:
                self.assertEqual(real_skill_dir.stat().st_mtime_ns, mtime_before, "install.sh modified real $HOME!")


if __name__ == "__main__":
    suite = unittest.defaultTestLoader.loadTestsFromTestCase(TestSkillPipeline)
    runner = unittest.TextTestRunner(verbosity=2)
    result = runner.run(suite)
    sys.exit(0 if result.wasSuccessful() else 1)
