#!/usr/bin/env bash
set -euo pipefail

XDG_CONFIG_HOME="${XDG_CONFIG_HOME:-$HOME/.config}"
FLAGS_FILE="${XDG_CONFIG_HOME}/brave-flags.conf"
USER_FLAGS=()

if [[ -f "${FLAGS_FILE}" ]]; then
  while IFS= read -r line; do
    [[ -z "${line}" || "${line}" =~ ^[[:space:]]*# ]] && continue
    # Split unquoted whitespace tokens cleanly while preserving simple flags
    read -r -a line_tokens <<< "${line}"
    USER_FLAGS+=("${line_tokens[@]}")
  done < "${FLAGS_FILE}"
fi

exec /opt/brave-bin/brave --ozone-platform-hint=auto "${USER_FLAGS[@]}" "$@"
