@echo off
cd /d "%~dp0"
set PYTHONUTF8=1
echo Buscando vagas (Gupy + LinkedIn) e dando nota com IA...
.venv\Scripts\python.exe -m agente buscar --fonte gupy --fonte linkedin
echo.
echo Pronto. Abra o painel com 2-abrir-painel.bat
pause
