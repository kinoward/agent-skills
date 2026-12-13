<div align="center">

# 🧰 Agent Skills

**Reusable workflow skills for AI coding agents — from dev environment setup to clean commits, tidy docs, and a safe session wrap-up.**

[![Version](https://img.shields.io/badge/version-1.2.0-blue?style=flat-square)](./CHANGELOG.md)
[![Skills](https://img.shields.io/badge/skills-8-8A2BE2?style=flat-square)](#-skill-catalog)
[![License: MIT](https://img.shields.io/badge/license-MIT-green?style=flat-square)](./LICENSE)
[![Conventional Commits](https://img.shields.io/badge/Conventional%20Commits-1.0.0-FE5196?style=flat-square&logo=conventionalcommits&logoColor=white)](https://www.conventionalcommits.org)

Works with **Claude Code** · **Codex** · **Gemini CLI** · **Cursor** · and other agents that load `SKILL.md` skills

**English** · [简体中文](./README.zh-CN.md)

</div>

---

## ✨ Highlights

- 🔒 **Local by default.** Commit on the current branch and push only on request. Drafts and plans are read-only.
- 🧩 **Standalone install.** The Git skill bundles its own commit and branch guides and checks.
- ✅ **Checked by scripts** — bundled Python validators check `llms.txt`, `TODO.md`, and release versions, so the agent does not just guess.
- 🪶 **Small context cost** — each skill loads only the reference files a task needs.

## 📦 Skill Catalog

### 🛠️ Dev Environment

| Skill | What it does |
|---|---|
| [**mise-guide**](./mise-guide/) | Teaches agents how to use [mise](https://mise.jdx.dev) — the polyglot dev environment manager — for tool versions, per-project env vars, and tasks. Confirms project or global scope with the user before it installs or pins a tool. |

### 🔀 Git & Release

| Skill | What it does |
|---|---|
| [**git-commit-workflow**](./git-commit-workflow/) | Draft explanatory English commits, split changes by intent, stage precisely and verify results. Supports branches, linked worktrees, multiple repositories and explicitly requested pushes. |
| [**maintain-release-version**](./maintain-release-version/) | Keeps one project version in `VERSION`, `CHANGELOG.md`, and `package.json` files. Works out the next SemVer bump from Conventional Commits, commit by commit. |

### 📚 Docs & Knowledge

| Skill | What it does |
|---|---|
| [**reconcile-project-docs**](./reconcile-project-docs/) | Brings project docs in line with the current conversation and repository: fixes contradictions, removes outdated text, and keeps lessons worth saving. |
| [**distill-session-history**](./distill-session-history/) | Reviews recent agent session history, distills recurring problems and their fixes, and proposes lasting doc updates. Session excerpts are redacted by default. |
| [**maintain-llms-txt**](./maintain-llms-txt/) | Maintains and validates directory-level [`llms.txt`](https://llmstxt.org) navigation files: finds affected files, fills a template, and checks links and coverage. |
| [**maintain-todo-md**](./maintain-todo-md/) | Maintains and validates a git-friendly `TODO.md` with `Next` / `Backlog` / `Blocked` / `Done ✓` sections. |

### 🧹 Session Lifecycle

| Skill | What it does |
|---|---|
| [**session-cleanup**](./session-cleanup/) | Closes out a session: finishes loose ends, commits changes the session made, moves its throwaway files to the Trash, reports how much space they take, and says whether it is safe to close. Never touches session records. |

## Git commit workflow

Install [git-commit-workflow](./git-commit-workflow/SKILL.md) on its own. It uses the current worktree and branch by default. It leaves documentation, version updates and pull requests to separate tasks.

| Request | Outcome |
|---|---|
| Draft a commit message | English Conventional Commit text only |
| Plan atomic commits | Groups, dependencies and exclusions without staging |
| Suggest a branch for the login fix | A name such as `fix/login-timeout` without creating it |
| Split and commit | Stage and verify each logical group, preserving unrelated changes |
| Commit to main and push | Check target worktree, scope and outgoing history before proceeding |

### Migration

`git-commit-to-main` **is archived and no longer maintained**. Its [original name and directory](./git-commit-to-main/SKILL.md) remain available for explicit legacy calls targeting local main. The original [instructions](./archive/git-commit-to-main/SKILL.md.archived) and [UI metadata](./archive/git-commit-to-main/agents/openai.yaml.archived) are preserved outside skill discovery.

Existing installations do not migrate automatically. To keep targeting main, ask `git-commit-workflow` to “split and commit to local main without pushing.” Check saved prompts and legacy callers before removing the old installation. The current `maintain-release-version` still references the old name, and `session-cleanup` mentions `git-commit` as an example. Scope maintenance and authorize commits separately.

### Design references

The workflow follows [Conventional Commits 1.0.0](https://www.conventionalcommits.org/en/v1.0.0/) and [Conventional Branch 1.1.0](https://conventionalbranch.org/). English messages and the short `feat/` and `fix/` prefixes are workflow preferences.

These five [GitHub Awesome Copilot](https://github.com/github/awesome-copilot) skills informed the design. None is required at runtime.

[commit-message-storyteller](https://github.com/github/awesome-copilot/tree/main/skills/commit-message-storyteller), [conventional-branch](https://github.com/github/awesome-copilot/tree/main/skills/conventional-branch), [conventional-commit](https://github.com/github/awesome-copilot/tree/main/skills/conventional-commit), [git-commit](https://github.com/github/awesome-copilot/tree/main/skills/git-commit), [make-repo-contribution](https://github.com/github/awesome-copilot/tree/main/skills/make-repo-contribution).

## 🚀 Installation

Install skills from this repo with the [skills](https://github.com/vercel-labs/skills) CLI (requires Node.js 22.20 or later). It asks which skills to install:

```bash
npx skills add https://github.com/kinoward/agent-skills -g
```

To install just the Git skill, use the published repository or the local checkout from its root.

```bash
npx skills add https://github.com/kinoward/agent-skills --skill git-commit-workflow -g
# Alternatively, from a local checkout
npx skills add ./git-commit-workflow -g
```

> [!TIP]
> `-g` installs at user level, so the skills work in every project; without it they go into the current project. Several skills run their bundled scripts from `${AGENTS_SKILLS_DIR:-$HOME/.agents/skills}/<skill-name>/scripts/`. If your skills live somewhere else, set `AGENTS_SKILLS_DIR` to that folder.

### Requirements

| Needed by | Requirement |
|---|---|
| `git-commit-workflow` | Git with `git worktree list --porcelain -z` and Python 3.9+ standard library. Shell examples use Bash. |
| `session-cleanup` and the legacy entry | Git |
| Other bundled validators and scripts | Python 3.7+ (standard library only) |
| `mise-guide` | [`mise`](https://mise.jdx.dev) (the skill can install it) |
| `session-cleanup` | A `trash` or `gio trash` command for the system Trash; otherwise files move to `~/.agents-session-trash/<timestamp>/` |
| `distill-session-history` | Codex session JSONL files from `${CODEX_HOME:-~/.codex}/sessions` and `archived_sessions`, or a path passed with `--source` |

## 🗂️ Repository Layout

Every skill has a `SKILL.md`. The other folders are optional and vary by skill.

```text
agent-skills/
├── <skill-name>/
│   ├── SKILL.md        # Skill instructions and trigger description
│   ├── agents/         # Agent UI metadata (openai.yaml)
│   ├── references/     # Detailed guides, loaded only when needed
│   ├── scripts/        # Bundled validators and helpers
│   ├── assets/         # Templates
│   └── evals/          # Evaluation prompts
├── CHANGELOG.md        # Release history (English)
└── CHANGELOG.zh-CN.md  # Release history (简体中文)
```

## 📝 Changelog

See [CHANGELOG.md](./CHANGELOG.md) for the release history ([简体中文](./CHANGELOG.zh-CN.md)).

## 📄 License

[MIT](./LICENSE) © kinoward
