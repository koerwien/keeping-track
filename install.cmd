@echo off
rem install — clean stale kt links from older clones, then run bin/kt
where python >nul 2>nul
if %ERRORLEVEL%==0 (
  python "%~dp0bin\kt.py" install %*
) else (
  py -3 "%~dp0bin\kt.py" install %*
)
exit /b %ERRORLEVEL%
