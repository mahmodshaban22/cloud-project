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
echo Installing libraries (first time only, may take a few minutes)...
%PY% -m pip install -q --disable-pip-version-check --no-warn-script-location -r requirements.txt
if not exist "%USERPROFILE%\.streamlit\credentials.toml" (
  mkdir "%USERPROFILE%\.streamlit" 2>nul
  > "%USERPROFILE%\.streamlit\credentials.toml" (echo [general]& echo email = "")
)
echo Starting the dashboard - the browser will open automatically.
%PY% -m streamlit run app.py
pause
