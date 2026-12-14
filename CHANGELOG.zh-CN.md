# 更新日志

[English](./CHANGELOG.md) · **简体中文**

本项目的所有重要变更都会记录在此文件中。

格式基于 [Keep a Changelog](https://keepachangelog.com/zh-CN/)，版本号遵循[语义化版本](https://semver.org/lang/zh-CN/)。

## [3.0.0] - 2026-12-14

### 移除

- `8bd9f84` `chore(skills)!`: **破坏性变更。** 可独立安装的技能从 8 个整合为 5 个。`maintain-llms-txt`、`maintain-todo-md` 和 `maintain-release-version` 的职责现由 `reconcile-project-docs` 承担。已有安装不会自动迁移。请按[迁移指南](./docs/migration.md)更新提示、脚本路径和参数，再移除旧副本。

### 新增

- `c9a8dc3` `feat(docs)`: 默认根据当前会话核对项目文档。明确要求重构时，才重新组织导航、保留历史依据，并为新会话接手准备阅读路径。
- `9856197` `feat(docs)`: 从项目入口检查文档可达性，核对本地链接和标题锚点，定位需要复查的知识地图。
- `2aac1bf` `feat(docs)`: 支持单独整理项目待办，沿用已有任务结构，检查状态标记与截止日期，未验收事项保持开放。
- `a266009` `feat(docs)`: 按提交逐次推算版本，对照发布历史核验中英文更新日志。破坏性变更须明确目标版本，版本准备不再自动发起提交。
- `392fd28` `feat(docs)`: 文档维护时按指定范围比对 Git 基线。无法安全检查仓库、索引或工作区文件时停止相关检查。

[仓库维护指南](./docs/README.md)串联了[完整开发工作流](./README.zh-CN.md#完整开发工作流)、[知识地图](./llms.txt)和[验证步骤](./docs/validation.md)。

## [2.0.1] - 2026-12-13

### 安全修复

- `7fcd24b` `fix(git)`: 仓库检查和暂存扫描都会拒绝仓库重定向及未经确认的独立索引。查询工作树状态前，先检查当前仓库及已初始化子模块是否会调用外部 clean 或 process 过滤器。
- `33c820c` `fix(git)`: 补充跨行凭据赋值、驼峰字段和常见硬编码默认值的检测，区分源码中的相等比较、动态变量及配置文件中的字面量。
- `7a36dca` `fix(cleanup)`: 修复 macOS 路径别名、显式相对路径及软链接前缀导致的 `--keep` 漏保。补充 Git 和 Docker 凭据、XDG 回收目录及同设备挂载别名保护。
- `5edef22` `fix(cleanup)`: 临时仓库含本地标签、自定义 Hook、额外 Git 元数据或无法确认已备份的分支名时，保留仓库并提示复核。

## [2.0.0] - 2026-12-13

### 移除

- `927caf2` `chore(skills)!`: **破坏性变更。** 移除 `git-commit-to-main` 安装入口。请安装 `git-commit-workflow` 并替换旧名称。如需提交到 `main`，请明确指定目标分支。已安装的旧副本不受影响。

### 变更

- `5364567` `feat(cleanup)!`: **破坏性变更。** 询问能否关闭会话时只读检查。常规 `session-cleanup` 不再补做开发任务、检查或修改文档，也不提交代码。明确要求文档维护或 Git 操作时，可分别交由 `reconcile-project-docs` 和 `git-commit-workflow` 处理。
- `8206ca4` `docs(cleanup)`: 中英文 README 补充脚本迁移、清理范围及永久删除授权说明。文件操作需要 `lsof`。回收使用 macOS 系统废纸篓或 Linux 的 `gio trash`，不再使用私有回收目录。
- `e5ba442` `test(cleanup)`: 新增 24 个隔离评估场景，涵盖只读询问、共享资源、协作技能缺失、计划失效和重复收尾。

### 新增

- `380862b` `feat(cleanup)`: 清理前检查 Git 索引、HEAD 和外层仓库，保护关联工作树，保留含独有历史或无法核实历史的临时克隆。
- `9c6128d` `feat(cleanup)`: 空间统计纳入依赖、缓存及构建产物。Orca 临时区域只允许访问已核实的单个会话目录，聊天记录、上传资料、凭据及用户指定路径仍受保护。
- `c55192a` `feat(cleanup)`: 停止临时服务前复核进程身份、子进程及 TCP 连接，停止后确认进程已退出、原端口已停止监听。
- `8d2ba8e` `feat(cleanup)`: 执行前可核对具体目标，检查文件变化与占用情况，执行后按项报告失败。永久删除须单独授权并提供 `--allow-permanent`。

**命令行迁移。** 扫描时用 `scan DIR --json` 明确指定目录。旧文本格式和 `--since` 筛选已移除。原 `sweep.py trash` 请改用[计划、执行与复查流程](./session-cleanup/references/cleanup.md)。核对计划后，将原始 JSON 传给 `apply --execute <id>`，再将执行回执传给 `verify`。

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

[3.0.0]: https://github.com/kinoward/agent-skills/compare/v2.0.1...v3.0.0
[2.0.1]: https://github.com/kinoward/agent-skills/compare/v2.0.0...v2.0.1
[2.0.0]: https://github.com/kinoward/agent-skills/compare/v1.3.1...v2.0.0
[1.3.1]: https://github.com/kinoward/agent-skills/compare/v1.3.0...v1.3.1
[1.3.0]: https://github.com/kinoward/agent-skills/compare/v1.2.0...v1.3.0
[1.2.0]: https://github.com/kinoward/agent-skills/compare/v1.1.0...v1.2.0
[1.1.0]: https://github.com/kinoward/agent-skills/compare/v1.0.0...v1.1.0
[1.0.0]: https://github.com/kinoward/agent-skills/releases/tag/v1.0.0
