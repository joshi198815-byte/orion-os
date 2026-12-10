@echo off
rem ORION OS - misma suite que run-checks.sh, en cmd.exe.
rem La salida completa va a build\logs\checks.log; a stdout sale UNA linea RESULT.
rem Sale 0 solo si pytest y validate_repo salen 0.
rem Sin bloques "if ( ... )": un parentesis literal en el texto los cierra antes
rem de tiempo y cmd falla con "No se esperaba - en este momento". Se usa goto.
setlocal enabledelayedexpansion
cd /d "%~dp0\..\.."
if not exist "build\logs" mkdir "build\logs"
set "LOG=build\logs\checks.log"
break > "%LOG%"

where python >nul 2>&1
if errorlevel 1 goto nopython

python -m pytest --tb=short >> "%LOG%" 2>&1
set "RCP=%ERRORLEVEL%"
python tools\testing\validate_repo.py >> "%LOG%" 2>&1
set "RCV=%ERRORLEVEL%"

rem Resumen real de pytest: "32 passed, 9 skipped, ... in 3.4s" o "3 failed, 32 passed, ... in 1.0s".
rem El patron exige " in <tiempo>s" para no matchear texto de un test que cite
rem un conteo (la salida completa va al log, sin -q).
set "PYLINE=sin resumen"
for /f "usebackq delims=" %%L in (`findstr /R /C:"[0-9][0-9]* passed.* in [0-9.]*s" "%LOG%"`) do set "PYLINE=%%L"
if not "%PYLINE%"=="sin resumen" goto validline
for /f "usebackq delims=" %%L in (`findstr /R /C:"[0-9][0-9]* failed.* in [0-9.]*s" "%LOG%"`) do set "PYLINE=%%L"

:validline
set "VLINE=sin resumen"
for /f "usebackq delims=" %%L in (`findstr /B /C:"RESUMEN " "%LOG%"`) do set "VLINE=%%L"

if not "%RCP%"=="0" goto fail
if not "%RCV%"=="0" goto fail
echo RESULT: PASS - pytest rc=%RCP% - %PYLINE% - validate_repo rc=%RCV% - %VLINE%
exit /b 0

:fail
echo RESULT: FAIL - pytest rc=%RCP% - validate_repo rc=%RCV% - log: %LOG%
findstr /B /C:"FAILED " /C:"ERROR " "%LOG%"
exit /b 1

:nopython
echo RESULT: FAIL - no hay python en PATH
exit /b 2
