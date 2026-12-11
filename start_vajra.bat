@echo off
chcp 65001 >nul
title VAJRA AI - Unified Platform Launcher (Windows)
color 0A

echo.
echo  ==============================================================
echo   VAJRA AI - Unified Local Stack Launcher
echo   Powered by Vajra Tech
echo  ==============================================================
echo.

set "ROOT_DIR=%~dp0"
if "%ROOT_DIR:~-1%"=="\" set "ROOT_DIR=%ROOT_DIR:~0,-1%"
cd /d "%ROOT_DIR%"
set "RUNTIME_DIR=%ROOT_DIR%\.vajra_runtime"
if not exist "%RUNTIME_DIR%" mkdir "%RUNTIME_DIR%"

if exist "%ROOT_DIR%\.venv\Scripts\python.exe" (
    set "PY_CMD=%ROOT_DIR%\.venv\Scripts\python.exe"
) else if exist "%ROOT_DIR%\venv\Scripts\python.exe" (
    set "PY_CMD=%ROOT_DIR%\venv\Scripts\python.exe"
) else (
    set "PY_CMD=python"
)

"%PY_CMD%" --version >nul 2>&1
if errorlevel 1 (
    echo  [ERROR] Python executable not found.
    if not "%VAJRA_NO_PAUSE%"=="1" pause
    exit /b 1
)

call npm --version >nul 2>&1
if errorlevel 1 (
    echo  [ERROR] Node.js / npm not found in PATH.
    if not "%VAJRA_NO_PAUSE%"=="1" pause
    exit /b 1
)

if not exist "%ROOT_DIR%\NastaGhar\frontend\node_modules" (
    echo  Installing Product A / Unified Portal frontend packages...
    cd /d "%ROOT_DIR%\NastaGhar\frontend"
    call npm ci
    cd /d "%ROOT_DIR%"
)

if not exist "%ROOT_DIR%\Digital_Card\frontend\node_modules" (
    echo  Installing Product B Public Card frontend packages...
    cd /d "%ROOT_DIR%\Digital_Card\frontend"
    call npm ci
    cd /d "%ROOT_DIR%"
)

echo  Checking ports 8000, 5173, and 5174 for conflicting non-VAJRA processes...
powershell -NoProfile -ExecutionPolicy Bypass -Command ^
  "$root = [System.IO.Path]::GetFullPath('%ROOT_DIR%').ToLowerInvariant();" ^
  "$checks = @(@{Port=8000;Pattern='backend\.app\.main:app';SubPath=$root}, @{Port=5173;Pattern='vite';SubPath=($root+'\nastaghar\frontend')}, @{Port=5174;Pattern='vite';SubPath=($root+'\digital_card\frontend')});" ^
  "foreach ($c in $checks) {" ^
  "  $conns = Get-NetTCPConnection -LocalPort $c.Port -State Listen -ErrorAction SilentlyContinue;" ^
  "  foreach ($conn in $conns) {" ^
  "    $proc = Get-CimInstance Win32_Process -Filter ('ProcessId=' + $conn.OwningProcess) -ErrorAction SilentlyContinue;" ^
  "    $cmd = if ($proc -and $proc.CommandLine) { $proc.CommandLine } else { '' };" ^
  "    $lower = $cmd.ToLowerInvariant();" ^
  "    $owned = ($lower.Contains($c.SubPath) -and ($cmd -match $c.Pattern));" ^
  "    if (-not $owned -and $proc -and $proc.ParentProcessId) {" ^
  "      $parent = Get-CimInstance Win32_Process -Filter ('ProcessId=' + $proc.ParentProcessId) -ErrorAction SilentlyContinue;" ^
  "      $pcmd = if ($parent -and $parent.CommandLine) { $parent.CommandLine.ToLowerInvariant() } else { '' };" ^
  "      $owned = ($pcmd.Contains($c.SubPath) -and ($cmd -match $c.Pattern));" ^
  "    }" ^
  "    if (-not $owned) {" ^
  "      Write-Host ('[ERROR] Port ' + $c.Port + ' is occupied by unrelated PID ' + $conn.OwningProcess + ': ' + $cmd);" ^
  "      exit 10;" ^
  "    }" ^
  "  }" ^
  "}"
if errorlevel 10 (
    echo  Free conflicting ports and try again. VAJRA AI never terminates unrelated processes.
    if not "%VAJRA_NO_PAUSE%"=="1" pause
    exit /b 1
)

"%PY_CMD%" -c "import fastapi, uvicorn" >nul 2>&1
if errorlevel 1 (
    echo  [ERROR] Required Python packages ^(fastapi, uvicorn^) not found in %PY_CMD%.
    echo  Run: python -m venv .venv ^&^& .venv\Scripts\pip install -r requirements.txt
    if not "%VAJRA_NO_PAUSE%"=="1" pause
    exit /b 1
)

