@echo off
setlocal
if not defined MINERU_PYTHON set "MINERU_PYTHON=C:\Projects\PaperMind-Environments\mineru\Scripts\python.exe"
if not exist "%MINERU_PYTHON%" (
    echo Set MINERU_PYTHON to the existing MinerU python.exe path. 1>&2
    exit /b 1
)
"%MINERU_PYTHON%" -I -B "%~dp0pipeline.py" %*
exit /b %errorlevel%
