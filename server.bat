@echo off
chcp 65001 >nul
cd /d D:\Agent\pushwork\project_report_scorer_cloud

if "%1"=="start" goto start
if "%1"=="stop" goto stop
if "%1"=="restart" goto restart
echo Usage: server.bat [start^|stop^|restart]
goto :eof

:stop
echo Stopping server...
for /f "tokens=5" %%a in ('netstat -ano ^| findstr :9666 ^| findstr LISTEN') do taskkill /F /PID %%a >nul 2>&1
echo Server stopped.
goto :eof

:start
echo Starting server on http://localhost:9666
start "uvicorn" D:\DEV\envs\ai-agent\python.exe -m uvicorn app.main:app --host 0.0.0.0 --port 9666
timeout /t 3 >nul
echo Server started on http://localhost:9666
goto :eof

:restart
call :stop
timeout /t 2 >nul
call :start
goto :eof
