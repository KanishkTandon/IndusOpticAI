@echo off
rem Creates .venv with the OpenVINO runtime only (no PyTorch): openvino, numpy, opencv.
cd /d "%~dp0"
where uv >nul 2>nul
if %errorlevel%==0 (
    uv venv --python 3.11 .venv || goto :fail
    uv pip install --python .venv\Scripts\python.exe -r requirements-runtime.txt || goto :fail
) else (
    python -c "import sys; assert sys.version_info >= (3, 10)" 2>nul || (
        echo Python 3.10+ or uv is required. Install uv: https://docs.astral.sh/uv/
        exit /b 1
    )
    python -m venv .venv || goto :fail
    .venv\Scripts\python.exe -m pip install -r requirements-runtime.txt || goto :fail
)
echo.
echo Runtime ready. Try: run_counter.bat
exit /b 0
:fail
echo Setup failed.
exit /b 1
