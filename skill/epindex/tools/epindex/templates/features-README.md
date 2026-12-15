# 业务功能卡索引

> 每张卡 = **自动部分**（`<!-- AUTO -->` 之间：菜单入口、页面→Action→cmd、类清单、表与工作流、接口与定时任务、跨域影响面、提示文案线索，由 `python tools/epindex/epindex.py card [域名]` 从索引生成）+ **人工部分**（业务规则：读代码核实并注明 `类:行`；疑点；变更记录）。
> 范围定义在 `domains.json`（模块 + 包名）；`fallback: true` 的"通用（框架与公共组件）"兜底收纳不属于其他域的代码。

## 使用方式

- **排查问题 / 改已有需求**：先读对应卡 → `epindex.py check <卡中文件>` 确认未变更 → 再按行号细读代码。
- **改完代码**：在卡片"变更记录"追加一行；规则变化同步改"业务规则"；`epindex.py build && epindex.py card --sync <域名>`。
- **代码变更提示**：会话开始时 hook 输出"卡片过期/新模块"提示（`card --pending`），由人决定 `card --sync` / `card --add` / `card --ignore`。
- **新增业务域**：`epindex.py card --add <域名> <模块片段> [包…]` → `python tools/epindex/epevidence.py <域名>` 取证 → 读核心方法写"业务规则"。`card --cover 10` 查看还有哪些代码只在通用卡里。

## 卡片列表

| 域 | Java 类 | 页面 | 已核实规则 | 疑点 |
|---|---|---|---|---|

## 跨域共性问题（建议统一处理）
