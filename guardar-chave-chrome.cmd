@echo off
rem Guarda a chave da extensao do Playwright (Chrome) que voce acabou de copiar.
cd /d "%~dp0"
".venv\Scripts\python.exe" scripts\guardar_chave.py chrome
pause
