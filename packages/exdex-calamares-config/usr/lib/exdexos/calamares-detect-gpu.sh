#!/usr/bin/env bash
set -euo pipefail

# Detect NVIDIA display controllers via PCI sysfs and set the default
# selection in Calamares's packagechooser-gpu.conf on Live ISO boot.

PCI_SYSFS_DIR="${EXDEX_PCI_SYSFS_DIR:-/sys/bus/pci/devices}"
GPU_CHOOSER_CONF="${EXDEX_GPU_CHOOSER_CONF:-/etc/calamares/modules/packagechooser-gpu.conf}"

if [[ ! -f "${GPU_CHOOSER_CONF}" ]]; then
  exit 0
fi

DEFAULT_DRIVER="open-source"

if [[ -d "${PCI_SYSFS_DIR}" ]]; then
  shopt -s nullglob
  for dev in "${PCI_SYSFS_DIR}"/*; do
    [[ -r "${dev}/vendor" && -r "${dev}/class" ]] || continue
    vendor="$(tr '[:upper:]' '[:lower:]' < "${dev}/vendor" | tr -d '[:space:]')"
    dev_class="$(tr '[:upper:]' '[:lower:]' < "${dev}/class" | tr -d '[:space:]')"
    # Vendor 0x10de = NVIDIA; class 0x0300* = VGA controller, 0x0302* = 3D controller (Optimus)
    if [[ "${vendor}" == "0x10de" && ( "${dev_class}" == 0x0300* || "${dev_class}" == 0x0302* ) ]]; then
      DEFAULT_DRIVER="nvidia-proprietary"
      break
    fi
  done
  shopt -u nullglob
fi

if [[ -w "${GPU_CHOOSER_CONF}" ]]; then
  if grep -Eq '^default:' "${GPU_CHOOSER_CONF}"; then
    sed -i -E "s|^default:.*|default: ${DEFAULT_DRIVER}|" "${GPU_CHOOSER_CONF}"
  else
    printf '\ndefault: %s\n' "${DEFAULT_DRIVER}" >> "${GPU_CHOOSER_CONF}"
  fi
fi
