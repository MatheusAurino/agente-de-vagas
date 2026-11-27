@echo off
cd /d "%~dp0"
set PYTHONUTF8=1
echo Assistente aberto. Use Ctrl+Shift+Espaco na tela da candidatura. Deixe esta janela aberta.
.venv\Scripts\python.exe -m agente assistente
pause
