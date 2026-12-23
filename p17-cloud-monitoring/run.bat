@echo off
cd /d "%~dp0"
echo ==== P17 Cloud Monitoring Dashboard ====
set PY=
where py >nul 2>nul && set PY=py
if not defined PY (where python >nul 2>nul && set PY=python)
if not defined PY (
  echo Python is not installed. Install it from https://www.python.org/downloads/ and tick "Add Python to PATH".
  pause
  exit /b 1
)
%PY% --version
rem Install the libraries only once. The file .deps_ok marks that they are installed.
if exist ".deps_ok" goto run
echo Installing libraries - first time only, this can take 5-10 minutes. Do not close this window...
%PY% -m pip install --disable-pip-version-check --no-warn-script-location -r requirements.txt
if errorlevel 1 (
  echo Installing the libraries failed. Check the internet connection and run this file again.
  pause
  exit /b 1
)
echo ok> ".deps_ok"
:run
if not exist "%USERPROFILE%\.streamlit\credentials.toml" (
  mkdir "%USERPROFILE%\.streamlit" 2>nul
  > "%USERPROFILE%\.streamlit\credentials.toml" (echo [general]& echo email = "")
)
echo Starting the dashboard - the browser will open automatically in a few seconds.
%PY% -m streamlit run app.py --server.fileWatcherType none --browser.gatherUsageStats false
pause
