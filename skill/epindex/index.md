# epindex：新点 F9 项目源码快速定位索引（可复用工具包）

> **原名 gzindex**。最早写在广州电子交易项目里，名字里的 `gz` 指广州；工具本身适用于所有新点 F9 项目，入库时改成了通用名 `epindex`（Epoint Index）。
>
> **图文版用途与原理说明：[epindex工具说明.html](epindex工具说明.html)**（单个文件，不依赖外部资源，下载后双击即可离线打开）。

| 项 | 内容 |
|---|---|
| 来源 | `D:\git\dzjy-guangzhou\tools\gzindex` 与 `tools\cfr`（广州电子交易项目，2026-11 编写；按该仓库 2026-12-15 的已提交版本入库） |
| 依赖 | Python 3.7+，纯标准库，不用 pip 安装；Windows / Linux 通用 |
| 适用 | 新点 F9 / miniUI 约定的 Java 项目：`@RestController("bean")`、`epoint.initPage`、`xxxaction.action?cmd=`、`@Entity(table=)`、`@TaskConfig`；其他框架要改 `epindex.py` 里 `parse_page` / `parse_java` 的正则 |
| 入库日期 | 2026-12-15 |

## 它是什么

一个给 AI 助手（Claude Code / Codex / DeepSeek 等）和开发者用的**源码定位索引**。排查问题或在已有需求上修改时，不用全量扫描源码，先查索引拿到 3～5 个文件再细读：

```
菜单 → 页面URL → html/js → action bean + cmd → Action类 → Service/API/Repository → Entity/表
```

- `build`：增量建索引（按 size + mtime → sha1 判断变化），输出到 `_docs/index/*.tsv`（菜单、页面、Action、类、依赖、实体、表、工作流、REST 端点、中文提示文案、配置项）。
- `trace <菜单|URL|bean|类|表>`：输出整条调用链和 `文件:行号`，对类还会列出下游依赖和被谁使用（影响面）。
- `q <关键字>`：全文索引查询，适合只有报错截图、配置项或接口路径的情况。
- `check <文件…>`：确认定位到的文件在建索引之后有没有被改过。
- `card …`：按业务域生成“功能卡”（`_docs/features/<域>.md`，自动部分由脚本覆盖，业务规则人工核实后注明 `类:行`），代码变化时只做提示、不自动修改。
- 配套：Claude Code SessionStart hook、`ep-locate` skill、AGENTS.md 规则片段、常用提示词、框架基类速查 `framework-notes.md`、CFR 单类反编译脚本。

## 目录

| 路径 | 说明 |
|---|---|
| `epindex工具说明.html` | 图文版用途与原理说明 |
| `tools/epindex/` | **整个目录拷到目标项目的 `tools/epindex/`**：`epindex.py`（索引/查询）、`epcard.py`（功能卡）、`epevidence.py`（取证）、`epindex.json`（项目配置）、`README.md`（命令说明）、`PORTING.md` / `PORTING-windows.txt`（移植步骤）、`templates/`（各级别需要的配置模板） |
| `tools/cfr/` | 可选：`cfr.jar`（CFR 反编译器，MIT 许可）+ `decompile.ps1`（只反编译单个框架类，本地 Maven 库路径取环境变量 `EP_M2_REPO`） |

`skill/epindex/` 下的目录结构和目标项目一致，所以 `PORTING-windows.txt` 里把 `$src` 设为本目录后，后面的拷贝命令可以直接用。

## 怎么用到新项目（最短路径）

```powershell
$src = "D:\git\knowledge\rogerbakerpeng-knowledge\skill\epindex"
$dst = "D:\git\<新项目>"
[Console]::InputEncoding=[Console]::OutputEncoding=[Text.Encoding]::UTF8
Copy-Item -Recurse -Force "$src\tools\epindex" "$dst\tools\epindex"
cd $dst
notepad tools\epindex\epindex.json     # 改 roots 为要索引的源码子目录；默认 ["."] 表示整个项目
py -3 tools\epindex\epindex.py build   # 有 python 命令的机器用 python 也可以
py -3 tools\epindex\epindex.py trace <某个 action bean 或类名>
```

功能卡、Claude Code hook、Codex / DeepSeek 规则这几级按 `tools/epindex/PORTING.md` 往下做；文末有可以直接交给 agent 的落地提示词。

## 相对来源项目（gzindex）做了哪些整理

1. **改名**：`gzindex` → `epindex`。脚本改为 `epindex.py` / `epcard.py` / `epevidence.py`，配置文件改为 `epindex.json`，skill 改为 `ep-locate`，环境变量改为 `EPINDEX_NO_AUTO` / `EPINDEX_NO_CARD_HINT` / `EP_M2_REPO`，hook 提示前缀改为 `[epindex-hook]`。
2. `epindex.json` 改为通用默认值：`roots: ["."]`，菜单 CSV、模块前缀等清空（原来是广州项目的三个子目录和菜单文件）；README 和反编译脚本里的广州项目示例换成了通用写法。
3. `templates/settings.json`（Claude Code hook）改为依次尝试 `python` → `python3` → `py -3`，都找不到时提示而不报错。原模板只试 `python` / `python3`，在只装了 Python Launcher 的 Windows 机器上 hook 不会执行。
4. 新增 `templates/antigravity/epindex_session_start.py`（来源项目 `.agents/hooks/` 里的 Antigravity SessionStart hook）；`PORTING` 两份文档加了对应的可选步骤。
5. `PORTING.md` / `PORTING-windows.txt` 的来源路径改为本知识库目录，并说明没有 `python` 命令时用 `py -3`。
6. 来源项目里的 DSH 插件 `.dsh-bundles/gzindex-hook` 和具体业务内容（`_docs/features/` 下的 59 张功能卡、`framework-notes.md` 的已核实条目）**没有收录**：前者依赖特定宿主，后者属于广州项目本身。

**已经在用 gzindex 的项目**（如 `dzjy-guangzhou`）可以继续用原版，两者的索引格式和命令完全相同。要换成 epindex，除了替换 `tools/` 目录，还要同步改 `.claude/settings.json` 里的 hook 命令、`.claude/skills/gz-locate`、`CLAUDE.md` / `AGENTS.md` 里的脚本路径和环境变量名。

## 验证记录

2026-12-15 改名后，把 `GuangZhouCodeNewRefactInternal/app-project` 复制到临时目录，用本目录的脚本在 `py -3` 下实测（没有在原项目写任何文件）：

- `build` 成功：268 个类、108 个 Action、222 个 REST 端点。
- `trace AppJsgcSiteService` 能列出它被 `AppJsgcController` 注入使用；`q 场地占用` 能定位到 `AppJsgcSiteService.java` 第 53 / 74 / 98 行的三条日志文案；`check` 正常。
- 功能卡 `card --init`、`--cover`、`--add`、`--pending` 和取证脚本 `epevidence.py` 均正常。

## 已知限制

- 正则解析，不做类型推断：同名类会并列列出；产品 jar 里的类显示为 `[项目外/框架类]`。
- SQL 表名只识别 Java 字符串常量里 `from/join/update/into` 后面的标识符，拼接出来的表名识别不到。
- 索引是快照：定位到文件后用 `check` 校验；`trace` / `q` 在 Windows 上会自动增量更新（5 分钟内不重复，`EPINDEX_NO_AUTO=1` 关闭）。
- PowerShell 下不要加 `| Out-Host` 等管道，会导致中文乱码；中文参数异常时先执行上面的编码设置。

返回[技能索引](../index.md)。
