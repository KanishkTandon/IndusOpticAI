@echo off
rem Without arguments: counts the sample video with the OpenVINO INT8 model on the CPU.
rem With arguments: passed to count_packets.py, e.g.
rem   run_counter.bat --source D:\videos\line1.mp4 --precision fp32
rem   run_counter.bat --source 0 --show
cd /d "%~dp0"
if not exist .venv\Scripts\python.exe (
    echo Run setup_runtime.bat first.
    exit /b 1
)
if "%~1"=="" (
    .venv\Scripts\python.exe count_packets.py --source sample\sample.mp4 --precision int8 --out results\run_int8
) else (
    .venv\Scripts\python.exe count_packets.py %*
)
