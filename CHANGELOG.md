# Changelog

**English** · [简体中文](./CHANGELOG.zh-CN.md)

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/), and this project adheres to [Semantic Versioning](https://semver.org/).

## [3.0.0] - 2026-12-14

### Removed

- `8bd9f84` `chore(skills)!`: **Breaking.** The catalog now has five installable skills. Replace `maintain-llms-txt`, `maintain-todo-md` and `maintain-release-version` with `reconcile-project-docs`. Existing installations do not migrate automatically. Follow the [migration guide](./docs/migration.md) to update prompts, script paths and arguments before removing old copies.

### Added

- `c9a8dc3` `feat(docs)`: Reconcile the current session with project documentation by default. Explicitly request a restructure to reorganize navigation, preserve historical evidence and prepare a handoff to a new agent.
- `9856197` `feat(docs)`: Trace reachable pages from project entry points, check local links and heading anchors, and identify which knowledge maps need attention.
- `2aac1bf` `feat(docs)`: Maintain project tasks independently. Preserve local task layouts, check status markers and deadlines, and keep unverified work open.
- `a266009` `feat(docs)`: Preview version increments commit by commit and check bilingual changelogs against release history. Breaking changes require an explicit target. Version preparation no longer initiates a commit.
- `392fd28` `feat(docs)`: Compare scoped Git baselines during documentation work and stop when the repository, index or working files cannot be inspected safely.

The [maintainer guide](./docs/README.md) connects the [development workflow](./README.md#complete-development-workflow), [task map](./llms.txt) and [verification steps](./docs/validation.md).

## [2.0.1] - 2026-12-13

### Security

- `7fcd24b` `fix(git)`: Reject redirected repository contexts and unconfirmed alternate indexes in both Git helpers. Check for active clean and process filters before inspecting the worktree or its initialized submodules.
- `33c820c` `fix(git)`: Detect multiline credential assignments, camel-case fields and common hardcoded fallbacks. Distinguish comparisons and dynamic identifiers in source code from literal configuration values.
- `7a36dca` `fix(cleanup)`: Honor `--keep` across macOS path aliases, explicit relative paths and symlinked prefixes. Protect Git and Docker credentials, XDG trash and same-device mount aliases.
- `5edef22` `fix(cleanup)`: Retain temporary repositories for review when local tags, custom hooks, extra Git metadata or unverified branch names may contain work that has no backup.

## [2.0.0] - 2026-12-13

### Removed

- `927caf2` `chore(skills)!`: **Breaking.** The `git-commit-to-main` installation entry is gone. Install `git-commit-workflow`, update calls to the old name and specify `main` when needed. Existing local copies are untouched.

### Changed

- `5364567` `feat(cleanup)!`: **Breaking.** Asking whether a session can close is read-only. Routine `session-cleanup` no longer finishes outstanding development, checks or edits documentation, or commits changes. Explicit requests can delegate documentation and Git work to `reconcile-project-docs` and `git-commit-workflow`.
- `8206ca4` `docs(cleanup)`: Both READMEs explain how to migrate scripts, choose the cleanup scope and authorize permanent removal. File operations require `lsof`. Recovery uses system Trash on macOS or `gio trash` on Linux, with no private fallback directory.
- `e5ba442` `test(cleanup)`: Add 24 isolated scenarios covering read-only questions, shared resources, missing collaborators, stale plans and repeated cleanup.

### Added

- `380862b` `feat(cleanup)`: Check the index, HEAD and enclosing repositories before removing files. Protect linked worktrees and keep temporary clones with unique or uncertain history.
- `9c6128d` `feat(cleanup)`: Include dependencies, caches and build artifacts in space estimates. Limit Orca scratch access to one verified session and keep exclusions for chat records, uploads, credentials and user-selected paths active.
- `c55192a` `feat(cleanup)`: Recheck process identity, child processes and TCP connections before stopping a temporary service. Verify that the process exited and its ports are no longer listening.
- `8d2ba8e` `feat(cleanup)`: Review exact targets before execution. Detect changed files, check for open handles and report partial failures. Permanent removal requires separate authorization and `--allow-permanent`.

**CLI migration.** Use `scan DIR --json` with an explicit directory. The old text format and `--since` filter are gone. Replace `sweep.py trash` with [plan, apply and verify](./session-cleanup/references/cleanup.md). Review the plan before passing its original JSON to `apply --execute <id>`, then pass the receipt to `verify`.

## [1.3.1] - 2026-12-13

### Fixed

- `2779dce` `fix(git)`: Stop blocking direct environment lookups and unquoted null values as credentials. Flag uncertain expressions for review and keep detecting hardcoded defaults.
- `63fcc3d` `fix(git)`: Finish read-only plans before any branch switch. Check the active index lock for each worktree before writing.
- `7391a93` `fix(git)`: Guard fast-forward merges against squash defaults. Check tracking mappings and disambiguate the source commit when pushing.

### Changed

- `976b784` `test(git)`: Add scenarios for planning against a different target branch and committing code that reads credentials from the environment. The evaluation set now contains 24 cases.

## [1.3.0] - 2026-12-13

### Added

- `cfa7a2b` `feat(skills)`: Install `git-commit-workflow` on its own to draft English messages, plan atomic commits and split related changes on the current branch. Push only when requested.
- `4e54287` `feat(git)`: Inspect staged, unstaged and untracked files alongside branch, worktree and submodule state before planning a commit.
- `2e5aee1` `feat(git)`: Validate commit messages and branch names, with separate feedback for formatting errors and style suggestions.
- `d2db5d1` `feat(git)`: Screen staged file contents for potential credentials without printing matched values. Flag skipped files for review.

### Changed

- `d99c2ef` `test(git)`: Add 22 evaluation scenarios covering read-only requests, mixed ownership, interruptions, worktrees and pushes.

### Deprecated

- `6486a25` `chore(skills)`: Archive `git-commit-to-main` and retain its installable name for legacy calls. To keep the previous target with `git-commit-workflow`, specify local `main` explicitly.

## [1.2.0] - 2026-11-27

### Added

- `session-cleanup` skill: close out a session by finishing in-scope loose ends, fixing doc drift, committing session-owned changes, moving throwaway files to the Trash and reporting their size, and re-checking; session records are never moved
- Simplified Chinese versions of the README (`README.zh-CN.md`) and changelog (`CHANGELOG.zh-CN.md`)

### Changed

- Redesigned the README: badges, a skill catalog grouped by category, a diagram of how the skills work together, a requirements table, and the repository layout

## [1.1.0] - 2026-11-26

### Added

- `git-commit-to-main` skill: local commit-splitting and fast-forward-to-main workflow
- `distill-session-history` skill: distill agent session history into durable project knowledge
- `reconcile-project-docs` skill: reconcile project docs with conversation and repository state
- `maintain-llms-txt` skill: maintain and validate `llms.txt` navigation files
- `maintain-release-version` skill: maintain release versions and changelog entries
- `maintain-todo-md` skill: maintain and validate `TODO.md` task lists

## [1.0.0] - 2026-03-22

### Added

- `mise-guide` skill: teaches agents how to use mise for dev tool versions, environment variables, and project tasks

[3.0.0]: https://github.com/kinoward/agent-skills/compare/v2.0.1...v3.0.0
[2.0.1]: https://github.com/kinoward/agent-skills/compare/v2.0.0...v2.0.1
[2.0.0]: https://github.com/kinoward/agent-skills/compare/v1.3.1...v2.0.0
[1.3.1]: https://github.com/kinoward/agent-skills/compare/v1.3.0...v1.3.1
[1.3.0]: https://github.com/kinoward/agent-skills/compare/v1.2.0...v1.3.0
[1.2.0]: https://github.com/kinoward/agent-skills/compare/v1.1.0...v1.2.0
[1.1.0]: https://github.com/kinoward/agent-skills/compare/v1.0.0...v1.1.0
[1.0.0]: https://github.com/kinoward/agent-skills/releases/tag/v1.0.0
