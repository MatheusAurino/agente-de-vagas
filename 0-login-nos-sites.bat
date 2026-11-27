@echo off
cd /d "%~dp0"
set PYTHONUTF8=1
echo Faca login nas abas que vao abrir (so precisa uma vez).
.venv\Scripts\python.exe -m agente login
pause
