# Social Science Monograph Engine (`Book-as-Code` for Antigravity / `agy`)

面向 **Google Antigravity（`agy` CLI / App / IDE）** 的 20 万字级原创社科专著多智能体创作工程 Skill 与插件包。

将长篇学术专著创作转化为 **Book-as-Code（书籍即代码）** 编译工程：通过**磁盘状态机外部记忆 + 苏格拉底理论破壁 + 史料核查蜂群 + 独立上下文单节深描 + 三层中文去 AI 味与词性推导审计引擎 + Reviewer #2 毒舌同行盲审 + 5 小时额度耗尽零损耗断点续跑**，彻底解决大模型长文写作中的上下文坍塌、概念漂移、文献幻觉、翻译腔与字数缩水问题。

---

## 目录结构

```text
agy-social-science-monograph/
├── plugin.json                                     # Antigravity 原生插件清单（v1.3.1，支持 agy plugin install & validate --strict）
├── assets/
│   └── logo.svg                                    # 128×128 双主题适配插件图标
├── install.sh                                      # 独立全局 Skill 安装脚本（支持 AGY_SKILLS_DIR 覆盖）
├── CHANGELOG.md                                    # 版本变更日志（1.0.0–1.3.1）
├── LICENSE                                         # MIT 开源许可证
├── .github/workflows/ci.yml                        # GitHub Actions CI（Python 3.10–3.12 回归测试与安装冒烟）
└── skills/
    └── social-science-monograph/
        ├── SKILL.md                                # 核心路由决策树（Path A/B/C）与 Phase 0–5 执行协议
        ├── scripts/
        │   ├── md_utils.py                         # 共享 Markdown 解析、遮蔽（Frontmatter/代码/引语/书名号）与汉字计数模块
        │   ├── init_book_project.py                # 专著工程脚手架初始化器（支持 --press-profile 与 --upgrade 无损升级）
        │   ├── validate_architecture.py            # 跨文件架构 Schema、占位符与 [EV-...] 证据库一致性校验器
        │   ├── audit_chinese_prose.py              # 三层中文去 AI 味量化审计、引文遮蔽、候选提取、引号修复与信息守恒对比器
        │   ├── press_proofread.py                  # 出版级“三审三校”五维审校器（双口径/模块化词库/跨章缩略语/查重）
        │   ├── verify_section.py                   # 单节纯汉字数、列表率、概念/证据一致性、文气分与出版合规硬门禁
        │   ├── book_status.py                      # 分卷字数进度看板（含 review_failed 与缺失摘要统计）与断点定位器
        │   └── compile_book.py                     # 全书合卷编译器（标题层级平移 + --ev-mode keep/footnote/strip + docx/epub）
        ├── resources/
        │   ├── GEMINI.book.md                      # 注入书稿根目录的全书学术宪法、反翻译腔与三审三校体例准则
        │   ├── evidence_template.md                # 结构化 [EV-...] 实证与文献档案模板（GB/T 7714 示例）
        │   ├── concept_dictionary.schema.json      # 原创概念强类型词典 JSON Schema
        │   ├── master_outline.schema.json          # 50 节总控状态机大纲 JSON Schema（含 press_profile 与 terminology_presets）
        │   └── terminology_presets/                # 模块化政策与行业术语预设库（general_cn_policy / eco_energy_regional / law_and_governance）
        └── references/
            ├── chinese_prose_craft.md              # 中文社科专著学术语体、词性搭配审计、病灶手术库与 X 级防误伤手册
            ├── editorial_proofreading.md           # 出版社“三审三校”规范、双口径政治/术语核查、对策四要素与查重标准
            ├── orchestration_templates.md          # /swarm、/run-workflow 编排脚本及去 AI/三审三校独立流水线（Section 4–5）
            └── peer_review_rubric.md               # Reviewer #2 五维盲审量表、三层审计协议与 6 组手术重构范例
```

---

## 三层中文去 AI 味与学术文气审计引擎（v1.1.0 → v1.3.0）

针对中文社科专著的学术语体边界，工程集成了纯 Python 标准库编写的 `scripts/audit_chinese_prose.py`（复用共享 `scripts/md_utils.py` 解析与遮蔽器），配合语义盲审与人工护栏形成闭环：

