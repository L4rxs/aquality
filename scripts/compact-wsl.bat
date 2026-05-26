@echo off
:: Script unificado en Batch Puro para la compactación de WSL2/Docker en BlueMetrics
:: Ejecutar este archivo como ADMINISTRADOR

TITLE BlueMetrics - Compactador de Disco WSL2
cls
echo ==========================================================
echo    BlueMetrics - Compactador de Disco Virtual WSL2
echo ==========================================================
echo.
echo ESTE SCRIPT DEBE EJECUTARSE COMO ADMINISTRADOR.
echo.
echo IMPORTANTE: Por favor, asegurate de que Docker Desktop
echo esta completamente CERRADO (Quit en la barra de tareas).
echo.
pause

echo.
echo [1/3] Apagando WSL por completo...
wsl --shutdown
timeout /t 3 /nobreak >nul

echo.
echo [2/3] Generando script temporal para Diskpart...
set "TEMP_SCRIPT=%TEMP%\compact_diskpart.txt"
set "VHDX_PATH=%LOCALAPPDATA%\Docker\wsl\disk\docker_data.vhdx"

:: Escribir los comandos de diskpart en el archivo temporal
echo select vdisk file="%VHDX_PATH%" > "%TEMP_SCRIPT%"
echo attach vdisk readonly >> "%TEMP_SCRIPT%"
echo compact vdisk >> "%TEMP_SCRIPT%"
echo detach vdisk >> "%TEMP_SCRIPT%"

echo.
echo [3/3] Ejecutando compactacion de disco virtual (Diskpart)...
diskpart /s "%TEMP_SCRIPT%"

:: Limpieza del archivo temporal
if exist "%TEMP_SCRIPT%" del "%TEMP_SCRIPT%"

echo.
echo ==========================================================
echo COMPACTACION COMPLETADA CON EXITO.
echo ==========================================================
echo Ya puedes volver a abrir Docker Desktop y reiniciar el stack.
echo.
pause
