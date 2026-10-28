@echo off
REM Respaldo verificado de la base del servidor y de los archivos recibidos
cd /d "%~dp0.."
if not exist backups mkdir backups
if exist .venv\Scripts\activate.bat call .venv\Scripts\activate.bat
python -m server.manage backup >> backups\respaldos.log 2>&1
