# 技能索引

| 技能 | 用途 | 入口 |
|---|---|---|
| yuan | 研究驱动的脑爆、需求梳理、竞品和开源调研 | [技能定义](yuan/SKILL.md) · [使用说明](yuan/README.md) |
| yuanskill-pro | 研究驱动的提示词与技能设计、优化和验证 | [技能定义](yuanskill-pro/SKILL.md) · [使用说明](yuanskill-pro/安装与使用说明.md) |
| tender-template-structuring | 招标文件范本结构化切分：代理端招标菜单与标记埋点、投标菜单节点与html、扫描件清单；支持已批注/原始/换版三种场景 | [技能定义](tender-template-structuring/SKILL.md) · [使用说明](tender-template-structuring/使用说明.md) |
| m8-mobile-cross-platform | M8.3(Vue2+Vuex)/M8.4(Vue3+Pinia+TS) 移动跨端页面开发、迁移与审查；第一步必须识别版本 | [技能定义](m8-mobile-cross-platform/SKILL.md) |
| epoint-mobile-dev | 新点 EMP8 移动端/电子交易 App 需求开发助手：判断需求类型（H5/EJS/原生/菜单配置/MQTT/CA）并分步实现 | [技能定义](epoint-mobile-dev/SKILL.md) · [使用说明](epoint-mobile-dev/README.md) |
| gemini-frontend-design | Google Gemini 官方前端界面设计与实现规范：视觉方向、首屏构图、字体配色纪律、反 AI 模板化避坑清单与交付前视觉审查 | [技能定义](gemini-frontend-design/SKILL.md) · [使用说明](gemini-frontend-design/README.md) |
| epindex（原名 gzindex） | 新点 F9 项目源码快速定位索引（纯 Python 工具包）：菜单→页面→Action→Service→表的调用链 `trace`、报错文案 `q`、业务功能卡；附 Claude Code hook、`ep-locate` skill、AGENTS.md 规则模板与移植步骤 | [用途与原理（HTML）](epindex/epindex工具说明.html) · [条目说明](epindex/index.md) · [命令说明](epindex/tools/epindex/README.md) · [移植步骤](epindex/tools/epindex/PORTING.md) |

2026-12-15 新增 epindex（来源：`D:\git\dzjy-guangzhou\tools\gzindex` 与 `tools\cfr`，入库时由 gzindex 改为通用名 epindex）。这是一个工具包，不是直接放进技能目录的 skill：按 [移植步骤](epindex/tools/epindex/PORTING.md) 把 `tools/epindex/` 拷到目标项目，其中的 `ep-locate` skill 从 `templates/SKILL.md` 生成。

2026-11-23 新增 tender-template-structuring（来源：微信文件，原始包在该技能目录 原始材料/ 下备查；尚未安装到本机 Codex，需要时按下方步骤复制）。

2026-11-24 新增 m8-mobile-cross-platform、epoint-mobile-dev（来源：D:\git\dfx待分析）。注意 epoint-mobile-dev 内的 `<DFX>`/`<M8DOC>` 资源占位符：资料已入库本仓库，`<DFX>` 对应 [移动开发/](../移动开发/index.md)，`<M8DOC>` 对应 [技术笔记/010-M8移动框架离线文档](../技术笔记/010-M8移动框架离线文档/index.md)，`<APKSRC>`（cs0822 反编译源码）仍在虚拟机 ~/workspace/cs0822-src。两个技能均未安装到本机 Codex。

2026-11-30 新增 gemini-frontend-design（来源：https://github.com/google-gemini/demolab/tree/main/skills/gemini-frontend-design ，Apache-2.0，v1.0.0；已全局安装到本机 `~/.agents/skills/` 与 `~/.gemini/config/skills/`，附中文要点沉淀与多端安装说明）。

## 安装到本机Codex

将各技能的完整文件夹复制到 `$CODEX_HOME/skills/`；未设置CODEX_HOME时，Windows默认目录为 `C:\Users\<用户名>\.codex\skills\`。保留SKILL.md、references和assets目录结构，文件夹名与技能name字段一致。目标目录已有同名技能时先比较版本，避免直接覆盖。

本次已于2026-10-30将yuan和yuanskill-pro安装到本机Codex技能目录，并逐文件校验与仓库内容一致。技能可在下一轮对话使用；可点名 `$yuan` 或 `$yuanskill-pro`。各技能自带文档中的Claude Code安装方法适用于Claude Code，本页说明适用于Codex。

返回[知识库总索引](../index.md)。
