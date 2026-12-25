# 多智能体编排与断点续跑流水线蓝图 (Orchestration Templates)

当进入 **Phase 3（实证弹药库）**、**Phase 4（20 万字逐节闭环生产）**、**Phase 5（全书统稿）** 或 **存量书稿三层去 AI 味精修** 时，读取本参考手册以选择最佳多智能体编排方式。相关标准与技法见 [peer_review_rubric.md](./peer_review_rubric.md) 与 [chinese_prose_craft.md](./chinese_prose_craft.md)。

---

## 1. Phase 3：分卷实证与文献核查蜂群（Evidence Swarm）

动笔写正文前，按 `architecture/02_master_outline.json` 中的 `volumes` 拆分并行调研任务（可用 `/swarm` 或并行 `invoke_subagent`）：

### 调研员（Volume Researcher）任务卡模板
```text
你负责构建《{book_title}》之【{volume_title}】的实证与文献弹药库（输出至 {evidence_file}）。
1. 读取 architecture/00_core_thesis.md 与 architecture/02_master_outline.json 中属于 {volume_id} 的全部小节。
2. 针对每节的 opening_paradox、dialogue_theories 与 required_evidence_ids，检索并整理可核实的经典文献、历史/制度档案切片、田野案例深描细节、关键统计数据及潜在反例。
3. 每条素材参照 resources/evidence_template.md 结构分配唯一编号（如 ### [EV-101]），注明元数据字段：`- **citation**: ...`（GB/T 7714 精确出处）、`- **type**: fieldwork|archive|stat|literature`、`- **sections**: sec_id1, sec_id2`，并附不少于150纯汉字的可核验微观细节。
4. 严禁编造任何文献或年份；无法确认一二手出处的条目直接舍弃。
```

### 核查员（`@verifier` / Fact-Checker）任务卡模板
```text
审查 evidence/*.md 中的全部实证与文献条目：
1. 逐一核验作者、著作/论文题名、年份与事实陈述是否真实匹配，是否存在张冠李戴或过度演绎。
2. 先运行跨文件架构与证据库校验命令：
   python3 scripts/validate_architecture.py --workspace . --phase 3 --require-evidence --json
   检查 architecture/02_master_outline.json 中每一节的 required_evidence_ids 是否都在 evidence/ 中有充足的微观细节支撑（而非仅有一句干瘪口号或示例占位）。
3. 剔除或要求重查任何可疑条目，输出核验报告至 architecture/reviews/evidence_audit.md。
```

---

## 2. Phase 4：20 万字逐节生产与三层对抗审稿闭环

**核心铁律**：绝对禁止在主对话窗口直接连续撰写多个小节！每一节必须在**独立的全新子会话上下文**中完成起草、定量脚本检测、三层语义与词性盲审、以及信息守恒精修，写完即释放上下文，依靠磁盘状态机传递记忆；多节之间必须**按 `order` 顺序推进**，前一节摘要落地后方可进入下一节。

### 模式 A：Dynamic Workflows 脚本化流水线（通过 `run_workflow` 工具或 `/run-workflow` 触发）

调用 `run_workflow` 工具执行以下保存至 `<BOOK_DIR>/scripts/write_book_workflow.py` 的 Python 编排骨架（天然支持额度/预算暂停后重跑续接，内含顺序执行、3 轮返修备份与 `--compare` 信息守恒/限定词漂移核验，以及失败熔断 `--mark-failed` 守卫）：

- **工作目录与参数约定**：当 `<BOOK_DIR>` 不是当前主工作区（`WORKSPACES[0]`）时，调用 `run_workflow` **必须显式传入 `Cwd="<BOOK_DIR>"`**（或在 `Args` 中传入 `book_dir`），示例：`run_workflow(ScriptPath="<BOOK_DIR>/scripts/write_book_workflow.py", Cwd="<BOOK_DIR>", Args={"max_sections": 5, "max_tokens": 2000000, "max_seconds": 3600}, Description="Draft and review pending monograph sections")`。
- **无人值守沙盒注意**：`run_workflow` 在后台运行期间无法向用户弹窗请求权限审批；请确保书稿工程已通过 `init_book_project.py` 将 `scripts/` 与 `architecture/references/` 自包含地部署在 `<BOOK_DIR>` 内，使子 Agent 在标准沙盒中零弹窗执行。

