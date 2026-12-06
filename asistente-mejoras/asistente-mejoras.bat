@echo off
rem ----------------------------------------------------------------------------
rem Lanzador del asistente de mejoras para Windows: sirve desde cualquier
rem terminal (cmd o PowerShell) y desde cualquier carpeta, sin abrir VS Code.
rem
rem   asistente-mejoras.bat --analizar
rem   (para usarlo desde cualquier sitio, añade esta carpeta al PATH)
rem
rem Los argumentos se pasan tal cual al programa. La primera vez crea el entorno
rem virtual (.venv) e instala las dependencias.
rem ----------------------------------------------------------------------------
setlocal
set "RAIZ=%~dp0"
set "PYTHON_VENV=%RAIZ%.venv\Scripts\python.exe"

if not exist "%PYTHON_VENV%" (
  echo Primera ejecucion: creo el entorno virtual en "%RAIZ%.venv" ... 1>&2
  python -m venv "%RAIZ%.venv" || (echo No encuentro Python en el PATH. 1>&2 & exit /b 1)
  "%RAIZ%.venv\Scripts\pip.exe" install --quiet -r "%RAIZ%requirements.txt" || exit /b 1
)

"%PYTHON_VENV%" "%RAIZ%asistente\aplicacion.py" %*
exit /b %ERRORLEVEL%
