# 推送、同步与多仓库

## 范围和顺序

默认一个仓库。仅在明确要求多个项目或本次会话涉及的多个授权仓库时扩大范围。核对 Git 根目录与 `git rev-parse --git-common-dir`，识别同一仓库的关联工作树、独立嵌套仓库和子模块。无需遍历无关目录。各仓库分别解析规则、范围、分组、分支及远端。无共享写入、无依赖时可并行。阻塞只沿依赖链传递，保留其他仓库的成果。

子模块工作树的修改不会被父仓库自动提交。只在授权范围内先完成子模块提交，确认父仓库应引用的确切 OID。需要推送时，先确认子模块提交已在消费者可用的远端引用上，再暂存父仓库的 gitlink 并核实。不得默认递归推送或更新其他子模块。

## 明确推送时

1. 只推送已有提交时，不整理、暂存或提交本地文件。先核对项目允许的远端、来源分支或 OID、目标分支、upstream、实际 push URL 和可能的多个推送地址。不要打印含凭据的 URL。用户显式目标优先，其次采用明确的 upstream。无 upstream 且首次推送目标明确时可建立同名跟踪关系；只使用已核准的具名远端。读写地址不同、多个推送地址、镜像或自定义映射时先核实。Git 推送成功后可能按 fetch 映射更新本地引用；若映射会改动本地分支或其他远端的引用，停止并说明。
2. 本地 ahead/behind 可能过时。对已授权的实际推送端点，用 `git -C "$repo" ls-remote --refs --exit-code -- "$remote" "refs/heads/$target"` 查询；该示例限读写端点一致的情况。退出 2 表示无匹配引用，其他失败不得视为远端不存在。检查返回的完整引用名。仅在同步授权内按需获取目标分支，例如 `git -C "$repo" fetch --refmap= --no-prune --no-tags --no-recurse-submodules --no-write-fetch-head -- "$remote" "refs/heads/$target"`，复核实际 OID。只读分析不 fetch。
3. 比对来源、远端 OID 和所有将引入的提交。目标已包含来源时报告无需推送。本地领先时检查 `git -C "$repo" log --oneline "$remote_oid..$source_oid" --` 和累计差异，尤其是此前未授权的提交和中间提交中的敏感内容。创建新远端分支时核对将公开的历史，不能假定只传最后一条。发现无关提交、分叉、浅克隆证据不足或受保护目标时先说明，不隐式拉取合并、变基或强推。
4. 使用已核实的单一远端及单一明确的 refspec。拒绝空来源（空来源会删除分支）、特殊目的地和未获授权的附加推送选项。使用已确认的单一远端名；核对分支格式、完整来源提交 OID、允许发布的历史以及项目策略。常规推送可用下例。示例只接受标准跟踪映射，其他映射须单独核对后处理。使用完整提交表达式，避免同名分支遮蔽 OID。首次若需设置 upstream，先验证推送成功，确认本地分支仍指向该 OID、对应的跟踪引用已更新，再用 `git branch --set-upstream-to` 关联。不要附带其他分支、标签或子模块。

```bash
# 在独立 Bash 子进程中执行，任一步失败即停止。四个变量由上文的核对结果提供。
(
  set -eu
  : "${repo:?}" "${remote:?}" "${source_oid:?}" "${target:?}"
  export GIT_NO_REPLACE_OBJECTS=1
  git -C "$repo" check-ref-format "refs/heads/$target"
  git -C "$repo" check-ref-format "refs/remotes/$remote/$target"
  mapping=$(git -C "$repo" config --get-all "remote.$remote.fetch")
  if [ "$mapping" != "+refs/heads/*:refs/remotes/$remote/*" ]; then
    echo "需复核远端跟踪映射，已停止推送" >&2
    exit 1
  fi
  resolved=$(git -C "$repo" rev-parse --verify --end-of-options "${source_oid}^{commit}")
  test "$resolved" = "$source_oid"
  git -C "$repo" -c push.pushOption= push --no-follow-tags --recurse-submodules=no -- "$remote" "${source_oid}^{commit}:refs/heads/${target}"
)
```

5. 推送后再次从实际目标查询引用并核对 OID。已前进时验证来源是否为其祖先；无法确认就报告“未验证”。网络中断时先检查远端是否已接收，避免盲目重推。拒绝或失败不撤销本地提交。禁止默认使用 `--force`、`--force-with-lease`、`+` refspec、`--all`、`--mirror`、`--tags` 或删除远端分支。不绕过 Hooks 或保护策略。
6. 分仓报告真实的分支、提交及远端验证状态，说明剩余改动和待确认事项。高风险目标若存在发布或部署触发器，先说明已知影响。推送授权不包括手动部署、发布或创建 PR。
