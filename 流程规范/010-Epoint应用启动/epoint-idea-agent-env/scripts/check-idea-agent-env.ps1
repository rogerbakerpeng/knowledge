<#
.SYNOPSIS
    检查（可选修复）Epoint 传统 Maven Web 工程的 IDEA + JRebel + Agent 协作环境。

.DESCRIPTION
    目标：用户在 IDEA 里点「Run with JRebel」启动应用后，Agent 在终端里改代码、编译、看日志、做测试都能直接用。
    检查项：
      - IDEA：.idea 存在、Project SDK 已在 IDEA 登记、Maven 导入包含 WAR、IDEA 自带 HotSwap 不与 JRebel 冲突
      - 运行配置：tomcat7:run、存为项目文件、控制台落盘(output_file)、端口/编码/JRebel 日志参数、Maven home/settings 存在、
                  手工 -agentpath 与插件注入不重复、开发 profile 自动激活时仍勾选默认业务 profile
      - JRebel：IDEA 插件已装、已激活、WAR 有 jrebel-maven-plugin 生成器、rebel.xml 映射覆盖 WAR 依赖的全部本地 jar 模块
      - 日志：target/idea-console.log、target/jrebel.log；运行中实例是否挂了 JRebel
      - AGENTS.md：是否写了「Agent 自取日志 / 编译命令」约定
    只读；加 -Fix 时只改 .idea/runConfigurations 下的目标运行配置（先备份到 %TEMP%），不改 pom、不改 IDEA 全局配置。

.EXAMPLE
    pwsh -File check-idea-agent-env.ps1 -Project D:\git\guangzhou-ztk
.EXAMPLE
    pwsh -File check-idea-agent-env.ps1 -Project D:\git\xxx -War tspbidderxxx -Fix
#>
param(
    [string]$Project = (Get-Location).Path,
    # WAR 模块相对工程根的路径；不传则自动识别（packaging=war）
    [string]$War,
    # 运行配置名；不传则选 tomcat7:run 且工作目录为 WAR 的那个
    [string]$RunConfig,
    [switch]$Fix,
    # 输出 JSON（供 Agent 解析）
    [switch]$Json
)

