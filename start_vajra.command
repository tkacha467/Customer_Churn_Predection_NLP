#!/bin/bash

# ==============================================================================
# VAJRA AI — Unified Local Development Launcher (macOS / Linux)
# Starts ONCE:
#   1. Shared FastAPI Backend          (127.0.0.1:8000)
#   2. Unified Portal & Admin Frontend (NastaGhar/frontend -> 127.0.0.1:5173)
#   3. Product B Public Card Frontend  (Digital_Card/frontend -> 127.0.0.1:5174)
# ==============================================================================

set -u

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd -P)"
PRODUCT_A_DIR="$ROOT_DIR/NastaGhar/frontend"
PRODUCT_B_DIR="$ROOT_DIR/Digital_Card/frontend"
PYTHON="$ROOT_DIR/.venv/bin/python"
RUNTIME_DIR="$ROOT_DIR/.vajra_runtime"
LOG_DIR="$RUNTIME_DIR/logs"

DETACH_MODE=0
OPEN_BROWSER=1
BACKEND_PORT="${VAJRA_BACKEND_PORT:-8000}"
PRODUCT_A_PORT="${VAJRA_PRODUCT_A_PORT:-5173}"
PRODUCT_B_PORT="${VAJRA_PRODUCT_B_PORT:-5174}"

for arg in "$@"; do
    case "$arg" in
        --detach|--headless)
            DETACH_MODE=1
            OPEN_BROWSER=0
            ;;
        --no-browser)
            OPEN_BROWSER=0
            ;;
        --help|-h)
            cat <<'EOF'
Usage: ./start_vajra.command [options]

Options:
  --detach, --headless   Start all services in background and exit once healthy
  --no-browser           Do not automatically open a browser window
  -h, --help             Show this help message
EOF
            exit 0
            ;;
        *)
            printf '[ERROR] Unknown option: %s\n' "$arg" >&2
            exit 1
            ;;
    esac
done

[ "${VAJRA_NO_BROWSER:-0}" = "1" ] && OPEN_BROWSER=0
[ "${VAJRA_DETACH:-0}" = "1" ] && DETACH_MODE=1

SPAWNED_PIDS=()

pause_if_interactive() {
    if [ "$DETACH_MODE" -eq 0 ] && [ -t 0 ]; then
        printf 'Press Return to close this window... '
        read -r _ || true
    fi
}

cleanup_spawned() {
    local pid pgid
    for pid in "${SPAWNED_PIDS[@]:-}"; do
        [ -n "$pid" ] || continue
        if kill -0 "$pid" 2>/dev/null; then
            pgid="$(ps -o pgid= -p "$pid" 2>/dev/null | tr -d ' ')"
            if [ -n "$pgid" ] && [ "$pgid" != "$$" ]; then
                kill -TERM "-$pgid" 2>/dev/null || kill -TERM "$pid" 2>/dev/null || true
            else
                kill -TERM "$pid" 2>/dev/null || true
            fi
        fi
    done
    sleep 0.5
    for pid in "${SPAWNED_PIDS[@]:-}"; do
        [ -n "$pid" ] || continue
        if kill -0 "$pid" 2>/dev/null; then
            kill -KILL "$pid" 2>/dev/null || true
        fi
    done
    rm -f "$RUNTIME_DIR/backend.pid" "$RUNTIME_DIR/product_a.pid" "$RUNTIME_DIR/product_b.pid" 2>/dev/null || true
}

fail() {
    printf '\n[ERROR] %s\n' "$*" >&2
    cleanup_spawned
    pause_if_interactive
    exit 1
}

printf '\033]0;VAJRA AI — Unified Platform Launcher\007'
printf '\n==============================================================\n'
printf '  VAJRA AI — Unified Local Stack Launcher\n'
printf '  Powered by Vajra Tech\n'
printf '==============================================================\n\n'
printf '[1/5] Checking local dependencies and directories...\n'

[ -x "$PYTHON" ] || fail "Project Python virtualenv not found at $PYTHON."
"$PYTHON" --version >/dev/null 2>&1 || fail "Project virtualenv Python failed to execute."
"$PYTHON" -m uvicorn --version >/dev/null 2>&1 || fail "uvicorn is missing from $PYTHON."
command -v node >/dev/null 2>&1 || fail "Node.js was not found in PATH."
command -v npm >/dev/null 2>&1 || fail "npm was not found in PATH."

NODE_BIN="$(dirname "$(command -v node)")"
export PATH="$NODE_BIN:$PATH"

