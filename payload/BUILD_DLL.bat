@echo off
chcp 65001 >nul
setlocal EnableDelayedExpansion
cd /d "%~dp0"

set "OUT_DIR=%~dp0DubHookDll\build\Release"
set "MH_DIR=%~dp0DubHookDll\third_party\minhook"
if not exist "%OUT_DIR%" mkdir "%OUT_DIR%"

if not exist "%MH_DIR%\include\MinHook.h" (
    echo [ERROR] MinHook source not found under DubHookDll\third_party\minhook.
    exit /b 4
)

set "MSVC_CL="
set "WIN_SDK_VER="
for /f "delims=" %%f in ('dir /b /s "C:\Program Files (x86)\Microsoft Visual Studio\2022\BuildTools\VC\Tools\MSVC\*\bin\Hostx64\x64\cl.exe" 2^>nul') do set "MSVC_CL=%%f"
if not defined MSVC_CL for /f "delims=" %%f in ('dir /b /s "C:\Program Files\Microsoft Visual Studio\2022\*\VC\Tools\MSVC\*\bin\Hostx64\x64\cl.exe" 2^>nul') do set "MSVC_CL=%%f"

if defined MSVC_CL (
    for %%i in ("%MSVC_CL%\..\..\..\..\..") do set "MSVC_ROOT=%%~fi"
    set "MSVC_INC=!MSVC_ROOT!\include"
    set "MSVC_LIB=!MSVC_ROOT!\lib\x64"
    for /f "delims=" %%v in ('dir /b /o-n "C:\Program Files (x86)\Windows Kits\10\Include\10.*" 2^>nul') do (
        if not defined WIN_SDK_VER set "WIN_SDK_VER=%%v"
    )
    if not defined WIN_SDK_VER (
        echo [ERROR] Windows 10 SDK not found.
        exit /b 3
    )
    set "WIN_INC_UCRT=C:\Program Files (x86)\Windows Kits\10\Include\!WIN_SDK_VER!\ucrt"
    set "WIN_INC_UM=C:\Program Files (x86)\Windows Kits\10\Include\!WIN_SDK_VER!\um"
    set "WIN_INC_SHARED=C:\Program Files (x86)\Windows Kits\10\Include\!WIN_SDK_VER!\shared"
    set "WIN_LIB_UCRT=C:\Program Files (x86)\Windows Kits\10\Lib\!WIN_SDK_VER!\ucrt\x64"
    set "WIN_LIB_UM=C:\Program Files (x86)\Windows Kits\10\Lib\!WIN_SDK_VER!\um\x64"
    echo [BUILD] Building Lua chunk probe DLL with MSVC and MinHook.
    "!MSVC_CL!" /nologo /O2 /std:c++17 /LD /DWIN32_LEAN_AND_MEAN /DNOMINMAX ^
        /I"!MSVC_INC!" /I"!WIN_INC_UCRT!" /I"!WIN_INC_UM!" /I"!WIN_INC_SHARED!" ^
        /I"!MH_DIR!\include" /I"!MH_DIR!\src" /I"!MH_DIR!\src\hde" ^
        "DubHookDll\src\dllmain.cpp" ^
        "!MH_DIR!\src\buffer.c" "!MH_DIR!\src\hook.c" "!MH_DIR!\src\trampoline.c" "!MH_DIR!\src\hde\hde64.c" ^
        /Fe:"!OUT_DIR!\DubHookDll.dll" /Fo:"!OUT_DIR!\\" ^
        /link /LIBPATH:"!MSVC_LIB!" /LIBPATH:"!WIN_LIB_UCRT!" /LIBPATH:"!WIN_LIB_UM!" user32.lib advapi32.lib
    exit /b !ERRORLEVEL!
)

