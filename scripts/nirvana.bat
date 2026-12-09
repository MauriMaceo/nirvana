@echo off
REM Lanzador de Artificial Nirvana para Windows.
cd /d "%~dp0\.." 2>nul
if exist ".venv\Scripts\activate.bat" call ".venv\Scripts\activate.bat"
set PYTHONPATH=src
python -m artificial_nirvana %*
