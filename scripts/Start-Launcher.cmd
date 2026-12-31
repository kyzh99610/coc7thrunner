@echo off
rem Opens the launcher from this source folder. Players use the built program instead.
setlocal
set "ROOT=%~dp0.."
set "PYTHONPATH=%ROOT%\src"
if not exist "%ROOT%\.venv\Scripts\pythonw.exe" (
  echo Python is not set up here yet. See docs\development.md.
  pause
  exit /b 1
)
start "" "%ROOT%\.venv\Scripts\pythonw.exe" -m coc_runner.launcher
