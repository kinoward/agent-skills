<div align="center">

# 🧰 Agent Skills

**Keep project docs current, split changes into commits and check what is safe to clean up.**

[![Version](https://img.shields.io/badge/version-3.0.0-blue?style=flat-square)](https://github.com/kinoward/agent-skills/releases/tag/v3.0.0)
[![Active skills](https://img.shields.io/badge/active_skills-5-8A2BE2?style=flat-square)](#skill-catalog)
[![License: MIT](https://img.shields.io/badge/license-MIT-green?style=flat-square)](./LICENSE)

**English** · [简体中文](./README.zh-CN.md) · [Changelog](./CHANGELOG.md)

</div>

[Choose a skill](#skill-catalog) · [Development workflow](#complete-development-workflow) · [Migration guide](./docs/migration.md) · [Maintainer guide](./docs/README.md)

## Quick start

Use a client that loads `SKILL.md` files, such as Claude Code or Codex. The tested [Skills CLI](https://github.com/vercel-labs/skills) version (1.10.1) requires Node.js 22.20 or later.

**From this checkout**, run the following at the repository root. The first command lists available skills. The second installs only the Git workflow for your user account.

```sh
npx skills add . --list
npx skills add ./git-commit-workflow -g
npx skills ls -g
```

**From GitHub**, first check the list for that source. The version badge links to a release. The catalog below describes this source tree and can differ from a release or the remote branch.

```sh
npx skills add https://github.com/kinoward/agent-skills --list
npx skills add https://github.com/kinoward/agent-skills --skill git-commit-workflow -g
```

Choose either source. Substitute a skill listed by that source. For a project installation, omit `-g` and run from the target project, using the URL or an absolute path to the skill. Confirm the name in `npx skills ls` for that scope.

**Try a read-only request** in a repository with changes.

> Use git-commit-workflow to propose atomic commits and English titles. Leave the branch, index and worktree unchanged.

Expect a plan with files or hunks, dependencies and exclusions. No commit is created.

## Skill catalog

Each of these five skills can be installed on its own. Follow its name for the actual agent instructions.

| Skill | Example request |
|---|---|
| [reconcile-project-docs](./reconcile-project-docs/SKILL.md) | Update the setup guide and navigation for this change. Leave unverified tasks open. |
| [git-commit-workflow](./git-commit-workflow/SKILL.md) | Split my changes into local commits. Keep each fix with its tests. |
| [session-cleanup](./session-cleanup/SKILL.md) | Can I close this session? List disposable files without removing anything. |
| [distill-session-history](./distill-session-history/SKILL.md) | Review the last seven days of this project’s sessions and propose reusable lessons. |
| [mise-guide](./mise-guide/SKILL.md) | Show how to pin a tool version for this project with [mise](https://mise.jdx.dev). |

## Complete development workflow

```mermaid
flowchart TD
    A[Develop and implement] --> B["reconcile-project-docs<br/>Maintain project knowledge"]
    B --> C["llms.txt<br/>Navigation"]
    B --> D["TODO<br/>Task status"]
    B --> E["VERSION / CHANGELOG<br/>Release history"]
    C --> F[Check documentation consistency]
    D --> F
    E --> F
    F --> G["git-commit-workflow<br/>Review, split, commit and push"]
    G --> H["Release on explicit request<br/>Tag / Release / Deploy"]
    H --> I["session-cleanup<br/>Clean temporary resources and verify"]
    G --> I
    I --> J[Close the session]
```

Use only the requested steps. A documentation task can end after verification. If versioning needs committed history, commit the authorized implementation changes first, then prepare and verify the release metadata separately. The coordinating agent handles explicitly requested releases. Recheck changes from generators or hooks, clean up last and let the user decide when to close.

## Project documentation and knowledge

`$reconcile-project-docs` reconciles the current session with repository evidence. Ask explicitly to restructure the documentation using Harness Engineering. The skill then builds task routes from a root `llms.txt` and checks that a new agent can follow them. No framework installation is required.

Ask for a single task such as updating TODO, backfilling a changelog or previewing a version. A review request is read-only. Routine maintenance does not bump versions, commit, publish or clean up.

### Migrating three former skills

The combined skill replaces `maintain-llms-txt`, `maintain-todo-md` and `maintain-release-version`. Check existing project commands **before removing installed copies**. See the [migration table and CLI examples (Chinese)](./docs/migration.md). The new skill supports [directory coverage](./reconcile-project-docs/references/navigation.md), [task layouts](./reconcile-project-docs/references/tasks.md) and [per-commit version increments](./reconcile-project-docs/references/versioning.md).

## Git commit workflow

Draft an English commit message from staged changes, suggest a branch name, or request local commits. The default target is the current branch. Ask explicitly to merge into `main` or push. A push does not authorize a release or pull request.

The [staging guide](./git-commit-workflow/references/staging.md) explains the scan of staged blobs. Both `review` and `blocked` return exit code 1. Inspect the JSON findings. Resolve blockers before committing and review skipped content, including binaries and files over 1 MiB. For an authorized alternate index, pass `--index-file` with the same absolute path as `GIT_INDEX_FILE` to both Git helpers.

### Migration

`git-commit-to-main` was retired in v2.0.0. Install `git-commit-workflow` and update saved prompts. To keep the old target, ask to “split and commit to local main without pushing.” [Migration details](./docs/migration.md#从-git-commit-to-main-迁移)

### Design references

The workflow follows [Conventional Commits 1.0.0](https://www.conventionalcommits.org/en/v1.0.0/) and [Conventional Branch 1.1.0](https://conventionalbranch.org/). English messages and short `feat/` and `fix/` prefixes are workflow preferences.

Five [GitHub Awesome Copilot](https://github.com/github/awesome-copilot) skills informed the design. None is a runtime dependency.

[commit-message-storyteller](https://github.com/github/awesome-copilot/tree/main/skills/commit-message-storyteller), [conventional-branch](https://github.com/github/awesome-copilot/tree/main/skills/conventional-branch), [conventional-commit](https://github.com/github/awesome-copilot/tree/main/skills/conventional-commit), [git-commit](https://github.com/github/awesome-copilot/tree/main/skills/git-commit), [make-repo-contribution](https://github.com/github/awesome-copilot/tree/main/skills/make-repo-contribution).

## Session cleanup

“Can I safely close?” requests a read-only check. Invoking `$session-cleanup` or `/session-cleanup` requests ordinary cleanup of verified temporary resources. It preserves conversations and does not perform Git writes. A saved but uncommitted change alone need not prevent closing.

**Migration from v1.3.1.** Routine cleanup no longer edits the project, checks documentation status or commits. Only explicit requests delegate to the two optional skills. Missing steps are reported. Replace `sweep.py trash` with the [plan, apply and verify workflow](./session-cleanup/references/cleanup.md). Permanent removal requires explicit authorization, reproducible resources and `--allow-permanent`. Trash does not free space immediately.

## Requirements and limits

- **Git workflow.** Use Git with `git worktree list --porcelain -z` support and Python 3.9+ with its standard library. Shell examples use Bash. The Git layer checks commits and references. Run project tests separately when needed.
- **Documentation.** Use Python 3.9+ with its standard library. Repository and history checks require local Git.
- **Session history.** The collector searches `sessions/` and `archived_sessions/` under `CODEX_HOME` (default `~/.codex`) or accepts an exported file or directory via `--source`. Compressed `.jsonl.zst` archives are skipped.
- **Session cleanup.** Python 3.9+ on macOS or Linux. Use local Git for repositories, `lsof` for open-file checks and system `trash` (macOS) or `gio trash` (Linux) for recovery. [Protection rules](./session-cleanup/references/protection.md) cover session records, uploads and credentials, including in Orca scratch space. Only a verified session subdirectory can be selected there. Keep uncertain items and resources used by other tasks.

## Verification

The [maintainer guide](./docs/README.md) and [validation guide](./docs/validation.md) are in Chinese. They cover skill discovery, navigation, isolated unit tests and separate agent scenarios. Start with the [task map](./llms.txt) for repository work.

## License

[MIT](./LICENSE) © kinoward
