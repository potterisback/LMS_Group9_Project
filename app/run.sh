#!/usr/bin/env sh
# Start the Library Management System with demo data on http://localhost:5000
cd "$(dirname "$0")"
python3 -m pip install -q -r requirements.txt || exit 1
python3 -m flask --app lms run --port 5000
