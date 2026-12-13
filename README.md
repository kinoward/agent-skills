<div align="center">

# 🧰 Agent Skills

**Eight skills for Git, releases, project documentation, development environments and session cleanup.**

[![Version](https://img.shields.io/badge/version-2.0.1-blue?style=flat-square)](https://github.com/kinoward/agent-skills/releases/tag/v2.0.1)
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

The installer lists **eight skills**. Each link opens the instructions that the agent reads.

| Skill | When to use it |
|---|---|
| [git-commit-workflow](./git-commit-workflow/SKILL.md) | Review changes, draft English commit messages, name branches, split commits and push on request. |
| [maintain-release-version](./maintain-release-version/SKILL.md) | Calculate version bumps commit by commit for a single-version project using `VERSION`, `CHANGELOG.md` and any applicable package manifests. |
| [reconcile-project-docs](./reconcile-project-docs/SKILL.md) | Check documentation against the current session and repository, then correct drift within the requested scope. |
| [distill-session-history](./distill-session-history/SKILL.md) | Find recurring issues and lessons in recent project sessions. The collector reads uncompressed Codex-format `.jsonl` files and redacts excerpts by default. |
| [maintain-llms-txt](./maintain-llms-txt/SKILL.md) | Locate, update and validate directory-level [llms.txt](https://llmstxt.org) indexes, links and coverage. |
| [maintain-todo-md](./maintain-todo-md/SKILL.md) | Maintain a Markdown task list with Next, Backlog, Blocked and Done sections or the project's own layout. |
| [mise-guide](./mise-guide/SKILL.md) | Manage tool versions, environment variables and tasks with [mise](https://mise.jdx.dev). Specify project or global scope for installs. |
| [session-cleanup](./session-cleanup/SKILL.md) | Inspect session leftovers, clean confirmed temporary resources across related tasks, and assess whether the session can safely close. |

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

For an intentional alternate index, pass the approved absolute path to both `inspect_repo.py` and `sensitive_files.py` with `--index-file`. It must match `GIT_INDEX_FILE`. If inspection stops on repository redirection or active filters, check the execution environment first.

### Migration

`git-commit-to-main` is archived. This checkout no longer provides an installable skill or alias under that name. Its [original instructions](./archive/git-commit-to-main/SKILL.md.archived) and [UI metadata](./archive/git-commit-to-main/agents/openai.yaml.archived) are retained for reference only.

If you previously installed it, install `git-commit-workflow` and update any saved prompts. Existing copies are not removed automatically. To target local `main`, explicitly ask to “split and commit to local main without pushing.”

### Design references

The workflow follows [Conventional Commits 1.0.0](https://www.conventionalcommits.org/en/v1.0.0/) and [Conventional Branch 1.1.0](https://conventionalbranch.org/). English messages and short `feat/` and `fix/` prefixes are workflow preferences.

Five [GitHub Awesome Copilot](https://github.com/github/awesome-copilot) skills informed the design. None is a runtime dependency.

[commit-message-storyteller](https://github.com/github/awesome-copilot/tree/main/skills/commit-message-storyteller), [conventional-branch](https://github.com/github/awesome-copilot/tree/main/skills/conventional-branch), [conventional-commit](https://github.com/github/awesome-copilot/tree/main/skills/conventional-commit), [git-commit](https://github.com/github/awesome-copilot/tree/main/skills/git-commit), [make-repo-contribution](https://github.com/github/awesome-copilot/tree/main/skills/make-repo-contribution).

## Session cleanup

Install the local version with `npx skills add ./session-cleanup -g` from the repository root. The skill works independently in Git and non-Git directories.

| Request | Behavior |
|---|---|
| Can I safely close this session? What can be removed? | Inspect only. Report risks and estimated sizes without stopping processes or changing files. |
| `$session-cleanup` or `/session-cleanup` | Review related tasks and workspaces, stop verified throwaway processes, clean disposable artifacts and check the results. |
| Clean only files from this task | Exclude unrelated and historical resources. Keep shared inputs, active environments and deliverables. |
| Update documentation, commit and push, then clean up | Delegate in order to `reconcile-project-docs` and `git-commit-workflow` where available. Clean up last, including new leftovers. |

**Migration from v1.3.1.** Keep the skill name. Ordinary cleanup no longer edits project files, checks documentation consistency, or commits changes. Only explicit requests invoke the two optional skills. Missing capabilities are reported without substituting another skill. A saved change can remain uncommitted when closing safely.

Replace old `sweep.py trash` calls with the [reviewed plan workflow](./session-cleanup/references/cleanup.md). Inspect exact targets, review the JSON from `plan`, pass it unchanged to `apply --execute <plan-id>`, then check the receipt with `verify`. Permanent removal requires explicit authorization for fully reproducible resources and a separate `--allow-permanent` flag. Creative drafts go to the system trash when appropriate. A failed move never falls back to deletion. Moving files alone does not free disk space.

## Requirements and limits

- **Git workflow.** Use Git with `git worktree list --porcelain -z` support and Python 3.9+ with its standard library. Shell examples use Bash. The Git layer checks commits and references. Run project tests separately when needed.
- **Bundled scripts.** Some instructions expect `python`, others use `python3`. Ensure the command used resolves to Python 3. Several maintenance skills look under `$HOME/.agents/skills`. For a different location, set `AGENTS_SKILLS_DIR` to the parent directory containing the individual skill folders.
- **Session history.** The collector searches `sessions/` and `archived_sessions/` under `CODEX_HOME` (default `~/.codex`) or accepts an exported file or directory via `--source`. Compressed `.jsonl.zst` archives are skipped.
- **Session cleanup.** Python 3.9+ on macOS or Linux. Use local Git for repositories, `lsof` for open-file checks and system `trash` (macOS) or `gio trash` (Linux) for recovery. [Protection rules](./session-cleanup/references/protection.md) cover session records, uploads and credentials, including in Orca scratch space. Only a verified session subdirectory can be selected there. Keep uncertain items and resources used by other tasks.

## Verification

Run the tests from the repository root. They use temporary Git repositories and local remotes. Bash is required to exercise the commands in the guides.

```bash
python3 -B -m unittest discover -s git-commit-workflow/tests
python3 -I -B -m unittest discover -s session-cleanup/tests
```

The [24 agent scenarios](./git-commit-workflow/evals/evals.json) cover read-only planning across branches, existing staged work, pushes and interrupted commits. The unit tests do not run these prompts.

The [24 cleanup scenarios](./session-cleanup/evals/evals.json) are also separate from the tests. Use isolated workspaces, synthetic records, a simulated trash backend, test-owned processes and local Git remotes only.

## License

[MIT](./LICENSE) © kinoward
