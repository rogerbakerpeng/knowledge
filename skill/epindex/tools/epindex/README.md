# epindex — 新点 F9 项目轻量定位索引

纯 Python 标准库（3.7+），Windows / Linux 通用，无需安装依赖。没有 `python` 命令的 Windows 机器，把下文的 `python` 换成 `py -3`。

> 原名 gzindex（最早在广州电子交易项目 `dzjy-guangzhou` 中编写）。已落地 gzindex 的项目可以继续使用原版；改用本版时，脚本、skill、环境变量都改成了 `ep` 前缀：`epindex.py` / `epcard.py` / `epevidence.py`、`ep-locate`、`EPINDEX_NO_AUTO` / `EPINDEX_NO_CARD_HINT` / `EP_M2_REPO`。

解决的问题：排查问题或在已有需求上修改时，**不再全量扫描源码**，先查索引拿到 3~5 个文件，再细读。

```
菜单 → 页面URL → html/js → action bean + cmd → Action类 → Service/API/Repository → Entity/表
```

## 命令

```bash
python tools/epindex/epindex.py build            # 增量更新（只解析变化文件，按 size+mtime→sha1 判断）
python tools/epindex/epindex.py build --full     # 全量重建（升级脚本解析规则后用）
python tools/epindex/epindex.py trace <菜单名>     # 链路追踪：菜单名/菜单编码/页面URL/页面标题/bean/类名/表名
python tools/epindex/epindex.py trace XxxService   # 类：下游依赖 + 被谁使用（影响面）
python tools/epindex/epindex.py q <报错中文文案>   # 全索引模糊搜索（报错文案、配置项、接口路径…）
python tools/epindex/epindex.py check a.java b.html   # 定位后校验文件是否在索引后被改过
```

可选参数：`--auto`（会话钩子用：仅 Windows 执行 build、只输出一行；VMware 共享目录上跳过）`--config 配置文件` `--roots 子目录1,子目录2`（只建部分模块）`--out 输出目录` `--depth N`（trace 依赖展开层数，默认 2）

### 框架基类说明（framework-notes）

`_docs/framework-notes.md` 是手工维护的框架基类行为速查（产品 jar 里的类，不进索引）。`trace` / `q` 会把它的条目号指给使用者：

- `trace` 类/bean：类的继承链走到项目外基类（如项目自定义的 `XxxWorkFlowPage → WorkFlowPage`）且文档中提到它时，输出 `继承 … [项目外/框架类] → 先查 _docs/framework-notes.md：1.1,1.2…`；本类被文档引作例子时输出 `framework-notes 提到本类 → …`。
- `q` 关键字：先列出 framework-notes 中的命中行 `L行号 [条目号] 片段`，再列索引结果。`trace` 未命中、改用全文搜索时同样生效。
- 条目号取自表格首列（`1.2`）、附录标题（`附1`）或小节号（`§3`）；文件位置可用配置项 `framework_notes` 修改，文件不存在时不输出。

### 业务功能卡

```bash
python tools/epindex/epindex.py card                 # 按 _docs/features/domains.json 生成全部功能卡的自动部分
python tools/epindex/epindex.py card 客房管理          # 只刷新一个域
python tools/epindex/epindex.py card --list          # 各域命中文件数（调整 domains.json 范围时用）
python tools/epindex/epindex.py card --cover 10      # 未归属任何业务域的模块/包（>=10 个文件），发现漏建的卡/新模块
python tools/epindex/epindex.py card --pending       # 只检查不修改：哪些卡片的代码变了、有无未建卡的新模块（hook 自动调用）
python tools/epindex/epindex.py card --sync [域名…]  # 人工触发：刷新过期卡片的自动部分（不写域名=全部过期域）
python tools/epindex/epindex.py card --add <域名> <模块片段> [包…]  # 人工触发：新建业务域并生成卡片骨架
python tools/epindex/epindex.py card --ignore <模块/包…>             # 新模块不建卡，归"通用"兜底域，不再提示
python tools/epindex/epevidence.py 客房管理            # 取证：规则提示语+触发 if 条件、配置项、短信/外部调用（写规则用）
```

卡片中 `<!-- AUTO:BEGIN -->…<!-- AUTO:END -->` 由脚本覆盖，其余人工维护。说明见 `_docs/features/README.md`。

## 输出（默认 `_docs/index/`，UTF-8 TSV，可直接 grep）

