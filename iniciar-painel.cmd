@echo off
cd /d "%~dp0"
start "" http://127.0.0.1:8780
"C:\Program Files\nodejs\node.exe" app\server.js
