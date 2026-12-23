#!/usr/bin/env python3
"""Standalone stdlib verification suite for the social-science-monograph skill pipeline."""

import ast
import json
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
        self.assertEqual(plugin.get("version"), "1.2.0", f"Expected version 1.2.0, got {plugin.get('version')}")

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
                "scripts/audit_chinese_prose.py",
                "scripts/press_proofread.py",
                "scripts/verify_section.py",
                "scripts/book_status.py",
                "scripts/compile_book.py",
            ]
            for rel in expected_files:
                self.assertTrue((ws / rel).exists(), f"Scaffold missing {rel}")
                self.assertIn(rel, summary.get("installed_files", []), f"installed_files missing {rel}")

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


if __name__ == "__main__":
    suite = unittest.defaultTestLoader.loadTestsFromTestCase(TestSkillPipeline)
    runner = unittest.TextTestRunner(verbosity=2)
    result = runner.run(suite)
    sys.exit(0 if result.wasSuccessful() else 1)
