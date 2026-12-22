# Social Science Monograph Engine (`Book-as-Code` for Antigravity / `agy`)

面向 **Google Antigravity（`agy` CLI / App / IDE）** 的 20 万字级原创社科专著多智能体创作工程 Skill 与插件包。

将长篇学术专著创作转化为 **Book-as-Code（书籍即代码）** 编译工程：通过**磁盘状态机外部记忆 + 苏格拉底理论破壁 + 史料核查蜂群 + 独立上下文单节深描 + Python 硬门禁反 AI 八股拦截 + Reviewer #2 毒舌同行盲审 + 5 小时额度耗尽零损耗断点续跑**，彻底解决大模型长文写作中的上下文坍塌、概念漂移、文献幻觉与字数缩水问题。

---

## 目录结构

```text
agy-social-science-monograph/
├── plugin.json                                     # Antigravity 原生插件清单（支持 agy plugin install）
├── install.sh                                      # 一键全局安装至 ~/.gemini/config/skills/
└── skills/
    └── social-science-monograph/
        ├── SKILL.md                                # 核心路由决策树与 Phase 0–5 执行协议
        ├── scripts/
        │   ├── init_book_project.py                # 专著工程脚手架初始化器
        │   ├── verify_section.py                   # 单节纯汉字数、反 AI 套话黑名单、列表率、概念一致性硬门禁
        │   ├── book_status.py                      # 分卷字数进度看板与额度刷新断点定位器
        │   └── compile_book.py                     # 全书合卷编译器（目录 + 原创概念索引 + 参考文献总目 + docx/epub）
        ├── resources/
        │   ├── GEMINI.book.md                      # 注入书稿根目录的全书学术宪法
        │   ├── concept_dictionary.schema.json      # 原创概念强类型词典 JSON Schema
        │   └── master_outline.schema.json          # 50 节总控状态机大纲 JSON Schema
        └── references/
            ├── orchestration_templates.md          # /swarm、/run-workflow Python 编排脚本与统稿模板
            └── peer_review_rubric.md               # Reviewer #2 五维盲审量表与去 AI 腔手术重构指南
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

1. **新书立项与原创理论破壁**：
   ```text
   /social-science-monograph /grill-me 我要撰写一部20万字的社科专著，研究方向是：【你的核心问题或直觉】
   ```
2. **启动多智能体全自动撰稿 + 盲审闭环**：
   ```text
   /social-science-monograph /run-workflow 按 Phase 4 流水线连续推进所有未完成章节，每节过硬门禁与 Reviewer #2 盲审后自动打卡提交
   ```
3. **5 小时模型额度耗尽、刷新后一键断点续跑**：
   ```bash
   cd /path/to/your-book-project
   agy -c -i "/social-science-monograph 继续完成剩余章节"
   ```
4. **独立命令行查看进度或编译全书**：
   ```bash
   python3 scripts/book_status.py
   python3 scripts/compile_book.py --formats md,docx,epub
   ```
