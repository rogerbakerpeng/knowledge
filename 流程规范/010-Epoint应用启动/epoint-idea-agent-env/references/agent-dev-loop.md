# Agent 开发闭环：pom 与热加载配置

目标：应用由 IDEA 启动并挂 JRebel，Agent 只在终端编译、读日志、跑测试。

## 1. 模块分工

| 模块 | 作用 | Agent 改完后怎么生效 |
| --- | --- | --- |
| WAR（如 `tspbidderztk`） | `tomcat7:run` 的启动模块 | WAR 自身 Java：`mvn compile` WAR 模块，或 IDEA Build |
| 本地 jar 模块（如 `ztk-ztb-common`、`ztk-*-action`） | 个性化代码、静态资源、组件脚本 | `mvn -q -o compile`（在该模块目录），JRebel 监视其 `target/classes` |
| 产品 jar（`.m2` 里的 `epoint-*`） | 只读 | 不改；个性化复制到本地模块 |

编译命令要带工程用的 settings 和 JDK，例如：

```powershell
$env:JAVA_HOME='D:\eclipse4.15\env\jdk'
& D:\eclipse4.15\env\maven\bin\mvn.cmd -q -o -s D:\eclipse4.15\env\maven\conf\settings.xml compile
```

`-o` 离线：依赖已在本地仓库时更快；缺依赖时去掉 `-o`。不要 `mvn clean`（会删 rebel.xml 和控制台日志，JRebel 监视目录被清空时还可能卸载类）。

## 2. rebel.xml 由生成器生成

在 WAR pom 声明 `jrebel-maven-plugin`，把 WAR 直接依赖的每个本地模块都映射进去：

```xml
<plugin>
  <groupId>org.zeroturnaround</groupId>
  <artifactId>jrebel-maven-plugin</artifactId>
  <version>1.1.9</version>
  <configuration>
    <rebelXmlDirectory>${basedir}/src/main/resources</rebelXmlDirectory>
    <classpath>
      <fallback>default</fallback>
      <resources>
        <resource />  <!-- WAR 自身 target/classes -->
        <resource>
          <directory>${basedir}/../ztk-ztb-common/target/classes</directory>
          <excludes><exclude>*-com.properties</exclude></excludes>
        </resource>
        <!-- 每个本地 jar 模块一段 -->
      </resources>
    </classpath>
  </configuration>
</plugin>
```

要点：
- 路径用 `${basedir}` 相对写法，worktree 里重新 generate 就会指向 worktree 自己。
- 排除 `*-com.properties`：Epoint 组件描述被 jar 与目录各注册一次会重复执行组件脚本。
- 本地 jar 模块打包排除 rebel.xml（`maven-jar-plugin` 的 `<excludes><exclude>rebel.xml</exclude></excludes>`）。
- 新增本地模块依赖时同步加映射，检查脚本会提示「未覆盖本地模块」。

## 3. 开发 profile：启动时自动 generate，前台资源源码直读

```xml
<profile>
  <id>local-resource-hotload</id>
  <activation><property><name>local.resource.hotload</name><value>true</value></property></activation>
  <build><plugins>
    <plugin>
      <groupId>org.zeroturnaround</groupId><artifactId>jrebel-maven-plugin</artifactId>
      <executions><execution><id>generate-rebel-xml</id><phase>generate-resources</phase><goals><goal>generate</goal></goals></execution></executions>
    </plugin>
    <plugin>
      <groupId>org.apache.tomcat.maven</groupId><artifactId>tomcat7-maven-plugin</artifactId>
      <configuration>
        <additionalClasspathDirs>
          <additionalClasspathDir>${basedir}/../docs/tmp/dev-resource-classpath/huiyuan</additionalClasspathDir>
        </additionalClasspathDirs>
      </configuration>
    </plugin>
  </plugins></build>
</profile>
```

- `dev-resource-classpath/<名>/META-INF/resources` 是指向模块源码 `src/main/resources/META-INF/resources` 的 Junction（`New-Item -ItemType Junction`），前台文件改完刷新即可，不用编译。该目录在 `docs/tmp`，不入库。
- 运行配置 VM 参数加 `-Dlocal.resource.hotload=true` 激活它。**副作用**：属性激活后，pom 里 `activeByDefault` 的业务 profile（如 `normal`，带依赖）不再自动生效，运行配置必须显式勾选它，否则启动缺类。
- 不用 Junction 的工程：前台改动后编译该模块（资源复制到 target/classes），JRebel 映射目录同样能读到。

## 4. 运行配置（.idea/runConfigurations/*.xml）

| 项 | 值 |
| --- | --- |
| 类型 | Maven，goals `tomcat7:run`，工作目录 WAR 模块 |
| Store as project file | 勾选（文件在 `.idea/runConfigurations`，Agent 才能检查和修复） |
| Maven home / settings | 工程用的 Maven 与 settings.xml |
| Runner JRE | JDK 8 |
| Profiles | 业务 profile（如 `normal`） |
| VM options | `-Dmaven.tomcat.port=<端口> -Dfile.encoding=UTF-8 -Dlocal.resource.hotload=true -Drebel.base=$USER_HOME$/.jrebel -Drebel.log.file=$PROJECT_DIR$/<WAR>/target/jrebel.log` |
| 控制台落盘 | Modify options > Save console output to file：`$PROJECT_DIR$/<WAR>/target/idea-console.log` |
| JRebel | 插件模式，点 Run with JRebel；VM options 不写 `-agentpath` |

XML 关键片段：

```xml
<output_file path="$PROJECT_DIR$/tspbidderztk/target/idea-console.log" is_save="true" />
```

## 5. 日志怎么用

- 控制台日志：`read-app-log.ps1`（默认最近 200 行；`-Errors -Minutes 10`；`-Pattern '<正则>' -Context 30`）。接口报 500 先读这里拿异常栈。
- JRebel 日志：`<WAR>/target/jrebel.log`
  - `Directory '...' will be monitored for changes.` → 映射已生效；
  - `Reloading class '...'` → 本次编译已重载；
  - `Online lease successfully acquired` → 授权正常。
- 组件脚本是否执行：控制台日志搜 `ComponentScriptExecute` 或脚本目录名。

## 6. 何时必须重启

改 pom 依赖、新增 profile 或插件、组件启动脚本、`web.xml`/Spring 启动配置、static 初始化与枚举、类继承结构、框架只在启动时扫描注册的东西（如新增 REST 方法在部分版本不会注册）。这些情况告诉用户在 IDEA 重启，不要反复编译尝试，也不要自己另起实例。
