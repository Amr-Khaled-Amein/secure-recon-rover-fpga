@echo off
rem ==========================================================================
rem demo.bat : term-1 demo build helper (Cmod A7-35T).
rem
rem   scripts\demo.bat sim       regenerate test vectors + simulate
rem   scripts\demo.bat bit       build the bitstream (term_1_demo\build\demo_cmod_a7.bit)
rem   scripts\demo.bat program   load it into the plugged-in Cmod A7
rem   scripts\demo.bat all       sim, bit, program
rem
rem Vivado: VIVADO_BIN if set, else the default 2026.1 install path.
rem ==========================================================================
setlocal
if "%VIVADO_BIN%"=="" set "VIVADO_BIN=C:\AMDDesignTools\2026.1\Vivado\bin"
if not exist "%VIVADO_BIN%\vivado.bat" (
    echo ERROR: Vivado not found in %VIVADO_BIN%. Set VIVADO_BIN to your Vivado\bin folder.
    exit /b 1
)
set "PATH=%VIVADO_BIN%;%PATH%"
set "HERE=%~dp0"
set "WHAT=%~1"
if "%WHAT%"=="" set "WHAT=all"
if /i "%WHAT%"=="all" (
    call "%~f0" sim     || exit /b 1
    call "%~f0" bit     || exit /b 1
    call "%~f0" program || exit /b 1
    exit /b 0
)
if /i "%WHAT%"=="sim" (
    python "%HERE%..\host\gen_tb_vectors.py" || exit /b 1
)
if not exist "%LOCALAPPDATA%\rover_fpga_build" mkdir "%LOCALAPPDATA%\rover_fpga_build"
pushd "%LOCALAPPDATA%\rover_fpga_build"
call vivado.bat -mode batch -nojournal -nolog -source "%HERE%demo.tcl" -tclargs %WHAT%
set "RC=%ERRORLEVEL%"
popd
if not "%RC%"=="0" (
    echo *** demo.bat %WHAT% FAILED ***
    exit /b 1
)
echo *** demo.bat %WHAT% OK ***
