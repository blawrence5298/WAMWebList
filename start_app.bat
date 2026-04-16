@echo off
echo Starting WAM Lists Application...
echo.

:: Start the Flask server in a new window
start "WAM Flask Backend" cmd /c "python app.py"

:: Give the server a few seconds to start
timeout /t 3 /nobreak > nul

:: Open the browser to the local server
start "" "http://127.0.0.1:5000"

echo Application launched. Keep the backend window open while using the app.
pause
