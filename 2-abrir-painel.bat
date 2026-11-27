@echo off
cd /d "%~dp0"
set PYTHONUTF8=1
echo Abrindo o painel no navegador. Deixe esta janela aberta enquanto usa.
.venv\Scripts\python.exe -m agente painel
pause
