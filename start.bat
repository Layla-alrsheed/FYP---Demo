@echo off
REM ===========================================================================
REM  Blockchain-Based Personal Digital Identity Management System
REM  One-command launcher for the demonstration.
REM
REM  It starts, in the only order that works:
REM     1. Ganache        (the blockchain)          http://127.0.0.1:7545
REM     2. deploy.py      (the smart contract)      writes CONTRACT_ADDRESS
REM     2.5 migrations    (the database schema)     keeps Django in step
REM     3. Django         (the backend API)         http://127.0.0.1:8000
REM     4. Vite           (the React frontend)      http://localhost:5173
REM     5. prepare_demo   (accounts + clean slate)
REM
REM  The order matters. Ganache creates a BRAND-NEW chain only the FIRST time
REM  it is started (its data now persists in ganache-data\), so the contract
REM  only needs (re)deploying when that folder is missing or cleared; Django
REM  must start AFTER the deployment because it reads CONTRACT_ADDRESS from
REM  backend/.env at startup; and prepare_demo.py talks to both Django and the
REM  chain, so it runs last.
REM
REM  WHY GANACHE RUNS AS A CLI PROCESS, NOT THE DESKTOP APP
REM     The desktop app's QUICKSTART wipes the chain and redeploys a NEW
REM     address every single time it starts, which kept breaking anything
REM     that expected the contract or its data to still be there. The CLI
REM     command below points at a fixed folder (ganache-data\, inside this
REM     project, so it works on any teammate's machine) and reuses the same
REM     chain and the same ten deterministic accounts every run.
REM
REM  WHY MIGRATIONS ARE APPLIED HERE
REM     A new migration file is only a DESCRIPTION of a schema change. Until
REM     `manage.py migrate` runs, the database does not actually have the new
REM     column — and any view that reads it fails with a 500 at the moment a
REM     user clicks. That exact failure showed up during testing on a machine
REM     that had pulled the role-request feature but never migrated.
REM
REM     Running it here means pulling the latest code and double-clicking
REM     start.bat is genuinely all a teammate has to do. `--noinput` keeps it
REM     from stopping to ask for confirmation.
REM
REM  Usage:  start.bat            normal run
REM          start.bat /fresh     force a contract redeployment
REM ===========================================================================

setlocal
title Identity System - launcher
cd /d "%~dp0"

set "ROOT=%~dp0"
set "PY=%ROOT%backend\venv\Scripts\python.exe"
set "FORCE_DEPLOY="
if /i "%~1"=="/fresh" set "FORCE_DEPLOY=1"

echo.
echo ============================================================
echo   Blockchain Digital Identity System - starting up
echo ============================================================

REM --------------------------------------------------------------- 0. checks
if not exist "%PY%" (
    echo.
    echo [FAIL] The Python virtual environment is missing:
    echo        %PY%
    echo.
    echo        Create it with:
    echo            py -m venv backend\venv
    echo            backend\venv\Scripts\python.exe -m pip install -r backend\requirements.txt
    goto :fail
)
if not exist "%ROOT%backend\.env" (
    echo.
    echo [FAIL] backend\.env is missing. Copy backend\.env.example to
    echo        backend\.env and fill in PINATA_JWT.
    goto :fail
)
if not exist "%ROOT%frontend\node_modules" (
    echo.
    echo [ .. ] Installing frontend dependencies ^(first run only^)...
    pushd "%ROOT%frontend"
    call npm install
    popd
)
where ganache >nul 2>&1
if errorlevel 1 (
    echo.
    echo [FAIL] The "ganache" command was not found.
    echo        Install it once with:
    echo            npm install -g ganache
    goto :fail
)

REM ------------------------------------------------------------- 1. Ganache
echo.
echo [1/5] Ganache
call :isport 7545
if not errorlevel 1 (
    echo       already running on 127.0.0.1:7545
    goto :ganache_ready
)

echo       launching Ganache CLI ^(persistent chain in ganache-data\^)...
start "Ganache" /d "%ROOT%" cmd /k ganache --db "%ROOT%ganache-data" --wallet.mnemonic "test test test test test test test test test test test junk" --port 7545 --chain.chainId 1337

set /a TRIES=0
:waitganache
call :isport 7545
if not errorlevel 1 goto :ganache_settle
set /a TRIES+=1
if %TRIES% GEQ 90 (
    echo.
    echo [FAIL] Ganache never answered on 127.0.0.1:7545 after 3 minutes.
    echo        Check the "Ganache" window for errors and run this script again.
    goto :fail
)
<nul set /p "=."
ping -n 3 127.0.0.1 >nul
goto :waitganache

:ganache_settle
REM Ganache answers one request before it has properly settled, so give it a
REM moment rather than trusting the first successful connection.
ping -n 4 127.0.0.1 >nul
echo.
echo       up on 127.0.0.1:7545

:ganache_ready

REM ------------------------------------------------------------ 2. contract
echo.
echo [2/5] Smart contract
if defined FORCE_DEPLOY (
    echo       /fresh requested - redeploying
    goto :deploy
)
"%PY%" -c "import re,sys;from pathlib import Path;from web3 import Web3;t=Path('backend/.env').read_text(encoding='utf-8');m=re.search(r'^CONTRACT_ADDRESS=(0x[0-9a-fA-F]{40})',t,re.M);w=Web3(Web3.HTTPProvider('http://127.0.0.1:7545'));sys.exit(0 if m and w.eth.get_code(Web3.to_checksum_address(m.group(1))) not in (b'',b'0x') else 1)" 2>nul
if not errorlevel 1 (
    echo       already deployed on this chain - keeping it
    echo       ^(use "start.bat /fresh" to force a new deployment^)
    goto :contract_ready
)

:deploy
echo       deploying IdentityManagement.sol...
"%PY%" "%ROOT%blockchain\deploy.py"
if errorlevel 1 (
    echo.
    echo [FAIL] Deployment failed. Read the error above.
    goto :fail
)

:contract_ready

REM ---------------------------------------------------------- 2.5. migrations
echo.
echo [2.5/5] Database migrations
"%PY%" "%ROOT%backend\manage.py" migrate --noinput
if errorlevel 1 (
    echo.
    echo [FAIL] Migrations failed. Read the error above.
    goto :fail
)
echo       migrations applied

REM -------------------------------------------------------------- 3. Django
echo.
echo [3/5] Django backend
call :isport 8000
if not errorlevel 1 (
    echo       something is already listening on 127.0.0.1:8000
    echo       If you just redeployed the contract, close that window and
    echo       run this script again - Django reads CONTRACT_ADDRESS once,
    echo       at startup, so a stale server points at the old address.
    goto :django_ready
)
start "Django backend" /d "%ROOT%backend" cmd /k venv\Scripts\python.exe manage.py runserver

echo       waiting for the API to answer...
set /a TRIES=0
:waitdjango
"%PY%" -c "import sys,urllib.request;sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8000/api/health/',timeout=3).status==200 else 1)" >nul 2>&1
if not errorlevel 1 goto :django_ready
set /a TRIES+=1
if %TRIES% GEQ 30 (
    echo.
    echo [FAIL] Django did not come up. Look at the "Django backend" window.
    goto :fail
)
<nul set /p "=."
ping -n 3 127.0.0.1 >nul
goto :waitdjango

:django_ready
echo.
echo       up on http://127.0.0.1:8000

REM ------------------------------------------------------------ 4. frontend
echo.
echo [4/5] React frontend
call :isport 5173
if not errorlevel 1 (
    echo       already running on localhost:5173
    goto :frontend_ready
)
start "React frontend" /d "%ROOT%frontend" cmd /k npm run dev

set /a TRIES=0
:waitvite
call :isport 5173
if not errorlevel 1 goto :frontend_ready
set /a TRIES+=1
if %TRIES% GEQ 30 (
    echo.
    echo [WARN] Vite has not opened port 5173 yet. Check the
    echo        "React frontend" window; continuing anyway.
    goto :frontend_ready
)
<nul set /p "=."
ping -n 3 127.0.0.1 >nul
goto :waitvite

:frontend_ready
echo.
echo       up on http://localhost:5173

REM --------------------------------------------------------- 5. demo state
echo.
echo [5/5] Demonstration accounts and clean slate
"%PY%" "%ROOT%scripts\prepare_demo.py"
if errorlevel 1 (
    echo.
    echo [WARN] prepare_demo.py reported problems - read them above.
    echo        The servers are running, so you can fix and re-run:
    echo            backend\venv\Scripts\python.exe scripts\prepare_demo.py
)

echo.
echo ============================================================
echo   Ready.
echo     Frontend   http://localhost:5173
echo     API        http://127.0.0.1:8000/api/
echo     Admin      http://127.0.0.1:8000/admin/
echo     Chain      http://127.0.0.1:7545  (chain id 1337)
echo.
echo   MetaMask must be on the Ganache network with the three
echo   demo accounts imported - see docs\DEMO_RUNBOOK.md section 2.
echo   Closing this window does NOT stop the servers; close the
echo   "Django backend", "React frontend" and "Ganache" windows for that.
echo ============================================================
echo.
start "" http://localhost:5173
pause
exit /b 0

REM ---------------------------------------------------------------- helpers
REM :isport <port>  -> errorlevel 0 if something is listening, 1 if not.
:isport
"%PY%" "%ROOT%scripts\_isport.py" %1 >nul 2>&1
exit /b %errorlevel%

:fail
echo.
pause
exit /b 1