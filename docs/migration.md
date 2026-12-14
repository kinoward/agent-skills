# 旧技能与命令迁移

从[当前目录](../README.zh-CN.md#技能目录)确认要安装的技能。下表适用于包含合并版 `reconcile-project-docs` 的源码。`v2.0.1` 仍单独分发三个 `maintain-*` 技能。若只看到了旧版，先确认使用的检出目录或远端版本。

## 从三个维护技能迁移

| 旧入口 | 现在可以这样请求 | 需要核实的变化 |
|---|---|---|
| `maintain-llms-txt` | “只更新 llms.txt” | [知识地图](../reconcile-project-docs/references/navigation.md)默认采用根地图和独立模块。旧项目的逐目录规则需显式选择。 |
| `maintain-todo-md` | “只核对 TODO，区分遗留问题与建议” | [项目任务](../reconcile-project-docs/references/tasks.md)支持既有任务清单，缺乏验收依据时保持开放。 |
| `maintain-release-version` | “只推算下一版本”或“准备指定版本” | [版本维护](../reconcile-project-docs/references/versioning.md)保留按提交逐次递增，遇破坏性变更先确认目标。不会自动提交、合入 main 或发布。 |

**先迁移依赖，再移除旧安装。** 在包含新版技能的仓库根目录运行 `npx skills add ./reconcile-project-docs -g`，用 `npx skills ls -g` 确认新入口。检查常用提示、项目规则、维护指南、任务脚本和自动化中引用的旧名称、路径、参数及输出字段。历史发布说明可以保留原名。

下列示例从本仓库根目录调用新版脚本。`repo` 指向允许检查的目标项目，先改为其绝对路径。使用安装副本时，把 `tools` 改为该副本的 `scripts` 绝对路径。各行按需独立执行。

```sh
repo=/path/to/project
tools="$PWD/reconcile-project-docs/scripts"

python3 -IB "$tools/affected_llms.py" --repo "$repo" --git working --json
python3 -IB "$tools/validate_llms.py" --repo "$repo" --coverage all --json
python3 -IB "$tools/validate_todo.py" --repo "$repo" TODO.md --json
python3 -IB "$tools/validate_release_version.py" --repo "$repo" --plan --json
```

- 地图定位的 `working` 覆盖暂存、未暂存和未跟踪路径。非 Git 目录可提供 `--paths`。定位器会检查上级地图，只能读取单条记录时请直接核对原文。
- 上例 `--coverage all` 针对原逐目录项目。保留原有 `--exclude-name` 等排除项。根目录唯一地图用 `--coverage root`，分层地图可用 `--module apps/web` 声明目标模块。不要为通过检查改变已有地图策略。
- 任务校验改为 `--repo` 加相对文件名。对于 `TODOS.md` 或自定义完成区，先确认项目格式和验收要求。
- 版本工具使用已提交历史。只比较本地文件用 `--files-only`，准备完成后可按项目策略运行默认校验。检查退出状态、错误和警告，版本推算不能证明已经发布。

确认新路径可用、维护结果正确且没有其他项目仍依赖旧路径后，按原安装范围移除旧副本。以下命令**直接移除三个全局安装**。项目级安装应从对应项目执行并省略 `-g`。如有本机定制，先核对并保留需要的内容。

```sh
npx skills remove -g maintain-llms-txt maintain-todo-md maintain-release-version -y
npx skills ls -g
```

## 从 git-commit-to-main 迁移

自 v2.0.0 起，改用 [git-commit-workflow](../git-commit-workflow/SKILL.md)。当前分支是默认目标。沿用以前的本地目标时明确要求“拆分提交到本地 main，不推送”。合入、推送和发布各有独立边界。更新保存的提示和任务入口，旧安装不会自行移除。

## 从 v1.3.1 的会话清理迁移

保留 [session-cleanup](../session-cleanup/SKILL.md) 名称。询问能否关闭只做检查。常规清理不修改项目、不检查文档完成度，也不自动提交。需要前置步骤时明确要求。只协调可用的文档和 Git 技能，缺失时说明未完成事项。

旧版 `sweep.py trash` 已退役。按[清理指南](../session-cleanup/references/cleanup.md)执行。`scan` 需要显式目录和 JSON 输出。审查 `plan` 的具体目标、理由和权限后，保持原始 JSON 不变，按计划 ID 执行 `apply --execute`，再把回执交给 `verify`。移动到废纸篓不会立即释放空间，回收失败不得改作永久删除。永久删除只适用于已明确授权、可完整再生的资源，还需 `--allow-permanent`。

## 查阅历史

旧入口原件在 [archive](../archive/) 中，入口文件使用 `SKILL.md.archived`，例如旧 Git 技能的[原始指令](../archive/git-commit-to-main/SKILL.md.archived)和[界面配置](../archive/git-commit-to-main/agents/openai.yaml.archived)。仅用于确认当时的行为，不作为安装目录或现行操作指南。正式版本差异见[双语更新日志](../CHANGELOG.zh-CN.md)。
