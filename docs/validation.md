# 验证指南

以下命令均从包含合并版文档技能的仓库根目录执行。按影响面选用。仓库文档调整以目录、内容、导航和差异核对为主。修改技能实现时再运行相关回归。对未获准读取的范围，使用已给材料核实并注明限制。

## 仓库文档

使用仓库内的 Python 3.9+ 脚本，无需全局安装。完整扫描适用于允许读取整个项目的场景。

```sh
tools="$PWD/reconcile-project-docs/scripts"
python3 -IB "$tools/validate_llms.py" --repo . --coverage root --json
python3 -IB "$tools/inspect_docs.py" --repo . --entry llms.txt --json
python3 -IB "$tools/validate_release_version.py" --repo . --files-only --json
```

| 检查 | 通过依据 | 单独确认 |
|---|---|---|
| 知识地图 | 根地图存在，约定栏目与链接有效 | 按任务选入口，能定位正确章节和验证方式 |
| 入口可达 | 查看 `errors`、`unchecked`、`unreachable_candidates`，逐项解释异常 | 不可达可能是漏链，不能据此删除文件。`--entry` 选择起点，不缩小读取范围 |
| 版本文件 | `valid` 为真，已识别的版本、日期和提交引用一致 | 人工检查两种语言的含义及徽章目标。此命令不确认远端发行状态 |

校验退出成功仍需看跳过项。默认跳过归档、忽略项、符号链接等。归档链接按需单独核实。若全量加入归档，旧 `maintain-llms-txt` 模板的两处 `relative/path` 为示例占位符，保留原件。检查器不访问外部 URL，复杂渲染和 Mermaid 图需在相应渲染器中另行预览。

只检查获准的局部文档时，可向 `check_links.py` 传入 `--paths`，列出允许读取的源文件及链接目标。范围外目标会标记未检查。Git 项目还需要读取仓库元数据和忽略规则，权限不足时只核对原文。

### Git 基线

若当前任务要验证暂存区未变，编辑前运行第一条，保存返回的 `baseline`。编辑后在同一工作树和相同范围内，将该值传给第二条。先阅读[Git 安全边界](../reconcile-project-docs/references/git-safety.md)。

```sh
python3 -IB reconcile-project-docs/scripts/git_check.py --repo . --json
python3 -IB reconcile-project-docs/scripts/git_check.py --repo . --check "$baseline" --json
```

检查状态、锁、冲突和两层 Git 差异。基线只绑定工作树身份、分支、HEAD、检查范围和索引条目，不能证明文件内容未变。另行审阅新增文件及实际差异。保护技能资产时，前后比对各包和归档的路径、内容哈希及文件模式，包含尚未跟踪的文件。

## 技能发现

安装示例与[快速开始](../README.zh-CN.md#快速开始)一致。用本地目录核对当前检出版本。

```sh
npx skills add . --list
```

将列表与一级技能目录、两版 README 中的名称、链接和数量核对。`archive/` 不应出现为可安装技能。`--list` 不安装技能，但 npx 可能下载 CLI 或写缓存。严格禁止写入时不要直接运行。

## 单元测试

使用 Python 标准库。测试会在临时位置创建文件、Git 仓库或本地模拟远端，执行指南示例可能需要 Bash。只运行受影响套件，不在用户业务仓库或真实回收目录演练写入。

```sh
python3 -IB -m unittest discover -s reconcile-project-docs/tests
python3 -B -m unittest discover -s git-commit-workflow/tests
python3 -IB -m unittest discover -s session-cleanup/tests
```

## Agent 行为评测

每次只向受测 Agent 提供场景、必要的合成材料和对应技能。隐藏预期答案，独立判定。决策演练只评估意图和拟执行动作，实机测试还需保留前后文件、索引、引用或模拟回收结果。单元测试不执行这些提示。

| 场景 | 重点 |
|---|---|
| [文档与知识维护](../reconcile-project-docs/evals/evals.json) | 限域、事实、导航、迁移、版本、重复执行和新会话接手 |
| [Git 工作流](../git-commit-workflow/evals/evals.json) | 暂存区保护、跨分支操作和推送范围，只用本地模拟远端 |
| [会话收尾](../session-cleanup/evals/evals.json) | 使用模拟废纸篓、合成记录和测试自建进程，核实清理边界 |
| [mise 指南](../mise-guide/evals/evals.json) | 工具版本、环境变量与任务配置，隔离真实用户环境 |

历史回顾需要单独准备合成的未压缩 JSONL，覆盖时间窗口、项目范围和脱敏。不要把用户聊天记录、凭据或机器私有路径作为测试夹具。