| 文件 | 列 | 用途 |
|---|---|---|
| menu.tsv | 菜单名, 编码, url, 主/子表, page_file | 菜单 → 页面文件 |
| page.tsv | url, title, beans, cmds, opens, module, file | 页面调用了哪个 action/cmd、弹出哪些子页面（已合并页面引用的本地 js） |
| action.tsv | bean, class, module, extends, methods, deps, file | `xxxaction.action` → Java 类 |
| class.tsv | name, fqcn, kind, role, extends, implements, module, file:行 | 全部 Java 类型 |
| impl.tsv | 父类/接口, 实现类, file | 接口 → 实现、行业(jsgc/jyzb/zfcg)覆盖类 |
| dep.tsv | class, uses, how(inject/getComponent/new/static/import), in_project, file, target | 依赖与影响面；target 为按 import/同包解析出的确切文件 |
| entity.tsv | table, id, class, module, file | 表 → 实体 |
| table.tsv | table, how(entity/sql/ddl-*), class, file:行 | 表被哪些类的 SQL 读写、哪些脚本建/改表 |
| workflow.tsv | taskcode, taskname, table, class, file | @TaskConfig 工作流 |
| endpoint.tsv | kind, path, method, class, file:行 | REST / Feign / @Scheduled |
| msg.tsv | text, src, file:行 | 中文提示/异常文案 → 代码位置（只有报错截图时用） |
| conf.tsv | key, module, file:行 | properties/yml 配置项 |
| manifest.tsv | file, size, mtime, sha1, module | 变更判断 |
| .cache.json.gz | — | 增量解析缓存，勿手改；不入库（.gitignore），新克隆后首次 build 自动全量生成 |

## 配置 `epindex.json`（与脚本同目录）

```json
{
  "root": "../..",                    // 项目根，相对本配置文件
  "roots": ["."],                      // 要索引的源码子目录，如 ["xxx-component", "xxx-web"]；"." 表示整个项目
  "out": "_docs/index",
  "menu_csv": []                       // 菜单导出 CSV，如 ["菜单地址.csv"]：modulecode,modulename,ModuleUrl,主表英文,主表中文,子表英文,子表中文；自动识别 UTF-8/GBK
}
```

其他可配：`module_strip`（卡片中模块名省略的前缀）、`pkg_skip`（新模块分组时跳过的无业务含义目录名）、`exclude_dirs`、`exclude_path_contains`、`exts`、`max_file_kb`、`framework_notes`（默认值见脚本 `DEFAULT_CFG`）。

## 复用到其他项目

见 **`PORTING.md`**：只需拷贝整个 `tools/epindex/` 目录，按需做到"只要索引 / + 功能卡 / + Claude Code hook / + DeepSeek·Codex"四个级别；所需的 CLAUDE.md、AGENTS.md 片段、skill、hook、domains.json、提示词模板都在 `templates/` 中，文末附交给 agent 的落地提示词。

## 已知限制

- 正则解析，不做类型推断：同名类会并列列出；产品 jar 中的类显示为 `[项目外/框架类]`（framework-notes 中有记录时附条目号）。
- SQL 表名只识别 Java 字符串常量内 `from/join/update/into` 后的标识符；拼接出来的表名识别不到。
- 只建立索引时刻的快照：定位到文件后用 `check` 校验，变更了就以源码为准并执行 `build`。
- 在 VMware 共享目录(hgfs)上目录遍历较慢（实测约 8 分钟）；Windows 本地盘实测 9059 文件增量 build 约 2 秒。
- PowerShell：不要 `| Out-Host` 等管道输出（会乱码），直接运行即可；中文关键字传参异常时先执行
  `[Console]::InputEncoding=[Console]::OutputEncoding=[Text.Encoding]::UTF8`。

## 自动更新（与 agent 无关）

`trace` / `q` 执行前自动增量 build：仅 Windows（hgfs 上太慢跳过）、索引 5 分钟内更新过则跳过、环境变量 `EPINDEX_NO_AUTO=1` 关闭。
因此 Claude Code / Codex / 其他 agent 只要按 `AGENTS.md` 调用脚本，拿到的就是最新索引，不依赖各家 hook 机制。

## 会话自动更新（Claude Code SessionStart 钩子，可选）

把 `templates/settings.json` 复制为 `.claude/settings.json`（已有就合并其中的 `SessionStart` 段）。命令会依次尝试 `python`、`python3`、`py -3`，都找不到时只输出提示、不报错。

## 功能卡变更提示（hook）

- SessionStart hook 执行 `build --auto` 后会自动调用 `card --pending`：**只输出提示，不改任何卡片**。提示内容包括：
  1. 哪些业务域的代码自上次生成卡片后有新增/修改/删除（列出文件名）→ 由人决定是否 `card --sync`；
  2. 只落在"通用"兜底域、文件数 ≥5 的新模块/包 → 由人决定 `card --add` 建卡，或 `card --ignore` 归通用。
- 判断依据是 `_docs/features/.card_state.json`：记录每个域"上次生成卡片时"各文件的 sha，以及已知的未归属模块/包。每次 `card`/`--sync`/`--add` 生成后自动更新；首次运行时以当前状态为基线。
- 提示末尾带一句给 AI 助手的说明："告知用户并询问是否执行，用户未同意前不执行"。
- 关闭提示：环境变量 `EPINDEX_NO_CARD_HINT=1`。
- Codex / DeepSeek 等没有 hook 的 agent：AGENTS.md 中要求开始任务前执行一次 `card --pending`；可直接复制的提示词见 `_docs/agent-prompts.md`。
