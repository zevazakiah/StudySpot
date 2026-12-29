@echo off
setlocal
cd /d "%~dp0StudySpot_Phase2_Rev"
if errorlevel 1 (
 echo Could not open StudySpot_Phase2_Rev.
 exit /b 1
)
if not exist ".venv\Scripts\python.exe" (
 echo Creating a local virtual environment...
 py -3.11 -m venv .venv
 if errorlevel 1 (
  py -m venv .venv
  if errorlevel 1 (
   echo Python is missing. Install Python 3.11+ and retry.
   exit /b 1
  )
 )
)
echo Installing requirements...
".venv\Scripts\python.exe" -m pip install -r requirements.txt
if errorlevel 1 (
 echo Dependency installation failed.
 exit /b 1
)
echo.
echo Open http://127.0.0.1:8000/ in your web browser
echo Press Ctrl+C to stop.
".venv\Scripts\python.exe" -m uvicorn app.main:app --host 127.0.0.1 --port 8000
endlocal
