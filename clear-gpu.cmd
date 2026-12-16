@echo off
setlocal
cd /d "%~dp0backend"
where uv >nul 2>nul || (echo Install uv and reopen the terminal. & exit /b 1)
where ffmpeg >nul 2>nul || (echo Install FFmpeg and reopen the terminal. & exit /b 1)
set "PY=output\clear-env\Scripts\python.exe"
if not exist "%PY%" (
  uv venv --python 3.12 output\clear-env || exit /b 1
)
uv pip install --python "%PY%" torch==2.10.0 torchvision==0.25.0 --torch-backend cu128 -r clear_lab\requirements.txt || exit /b 1
"%PY%" -c "import torch; print('GPU:',torch.cuda.get_device_name(0) if torch.cuda.is_available() else 'unavailable, using CPU')"
echo iShuttle Reality View  http://127.0.0.1:8765
"%PY%" -m uvicorn clear_lab.server:app --host 127.0.0.1 --port 8765
