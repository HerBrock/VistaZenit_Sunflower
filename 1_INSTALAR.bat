@echo off
setlocal
cd /d "%~dp0"
chcp 65001 >nul
set "PYTHONUTF8=1"
set "PYTHONIOENCODING=utf-8:replace"
title Vista Zenit - Instalacion
echo ==========================================================
echo    VISTA ZENIT - INSTALACION
echo    Solo hace falta la primera vez, o al recibir una version nueva.
echo    Tarda entre 15 y 40 minutos y descarga unos 4 GB.
echo    No cierre esta ventana hasta que diga INSTALACION TERMINADA.
echo ==========================================================
echo.

rem ---- 1. Buscar Python 3.12 ----
set "PY="
for /f "delims=" %%i in ('py -3.12 -c "import sys;print(sys.executable)" 2^>nul') do set "PY=%%i"
if defined PY goto python_ok
if exist "%LOCALAPPDATA%\Programs\Python\Python312\python.exe" set "PY=%LOCALAPPDATA%\Programs\Python\Python312\python.exe"
if defined PY goto python_ok

echo [1/5] Python 3.12 no esta instalado. Instalandolo automaticamente...
winget install -e --id Python.Python.3.12 --scope user --accept-package-agreements --accept-source-agreements
if exist "%LOCALAPPDATA%\Programs\Python\Python312\python.exe" set "PY=%LOCALAPPDATA%\Programs\Python\Python312\python.exe"
if defined PY goto python_ok
echo.
echo ERROR: no se pudo instalar Python automaticamente.
echo Instalelo a mano siguiendo el paso 3 de la guia README
echo y luego vuelva a hacer doble clic en 1_INSTALAR.bat
goto fin_error

:python_ok
echo [1/5] Python encontrado: %PY%

rem ---- 2. Entorno propio de la aplicacion (carpeta .venv) ----
if exist ".venv\Scripts\python.exe" goto venv_ok
echo [2/5] Creando el entorno de la aplicacion...
"%PY%" -m venv .venv
if errorlevel 1 goto error_general
:venv_ok
set "VPY=%~dp0.venv\Scripts\python.exe"
"%VPY%" -m pip install --upgrade pip --quiet

rem ---- 3. PyTorch: version para placa NVIDIA si existe, si no para procesador ----
set "TORCH_URL=https://download.pytorch.org/whl/cpu"
where nvidia-smi >nul 2>&1
if not errorlevel 1 set "TORCH_URL=https://download.pytorch.org/whl/cu126"
echo [3/5] Instalando el motor de inteligencia artificial (la parte mas larga)...
"%VPY%" -m pip install torch torchvision --index-url %TORCH_URL%
if errorlevel 1 goto error_general

rem ---- 4. Resto de los componentes ----
echo [4/5] Instalando el resto de los componentes...
"%VPY%" -m pip install -r requirements.txt
if errorlevel 1 goto error_general

echo.
echo [5/5] Descargando los pesos base del modelo RF-DETR Small (unos 100 MB)...
"%VPY%" -c "import sys;sys.path.insert(0,'.');import vz;from rfdetr import RFDETRSmall;RFDETRSmall();print('Pesos base listos en la carpeta pesos_base')"
if errorlevel 1 goto error_general

echo.
"%VPY%" -c "import torch;print('Placa de video:', torch.cuda.get_device_name(0) if torch.cuda.is_available() else 'NO DETECTADA - se usara el procesador, sera mas lento')"
echo.
echo ==========================================================
echo    INSTALACION TERMINADA
echo    Siguiente paso: doble clic en 2_VERIFICAR.bat
echo ==========================================================
pause
exit /b 0

:error_general
echo.
echo ERROR durante la instalacion. Revise que haya conexion a internet
echo y vuelva a ejecutar 1_INSTALAR.bat. Si se repite, envie una captura
echo de esta ventana al equipo de Vista Zenit.
:fin_error
pause
exit /b 1
