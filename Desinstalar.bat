@echo off
setlocal EnableExtensions
chcp 65001 >nul
title Locutor - Desinstalar
cd /d "%~dp0"
echo.
echo  ==================================================
echo     LOCUTOR - desinstalar
echo  ==================================================
echo.
echo  Isto remove o motor de voz (pasta .venv) e os atalhos.
echo  Suas narracoes NAO sao apagadas.
echo.
choice /c SN /n /m "  Continuar? [S/N]: "
if errorlevel 2 exit /b 0
taskkill /f /im Locutor.exe >nul 2>&1
powershell -NoProfile -Command "Get-CimInstance Win32_Process | Where-Object { $_.CommandLine -like '*app\main.py*' } | ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }"
del "%USERPROFILE%\Desktop\Locutor.lnk" >nul 2>&1
powershell -NoProfile -Command "Remove-Item -Force -ErrorAction SilentlyContinue (Join-Path ([Environment]::GetFolderPath('Desktop')) 'Locutor.lnk'), (Join-Path ([Environment]::GetFolderPath('Programs')) 'Locutor.lnk')"
rmdir /s /q "%~dp0.venv" >nul 2>&1
del "%~dp0Locutor.exe" >nul 2>&1
echo.
choice /c SN /n /m "  Apagar tambem configuracoes, historico e modelo baixado? [S/N]: "
if errorlevel 2 goto done
rmdir /s /q "%APPDATA%\Locutor" >nul 2>&1
rmdir /s /q "%USERPROFILE%\.cache\huggingface\hub\models--hexgrad--Kokoro-82M" >nul 2>&1
:done
echo.
echo  Pronto. Para remover de vez, apague esta pasta.
pause
