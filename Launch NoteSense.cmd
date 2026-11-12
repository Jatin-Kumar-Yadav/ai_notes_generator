@echo off
setlocal
pushd "%~dp0" || goto :failed

if exist ".venv\Scripts\python.exe" (
    ".venv\Scripts\python.exe" -c "import sys; raise SystemExit(sys.version_info[:2] != (3, 13))" >nul 2>&1
    if not errorlevel 1 goto :local
)

py -3.13 -c "import sys" >nul 2>&1
if not errorlevel 1 goto :launcher

python -c "import sys; raise SystemExit(sys.version_info[:2] != (3, 13))" >nul 2>&1
if not errorlevel 1 goto :python

echo Install Python 3.13 from https://www.python.org/downloads/ and run this launcher again.
goto :failed

:local
".venv\Scripts\python.exe" launch_notesense.py
goto :result

:launcher
py -3.13 launch_notesense.py
goto :result

:python
python launch_notesense.py

:result
if errorlevel 1 goto :failed
popd
exit /b 0

:failed
echo.
pause
exit /b 1
