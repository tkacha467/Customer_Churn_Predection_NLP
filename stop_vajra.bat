@echo off
chcp 65001 >nul
title VAJRA AI - Stop All Unified Services
color 0C

echo.
echo  ==============================================================
echo   Stopping VAJRA AI Unified Development Stack (Verified Only)
echo  ==============================================================
echo.

set "ROOT_DIR=%~dp0"
if "%ROOT_DIR:~-1%"=="\" set "ROOT_DIR=%ROOT_DIR:~0,-1%"
set "RUNTIME_DIR=%ROOT_DIR%\.vajra_runtime"

powershell -NoProfile -ExecutionPolicy Bypass -Command ^
  "$root = [System.IO.Path]::GetFullPath('%ROOT_DIR%').ToLowerInvariant();" ^
  "$runtime = '%RUNTIME_DIR%';" ^
  "function Test-VajraOwned([int]$PidVal, [string]$SubPath, [string]$Pattern) {" ^
  "  $p = Get-CimInstance Win32_Process -Filter ('ProcessId=' + $PidVal) -ErrorAction SilentlyContinue;" ^
  "  if (-not $p) { return $false }" ^
  "  $cmd = if ($p.CommandLine) { $p.CommandLine } else { '' };" ^
  "  $lower = $cmd.ToLowerInvariant();" ^
  "  if ($lower.Contains($SubPath) -and ($cmd -match $Pattern)) { return $true }" ^
  "  $curParentId = $p.ParentProcessId;" ^
  "  for ($i=0; $i -lt 3 -and $curParentId; $i++) {" ^
  "    $parent = Get-CimInstance Win32_Process -Filter ('ProcessId=' + $curParentId) -ErrorAction SilentlyContinue;" ^
  "    if (-not $parent) { break }" ^
  "    $pcmd = if ($parent.CommandLine) { $parent.CommandLine.ToLowerInvariant() } else { '' };" ^
  "    if ($pcmd.Contains($SubPath) -and ($cmd -match $Pattern -or $pcmd -match $Pattern)) { return $true }" ^
  "    $curParentId = $parent.ParentProcessId;" ^
  "  }" ^
  "  return $false;" ^
  "}" ^
  "$targets = @(" ^
  "  @{Name='backend'; Port=8000; SubPath=$root; Pattern='backend\.app\.main:app'}," ^
  "  @{Name='product_a'; Port=5173; SubPath=($root+'\nastaghar\frontend'); Pattern='vite|npm run dev'}," ^
  "  @{Name='product_b'; Port=5174; SubPath=($root+'\digital_card\frontend'); Pattern='vite|npm run dev'}" ^
  ");" ^
  "foreach ($t in $targets) {" ^
  "  $pidFile = Join-Path $runtime ($t.Name + '.pid');" ^
  "  if (Test-Path $pidFile) {" ^
  "    $raw = (Get-Content $pidFile -ErrorAction SilentlyContinue | Select-Object -First 1).Trim();" ^
  "    $parsedPid = 0;" ^
  "    if ([int]::TryParse($raw, [ref]$parsedPid) -and $parsedPid -gt 0) {" ^
  "      if (Test-VajraOwned $parsedPid $t.SubPath $t.Pattern) {" ^
  "        Write-Host ('  - Stopping tracked VAJRA ' + $t.Name + ' (PID ' + $parsedPid + ')...');" ^
  "        & taskkill /F /T /PID $parsedPid > $null 2>&1;" ^
  "      } else {" ^
  "        Write-Host ('  - Removing stale/non-owned PID ' + $parsedPid + ' from ' + $t.Name + '.pid');" ^
  "      }" ^
  "    }" ^
  "    Remove-Item $pidFile -Force -ErrorAction SilentlyContinue;" ^
  "  }" ^
  "  $conns = Get-NetTCPConnection -LocalPort $t.Port -State Listen -ErrorAction SilentlyContinue;" ^
  "  foreach ($conn in $conns) {" ^
  "    $lp = [int]$conn.OwningProcess;" ^
  "    if ($lp -le 0) { continue }" ^
  "    if (Test-VajraOwned $lp $t.SubPath $t.Pattern) {" ^
  "      Write-Host ('  - Stopping VAJRA ' + $t.Name + ' on port ' + $t.Port + ' (PID ' + $lp + ')...');" ^
  "      & taskkill /F /T /PID $lp > $null 2>&1;" ^
  "    } else {" ^
  "      $pInfo = Get-CimInstance Win32_Process -Filter ('ProcessId=' + $lp) -ErrorAction SilentlyContinue;" ^
  "      $pCmd = if ($pInfo -and $pInfo.CommandLine) { $pInfo.CommandLine } else { '<unknown>' };" ^
  "      Write-Host ('  - Skipping non-project PID ' + $lp + ' on port ' + $t.Port + ' (' + $pCmd + ')');" ^
  "    }" ^
  "  }" ^
  "}"

echo.
echo  All VAJRA AI unified services stopped.
echo.
if not "%VAJRA_NO_PAUSE%"=="1" pause
