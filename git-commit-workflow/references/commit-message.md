# 英文提交信息

## 依据

只拟稿时，优先采用用户给定的 diff 或范围，否则先看暂存差异。索引无改动时，使用用户提供的描述或明确的工作区范围。没有可用事实时只问缺失的信息。多组需要分别拟稿时，每组一段可复制的文本。不暂存、不提交、不附 shell 命令或额外解说。

实际提交时依据本组最终暂存差异和已证实的上下文。查看目标项目的贡献指南、commitlint 规则和相关提交惯例。区分未暂存的其他工作。项目硬性要求与英文格式冲突时先说明。

## 结构

依据 [Conventional Commits 1.0.0](https://www.conventionalcommits.org/en/v1.0.0/)。

```text
<type>[optional scope][!]: <description>

[optional body]

[optional footer(s)]
```

- 新功能用 `feat`，修复用 `fix`。其他常见类型为 `perf`（性能）、`refactor`（重构）、`docs`、`test`、`style`（仅格式）、`build`（构建及依赖）、`ci`、`chore` 和 `revert`。允许项目约定的其他类型。按实际影响选择，不按文件扩展名猜测。
- 有清晰归属时用括号注明模块，例如 `fix(auth): ...`。类型及范围后可加 `!`，再接英文冒号、空格和摘要。破坏性变更必须使用 `!` 或 `BREAKING CHANGE: ...`，也支持 `BREAKING-CHANGE: ...`。有迁移成本时写出调用方应做的调整。
- 标题与正文、正文与脚注之间空一行。多个脚注可连续写，如 `Refs: #42` 和 `Closes #76`。只引用确定相关的事项，确有关闭意图时才使用自动关闭关键字。

## 写作偏好

标题、正文和脚注说明全用英文，标识符与专有名称保持原样。用小写类型、祈使语气，摘要以小写动词开头，末尾无句号。标题优先约 50 字符，通常不超过 72，正文按语义适当换行。除非用户或项目明确要求，不附 Emoji、工具宣传、AI 署名或 `Co-Authored-By`。

先找出变更前的限制或触发条件，再说明修改如何影响使用者或维护者。只写有证据的原因、结果和取舍，不能把假设、预期收益或尚未运行的测试当作事实。简单变更可以只有标题，动机不明显时写正文，涉及迁移时给出具体影响。避免逐文件复述。

```text
docs: correct the installation command
```

```text
fix(auth): share pending token refresh requests

Concurrent requests could each trigger a refresh when the token
expired. Reuse the pending request so callers receive the same
credentials without duplicate network calls.
```

```text
feat(api)!: switch to cursor pagination

Inserting records between page requests could shift offsets and
cause results to appear twice.

BREAKING CHANGE: replace the offset parameter with the cursor
returned by the previous page.
```

## 校验

将 UTF-8 纯文本通过标准输入交给 `python3 -B "$SKILL_DIR/scripts/validate.py" message --stdin --json`。不要将消息插值到 shell 命令。退出 0 仍需查看 warnings，1 表示结构错误，2 表示用法或运行条件问题。脚本检查标题、分隔和破坏性标记。语言、动机、普通脚注语义和修改归属由 Agent 复核。提交前使用校验过的同一份内容。
