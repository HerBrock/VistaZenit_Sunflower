@echo off
setlocal
cd /d "%~dp0"
chcp 65001 >nul
set "PYTHONUTF8=1"
set "PYTHONIOENCODING=utf-8:replace"
title Vista Zenit - Verificacion
if not exist ".venv\Scripts\python.exe" goto sin_instalar
echo Verificando la instalacion con un ortomosaico de prueba...
echo.
".venv\Scripts\python.exe" tests\prueba_sintetica.py "%TEMP%\vistazenit_prueba"
if errorlevel 1 goto fallo
echo.
echo ==========================================================
echo    TODO FUNCIONA CORRECTAMENTE
echo    Ya puede usar 3_DETECTAR.bat
echo ==========================================================
pause
exit /b 0

:sin_instalar
echo Primero haga doble clic en 1_INSTALAR.bat
pause
exit /b 1

:fallo
echo.
echo LA VERIFICACION FALLO. Envie una captura de esta ventana al equipo de Vista Zenit.
pause
exit /b 1
