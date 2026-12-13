<div align="center">

# 🧰 Agent Skills

**面向 AI 编程 agent 的可复用工作流 skill——从开发环境配置到规范提交、文档整理，再到安全的会话收尾。**

[![Version](https://img.shields.io/badge/version-1.2.0-blue?style=flat-square)](./CHANGELOG.zh-CN.md)
[![Skills](https://img.shields.io/badge/skills-8-8A2BE2?style=flat-square)](#-skill-目录)
[![License: MIT](https://img.shields.io/badge/license-MIT-green?style=flat-square)](./LICENSE)
[![Conventional Commits](https://img.shields.io/badge/Conventional%20Commits-1.0.0-FE5196?style=flat-square&logo=conventionalcommits&logoColor=white)](https://www.conventionalcommits.org)

适用于 **Claude Code** · **Codex** · **Gemini CLI** · **Cursor** · 以及其他可加载 `SKILL.md` skill 的 agent

[English](./README.md) · **简体中文**

</div>

---

## ✨ 亮点

- 🔒 **本地优先**。普通提交保留当前分支，明确要求时才推送。只拟稿或规划时不写入。
- 🧩 **独立安装**。Git 技能自带提交规范、分支指南和校验脚本，不要求安装其他技能。
- ✅ **由脚本校验**——内置的 Python 校验脚本会检查 `llms.txt`、`TODO.md` 和发布版本，agent 不必只靠猜测。
- 🪶 **上下文开销小**——每个 skill 只加载当前任务所需的参考文件。

## 📦 Skill 目录

### 🛠️ 开发环境

| Skill | 功能 |
|---|---|
| [**mise-guide**](./mise-guide/) | 指导 agent 使用 [mise](https://mise.jdx.dev)（多语言开发环境管理器）来管理工具版本、项目级环境变量和任务。安装或固定工具版本之前，会先与用户确认是项目级还是全局范围。 |

### 🔀 Git 与发布

| Skill | 功能 |
|---|---|
| [**git-commit-workflow**](./git-commit-workflow/) | 分析差异、生成解释性英文提交信息、按逻辑意图拆分并提交，支持分支、Worktree、多仓库及明确授权的推送。 |
| [**maintain-release-version**](./maintain-release-version/) | 在 `VERSION`、`CHANGELOG.md` 和 `package.json` 文件中统一维护同一个项目版本，并根据 Conventional Commits 逐个提交推算下一个 SemVer 版本号。 |

### 📚 文档与知识

| Skill | 功能 |
|---|---|
| [**reconcile-project-docs**](./reconcile-project-docs/) | 让项目文档与当前对话和仓库状态保持一致：修正相互矛盾的描述，删除过时内容，并保留值得沉淀的经验。 |
| [**distill-session-history**](./distill-session-history/) | 回顾近期的 agent 会话历史，提炼反复出现的问题及其解决方法，并提出可长期保留的文档更新建议。会话摘录默认会脱敏。 |
| [**maintain-llms-txt**](./maintain-llms-txt/) | 维护并校验目录级的 [`llms.txt`](https://llmstxt.org) 导航文件：找出受影响的文件，按模板填写，并检查链接与覆盖范围。 |
| [**maintain-todo-md**](./maintain-todo-md/) | 维护并校验对 git 友好的 `TODO.md`，包含 `Next` / `Backlog` / `Blocked` / `Done ✓` 几个分区。 |

### 🧹 会话生命周期

| Skill | 功能 |
|---|---|
| [**session-cleanup**](./session-cleanup/) | 为会话收尾：完成遗留事项，提交本会话产生的改动，把临时文件移入废纸篓，报告这些文件占用的空间，并告知是否可以安全关闭。绝不触碰会话记录。 |

## Git 提交工作流

只需安装 [git-commit-workflow](./git-commit-workflow/SKILL.md)。默认在当前工作树的当前分支操作，不主动维护文档、版本或创建 PR。

| 请求 | 行为 |
|---|---|
| 帮我写提交信息 | 只给英文 Conventional Commit 文本 |
| 给出拆分计划 | 说明逻辑分组、依赖和排除项，不暂存 |
| 给登录修复起一个分支名 | 仅建议名称，例如 `fix/login-timeout` |
| 拆分提交 | 精确暂存，按意图逐组提交并验证，保留无关修改 |
| 拆分提交到 main 并推送 | 核实范围、目标工作树与待推送历史，再按授权处理 |

### 旧版迁移

`git-commit-to-main` **已归档，停止更新**。[旧名称和目录](./git-commit-to-main/SKILL.md)保留为兼容入口，显式调用仍可处理本地 main 流程。原版[指令](./archive/git-commit-to-main/SKILL.md.archived)和[界面配置](./archive/git-commit-to-main/agents/openai.yaml.archived)仅供查阅，不参与技能发现。

已安装的旧副本不会自动迁移。改用 `git-commit-workflow` 时，想沿用原目标请明确说“拆分提交到本地 main，不推送”。检查快捷指令和依赖旧名称的流程后再卸载旧版。现有 `maintain-release-version` 仍提及旧名称，`session-cleanup` 仍举例使用 `git-commit`。如需组合使用，先明确维护范围，再独立授权提交。

### 设计参考

采用 [Conventional Commits 1.0.0](https://www.conventionalcommits.org/zh-hans/v1.0.0/) 和 [Conventional Branch 1.1.0](https://conventionalbranch.org/zh/)。英文标题和正文、优先使用 `feat/` 与 `fix/` 是本技能的写作和命名偏好。

设计时参考了 [GitHub Awesome Copilot](https://github.com/github/awesome-copilot) 的以下五个技能，它们均非安装依赖。

[commit-message-storyteller](https://github.com/github/awesome-copilot/tree/main/skills/commit-message-storyteller)、[conventional-branch](https://github.com/github/awesome-copilot/tree/main/skills/conventional-branch)、[conventional-commit](https://github.com/github/awesome-copilot/tree/main/skills/conventional-commit)、[git-commit](https://github.com/github/awesome-copilot/tree/main/skills/git-commit)、[make-repo-contribution](https://github.com/github/awesome-copilot/tree/main/skills/make-repo-contribution)。

## 🚀 安装

使用 [skills](https://github.com/vercel-labs/skills) CLI 安装本仓库中的 skill（需要 Node.js 22.20 或更高版本）。它会询问要安装哪些 skill：

```bash
npx skills add https://github.com/kinoward/agent-skills -g
```

也可单独安装 Git 技能。使用本地源码时，在仓库根目录执行第二条命令即可。

```bash
npx skills add https://github.com/kinoward/agent-skills --skill git-commit-workflow -g
# 或从当前检出的源码安装
npx skills add ./git-commit-workflow -g
```

> [!TIP]
> `-g` 表示安装到用户级，这样 skill 在每个项目中都可用；不加该参数则会安装到当前项目。部分 skill 会从 `${AGENTS_SKILLS_DIR:-$HOME/.agents/skills}/<skill-name>/scripts/` 运行内置脚本。如果你的 skill 放在其他位置，请将 `AGENTS_SKILLS_DIR` 设置为该文件夹。

### 环境要求

| 适用对象 | 要求 |
|---|---|
| `git-commit-workflow` | Git（支持 `git worktree list --porcelain -z`）及 Python 3.9+ 标准库，命令示例使用 Bash |
| `session-cleanup` 和归档兼容入口 | Git |
| 其他内置校验脚本和工具脚本 | Python 3.7+（仅使用标准库，无需第三方包） |
| `mise-guide` | [`mise`](https://mise.jdx.dev)（skill 可代为安装） |
| `session-cleanup` | 用于系统废纸篓（回收站）的 `trash` 或 `gio trash` 命令；否则文件会移动到 `~/.agents-session-trash/<timestamp>/` |
| `distill-session-history` | `${CODEX_HOME:-~/.codex}/sessions` 和 `archived_sessions` 下的 Codex 会话 JSONL 文件，或通过 `--source` 传入的路径 |

## 🗂️ 仓库结构

每个 skill 都有一个 `SKILL.md`，其余文件夹为可选项，因 skill 而异。

```text
agent-skills/
├── <skill-name>/
│   ├── SKILL.md        # Skill 说明与触发描述
│   ├── agents/         # Agent UI 元数据（openai.yaml）
│   ├── references/     # 详细指南，仅在需要时加载
│   ├── scripts/        # 内置的校验脚本和辅助脚本
│   ├── assets/         # 模板
│   └── evals/          # 评测提示词
├── CHANGELOG.md        # 版本历史（English）
└── CHANGELOG.zh-CN.md  # 版本历史（简体中文）
```

## 📝 更新日志

版本历史请见 [CHANGELOG.zh-CN.md](./CHANGELOG.zh-CN.md)（[English](./CHANGELOG.md)）。

## 📄 许可证

[MIT](./LICENSE) © kinoward
