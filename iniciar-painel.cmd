@echo off
rem Sobe o painel do gabinete em http://127.0.0.1:8780 (FastAPI + build do front-end).
cd /d "%~dp0"

if not exist ".venv\Scripts\python.exe" (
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

if not exist "frontend\dist\index.html" (
  echo Compilando o front-end pela primeira vez...
  call "C:\Program Files\nodejs\npm.cmd" --prefix frontend run build
  if errorlevel 1 (
    echo Falha ao compilar o front-end.
    pause
    exit /b 1
  )
)

start "" http://127.0.0.1:8780
".venv\Scripts\python.exe" main.py
