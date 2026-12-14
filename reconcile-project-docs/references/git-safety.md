# Git 与文件安全

只在获准范围内读取 Git。没有权限检查仓库元数据时，用用户给出的补丁或逐文件核对。无 Git 直接跳过。不得读取被忽略文件、私人聊天及凭据。严格只读不写文件、缓存、临时报告、Git 对象或索引，不调用会产生此类副作用的检查、联网或生成流程。

## 建立并核对基线

下例仅用于可查 Git 且限定这两条路径的项目。仅有单条正文的读取权时不要执行。路径相对所给目录，输出相对工作树根。保留相同的目录、路径范围及索引参数。

```sh
python3 -IB "$SKILL_DIR/scripts/git_check.py" -C "$repo" --json -- README.md docs/guide.md
# 从成功结果取 baseline，写入前重看状态与原文，完成后复核
python3 -IB "$SKILL_DIR/scripts/git_check.py" -C "$repo" --check "$baseline" --json -- README.md docs/guide.md
```

基线绑定根目录、实际 Git 目录、索引路径、分支、HEAD、字面范围及暂存条目。`--check` 另做两层空白检查。摘要相同不能证明工作树、索引元数据、文件内容或其他仓库没有变化。对比原文与本次实际修改，直接检查新增文件。锁、冲突、未完成的 Git 操作、基线变化或归属不明时暂停相关写入，不删锁或回退。

- 发现拆分索引特征（Git 读取可能触碰共享文件时间戳）、符号链接形式的 .git、环境重定向、异常索引或活动过滤器时停止受影响检查，禁止用普通 Git 命令绕过。独立索引须明确核准，`--index-file` 与环境 `GIT_INDEX_FILE` 必须为同一绝对路径。状态检查不深入子模块，查看 skipped_submodules。需要时在另获授权的子项目单独检查。
- 其他必要差异和历史读取使用同目录脚本 [GitReader](../scripts/git_read.py) 的受保护环境，按字面路径限定，先完成同范围安全检查。只读取必要的非敏感内容。差异禁用外部 diff、textconv 和子模块递归，不创建树对象。
- 不使用 add、commit、mv、reset、restore、checkout、stash、clean、fetch、pull、push、tag 写操作或任何变更引用的命令。不能用强制重试绕过保护。