$ErrorActionPreference = 'Stop'
# 用 Get-Item 取长路径，避免 8.3 短名（如 ADMINI~1）与枚举出的子目录前缀不一致
$Project = (Get-Item -LiteralPath (Resolve-Path $Project).Path).FullName.TrimEnd('\')
$results = New-Object System.Collections.Generic.List[object]
function Add-R([string]$Area, [string]$Item, [string]$Status, [string]$Detail, [string]$Advice = '') {
    $results.Add([pscustomobject]@{ Area = $Area; Item = $Item; Status = $Status; Detail = $Detail; Advice = $Advice })
}
function Norm([string]$p) { if (-not $p) { return '' }; return ([IO.Path]::GetFullPath($p)).TrimEnd('\', '/').Replace('/', '\').ToLowerInvariant() }
# 展开 IDEA 路径宏
function Expand-IdeaPath([string]$p) {
    if (-not $p) { return $p }
    $p = $p.Replace('$PROJECT_DIR$', $Project).Replace('$USER_HOME$', $HOME)
    if (-not [IO.Path]::IsPathRooted($p)) { $p = Join-Path $Project $p }
    return [IO.Path]::GetFullPath($p)
}
function Read-Xml([string]$f) { $x = New-Object xml; $x.PreserveWhitespace = $true; $x.Load($f); return $x }
function Get-Opt($node, [string]$name) {
    $n = $node.SelectSingleNode(".//option[@name='$name']")
    if ($n) { return $n.GetAttribute('value') } return $null
}

# ---------- 1. 识别 WAR 与本地模块 ----------
$poms = Get-ChildItem $Project -Recurse -Depth 3 -Filter pom.xml -ErrorAction SilentlyContinue |
    Where-Object { $_.FullName -notmatch '\\(target|node_modules|docs|\.idea|\.git)\\' }
$modules = foreach ($p in $poms) {
    try {
        $x = New-Object xml; $x.Load($p.FullName)
        $pk = $x.project.packaging; if (-not $pk) { $pk = 'jar' }
        [pscustomobject]@{ Dir = $p.Directory.FullName; ArtifactId = $x.project.artifactId; Packaging = "$pk".Trim(); Xml = $x }
    } catch { }
}
$wars = @($modules | Where-Object Packaging -eq 'war')
if ($War) {
    $warMod = $modules | Where-Object { (Norm $_.Dir) -eq (Norm (Join-Path $Project $War)) } | Select-Object -First 1
    if (-not $warMod) { throw "找不到 WAR 模块：$War" }
} elseif ($wars.Count -eq 1) {
    $warMod = $wars[0]
} else {
    # 多个 WAR：优先取已有 tomcat7:run 运行配置指向的那个
    $warMod = $null
    $rcXmls = @(Get-ChildItem (Join-Path $Project '.idea\runConfigurations') -Filter *.xml -ErrorAction SilentlyContinue | ForEach-Object FullName)
    if (Test-Path (Join-Path $Project '.idea\workspace.xml')) { $rcXmls += Join-Path $Project '.idea\workspace.xml' }
    $used = foreach ($f in $rcXmls) {
        $x = New-Object xml; try { $x.Load($f) } catch { continue }
        foreach ($c in $x.SelectNodes("//configuration[@type='MavenRunConfiguration']")) {
            $goals = @($c.SelectNodes(".//option[@name='goals']//option") | ForEach-Object { $_.GetAttribute('value') }) -join ' '
            $n = $c.SelectSingleNode(".//option[@name='workingDirPath']")
            if ($goals -match 'tomcat7:run' -and $n -and (-not $RunConfig -or $c.GetAttribute('name') -eq $RunConfig)) { Norm (Expand-IdeaPath $n.GetAttribute('value')) }
        }
    }
    $hit = @($wars | Where-Object { @($used) -contains (Norm $_.Dir) })
    if ($hit.Count -eq 1) { $warMod = $hit[0] }
}

# ---------- 2. IDEA 全局配置（SDK 登记、HotSwap） ----------
$ideaCfg = Get-ChildItem "$env:APPDATA\JetBrains" -Directory -ErrorAction SilentlyContinue |
    Where-Object { $_.Name -match '^(Idea|IntelliJ)' -and (Test-Path (Join-Path $_.FullName 'options')) } |
    Sort-Object LastWriteTime -Descending | Select-Object -First 1
$jdkNames = @()
if ($ideaCfg) {
    $jt = Join-Path $ideaCfg.FullName 'options\jdk.table.xml'
    if (Test-Path $jt) {
        $jx = New-Object xml; $jx.Load($jt)
        $jdkNames = @($jx.SelectNodes('//jdk') | ForEach-Object { $_.SelectSingleNode('name').GetAttribute('value') })
    }
    Add-R 'IDEA' '配置目录' 'OK' $ideaCfg.FullName
    $dbg = Join-Path $ideaCfg.FullName 'options\debugger.xml'
    $hs = $null
    if (Test-Path $dbg) { $m = Select-String $dbg -Pattern 'RUN_HOTSWAP_AFTER_COMPILE"\s+value="([^"]+)"' | Select-Object -First 1; if ($m) { $hs = $m.Matches[0].Groups[1].Value } }
    if ($hs -eq 'RUN_HOTSWAP_ALWAYS') {
        Add-R 'IDEA' 'IDEA 自带 HotSwap' 'WARN' '编译后自动 Reload classes=Always，会与 JRebel 抢重载' 'Settings > Build > Debugger > HotSwap > Reload classes after compilation 设为 Never'
    } else { Add-R 'IDEA' 'IDEA 自带 HotSwap' 'OK' ("Reload classes after compilation = " + ($(if ($hs) { $hs } else { '默认(Ask)' }))) }
} else {
    Add-R 'IDEA' '配置目录' 'WARN' '未找到 %APPDATA%\JetBrains\Idea*\options，无法核对 SDK 登记' '确认已安装并至少打开过一次 IDEA'
}

$ideaDir = Join-Path $Project '.idea'
if (-not (Test-Path $ideaDir)) {
    Add-R 'IDEA' '.idea' 'FAIL' '工程尚未用 IDEA 打开/导入' '先编译依赖模块，再用 epoint-app-start 的 prepare-idea 生成配置，并在 IDEA 打开工程、Reload Maven'
} else {
    $misc = Join-Path $ideaDir 'misc.xml'
    if (Test-Path $misc) {
        $mx = New-Object xml; $mx.Load($misc)
        $prm = $mx.SelectSingleNode("//component[@name='ProjectRootManager']")
        $sdk = if ($prm) { $prm.GetAttribute('project-jdk-name') } else { '' }
        if (-not $sdk) { Add-R 'IDEA' 'Project SDK' 'FAIL' '未设置 Project SDK' 'File > Project Structure > Project > SDK 选 JDK 8' }
        elseif ($jdkNames.Count -and $jdkNames -notcontains $sdk) { Add-R 'IDEA' 'Project SDK' 'FAIL' "misc.xml 用的 SDK '$sdk' 未在 IDEA 登记（已登记：$($jdkNames -join ',')）" 'Project Structure > SDKs 添加该 JDK，或改选已登记的 SDK' }
        else { Add-R 'IDEA' 'Project SDK' 'OK' $sdk }
        $orig = @($mx.SelectNodes("//component[@name='MavenProjectsManager']//option[@name='originalFiles']//option") | ForEach-Object { Norm (Expand-IdeaPath $_.GetAttribute('value')) })
        if ($warMod) {
            $wp = Norm (Join-Path $warMod.Dir 'pom.xml'); $rp = Norm (Join-Path $Project 'pom.xml')
            if ($orig -contains $wp -or $orig -contains $rp) { Add-R 'IDEA' 'Maven 导入' 'OK' "已导入 $($orig.Count) 个 pom" }
            else { Add-R 'IDEA' 'Maven 导入' 'WARN' 'Maven 导入列表不含 WAR 或根 pom' 'Maven 工具窗口 + 号添加 WAR 及其依赖的本地模块 pom，再 Reload' }
        }
    } else { Add-R 'IDEA' 'misc.xml' 'FAIL' '缺少 .idea/misc.xml' '在 IDEA 中打开工程并设置 SDK' }
}

if (-not $warMod) {
    Add-R '工程' 'WAR 模块' 'FAIL' ("自动识别到 {0} 个 WAR：{1}" -f $wars.Count, (($wars | ForEach-Object { $_.Dir.Substring($Project.Length + 1) }) -join ', ')) '用 -War <相对路径> 指定'
} else {
    $warRel = $warMod.Dir.Substring($Project.Length).TrimStart('\')
    Add-R '工程' 'WAR 模块' 'OK' $warRel
}

# ---------- 3. 运行配置 ----------
$rcFile = $null; $rcNode = $null; $rcInWorkspace = $false
if ((Test-Path $ideaDir) -and $warMod) {
    $cands = @()
    foreach ($f in (Get-ChildItem (Join-Path $ideaDir 'runConfigurations') -Filter *.xml -ErrorAction SilentlyContinue)) {
        $x = Read-Xml $f.FullName
        foreach ($c in $x.SelectNodes("//configuration[@type='MavenRunConfiguration']")) { $cands += [pscustomobject]@{ File = $f.FullName; Doc = $x; Node = $c; Ws = $false } }
    }
    $wsf = Join-Path $ideaDir 'workspace.xml'
    if (Test-Path $wsf) {
        $wx = Read-Xml $wsf
        foreach ($c in $wx.SelectNodes("//component[@name='RunManager']/configuration[@type='MavenRunConfiguration']")) { $cands += [pscustomobject]@{ File = $wsf; Doc = $wx; Node = $c; Ws = $true } }
    }
    $pick = $cands | Where-Object {
        $goals = @($_.Node.SelectNodes(".//option[@name='goals']//option") | ForEach-Object { $_.GetAttribute('value') })
        $wd = Get-Opt $_.Node 'workingDirPath'
        ($goals -join ' ') -match 'tomcat7:run' -and (Norm (Expand-IdeaPath $wd)) -eq (Norm $warMod.Dir) -and (-not $RunConfig -or $_.Node.GetAttribute('name') -eq $RunConfig)
    } | Sort-Object Ws | Select-Object -First 1

    if (-not $pick) {
        Add-R '运行配置' 'tomcat7:run' 'FAIL' "没有工作目录为 $warRel 的 tomcat7:run Maven 运行配置" "用 epoint-app-start 的 prepare-idea 生成：node scripts/epoint-start.cjs prepare-idea --project '$Project' --module '$warRel' --java-home <JDK8> --jdk-name <SDK名> --maven-home <Maven> --settings <settings.xml> --port 8081"
    } else {
        $rcFile = $pick.File; $rcNode = $pick.Node; $rcInWorkspace = $pick.Ws; $rcDoc = $pick.Doc
        $rcName = $rcNode.GetAttribute('name')
        if ($rcInWorkspace) { Add-R '运行配置' '存储位置' 'WARN' "'$rcName' 只存在 workspace.xml（IDEA 退出时会整体重写，外部改不住）" "IDEA 运行配置对话框勾选 Store as project file（存到 .idea/runConfigurations），再重跑本脚本 -Fix" }
        else { Add-R '运行配置' '存储位置' 'OK' "$rcName -> $rcFile" }

        $changed = $false
        # 3.1 控制台落盘
        $of = $rcNode.SelectSingleNode('output_file')
        $wantLog = (Join-Path $warMod.Dir 'target\idea-console.log')
        $ofOk = $of -and $of.GetAttribute('is_save') -eq 'true' -and (Norm (Expand-IdeaPath $of.GetAttribute('path'))).StartsWith((Norm (Join-Path $warMod.Dir 'target')))
        if ($ofOk) { Add-R '运行配置' '控制台落盘' 'OK' (Expand-IdeaPath $of.GetAttribute('path')) }
        elseif ($Fix -and -not $rcInWorkspace) {
            if (-not $of) { $of = $rcDoc.CreateElement('output_file'); $m = $rcNode.SelectSingleNode('method'); if ($m) { [void]$rcNode.InsertBefore($of, $m) } else { [void]$rcNode.AppendChild($of) } }
            $of.SetAttribute('path', ('$PROJECT_DIR$/' + $warRel.Replace('\', '/') + '/target/idea-console.log')); $of.SetAttribute('is_save', 'true')
            $changed = $true; Add-R '运行配置' '控制台落盘' 'FIXED' $wantLog
        } else { Add-R '运行配置' '控制台落盘' 'FAIL' '未开启 Save console output to file，Agent 看不到运行期异常' "运行配置 > Modify options > Save console output to file，路径 $wantLog（或 -Fix）" }

        # 3.2 VM 参数
        $vmNode = $rcNode.SelectSingleNode(".//option[@name='vmOptions']")
        $vm = if ($vmNode) { $vmNode.GetAttribute('value') } else { '' }
        $add = @()
        if ($vm -match '-Dmaven\.tomcat\.port=(\d+)') { $port = [int]$Matches[1]; Add-R '运行配置' '端口' 'OK' "$port" }
        else { $port = $null; Add-R '运行配置' '端口' 'WARN' 'VM options 没有 -Dmaven.tomcat.port，端口取 pom 默认值' '加 -Dmaven.tomcat.port=<端口>，Agent 才知道访问哪个端口' }
        if ($vm -notmatch '-Dfile\.encoding=') { $add += '-Dfile.encoding=UTF-8' }
        if ($vm -notmatch '-Drebel\.log\.file=') { $add += ('-Drebel.log.file=$PROJECT_DIR$/' + $warRel.Replace('\', '/') + '/target/jrebel.log') }
        if ($add.Count) {
            if ($Fix -and -not $rcInWorkspace -and $vmNode) { $vmNode.SetAttribute('value', ($vm + ' ' + ($add -join ' ')).Trim()); $changed = $true; Add-R '运行配置' 'VM 参数' 'FIXED' ('追加 ' + ($add -join ' ')) }
            else { Add-R '运行配置' 'VM 参数' 'WARN' ('缺少 ' + ($add -join ' ')) '编码不统一会让日志乱码；rebel.log.file 让 Agent 能确认类是否重载（-Fix 可补）' }
        } else { Add-R '运行配置' 'VM 参数' 'OK' '含编码与 JRebel 日志路径' }
        $hasAgent = $vm -match '-agentpath:[^ ]*jrebel|jrebel\.jar'

        # 3.3 Maven home / settings / runner JRE
        $mh = Get-Opt $rcNode 'mavenHome'; $us = Get-Opt $rcNode 'userSettingsFile'; $jre = Get-Opt $rcNode 'jreName'
        if ($mh -and (Test-Path (Join-Path (Expand-IdeaPath $mh) 'bin'))) { Add-R '运行配置' 'Maven home' 'OK' (Expand-IdeaPath $mh) }
        elseif (-not $mh -or $mh -match 'Bundled') { Add-R '运行配置' 'Maven home' 'WARN' "使用 IDEA 内置 Maven（$mh）；Agent 终端编译用的 Maven 可能不同" '与终端编译使用同一个 Maven，并写进 AGENTS.md' }
        else { Add-R '运行配置' 'Maven home' 'FAIL' "目录不存在：$(Expand-IdeaPath $mh)" '改为本机实际 Maven 目录' }
        if ($us) { if (Test-Path (Expand-IdeaPath $us)) { Add-R '运行配置' 'settings.xml' 'OK' (Expand-IdeaPath $us) } else { Add-R '运行配置' 'settings.xml' 'FAIL' "不存在：$(Expand-IdeaPath $us)" '改为本机实际 settings.xml' } }
        else { Add-R '运行配置' 'settings.xml' 'WARN' '未指定 settings，用默认 ~/.m2/settings.xml' '明确指定，保证与 Agent 终端编译一致' }
        if ($jre -and $jre -notmatch '^#' -and $jdkNames.Count -and $jdkNames -notcontains $jre) { Add-R '运行配置' 'Runner JRE' 'FAIL' "JRE '$jre' 未在 IDEA 登记" '改选已登记的 JDK 8' }
        elseif ($jre) { Add-R '运行配置' 'Runner JRE' 'OK' $jre }

        # 3.4 profile：属性激活的开发 profile 会让 activeByDefault 失效
        $pf = $warMod.Xml.project.profiles.profile
        $def = @($pf | Where-Object { $_.activation.activeByDefault -eq 'true' } | ForEach-Object { $_.id })
        $propAct = @($pf | Where-Object { $_.activation.property.name } | ForEach-Object { [pscustomobject]@{ Id = $_.id; Prop = $_.activation.property.name } })
        $trigger = @($propAct | Where-Object { $vm -match ('-D' + [regex]::Escape($_.Prop) + '(=|\s|$)') })
        if ($def.Count -and $trigger.Count) {
            $pm = @($rcNode.SelectNodes(".//option[@name='profilesMap']//entry") | Where-Object { $_.GetAttribute('value') -eq 'true' } | ForEach-Object { $_.GetAttribute('key') })
            $miss = @($def | Where-Object { $pm -notcontains $_ })
            if ($miss.Count) {
                if ($Fix -and -not $rcInWorkspace) {
                    $map = $rcNode.SelectSingleNode(".//option[@name='profilesMap']/map")
                    if ($map) { foreach ($d in $miss) { $e = $rcDoc.CreateElement('entry'); $e.SetAttribute('key', $d); $e.SetAttribute('value', 'true'); [void]$map.AppendChild($e) }; $changed = $true; Add-R '运行配置' '默认 profile' 'FIXED' ('勾选 ' + ($miss -join ',')) }
                    else { Add-R '运行配置' '默认 profile' 'FAIL' '找不到 profilesMap 节点' "在运行配置 Profiles 填 $($miss -join ',')" }
                } else { Add-R '运行配置' '默认 profile' 'FAIL' ("VM 参数激活了 {0}，pom 的 activeByDefault profile [{1}] 会失效（缺依赖）" -f (($trigger | ForEach-Object Id) -join ','), ($miss -join ',')) "运行配置 Profiles 勾选 $($miss -join ',')（或 -Fix）" }
            } else { Add-R '运行配置' '默认 profile' 'OK' ('已勾选 ' + ($def -join ',')) }
        }

        if ($changed) {
            $bak = Join-Path $env:TEMP ('idea-agent-env-backup\' + (Get-Date -Format 'yyyyMMddHHmmss'))
            New-Item -ItemType Directory $bak -Force | Out-Null
            Copy-Item $rcFile $bak
            $rcDoc.Save($rcFile)
            Add-R '运行配置' '已写回' 'FIXED' "$rcFile（备份：$bak）" 'IDEA 打开时会自动重载；若改动被还原，关闭 IDEA 后重跑 -Fix'
        }
    }
}

# ---------- 4. JRebel ----------
$plug = @()
# 插件可能装在用户配置目录（自行安装）或 IDEA 安装目录（随包/管理员安装）
$pluginRoots = @(Resolve-Path "$env:APPDATA\JetBrains\*\plugins" -ErrorAction SilentlyContinue | ForEach-Object Path)
$idea = Get-ItemProperty 'HKLM:\SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall\*', 'HKCU:\SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall\*', 'HKLM:\SOFTWARE\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall\*' -ErrorAction SilentlyContinue | Where-Object { $_.DisplayName -match 'IntelliJ IDEA' -and $_.InstallLocation }
foreach ($i in $idea) { $pluginRoots += Join-Path $i.InstallLocation 'plugins' }
foreach ($d in 'C:\Program Files\JetBrains', 'D:\JetBrains', 'E:\JetBrains', "$env:LOCALAPPDATA\Programs") { $pluginRoots += @(Resolve-Path "$d\*\plugins" -ErrorAction SilentlyContinue | ForEach-Object Path) }
foreach ($r in ($pluginRoots | Select-Object -Unique)) { $plug += Get-ChildItem -LiteralPath $r -Directory -ErrorAction SilentlyContinue | Where-Object Name -match '^jr-ide' }
$plug = @($plug | Sort-Object FullName -Unique)
if ($plug.Count) { Add-R 'JRebel' 'IDEA 插件' 'OK' ($plug[0].FullName) } else { Add-R 'JRebel' 'IDEA 插件' 'FAIL' '未找到 JRebel for IntelliJ 插件' 'Settings > Plugins 安装 JRebel and XRebel' }
$jp = Join-Path $HOME '.jrebel\jrebel.properties'
if ((Test-Path $jp) -and (Select-String $jp -Pattern '^rebel\.license\.(url|email)|^rebel\.preferred\.license' -Quiet)) { Add-R 'JRebel' '激活' 'OK' '~/.jrebel/jrebel.properties 有激活信息（以运行时 jrebel.log 的 License 结果为准）' }
else { Add-R 'JRebel' '激活' 'WARN' '未发现激活信息' 'IDEA > Help > JRebel > Activation 激活（本机 License Server 或个人授权）' }
if ($rcNode -and $plug.Count -and $hasAgent) { Add-R 'JRebel' 'agent 注入' 'WARN' 'VM options 手工写了 JRebel agent，再用 Run with JRebel 会注入两份' '插件模式删掉手工 -agentpath，统一点 Run with JRebel' }
elseif ($rcNode) { Add-R 'JRebel' 'agent 注入' 'OK' ($(if ($hasAgent) { '手工 agent（用普通 Run 启动）' } else { '由插件注入：启动时点 Run with JRebel（不是普通 Run）' })) }

if ($warMod) {
    $warPom = Get-Content (Join-Path $warMod.Dir 'pom.xml') -Raw
    if ($warPom -match 'jrebel-maven-plugin') { Add-R 'JRebel' '映射生成器' 'OK' 'WAR pom 已声明 jrebel-maven-plugin（映射写在生成器里，不手改 rebel.xml）' }
    else { Add-R 'JRebel' '映射生成器' 'WARN' 'WAR pom 未声明 jrebel-maven-plugin，rebel.xml 靠手工/IDE 生成，容易被覆盖或缺模块' '按 references/agent-dev-loop.md 的片段在 WAR pom 声明生成器' }

    # WAR 依赖的本地 jar 模块必须都在 rebel.xml 里，否则 Agent 改了模块代码也不会热加载
    $depIds = @($warMod.Xml.SelectNodes("//*[local-name()='dependency']/*[local-name()='artifactId']") | ForEach-Object { $_.InnerText.Trim() })
    $localDeps = @($modules | Where-Object { $_.Packaging -eq 'jar' -and $depIds -contains $_.ArtifactId })
    foreach ($rx in @('src\main\resources\rebel.xml', 'target\classes\rebel.xml')) {
        $rf = Join-Path $warMod.Dir $rx
        if (-not (Test-Path $rf)) { Add-R 'JRebel' $rx 'WARN' '不存在' '在 IDEA 的 JRebel 面板勾选 WAR 生成，或执行 mvn jrebel:generate'; continue }
        $x = New-Object xml; $x.Load($rf)
        $dirs = @($x.SelectNodes("//*[local-name()='classpath']//*[local-name()='dir']") | ForEach-Object { Norm $_.GetAttribute('name') })
        $foreign = @($dirs | Where-Object { -not $_.StartsWith((Norm $Project)) })
        $miss = @($localDeps | Where-Object { $dirs -notcontains (Norm (Join-Path $_.Dir 'target\classes')) } | ForEach-Object ArtifactId)
        if ($foreign.Count) { Add-R 'JRebel' $rx 'FAIL' ('映射指向工程外目录：' + ($foreign -join '; ')) '重新 generate（多为拷贝自其它电脑/工作区）' }
        elseif ($miss.Count) { Add-R 'JRebel' $rx 'WARN' ('WAR 依赖的本地模块未映射：' + ($miss -join ', ')) '在生成器 <classpath><resources> 加这些模块的 target/classes（排除 *-com.properties），再 generate' }
        else { Add-R 'JRebel' $rx 'OK' ("映射 {0} 个目录，WAR 直接依赖的本地模块 {1} 个均已覆盖" -f $dirs.Count, $localDeps.Count) }
    }
}

# ---------- 5. 日志与运行状态 ----------
if ($warMod) {
    $cl = Join-Path $warMod.Dir 'target\idea-console.log'
    if (Test-Path $cl) { Add-R '日志' 'idea-console.log' 'OK' ("最后写入 {0:yyyy-MM-dd HH:mm:ss}" -f (Get-Item $cl).LastWriteTime) }
    else { Add-R '日志' 'idea-console.log' 'INFO' '尚未生成（开启落盘后在 IDEA 启动一次即可）' }
    $jl = Join-Path $warMod.Dir 'target\jrebel.log'
    if (Test-Path $jl) { Add-R '日志' 'jrebel.log' 'OK' ("最后写入 {0:yyyy-MM-dd HH:mm:ss}" -f (Get-Item $jl).LastWriteTime) }
    else { Add-R '日志' 'jrebel.log' 'INFO' '尚未生成' }
}
if ($port) {
    $lis = Get-NetTCPConnection -State Listen -LocalPort $port -ErrorAction SilentlyContinue | Select-Object -First 1
    if ($lis) {
        $proc = Get-CimInstance Win32_Process -Filter "ProcessId=$($lis.OwningProcess)" -ErrorAction SilentlyContinue
        if ($proc.CommandLine -match 'jrebel') { Add-R '运行' "端口 $port" 'OK' "PID $($lis.OwningProcess) 已挂 JRebel agent" }
        else { Add-R '运行' "端口 $port" 'WARN' "PID $($lis.OwningProcess) 在监听但命令行无 JRebel（可能用了普通 Run，或是别的应用）" '停止后用 Run with JRebel 重新启动' }
    } else { Add-R '运行' "端口 $port" 'INFO' '应用未运行' }
}

# ---------- 6. AGENTS.md 约定 ----------
$ag = Join-Path $Project 'AGENTS.md'
if (Test-Path $ag) {
    $t = Get-Content $ag -Raw -Encoding UTF8
    if ($t -match 'idea-console\.log') { Add-R 'AGENTS.md' '日志约定' 'OK' '已写 Agent 自取日志' } else { Add-R 'AGENTS.md' '日志约定' 'WARN' '未写 idea-console.log 读取约定' '按 references/agents-md-snippet.md 补充' }
    if ($t -match '(?i)jrebel') { Add-R 'AGENTS.md' '热部署约定' 'OK' '已提及 JRebel' } else { Add-R 'AGENTS.md' '热部署约定' 'WARN' '未写编译命令与热部署边界' '按 references/agents-md-snippet.md 补充' }
} else { Add-R 'AGENTS.md' '文件' 'WARN' '工程根没有 AGENTS.md' '按 references/agents-md-snippet.md 新建（本机路径、端口、账号放 AGENTS.local.md 且不入库）' }

# ---------- 输出 ----------
if ($Json) { $results | ConvertTo-Json -Depth 4; }
else {
    $results | Format-Table Area, Item, Status, Detail -AutoSize -Wrap | Out-String -Width 220 | Write-Output
    $todo = $results | Where-Object { $_.Status -in 'FAIL', 'WARN' -and $_.Advice }
    if ($todo) { Write-Output '待处理：'; $i = 0; foreach ($r in $todo) { $i++; Write-Output ("{0}. [{1}] {2}/{3}：{4}" -f $i, $r.Status, $r.Area, $r.Item, $r.Advice) } }
    $s = $results | Group-Object Status | ForEach-Object { "$($_.Name)=$($_.Count)" }
    Write-Output ('汇总：' + ($s -join ' '))
}
if ($results | Where-Object Status -eq 'FAIL') { exit 1 }
