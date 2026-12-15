# 把 epindex 用到新项目（按需步骤）

> Windows 上可直接照着 `PORTING-windows.txt` 复制命令执行。
> 只需拷贝**一个目录**：`tools/epindex/`（含脚本、README、本文件和 `templates/`）。其余文件都从 `templates/` 生成。
> 依赖：Python 3.7+，纯标准库，无需 pip 安装。只装了 Python Launcher（没有 `python` 命令）的 Windows 机器，把文中的 `python` 换成 `py -3`。
> 来源：知识库 `skill/epindex/`（其下 `tools/epindex`、`tools/cfr` 与目标项目目录结构一致），或任一已落地 epindex 的项目。
> 适用：新点 F9/miniUI 约定的 Java 项目（`@RestController("bean")`、`epoint.initPage`、`xxxaction.action?cmd=`、`@Entity(table=)`、`@TaskConfig`）。其他框架需要改 `epindex.py` 中 `parse_page` / `parse_java` 的正则。

按需求从上往下做，做到哪一级就停在哪一级：

| 级别 | 得到什么 | 步骤 |
|---|---|---|
| ① 只要索引 | `trace`/`q`/`check` 快速定位 | 第 1、2 步 |
| ② + 功能卡 | 业务域卡片、规则核实、变更记录 | + 第 3 步 |
| ③ + Claude Code 自动 | 会话开始自动更新索引 + 卡片过期提示 | + 第 4 步 |
| ④ + DeepSeek / Codex | 其他 agent 按同一套规则工作 | + 第 5 步 |

---

## 第 1 步：拷贝工具

```
新项目根/
└─ tools/epindex/        ← 整个目录拷过来（不要拷 __pycache__）
```

PowerShell：

```powershell
Copy-Item -Recurse D:\git\knowledge\rogerbakerpeng-knowledge\skill\epindex\tools\epindex D:\git\<新项目>\tools\epindex
Remove-Item -Recurse -Force D:\git\<新项目>\tools\epindex\__pycache__ -ErrorAction SilentlyContinue
```

## 第 2 步：改配置并建索引（级别 ①）

编辑 `tools/epindex/epindex.json`：

```json
{
  "root": "../..",
  "roots": ["<子目录1>", "<子目录2>"],
  "out": "_docs/index",
  "menu_csv": [],
  "module_strip": ["<模块名公共前缀，如 xx-xx-ztb->"],
  "pkg_skip": ["<包路径中无业务含义的目录名，如项目简称>"]
}
```

- `roots`：要索引的源码子目录（相对项目根）。
- `menu_csv`：菜单导出 CSV（列：modulecode,modulename,ModuleUrl,…，自动识别 UTF-8/GBK）；没有就留空 `[]`，只是卡片里缺"菜单入口"。
- `module_strip` / `pkg_skip`：只影响卡片里路径的显示和新模块分组，可先留空 `[]`。

```powershell
[Console]::InputEncoding=[Console]::OutputEncoding=[Text.Encoding]::UTF8
python tools\epindex\epindex.py build
python tools\epindex\epindex.py trace <某个 action bean 或类名>    # 验证
```

建议把 `_docs/index/` 加入版本控制的忽略列表（体积较大，随时可重建）。

## 第 3 步：启用功能卡（级别 ②）

```powershell
python tools\epindex\epindex.py card --init                       # 生成 _docs/features/domains.json 和 README.md
python tools\epindex\epindex.py card --cover 10                   # 看有哪些模块/包，决定怎么分业务域
python tools\epindex\epindex.py card --add <域名> <模块片段> [包名…] # 逐个添加业务域并生成卡片
```

- 添加完后删掉 `domains.json` 中的"示例业务域"，执行 `card` 刷新一次。
- 每个域：`python tools\epindex\epevidence.py <域名>` 取证（提示语+触发条件、配置项、外部调用），读核心代码，在卡片"业务规则"里写规则并注明 `类.java:行`，再到 `_docs/features/README.md` 卡片列表加一行。
- 这一步工作量最大，适合交给 agent 做（见文末"提示词 A"）。

## 第 4 步：Claude Code 自动执行（级别 ③）

1. 复制 `templates/settings.json` → `.claude/settings.json`（已有就把其中 `SessionStart` 段合并进去）。
   效果：每次会话开始执行 `build --auto`（Windows 上增量建索引约 2 秒）+ `card --pending`（只提示卡片过期/新模块，不修改）。
2. 复制 `templates/SKILL.md` → `.claude/skills/ep-locate/SKILL.md`，把 description 中的 `<项目名>` 改成实际项目名。
3. 复制 `templates/CLAUDE.md` → 项目根 `CLAUDE.md`（已有就把内容合并进去）；它通过 `@AGENTS.md` 引入第 5 步的规则。

