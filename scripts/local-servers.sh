#!/usr/bin/env bash
# Keep local Tawjih servers under the user service manager, outside a terminal session.
set -euo pipefail

project_dir="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
api_unit=tawjih-api.service
web_unit=tawjih-web.service
https_unit=tawjih-https.service
services=("$api_unit" "$web_unit")
if [[ "$(systemctl --user show --property=LoadState --value "$https_unit" 2>/dev/null)" == loaded ]]; then
  services+=("$https_unit")
fi

start_service() {
  local unit="$1" directory="$2"
  shift 2
  if [[ "$(systemctl --user show --property=LoadState --value "$unit" 2>/dev/null)" == loaded ]]; then
    systemctl --user start "$unit"
    return
  fi
  systemd-run --user --unit="$unit" --collect \
    --property="WorkingDirectory=$directory" \
    --property=Restart=always --property=RestartSec=2s \
    --property=TimeoutStopSec=15s "$@"
}

case "${1:-start}" in
  start)
    node_bin="${TAWJIH_NODE_BIN:-$(command -v node || true)}"
    if [[ -z "$node_bin" ]]; then
      # Desktop launches may not load nvm's shell initialization.
      shopt -s nullglob
      installed_nodes=("${NVM_DIR:-$HOME/.nvm}"/versions/node/*/bin/node)
      shopt -u nullglob
      if ((${#installed_nodes[@]})); then
        node_bin="$(printf '%s\n' "${installed_nodes[@]}" | sort -V | tail -n 1)"
      fi
    fi
    [[ -x "$node_bin" ]] || { echo 'Node is missing. Install Node or set TAWJIH_NODE_BIN to its executable.' >&2; exit 1; }
    [[ -x "$project_dir/tawjih-api/.venv/bin/python" ]] || { echo 'Install the API dependencies first.' >&2; exit 1; }
    [[ -f "$project_dir/tawjih/node_modules/vite/bin/vite.js" ]] || { echo 'Install the frontend dependencies first.' >&2; exit 1; }
    start_service "$api_unit" "$project_dir/tawjih-api" \
      "$project_dir/tawjih-api/.venv/bin/python" -m uvicorn tawjih.api.app:app --host 127.0.0.1 --port 8000
    start_service "$web_unit" "$project_dir/tawjih" \
      "$node_bin" "$project_dir/tawjih/node_modules/vite/bin/vite.js"
    if [[ -f "$project_dir/.local/https/server.key" && -f "$project_dir/.local/https/server.crt" ]]; then
      start_service "$https_unit" "$project_dir/tawjih" \
        /usr/bin/env TAWJIH_HTTPS=1 "$node_bin" "$project_dir/tawjih/node_modules/vite/bin/vite.js"
      echo 'Phone microphone: https://<computer-LAN-IP>:5443/ (trust the local CA on the phone first).'
    fi
    echo 'Servers started. Open http://127.0.0.1:5173/ or http://<computer-LAN-IP>:5173/.'
    ;;
  stop)
    systemctl --user stop "${services[@]}"
    ;;
  status)
    systemctl --user show "${services[@]}" \
      --property=Id --property=ActiveState --property=SubState --property=MainPID --property=NRestarts
    ;;
  logs)
    journalctl --user --unit="$api_unit" --unit="$web_unit" --unit="$https_unit" --follow
    ;;
  *)
    echo 'Usage: scripts/local-servers.sh {start|stop|status|logs}' >&2
    exit 2
    ;;
esac
