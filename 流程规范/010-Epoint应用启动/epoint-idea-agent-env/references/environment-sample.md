# 本机样例（guangzhou-ztk，2026-11 验证通过）

只作参考，新工程按实际路径探测，不要照抄。

| 项 | 值 |
| --- | --- |
| IDEA | Community 2023.1.2，`D:\JetBrains\IntelliJ IDEA Community Edition 2023.1.2`，配置目录 `%APPDATA%\JetBrains\IdeaIC2023.1` |
| JRebel | 插件 `plugins\jr-ide-idea`（agent 2022.4.1），License Server 激活，`~/.jrebel/jrebel.properties` |
| JDK | `D:\eclipse4.15\env\jdk`（IDEA 中登记名 `1.8`） |
| Maven | `D:\eclipse4.15\env\maven`，settings `conf\settings.xml` |
| WAR | `tspbidderztk`，端口 8081（pom 默认 8082，被 `-Dmaven.tomcat.port=8081` 覆盖） |
| 本地 jar 模块 | `ztk-ztb-common`、`ztk-ztb-huiyuan\ztk-ztb-huiyuan-action`、`ztk-ztb-frame-parent\ztk-ztb-loginservice` |
| 运行配置 | `.idea/runConfigurations/tspbidderztk_local_jrebel.xml`，名称 `tspbidderztk-local-jrebel`，Profiles `normal` |
| VM options | `-Dlocal.resource.hotload=true -Dfile.encoding=UTF-8 -Dmaven.tomcat.port=8081 -Drebel.base=$USER_HOME$/.jrebel -Drebel.log.file=$PROJECT_DIR$/tspbidderztk/target/jrebel.log`（另有 -Xss 等 JVM 调优参数） |
| 控制台日志 | `tspbidderztk/target/idea-console.log`（GBK） |
| 读日志 | `docs/script/tool/read_app_log.ps1` |
| 映射生成器 | `tspbidderztk/pom.xml` jrebel-maven-plugin 1.1.9，profile `local-resource-hotload` |
| 前台源码直读 | `docs/tmp/dev-resource-classpath/{huiyuan,login}/META-INF/resources` Junction，由 `docs/script/tool/verify-local-hotload.cjs --prepare` 创建 |

检查结果（应用未运行时）：OK=23、INFO=1（端口未监听）。

踩过的坑：
- target/classes 陈旧（模块没重新编译）会导致执行旧组件脚本、跑旧 SQL；拉代码后先编译本地 jar 模块。
- 本环境运行期新增 REST 方法不会注册（调用 500），新方法需要重启或复用已注册方法。
- 属性激活开发 profile 后 `normal` 不再默认生效，曾导致启动缺依赖。