```python
import json
import os
import subprocess
from pathlib import Path

MAX_ATTEMPTS = 3
WF_ARGS = args if "args" in globals() and isinstance(args, dict) else {}
if WF_ARGS.get("book_dir"):
    os.chdir(str(WF_ARGS["book_dir"]))

REVIEW_SCHEMA = {
    "type": "object",
    "required": ["pass", "scores", "semantic_audit", "fatal_flaws", "rewrite_instructions"],
    "properties": {
        "pass": {"type": "boolean"},
        "scores": {
            "type": "object",
            "required": [
                "mechanism_depth",
                "empirical_granularity",
                "theoretical_dialogue",
                "concept_rigor",
                "prose_tension",
            ],
            "properties": {
                "mechanism_depth": {"type": "integer"},
                "empirical_granularity": {"type": "integer"},
                "theoretical_dialogue": {"type": "integer"},
                "concept_rigor": {"type": "integer"},
                "prose_tension": {"type": "integer"},
            },
        },
        "semantic_audit": {
            "type": "object",
            "required": [
                "synonym_renaming_heavy_paras",
                "false_connectors",
                "conclusion_colons",
                "high_isomorphism_triplets",
                "pos_inference_flaws",
            ],
            "properties": {
                "synonym_renaming_heavy_paras": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "段内同义重命名 >=2组 的重灾段落定位与轮换词链",
                },
                "false_connectors": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "表面有连接词实际关系不清的段间接口（及 >=6 明确承接连环预警）",
                },
                "conclusion_colons": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "冒号分类判为『结论提示』的正文句子（排除空转提示 X 级与引语）",
                },
                "high_isomorphism_triplets": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "判为『高度同构』的连续三句组定位与骨架",
                },
                "pos_inference_flaws": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "词性搭配与推导缺陷：一词统摄不相称宾语、前提越界、限定词篡改、隐喻串画（含可确定/较可能/待上下文）",
                },
            },
        },
        "fatal_flaws": {"type": "array", "items": {"type": "string"}},
        "rewrite_instructions": {
            "type": "string",
            "description": "具体到段落的手术级最小改动指令，必须强制信息守恒（保留数字、中文数量词、年份、百分比、引证、行动者与限定词，严禁虚构事实，保护引语与 X 级项）",
        },
    },
}


def run_json_cmd(cmd):
    proc = subprocess.run(cmd, capture_output=True, text=True)
    if proc.stdout.strip():
        try:
            return proc.returncode, json.loads(proc.stdout)
        except json.JSONDecodeError:
            pass
    return proc.returncode, {"pass": False, "errors": [proc.stderr.strip() or proc.stdout.strip()]}


def summarize_candidates(cand_payload, max_items=12):
    sc = cand_payload.get("semantic_candidates", cand_payload) if isinstance(cand_payload, dict) else {}
    keys = [
        "paragraphs_for_renaming",
        "paragraph_transitions",
        "colon_sentences",
        "isomorphic_triplets",
        "pos_collocation_candidates",
    ]
    summary = {}
    for k in keys:
        items = sc.get(k, [])
        if isinstance(items, list):
            summary[k] = {"count": len(items), "samples": items[:max_items]}
        else:
            summary[k] = items
    return summary


outline_path = Path("architecture/02_master_outline.json")
outline = json.loads(outline_path.read_text(encoding="utf-8"))
sections = sorted(outline["sections"], key=lambda s: s["order"])
volumes = {v["volume_id"]: v["evidence_file"] for v in outline.get("volumes", [])}

pending = [
    s for s in sections
    if s.get("status") != "done" or not Path(f"manuscript/{s['id']}.md").exists()
]
if WF_ARGS.get("max_sections"):
    pending = pending[: int(WF_ARGS["max_sections"])]
log(f"Found {len(pending)}/{len(sections)} pending sections to produce.")


async def produce_one_section(sec):
    sid = sec["id"]
    md_path = f"manuscript/{sid}.md"
    idx = next(i for i, x in enumerate(sections) if x["id"] == sid)
    prev_id = sections[idx - 1]["id"] if idx > 0 else None
    prev_summary = (
        f"architecture/summaries/{prev_id}_summary.md"
        if prev_id and Path(f"architecture/summaries/{prev_id}_summary.md").exists()
        else "（本书开篇首节，无前节摘要）"
    )
    ev_file = volumes.get(sec["volume_id"], "evidence/")
    style_anchor_note = (
        "architecture/style_anchor.md（存在！指纹指标与句风冲突时以本文件为最高准绳）"
        if Path("architecture/style_anchor.md").exists()
        else "（未配置 architecture/style_anchor.md，按默认学术散文标准执行）"
    )

    phase(f"Draft & Review: {sid}")
    drafter = agent(role=f"Author {sid}")

    draft_prompt = f"""请严格遵循根目录 GEMINI.md 最高准则与 `architecture/references/chinese_prose_craft.md`（若不在项目内则读取技能目录对应参考文件），撰写专著小节 `{sid}`（《{sec['title']}》）并保存至 `{md_path}`。
必读上下文文件（仅读这些文件，保持注意力纯粹）：
1. `architecture/00_core_thesis.md`（全书核心公理）
2. `architecture/01_concept_dictionary.json`（核心概念强类型词典）
3. 风格锚点：{style_anchor_note}
4. 前一节衔接摘要：`{prev_summary}`
5. 本卷已核实实证库：`{ev_file}`
6. 本节总纲任务卡：{json.dumps(sec, ensure_ascii=False)}

硬性指标与交稿前命令：
- 纯汉字字数 >= {sec.get('target_cn_chars', 4200)} 字；
- 四步学术推演：具体悖论/历史切片切入 -> 点名既有范式盲区 -> 微观行动者激励与制度摩擦深描 -> 边界条件与反例回应；
- 写完后先运行引号规范化：`python3 scripts/audit_chinese_prose.py {md_path} --fix-quotes`；
- 再运行硬门禁：`python3 scripts/verify_section.py {md_path} --section-id {sid}`（默认 `--min-prose-score 70`）并修复所有报错，再汇报完成。"""

    await drafter(draft_prompt, schema={"type": "string"})

    passed = False
    gate_res = {}
    review = {}
    last_compare = {}

    for attempt in range(1, MAX_ATTEMPTS + 1):
        _, gate_res = run_json_cmd(
            ["python3", "scripts/verify_section.py", md_path, "--section-id", sid, "--json"]
        )
        _, cand_res = run_json_cmd(
            ["python3", "scripts/audit_chinese_prose.py", md_path, "--workspace", ".", "--candidates", "--json"]
        )
        cand_summary = summarize_candidates(cand_res)
        prose_summary = gate_res.get("prose_audit", {})
        compare_note = (
            json.dumps(last_compare, ensure_ascii=False)
            if last_compare
            else "（首轮盲审，尚无改写前后对比记录）"
        )

        review = await agent(
            f"""请作为最严苛的匿名审稿人（Reviewer #2），依据 `architecture/references/peer_review_rubric.md`（若不在工作区则读技能目录），对照 `architecture/00_core_thesis.md`、`architecture/01_concept_dictionary.json`、风格锚点 `{style_anchor_note}`、前一节摘要 `{prev_summary}` 及本节任务卡 {json.dumps(sec, ensure_ascii=False)}，严格审阅 `{md_path}`：

【脚本层汇总 (Layer 1)】
- 硬门禁 errors：{json.dumps(gate_res.get('errors', []), ensure_ascii=False)}
- prose_audit 摘要：{json.dumps(prose_summary, ensure_ascii=False)}
- 上轮改写信息守恒与限定词漂移（--compare）：{compare_note}
- 提示：引号 `“…”`/`「…」` 与 `>` 块引用内一手史料已遮蔽豁免，严禁误改；Tier C 节奏遥测不作硬打回依据。

【语义与词性候选摘要 (Layer 2)】
{json.dumps(cand_summary, ensure_ascii=False)}

【盲审与输出要求】
1. 逐项评估五维分数（均须 >= 8/10 方可通过）。
2. 对照候选摘要完成四项封闭标签语义判读（段内同义重命名 / 段间衔接接口与 >=6 连环 / 正文冒号分类 / 连续三句同构）及词性搭配与推导审计（一词统摄不相称宾语、前提条件越界、限定词篡改、隐喻中途换画面），填入 `semantic_audit` 五个字段。
3. 严守 X 级反误伤边界（序数词小标题、实质性“这意味着”、空转句引列表、正文研究设问、有据概括与精确数字永不误改，禁止为拉高 CV 机械切碎长句）；比喻贴切度（H 级）只标出供作者确认。
4. 若任一维度 < 8 分、脚本 `errors` 非空、`last_compare` 显示 `conservation_ok=false` 或出现未解释的 `qualifier_drift_warn`，或 `semantic_audit` 命中确定性严重缺陷，必须设 `pass=false`。
5. `rewrite_instructions` 必须遵循**最小改动与信息守恒**：明确要求保留全部数字、中文数量词、年份、百分比、`（作者，年份）`/`[EV-...]` 引证、行动者与限定词（可能/部分/仅在…时），严禁虚构事实。""",
            schema=REVIEW_SCHEMA,
            role=f"Reviewer#2 {sid} (R{attempt})",
        )

        if gate_res.get("pass") and review.get("pass"):
            log(f"[{sid}] Passed Hard-Gate & Reviewer #2 on round {attempt}!")
            passed = True
            break

        if attempt < MAX_ATTEMPTS:
            before_path = Path(f"architecture/reviews/{sid}_r{attempt}.before.md")
            before_path.parent.mkdir(parents=True, exist_ok=True)
            before_path.write_text(Path(md_path).read_text(encoding="utf-8"), encoding="utf-8")

            fix_prompt = f"""`{md_path}` 未通过第 {attempt} 轮审稿门禁：
- 脚本硬门禁报错：{json.dumps(gate_res.get('errors', []), ensure_ascii=False)}
- 上轮信息守恒/限定词告警：{compare_note}
- 语义与词性审计缺陷：{json.dumps(review.get('semantic_audit', {}), ensure_ascii=False)}
- Reviewer #2 致命缺陷：{json.dumps(review.get('fatal_flaws', []), ensure_ascii=False)}
- 重写指令：{review.get('rewrite_instructions', '')}

改写纪律（强制）：
1. **信息守恒**：完整保留原稿中的全部数字、中文数量词（如十七个/六成）、年份、百分比、引证（`（作者，年份）` / `[EV-...]`）、行动者、否定辖域与限定词（可能/部分/仅在…时）；严禁删减字数蒙混过关，严禁虚构新事实或新出处。
2. **反误伤**：不改 `“…”`/`「…」`/`>` 引文原话，不改 X 级保护项，不为拉高句长 CV 机械切碎句子。
3. 修改完成后依次运行：
   - `python3 scripts/audit_chinese_prose.py {md_path} --fix-quotes`
   - `python3 scripts/verify_section.py {md_path} --section-id {sid}`
   确保零报错后再汇报。"""
            await drafter(fix_prompt, schema={"type": "string"})

            _, cmp_res = run_json_cmd(
                [
                    "python3",
                    "scripts/audit_chinese_prose.py",
                    str(before_path),
                    "--compare",
                    md_path,
                    "--json",
                ]
            )
            ic = cmp_res.get("information_conservation", {}) if isinstance(cmp_res, dict) else {}
            if ic and (not ic.get("conservation_ok", True) or ic.get("qualifier_drift_warn")):
                last_compare = {
                    "round": attempt,
                    "before_file": str(before_path),
                    "information_conservation": ic,
                }
            else:
                last_compare = {}

    if not passed:
        fail_path = Path(f"architecture/reviews/{sid}_failed.json")
        fail_path.parent.mkdir(parents=True, exist_ok=True)
        fail_payload = {
            "section_id": sid,
            "attempts": MAX_ATTEMPTS,
            "gate_res": gate_res,
            "review": review,
            "last_compare": last_compare,
        }
        fail_path.write_text(json.dumps(fail_payload, ensure_ascii=False, indent=2), encoding="utf-8")
        subprocess.run(
            ["python3", "scripts/verify_section.py", md_path, "--section-id", sid, "--mark-failed"],
            check=False,
        )
        log(f"[{sid}] FAILED after {MAX_ATTEMPTS} attempts; saved {fail_path} and marked review_failed.")
        return False

    # Checkpoint only after passing both Hard-Gate and Reviewer #2
    await agent(
        f"读取 `{md_path}`，提炼一段 250-350 纯汉字的《高密度论证演进与未决张力摘要》（重点记录：本节已证成的核心机制增量、已用过的核心案例、留给下一节的理论悬念），写入 `architecture/summaries/{sid}_summary.md`。",
        schema={"type": "string"},
        role=f"Summarizer {sid}",
        model="flash",
    )
    subprocess.run(
        ["python3", "scripts/verify_section.py", md_path, "--section-id", sid, "--mark-done"],
        check=True,
    )
    subprocess.run(["git", "add", "manuscript/", "architecture/"], check=False)
    subprocess.run(["git", "commit", "-m", f"feat(manuscript): finalize {sid}"], check=False)
    if "tokens_used" in globals():
        log(f"[{sid}] Cumulative workflow tokens: {tokens_used().get('total_tokens', 0)}")
    return True


async def run_batch(scope=None):
    for sec in pending:
        ok = await produce_one_section(sec)
        if not ok:
            log(f"Halting sequential loop because {sec['id']} failed review gate (marked review_failed).")
            break


budget_kwargs = {}
for key in ("max_tokens", "max_agents", "max_seconds"):
    if WF_ARGS.get(key) is not None:
        budget_kwargs[key] = int(WF_ARGS[key])

if budget_kwargs and "with_budget" in globals():
    try:
        await with_budget(run_batch, **budget_kwargs)
    except BudgetExceeded as exc:
        log(f"Stopped gracefully on workflow budget limit ({exc}); completed sections are checkpointed on disk.")
else:
    await run_batch()
```

