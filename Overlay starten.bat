@echo off
rem Startet das Tarkov Map Overlay. Beim ersten Start wird die Python-Umgebung eingerichtet.
cd /d "%~dp0"
if not exist ".venv\Scripts\pythonw.exe" (
    echo Richte Python-Umgebung ein ...
    python -m venv .venv || (echo Python 3 wurde nicht gefunden. & pause & exit /b 1)
    ".venv\Scripts\python.exe" -m pip install --disable-pip-version-check -r requirements.txt || (pause & exit /b 1)
)
start "" ".venv\Scripts\pythonw.exe" main.py