1. **原始引文遮蔽（Quote & Blockquote Masking）**：在扫描 Tier A/B 词法与句式黑名单前，自动遮蔽 YAML Frontmatter、代码块、`>` 引用块以及 `“…”` / `「…」` 内的直接引语，避免档案史料、政策原文与田野访谈触发误报。
2. **四级量化探测 + X 级反误伤护栏**：
   - **Tier A（硬拦截）**：零风险空洞总结套话、非学术口语/互联网黑话（支持项目级 `architecture/forbidden_phrases.txt` 扩展）。
   - **Tier B（句式与翻译腔预警）**：翻案抬轿腔（`不是…而是…`）、冗余动名词化（`进行…的构建`）、`被…所…`、系动词回避（`作为…的载体`）、无源模糊归因（`B05` 整句引用窗口与收紧引用正则）、宏大铺陈、`的` 字堆砌（`B07` 在破折号/省略号处正确断句）、顿号长串与结论宣告式冒号。
   - **Tier F（排版指纹）**：破折号密度（若 `architecture/style_anchor.md` 本身高于 `2.0/千字` 则按作者锚点豁免）、分号密度、加粗导语卡片列表与混入中文的直引号。
   - **Tier C（节奏遥测）**：句长均值与变异系数、超长句、等长段三连与连接词密度，仅作遥测参考，绝不机械按句长拆分或据此判挂。
   - **X 级豁免**：序数小标题、承载实质因果推导的“这意味着”、正文研究真问题及数据支撑的概括性结论均受显式保护，禁止误改。
3. **语义与词性推导候选审计（`--candidates --json`）**：自动提取高风险片段交给 Reviewer #2 执行四项闭标签语义判断（段内同义重命名、段间虚假衔接接口、正文冒号分类、连续三句同构）与词性搭配/推导审计（动词—双宾语相称性、前提越界、限定词篡改、隐喻串画）。
4. **改稿信息守恒对比（`--compare`）与引号安全修复（`--fix-quotes`）**：安全修复包裹汉字的 ASCII 直引号（保护代码、链接与 HTML 标签），并在微创改写后逐项核验数字、中文数量词（如 `十七个`/`六成`）、年份、百分比、`（作者，年份）` / `[EV-...]` 引用以及认识论限定词漂移（`qualifier_drift_warn`）。

---

## 出版级“三审三校”、工程校验与合卷编译（v1.2.0 → v1.3.0）

整合出版社责任编辑审校标准与 Book-as-Code 工程化校验，形成可复现的审校与发行闭环，支持 **`academic`（默认学术口径）** 与 **`cn-press`（内地出版社严格口径，`--press-check`）** 双模式：

- **跨文件架构与证据库校验（`validate_architecture.py`）**：核查 `00_core_thesis.md`、`01_concept_dictionary.json`、`02_master_outline.json` Schema 与跨文件引用一致性，验证 `evidence/*.md` 结构化 `[EV-...]` 条目与正文引证零幻觉对应。
- **政治安全与出版合规**：三级风险分级（`🔴/🟡/💡`），多文件聚合不预截断且高风险项永不截断；区分引文语境与作者正文，默认模式不误伤比较政治术语，`cn-press` 模式启用完整内地出版合规词表。
- **专著级 AI 文体痕迹**：识别熟知概念重复定义泛滥（按前缀/子串豁免 `01_concept_dictionary.json` 中本节首引概念）、过度中立骑墙、过渡套语单节扎堆、小标题切割过密与虚化动词。
- **模块化政策术语预设（`terminology_presets/`）**：拆分 `general_cn_policy`、`eco_energy_regional`、`law_and_governance` 独立 JSON 预设，支持 `--presets` 或大纲 `terminology_presets` 按需启停，并支持 `architecture/custom_terminology.json` 的 `disabled_patterns` 与 `acronym_expansions`；`“十四五”/“十五五”规划` 与 `“三区三线”` 享直接引语豁免，缩略语首现展开支持跨章追踪。
- **论证结构、对策四要素、标点与跨章查重**：筛查超长段、数据堆积跳结论、空泛政策口号（过滤“全局/内部”等非机构误放行）、结语研究局限性缺失、`、和` 与统计百分比混写、嵌套书名号豁免，以及全书范围的近似段落、重复数据与重复 `[EV-...]` 案例。
- **无损工程升级与出版级编译**：`init_book_project.py --upgrade` 仅刷新脚本、Schema、自包含 `architecture/references/` 与 `architecture/terminology_presets/`；`compile_book.py` 支持剥离 Frontmatter、自动下移小节内部标题层级、`--ev-mode keep|footnote|strip`、`--cited-only`、`--reference-doc` 与 Pandoc `lang=zh-CN`。

### 常用质检、校验、审校与编译命令