### 模式 B：标准主从子智能体循环（在常规对话或 `/goal` 中直接由主 Agent 调度）

若未启动 `/run-workflow`，主 Agent 充当轻量级状态机调度器（主对话本身**不直接写几千字正文**，保持主上下文极度精简），**严格按 `order` 顺序单节推进**：
1. 运行 `python3 scripts/book_status.py --next-only` 获取下一待写模块 `sec`（含 `prev_section_id`、`prev_summary_path`、`prev_summary_exists`）。
2. 调用 `invoke_subagent`（`TypeName: "self"`, `Workspace: "inherit"`）派发**独立撰稿子智能体**：要求先读 `GEMINI.md`、`architecture/references/chinese_prose_craft.md`（及存在的 `architecture/style_anchor.md`）与本节必读上下文，完成 `manuscript/{sid}.md` 后依次运行：
   - `python3 scripts/audit_chinese_prose.py manuscript/{sid}.md --fix-quotes`
   - `python3 scripts/verify_section.py manuscript/{sid}.md --section-id {sid}`（默认 `--min-prose-score 70`）
   零报错后再汇报。
3. 主 Agent 随即执行两项只读探测，提取摘要数据：
   - `python3 scripts/verify_section.py manuscript/{sid}.md --section-id {sid} --json`（取 `errors` 与 `prose_audit`）
   - `python3 scripts/audit_chinese_prose.py manuscript/{sid}.md --workspace . --candidates --json`（取 `semantic_candidates` 摘要）
