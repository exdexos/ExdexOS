#!/usr/bin/env bash
set -euo pipefail

XDG_CONFIG_HOME="${XDG_CONFIG_HOME:-$HOME/.config}"
FLAGS_FILE="${XDG_CONFIG_HOME}/brave-flags.conf"
USER_FLAGS=()

parse_flags_line() {
  local s="$1"
  local len=${#s}
  local i=0 ch="" quote="" token="" in_token=0

  while (( i < len )); do
    ch="${s:i:1}"
    if [[ -n "${quote}" ]]; then
      if [[ "${ch}" == "${quote}" ]]; then
        quote=""
      else
        token+="${ch}"
      fi
    else
      case "${ch}" in
        \"|\')
          quote="${ch}"
          in_token=1
          ;;
        [[:space:]])
          if (( in_token )); then
            USER_FLAGS+=("${token}")
            token=""
            in_token=0
          fi
          ;;
        *)
          token+="${ch}"
          in_token=1
          ;;
      esac
    fi
    (( i += 1 ))
  done

  if (( in_token )); then
    USER_FLAGS+=("${token}")
  fi
}

if [[ -f "${FLAGS_FILE}" ]]; then
  while IFS= read -r line || [[ -n "${line}" ]]; do
    line="${line%$'\r'}"
    [[ -z "${line}" || "${line}" =~ ^[[:space:]]*# ]] && continue
    parse_flags_line "${line}"
  done < "${FLAGS_FILE}"
fi

exec /opt/brave-bin/brave --ozone-platform-hint=auto "${USER_FLAGS[@]}" "$@"
