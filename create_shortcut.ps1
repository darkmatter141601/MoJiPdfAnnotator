# create_shortcut.ps1 - 创建桌面快捷方式
$ErrorActionPreference = "Stop"

$projectRoot = $PSScriptRoot
$mainPy = Join-Path $projectRoot "main.py"
if (-not (Test-Path $mainPy)) { throw "未找到主程序：main.py" }

$py = (Get-Command pythonw.exe -ErrorAction SilentlyContinue |
       Where-Object { $_.Source -notlike "*WindowsApps*" } |
       Select-Object -First 1).Source
if (-not $py) {
    $py = (Get-Command python.exe -ErrorAction SilentlyContinue |
           Where-Object { $_.Source -notlike "*WindowsApps*" } |
           Select-Object -First 1).Source
}
if (-not $py) {
    $defaultPy = "C:\Users\yupeng\AppData\Local\Programs\Python\Python312\pythonw.exe"
    if (Test-Path $defaultPy) { $py = $defaultPy }
}
if (-not $py) { throw "未找到 Python 解释器，请确认已安装 Python。" }

$icon = Join-Path $projectRoot "pdf_annotator_icon.ico"
$desktop = [Environment]::GetFolderPath("Desktop")
$shortcutPath = Join-Path $desktop "墨迹PDF批注.lnk"

$WshShell = New-Object -ComObject WScript.Shell
$Shortcut = $WshShell.CreateShortcut($shortcutPath)
$Shortcut.TargetPath = $py
$Shortcut.Arguments = "`"$mainPy`""
$Shortcut.WorkingDirectory = $projectRoot
$Shortcut.Description = "轻量级 PDF 阅读与自由手绘批注工具"
if (Test-Path $icon) {
    $Shortcut.IconLocation = "$icon" + ",0"
}
$Shortcut.Save()

Write-Host "成功在桌面创建快捷方式：墨迹PDF批注" -ForegroundColor Green
