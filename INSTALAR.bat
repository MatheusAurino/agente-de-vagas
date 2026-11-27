@echo off
cd /d "%~dp0"
title Instalador do Agente de Vagas
echo ==== Instalador do Agente de Vagas ====
echo.
where python >nul 2>nul
if errorlevel 1 (
  echo Python nao encontrado.
  echo Instale o Python 3.12 em https://www.python.org/downloads/
  echo IMPORTANTE: na primeira tela do instalador marque "Add python.exe to PATH".
  echo Depois rode este INSTALAR.bat de novo.
  pause
  exit /b
)
echo [1/4] Criando ambiente...
if not exist .venv python -m venv .venv
echo [2/4] Instalando bibliotecas, pode levar alguns minutos...
.venv\Scripts\python.exe -m pip install -q --upgrade pip
.venv\Scripts\python.exe -m pip install -q -r requirements.txt
if errorlevel 1 (
  echo Deu erro na instalacao. Tire um print desta janela.
  pause
  exit /b
)
if not exist config.yaml copy config.example.yaml config.yaml >nul
echo [3/4] Navegador...
if exist "%ProgramFiles%\Google\Chrome\Application\chrome.exe" goto chromeok
if exist "%ProgramFiles(x86)%\Google\Chrome\Application\chrome.exe" goto chromeok
if exist "%LocalAppData%\Google\Chrome\Application\chrome.exe" goto chromeok
echo Google Chrome nao encontrado: baixando um navegador proprio pro agente...
.venv\Scripts\python.exe -m playwright install chromium
.venv\Scripts\python.exe -c "p='config.yaml';s=open(p,encoding='utf-8').read();open(p,'w',encoding='utf-8').write(s.replace('  canal: chrome','  # canal: chrome'))"
:chromeok
echo [4/4] Chave da IA - Gemini, gratis...
if exist .env goto temchave
echo.
echo Crie uma chave GRATIS, sem cartao, em: https://aistudio.google.com/apikey
echo   Entre com sua conta Google e clique em "Create API key".
start "" https://aistudio.google.com/apikey
echo.
:pedirchave
set "CHAVE="
set /p CHAVE=Cole a chave aqui e aperte Enter: 
if "%CHAVE%"=="" goto pedirchave
>.env echo GEMINI_API_KEY=%CHAVE%
:temchave
echo.
echo ==== Instalado! ====
echo Proximos passos:
echo   1. Coloque seu curriculo nesta pasta com o nome curriculo.pdf
echo   2. Rode 6-gerar-perfil-do-curriculo.bat e complete o perfil.md e o respostas.yaml
echo   3. Rode 0-login-nos-sites.bat - LinkedIn e Gupy
echo   4. Rode 1-buscar-vagas.bat e depois 2-abrir-painel.bat
echo Guia completo: COMO-USAR.md
pause
