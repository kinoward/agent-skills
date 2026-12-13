# 精确暂存与逐组核验

## 建立基线

路径取自 Git 的 NUL 分隔结果，保留原始名称和重命名两端。只检查限定范围时在 `--` 之后逐个传入字面路径，不展开通配符。下例针对完整仓库。

```bash
export GIT_NO_REPLACE_OBJECTS=1
read_git=(git --no-optional-locks --no-pager --literal-pathspecs -c core.fsmonitor=false -c diff.autoRefreshIndex=false -C "$repo")
GIT_NO_LAZY_FETCH=1 "${read_git[@]}" diff --cached --no-ext-diff --no-textconv --stat --
GIT_NO_LAZY_FETCH=1 "${read_git[@]}" diff --no-ext-diff --no-textconv --stat --
```

去掉 `--stat` 查看必要差异，避免展示凭据。禁用可选锁和缓存刷新不能阻止所有仓库自定义程序。严格只读且过滤器、子模块配置或网络取回可能产生副作用时，改用已有补丁或报告未检查范围。

`inspect_repo.py` 的 `index_sha256` 仅覆盖暂存条目，不代表工作树内容或元数据。写入前重新核对 HEAD、分支、索引与目标 hunk。基线或并发状态变化时重新判断归属。

## 逐组暂存

- 普通 `git commit` 包含整个索引。只有既有暂存项全部属于本组时才直接提交。可以先处理已经完整暂存且符合依赖顺序的组。不能隔离的无关暂存会阻塞同仓提交，先询问如何处理。不得擅自取消暂存、清空或重建用户的索引。
- 文件整份属于本组时用 `git --literal-pathspecs -C "$repo" add -- "$path"`。覆盖重命名的相关新旧路径。目录仅在所有内容都获授权时使用。不要默认 `add .`、`add -A`、`commit -a` 或强制添加忽略文件。
- 若整份文件已正确暂存，不要再 add 工作树版本。不要为绕开无关暂存直接向 commit 传路径；这种用法可能带入对应文件的未暂存修改。
- 同一文件有独立变化时，从索引到工作树的真实补丁中选取完整 hunk，保留文件头和足够上下文。先把选中补丁经标准输入交给 `git -C "$repo" apply --cached --check -`，成功后对同一补丁用 `git -C "$repo" apply --cached -`。不改工作树，不自动三方合并。核对两层差异。上下文交织、混合所有权或二进制修改不能安全分离时暂停该部分。
- 仅要求暂存时也要先检查敏感内容，核对暂存结果后结束，不进入提交。

## 检查内容

提交前核对实际暂存清单、完整差异及 `git diff --cached --check` 结果。检查未合并条目、冲突标记及空白问题，区分项目规则和既有问题，不自动修文件。

```bash
python3 -B "$SKILL_DIR/scripts/sensitive_files.py" --repo "$repo" --staged --json
```

脚本只扫描暂存变化对应的完整新对象，不能代替暂存前审查。它不检查工作树未暂存版本、未跟踪文件及历史。限读部分文件时不要对其余路径做全索引扫描。命中可能是存量内容，只报告脱敏路径、行号及原因。

- `ok`（0）代表初筛未命中，仍要检查实际差异。
- `review` 或 `blocked`（1）查看 findings 与 skipped。阻断项必须查清，真实凭据及无法排除的敏感风险不得提交。脱敏模板不能仅凭名称放行。风险若已在索引，暂停提交，不擅自撤销暂存。
- `error`（2）代表检查未完成。不得将检查失败当作通过。
- 二进制、大于 1 MiB 的文件、符号链接、子模块指针等按用途另行核验，不跟随不可信链接。删除没有新内容可扫。默认排除无关日志和缓存，按项目规则处理已跟踪文件和生成物。不删文件、不改忽略规则、跟踪状态或 Git 配置。

## 核验提交

提交前最后一次核对基线和暂存范围。仅在已授权的提交阶段可用 `git write-tree` 记录预期树，禁止在只读阶段使用。执行后对照 HEAD 的树、父节点、实际消息和路径；初始提交用 `git diff-tree --root -r --no-commit-id --name-status -z HEAD`。检查剩余两层差异和 Hook 产生的变化。失败也要先确认 HEAD 是否已前进；发生偏差时不重复提交、不 amend、不 reset，报告并重新规划。