4. 调用 `invoke_subagent`（`TypeName: "self"`, `Workspace: "inherit"`）派发**独立 Reviewer #2 子智能体**，传入上述脚本结果、候选摘要以及上一轮改写的 `last_compare`（如有），严格依据 [peer_review_rubric.md](./peer_review_rubric.md) 执行五维盲审与三层去 AI 味/词性推导审计，并按 `semantic_audit` 五字段输出 JSON；重写指令必须显式要求**信息守恒**（保留数字、中文数量词、引证、行动者与限定词，不造假）。
5. 若未通过且未满 3 轮（`MAX_ATTEMPTS = 3`）：主 Agent **必须先备份** `manuscript/{sid}.md` 至 `architecture/reviews/{sid}_r{attempt}.before.md`，再用 `send_message` 将硬门禁报错、`last_compare` 告警、`semantic_audit` 与重写指令发回给撰稿子智能体做最小改动精修；精修后重跑 `--fix-quotes`、`verify_section.py`，并**强制执行** `python3 scripts/audit_chinese_prose.py architecture/reviews/{sid}_r{attempt}.before.md --compare manuscript/{sid}.md --json`，将 `information_conservation` 缺失项或 `qualifier_drift_warn` 记入 `last_compare` 送交下一轮 Reviewer #2 复核。
6. 若 **3 轮后仍未通过**：将 `gate_res`、`review` 与 `last_compare` 写入 `architecture/reviews/{sid}_failed.json`，执行 `python3 scripts/verify_section.py manuscript/{sid}.md --section-id {sid} --mark-failed`（状态置为 `review_failed`），**严禁执行摘要生成、`--mark-done` 或 `git commit`**，立即熔断停机并上报人工介入。
7. 唯有通过硬门禁与 Reviewer #2 后，才生成 `architecture/summaries/{sid}_summary.md`，运行 `python3 scripts/verify_section.py manuscript/{sid}.md --section-id {sid} --mark-done` 并 `git commit`，再推进下一节。

