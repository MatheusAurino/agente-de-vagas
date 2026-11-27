@echo off
cd /d "%~dp0"
set PYTHONUTF8=1
if not exist curriculo.pdf (
  echo Coloque seu curriculo nesta pasta com o nome curriculo.pdf e rode de novo.
  pause
  exit /b
)
.venv\Scripts\python.exe -m agente perfil
echo.
echo Abrindo o perfil.md pra voce completar o que ficou como PREENCHER...
start "" notepad perfil.md
pause
