@echo off
rem Sobe o painel do gabinete em http://127.0.0.1:8780 (FastAPI + build do front-end).
rem Ordem: confere a porta, recompila o front-end se algum fonte mudou, sobe o servidor
rem e so abre o navegador depois que /api/saude responder (scripts\iniciar_painel.py).
cd /d "%~dp0"
set "PY=.venv\Scripts\python.exe"

if not exist "%PY%" (
  echo Falta o ambiente Python. Rode uma vez, nesta pasta:
  echo   "%LOCALAPPDATA%\Programs\Python\Python313\python.exe" -m venv .venv
  echo   .venv\Scripts\python.exe -m pip install -r requirements.txt
  pause
  exit /b 1
)

if not exist "frontend\node_modules" (
  echo Faltam as dependencias do front-end. Rode uma vez, nesta pasta:
  echo   "C:\Program Files\nodejs\npm.cmd" --prefix frontend ci
  pause
  exit /b 1
)

rem Porta 8780 ja em uso: outro painel aberto. Para aqui, sem abrir o navegador.
"%PY%" scripts\iniciar_painel.py porta
if errorlevel 1 (
  pause
  exit /b 1
)

"%PY%" scripts\iniciar_painel.py precisa-compilar
if errorlevel 1 (
  echo Compilando o front-end...
  call "C:\Program Files\nodejs\npm.cmd" --prefix frontend run build
  if errorlevel 1 (
    echo Falha ao compilar o front-end.
    pause
    exit /b 1
  )
)

rem Em segundo plano: espera o painel responder e entao abre o navegador.
start "" /b "%PY%" scripts\iniciar_painel.py abrir-quando-pronto
"%PY%" main.py
