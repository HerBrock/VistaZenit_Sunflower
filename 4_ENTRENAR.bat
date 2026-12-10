@echo off
setlocal
cd /d "%~dp0"
chcp 65001 >nul
set "PYTHONUTF8=1"
set "PYTHONIOENCODING=utf-8:replace"
title Vista Zenit - Entrenar modelo
if not exist ".venv\Scripts\python.exe" goto sin_instalar
".venv\Scripts\python.exe" scripts\asistente_entrenamiento.py
echo.
pause
exit /b 0
:sin_instalar
echo Primero haga doble clic en 1_INSTALAR.bat
pause
exit /b 1
