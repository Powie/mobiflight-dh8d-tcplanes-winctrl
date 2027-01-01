@echo off
rem Startet die DH8D-Infoseite auf dem WinCtrl MCDU. MobiFlight muss laufen. Beenden: Strg+C
set "MF="
for /f "usebackq delims=" %%P in (`powershell -NoProfile -Command "(Get-Process MFConnector -ErrorAction SilentlyContinue | Select-Object -First 1).Path | Split-Path"`) do set "MF=%%P"
if not defined MF (
  echo MobiFlight laeuft nicht. Bitte zuerst MobiFlight starten.
  pause
  exit /b 1
)
set "PY="
for /d %%D in ("%MF%\Python\*") do if exist "%%D\python.exe" set "PY=%%D\python.exe"
if not defined PY for /d %%D in ("%LOCALAPPDATA%\MobiFlight\MobiFlight Connector\Python\*") do if exist "%%D\python.exe" set "PY=%%D\python.exe"
if not defined PY (
  echo Das Python von MobiFlight wurde nicht gefunden.
  pause
  exit /b 1
)
"%PY%" "%~dp0dh8d_winwing_cdu.py" %*
pause