---

## 3. Phase 5：全书终审统稿（Chief Editor Global Pass）

当 `book_status.py` 显示 `all_done: true` 时：
1. **全局脉络体检**：
   - 先运行 `python3 scripts/validate_architecture.py --workspace . --phase all --require-evidence --json`，确保架构、概念引用、全书正文 `[EV-...]` 与已完成小节摘要文件无断链或遗留占位符。
   - 派发“总主编 Agent”一次性读取 `architecture/summaries/*_summary.md`（50 节 × 300 字 ≈ 1.5 万字，完全装得进单次高注意力窗口！），诊断跨卷案例重复消费与核心概念漂移。
   - 可选批量运行 `python3 scripts/audit_chinese_prose.py manuscript/ --workspace . --json`，扫描全书残余高频病灶或风格漂移。
   - **出版级“三审三校”与跨章查重**：运行 `python3 scripts/press_proofread.py manuscript/ --workspace . [--presets general_cn_policy,law_and_governance] [--max-hits 0] --check-duplicates --out release/editorial_proofreading_report.md`（内地出版项目加 `--press-check`），排查政治安全风险（高风险项永不截断）、政策术语差错、近似段落、重复数据与重复 `[EV-...]` 案例。
   - 输出 `architecture/global_polish_plan.json`（仅列出需微调的小节 ID 与具体手术指令）。
