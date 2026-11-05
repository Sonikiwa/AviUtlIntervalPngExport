@echo off
setlocal
cd /d "%~dp0"
set "VSWHERE=%ProgramFiles(x86)%\Microsoft Visual Studio\Installer\vswhere.exe"
for /f "usebackq tokens=*" %%i in (`"%VSWHERE%" -latest -products * -requires Microsoft.VisualStudio.Component.VC.Tools.x86.x64 -property installationPath`) do set "PPTX_VSROOT=%%i"
if not defined PPTX_VSROOT exit /b 1
call "%PPTX_VSROOT%\VC\Auxiliary\Build\vcvars32.bat" >nul
if errorlevel 1 exit /b 1
if not defined PPTX_OUTPUT set "PPTX_OUTPUT=%~dp0.."
if not exist "%PPTX_OUTPUT%" mkdir "%PPTX_OUTPUT%"
if not exist build mkdir build
cd build
cl /nologo /LD /MT /O2 /utf-8 /EHsc /std:c++17 /I"..\sdk" "..\launcher.cpp" /link /DEF:"..\launcher.def" /OUT:EditablePptxExport.auf user32.lib comdlg32.lib
if errorlevel 1 exit /b 1
copy /y EditablePptxExport.auf "%PPTX_OUTPUT%\EditablePptxExport.auf" >nul
if errorlevel 1 exit /b 1
cl /nologo /LD /MT /O2 /utf-8 /EHsc /std:c++17 /I"..\sdk" "..\citation_launcher.cpp" /link /DEF:"..\launcher.def" /OUT:CitationManager.auf user32.lib comdlg32.lib
if errorlevel 1 exit /b 1
copy /y CitationManager.auf "%PPTX_OUTPUT%\CitationManager.auf" >nul
exit /b %errorlevel%
