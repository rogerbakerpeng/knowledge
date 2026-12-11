# AGENTS.md 推荐片段

把下面三节放进工程 AGENTS.md（入库），尖括号部分按工程替换。本机绝对路径、账号密码写 AGENTS.local.md（加入 `.gitignore`，不入库）。

```markdown
## 应用启动（由用户在 IDEA 中完成）

- 应用由用户在 IDEA 用运行配置「<运行配置名>」点 Run with JRebel 启动，端口 <端口>，地址 http://localhost:<端口>/<上下文>。
- Agent 不启动、不停止应用，不另起实例；需要重启时告诉用户在 IDEA 中重启。
- 环境检查：`pwsh -NoProfile -File <技能目录>\scripts\check-idea-agent-env.ps1 -Project .`

## 服务端运行日志（Agent 自取）

- IDEA 控制台已落盘到 `<WAR>/target/idea-console.log`（每次启动重写，`mvn clean` 会删除，GBK 编码）。
- 读取：`.\docs\script\tool\read_app_log.ps1`（默认最近 200 行）；只看错误：`-Errors -Minutes 10`；按关键字：`-Pattern '<正则>' -Context 30`。
- 接口报错、页面空白、脚本执行失败时先读日志，不要让用户截图控制台。

## 编译与热部署

- 本地 jar 模块：<模块1>、<模块2>……改 Java 后在该模块目录执行 `mvn -q -o compile`，JRebel 自动重载，无需重启。
- 确认重载：`<WAR>/target/jrebel.log` 出现 `Reloading class '<类名>'`。
- 前台资源（`META-INF/resources`）改完刷新页面即可（开发 profile 已源码直读）。
- 禁止 `mvn clean`；改 pom 依赖、启动配置、组件启动脚本等需要用户重启。
```

AGENTS.local.md 示例：

```markdown
## 本机环境
- JDK：<路径>；Maven：<路径>；settings：<路径>
- 本地账号：<账号>/<密码>（仅本地验证）
- 本文件禁止提交 Git。
```
