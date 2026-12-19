@echo off
rem nn_singerTTS lightweight client launcher (no console window)
setlocal
set "HERE=%~dp0"
if exist "%HERE%.venv\Scripts\pythonw.exe" (set "PYW=%HERE%.venv\Scripts\pythonw.exe") else (set "PYW=E:\workspace\model_workspace\nnsinger\.venv\Scripts\pythonw.exe")
if exist "%PYW%" goto launch
for %%P in (pythonw.exe) do set "PYW=%%~$PATH:P"
if defined PYW goto launch
echo [nn_singerTTS] No Python environment with PySide6 was found.
echo Expected: E:\workspace\model_workspace\nnsinger\.venv\Scripts\pythonw.exe
echo Edit start_client.cmd and set PYW to your pythonw.exe path, or run start_client_debug.cmd.
pause
exit /b 1
:launch
set "PYTHONUTF8=1"
start "" "%PYW%" "%HERE%app.py" %*
endlocal
