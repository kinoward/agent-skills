# 维护知识地图

从项目约定的入口按问题找答案。根 `AGENTS.md` 说明如何行动，`llms.txt` 指向要读的文件或章节，正文承载具体事实。局部限读时从获准路径直接核对，不运行会额外访问仓库或上级地图的检查。

## 选择覆盖范围

- 体系重构时建立根 `llms.txt`。日常维护按项目规则补齐授权范围内缺失的地图。若只允许更新一份专题或项目明令使用不同的入口，说明缺口，不擅自扩写。
- 默认只在独立应用、服务、包、明确业务边界或具有独立验证路径的知识专题下建立分层地图。根地图按任务指向相应模块，各模块只维护本级入口。在命令中用 `--module` 显式声明应有地图的目录，避免凭规模猜测。
- 已有根目录唯一地图、全目录覆盖、语言、栏目和排除约定优先。不要把已有多层地图直接合并，也不要仅为校验而批量创建空文件。按需使用[地图模板](../assets/llms-template.md)代码块内的正文，保持一级标题、空行、引用概述和简短说明。四个默认栏目依次说明入口、职责边界、验证、相关资料。
- 使用仓内相对路径，给出阅读理由。链接可精确到标题锚点，也可用 `→` 和反引号包围的完整标题指明唯一章节。避免重复正文，绝不写入密钥、私人链接、用户资料或运行日志。
- 文件位置、用途、接口、责任归属、验证方法或关键入口变化时复核本级和相关父级。正文数值变化且导航仍准确时无需更新地图。跨模块契约变化还要检查使用方。默认由根图概括 `.agents/skills`，不在技能目录生成导航。
- 移动或删除前查入链和出链，包括脚本、附件、跨仓和旧版入口。先判断缺失导航、历史资料及外部消费方。不可达候选仅供排查，不能直接判定无用。日常地图保留简要归档入口，需要时才读历史正文。

## 只读工具

优先使用项目已有且适用的检查。下方每条命令都是独立示例，按任务选择。先设置技能目录 `SKILL_DIR` 和项目根目录 `repo` 的绝对路径。Git 检查须遵守[只读边界](git-safety.md)。省略 `--json` 得到简报。

```sh
# 完整读取获准时，沿现有根入口盘点导航和孤立候选
python3 -IB "$SKILL_DIR/scripts/inspect_docs.py" --repo "$repo" --json
# 已知改动，寻找需要复查的本级及上级地图
python3 -IB "$SKILL_DIR/scripts/affected_llms.py" --repo "$repo" --paths docs/setup.md
# Git 项目获准查看整个工作树时，可改用 --git working，包括暂存、未暂存和未跟踪
python3 -IB "$SKILL_DIR/scripts/affected_llms.py" --repo "$repo" --git working
# 根 + 本次明确要求的独立模块，同时检查其余既有地图
python3 -IB "$SKILL_DIR/scripts/validate_llms.py" --repo "$repo" --module apps/web --module docs
# 严格限读，源文件和允许检查的目标路径一并传入
python3 -IB "$SKILL_DIR/scripts/check_links.py" --repo "$repo" --paths README.md docs/setup.md
```

- `affected_llms.py` 还支持 `--git staged` 和 `--git since:<ref>`。显式路径用于定位候选，脚本会检查上级地图。在 Git 仓库内始终从工作树根传入仓内路径，不对子目录单独指定 --repo。结果不代表所有跨模块引用都已找到。
- `inspect_docs.py` 默认从现存的根 `llms.txt`、`AGENTS.md`、`README.md` 合并计算可达性。用 `--entry llms.txt` 单独评估知识地图，重复该项可指定多个起点。该参数不限制读取范围。`--list` 输出文档清单。
- `inspect_docs.py`、`check_links.py`、`validate_llms.py` 默认检查整个项目，可用 `--paths` 严格限定相对路径；不得使用 `..` 或路径模式。后者默认 `--coverage modules`，项目明确约定时可用 `--coverage root` 或 `--coverage all`。自定义栏目用重复的 `--section '项目入口' --section '部署'` 替代四个默认栏目。非 Git 项目也可直接使用。
- 默认跳过归档、私有目录、依赖、构建及缓存目录、Git 忽略项、嵌套仓库和符号链接。仅项目明确要求可用 `--include-agents` 纳入 `.agents`。用 `--exclude-name NAME` 增加排除项，用 `--include-archive` 纳入授权范围内的历史资料。Git 模式需要读取 Git 元数据与忽略规则；若范围不允许，直接使用已给内容核对。
- 检查 UTF-8 Markdown、MDX 和 `llms.txt` 中常用单行链接、图片和引用定义，按 ATX 标题估算锚点。只读本地文件，不访问外网。实际渲染器、动态路由、跨仓链接、引用标签使用关系、复杂 Markdown、HTML 和图中语义须另行核实。地图按问题走查到现行答案和验证方法后才能确认可用。
- 查看 `errors`、`unchecked`、`external_skipped` 和 `limited`。退出码 0 只表示已执行的规则未发现错误，1 表示校验异常，2 表示输入或执行失败。未检查的目标、声明外模块和候选文档须在结论中明确区分。
