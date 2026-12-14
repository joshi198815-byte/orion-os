@echo off
REM ============================================================
REM  VER ORION EN VIVO - doble clic
REM ------------------------------------------------------------
REM Llama al script de PowerShell que arranca la VM, espera el
REM puerto web y abre el navegador.
REM -ExecutionPolicy Bypass: el script es local del proyecto y no
REM esta firmado; sin esto Windows lo bloquea.
REM ============================================================
powershell -NoProfile -ExecutionPolicy Bypass -File "C:\ORION OS\tools\preview\VER-ORION.ps1"
