@echo off
cd /d "%~dp0"
powershell -NoProfile -ExecutionPolicy Bypass -Command "Remove-Item 'HKCU:\Software\Classes\MoJiPdfAnnotator' -Recurse -Force -ErrorAction SilentlyContinue; Remove-ItemProperty -Path 'HKCU:\Software\Classes\.pdf\OpenWithProgids' -Name MoJiPdfAnnotator -ErrorAction SilentlyContinue; Write-Host 'Removed. PDF open-with entry is gone.'"
pause
