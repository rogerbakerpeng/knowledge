---
name: epoint-idea-agent-env
description: 为 Epoint 新点传统 Maven Web 工程（tomcat7:run + JRebel）配置并检查 IDEA 环境，让用户在 IDEA 点「Run with JRebel」启动后，Agent 可以在终端完成改代码、编译热加载、读控制台日志、跑浏览器测试和执行数据库脚本。适用于新项目搭建环境、换项目或换电脑后核对配置、Agent 看不到日志或改动不生效。不负责应用启动排错（缺类、授权、Redis 等交给 epoint-app-start）。
---

# Epoint 工程 IDEA + Agent 协作环境

最终状态：用户打开 IDEA，选运行配置，点 **Run with JRebel**，应用就起来。之后 Agent 不用碰 IDEA，也不另起实例：
- 改 Java → 终端 `mvn compile` 所属模块 → JRebel 在同一进程里重载；
- 改 JS/CSS/HTML → 刷新页面（源码挂载）或编译一次（target 映射）后生效；
- 接口报错 → 读 `<WAR>/target/idea-console.log` 拿异常栈；
- 确认热加载 → 读 `<WAR>/target/jrebel.log` 里的 `Reloading class`。

## 流程

1. **探测**：读工程 AGENTS.md / AGENTS.local.md；找出 WAR 模块、WAR 依赖的本地 jar 模块、JDK 8、Maven、settings.xml、localRepository、IDEA 安装目录和配置目录。不要照搬其他电脑或其他项目的路径（[本机样例](references/environment-sample.md)只作参考）。
2. **检查**：运行 [check-idea-agent-env.ps1](scripts/check-idea-agent-env.ps1)：
   ```powershell
   pwsh -NoProfile -File <技能目录>\scripts\check-idea-agent-env.ps1 -Project <工程根> [-War <WAR相对路径>]
   ```
   它会核对 IDEA SDK、Maven 导入、运行配置（控制台落盘、端口、编码、JRebel 日志、Maven/settings、默认 profile）、JRebel 插件/激活/agent 注入方式、rebel.xml 是否覆盖全部本地模块、日志文件、运行实例是否挂了 JRebel、AGENTS.md 约定。退出码 1 表示有 FAIL。`-Json` 输出给 Agent 解析。
3. **修复**：
   - 运行配置不存在：先编译依赖模块，再用 epoint-app-start 的 `prepare-idea` 生成（会自带控制台落盘与 JRebel 日志参数），见该技能的 references/helpers.md。
   - 运行配置缺项：`-Fix` 自动补控制台落盘、`-Dfile.encoding=UTF-8`、`-Drebel.log.file`、默认业务 profile。只改 `.idea/runConfigurations` 下的那个文件，改前备份到 `%TEMP%\idea-agent-env-backup`。配置只存在 workspace.xml 时，`-Fix` 不改，先让用户在 IDEA 勾选 Store as project file。
   - rebel.xml 缺模块、没有映射生成器、前台资源要源码直读：按 [Agent 开发闭环](references/agent-dev-loop.md) 在 WAR pom 声明生成器和开发 profile。改 pom 属于代码修改，要遵守仓库约定，并经用户确认后再提交。
   - 只能在 IDEA 界面里做的事（装插件、激活 JRebel、登记 SDK、Reload Maven、关闭 IDEA 自带 HotSwap），按 [IDEA 界面清单](references/idea-ui-checklist.md) 一条条告诉用户，不要假装已经做完。
4. **写 AGENTS.md**：按 [AGENTS.md 片段](references/agents-md-snippet.md) 补「服务端运行日志」「编译与热部署」「端口与账号」三节。本机路径、账号写 AGENTS.local.md，且不入库。把读日志脚本放进工程（如 `docs/script/tool/read_app_log.ps1`，可从 [read-app-log.ps1](scripts/read-app-log.ps1) 复制）。
5. **复检与验收**：再跑一次检查脚本，FAIL 清零。用户在 IDEA 启动后做一次闭环验收：
   - 检查脚本的「运行」项显示该端口的进程已挂 JRebel；
   - `read-app-log.ps1` 能读到本次启动的日志；
   - 选一个本地 jar 模块做一处可观察的安全改动（验证后还原），`mvn compile` 后 jrebel.log 出现 `Reloading class`，接口行为随之变化，PID 不变；
   - 改一个前台文件，刷新页面生效（排除 404、登录跳转、缓存）。
   未验证的项目在报告里写明。

## 规则

- 检查和 `-Fix` 不启动、不停止应用，不改 pom 和 IDEA 全局配置。IDEA 打开时外部改运行配置一般会自动重载；如果被还原，请用户关掉 IDEA 再 `-Fix`。
- JRebel 只注入一份：插件模式点 Run with JRebel，VM options 里不写 `-agentpath`；手工 agent 模式用普通 Run。
- 由 VM 参数（如 `-Dlocal.resource.hotload=true`）按属性激活的开发 profile 会让 `activeByDefault` 的业务 profile 失效，运行配置里必须显式勾选业务 profile（常见是 `normal`）。
- rebel.xml 由生成器根据 pom 生成，手改会被下次 generate 覆盖。映射路径必须属于当前工作区。jar 模块打包时要排除 rebel.xml，否则 worktree 或其他工程会读到 jar 里的本机绝对路径。
- 映射 Epoint 组件模块的 target/classes 时排除 `*-com.properties`，避免组件被 jar 和目录重复注册。
- 控制台日志每次启动都会重写，`mvn clean` 会删掉它；日志编码跟随系统（中文 Windows 是 GBK）。读日志时用共享只读方式，不要锁文件。
- 不为看日志、测热加载另起应用实例；内存不够，还会出现多端口多实例。
- 热加载不支持的改动（static 初始化、枚举、类层次、启动监听器、新增 REST 方法注册等）要请用户重启，不要反复尝试。
- 授权文件、License Server 地址、数据库与 Redis 凭据只留在本机，不写进技能和 AGENTS.md。

## 报告

列出：工程与 WAR、运行配置名与端口、检查结果（FAIL/WARN 和处理结论）、已自动修复的项（备份路径）、需要用户在 IDEA 里做的事、闭环验收结果和未验证项。
