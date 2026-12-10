@echo off
REM Lanzador de Nirvana para Windows.
REM Funciona dentro del repositorio y como copia en el PATH del usuario.
cd /d "%~dp0\.." 2>nul
if not exist "pyproject.toml" cd /d "%USERPROFILE%\nirvana" 2>nul
if exist ".venv\Scripts\activate.bat" call ".venv\Scripts\activate.bat"
set PYTHONPATH=src
python -m nirvana %*