2. **靶向微创手术**：按清单逐节微调过渡段或替换重复副案例（若涉及系统性文气精修，转入下文第 4 节独立流水线；涉及三审三校修订，转入第 5 节），每改一节必须重新跑过 `verify_section.py`。
3. **一键编译发行**：运行以下命令输出终稿（含 Frontmatter 剥离、小节内部标题层级自动下移、概念索引、参考文献总目与字数审计报告）：
   ```bash
   # --ev-mode: footnote（将 [EV-...] 转为脚注）| strip（剥离 [EV-...] 保留作者年份）| keep（保留原标）
   python3 scripts/compile_book.py --ev-mode footnote --cited-only --formats md,docx,epub [--reference-doc style.docx] [--strict-export]
   ```

---

## 4. 存量书稿三层去 AI 味与中文学术文气精修独立流水线（De-AI Polish Workflow）

本流水线对应 `Path C`，专用于对**已有草稿、单章初稿或已完成但文气偏“机味”的存量书稿**执行零编造、信息守恒的定点精修，可独立于 Phase 4 生产流程运行。

### 改写范围声明（开工前约定）
沿用 `shuorenhua` 边界分级，明确本次精修允许动用的幅度：
- **`in-place`（句内原位改）**：只改句内措辞、动宾搭配与标点，不删句、不并句、不重排。
- **`bounded`（保句结构改，默认推荐）**：允许局部精简套话壳，但不删有信息的整句、不重排段落；纯空话整句暂留原文，在文外清单单列“建议删除`【待确认】`”。
- **`structural`（结构级精修，须用户显式授权）**：允许拆解伪清单为链式论证、重构“搭柜子”文献综述或调整过渡接口，但严格保留全部事实、引证与章节层级。

