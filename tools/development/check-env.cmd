@echo off
rem ORION OS - check-env.cmd
rem Ejecuta el diagnostico de entorno (solo lectura, no instala software).
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0check-env.ps1"
exit /b %ERRORLEVEL%
