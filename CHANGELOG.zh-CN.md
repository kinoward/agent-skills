# 更新日志

[English](./CHANGELOG.md) · **简体中文**

本项目的所有重要变更都会记录在此文件中。

格式基于 [Keep a Changelog](https://keepachangelog.com/zh-CN/)，版本号遵循[语义化版本](https://semver.org/lang/zh-CN/)。

## [1.3.1] - 2026-12-13

### 修复

- `2779dce` `fix(git)`: 修复直接读取环境变量、未加引号的空值被误判为凭据的问题。动态表达式提示复核，硬编码默认值仍会触发拦截。
- `63fcc3d` `fix(git)`: 只读规划在切换分支前结束。写入前检查各工作树实际使用的索引锁。
- `7391a93` `fix(git)`: 防止默认压缩合并设置干扰快进合并。推送前核实远端跟踪映射，避免同名分支遮蔽来源提交。

### 变更

- `976b784` `test(git)`: 新增跨分支只读规划和配置读取代码提交两个回归场景，行为评估集增至 24 例。

## [1.3.0] - 2026-12-13

### 新增

- `cfa7a2b` `feat(skills)`: 新增可独立安装的 `git-commit-workflow`。可只读拟写英文提交信息、规划原子化拆分，也可在当前分支逐组提交，仅按明确要求推送。
- `4e54287` `feat(git)`: 规划提交前可分别查看已暂存、未暂存和未跟踪的文件，以及分支、工作树和子模块状态。
- `2e5aee1` `feat(git)`: 校验提交信息和分支名，区分格式错误与风格建议。
- `d2db5d1` `feat(git)`: 从暂存版本初筛潜在凭据，不回显匹配值，并标明需要人工复核的未扫描文件。

### 变更

- `d99c2ef` `test(git)`: 提供 22 个行为评估场景，涵盖只读请求、多人改动、任务中断、工作树和推送。

### 弃用

- `6486a25` `chore(skills)`: `git-commit-to-main` 已归档并停止更新，旧名称仍可安装。使用 `git-commit-workflow` 时，如需沿用原目标，请明确指定本地 `main`。

## [1.2.0] - 2026-11-27

### 新增

- `session-cleanup` skill：为会话收尾，包括完成范围内的遗留事项、修正文档漂移、提交本会话产生的改动、将临时文件移入废纸篓并报告其占用空间，最后再次检查；不会移动任何会话记录
- README（`README.zh-CN.md`）和更新日志（`CHANGELOG.zh-CN.md`）的简体中文版本

### 变更

- 重新设计 README：加入徽章、按类别分组的 skill 目录、展示各 skill 协同关系的示意图、环境要求表以及仓库结构

## [1.1.0] - 2026-11-26

### 新增

- `git-commit-to-main` skill：本地拆分提交并 fast-forward 合并到 main 的工作流
- `distill-session-history` skill：将 agent 会话历史提炼为可长期保留的项目知识
- `reconcile-project-docs` skill：让项目文档与对话和仓库状态保持一致
- `maintain-llms-txt` skill：维护并校验 `llms.txt` 导航文件
- `maintain-release-version` skill：维护发布版本和更新日志条目
- `maintain-todo-md` skill：维护并校验 `TODO.md` 任务列表

## [1.0.0] - 2026-03-22

### 新增

- `mise-guide` skill：指导 agent 使用 mise 管理开发工具版本、环境变量和项目任务

[1.3.1]: https://github.com/kinoward/agent-skills/compare/v1.3.0...v1.3.1
[1.3.0]: https://github.com/kinoward/agent-skills/compare/v1.2.0...v1.3.0
[1.2.0]: https://github.com/kinoward/agent-skills/compare/v1.1.0...v1.2.0
[1.1.0]: https://github.com/kinoward/agent-skills/compare/v1.0.0...v1.1.0
[1.0.0]: https://github.com/kinoward/agent-skills/releases/tag/v1.0.0
