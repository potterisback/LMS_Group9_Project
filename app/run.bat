@echo off
REM Start the Library Management System with demo data on http://localhost:5000
cd /d "%~dp0"
python -m pip install -q -r requirements.txt || exit /b 1
python -m flask --app lms run --port 5000