### 四步执行闭环

#### Step 1：全量定量检测与候选抽取（先留底，再诊断）
1. **建立不可变备份**：将目标文稿复制至临时对比路径（如 `cp manuscript/{sid}.md /tmp/{sid}.before.md`），留作 Step 4 信息守恒对照基准。
2. **核查风格基准**：若工作区存在 `architecture/style_anchor.md`，优先读取；所有破折号与句式倾向均以该文件为准。
3. **运行定量检测 + 语义候选抽取**：
   ```bash
   python3 scripts/audit_chinese_prose.py manuscript/{sid}.md --workspace . --json --candidates --out /tmp/{sid}_audit_before.json
   python3 scripts/verify_section.py manuscript/{sid}.md --section-id {sid} --min-prose-score 70 --json
   ```
   *(若精修对象为非完整小节片段，可在 `verify_section.py` 中附加 `--min-chars 0`；若仅做体检不拦门禁，可用 `--min-prose-score 0`。)*
4. 记录 Tier A / B / F 命中明细、Tier C 遥测基线（**只读，不作目标值追求**），以及 `x_tier_protected_notes` 列出的受保护信号数量。

#### Step 2：四项封闭标签语义判读 + 词性推导审计（安全直改 vs `【待确认】` 分流）
对照 [peer_review_rubric.md](./peer_review_rubric.md) 第二节协议，对 `--candidates` 输出逐条独立打标（只用封闭标签、拿不准选 `无法判断`），结合 `chinese-pos-expression-audit` 词性检查，将全部发现严格分为三类：

| 分流桶 | 纳入标准 | 处置方式 |
| :--- | :--- | :--- |
| **A. 安全直改项** | 零歧义 Tier A 套话/职场黑话、明确 `B01–B09` 病灶（除缺来源的 `B05`）、`bold_lead_list_lines` 伪卡片、`straight_quote_cjk_hits`、已确认为 `结论提示` 的冒号、确认为同概念轮换的 `同义重命名`（统一回原名）、`可确定` 的一词统摄双宾语拆配（如“缩短时间，降低错误率”） | 直接纳入 Step 3 手术清单执行 |
| **B. 审慎确认项（`【待确认】`）** | 依赖作者意图、需补新实证或涉及范围变更的条目：缺出处的 `B05` 无源归属（`研究表明`/`有学者指出`，**绝不编造文献或擅删论断**）、H 级跨画面隐喻贴切度、`有关但转换突然` 的逻辑跳跃、存在两种实质不同读法的修饰歧义、以及 `bounded` 模式下拟删的纯空整句 | **暂不动正文**，在审修报告中逐条列明：原句位置、问题类别、所需信息/两种改法取舍，标为 `【待确认】` 交由作者/主编裁定 |
| **C. 明确豁免项（永不改）** | `“…”`/`「…」`/`>` 块引用内一手史料与访谈原话；X 级保护项（序数词小标题、实质性“这意味着”、空转句引列表、正文研究设问、有据概括与精确数字本身、自然句长节奏）；`style_anchor.md` 明确允许的作者指纹 | 原样保留，在报告中注明豁免原因，防止后续环节误改 |

#### Step 3：最小改动与信息守恒改写 + 引号标准化
1. 仅针对 **A 桶（安全直改项）** 及作者明确放行的 **B 桶项** 逐处下刀，遵循六条铁律：
   - **最小改动**：一处病灶只动解决该问题必需的字词，不顺手润色相邻正常句子。
   - **信息守恒**：原文的每个数字、中文数量词、年份、百分比、引证编号、`（作者，年份）`、行动者、否定辖域与限定词（`可能`/`部分`/`通常`/`仅在…时`/`超过`）必须完整对应保留，严禁升级判断强度或补写原文没有的机制与数据。
   - **不制造参差**：绝不为了拉高 `sentence_len_cv` 而机械切碎长句、拆分段落或强塞“说白了/老实说”。
   - **结构不动**：保留标题层级、序数编号、图表、代码块与公式位置（除非用户显式授权 `structural` 模式）。
   - **引文不动**：`“…”`、`「…」`、`>` 块引用内原话一字不改。
   - **溯源记录**：每处改动记录 `原文片段 → 改后片段 + 规则编号/语义标签`，无法指明依据的改动一律撤销。