> 注：auto 模式下 agent 可能无权写 `.claude/settings.json`，这一项由人手动复制。

4.（可选）Antigravity 等支持 SessionStart hook 协议的 IDE：复制 `templates/antigravity/epindex_session_start.py` → `.agents/hooks/`。它执行 `build --auto`，并把结果以 `systemMessage` 注入新会话，效果与上面的 Claude Code hook 相同；Python 解释器取运行 hook 的那个。

## 第 5 步：DeepSeek / Codex 等（级别 ④）

1. 把 `templates/AGENTS-epindex.md` 的内容追加到项目根 `AGENTS.md`（没有就新建）。
2. 复制 `templates/agent-prompts.md` → `_docs/agent-prompts.md`（开场白、排查、改需求、收尾、建卡、数据没保存的提示词）。
2a. 复制 `templates/framework-notes.md` → `_docs/framework-notes.md`（框架基类行为速查，AGENTS.md 规则引用它；排查中确证的框架行为追加到这里，避免下次再反编译 jar。`trace`/`q` 会自动引用其中的条目号）。
2b.（可选）把来源项目的 `tools/cfr/`（`cfr.jar` + `decompile.ps1`）拷到新项目同一路径：只反编译单个类，有同版本 `-sources.jar` 时直接取源码，默认在本地 Maven 库的 `com\epoint` 下找 jar。使用者需先设置用户环境变量 `EP_M2_REPO`（本地 Maven 库路径，见脚本头部注释），JDK 取 PATH 或 `JAVA_HOME`。拷贝后可把 AGENTS.md 片段里的"用反编译器"改成 `powershell -ExecutionPolicy Bypass -File tools\cfr\decompile.ps1 <类全名>`。
3. 这些 agent 没有 hook：每次新会话先发 `_docs/agent-prompts.md` 里的"会话开场白"。

---

## 常用命令速查

| 命令 | 作用 |
|---|---|
| `build` / `build --full` | 增量 / 全量建索引 |
| `trace <菜单\|URL\|bean\|类\|表>` | 调用链 + 文件:行号 |
| `q <关键字>` | 全文索引查询（报错文案、配置、接口） |
| `check <文件…>` | 文件自建索引后是否变更 |
| `card --init` | 初始化功能卡 |
| `card --add <域名> <模块片段> [包…]` | 新增业务域 |
| `card [域名…]` / `card --sync [域名…]` | 生成 / 只刷新过期的卡片自动部分 |
| `card --pending` | 只检查：卡片是否过期、有无未建卡新模块 |
| `card --ignore <模块/包…>` | 新模块不建卡，归"通用" |
| `card --cover [N]` / `card --list` | 未归属代码统计 / 各域文件数 |
| `epevidence.py <域名>` | 取证，辅助写业务规则 |

---

## 交给 agent 的提示词

**提示词 A：在新项目中整体落地（拷贝完第 1 步后发给 agent）**

```
我已把 tools/epindex/ 拷到本项目。请按 tools/epindex/PORTING.md 落地到级别 <①/②/③/④>：
1. 先看项目根目录结构，告诉我你打算放进 epindex.json 的 roots、module_strip、pkg_skip，我确认后再改；
2. 执行 build，用 trace 抽查 2 个页面能否关联到 Action，报告索引的文件数；
3.（级别②起）执行 card --init 和 card --cover 10，按模块/包给出业务域划分建议（域名 + 模块片段 + 包名），我确认后用 card --add 逐个建卡，删掉示例域；
4. 逐个域用 epevidence.py 取证并读核心代码，在卡片"业务规则"里写已核实的规则（每条注明 类.java:行），可疑处写进"疑点"，不要凭推测写规则；完成后更新 _docs/features/README.md 卡片列表；
5.（级别③④）按第 4、5 步生成 CLAUDE.md、AGENTS.md 片段、skill 和 _docs/agent-prompts.md；.claude/settings.json 的 hook 告诉我内容，由我手动添加。
全程禁止全量扫描源码，grep 只在具体模块目录内进行，排除 target/ 和 node_modules/。
```

**提示词 B：只建索引（级别 ①）**

```
我已把 tools/epindex/ 拷到本项目。请只做 PORTING.md 的第 1、2 步：确认 roots 后改 epindex.json，执行 build，用 trace 抽查结果，告诉我以后怎么用 trace/q/check 定位问题。不要创建功能卡。
```

**提示词 C：之后补建某个业务域的卡片**

```
为 <模块/包> 新建业务域"<域名>"：执行 epindex.py card --add <域名> <模块片段> [包名…]，再用 epevidence.py <域名> 取证，读代码补"业务规则"（每条注明 类:行），并在 _docs/features/README.md 卡片列表加一行。
```

日常使用的提示词（开场白、排查、改需求、收尾）见 `templates/agent-prompts.md`。
