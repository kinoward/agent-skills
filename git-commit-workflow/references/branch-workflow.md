# 分支命名与目标处理

## 名称

遵循 [Conventional Branch 1.1.0](https://conventionalbranch.org/zh/)，生成时选描述用途的短前缀。

| 意图 | 示例 |
|---|---|
| 功能 | `feat/issue-123-user-profile` |
| 修复 | `fix/token-refresh-loop` |
| 紧急修复 | `hotfix/payment-timeout` |
| 发布 | `release/v1.2.0` |
| 维护 | `chore/update-dependencies` |

描述使用英文小写字母、数字及分隔用的单个连字符或点。分隔符不相邻、不在首尾，适用时按项目约定加入小写工单号。主干 `main`、`master`、`develop` 不加前缀。`feature/`、`bugfix/`、`ai/`、`claude/`、`codex/`、`cursor/`、`copilot/` 也符合标准，但不默认生成。保留已有分支，不因建议或校验结果擅自改名。项目扩展应标明与标准的差异。

运行 `python3 -B "$SKILL_DIR/scripts/validate.py" branch "$name" --json`。0 表示格式通过，检查 warnings；1 为不符合，2 为运行错误。校验不证明分支可创建。只起名时仅返回名称，只校验时说明结果。实际创建前核对重名、大小写、引用路径冲突和 Worktree 占用情况。

## 写入前确认

只读分析到此为止。以下创建、切换或合并操作各自需要明确授权。

- 未指定目标则保持当前分支。分离 HEAD 时先确认归属。初始仓库可在已有的未出生分支创建首个提交，无需先创建空提交。
- 仅创建本地分支用 `git -C "$repo" branch --no-track -- "$name" HEAD`；只有用户希望切换时才用 `git -C "$repo" switch --no-recurse-submodules --no-overwrite-ignore -c "$name" HEAD`。默认基于 HEAD，用户或项目规定其他基点时先核实。无基点、分支重名或目标不存在且创建意图不明时先澄清。创建不附带拉取、推送或删除。
- 指定目标与当前分支相同，直接按计划提交。不同则先通过 `git -C "$repo" worktree list --porcelain -z` 和 `git -C "$repo" log --left-right --oneline "refs/heads/$target...HEAD" --` 核实目标、独占提交、分叉及用户希望目标包含的历史。不要把来自用户的任意文本当作选项、表达式或命令。
- 没有额外历史、没有工作区冲突或无关暂存且目标未被占用时，核对被忽略文件也不会被覆盖后，可用 `git -C "$repo" switch --no-guess --no-recurse-submodules --no-overwrite-ignore -- "$target"` 切到已存在的目标再提交。切换前后比较差异，禁止强制切换。仅要求提交到目标分支时不推进来源分支。只有用户同时授权在来源提交并合入目标，才可先在当前分支完成本次工作，核验整个增量，再在目标工作树快进。
- 目标已在另一 Worktree 检出时，不绕过占用限制。确认该工作区已获授权、无人并行写入、无未完成操作且干净，再在该处执行。未确认时仅报告对应工作区及需要决定的动作。
- 合并前记录已复核的来源提交 OID，核对目标工作树当前分支、HEAD 与基线。若目标已包含该提交则无需重复合并。检查目标分支的 `branch.<name>.mergeOptions`，若与预期不兼容先停下。否则用 `git -C "$target_tree" -c submodule.recurse=false merge --no-squash --ff-only --no-overwrite-ignore "${source_oid:?}^{commit}"`，要求目标 HEAD 精确等于来源 OID 且索引干净，不能仅凭退出码判断成功。无法快进、含无关提交、需 PR 或存在保护规则时停下说明。不要自动 rebase、squash、cherry-pick、stash、reset、clean 或删除分支。
- 报告原工作树和目标工作树各自的最终状态，特别说明是否切换分支。远端目标只指远端时，不顺带改同名本地分支。
