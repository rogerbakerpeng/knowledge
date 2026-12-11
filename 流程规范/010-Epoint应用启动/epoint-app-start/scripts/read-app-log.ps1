<#
.SYNOPSIS
  只读方式读取 IDEA「Save console output to file」落盘的应用控制台日志，供 Agent 排查服务端异常。

.DESCRIPTION
  Epoint 传统工程由 IDEA 以 Maven tomcat7:run 启动时，log4j2 根日志通常只输出到 Console、不落盘，
  Agent 看不到 IDEA 控制台。在运行配置中开启 Save console output to file 后，IDEA 会把控制台原样写入文件，
  本脚本以共享读方式打开（IDEA 正在写也能读），不另起应用实例、不占额外内存。
  IDEA 每次启动运行配置会重写该文件，因此只含本次启动以来的日志。

.EXAMPLE
  # 自动查找当前目录下 */target/idea-console.log，输出最近 200 行
  .\read-app-log.ps1
  # 最近 10 分钟的异常块（含堆栈）
  .\read-app-log.ps1 -Path D:\git\xxx\tspbidderxxx\target\idea-console.log -Errors -Minutes 10
  # 关键字过滤（正则）并带出 30 行上下文
  .\read-app-log.ps1 -Pattern 'NoSuchMethodError|ClassNotFound' -Context 30
#>
param(
    # 日志文件路径；不传时在当前目录及一级子目录的 target 下查找 idea-console.log
    [string]$Path,
    # 读取最后多少行
    [int]$Tail = 200,
    # 只输出异常块（Exception/Error/Caused by + 后续堆栈）
    [switch]$Errors,
    # 关键字过滤（正则）
    [string]$Pattern,
    # 命中后最多附带的后续行数
    [int]$Context = 25,
    # 只看最近 N 分钟，0 表示不限；依赖行首时间戳，见 TimeRegex/TimeFormat
    [int]$Minutes = 0,
    # 行首时间戳正则（第 1 个分组为时间）与格式；默认适配 Epoint log4j2 的 "#### yyyyMMdd HH:mm:ss"
    [string]$TimeRegex = '^#### (\d{8} \d{2}:\d{2}:\d{2})',
    [string]$TimeFormat = 'yyyyMMdd HH:mm:ss',
    # 文件编码：IDEA 按系统默认编码写控制台文件（中文 Windows 多为 GBK），乱码时改 UTF-8
    [string]$Encoding = 'GBK'
)

if (-not $Path) {
    $found = @(Get-ChildItem -Path . -Filter idea-console.log -Recurse -Depth 2 -File -ErrorAction SilentlyContinue |
            Where-Object { $_.Directory.Name -eq 'target' } | Sort-Object LastWriteTime -Descending)
    if ($found.Count -eq 0) {
        Write-Output '未找到 */target/idea-console.log：请在 IDEA 运行配置 Logs 页勾选 Save console output to file 并重启应用，或用 -Path 指定。'
        exit 1
    }
    $Path = $found[0].FullName
}
$Path = [IO.Path]::GetFullPath($Path)
if (-not (Test-Path -LiteralPath $Path)) { Write-Output "未找到日志文件：$Path"; exit 1 }

# 共享读：IDEA 持有写句柄时也能打开
$fs = [IO.File]::Open($Path, 'Open', 'Read', 'ReadWrite')
try {
    [Text.Encoding]::RegisterProvider([Text.CodePagesEncodingProvider]::Instance)
    $sr = New-Object IO.StreamReader($fs, [Text.Encoding]::GetEncoding($Encoding))
    $lines = $sr.ReadToEnd() -split "`r?`n"
}
finally { $fs.Dispose() }

$info = Get-Item -LiteralPath $Path
Write-Output ("# 文件：{0}  大小：{1:N0} 字节  更新：{2:yyyy-MM-dd HH:mm:ss}  行数：{3}" -f $Path, $info.Length, $info.LastWriteTime, $lines.Count)

# 时间截取：从最近 N 分钟内第一条带时间戳的行开始
if ($Minutes -gt 0) {
    $since = (Get-Date).AddMinutes(-$Minutes)
    $start = $lines.Count
    for ($i = $lines.Count - 1; $i -ge 0; $i--) {
        if ($lines[$i] -match $TimeRegex) {
            $ts = [datetime]::ParseExact($Matches[1], $TimeFormat, $null)
            if ($ts -lt $since) { break }
            $start = $i
        }
    }
    $lines = if ($start -lt $lines.Count) { $lines[$start..($lines.Count - 1)] } else { @() }
}

if ($Errors -or $Pattern) {
    $regex = if ($Pattern) { $Pattern } else { 'Exception|Error\b|Caused by|\| ERROR \|' }
    $out = New-Object System.Collections.Generic.List[string]
    $i = 0
    while ($i -lt $lines.Count) {
        if ($lines[$i] -match $regex) {
            $out.Add("---- 行 $($i + 1)")
            $end = [Math]::Min($lines.Count - 1, $i + $Context)
            $j = $i
            $out.Add($lines[$j])
            # 连续带出堆栈，遇到下一条普通日志头即止
            while ($j -lt $end) {
                $j++
                if ($lines[$j] -match $TimeRegex -and $lines[$j] -notmatch $regex) { break }
                $out.Add($lines[$j])
            }
            $i = $j + 1
        }
        else { $i++ }
    }
    if ($out.Count -eq 0) { Write-Output "（未匹配到：$regex）" }
    $out | Select-Object -Last ([Math]::Max($Tail, 1))
}
else {
    $lines | Select-Object -Last $Tail
}
