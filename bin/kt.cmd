@echo off
rem kt — Windows shim for kt.py (next to this file)
where python >nul 2>nul
if %ERRORLEVEL%==0 (
  python "%~dp0kt.py" %*
) else (
  py -3 "%~dp0kt.py" %*
)
exit /b %ERRORLEVEL%
