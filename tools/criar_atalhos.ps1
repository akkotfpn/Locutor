# Cria atalhos do Locutor na Área de Trabalho e no Menu Iniciar.
$root = Split-Path -Parent $PSScriptRoot
$ws = New-Object -ComObject WScript.Shell
$targets = @([Environment]::GetFolderPath('Desktop'), [Environment]::GetFolderPath('Programs'))
foreach ($dir in $targets) {
    $lnk = $ws.CreateShortcut((Join-Path $dir 'Locutor.lnk'))
    $lnk.TargetPath = Join-Path $root '.venv\Scripts\pythonw.exe'
    $lnk.Arguments = '"' + (Join-Path $root 'app\main.py') + '"'
    $lnk.WorkingDirectory = $root
    $lnk.IconLocation = Join-Path $root 'assets\locutor.ico'
    $lnk.Description = 'Locutor - narrações com IA no seu PC'
    $lnk.Save()
}
