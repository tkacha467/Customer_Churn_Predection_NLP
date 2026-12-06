#!/bin/bash

# ==============================================================================
# VAJRA AI — Unified Local Development Shutdown (macOS / Linux)
# Cleanly stops ONLY VAJRA-owned processes (Shared FastAPI Backend on 8000,
# Product A / Unified Portal on 5173, and Product B Public Card on 5174).
# Never kills unrelated Node, Python, Vite, or Uvicorn processes.
# ==============================================================================

set -u

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd -P)"
PRODUCT_A_DIR="$ROOT_DIR/NastaGhar/frontend"
PRODUCT_B_DIR="$ROOT_DIR/Digital_Card/frontend"
RUNTIME_DIR="$ROOT_DIR/.vajra_runtime"
BACKEND_PORT="${VAJRA_BACKEND_PORT:-8000}"
PRODUCT_A_PORT="${VAJRA_PRODUCT_A_PORT:-5173}"
PRODUCT_B_PORT="${VAJRA_PRODUCT_B_PORT:-5174}"

printf '\n==============================================================\n'
printf '  VAJRA AI — Stopping Unified Local Stack\n'
printf '==============================================================\n\n'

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

port_listeners() {
    local port="$1"
    if [ -x /usr/sbin/lsof ]; then
        /usr/sbin/lsof -nP -iTCP:"$port" -sTCP:LISTEN -t 2>/dev/null || true
    elif command -v lsof >/dev/null 2>&1; then
        lsof -nP -iTCP:"$port" -sTCP:LISTEN -t 2>/dev/null || true
    fi
}

# Verifies BOTH exact repository working directory / command path AND expected service command.
# Never matches bare 'node', 'vite', or 'uvicorn' outside VAJRA's repo paths.
is_vajra_owned_pid() {
    local pid="$1" expected_cwd="$2" expected_pattern="$3" actual_cwd actual_cmd
    [[ "$pid" =~ ^[0-9]+$ ]] || return 1
    kill -0 "$pid" 2>/dev/null || return 1

    actual_cwd="$(pid_cwd "$pid")"
    actual_cmd="$(pid_cmd "$pid")"
    [ -n "$actual_cmd" ] || return 1

    if [ "$actual_cwd" != "$expected_cwd" ] && ! printf '%s' "$actual_cmd" | grep -qF "$expected_cwd"; then
        return 1
    fi
    if ! printf '%s' "$actual_cmd" | grep -qE "$expected_pattern"; then
        return 1
    fi
    return 0
}

child_pids_of() {
    pgrep -P "$1" 2>/dev/null || true
}

STOPPED_PIDS=()

record_and_term_owned_tree() {
    local label="$1" pid="$2" expected_cwd="$3" expected_pattern="$4" child
    if ! is_vajra_owned_pid "$pid" "$expected_cwd" "$expected_pattern"; then
        return 1
    fi

    # Terminate verified VAJRA descendant processes first (e.g., npm -> sh -> vite inside frontend dir)
    for child in $(child_pids_of "$pid"); do
        record_and_term_owned_tree "$label child" "$child" "$expected_cwd" "$expected_pattern|npm run dev|sh -c vite" || true
    done

    printf '  - Stopping %s (PID %s)...\n' "$label" "$pid"
    kill -TERM "$pid" 2>/dev/null || true
    STOPPED_PIDS+=("$pid:$expected_cwd:$expected_pattern")
    return 0
}

# 1. Stop exact tracked PIDs created by start_vajra.command (safely ignoring stale/reused PIDs)
for spec in \
    "backend:$ROOT_DIR:uvicorn.*backend\.app\.main:app|backend\.app\.main:app" \
    "product_a:$PRODUCT_A_DIR:vite|npm run dev" \
    "product_b:$PRODUCT_B_DIR:vite|npm run dev"; do
    pid_name="${spec%%:*}"
    rest="${spec#*:}"
    expected_cwd="${rest%%:*}"
    expected_pattern="${rest#*:}"
    pid_file="$RUNTIME_DIR/${pid_name}.pid"

    if [ -f "$pid_file" ]; then
        raw_pid="$(tr -d '[:space:]' <"$pid_file" 2>/dev/null || true)"
        if [[ "$raw_pid" =~ ^[0-9]+$ ]] && kill -0 "$raw_pid" 2>/dev/null; then
            if ! record_and_term_owned_tree "$pid_name" "$raw_pid" "$expected_cwd" "$expected_pattern"; then
                printf '  - Ignoring stale/non-owned PID %s in %s (%s)\n' "$raw_pid" "${pid_file#$ROOT_DIR/}" "$(pid_cmd "$raw_pid")"
            fi
        else
            printf '  - Removing stale PID file %s\n' "${pid_file#$ROOT_DIR/}"
        fi
        rm -f "$pid_file"
    fi
done

# 2. Check configured service ports and stop ONLY verified VAJRA-owned listeners
for spec in \
    "$BACKEND_PORT:Shared FastAPI Backend:$ROOT_DIR:uvicorn.*backend\.app\.main:app|backend\.app\.main:app" \
    "$PRODUCT_A_PORT:Product A / Unified Portal:$PRODUCT_A_DIR:vite|npm run dev" \
    "$PRODUCT_B_PORT:Product B Public Card:$PRODUCT_B_DIR:vite|npm run dev"; do
    port="${spec%%:*}"
    rest="${spec#*:}"
    label="${rest%%:*}"
    rest2="${rest#*:}"
    expected_cwd="${rest2%%:*}"
    expected_pattern="${rest2#*:}"

    pids="$(port_listeners "$port")"
    for pid in $pids; do
        if ! record_and_term_owned_tree "$label (port $port)" "$pid" "$expected_cwd" "$expected_pattern"; then
            cmd="$(pid_cmd "$pid")"
            printf '  - Skipping non-project PID %s on port %s (%s)\n' "$pid" "$port" "$cmd"
        fi
    done
done

sleep 1

# 3. Escalate to KILL only for still-running verified VAJRA-owned PIDs
for entry in "${STOPPED_PIDS[@]:-}"; do
    [ -n "$entry" ] || continue
    pid="${entry%%:*}"
    rest="${entry#*:}"
    expected_cwd="${rest%%:*}"
    expected_pattern="${rest#*:}"
    if is_vajra_owned_pid "$pid" "$expected_cwd" "$expected_pattern|npm run dev|sh -c vite"; then
        kill -KILL "$pid" 2>/dev/null || true
    fi
done

printf '\nAll VAJRA AI development services stopped.\n'
