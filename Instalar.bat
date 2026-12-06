@echo off
setlocal EnableExtensions EnableDelayedExpansion
chcp 65001 >nul
title Locutor - Instalar
cd /d "%~dp0"

set "VENV=%~dp0.venv"
set "VPY=%VENV%\Scripts\python.exe"
set "VPYW=%VENV%\Scripts\pythonw.exe"

if not exist "%VENV%\.instalado" goto install

rem ---------------------------------------------------------- ja instalado
echo.
echo  ==================================================
echo     LOCUTOR - ja esta instalado
echo  ==================================================
echo.
echo    [1] Abrir o Locutor
echo    [2] Recriar os atalhos (Area de Trabalho e Menu Iniciar)
echo    [3] Reinstalar do zero (mantem suas narracoes e configuracoes)
echo.
choice /c 123 /n /m "  Escolha 1, 2 ou 3: "
if errorlevel 3 goto reinstall
if errorlevel 2 goto shortcuts_only
goto run

:reinstall
echo.
echo  Removendo o ambiente antigo...
rmdir /s /q "%VENV%"
goto install

:shortcuts_only
call :shortcuts
pause
goto run

rem ---------------------------------------------------------- instalacao
:install
echo.
echo  ==================================================
echo     LOCUTOR - instalacao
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
echo  marcando "Add python.exe to PATH" e abra o Instalar.bat de novo.
goto fail

:havepython
echo  Usando o Python: %BASEPY%
echo.
echo  [1/5] Criando o ambiente do Locutor...
"%BASEPY%" -m venv "%VENV%"
if errorlevel 1 goto fail

echo  [2/5] Atualizando o pip...
"%VPY%" -m pip install --upgrade pip --disable-pip-version-check -q
if errorlevel 1 goto fail

echo  [3/5] Processador ou placa de video?
"%VPY%" app\gpu.py ask
echo.
echo  [4/5] Instalando o motor de voz Kokoro e dependencias...
"%VPY%" -m pip install -r requirements.txt --disable-pip-version-check
if errorlevel 1 goto fail

echo  [5/5] Baixando o modelo de voz...
"%VPY%" app\setup_models.py

echo ok> "%VENV%\.instalado"
"%VPY%" app\launcher_build.py >nul 2>&1
call :shortcuts
echo.
echo  ==================================================
echo     Instalacao concluida!
echo     Abra o Locutor pelo atalho na Area de Trabalho.
echo  ==================================================
timeout /t 4 >nul

:run
if not exist "%VPYW%" (
  del "%VENV%\.instalado" >nul 2>&1
  echo  Ambiente incompleto. Abra o Instalar.bat de novo para reinstalar.
  goto fail
)
if exist "%~dp0Locutor.exe" (
  start "" "%~dp0Locutor.exe"
) else (
  start "" "%VPYW%" "%~dp0app\main.py"
)
exit /b 0

rem ---------------------------------------------------------- funcoes
:shortcuts
echo.
echo  Criando os atalhos...
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0tools\criar_atalhos.ps1"
if errorlevel 1 echo  [AVISO] Nao consegui criar os atalhos. Use o Locutor.exe desta pasta.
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
