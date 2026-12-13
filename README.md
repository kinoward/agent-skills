<div align="center">

# 🧰 Agent Skills

**Eight skills for Git, releases, project documentation, development environments and session cleanup.**

[![Version](https://img.shields.io/badge/version-1.3.1-blue?style=flat-square)](https://github.com/kinoward/agent-skills/releases/tag/v1.3.1)
[![Active skills](https://img.shields.io/badge/active_skills-8-8A2BE2?style=flat-square)](#skill-catalog)
[![License: MIT](https://img.shields.io/badge/license-MIT-green?style=flat-square)](./LICENSE)

**English** · [简体中文](./README.zh-CN.md) · [Changelog](./CHANGELOG.md)

</div>

## Quick start

Use the [Skills CLI](https://github.com/vercel-labs/skills) with Node.js 22.20 or later. Pick the skills you need for a client that loads `SKILL.md` files, such as Claude Code or Codex.

**List the available skills** without installing them.

```bash
npx skills add https://github.com/kinoward/agent-skills --list
```

**Install the Git workflow** at user level and check the installation.

```bash
npx skills add https://github.com/kinoward/agent-skills --skill git-commit-workflow -g
npx skills ls -g
```

Replace `git-commit-workflow` with another [skill name](#skill-catalog) to install it. Omit `-g` for a project installation. From the root of a local checkout, use `npx skills add ./git-commit-workflow -g`.

**Try a read-only request** in a repository with changes.

> Use git-commit-workflow to propose atomic commits and English titles. Leave the branch, index and working tree unchanged.

Expect a plan with the relevant files or hunks, dependencies and exclusions. Review it before asking the agent to commit.

## Skill catalog

The installer lists **eight maintained skills** and **one [archived compatibility entry](#migration)**. Each link opens the instructions that the agent reads.

| Skill | When to use it |
|---|---|
| [git-commit-workflow](./git-commit-workflow/SKILL.md) | Review changes, draft English commit messages, name branches, split commits and push on request. |
| [maintain-release-version](./maintain-release-version/SKILL.md) | Calculate version bumps commit by commit for a single-version project using `VERSION`, `CHANGELOG.md` and any applicable package manifests. |
| [reconcile-project-docs](./reconcile-project-docs/SKILL.md) | Check documentation against the current session and repository, then correct drift within the requested scope. |
| [distill-session-history](./distill-session-history/SKILL.md) | Find recurring issues and lessons in recent project sessions. The collector reads uncompressed Codex-format `.jsonl` files and redacts excerpts by default. |
| [maintain-llms-txt](./maintain-llms-txt/SKILL.md) | Locate, update and validate directory-level [llms.txt](https://llmstxt.org) indexes, links and coverage. |
| [maintain-todo-md](./maintain-todo-md/SKILL.md) | Maintain a Markdown task list with Next, Backlog, Blocked and Done sections or the project's own layout. |
| [mise-guide](./mise-guide/SKILL.md) | Manage tool versions, environment variables and tasks with [mise](https://mise.jdx.dev). Specify project or global scope for installs. |
| [session-cleanup](./session-cleanup/SKILL.md) | Finish session work, commit session-owned changes locally and move temporary files to the Trash. For inspection only, explicitly ask for a plan without changes. |

## Git commit workflow

The workflow runs independently. It uses the current branch and worktree by default. A request to commit does not authorize a push, a merge into `main`, a release or a pull request.

| Ask the agent to… | Expected result |
|---|---|
| Draft a message for the staged changes | Only the English commit message. Unstaged edits are excluded. |
| Suggest a branch name for a login fix | A name such as `fix/login-timeout`. The branch is not created. |
| Split and commit my changes | Group related code and tests, review each staged diff and verify each local commit. Pause if unrelated staged work cannot be separated safely. |
| Commit to local main without pushing | Check the target branch, linked worktrees and outgoing history before changing branches or fast-forwarding. |
| Push these commits to the remote | Check the destination and all outgoing commits, then verify the remote reference. |

The [staging guide](./git-commit-workflow/references/staging.md) explains what the sensitive-content scan covers. The scanner checks staged blobs. It recognizes common direct environment lookups and null values, flags uncertain expressions for `review` and marks suspected hardcoded credentials as `blocked`. Both statuses return exit code 1. Check `status` and `findings` in the JSON report, inspect the diff and review skipped files such as binaries and files over 1 MiB.

### Migration

**`git-commit-to-main` is archived and no longer maintained.** The [old name](./git-commit-to-main/SKILL.md) still works for explicit local requests. Its [original instructions](./archive/git-commit-to-main/SKILL.md.archived) and [UI metadata](./archive/git-commit-to-main/agents/openai.yaml.archived) are preserved outside skill discovery.

Existing installations do not migrate automatically. Install the new skill, update saved prompts and check any callers before removing the old one. To keep the old target, explicitly request local `main`. The current `maintain-release-version` still names the legacy entry for its final handoff. To update versions separately, ask it to skip committing, then use `git-commit-workflow` for the reviewed changes. The `git-commit` example in `session-cleanup` is optional.

### Design references

The workflow follows [Conventional Commits 1.0.0](https://www.conventionalcommits.org/en/v1.0.0/) and [Conventional Branch 1.1.0](https://conventionalbranch.org/). English messages and short `feat/` and `fix/` prefixes are workflow preferences.

Five [GitHub Awesome Copilot](https://github.com/github/awesome-copilot) skills informed the design. None is a runtime dependency.

[commit-message-storyteller](https://github.com/github/awesome-copilot/tree/main/skills/commit-message-storyteller), [conventional-branch](https://github.com/github/awesome-copilot/tree/main/skills/conventional-branch), [conventional-commit](https://github.com/github/awesome-copilot/tree/main/skills/conventional-commit), [git-commit](https://github.com/github/awesome-copilot/tree/main/skills/git-commit), [make-repo-contribution](https://github.com/github/awesome-copilot/tree/main/skills/make-repo-contribution).

## Requirements and limits

- **Git workflow.** Use Git with `git worktree list --porcelain -z` support and Python 3.9+ with its standard library. Shell examples use Bash. The Git layer checks commits and references. Run project tests separately when needed.
- **Bundled scripts.** Some instructions expect `python`, others use `python3`. Ensure the command used resolves to Python 3. Several maintenance skills look under `$HOME/.agents/skills`. For a different location, set `AGENTS_SKILLS_DIR` to the parent directory containing the individual skill folders.
- **Session history.** The collector searches `sessions/` and `archived_sessions/` under `CODEX_HOME` (default `~/.codex`) or accepts an exported file or directory via `--source`. Compressed `.jsonl.zst` archives are skipped.
- **Session cleanup.** Check the proposed paths before moving anything. Keep chat history, attachments and credentials out of the selection, especially under Orca's `chat-scratch`, where the helper bypasses normal exclusions. It uses `trash`, then `gio trash` if available, or moves files to `~/.agents-session-trash/<timestamp>/`. Moving files does not immediately free disk space.

## Verification

Run the tests from the repository root. They use temporary Git repositories and local remotes. Bash is required to exercise the commands in the guides.

```bash
python3 -B -m unittest discover -s git-commit-workflow/tests
```

The [24 agent scenarios](./git-commit-workflow/evals/evals.json) cover read-only planning across branches, existing staged work, pushes and interrupted commits. The unit tests do not run these prompts.

## License

[MIT](./LICENSE) © kinoward
