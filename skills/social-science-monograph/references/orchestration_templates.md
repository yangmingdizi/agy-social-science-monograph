# 多智能体编排与断点续跑流水线蓝图 (Orchestration Templates)

当进入 **Phase 3（实证弹药库）**、**Phase 4（20 万字逐节闭环生产）** 或 **Phase 5（全书统稿）** 时，读取本参考手册以选择最佳多智能体编排方式。

---

## 1. Phase 3：分卷实证与文献核查蜂群（Evidence Swarm）

动笔写正文前，按 `architecture/02_master_outline.json` 中的 `volumes` 拆分并行调研任务（可用 `/swarm` 或并行 `invoke_subagent`）：

### 调研员（Volume Researcher）任务卡模板
```text
你负责构建《{book_title}》之【{volume_title}】的实证与文献弹药库（输出至 {evidence_file}）。
1. 读取 architecture/00_core_thesis.md 与 architecture/02_master_outline.json 中属于 {volume_id} 的全部小节。
2. 针对每节的 opening_paradox、dialogue_theories 与 required_evidence_ids，检索并整理可核实的经典文献、历史/制度档案切片、田野案例深描细节、关键统计数据及潜在反例。
3. 每条素材必须分配唯一编号（如 [EV-101]），注明：精确学者/出处、年份、核心命题或微观事实经过（不少于150字细节，供正文深描使用）、对应小节 ID。
4. 严禁编造任何文献或年份；无法确认一二手出处的条目直接舍弃。
```

### 核查员（`@verifier` / Fact-Checker）任务卡模板
```text
审查 evidence/*.md 中的全部实证与文献条目：
1. 逐一核验作者、著作/论文题名、年份与事实陈述是否真实匹配，是否存在张冠李戴或过度演绎。
2. 检查 architecture/02_master_outline.json 中每一节的 required_evidence_ids 是否都在 evidence/ 中有充足的微观细节支撑（而非仅有一句干瘪口号）。
3. 剔除或要求重查任何可疑条目，输出核验报告至 architecture/reviews/evidence_audit.md。
```

---

## 2. Phase 4：20 万字逐节生产与对抗审稿闭环

**核心铁律**：绝对禁止在主对话窗口直接连续撰写多个小节！每一节必须在**独立的全新子会话上下文**中完成起草与审稿，写完即释放上下文，依靠磁盘状态机传递记忆。

### 模式 A：Dynamic Workflows 脚本化流水线（用户触发 `/run-workflow` 时使用）

当通过 `/run-workflow` 执行时，可基于以下 Python 编排骨架生成并保存 `scripts/write_book_workflow.py`（天然支持 5 小时额度耗尽后重跑续接）：

