@echo off
setlocal
cd /d "%~dp0"
chcp 65001 >nul
set "PYTHONUTF8=1"
set "PYTHONIOENCODING=utf-8:replace"
title Vista Zenit - Deteccion de plantas
if not exist ".venv\Scripts\python.exe" goto sin_instalar

echo ==========================================================
echo    VISTA ZENIT - DETECCION DE PLANTAS DE GIRASOL
echo ==========================================================
echo.
echo Arrastre a esta ventana el archivo del ortomosaico (.tif)
echo y presione Enter:
set "RASTER="
set /p "RASTER=> "
if not defined RASTER goto sin_archivo
set "RASTER=%RASTER:"=%"
if not exist "%RASTER%" goto no_existe

echo.
echo OPCIONAL: si tiene el poligono de superficie efectiva (.shp o .gpkg)
echo arrastrelo aqui para calcular la densidad. Si no, solo presione Enter:
set "SUP="
set /p "SUP=> "
if defined SUP set "SUP=%SUP:"=%"

rem ---- Modelo: el que este en la carpeta modelos ----
set "MODELO="
for %%f in ("%~dp0modelos\*.onnx" "%~dp0modelos\*.pth") do set "MODELO=%%~ff"
if defined MODELO goto modelo_ok
set "MODELO=exg"
echo.
echo AVISO: no hay ningun modelo en la carpeta "modelos".
echo Se usara el detector basico sin inteligencia artificial,
echo que sirve solo para probar el funcionamiento.
:modelo_ok

for %%F in ("%RASTER%") do set "NOMBRE=%%~nF"
set "SALIDA=%~dp0resultados\%NOMBRE%"
echo.
echo Ortomosaico: %RASTER%
echo Modelo:      %MODELO%
echo Resultados:  %SALIDA%
echo.
echo Procesando... puede tardar desde minutos hasta horas segun el tamano.
echo Si se corta, vuelva a abrir 3_DETECTAR.bat con el mismo archivo y continua donde quedo.
echo.

if defined SUP goto con_superficie
".venv\Scripts\python.exe" scripts\detectar.py --raster "%RASTER%" --modelo "%MODELO%" --salida "%SALIDA%"
goto despues
:con_superficie
".venv\Scripts\python.exe" scripts\detectar.py --raster "%RASTER%" --modelo "%MODELO%" --salida "%SALIDA%" --superficie "%SUP%"
:despues
if errorlevel 1 goto fallo

echo.
echo ==========================================================
echo    LISTO. Se abre la carpeta con los resultados.
echo    Para verlos en QGIS arrastre el archivo plantas.gpkg
echo ==========================================================
explorer "%SALIDA%"
pause
exit /b 0

:sin_instalar
echo Primero haga doble clic en 1_INSTALAR.bat
pause
exit /b 1
:sin_archivo
echo No se indico ningun archivo.
pause
exit /b 1
:no_existe
echo No se encuentra el archivo: %RASTER%
pause
exit /b 1
:fallo
echo.
echo OCURRIO UN ERROR. Envie una captura de esta ventana al equipo de Vista Zenit.
pause
exit /b 1
