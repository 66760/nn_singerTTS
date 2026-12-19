@echo off
rem Debug launcher: keeps a console window so startup errors are visible.
setlocal
set "HERE=%~dp0"
if exist "%HERE%.venv\Scripts\python.exe" (set "PY=%HERE%.venv\Scripts\python.exe") else (set "PY=E:\workspace\model_workspace\nnsinger\.venv\Scripts\python.exe")
if not exist "%PY%" set "PY=python"
set "PYTHONUTF8=1"
"%PY%" "%HERE%app.py" %*
if errorlevel 1 pause
endlocal