[ -d "$PRODUCT_A_DIR" ] || fail "Product A frontend directory not found: $PRODUCT_A_DIR"
[ -d "$PRODUCT_B_DIR" ] || fail "Product B frontend directory not found: $PRODUCT_B_DIR"
[ -x "$PRODUCT_A_DIR/node_modules/.bin/vite" ] || fail "Product A dependencies missing. Run: npm --prefix NastaGhar/frontend ci"
[ -x "$PRODUCT_B_DIR/node_modules/.bin/vite" ] || fail "Product B dependencies missing. Run: npm --prefix Digital_Card/frontend ci"

mkdir -p "$LOG_DIR"

port_listeners() {
    local port="$1"
    if [ -x /usr/sbin/lsof ]; then
        /usr/sbin/lsof -nP -iTCP:"$port" -sTCP:LISTEN -t 2>/dev/null || true
    elif command -v lsof >/dev/null 2>&1; then
        lsof -nP -iTCP:"$port" -sTCP:LISTEN -t 2>/dev/null || true
    fi
}

pid_cwd() {
    local pid="$1"
    if [ -x /usr/sbin/lsof ]; then
        /usr/sbin/lsof -a -p "$pid" -d cwd -Fn 2>/dev/null | sed -n 's/^n//p' | head -n 1
    elif command -v lsof >/dev/null 2>&1; then
        lsof -a -p "$pid" -d cwd -Fn 2>/dev/null | sed -n 's/^n//p' | head -n 1
    fi
}

pid_cmd() {
    ps -o command= -p "$1" 2>/dev/null || true
}

project_listener_state() {
    local port="$1" expected_cwd="$2" expected_pattern="$3" pids pid actual_cwd actual_cmd
    pids="$(port_listeners "$port")"
    [ -n "$pids" ] || { printf 'free'; return; }
    for pid in $pids; do
        actual_cwd="$(pid_cwd "$pid")"
        actual_cmd="$(pid_cmd "$pid")"
        if [ "$actual_cwd" != "$expected_cwd" ] && ! printf '%s' "$actual_cmd" | grep -qF "$expected_cwd"; then
            printf 'conflict:%s' "$pid"
            return
        fi
        if ! printf '%s' "$actual_cmd" | grep -qE "$expected_pattern"; then
            printf 'conflict:%s' "$pid"
            return
        fi
    done
    printf 'project:%s' "$(printf '%s ' $pids | sed 's/[[:space:]]*$//')"
}

probe_service() {
    local kind="$1" url="$2" timeout="${3:-2}"
    "$PYTHON" - "$kind" "$url" "$timeout" <<'PY'
import json
import sys
from urllib.error import HTTPError, URLError
from urllib.request import urlopen

kind = sys.argv[1]
url = sys.argv[2]
timeout = float(sys.argv[3])
try:
    response = urlopen(url, timeout=timeout)
except HTTPError as exc:
    print(f"HTTP ERROR: {url} returned status {exc.code}.")
    sys.exit(3)
except (URLError, TimeoutError, OSError) as exc:
    reason = getattr(exc, "reason", exc)
    print(f"CONNECTION FAILED: could not reach {url}: {reason}")
    sys.exit(2)

if response.status != 200:
    print(f"HTTP ERROR: {url} returned status {response.status}.")
    sys.exit(3)

body = response.read(16384)
if kind == "backend":
    try:
        healthy = json.loads(body).get("status") == "ok"
    except (ValueError, AttributeError):
        healthy = False
    if not healthy:
        print(f"APPLICATION CHECK FAILED: {url} returned HTTP 200 without status=ok JSON.")
        sys.exit(4)
else:
    if b"vite" not in body.lower():
        print(f"APPLICATION CHECK FAILED: {url} returned HTTP 200 without Vite client content.")
        sys.exit(4)

print(f"PASS: {url}")
PY
}

BACKEND_URL="http://127.0.0.1:${BACKEND_PORT}/healthz"
PRODUCT_A_URL="http://127.0.0.1:${PRODUCT_A_PORT}/@vite/client"
PRODUCT_B_URL="http://127.0.0.1:${PRODUCT_B_PORT}/@vite/client"

BACKEND_STATE="$(project_listener_state "$BACKEND_PORT" "$ROOT_DIR" "uvicorn.*backend\.app\.main:app|backend\.app\.main:app")"
PRODUCT_A_STATE="$(project_listener_state "$PRODUCT_A_PORT" "$PRODUCT_A_DIR" "vite")"
PRODUCT_B_STATE="$(project_listener_state "$PRODUCT_B_PORT" "$PRODUCT_B_DIR" "vite")"

