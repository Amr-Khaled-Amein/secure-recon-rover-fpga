@echo off
rem ==========================================================================
rem chipmap.bat : refresh the "Chip map" tab of docs\hardware-explorer.html
rem               from the latest routed checkpoints.
rem
rem   scripts\chipmap.bat
rem
rem Run it after synthesis (scripts\run_all.bat or scripts\run.bat <m> synth).
rem 1. Vivado opens every %ROVER_BUILD%\synth\<module>\<module>_routed.dcp and
rem    writes where each cell is placed (scripts\chipmap_export.tcl).
rem 2. Python groups the cells and writes the data into the page
rem    (scripts\chipmap_build.py; standard library only).
rem Vivado: VIVADO_BIN if set, else the default 2026.1 install path.
rem Python: the project venv if it exists, else python on the PATH.
rem Log: build\chipmap.log. Exit code 0 = page updated.
rem ==========================================================================
setlocal
if "%VIVADO_BIN%"=="" set "VIVADO_BIN=C:\AMDDesignTools\2026.1\Vivado\bin"
if "%ROVER_BUILD%"=="" set "ROVER_BUILD=%LOCALAPPDATA%\rover_fpga_build"
for %%I in ("%~dp0..") do set "ROOT=%%~fI"
set "PY=%ROOT%\.venv\Scripts\python.exe"
if not exist "%PY%" set "PY=python"

if not exist "%VIVADO_BIN%\vivado.bat" (
    echo ERROR: Vivado not found in %VIVADO_BIN%
    echo Set VIVADO_BIN to your Vivado\bin folder.
    exit /b 1
)
if not exist "%ROOT%\build" mkdir "%ROOT%\build"
if not exist "%ROVER_BUILD%\chipmap" mkdir "%ROVER_BUILD%\chipmap"
set "EXPORT=%ROVER_BUILD%\chipmap\placement.txt"
del /q "%EXPORT%" 2>nul
cd /d "%ROVER_BUILD%\chipmap"

echo Reading placement from the routed checkpoints (about a minute)...
call "%VIVADO_BIN%\vivado.bat" -mode batch -nojournal -log "%ROOT%\build\chipmap.log" -source "%ROOT%\scripts\chipmap_export.tcl" -tclargs "%EXPORT%"
if errorlevel 1 goto fail
if not exist "%EXPORT%" goto fail

"%PY%" "%ROOT%\scripts\chipmap_build.py" "%EXPORT%" "%ROOT%\docs\hardware-explorer.html"
if errorlevel 1 (
    echo.
    echo *** CHIP MAP: building the page data FAILED ***
    exit /b 1
)
echo.
echo *** Chip map updated: open docs\hardware-explorer.html, tab "Chip map" ***
exit /b 0

:fail
echo.
echo *** CHIP MAP: Vivado export FAILED: see build\chipmap.log ***
exit /b 1
