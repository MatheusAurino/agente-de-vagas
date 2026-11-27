@echo off
cd /d "%~dp0"
set PYTHONUTF8=1
echo Lendo suas candidaturas na Gupy e no LinkedIn (o navegador vai abrir, nao feche)...
.venv\Scripts\python.exe -m agente andamento
echo.
echo Veja na aba Candidaturas do painel (2-abrir-painel.bat).
pause
