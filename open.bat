@echo off
cd /d "%~dp0"
py -m pip install . || goto bad
start "" pyw -m shipmyapp window
exit /b 0
:bad
pause