2. 改写保存后，运行引号安全标准化（自动跳过 YAML frontmatter、代码块/行内代码、Markdown 链接与 HTML 标签）：
   ```bash
   python3 scripts/audit_chinese_prose.py manuscript/{sid}.md --fix-quotes
   ```

#### Step 4：`--compare` 信息守恒对照报告与回归门禁
1. **生成前后对比与信息守恒审计报告**：
   ```bash
   python3 scripts/audit_chinese_prose.py /tmp/{sid}.before.md --compare manuscript/{sid}.md --out release/{sid}_deai_compare_report.md
   ```
   *(若需供下游脚本自动解析，追加 `--json` 选项；`--out` 会自动创建缺失父目录。)*
2. **报告核验要点**：
   - **定量指标方向**：核对 Tier A / B / F 拟改项是否清零或给出合理保留说明；检查 Tier C 句长 CV / 段落分布未出现大幅人工摆动。
   - **信息守恒与限定词漂移核查**：逐项检查报告列出的 **丢失数字/中文数量词/年份/百分比**、**丢失 `（作者，年份）` / `[EV-...]` 引用** 以及 **`qualifier_drift_warn`（认识论限定词减少）**——只要存在任何非预期丢失或判断强度升级，必须立即回补至改后稿并重新跑 `--compare`。
3. **回归门禁验收**：
   ```bash
   python3 scripts/verify_section.py manuscript/{sid}.md --section-id {sid} --min-prose-score 70
   ```
   确认零报错后，向作者交付终稿及 `release/{sid}_deai_compare_report.md`（若仍有 `【待确认】` 项，附在回复末尾等待裁定；不得把待补来源或猜测直接塞进正文）。

---

## 5. 出版社责任编辑“三审三校”与跨章查重专项流水线（Press Editorial Proofreading Workflow）

本流程对应 [editorial_proofreading.md](./editorial_proofreading.md)，适用于拟交付出版社审读的专著、区域发展报告与政策研究著作（可单独执行某一维度，或执行五维全量审校）：

1. **选择审校口径与术语预设**：
   - 一般学术专著：`--profile academic`（默认）
   - 中国内地出版社/党政政策研究著作：`--press-check`（等同 `--profile cn-press`，或已在 `architecture/02_master_outline.json` 中预设 `"press_profile": "cn-press"`）
   - 术语预设：默认加载 `general_cn_policy,eco_energy_regional`；可用 `--presets general_cn_policy,law_and_governance`（或 `--presets none`）按需切换，或在 `02_master_outline.json` 中通过 `"terminology_presets"` 持久化。
2. **执行脚本扫描并导出标准审校报告**：
   ```bash
   # 单章/单文件综合审校
   python3 scripts/press_proofread.py manuscript/{sid}.md --workspace . [--press-check] [--presets general_cn_policy,law_and_governance] --out release/{sid}_editorial_report.md

   # 全书五维审校（--max-hits 0 全量输出）+ 跨章重复内容检测（近似段落/重复数据/重复 [EV-...] 案例）
   python3 scripts/press_proofread.py manuscript/ --workspace . [--press-check] [--presets general_cn_policy,law_and_governance] --max-hits 0 --check-duplicates --out release/editorial_proofreading_report.md
   ```
3. **人工/责任编辑智能体复核与优先级处置**：
   按 `政治安全（🔴高风险必清零且永不截断）> AI 文体痕迹（定义泛滥/骑墙和稀泥/过渡套语扎堆）> 政策术语规范（预设词库与跨章缩略语展开）> 论证与对策四要素 > 文字数字与标点规范 > 跨章重复消解` 的顺序处理；对引文内出现的敏感词与规划简称核查语境而不擅改一手原话。
4. **回写后双重回归验证**：
   修改完毕后重跑 `verify_section.py [--press-check]` 确认零报错，并在全书阶段重跑 `press_proofread.py manuscript/ --check-duplicates` 确认高重复项已消解后再执行 `compile_book.py --ev-mode footnote --cited-only`。

