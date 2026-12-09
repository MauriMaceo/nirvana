@echo off
REM Lanzador de Artificial Nirvana para Windows.
cd /d "%USERPROFILE%\madison" 2>nul
if errorlevel 1 cd /d "%~dp0\.."
if exist ".venv\Scripts\activate.bat" call ".venv\Scripts\activate.bat"
set PYTHONPATH=src
python -m artificial_nirvana %*
