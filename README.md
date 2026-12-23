# Social Science Monograph Engine (`Book-as-Code` for Antigravity / `agy`)

面向 **Google Antigravity（`agy` CLI / App / IDE）** 的 20 万字级原创社科专著多智能体创作工程 Skill 与插件包。

将长篇学术专著创作转化为 **Book-as-Code（书籍即代码）** 编译工程：通过**磁盘状态机外部记忆 + 苏格拉底理论破壁 + 史料核查蜂群 + 独立上下文单节深描 + 三层中文去 AI 味与词性推导审计引擎 + Reviewer #2 毒舌同行盲审 + 5 小时额度耗尽零损耗断点续跑**，彻底解决大模型长文写作中的上下文坍塌、概念漂移、文献幻觉、翻译腔与字数缩水问题。

---

## 目录结构

```text
agy-social-science-monograph/
├── plugin.json                                     # Antigravity 原生插件清单（v1.2.0，支持 agy plugin install）
├── install.sh                                      # 一键全局安装至 ~/.gemini/config/skills/
└── skills/
    └── social-science-monograph/
        ├── SKILL.md                                # 核心路由决策树（Path A/B/C）与 Phase 0–5 执行协议
        ├── scripts/
        │   ├── init_book_project.py                # 专著工程脚手架初始化器（支持 --press-profile academic|cn-press）
        │   ├── audit_chinese_prose.py              # 三层中文去 AI 味量化审计、引文遮蔽、候选提取、引号修复与信息守恒对比器
        │   ├── press_proofread.py                  # 出版级“三审三校”五维审校器（双口径合规/专著AI痕迹/术语/对策/标点）与跨章查重
        │   ├── verify_section.py                   # 单节纯汉字数、列表率、概念一致性、文气分与出版合规硬门禁
        │   ├── book_status.py                      # 分卷字数进度看板与额度刷新断点定位器
        │   └── compile_book.py                     # 全书合卷编译器（目录 + 原创概念索引 + 参考文献总目 + docx/epub）
        ├── resources/
        │   ├── GEMINI.book.md                      # 注入书稿根目录的全书学术宪法、反翻译腔与三审三校体例准则
        │   ├── concept_dictionary.schema.json      # 原创概念强类型词典 JSON Schema
        │   └── master_outline.schema.json          # 50 节总控状态机大纲 JSON Schema（含 press_profile）
        └── references/
            ├── chinese_prose_craft.md              # 中文社科专著学术语体、词性搭配审计、病灶手术库与 X 级防误伤手册
            ├── editorial_proofreading.md           # 出版社“三审三校”规范、双口径政治/术语核查、对策四要素与查重标准
            ├── orchestration_templates.md          # /swarm、/run-workflow 编排脚本及去 AI/三审三校独立流水线（Section 4–5）
            └── peer_review_rubric.md               # Reviewer #2 五维盲审量表、三层审计协议与 6 组手术重构范例
```

---

## 三层中文去 AI 味与学术文气审计引擎（v1.1.0）

针对中文社科专著的学术语体边界，工程集成了纯 Python 标准库编写的 `scripts/audit_chinese_prose.py`，配合语义盲审与人工护栏形成闭环：

1. **原始引文遮蔽（Quote & Blockquote Masking）**：在扫描 Tier A/B 词法与句式黑名单前，自动遮蔽 YAML Frontmatter、代码块、`>` 引用块以及 `“…”` / `「…」` 内的直接引语，避免档案史料、政策原文与田野访谈触发误报。
2. **四级量化探测 + X 级反误伤护栏**：
   - **Tier A（硬拦截）**：零风险空洞总结套话、非学术口语/互联网黑话（支持项目级 `architecture/forbidden_phrases.txt` 扩展）。
   - **Tier B（句式与翻译腔预警）**：翻案抬轿腔（`不是…而是…`）、冗余动名词化（`进行…的构建`）、`被…所…`、系动词回避（`作为…的载体`）、无源模糊归因（`有学者指出`）、宏大铺陈、`的` 字堆砌、顿号长串与结论宣告式冒号。
   - **Tier F（排版指纹）**：破折号密度（若 `architecture/style_anchor.md` 本身高于 `2.0/千字` 则按作者锚点豁免）、分号密度、加粗导语卡片列表与混入中文的直引号。
   - **Tier C（节奏遥测）**：句长均值与变异系数、超长句、等长段三连与连接词密度，仅作遥测参考，绝不机械按句长拆分或据此判挂。
   - **X 级豁免**：序数小标题、承载实质因果推导的“这意味着”、正文研究真问题及数据支撑的概括性结论均受显式保护，禁止误改。
3. **语义与词性推导候选审计（`--candidates --json`）**：自动提取高风险片段交给 Reviewer #2 执行四项闭标签语义判断（段内同义重命名、段间虚假衔接接口、正文冒号分类、连续三句同构）与词性搭配/推导审计（动词—双宾语相称性、前提越界、限定词篡改、隐喻串画）。
4. **改稿信息守恒对比（`--compare`）与引号安全修复（`--fix-quotes`）**：安全修复包裹汉字的 ASCII 直引号（保护代码、链接与 HTML 标签），并在微创改写后逐项核验数字、年份、百分比及 `（作者，年份）` / `[EV-...]` 引用是否发生遗失或篡改。