case "$BACKEND_STATE" in
    conflict:*) fail "Port $BACKEND_PORT is occupied by unrelated PID ${BACKEND_STATE#conflict:}. Free the port before launching VAJRA AI." ;;
esac
case "$PRODUCT_A_STATE" in
    conflict:*) fail "Port $PRODUCT_A_PORT is occupied by unrelated PID ${PRODUCT_A_STATE#conflict:}. Free the port before launching VAJRA AI." ;;
esac
case "$PRODUCT_B_STATE" in
    conflict:*) fail "Port $PRODUCT_B_PORT is occupied by unrelated PID ${PRODUCT_B_STATE#conflict:}. Free the port before launching VAJRA AI." ;;
esac

BACKEND_REUSED=0
PRODUCT_A_REUSED=0
PRODUCT_B_REUSED=0

if [[ "$BACKEND_STATE" == project:* ]]; then
    if probe_service backend "$BACKEND_URL" 2 >/dev/null 2>&1; then
        printf '  - Reusing existing healthy FastAPI backend on port %s (PID(s) %s); zero duplicates started.\n' "$BACKEND_PORT" "${BACKEND_STATE#project:}"
        BACKEND_REUSED=1
    else
        fail "Existing project listener on port $BACKEND_PORT (${BACKEND_STATE#project:}) failed /healthz. Run ./stop_vajra.command first."
    fi
fi

if [[ "$PRODUCT_A_STATE" == project:* ]]; then
    if probe_service frontend "$PRODUCT_A_URL" 2 >/dev/null 2>&1; then
        printf '  - Reusing existing healthy Product A / Unified Portal frontend on port %s (PID(s) %s).\n' "$PRODUCT_A_PORT" "${PRODUCT_A_STATE#project:}"
        PRODUCT_A_REUSED=1
    else
        fail "Existing project listener on port $PRODUCT_A_PORT (${PRODUCT_A_STATE#project:}) failed Vite health check. Run ./stop_vajra.command first."
    fi
fi

if [[ "$PRODUCT_B_STATE" == project:* ]]; then
    if probe_service frontend "$PRODUCT_B_URL" 2 >/dev/null 2>&1; then
        printf '  - Reusing existing healthy Product B Public Card frontend on port %s (PID(s) %s).\n' "$PRODUCT_B_PORT" "${PRODUCT_B_STATE#project:}"
        PRODUCT_B_REUSED=1
    else
        fail "Existing project listener on port $PRODUCT_B_PORT (${PRODUCT_B_STATE#project:}) failed Vite health check. Run ./stop_vajra.command first."
    fi
fi

spawn_bg() {
    local name="$1" cwd="$2" log_file="$3" pid_file="$4"
    shift 4
    (
        cd "$cwd" || exit 1
        exec "$@"
    ) >"$log_file" 2>&1 </dev/null &
    local child_pid=$!
    printf '%s\n' "$child_pid" >"$pid_file"
    SPAWNED_PIDS+=("$child_pid")
    printf '  - Started %s (PID %s, log: %s)\n' "$name" "$child_pid" "${log_file#$ROOT_DIR/}"
}

if [ "$DETACH_MODE" -eq 0 ]; then
    trap 'printf "\nStopping VAJRA AI services started by this session...\n"; cleanup_spawned; exit 0' INT TERM EXIT
fi

# 2. Shared FastAPI Backend (started first and ONCE only)
printf '\n[2/5] Shared FastAPI Backend (port %s)...\n' "$BACKEND_PORT"
if [ "$BACKEND_REUSED" -eq 0 ]; then
    if [ "${ENVIRONMENT:-development}" = "development" ] && [ -f "$ROOT_DIR/scripts/sync_dev_db.py" ]; then
        ENVIRONMENT=development "$PYTHON" "$ROOT_DIR/scripts/sync_dev_db.py" apply || true
    fi
    ENVIRONMENT="${ENVIRONMENT:-development}" \
    HF_HUB_OFFLINE="${HF_HUB_OFFLINE:-1}" TRANSFORMERS_OFFLINE="${TRANSFORMERS_OFFLINE:-1}" \
        spawn_bg "Shared FastAPI Backend" "$ROOT_DIR" "$LOG_DIR/backend.log" "$RUNTIME_DIR/backend.pid" \
        "$PYTHON" -m uvicorn backend.app.main:app --host 127.0.0.1 --port "$BACKEND_PORT"
fi

