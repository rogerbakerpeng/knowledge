# 运行期控制台日志落盘与 Agent 读取

适用：应用由 IDEA 运行配置（Maven tomcat7:run，含 Run with JRebel）启动，log4j2 根日志只输出到 Console、不落盘，Agent 看不到 IDEA 控制台，接口报错时只能看到前端 `state=error` 或 undefined。

来源：guangzhou-ztk 主体库 2026-11-12 实测（运行配置 tspbidderztk-local-jrebel，8081）。路径仅作示例，换工程按实际 WAR 模块替换。

## 1. 开启 IDEA「Save console output to file」

两种方式任选：

- **界面**：Run → Edit Configurations → 选中应用的运行配置 → Modify options → Logs（或 Logs 页签）→ 勾选 **Save console output to file**，路径填 `<WAR模块>/target/idea-console.log`。
- **直接改运行配置 XML**（`.idea/runConfigurations/<名称>.xml` 或 `.idea/workspace.xml` 中对应 `<configuration>`），在 `</MavenSettings>` 与 `<method v="2" />` 之间加：

```xml
<output_file path="$PROJECT_DIR$/<WAR模块>/target/idea-console.log" is_save="true" />
```

要点：

- 只对**之后启动**的实例生效，改完需由用户在 IDEA 重启应用；Agent 不为看日志另起实例（内存与端口冲突）。
- IDEA 每次启动**重写**该文件，只含本次启动以来的日志；需要留存某次失败日志时先复制到 `docs/tmp` 等不被 clean 的位置。
- 放在 `target/` 下会被 `mvn clean` 删除，不影响下次启动重新生成；若工程常跑 clean 且要保留历史，改成 target 外路径并加入 `.gitignore`。
- 文件编码为 IDEA/系统默认编码（中文 Windows 多为 **GBK**），即使 VM 参数有 `-Dfile.encoding=UTF-8`；读取乱码时切换编码。
- `prepare-idea` 辅助命令新生成的运行配置已自带该 `output_file`；已有运行配置需手工补。

## 2. Agent 读取

用技能自带 [scripts/read-app-log.ps1](../scripts/read-app-log.ps1)（共享读打开，IDEA 正在写也能读，不加锁、不起进程）。建议复制到工程 `docs/script/tool/` 并把默认路径写死为本工程日志。

```powershell
# 最近 200 行（不传 -Path 时自动找当前目录下 */target/idea-console.log）
.\read-app-log.ps1
# 最近 10 分钟的异常块与堆栈
.\read-app-log.ps1 -Errors -Minutes 10
# 关键字 + 堆栈上下文
.\read-app-log.ps1 -Pattern 'NoSuchMethodError|Parameter index out of range' -Context 30
# 非 Epoint 默认 "#### yyyyMMdd HH:mm:ss" 行首格式时
.\read-app-log.ps1 -Minutes 5 -TimeRegex '^(\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2})' -TimeFormat 'yyyy-MM-dd HH:mm:ss'
```

## 3. 使用规则（建议同步写入工程 AGENTS.md）

- 接口失败但前端无明确提示时，**先读该日志取异常栈**，不要凭 `target/jrebel.log` 或前端现象推断原因。`jrebel.log` 只记录类重载，不含业务异常。
- 改 Java 热替换后复现一次请求，再用 `-Minutes 2 -Errors` 看本次异常，避免把启动期旧异常当成本次结果。
- 启动阶段也可用它代替问用户要日志：判读阶段与成功标志见[启动日志判读](startup-log-guide.md)；组件升级脚本（`mysql_Frame.sql`/`mysql_Check_Frame.sql`）是否执行、报什么错，都可 `-Pattern` 检索脚本目录名确认。
- `NoSuchMethodError`/`NoClassDefFoundError` 指向产品 jar 时，按[依赖修复](dependency-repair.md)处理同版本陈旧缓存。
- 对外汇报只摘关键片段，不贴密码、token、license 内容。

## 4. 工程 AGENTS.md 推荐片段

```markdown
## 服务端运行日志（Agent 自取，不用找人要）
- 本机应用由 IDEA 运行配置 `<名称>` 启动，已开启「Save console output to file」→ `<WAR模块>/target/idea-console.log`（每次启动重写）
- 读取：`.\docs\script\tool\read_app_log.ps1`（最近 200 行）；`-Errors -Minutes 10`；`-Pattern '<正则>' -Context 30`
- 接口失败无提示时先读该日志取异常栈；禁止为看日志另起应用实例
```
