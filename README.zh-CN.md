<div align="center">

# 🧰 Agent Skills

**让编程 Agent 维护项目文档、拆分提交，并在收尾前核实哪些资源可以清理。**

[![版本](https://img.shields.io/badge/version-3.0.0-blue?style=flat-square)](https://github.com/kinoward/agent-skills/releases/tag/v3.0.0)
[![维护中的技能](https://img.shields.io/badge/active_skills-5-8A2BE2?style=flat-square)](#技能目录)
[![许可证 MIT](https://img.shields.io/badge/license-MIT-green?style=flat-square)](./LICENSE)

[English](./README.md) · **简体中文** · [更新日志](./CHANGELOG.zh-CN.md)

</div>

[选择技能](#技能目录) · [完整开发工作流](#完整开发工作流) · [旧版迁移指南](./docs/migration.md) · [仓库维护指南](./docs/README.md)

## 快速开始

使用支持加载 `SKILL.md` 的客户端，例如 Claude Code 或 Codex。本仓库验证过的 [Skills CLI](https://github.com/vercel-labs/skills) 1.10.1 需要 Node.js 22.20 或更高版本。

**从本地源码安装**时，在仓库根目录执行。第一条命令列出可用技能，第二条只为当前用户安装 Git 工作流，第三条核对安装结果。

```sh
npx skills add . --list
npx skills add ./git-commit-workflow -g
npx skills ls -g
```

**从 GitHub 安装**时，先确认远端提供的技能。顶部版本徽章指向正式发行版，下方目录描述当前源码。两者与远端分支的内容可能不同。

```sh
npx skills add https://github.com/kinoward/agent-skills --list
npx skills add https://github.com/kinoward/agent-skills --skill git-commit-workflow -g
```

两种来源任选其一。将示例名称换成对应来源列出的技能即可。仅为某个项目安装时，在目标项目中使用仓库 URL 或技能目录的绝对路径，省略 `-g`，再运行 `npx skills ls` 核对项目级安装。

**先试一次只读请求**。在有改动的仓库中对 Agent 说：

> 使用 git-commit-workflow 给出拆分方案和英文标题，保持分支、暂存区和工作树不变。

预期得到每组涉及的文件或代码块、依赖和排除项，不会产生提交。

## 技能目录

以下五个技能均可独立安装。点击技能名查看 Agent 实际读取的指令。

| 技能 | 可以这样说 |
|---|---|
| [reconcile-project-docs](./reconcile-project-docs/SKILL.md) | 根据本次改动更新上手说明和知识地图，未验收任务保持开放。 |
| [git-commit-workflow](./git-commit-workflow/SKILL.md) | 拆分本次修改并在本地提交，每项修复和对应测试放在一起。 |
| [session-cleanup](./session-cleanup/SKILL.md) | 可以关闭会话了吗？只列出能清理的文件，先不要删除。 |
| [distill-session-history](./distill-session-history/SKILL.md) | 回顾本项目最近七天的会话，列出值得保留的经验。 |
| [mise-guide](./mise-guide/SKILL.md) | 说明如何用 [mise](https://mise.jdx.dev) 为当前项目固定工具版本。 |

## 完整开发工作流

```mermaid
flowchart TD
    A[项目开发与实现] --> B["reconcile-project-docs<br/>项目文档与知识维护"]
    B --> C["llms.txt<br/>知识地图"]
    B --> D["TODO<br/>任务状态"]
    B --> E["VERSION / CHANGELOG<br/>版本与变更历史"]
    C --> F[文档一致性复查]
    D --> F
    E --> F
    F --> G["git-commit-workflow<br/>分析、拆分、提交、推送"]
    G --> H["正式发布（明确要求时）<br/>Tag / Release / 部署"]
    H --> I["session-cleanup<br/>临时资源清理与复查"]
    G --> I
    I --> J[关闭会话]
```

各步按请求执行，文档任务可以在一致性复查后结束。版本推算需要已提交的历史时，先完成获准的业务提交，再单独准备和核对版本信息。明确要求发布时由外层 Agent 执行。生成器或 Hook 引入新变化后定向复查，临时资源最后处理，用户决定何时关闭会话。

## 项目文档与知识维护

`$reconcile-project-docs` 默认根据本次会话和项目证据维护相关资料。明确提出“按 Harness Engineering 重构文档体系”时，才从根 `llms.txt` 建立按任务阅读的路径，并复核新会话能否接手。无需预先部署特定框架。

可以单独要求更新 TODO、回填某次发布的变更历史或推算版本。仅要求审查时保持只读。日常维护不自动升版、提交、发布或清理。

### 从三个旧技能迁移

新版已合并 `maintain-llms-txt`、`maintain-todo-md` 和 `maintain-release-version`。**移除本机旧副本前先核对项目调用**，详见[迁移对照与命令](./docs/migration.md)。专项说明包括[导航覆盖](./reconcile-project-docs/references/navigation.md)、[任务格式](./reconcile-project-docs/references/tasks.md)和[逐提交版本递增](./reconcile-project-docs/references/versioning.md)。

## Git 提交工作流

支持从暂存内容拟定英文提交信息、建议分支名或执行本地提交。默认目标为当前分支，合入 `main` 或推送需明确要求。推送不包含发布或创建 PR。

[暂存指南](./git-commit-workflow/references/staging.md)说明如何检查暂存版本中的敏感内容。`review` 和 `blocked` 均返回退出码 1。查看 JSON 中的具体发现，先解决阻塞，再复查二进制文件、超过 1 MiB 的文件等跳过项。若使用已核准的独立索引，两个 Git 检查脚本都需传入 `--index-file`，其绝对路径须与 `GIT_INDEX_FILE` 一致。

### 旧版迁移

`git-commit-to-main` 已在 v2.0.0 退役。安装 `git-commit-workflow` 后更新常用提示，沿用旧目标时明确说“拆分提交到本地 main，不推送”。[查看迁移详情](./docs/migration.md#从-git-commit-to-main-迁移)

### 设计参考

遵循 [Conventional Commits 1.0.0](https://www.conventionalcommits.org/zh-hans/v1.0.0/) 与 [Conventional Branch 1.1.0](https://conventionalbranch.org/zh/)。英文提交信息、优先使用 `feat/` 和 `fix/` 短前缀是本技能的偏好。

设计时参考了 [GitHub Awesome Copilot](https://github.com/github/awesome-copilot) 的以下五个技能，使用时无需安装它们。

[commit-message-storyteller](https://github.com/github/awesome-copilot/tree/main/skills/commit-message-storyteller)、[conventional-branch](https://github.com/github/awesome-copilot/tree/main/skills/conventional-branch)、[conventional-commit](https://github.com/github/awesome-copilot/tree/main/skills/conventional-commit)、[git-commit](https://github.com/github/awesome-copilot/tree/main/skills/git-commit)、[make-repo-contribution](https://github.com/github/awesome-copilot/tree/main/skills/make-repo-contribution)。

## 会话收尾清理

询问“可以关闭了吗”时只读检查。单独调用 `$session-cleanup` 或 `/session-cleanup` 会执行常规清理，只处理确认无用的临时资源，保护聊天记录，不写入 Git。已保存但未提交的改动不单独阻止关闭。

**从 v1.3.1 迁移。** 常规收尾不再修改项目、检查文档维护进度或提交。只有明确请求时才协调两个可选技能，缺失时报告未完成事项。旧版 `sweep.py trash` 请改用[计划、执行和回执复核](./session-cleanup/references/cleanup.md)。永久删除需要明确授权、资源可完整再生并传入 `--allow-permanent`。移到废纸篓不会立即释放空间。

## 环境要求与使用边界

- **Git 工作流**需要支持 `git worktree list --porcelain -z` 的 Git 和 Python 3.9+ 标准库。命令示例使用 Bash。Git 层面的检查只核对提交与引用，项目测试按需另行执行。
- **文档维护**使用 Python 3.9+ 标准库。Git 历史与工作树检查需要本地 Git。
- **历史回顾**默认读取 `CODEX_HOME`（默认 `~/.codex`）下的 `sessions/` 和 `archived_sessions/`，也可用 `--source` 指定导出文件或目录。压缩的 `.jsonl.zst` 归档会被跳过。
- **会话收尾**使用 macOS 或 Linux 上的 Python 3.9+。仓库检查使用本地 Git，文件占用检查使用 `lsof`，回收使用系统 `trash`（macOS）或 `gio trash`（Linux）。[保护规则](./session-cleanup/references/protection.md)覆盖聊天记录、原始附件和凭据，在 Orca 临时区域同样有效。该区域只允许选择已核实的具体会话子目录。用途不明或其他任务仍在使用的资源一律保留。

## 验证

[仓库维护指南](./docs/README.md)说明技能分发边界和资料归属。[验证指南](./docs/validation.md)列出安装发现、文档导航、隔离单元测试和独立行为评测。Agent 可从[知识地图](./llms.txt)按任务进入。

## 许可证

[MIT](./LICENSE) © kinoward
