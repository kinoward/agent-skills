<div align="center">

# 🧰 Agent Skills

**8 个面向编程 Agent 的技能，涵盖 Git 提交、版本发布、项目文档、开发环境与会话收尾。**

[![版本](https://img.shields.io/badge/version-1.3.1-blue?style=flat-square)](https://github.com/kinoward/agent-skills/releases/tag/v1.3.1)
[![维护中的技能](https://img.shields.io/badge/active_skills-8-8A2BE2?style=flat-square)](#技能目录)
[![许可证 MIT](https://img.shields.io/badge/license-MIT-green?style=flat-square)](./LICENSE)

[English](./README.md) · **简体中文** · [更新日志](./CHANGELOG.zh-CN.md)

</div>

## 快速开始

使用 Node.js 22.20 或更高版本运行 [Skills CLI](https://github.com/vercel-labs/skills)。在 Claude Code、Codex 等支持 `SKILL.md` 的客户端中，可以按需安装单个技能。

**先查看技能列表**，这一步不会安装技能。

```bash
npx skills add https://github.com/kinoward/agent-skills --list
```

**安装 Git 提交技能**，再检查全局安装结果。

```bash
npx skills add https://github.com/kinoward/agent-skills --skill git-commit-workflow -g
npx skills ls -g
```

将 `git-commit-workflow` 换成[技能目录](#技能目录)中的其他名称即可单独安装。省略 `-g` 则安装到当前项目。使用本地源码时，在仓库根目录运行 `npx skills add ./git-commit-workflow -g`。

**先试一次只读分析**。在有改动的仓库中尝试下面的请求。

> 使用 git-commit-workflow 给出拆分提交方案和英文标题。保持当前分支、暂存区和工作树不变。

你会看到各组涉及的文件或代码块、依赖和排除项。确认计划后再要求执行提交。

## 技能目录

安装器会列出 **8 个维护中的技能**和 **1 个[归档兼容入口](#旧版迁移)**。点击技能名可以直接查看 Agent 读取的操作说明。

| 技能 | 适用场景 |
|---|---|
| [git-commit-workflow](./git-commit-workflow/SKILL.md) | 分析变更、拟定英文提交信息、命名分支、拆分提交，并按明确要求推送。 |
| [maintain-release-version](./maintain-release-version/SKILL.md) | 在采用 `VERSION` 和 `CHANGELOG.md` 的单一版本项目中逐次推算版本，按需同步包清单。 |
| [reconcile-project-docs](./reconcile-project-docs/SKILL.md) | 结合当前会话和仓库现状核对项目文档，在指定范围内修正过时或矛盾的说明。 |
| [distill-session-history](./distill-session-history/SKILL.md) | 从项目近期会话中提炼反复出现的问题和经验。收集脚本读取未压缩的 Codex 格式 `.jsonl` 文件，默认对摘录脱敏。 |
| [maintain-llms-txt](./maintain-llms-txt/SKILL.md) | 定位、更新并校验各目录的 [llms.txt](https://llmstxt.org) 导航、链接和覆盖范围。 |
| [maintain-todo-md](./maintain-todo-md/SKILL.md) | 维护 Markdown 任务清单。默认分为 Next、Backlog、Blocked 和 Done，也可沿用项目现有结构。 |
| [mise-guide](./mise-guide/SKILL.md) | 用 [mise](https://mise.jdx.dev) 管理工具版本、环境变量和任务。安装时明确项目级或全局范围。 |
| [session-cleanup](./session-cleanup/SKILL.md) | 完成会话遗留事项、本地提交本次改动、将临时文件移入废纸篓。仅需检查时，请明确要求只给方案、不做改动。 |

## Git 提交工作流

`git-commit-workflow` 可独立运行，默认使用当前工作树和分支。要求提交时不会自动推送、合入 `main`、发布版本或创建 PR。

| 你可以这样说 | 预期结果 |
|---|---|
| 给已暂存改动写提交信息 | 只输出英文提交信息，不包含未暂存的修改。 |
| 给登录修复起一个分支名 | 仅建议名称，例如 `fix/login-timeout`，不创建分支。 |
| 拆分提交本次修改 | 按意图将实现与对应测试分组，逐组核对暂存内容和本地提交。无法安全隔离他人的暂存内容时暂停并询问。 |
| 提交到本地 main，不推送 | 先核对目标分支、关联工作树和将带入的历史，再决定能否切换或快进合并。 |
| 将这些提交推送到远端 | 检查目标和全部待推送提交，推送后核对远端引用。 |

[暂存指南](./git-commit-workflow/references/staging.md)说明了敏感信息初筛的范围。脚本读取暂存版本。常见的环境变量直接引用和明确空值可通过，不能确定的表达式标为 `review`，疑似硬编码凭据标为 `blocked`。两种状态均返回退出码 1，请查看 JSON 中的 `status` 和 `findings`。仍需复核实际差异和跳过的文件，包括二进制文件和超过 1 MiB 的文件。

### 旧版迁移

**`git-commit-to-main` 已归档，停止更新。** [旧名称](./git-commit-to-main/SKILL.md)仍可用于明确指定的本地工作流。[原始指令](./archive/git-commit-to-main/SKILL.md.archived)和[界面配置](./archive/git-commit-to-main/agents/openai.yaml.archived)仅供查阅，不参与技能发现。

已安装的旧副本不会自动迁移。先安装新技能，更新常用提示并检查其他调用方，再决定是否卸载旧版。要沿用旧目标，请明确指定本地 `main`。当前 `maintain-release-version` 的最后一步仍引用旧入口。若想将升版和提交分开，请明确要求只更新版本、不提交，核对后再调用 `git-commit-workflow`。`session-cleanup` 中的 `git-commit` 只是可选示例。

### 设计参考

遵循 [Conventional Commits 1.0.0](https://www.conventionalcommits.org/zh-hans/v1.0.0/) 与 [Conventional Branch 1.1.0](https://conventionalbranch.org/zh/)。英文提交信息、优先使用 `feat/` 和 `fix/` 短前缀是本技能的偏好。

设计时参考了 [GitHub Awesome Copilot](https://github.com/github/awesome-copilot) 的以下五个技能，使用时无需安装它们。

[commit-message-storyteller](https://github.com/github/awesome-copilot/tree/main/skills/commit-message-storyteller)、[conventional-branch](https://github.com/github/awesome-copilot/tree/main/skills/conventional-branch)、[conventional-commit](https://github.com/github/awesome-copilot/tree/main/skills/conventional-commit)、[git-commit](https://github.com/github/awesome-copilot/tree/main/skills/git-commit)、[make-repo-contribution](https://github.com/github/awesome-copilot/tree/main/skills/make-repo-contribution)。

## 环境要求与使用边界

- **Git 工作流**需要支持 `git worktree list --porcelain -z` 的 Git 和 Python 3.9+ 标准库。命令示例使用 Bash。Git 层面的检查只核对提交与引用，项目测试按需另行执行。
- **内置脚本**有的使用 `python`，有的使用 `python3`，所用命令应指向 Python 3。部分维护技能默认从 `$HOME/.agents/skills` 定位脚本。若安装在其他位置，请将 `AGENTS_SKILLS_DIR` 设为包含各技能子目录的父目录。
- **历史回顾**默认读取 `CODEX_HOME`（默认 `~/.codex`）下的 `sessions/` 和 `archived_sessions/`，也可用 `--source` 指定导出文件或目录。压缩的 `.jsonl.zst` 归档会被跳过。
- **会话收尾**前请核对待移动的路径，排除聊天记录、附件和凭据。尤其注意，Orca 的 `chat-scratch` 目录会跳过脚本的常规排除检查。脚本依次选择 `trash`、`gio trash` 或移入 `~/.agents-session-trash/<timestamp>/`。移动文件不会立刻释放磁盘空间。

## 验证

在源码仓库根目录运行以下命令。测试使用临时 Git 仓库和本地模拟远端，需 Bash 来验证指南中的命令。

```bash
python3 -B -m unittest discover -s git-commit-workflow/tests
```

另有 [24 个 Agent 行为评估场景](./git-commit-workflow/evals/evals.json)，涵盖跨分支只读规划、保留已有暂存、推送和中断恢复。单元测试不会自动执行这些提示。

## 许可证

[MIT](./LICENSE) © kinoward
