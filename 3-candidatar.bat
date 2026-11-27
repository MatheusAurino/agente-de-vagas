@echo off
cd /d "%~dp0"
set PYTHONUTF8=1
echo Candidatura assistida nas vagas aprovadas. Voce revisa e clica em Enviar.
.venv\Scripts\python.exe -m agente aplicar
pause