---

## 出版级“三审三校”与跨章查重引擎（v1.2.0）

整合 `changan-proofreading` 责任编辑审校标准，新增 `scripts/press_proofread.py` 与 `references/editorial_proofreading.md`，支持 **`academic`（默认学术口径）** 与 **`cn-press`（内地出版社严格口径，`--press-check`）** 双模式：

- **政治安全与出版合规**：三级风险分级（`🔴/🟡/💡`），区分引文语境与作者正文；默认模式拦截称谓/主权硬伤不误伤比较政治术语，`cn-press` 模式启用完整内地出版合规词表。
- **专著级 AI 文体痕迹**：识别熟知概念重复定义泛滥（自动豁免 `01_concept_dictionary.json` 中本节首引概念）、过度中立骑墙（`各有其合理性`）、过渡套语单节扎堆（`由此可见/不难发现 ≥ 3 次`）、小标题切割过密与虚化动词（`助力/打造`）。
- **政策术语规范**：核查 `中国式现代化`、`新质生产力`、`“两山”理念`、`高质量发展`、`全过程人民民主`、`“十四五”/“十五五”规划`引号与 `EOD/GEP/沙戈荒` 首现全称展开，支持 `architecture/custom_terminology.json` 扩展区域词库。
- **论证结构、对策四要素与结语检查**：筛查超长段（>650 字）、数据堆积跳结论、政策建议章节空泛口号（`加强顶层设计`缺主体/时间/工具）、结语研究局限性缺失。
- **文字/数字/标点规范与跨章查重（`--check-duplicates`）**：拦截 `、和` 顿号连词连用、`百分之35` 混写、法规规划全称缺书名号，以及全书范围的**近似段落、重复数据与重复 `[EV-...]` 案例**，一键导出标准《书稿三审三校综合审校报告》。

### 常用质检与审校命令

```bash
# 1. 全量量化体检 + 语义/词性候选片段提取（JSON 输出）
python3 scripts/audit_chinese_prose.py manuscript/ch01_s01.md --candidates --json

# 2. 安全修复中文语境下的直引号（跳过 frontmatter、代码与链接）
python3 scripts/audit_chinese_prose.py manuscript/ch01_s01.md --fix-quotes

# 3. 单节硬门禁（默认 --min-prose-score 70；内地出版项目加 --press-check）
python3 scripts/verify_section.py manuscript/ch01_s01.md --section-id ch01_s01 --min-prose-score 70 --json

# 4. 改稿前后指标对比与信息守恒差异报告
python3 scripts/audit_chinese_prose.py ch01_s01.before.md --compare manuscript/ch01_s01.md --out release/polish_report.md

# 5. 全书出版级“三审三校”五维审校与跨章重复内容检测
python3 scripts/press_proofread.py manuscript/ --workspace . --press-check --check-duplicates --out release/editorial_proofreading_report.md
```

---

## 安装方法

### 方式一：一键安装为全局 Skill（推荐，App 与 `agy` CLI 通用）

```bash
git clone https://github.com/yangmingdizi/agy-social-science-monograph.git
cd agy-social-science-monograph
./install.sh
```

若 `agy` 正在运行，在输入框执行 `/skills reload` 即可热加载生效。

### 方式二：作为 Antigravity Plugin 安装

```bash
# 从本地克隆目录安装插件
agy plugin install ./agy-social-science-monograph

# 验证插件格式
agy plugin validate ./agy-social-science-monograph
```

---

## 核心使用工作流

1. **新书立项与原创理论破壁（Path B）**：
   ```text
   /social-science-monograph /grill-me 我要撰写一部20万字的社科专著，研究方向是：【你的核心问题或直觉】
   ```
2. **启动多智能体全自动撰稿 + 三层审计盲审闭环（Phase 4）**：
   ```text
   /social-science-monograph /run-workflow 按 Phase 4 流水线连续推进所有未完成章节，每节过硬门禁与 Reviewer #2 盲审后自动打卡提交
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
   python3 scripts/compile_book.py --formats md,docx,epub
   ```

---

## 致谢与方法论参考

本项目的中文学术去 AI 味、词性搭配推导审计、句式节奏诊断、X 级反误伤护栏、信息守恒方法论及出版级“三审三校”审校规范，吸收并适配了以下开源项目与专业审校实践：

- [chinese-pos-expression-audit (`ditingdapeng/ThinkingLearning`)](https://github.com/ditingdapeng/ThinkingLearning/tree/main/chinese-pos-expression-audit)
- [Humanizer-zh (`op7418/Humanizer-zh`)](https://github.com/op7418/Humanizer-zh)
- [shuorenhua (`MrGeDiao/shuorenhua`)](https://github.com/MrGeDiao/shuorenhua)
- [yuchi (`ZhongQuinnKing/yuchi`)](https://github.com/ZhongQuinnKing/yuchi)
- [lieflat-less-ai-tone (`larashero3-dotcom/lieflat-less-ai-tone`)](https://github.com/larashero3-dotcom/lieflat-less-ai-tone)
- `changan-proofreading`（用户提供的本地出版社书稿“三审三校”专业审校规范包：政治安全、专著 AI 痕迹、政策术语、论证/对策结构与跨章查重）
