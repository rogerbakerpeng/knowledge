# IDEA 界面清单（只能用户在界面里做的事）

Agent 把检查脚本里对应的 FAIL/WARN 转成下面的步骤告诉用户。做完后重新跑检查脚本确认。

| # | 事项 | 操作 | 检查项 |
| --- | --- | --- | --- |
| 1 | 登记 JDK 8 | File > Project Structure > SDKs > + > 选 JDK 8 目录；Project > SDK 选它 | IDEA/Project SDK |
| 2 | 导入 Maven 工程 | 打开根 pom；Maven 工具窗口 + 号添加 WAR 及其依赖的本地模块 pom，点 Reload All | IDEA/Maven 导入 |
| 3 | Maven 设置 | Settings > Build Tools > Maven：Maven home、User settings file、Local repository 与工程一致 | 运行配置/Maven home、settings.xml |
| 4 | 安装 JRebel 插件 | Settings > Plugins > Marketplace 搜 JRebel and XRebel，安装后重启 IDEA | JRebel/IDEA 插件 |
| 5 | 激活 JRebel | Help > JRebel > Activation，填团队 License Server 或授权文件（地址不写进 AGENTS.md） | JRebel/激活 |
| 6 | JRebel 面板 | View > Tool Windows > JRebel：勾选 WAR 模块（已由 pom 生成器生成 rebel.xml 时，勾选状态仅影响 IDEA 侧展示） | JRebel/rebel.xml |
| 7 | 关闭 IDEA 自带 HotSwap 弹窗 | Settings > Build > Debugger > HotSwap：Reload classes after compilation 选 Never（避免和 JRebel 抢重载、弹框） | IDEA/HotSwap |
| 8 | 运行配置存入工程 | 运行配置编辑页右上角勾选 Store as project file | 运行配置/存储位置 |
| 9 | 控制台落盘 | 运行配置 > Modify options > Save console output to file，填 `$PROJECT_DIR$/<WAR>/target/idea-console.log`（也可让 Agent `-Fix`） | 运行配置/控制台落盘 |
| 10 | Profiles | 运行配置 Profiles 填业务 profile（如 `normal`） | 运行配置/默认 profile |
| 11 | 启动 | 选运行配置，点 **Run with JRebel**（火箭图标），不要点普通 Run | 运行/端口 |
| 12 | 内存 | Help > Change Memory Settings 视机器调整；应用自身内存在 VM options 里配 | — |

常见现象与对应项：
- 改了 Java 编译后不生效 → 5（授权失效）、11（点了普通 Run）、rebel.xml 未覆盖该模块。
- 启动缺类 / ClassNotFound → 10（业务 profile 没勾）。
- Agent 读不到日志 → 9；日志乱码 → VM options 加 `-Dfile.encoding=UTF-8`，读取按 GBK。
- 改运行配置后被还原 → 关闭 IDEA 后再由 Agent 修改，或在界面里改。
