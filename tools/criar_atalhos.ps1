# Cria (ou atualiza) os atalhos do Locutor na Área de Trabalho e no Menu Iniciar.
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
$exe = Join-Path $root 'Locutor.exe'
$ws = New-Object -ComObject WScript.Shell
$desktop = [Environment]::GetFolderPath('Desktop')          # funciona com Área de Trabalho no OneDrive
if (-not $desktop -or -not (Test-Path $desktop)) { $desktop = Join-Path $env:USERPROFILE 'Desktop' }
$targets = @($desktop, [Environment]::GetFolderPath('Programs'))
$ok = 0
foreach ($dir in $targets) {
    try {
        if (-not (Test-Path $dir)) { New-Item -ItemType Directory -Path $dir -Force | Out-Null }
        $path = Join-Path $dir 'Locutor.lnk'
        $lnk = $ws.CreateShortcut($path)
        if (Test-Path $exe) {
            $lnk.TargetPath = $exe
            $lnk.Arguments = ''
            $lnk.IconLocation = "$exe,0"
        } else {
            $lnk.TargetPath = Join-Path $root '.venv\Scripts\pythonw.exe'
            $lnk.Arguments = '"' + (Join-Path $root 'app\main.py') + '"'
            $lnk.IconLocation = Join-Path $root 'assets\locutor.ico'
        }
        $lnk.WorkingDirectory = $root
        $lnk.Description = 'Locutor - narrações com IA no seu PC'
        $lnk.Save()
        Write-Host "  Atalho criado: $path"
        $ok++
    } catch {
        Write-Host "  Não consegui criar o atalho em $dir : $_"
    }
}
if ($ok -eq 0) { exit 1 }
