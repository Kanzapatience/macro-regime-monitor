@echo off
rem Called by the n8n "Macro monitor - weekly" workflow. Prints one JSON object to stdout.
cd /d "%~dp0.."
"%USERPROFILE%\.venvs\macro-regime\Scripts\python.exe" -m src.monitor weekly 2>>"%~dp0..\data\monitor.log"
