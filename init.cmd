@echo off
rem init — clean stale kt links from older clones, then run bin/kt
where python >nul 2>nul
if %ERRORLEVEL%==0 (
  python "%~dp0bin\kt.py" init %*
) else (
  py -3 "%~dp0bin\kt.py" init %*
)
exit /b %ERRORLEVEL%
