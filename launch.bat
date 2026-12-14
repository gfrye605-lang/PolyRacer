@echo off
setlocal
pushd "%~dp0" || exit /b 1
if not exist ".venv\Scripts\python.exe" (
    echo Run setup.bat first. 1>&2
    popd
    exit /b 1
)
".venv\Scripts\python.exe" main.py %*
set "code=%ERRORLEVEL%"
popd
exit /b %code%
