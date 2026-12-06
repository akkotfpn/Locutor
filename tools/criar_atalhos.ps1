# Cria (ou atualiza) os atalhos do Locutor na Área de Trabalho e no Menu Iniciar.
$root = Split-Path -Parent $PSScriptRoot
$exe = Join-Path $root 'Locutor.exe'
$ws = New-Object -ComObject WScript.Shell
$targets = @([Environment]::GetFolderPath('Desktop'), [Environment]::GetFolderPath('Programs'))
foreach ($dir in $targets) {
    $lnk = $ws.CreateShortcut((Join-Path $dir 'Locutor.lnk'))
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
}
