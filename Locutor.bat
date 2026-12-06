@echo off
setlocal EnableExtensions EnableDelayedExpansion
title Locutor
cd /d "%~dp0"

set "VENV=%~dp0.venv"
set "VPY=%VENV%\Scripts\python.exe"
set "VPYW=%VENV%\Scripts\pythonw.exe"

if exist "%VENV%\.instalado" goto run

echo.
echo  ==================================================
echo     LOCUTOR - primeira instalacao
echo     Isso so acontece uma vez. Pode levar uns minutos.
echo  ==================================================
echo.

call :findpython
if defined BASEPY goto havepython

echo  Python 3.10, 3.11 ou 3.12 nao encontrado.
echo  Instalando o Python 3.12 pelo winget...
echo.
winget install -e --id Python.Python.3.12 --scope user --accept-package-agreements --accept-source-agreements
call :findpython
if defined BASEPY goto havepython
echo.
echo  [ERRO] Nao consegui instalar o Python automaticamente.
echo  Instale o Python 3.12 em https://www.python.org/downloads/
echo  marcando "Add python.exe to PATH" e abra o Locutor de novo.
goto fail

:havepython
echo  Usando o Python: %BASEPY%
echo.
echo  [1/4] Criando o ambiente do Locutor...
"%BASEPY%" -m venv "%VENV%"
if errorlevel 1 goto fail

echo  [2/4] Atualizando o pip...
"%VPY%" -m pip install --upgrade pip --disable-pip-version-check -q
if errorlevel 1 goto fail

echo  [3/4] Processador ou placa de video?
"%VPY%" app\gpu.py ask
echo.
echo  Instalando o motor de voz Kokoro e dependencias...
"%VPY%" -m pip install -r requirements.txt --disable-pip-version-check
if errorlevel 1 goto fail

echo  [4/4] Baixando o modelo de voz...
"%VPY%" app\setup_models.py

echo ok> "%VENV%\.instalado"
"%VPY%" app\launcher_build.py >nul 2>&1
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0tools\criar_atalhos.ps1" >nul 2>&1
echo.
echo  Instalacao concluida! Criei atalhos na Area de Trabalho e no Menu Iniciar.
echo  Abrindo o Locutor...
timeout /t 2 >nul

:run
if not exist "%VPYW%" (
  del "%VENV%\.instalado" >nul 2>&1
  echo  Ambiente incompleto. Rode o Locutor.bat de novo para reinstalar.
  goto fail
)
if exist "%~dp0Locutor.exe" (
  start "" "%~dp0Locutor.exe"
) else (
  start "" "%VPYW%" "%~dp0app\main.py"
)
exit /b 0

:findpython
set "BASEPY="
for %%V in (3.12 3.11 3.10) do (
  if not defined BASEPY (
    py -%%V -c "import sys" >nul 2>&1
    if not errorlevel 1 (
      for /f "usebackq delims=" %%P in (`py -%%V -c "import sys; print(sys.executable)"`) do set "BASEPY=%%P"
    )
  )
)
if defined BASEPY exit /b 0
for %%D in ("%LOCALAPPDATA%\Programs\Python\Python312" "%LOCALAPPDATA%\Programs\Python\Python311" "%LOCALAPPDATA%\Programs\Python\Python310" "%ProgramFiles%\Python312" "%ProgramFiles%\Python311" "%ProgramFiles%\Python310") do (
  if not defined BASEPY if exist "%%~D\python.exe" set "BASEPY=%%~D\python.exe"
)
exit /b 0

:fail
echo.
echo  Algo deu errado. Tire um print desta janela para pedir ajuda.
pause
exit /b 1
