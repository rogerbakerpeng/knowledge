# 反编译 jar 中的单个类（CFR 0.152）。用于补充 _docs/framework-notes.md。
# 用法：
#   powershell -ExecutionPolicy Bypass -File tools\cfr\decompile.ps1 com.epoint.ztb.basepage.WorkFlowPage
#   powershell -ExecutionPolicy Bypass -File tools\cfr\decompile.ps1 com.epoint.ztb.basepage.WorkFlowPage -Jar <jar完整路径>
# 本地 Maven 库每人位置不同，不写死：用 -Repo 传入，或预先设置用户环境变量（设置一次，新开窗口生效）：
#   [Environment]::SetEnvironmentVariable('GZ_M2_REPO','E:\.m2\repository','User')
# 不指定 -Jar 时在 Maven 库的 com\epoint 下查找含该类的 jar；
# 同目录存在 -sources.jar 时直接取源码，不反编译。输出 .java 路径，再用读文件工具按需查看。
param(
    [Parameter(Mandatory = $true, Position = 0)][string]$Class,
    [string]$Jar,
    [string]$Repo = $env:GZ_M2_REPO,
    [string]$Out = (Join-Path $env:TEMP 'cfr_out')
)
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.IO.Compression.FileSystem
$entry = ($Class -replace '\.', '/') + '.class'
$srcEntry = ($Class -replace '\.', '/') + '.java'

function Test-Entry([string]$path, [string]$name) {
    try {
        $z = [IO.Compression.ZipFile]::OpenRead($path)
        try { return $null -ne $z.GetEntry($name) } finally { $z.Dispose() }
    } catch { return $false }
}

if (-not $Jar) {
    if (-not $Repo) {
        Write-Host "未指定本地 Maven 库。请用 -Repo <路径> 传入，或设置用户环境变量后新开 PowerShell 窗口："
        Write-Host "  [Environment]::SetEnvironmentVariable('GZ_M2_REPO','<你的 Maven 库路径，如 E:\.m2\repository>','User')"
        exit 1
    }
    if (-not (Test-Path $Repo)) { Write-Host "Maven 库路径不存在：$Repo"; exit 1 }
    if (Test-Path (Join-Path $Repo 'com\epoint')) { $Repo = Join-Path $Repo 'com\epoint' }
    elseif (Test-Path (Join-Path $Repo 'repository\com\epoint')) { $Repo = Join-Path $Repo 'repository\com\epoint' }
    Write-Host "在 $Repo 中查找 $entry ..."
    $hits = @(Get-ChildItem $Repo -Recurse -Filter *.jar -ErrorAction SilentlyContinue |
        Where-Object { $_.Name -notmatch '-(sources|javadoc)\.jar$' } |
        Where-Object { Test-Entry $_.FullName $entry } |
        Select-Object -ExpandProperty FullName)
    if ($hits.Count -eq 0) { Write-Host "未找到包含 $Class 的 jar，请用 -Jar 指定或用 -Repo 扩大范围。"; exit 1 }
    if ($hits.Count -gt 1) {
        Write-Host "找到多个 jar（默认取第一个；要指定版本请加 -Jar，项目实际版本以 gz-guangdong-tp-dependency 的 pom 为准）："
        $hits | ForEach-Object { Write-Host "  $_" }
    }
    $Jar = $hits[0]
}
if (-not (Test-Path $Jar)) { Write-Host "jar 不存在：$Jar"; exit 1 }
$Jar = (Resolve-Path $Jar).Path
Write-Host "jar：$Jar"

$dest = Join-Path $Out (Split-Path $Jar -Leaf)
$javaFile = Join-Path $dest ($srcEntry -replace '/', '\')

# 1) 有 sources.jar 优先取源码
$sources = $Jar -replace '\.jar$', '-sources.jar'
if ((Test-Path $sources) -and (Test-Entry $sources $srcEntry)) {
    $z = [IO.Compression.ZipFile]::OpenRead($sources)
    try {
        New-Item -ItemType Directory -Force (Split-Path $javaFile) | Out-Null
        [IO.Compression.ZipFileExtensions]::ExtractToFile($z.GetEntry($srcEntry), $javaFile, $true)
    } finally { $z.Dispose() }
    Write-Host "已从 sources.jar 取出源码：$javaFile"
    exit 0
}

# 2) 否则用 CFR 只反编译该类（内部类会合并在同一文件中）
$java = (Get-Command java -ErrorAction SilentlyContinue).Source
if (-not $java -and $env:JAVA_HOME -and (Test-Path "$env:JAVA_HOME\bin\java.exe")) { $java = "$env:JAVA_HOME\bin\java.exe" }
if (-not $java) { Write-Host "找不到 java，请设置 JAVA_HOME 或把 java 加入 PATH。"; exit 1 }
$cfr = Join-Path $PSScriptRoot 'cfr.jar'
$filter = '^' + [regex]::Escape($Class) + '$'
& $java -jar $cfr $Jar --jarfilter $filter --outputdir $dest --silent true
if (Test-Path $javaFile) {
    $n = (Get-Content $javaFile -Encoding UTF8 | Measure-Object -Line).Lines
    Write-Host "已反编译：$javaFile（$n 行）"
} else {
    Write-Host "未生成 $javaFile，请检查类名（区分大小写）或查看 $dest\summary.txt"
    exit 1
}
