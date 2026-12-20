@echo off
rem Instalador do painel do gabinete num computador novo. Pode rodar de novo quando quiser.
rem   instalar.bat            instala o que falta (pergunta antes de instalar programa)
rem   instalar.bat --simular  so mostra o que faria, sem mudar nada
rem A logica fica em scripts\instalar.ps1. Guia: docs\instalacao-novo-computador.md
cd /d "%~dp0"
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0scripts\instalar.ps1" %*
set "RESULTADO=%errorlevel%"
echo.
pause
exit /b %RESULTADO%
