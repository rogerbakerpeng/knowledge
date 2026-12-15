# 常用提示词（DeepSeek / Codex 等无 hook 的 agent）

> 适用于 DeepSeek Harness、Codex 等会读取根目录 `AGENTS.md` 但没有 SessionStart hook 的 agent。Claude Code 已由 hook 自动执行，无需开场白。
> Windows PowerShell 下先执行 `[Console]::InputEncoding=[Console]::OutputEncoding=[Text.Encoding]::UTF8`，否则中文关键字可能乱码（也可改用类名/表名等英文关键字）。

## 1. 会话开场白（每次新会话第一句）

```
先读取项目根目录的 AGENTS.md，告诉我里面关于 gzindex 的规则有哪几条，然后执行 python tools/gzindex/gzindex.py card --pending 并把结果告诉我。
```

能复述出 trace / q / check / card --pending 等规则，说明 AGENTS.md 已被读取。

## 2. 排查问题（带上报错原文 / 菜单 / URL / 类名 / 表名）

```
排查：<现象，最好带报错原文>，帮我定位原因。
```

示例：

```
排查：投标人在移动端提示"尚有未完成的中标候选人公示"，但 PC 端正常，帮我定位原因。
```

## 3. 修改已有需求

```
需求：<要改什么>，先定位相关代码和功能卡再给方案。
```

示例：

```
需求：转场一次最多选 5 个活动，改成可以配置到 10 个，先定位相关代码和功能卡再给方案。
```

## 4. agent 没按流程走时（加在问题前）

```
按 AGENTS.md 的 gzindex 流程：先读 _docs/features 对应功能卡，再用 gzindex.py trace/q 定位，check 确认文件未变更后再细读，禁止全量扫描源码。问题是：<问题>
```

## 5. 改完代码收尾

```
改完了，按 AGENTS.md 收尾：执行 gzindex.py build，然后 card --pending，把提示给我看，我确认后再 --sync，并在对应功能卡的"变更记录"里追加一行。
```

## 6. 处理"新模块未建卡"提示

建卡：

```
为 <模块/包> 新建业务域"<域名>"：执行 gzindex.py card --add <域名> <模块片段> [包名…]，再用 gzevidence.py <域名> 取证，读代码补"业务规则"（每条注明 类:行），并在 _docs/features/README.md 卡片列表加一行。
```

不建卡（留在"通用"兜底卡）：

```
执行 gzindex.py card --ignore <模块/包>，不单独建卡。
```

> 注意：`--sync` / `--add` / `--ignore` 都应在你确认后才执行；agent 未询问就执行，说明没遵守 AGENTS.md，需要提醒。

## 7. 数据没保存 / 没落库

```
排查：<页面/菜单> 上 <谁，如中心受理岗> 把 <字段> 改成 <值> 后点 <按钮>，库里 <表.字段> 仍是 <旧值>。
页面 URL：<地址栏 URL，注意是否含 _detail>
按 AGENTS.md：先查 _docs/framework-notes.md 第 4 节，再沿保存链路查（URL 是否 _detail → 提交方法 → 是否调用 SaveForm/update → 子类是否保存扩展表），参数绑定最后查；框架 jar 查 10 分钟没进展先停下告诉我。
```

## 8. agent 在框架 jar 里绕太久时

```
停一下：先列出已确证和未确证的点。按 AGENTS.md，框架行为先查 _docs/framework-notes.md；回到入口方法链（页面 URL → 提交方法 → 保存方法）重新排查。
```
