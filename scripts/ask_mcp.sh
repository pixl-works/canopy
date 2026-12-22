#!/usr/bin/env bash
# Ask the installed `canopy mcp` one question, the way an agent does. Fails when no useful answer comes back.
set -euo pipefail
question=${1:-"what breaks if I change resolve?"}
wanted=${2:-"can reach"}
say() { printf '%s\n' "$1"; }
answer=$( {
  say '{"jsonrpc":"2.0","id":1,"method":"initialize","params":{"protocolVersion":"2025-06-18","capabilities":{},"clientInfo":{"name":"check","version":"1"}}}'
  say '{"jsonrpc":"2.0","method":"notifications/initialized"}'
  say '{"jsonrpc":"2.0","id":2,"method":"tools/call","params":{"name":"ask","arguments":{"question":"'"$question"'"}}}'
  sleep "${WAIT:-15}"
} | canopy mcp )
say "$answer" | tail -n 1 | cut -c1-600
say "$answer" | grep -q "$wanted"