wait_for_service() {
    local kind="$1" url="$2" label="$3" max_attempts="${4:-20}" attempt output
    for ((attempt=1; attempt<=max_attempts; attempt++)); do
        if output="$(probe_service "$kind" "$url" 2 2>&1)"; then
            printf '  %s\n' "$output"
            return 0
        fi
        [ "$attempt" -eq "$max_attempts" ] || sleep 1
    done
    printf '  FAIL: %s (%s)\n' "$label" "$output" >&2
    return 1
}

wait_for_service backend "$BACKEND_URL" "Shared FastAPI Backend" 25 \
    || fail "Shared FastAPI backend failed to become healthy. Inspect $LOG_DIR/backend.log"

# 3. Product A + Unified Customer Portal + Master Admin Frontend (port 5173)
printf '\n[3/5] Unified Portal, Product A & Master Admin Frontend (port %s)...\n' "$PRODUCT_A_PORT"
if [ "$PRODUCT_A_REUSED" -eq 0 ]; then
    VITE_BACKEND_URL="http://127.0.0.1:${BACKEND_PORT}" \
    VITE_PRODUCT_B_BASE_URL="http://127.0.0.1:${PRODUCT_B_PORT}" \
        spawn_bg "Product A / Unified Portal Frontend" "$PRODUCT_A_DIR" "$LOG_DIR/product_a.log" "$RUNTIME_DIR/product_a.pid" \
        npm run dev -- --host 127.0.0.1 --port "$PRODUCT_A_PORT" --strictPort
fi

# 4. Product B Public Digital Card Frontend (port 5174)
printf '\n[4/5] Product B Public Digital Card Frontend (port %s)...\n' "$PRODUCT_B_PORT"
if [ "$PRODUCT_B_REUSED" -eq 0 ]; then
    VITE_BACKEND_URL="http://127.0.0.1:${BACKEND_PORT}" \
    VITE_PRODUCT_A_BASE_URL="http://127.0.0.1:${PRODUCT_A_PORT}" \
        spawn_bg "Product B Digital Card Frontend" "$PRODUCT_B_DIR" "$LOG_DIR/product_b.log" "$RUNTIME_DIR/product_b.pid" \
        npm run dev -- --host 127.0.0.1 --port "$PRODUCT_B_PORT" --strictPort
fi

printf '\n[5/5] Verifying frontend health endpoints...\n'
wait_for_service frontend "$PRODUCT_A_URL" "Product A / Unified Portal" 20 \
    || fail "Product A frontend failed to become healthy. Inspect $LOG_DIR/product_a.log"
wait_for_service frontend "$PRODUCT_B_URL" "Product B Public Card" 20 \
    || fail "Product B frontend failed to become healthy. Inspect $LOG_DIR/product_b.log"

printf '\n==============================================================\n'
printf '  VAJRA AI UNIFIED SYSTEM ONLINE\n\n'
printf '  Master Platform Admin : http://127.0.0.1:%s/admin\n' "$PRODUCT_A_PORT"
printf '  Unified Client Portal : http://127.0.0.1:%s/owner\n' "$PRODUCT_A_PORT"
printf '  Product A Review Flow : http://127.0.0.1:%s/review\n' "$PRODUCT_A_PORT"
printf '  Product B Public Card : http://127.0.0.1:%s/b/default_business/card\n' "$PRODUCT_B_PORT"
printf '  Shared API Health     : http://127.0.0.1:%s/healthz\n' "$BACKEND_PORT"
printf '  Shared API Docs       : http://127.0.0.1:%s/docs\n' "$BACKEND_PORT"
printf '\n  Stop command          : ./stop_vajra.command\n'
printf '==============================================================\n\n'

if [ "$OPEN_BROWSER" -eq 1 ] && command -v open >/dev/null 2>&1; then
    open "http://127.0.0.1:${PRODUCT_A_PORT}/owner" >/dev/null 2>&1 || true
fi

if [ "$DETACH_MODE" -eq 1 ]; then
    exit 0
fi

printf 'Services running in foreground supervisor mode. Press Ctrl+C to stop cleanly.\n'
if [ "${#SPAWNED_PIDS[@]}" -gt 0 ]; then
    while true; do
        for pid in "${SPAWNED_PIDS[@]}"; do
            if ! kill -0 "$pid" 2>/dev/null; then
                wait "$pid" || true
                fail "Supervised child process (PID $pid) exited unexpectedly. Check logs under $LOG_DIR."
            fi
        done
        sleep 2
    done
else
    printf 'All services were already running cleanly; exiting.\n'
fi
