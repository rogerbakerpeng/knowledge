---
name: gz-locate
description: <项目名>问题排查与已有需求修改的快速定位。用户报问题（页面报错、按钮无反应、数据不对、推送失败、定时任务、工作流卡住、只给报错截图/日志/菜单名/表名）或要在已有功能上改需求时，先用 gzindex 索引定位到少量文件再细读，禁止全量扫描源码。
---

# 快速定位流程（gzindex）

脚本：`tools/gzindex/gzindex.py`（说明见 `tools/gzindex/README.md`），索引目录 `_docs/index/`。

## 1. 提取入口关键字
从用户描述中挑最具体的一个：菜单名/菜单编码 > 页面 URL > `xxxaction`/cmd > 堆栈里的类名 > 表名 > 报错中文文案 > 接口路径/配置项。

## 1.5 先读业务功能卡
`_docs/features/README.md` 列出各业务域（含兜底的"通用（框架与公共组件）"）。能判断业务域时，先读 `_docs/features/<域>.md`：其中有入口菜单、页面→Action→cmd、表与工作流、跨域影响面，以及已核实的业务规则（带 `类:行`）和已知疑点。注意卡片中"新旧实现并存"的提示，避免改错文件。 

## 2. 查索引（按顺序，命中即停）
```bash
python tools/gzindex/gzindex.py trace <关键字>      # 菜单/URL/bean/类/表 → 整条调用链 + 文件:行号
python tools/gzindex/gzindex.py q <关键字>          # trace 未命中时全文索引（报错文案、配置、接口路径）
```
`trace`/`q` 在 Windows 上查询前会自动增量更新索引（5 分钟内不重复），不用先 build。
也可直接 grep `_docs/index/*.tsv`（列说明见 README）。常用：
- 页面按钮 → `page.tsv` 的 cmds，再在 Action 中找同名方法
- 改一个 Service/工具类的影响面 → `trace <类名>` 看 "<- 被使用"
- 一张表谁在写 → `trace <表名>`（entity / sql / ddl / 工作流 / 菜单）
- 多套实现（不同业务线/版本）→ `impl.tsv` 查同一父类的多个实现，确认改哪几处

## 3. 校验并细读
```bash
python tools/gzindex/gzindex.py check <命中文件...>
```
- "未变更"：信任索引，只读命中文件的相关方法（按行号 Read offset/limit）。
- "已变更/未索引"：以源码为准细读该文件；结束前执行 `build` 刷新。
- 索引没有的类标 `[项目外/框架类]`：**先查 `_docs/framework-notes.md`**（已确证的框架基类行为；`trace`/`q` 输出里的 `→ 先查 _docs/framework-notes.md：1.x` 就是该文档的条目号），再查产品知识库或 jar；看 jar 时用反编译器只看目标方法，10 分钟无进展先向用户汇报，确证结论追加到 framework-notes。不在本仓库全量搜。
- "传了值没落库"类问题：先沿保存链路（入口 URL → 提交方法 → 是否保存/update）查，参数绑定最后查。

## 4. 兜底
索引全无命中时，只在 trace/q 给出的**模块目录**内 grep，排除 `target/`、`node_modules/`；仍无结果再询问用户补充菜单名或报错截图，不做全仓扫描。

## 5. 收尾（改了代码时必须做）
1. `python tools/gzindex/gzindex.py build` 增量刷新索引；
2. `python tools/gzindex/gzindex.py card --sync <域名>` 刷新卡片自动部分（会话开始时 hook 若提示"卡片过期/新模块"，先询问用户再执行 `--sync`/`--add`/`--ignore`）；规则有变化时同步改"业务规则"
3. 在 `_docs/features/<业务域>.md` 的"变更记录"里追加：日期、需求/问题、改动文件、关键规则（不确定是否已有卡：`gzindex.py card --cover` 看文件是否未归属；没有该业务域：`gzindex.py card --add <域名> <模块片段> [包…]` 新建 → `python tools/gzindex/gzevidence.py <域名>` 取证后写规则）。