```python
import json
import subprocess
from pathlib import Path

REVIEW_SCHEMA = {
    "type": "object",
    "required": ["pass", "scores", "fatal_flaws", "rewrite_instructions"],
    "properties": {
        "pass": {"type": "boolean"},
        "scores": {
            "type": "object",
            "required": ["mechanism_depth", "empirical_granularity", "concept_rigor", "prose_tension"],
            "properties": {
                "mechanism_depth": {"type": "integer"},
                "empirical_granularity": {"type": "integer"},
                "concept_rigor": {"type": "integer"},
                "prose_tension": {"type": "integer"},
            },
        },
        "fatal_flaws": {"type": "array", "items": {"type": "string"}},
        "rewrite_instructions": {"type": "string"},
    },
}

outline_path = Path("architecture/02_master_outline.json")
outline = json.loads(outline_path.read_text(encoding="utf-8"))
sections = sorted(outline["sections"], key=lambda s: s["order"])
volumes = {v["volume_id"]: v["evidence_file"] for v in outline.get("volumes", [])}

pending = [
    s for s in sections
    if s.get("status") != "done" or not Path(f"manuscript/{s['id']}.md").exists()
]
log(f"Found {len(pending)}/{len(sections)} pending sections to produce.")

async def produce_one_section(sec):
    sid = sec["id"]
    idx = next(i for i, x in enumerate(sections) if x["id"] == sid)
    prev_id = sections[idx - 1]["id"] if idx > 0 else None
    prev_summary = (
        f"architecture/summaries/{prev_id}_summary.md"
        if prev_id and Path(f"architecture/summaries/{prev_id}_summary.md").exists()
        else "（本书开篇首节，无前节摘要）"
    )
    ev_file = volumes.get(sec["volume_id"], "evidence/")

    phase(f"Draft & Review: {sid}")
    drafter = agent(role=f"Author {sid}")

    draft_prompt = f"""请严格遵循根目录 GEMINI.md 最高准则，撰写专著小节 `{sid}`（《{sec['title']}》）并保存至 `manuscript/{sid}.md`。
必读上下文文件（仅读这些文件，保持注意力纯粹）：
1. `architecture/00_core_thesis.md`（全书核心公理）
2. `architecture/01_concept_dictionary.json`（核心概念强类型词典）
3. 前一节衔接摘要：`{prev_summary}`
4. 本卷已核实实证库：`{ev_file}`
5. 本节总纲任务卡：`{json.dumps(sec, ensure_ascii=False)}`

硬性指标：
- 纯汉字字数 >= {sec.get('target_cn_chars', 4200)} 字；
- 四步学术推演：具体悖论/历史切片切入 -> 点名既有范式盲区 -> 微观行动者激励与制度摩擦深描 -> 边界条件与反例回应；
- 写完后先自行运行 `python3 scripts/verify_section.py manuscript/{sid}.md --section-id {sid}` 并修复所有报错，再汇报完成。"""

    await drafter(draft_prompt, schema={"type": "string"})

    for attempt in range(1, 4):
        gate = subprocess.run(
            ["python3", "scripts/verify_section.py", f"manuscript/{sid}.md", "--section-id", sid, "--json"],
            capture_output=True, text=True
        )
        gate_res = json.loads(gate.stdout) if gate.stdout.strip() else {"pass": False, "errors": [gate.stderr]}

        review = await agent(
            f"""请作为最严苛的匿名审稿人（Reviewer #2），对照 `architecture/00_core_thesis.md`、`architecture/01_concept_dictionary.json`、前一节摘要 `{prev_summary}` 及本节任务卡 `{json.dumps(sec, ensure_ascii=False)}`，严格审阅 `manuscript/{sid}.md`：
1. 是否存在“同义反复”或只摆观点不推演微观因果机制？
2. 案例是真正融入机制深描，还是生硬贴标签？
3. 是否与前一节车轱辘话重复？是否有教科书综述腔或翻译腔？
若任一维度低于 8/10 分，或者硬门禁结果 `{json.dumps(gate_res['errors'], ensure_ascii=False)}` 非空，必须设 pass=false 并给出具体到段落的手术级重写指令。""",
            schema=REVIEW_SCHEMA,
            role=f"Reviewer#2 {sid} (R{attempt})",
        )

        if gate_res.get("pass") and review.get("pass"):
            log(f"[{sid}] Passed Hard-Gate & Reviewer #2 on round {attempt}!")
            break

        fix_prompt = f"""`manuscript/{sid}.md` 未通过第 {attempt} 轮审稿门禁：
- 脚本硬门禁报错：{json.dumps(gate_res.get('errors', []), ensure_ascii=False)}
- Reviewer #2 致命缺陷：{json.dumps(review.get('fatal_flaws', []), ensure_ascii=False)}
- 重写指令：{review.get('rewrite_instructions', '')}
请对 `manuscript/{sid}.md` 进行深度重构扩写（严禁删减字数蒙混过关），并再次运行 `python3 scripts/verify_section.py manuscript/{sid}.md --section-id {sid}` 确保零报错。"""
        await drafter(fix_prompt, schema={"type": "string"})

    # Checkpoint: generate 300-char causal bridge summary + mark done + git commit
    await agent(
        f"读取 `manuscript/{sid}.md`，提炼一段 250-350 纯汉字的《高密度论证演进与未决张力摘要》（重点记录：本节已证成的核心机制增量、已用过的核心案例、留给下一节的理论悬念），写入 `architecture/summaries/{sid}_summary.md`。",
        schema={"type": "string"},
        role=f"Summarizer {sid}",
        model="flash",
    )
    subprocess.run(
        ["python3", "scripts/verify_section.py", f"manuscript/{sid}.md", "--section-id", sid, "--mark-done"],
        check=True,
    )
    subprocess.run(["git", "add", "manuscript/", "architecture/"], check=False)
    subprocess.run(["git", "commit", "-m", f"feat(manuscript): finalize {sid}"], check=False)

await pipeline(pending, produce_one_section)
```

### 模式 B：标准主从子智能体循环（在常规对话或 `/goal` 中直接由主 Agent 调度）

若未启动 `/run-workflow`，主 Agent 充当轻量级状态机调度器（主对话本身**不直接写几千字正文**，保持主上下文极度精简）：
1. 运行 `python3 scripts/book_status.py --next-only` 获取下一待写模块 `sec`。
2. 调用 `invoke_subagent`（`TypeName: "self"`, `Workspace: "inherit"`）派发**独立撰稿子智能体**完成 `manuscript/{sid}.md` 并自检通过 `verify_section.py`。
3. 调用 `invoke_subagent`（`TypeName: "self"`, `Workspace: "inherit"`）派发**独立 Reviewer #2 子智能体**依据 `peer_review_rubric.md` 挑刺；若不达标，用 `send_message` 发回给刚才的撰稿子智能体精修。
4. 通过后，生成 `architecture/summaries/{sid}_summary.md`，运行 `python3 scripts/verify_section.py manuscript/{sid}.md --section-id {sid} --mark-done` 并 `git commit`，立即推进下一节！

---

## 3. Phase 5：全书终审统稿（Chief Editor Global Pass）

当 `book_status.py` 显示 `all_done: true` 时：
1. **全局脉络体检**：派发“总主编 Agent”一次性读取 `architecture/summaries/*_summary.md`（50 节 × 300 字 ≈ 1.5 万字，完全装得进单次高注意力窗口！），诊断：
   - 跨卷、跨章是否存在案例重复消费（例如同一历史事件在第三章和第八章被重复当主案例讲述）？
   - 核心概念从导论到结语是否存在内涵漂移或铺垫断层？
   - 输出 `architecture/global_polish_plan.json`（仅列出需微调的小节 ID 与具体手术指令）。
2. **靶向微创手术**：按清单逐节微调过渡段或替换重复副案例，每改一节必须重新跑过 `verify_section.py`。
3. **一键编译发行**：运行 `python3 scripts/compile_book.py --formats md,docx,epub` 输出终稿与字数审计报告。
