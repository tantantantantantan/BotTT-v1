# Desktop icons for the owner. TA_DIR is set by SETUP.bat.
$ErrorActionPreference = 'Stop'
$dir = $env:TA_DIR
$desktop = [Environment]::GetFolderPath('Desktop')
$shell = New-Object -ComObject WScript.Shell
$items = @(
    @{ Name = 'License Manager'; Script = 'license_admin.py' },
    @{ Name = 'AI Clip Maker'; Script = 'clip_main.py' },
    @{ Name = 'Ticket Assistant'; Script = 'main.py' }
)
foreach ($item in $items) {
    $link = $shell.CreateShortcut((Join-Path $desktop ($item.Name + '.lnk')))
    $link.TargetPath = Join-Path $dir '.venv\Scripts\pythonw.exe'
    $link.Arguments = $item.Script
    $link.WorkingDirectory = $dir
    $link.Save()
}
$link = $shell.CreateShortcut((Join-Path $desktop 'Ticket Chrome.lnk'))
$link.TargetPath = Join-Path $dir 'run_chrome.bat'
$link.WorkingDirectory = $dir
$link.Save()
