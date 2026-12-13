@echo off
setlocal
cd /d "%~dp0"
if not exist "python\python.exe" (
  echo DTXify: the python folder is missing. Please extract the whole zip first.
  pause
  exit /b 1
)
set "PYTHONHOME="
set "PYTHONPATH="
set "PYTHONNOUSERSITE=1"
set "PYTHONDONTWRITEBYTECODE=1"
set "HF_HOME=%~dp0models\huggingface"
set "HF_HUB_OFFLINE=1"
set "TRANSFORMERS_OFFLINE=1"
set "TORCH_HOME=%~dp0models\torch"
"python\python.exe" gui.py
echo.
pause
