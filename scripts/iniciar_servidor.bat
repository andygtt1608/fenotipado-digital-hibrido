@echo off
REM Servidor de Fenotipado Digital (solo escucha en 127.0.0.1)
cd /d "%~dp0.."
if exist .venv\Scripts\activate.bat call .venv\Scripts\activate.bat
python -m server.run
pause
