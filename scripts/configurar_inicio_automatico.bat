@echo off
REM ============================================================
REM Configura en el Programador de tareas de Windows:
REM   1. Arranque del servidor al iniciar sesión en Windows.
REM   2. Respaldo verificado todos los días a las 23:30.
REM Ejecútalo una sola vez (doble clic). Para quitarlo:
REM   quitar_inicio_automatico.bat
REM ============================================================
cd /d "%~dp0.."
if not exist backups mkdir backups

schtasks /Create /TN "Fenotipado Digital - Servidor" /TR "\"%~dp0iniciar_servidor.bat\"" /SC ONLOGON /F
schtasks /Create /TN "Fenotipado Digital - Respaldo diario" /TR "\"%~dp0respaldar_servidor.bat\"" /SC DAILY /ST 23:30 /F

echo.
echo Listo. El servidor se abrira solo al iniciar sesion en Windows
echo y se hara un respaldo diario a las 23:30 (registro en backups\respaldos.log).
echo Tailscale ya arranca solo con Windows; el Funnel queda configurado.
pause
