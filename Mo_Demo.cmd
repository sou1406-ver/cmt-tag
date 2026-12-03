@echo off
setlocal
cd /d "%~dp0"
set "demo_python=py -3"
if exist ".venv\Scripts\python.exe" set demo_python=".venv\Scripts\python.exe"

set "demo_args="
if exist "outputs\06_Du_lieu_cuoi_V2\manifest.json" set demo_args=--train-dir "outputs\06_Du_lieu_cuoi_V2"
if defined demo_args if exist "outputs\07_Mo_hinh_cuoi_V2\bert_modal_trained.json" set demo_args=%demo_args% --bert-receipt "outputs\07_Mo_hinh_cuoi_V2\bert_modal_trained.json"

%demo_python% -B -m src.web_demo %demo_args% --open
if errorlevel 1 pause
