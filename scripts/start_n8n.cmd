@echo off
rem Starts n8n locally at http://localhost:5678 (keep this window open while you want schedules to run)
rem NODES_EXCLUDE=[] re-enables the Execute Command node (disabled by default in n8n 2.x).
set PATH=%APPDATA%\npm;%ProgramFiles%\nodejs;%PATH%
set NODES_EXCLUDE=[]
set GENERIC_TIMEZONE=America/New_York
set N8N_DIAGNOSTICS_ENABLED=false
n8n start