echo  [1/4] Checking Shared FastAPI Backend (port 8000)...
if not defined ENVIRONMENT set "ENVIRONMENT=development"
if /I "%ENVIRONMENT%"=="development" (
    if exist "%ROOT_DIR%\scripts\sync_dev_db.py" "%PY_CMD%" "%ROOT_DIR%\scripts\sync_dev_db.py" apply
)
"%PY_CMD%" -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/healthz', timeout=2)" >nul 2>&1
if errorlevel 1 (
    set "HF_HUB_OFFLINE=1"
    set "TRANSFORMERS_OFFLINE=1"
    powershell -NoProfile -Command "$p = Start-Process -FilePath '%PY_CMD%' -ArgumentList '-m','uvicorn','backend.app.main:app','--host','127.0.0.1','--port','8000' -WorkingDirectory '%ROOT_DIR%' -WindowStyle Hidden -RedirectStandardOutput '%RUNTIME_DIR%\backend.out.log' -RedirectStandardError '%RUNTIME_DIR%\backend.err.log' -PassThru; Set-Content -Path '%RUNTIME_DIR%\backend.pid' -Value $p.Id"
) else (
    echo   - Reusing already healthy VAJRA backend on port 8000.
)

echo  [2/4] Checking Unified Portal ^& Master Admin (port 5173)...
"%PY_CMD%" -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:5173/@vite/client', timeout=2)" >nul 2>&1
if errorlevel 1 (
    set "VITE_BACKEND_URL=http://127.0.0.1:8000"
    set "VITE_PRODUCT_B_BASE_URL=http://127.0.0.1:5174"
    powershell -NoProfile -Command "$p = Start-Process -FilePath 'cmd.exe' -ArgumentList '/c','npm','run','dev','--','--host','127.0.0.1','--port','5173','--strictPort' -WorkingDirectory '%ROOT_DIR%\NastaGhar\frontend' -WindowStyle Hidden -RedirectStandardOutput '%RUNTIME_DIR%\product_a.out.log' -RedirectStandardError '%RUNTIME_DIR%\product_a.err.log' -PassThru; Set-Content -Path '%RUNTIME_DIR%\product_a.pid' -Value $p.Id"
) else (
    echo   - Reusing already healthy VAJRA Unified Portal on port 5173.
)

echo  [3/4] Checking Product B Public Card (port 5174)...
"%PY_CMD%" -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:5174/@vite/client', timeout=2)" >nul 2>&1
if errorlevel 1 (
    set "VITE_BACKEND_URL=http://127.0.0.1:8000"
    set "VITE_PRODUCT_A_BASE_URL=http://127.0.0.1:5173"
    powershell -NoProfile -Command "$p = Start-Process -FilePath 'cmd.exe' -ArgumentList '/c','npm','run','dev','--','--host','127.0.0.1','--port','5174','--strictPort' -WorkingDirectory '%ROOT_DIR%\Digital_Card\frontend' -WindowStyle Hidden -RedirectStandardOutput '%RUNTIME_DIR%\product_b.out.log' -RedirectStandardError '%RUNTIME_DIR%\product_b.err.log' -PassThru; Set-Content -Path '%RUNTIME_DIR%\product_b.pid' -Value $p.Id"
) else (
    echo   - Reusing already healthy VAJRA Public Card on port 5174.
)

echo  [4/4] Waiting for all three services to become healthy...
set /a ATTEMPTS=0
:wait_all
ping -n 3 127.0.0.1 >nul
set /a ATTEMPTS+=1
"%PY_CMD%" -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/healthz', timeout=2); urllib.request.urlopen('http://127.0.0.1:5173/@vite/client', timeout=2); urllib.request.urlopen('http://127.0.0.1:5174/@vite/client', timeout=2)" >nul 2>&1
if errorlevel 1 (
    if %ATTEMPTS% lss 30 (
        echo   - Waiting for services... [%ATTEMPTS%/30]
        goto :wait_all
    ) else (
        echo  [ERROR] One or more VAJRA AI services did not pass health checks.
        echo  Check logs in %RUNTIME_DIR%\*.err.log for details.
        for %%S in ("http://127.0.0.1:8000/healthz" "http://127.0.0.1:5173/@vite/client" "http://127.0.0.1:5174/@vite/client") do (
            "%PY_CMD%" -c "import urllib.request; urllib.request.urlopen(%%S, timeout=2)" >nul 2>&1 || echo   - Unhealthy: %%S
        )
        if not "%VAJRA_NO_PAUSE%"=="1" pause
        exit /b 1
    )
)

echo.
echo  ==============================================================
echo   VAJRA AI UNIFIED SYSTEM ONLINE
echo.
echo   Master Platform Admin : http://127.0.0.1:5173/admin
echo   Unified Client Portal : http://127.0.0.1:5173/owner
echo   Product A Review Flow : http://127.0.0.1:5173/review
echo   Product B Public Card : http://127.0.0.1:5174/b/default_business/card
echo   Shared API Docs       : http://127.0.0.1:8000/docs
echo.
echo   Stop command          : stop_vajra.bat
echo  ==============================================================
echo.
if not "%VAJRA_NO_PAUSE%"=="1" start "" "http://127.0.0.1:5173/owner"
if not "%VAJRA_NO_PAUSE%"=="1" pause