```bash
# 1. 跨文件架构与实证库校验（Phase 2/3/5）
python3 scripts/validate_architecture.py --workspace . --phase all --require-evidence --json

# 2. 无损升级已有书稿工作区的脚本、参考手册与术语预设
python3 scripts/init_book_project.py --target /path/to/your-book-project --upgrade

# 3. 全量量化体检 + 语义/词性候选片段提取（JSON 输出）
python3 scripts/audit_chinese_prose.py manuscript/ch01_s01.md --candidates --json

# 4. 安全修复中文语境下的直引号（跳过 frontmatter、代码与链接）
python3 scripts/audit_chinese_prose.py manuscript/ch01_s01.md --fix-quotes

# 5. 单节硬门禁（默认 --min-prose-score 70；内地出版项目加 --press-check；失败可加 --mark-failed）
python3 scripts/verify_section.py manuscript/ch01_s01.md --section-id ch01_s01 --min-prose-score 70 --json

# 6. 改稿前后指标对比与信息守恒/限定词漂移报告
python3 scripts/audit_chinese_prose.py ch01_s01.before.md --compare manuscript/ch01_s01.md --out release/polish_report.md

# 7. 全书出版级“三审三校”五维审校（按需指定预设与 --max-hits 0）及跨章查重
python3 scripts/press_proofread.py manuscript/ --workspace . --press-check --presets general_cn_policy,law_and_governance --max-hits 0 --check-duplicates --out release/editorial_proofreading_report.md

# 8. 全书合卷编译（将 [EV-...] 转为脚注，参考文献仅列正文引用项）
python3 scripts/compile_book.py --ev-mode footnote --cited-only --formats md,docx,epub
```

---

## 安装方法

### 方式一：作为 Antigravity 原生 Plugin 安装（推荐，`agy` CLI / App / IDE 通用）

```bash
git clone https://github.com/yangmingdizi/agy-social-science-monograph.git

# 安装或覆盖更新插件（自动挂载内置 social-science-monograph Skill）
agy plugin install ./agy-social-science-monograph

# 严格模式校验插件清单与图标规范
agy plugin validate ./agy-social-science-monograph --strict
```

> **提示**：请勿同时运行 `agy plugin install` 与下方的 `./install.sh`，以免在 `~/.gemini/config/plugins/` 与 `~/.gemini/config/skills/` 中产生同名 Skill 重复加载。

### 方式二：仅安装为独立全局 Skill（不安装插件包）

```bash
git clone https://github.com/yangmingdizi/agy-social-science-monograph.git
cd agy-social-science-monograph
./install.sh
```

若 `agy` 正在运行，在输入框执行 `/skills reload` 即可热加载生效。

---

## 核心使用工作流

1. **新书立项与原创理论破壁（Path B）**：
   ```text
   /social-science-monograph /grill-me 我要撰写一部20万字的社科专著，研究方向是：【你的核心问题或直觉】
   ```
2. **启动多智能体全自动撰稿 + 三层审计盲审闭环（Phase 4）**：
   ```text
   /social-science-monograph /run-workflow 按 Phase 4 流水线顺序推进所有未完成章节，每节过硬门禁与 Reviewer #2 盲审后自动打卡提交，失败则 --mark-failed 熔断停机
   ```
3. **存量中文书稿独立去 AI 味精修与三审三校（Path C）**：
   ```text
   /social-science-monograph 按 Path C 对 manuscript/ 执行三层去 AI 味精修与三审三校（含 --check-duplicates），输出前后信息守恒与综合审校报告
   ```
4. **5 小时模型额度耗尽、刷新后一键断点续跑（Path A）**：
   ```bash
   cd /path/to/your-book-project
   agy -c -i "/social-science-monograph 继续完成剩余章节"
   ```
5. **独立命令行查看进度或编译全书**：
   ```bash
   python3 scripts/book_status.py
   python3 scripts/compile_book.py --ev-mode footnote --cited-only --formats md,docx,epub
   ```

---

## 致谢与方法论参考

本项目的中文学术去 AI 味、词性搭配推导审计、句式节奏诊断、X 级反误伤护栏、信息守恒方法论及出版级“三审三校”审校规范，吸收并适配了以下开源项目与专业审校实践：

- [chinese-pos-expression-audit (`ditingdapeng/ThinkingLearning`)](https://github.com/ditingdapeng/ThinkingLearning/tree/main/chinese-pos-expression-audit)
- [Humanizer-zh (`op7418/Humanizer-zh`)](https://github.com/op7418/Humanizer-zh)
- [shuorenhua (`MrGeDiao/shuorenhua`)](https://github.com/MrGeDiao/shuorenhua)
- [yuchi (`ZhongQuinnKing/yuchi`)](https://github.com/ZhongQuinnKing/yuchi)
- [lieflat-less-ai-tone (`larashero3-dotcom/lieflat-less-ai-tone`)](https://github.com/larashero3-dotcom/lieflat-less-ai-tone)
- `changan-proofreading`（出版社书稿“三审三校”专业审校实践与规范方法论：政治安全、专著 AI 痕迹、政策术语、论证/对策结构与跨章查重）
