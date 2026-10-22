@echo off
REM Panel del investigador: solo accesible desde esta PC
cd /d "%~dp0.."
if exist .venv\Scripts\activate.bat call .venv\Scripts\activate.bat
python -m streamlit run researcher_dashboard.py --server.address 127.0.0.1 --server.port 8501
pause
