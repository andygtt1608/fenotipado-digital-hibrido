@echo off
REM Elimina las tareas programadas de Fenotipado Digital
schtasks /Delete /TN "Fenotipado Digital - Servidor" /F
schtasks /Delete /TN "Fenotipado Digital - Respaldo diario" /F
pause
