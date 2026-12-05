@echo off
cd /d "%~dp0"
if not exist .venv (
  py -m venv .venv
)
call .venv\Scripts\activate
python -m pip install --upgrade pip
pip install -r requirements.txt
echo.
echo Starting PDF & Image Data Extractor...
echo Open http://127.0.0.1:5000 in your browser.
python app.py
pause
