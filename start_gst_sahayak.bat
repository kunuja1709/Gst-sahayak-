@echo off
REM Double-click (or run from cmd) to launch GST Sahayak
call "%~dp0.venv\Scripts\activate.bat"
gst-sahayak start
pause
