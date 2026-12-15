## 快速定位索引（gzindex）

- 排查问题或修改已有功能时，先执行 `python tools/gzindex/gzindex.py trace <菜单名|URL|bean|类名|表名>` 或 `q <报错文案>`，基于 `_docs/index/` 索引定位文件，再细读；流程详见 `.claude/skills/gz-locate/SKILL.md`。**不要全量扫描源码。**
- 细读前用 `gzindex.py check <文件>` 校验是否已变更；改完代码执行 `gzindex.py build`，并在 `_docs/features/<业务域>.md` 追加变更记录。
- 业务功能卡在 `_docs/features/`（索引 `_docs/features/README.md`，不属于具体业务的代码归"通用（框架与公共组件）"；规则已对照源码核实并注明 `类:行`）：排查问题或修改已有需求时，先读对应功能卡，再定位代码。
- 开始任务前执行 `python tools/gzindex/gzindex.py card --pending`（Claude Code 由 SessionStart hook 自动执行）：若提示卡片过期或有未建卡的新模块，**告知用户并询问**是否执行 `card --sync` / `card --add` / `card --ignore`，用户未同意不要执行。
- **框架行为**（产品 jar 中的基类、DTO 绑定、前端框架等 `[项目外/框架类]`）：先查 `_docs/framework-notes.md`；仍需看 jar 时用反编译器只看目标方法，不逐字节码阅读、不解密混淆字符串，**10 分钟无进展先向用户汇报**；确证的结论追加到该文档。
- **"页面传了值但没落库"**：先沿保存链路查——页面 URL 是否含 `_detail`（明细页提交不调 `SaveForm`）→ 提交方法 → 是否调用 `SaveForm()`/update → 子类是否保存对应扩展表；参数绑定最后才查。动手前先向用户确认：谁在哪个页面改的值、改前库里的值。
- 常用提示词模板见 `_docs/agent-prompts.md`。
- `trace`/`q` 在 Windows 上会自动增量更新索引（约 2 秒，5 分钟内不重复）；在 Linux 虚拟机共享目录上不会自动更新，以 `check` 结果为准。