where g++ >nul 2>&1
if not errorlevel 1 (
    echo [BUILD] Building Lua chunk probe DLL with MinGW and MinHook.
    g++ -O2 -std=c++17 -shared -DWIN32_LEAN_AND_MEAN -DNOMINMAX ^
        -I"!MH_DIR!\include" -I"!MH_DIR!\src" -I"!MH_DIR!\src\hde" ^
        "DubHookDll\src\dllmain.cpp" ^
        "!MH_DIR!\src\buffer.c" "!MH_DIR!\src\hook.c" "!MH_DIR!\src\trampoline.c" "!MH_DIR!\src\hde\hde64.c" ^
        -o "!OUT_DIR!\DubHookDll.dll" -luser32 -ladvapi32
    exit /b !ERRORLEVEL!
)

set "ZIG_EXE=C:\Users\admins\Desktop\New folder (2)\tools\zig-0.17.1\zig-x86_64-windows-0.17.1\zig.exe"
if exist "!ZIG_EXE!" (
    echo [BUILD] Building Lua chunk probe DLL with portable Zig C++ toolchain and MinHook.
    set "OBJ_DIR=!OUT_DIR!\minhook_obj"
    if not exist "!OBJ_DIR!" mkdir "!OBJ_DIR!"
    "!ZIG_EXE!" cc -target x86_64-windows-gnu -O2 -DWIN32_LEAN_AND_MEAN -DNOMINMAX ^
        -I"!MH_DIR!\include" -I"!MH_DIR!\src" -I"!MH_DIR!\src\hde" ^
        -c "!MH_DIR!\src\buffer.c" -o "!OBJ_DIR!\buffer.o"
    if errorlevel 1 exit /b !ERRORLEVEL!
    "!ZIG_EXE!" cc -target x86_64-windows-gnu -O2 -DWIN32_LEAN_AND_MEAN -DNOMINMAX ^
        -I"!MH_DIR!\include" -I"!MH_DIR!\src" -I"!MH_DIR!\src\hde" ^
        -c "!MH_DIR!\src\hook.c" -o "!OBJ_DIR!\hook.o"
    if errorlevel 1 exit /b !ERRORLEVEL!
    "!ZIG_EXE!" cc -target x86_64-windows-gnu -O2 -DWIN32_LEAN_AND_MEAN -DNOMINMAX ^
        -I"!MH_DIR!\include" -I"!MH_DIR!\src" -I"!MH_DIR!\src\hde" ^
        -c "!MH_DIR!\src\trampoline.c" -o "!OBJ_DIR!\trampoline.o"
    if errorlevel 1 exit /b !ERRORLEVEL!
    "!ZIG_EXE!" cc -target x86_64-windows-gnu -O2 -DWIN32_LEAN_AND_MEAN -DNOMINMAX ^
        -I"!MH_DIR!\include" -I"!MH_DIR!\src" -I"!MH_DIR!\src\hde" ^
        -c "!MH_DIR!\src\hde\hde64.c" -o "!OBJ_DIR!\hde64.o"
    if errorlevel 1 exit /b !ERRORLEVEL!
    "!ZIG_EXE!" c++ -target x86_64-windows-gnu -O2 -std=c++17 -shared ^
        -DWIN32_LEAN_AND_MEAN -DNOMINMAX ^
        -I"!MH_DIR!\include" -I"!MH_DIR!\src" -I"!MH_DIR!\src\hde" ^
        "DubHookDll\src\dllmain.cpp" ^
        "!OBJ_DIR!\buffer.o" "!OBJ_DIR!\hook.o" "!OBJ_DIR!\trampoline.o" "!OBJ_DIR!\hde64.o" ^
        -o "!OUT_DIR!\DubHookDll.dll" -Wl,--out-implib,"!OUT_DIR!\DubHookDll.lib" -luser32 -ladvapi32
    exit /b !ERRORLEVEL!
)

echo [ERROR] No C++ compiler found. Use MSVC, MinGW, or the bundled Zig toolchain.
exit /b 2
