# install_context_menu.ps1 - 将"墨迹PDF批注"注册到 PDF "右键打开方式" 列表中
$ErrorActionPreference = "Stop"

$projectRoot = $PSScriptRoot
$exe = Join-Path $projectRoot "dist\MoJiPdfAnnotator.exe"
$icon = Join-Path $projectRoot "pdf_annotator_icon.ico"

if (-not (Test-Path $exe)) {
    throw "未找到打包好的可执行文件：$exe`n请先打包生成 dist\MoJiPdfAnnotator.exe"
}

$cmd = "`"$exe`" `"%1`""

# 1. 在 HKCU\Software\Classes\Applications\MoJiPdfAnnotator.exe 中注册应用
$classes = [Microsoft.Win32.Registry]::CurrentUser.OpenSubKey("Software\Classes", $true)
$apps = $classes.OpenSubKey("Applications", $true)
if (-not $apps) { $apps = $classes.CreateSubKey("Applications") }
$appNode = $apps.CreateSubKey("MoJiPdfAnnotator.exe")
$appNode.SetValue("", "墨迹PDF批注")
$appNode.SetValue("FriendlyAppName", "墨迹PDF批注")
if (Test-Path $icon) {
    $appNode.SetValue("DefaultIcon", "`"$icon`"")
}
$appNode.CreateSubKey("shell\open\command").SetValue("", $cmd)
$appNode.CreateSubKey("SupportedTypes").SetValue(".pdf", "")

# 2. 在 HKCU\Software\Classes\MoJiPdfAnnotator 中注册 ProgID
$progNode = $classes.CreateSubKey("MoJiPdfAnnotator")
$progNode.SetValue("", "墨迹PDF批注")
$progNode.SetValue("FriendlyTypeName", "墨迹PDF批注")
if (Test-Path $icon) {
    $progNode.SetValue("DefaultIcon", "`"$icon`"")
}
$progNode.CreateSubKey("shell\open\command").SetValue("", $cmd)

# 3. 关联 .pdf
$pdfOpenWith = $classes.CreateSubKey(".pdf\OpenWithProgids")
$pdfOpenWith.SetValue("MoJiPdfAnnotator", "MoJiPdfAnnotator")

# 4. 清理 Explorer FileExts 历史中残留的 pythonw.exe 记录
$fileExtsList = [Microsoft.Win32.Registry]::CurrentUser.OpenSubKey("Software\Microsoft\Windows\CurrentVersion\Explorer\FileExts\.pdf\OpenWithList", $true)
if ($fileExtsList) {
    foreach ($valName in $fileExtsList.GetValueNames()) {
        if ($fileExtsList.GetValue($valName) -eq "pythonw.exe") {
            $fileExtsList.DeleteValue($valName)
        }
    }
}

$classes.Close()

Write-Host "成功注册！右键点击任何 PDF 文件 -> 打开方式 -> '墨迹PDF批注'。" -ForegroundColor Green
