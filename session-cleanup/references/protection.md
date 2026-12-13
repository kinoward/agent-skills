# 数据保护

保护优先于资源分类与磁盘压力。保留用户原始资料、配置、密钥、正式成果和所有聊天记录及其关联数据。禁止删除、迁移、改写、去重、压缩或归档这些记录。用户同时要求处理聊天记录时，说明本技能边界，继续其他安全项。

## 路径范围

- Codex 的活跃会话、压缩归档、线程数据库及自定义 `CODEX_HOME`。
- Claude Code 项目会话、子 Agent、记忆、配置、上传资料及 `CLAUDE_CONFIG_DIR`。
- Gemini、Antigravity、OpenCode、DeepSeek Harness/TUI 的数据目录、历史、输入索引、账号、附件及会话文件，包括 `.dsh`、`.dsh-tui`、`@deepseek-ai`。
- Orca 的会话数据库及 WAL/SHM、账号目录、编排状态、原始附件、聊天关联资源及其他 Harness 的同类数据。
- 保护 `.jsonl` 及其压缩变体、SQLite 文件、凭据和 Git 元数据。扩展名清单不能覆盖所有用户数据。发现未识别的路径时用 `--protect-root` 追加数据根。
- 扫描、检查和建计划时分别带上相同的 `--keep 'pattern'`、`--protect-root DIR`。两者均可重复。前者匹配名称、完整路径或路径后缀及祖先。不要让 Shell 提前展开。后者保护指定实际目录及内部内容。执行时沿用计划内的规则。

## 允许检查的临时区域

内置保护目录不能因内容看似临时而豁免。对独立于数据根的临时工作目录，按普通候选逐项核对。

Orca 的 `chat-scratch` 只允许检查有当前任务证据的具体会话子目录。把 `ORCA_USER_DATA_PATH` 指向已知 Orca 数据根，`scratch` 设为其 `chat-scratch/<本次会话目录>`。不要从扫描整个 Orca 目录开始。

```bash
python3 -I -B "$sweep" scan "$scratch" --scratch "$scratch" --json
python3 -I -B "$sweep" check "$preview" --scratch "$scratch" --keep 'keep.html' --json
```

确认预览已经失效、没有历史关联也不是唯一交付物后，方可用相同的 `--scratch "$scratch"` 和 `--root "$scratch"` 精确选择 `--trash "$preview"`。不处理会话目录本身，禁止永久删除。其他保护规则始终有效，不确定有无历史引用时保留。

## 文件系统保护

拒绝根目录、主目录、工作目录及其祖先、越界路径、危险别名、跨设备内容、特殊文件及身份不明的选择。不要通过别名、替代命令、改权限或修改环境绕过保护。对目录中指向其他位置的链接保持谨慎，不能跟随链接清理目标。

扫描只读元数据，聚合结果会省略保护项。目录必须在执行前完整检查，出现无法读取的条目、变化或保护命中时缩小到已核实的独立子项，不能整体移走。
