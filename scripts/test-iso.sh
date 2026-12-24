#!/usr/bin/env bash
set -euo pipefail

# Boot the ExdexOS Live ISO in QEMU/KVM (UEFI OVMF by default, optional --bios).

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
ISO_OUT_DIR="${REPO_ROOT}/iso/out"

BOOT_MODE="uefi"
RAM_MB="4096"
CPUS="4"
DISPLAY_MODE="gtk"
DRY_RUN=false
ISO_PATH=""

usage() {
  cat <<'EOF'
Usage: ./scripts/test-iso.sh [ISO_PATH] [OPTIONS]

Boot an ExdexOS ISO in QEMU/KVM. If ISO_PATH is omitted, boots the newest
iso/out/exdexos-*.iso image.

Options:
  --bios              Boot with legacy BIOS instead of UEFI (OVMF)
  --ram <MB>          VM memory in MiB (default: 4096)
  --cpus <N>          Virtual CPU count (default: 4)
  --display <mode>    QEMU display backend: gtk, sdl, spice (default: gtk)
  --dry-run           Print the qemu-system-x86_64 command without launching
  -h, --help          Show this help message
EOF
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    --bios)
      BOOT_MODE="bios"
      shift
      ;;
    --ram)
      if [[ $# -lt 2 ]]; then
        echo "Error: --ram requires a value in MiB" >&2
        exit 1
      fi
      RAM_MB="$2"
      shift 2
      ;;
    --cpus)
      if [[ $# -lt 2 ]]; then
        echo "Error: --cpus requires a CPU count" >&2
        exit 1
      fi
      CPUS="$2"
      shift 2
      ;;
    --display)
      if [[ $# -lt 2 ]]; then
        echo "Error: --display requires a mode (gtk, sdl, spice)" >&2
        exit 1
      fi
      DISPLAY_MODE="$2"
      shift 2
      ;;
    --dry-run)
      DRY_RUN=true
      shift
      ;;
    -h|--help)
      usage
      exit 0
      ;;
    -*)
      echo "Unknown option: $1" >&2
      usage >&2
      exit 1
      ;;
    *)
      if [[ -n "${ISO_PATH}" ]]; then
        echo "Error: Multiple ISO paths specified: '${ISO_PATH}' and '$1'" >&2
        exit 1
      fi
      ISO_PATH="$1"
      shift
      ;;
  esac
done

if ! command -v qemu-system-x86_64 >/dev/null 2>&1; then
  echo "Error: qemu-system-x86_64 not found. Install with: sudo pacman -S --needed qemu-desktop edk2-ovmf" >&2
  exit 1
fi

if [[ -z "${ISO_PATH}" ]]; then
  if [[ -d "${ISO_OUT_DIR}" ]]; then
    ISO_PATH="$(find "${ISO_OUT_DIR}" -maxdepth 1 -type f -name 'exdexos-*.iso' -printf '%T@ %p\n' | sort -nr | head -n 1 | cut -d' ' -f2-)"
  fi
fi

if [[ -z "${ISO_PATH}" || ! -f "${ISO_PATH}" ]]; then
  echo "Error: No ExdexOS ISO found. Build one first with ./scripts/build-iso.sh or pass an explicit path." >&2
  exit 1
fi

QEMU_ARGS=(
  qemu-system-x86_64
  -name "ExdexOS Live"
  -machine type=q35,accel=kvm:tcg
  -m "${RAM_MB}"
  -smp "${CPUS}"
  -boot d
  -cdrom "${ISO_PATH}"
  -device virtio-vga
  -device usb-ehci
  -device usb-tablet
  -netdev user,id=net0
  -device virtio-net-pci,netdev=net0
)

AUDIO_BACKEND="none"
if [[ -n "${PULSE_SERVER:-}" || -S "${XDG_RUNTIME_DIR:-/run/user/$(id -u)}/pulse/native" ]]; then
  AUDIO_BACKEND="pa"
fi
QEMU_ARGS+=(
  -audiodev "${AUDIO_BACKEND},id=snd0"
  -device intel-hda
  -device hda-duplex,audiodev=snd0
)

if [[ -r /dev/kvm && -w /dev/kvm ]]; then
  QEMU_ARGS+=(-enable-kvm -cpu host)
else
  QEMU_ARGS+=(-cpu max)
fi

case "${DISPLAY_MODE}" in
  gtk)
    QEMU_ARGS+=(-display gtk)
    ;;
  sdl)
    QEMU_ARGS+=(-display sdl)
    ;;
  spice)
    QEMU_ARGS+=(-display none -spice addr=127.0.0.1,port=5930,disable-ticketing=on)
    ;;
  *)
    echo "Error: Unsupported display mode '${DISPLAY_MODE}' (use gtk, sdl, or spice)" >&2
    exit 1
    ;;
esac

OVMF_TMP_DIR=""
cleanup() {
  if [[ -n "${OVMF_TMP_DIR}" && -d "${OVMF_TMP_DIR}" ]]; then
    rm -rf "${OVMF_TMP_DIR}"
  fi
}
trap cleanup EXIT

if [[ "${BOOT_MODE}" == "uefi" ]]; then
  OVMF_CODE=""
  OVMF_VARS=""
  for candidate in /usr/share/edk2/x64/OVMF_CODE.4m.fd /usr/share/OVMF/x64/OVMF_CODE.4m.fd /usr/share/edk2-ovmf/x64/OVMF_CODE.4m.fd; do
    if [[ -f "${candidate}" ]]; then
      OVMF_CODE="${candidate}"
      OVMF_VARS="${candidate%OVMF_CODE.4m.fd}OVMF_VARS.4m.fd"
      break
    fi
  done

  if [[ -z "${OVMF_CODE}" || ! -f "${OVMF_VARS}" ]]; then
    echo "Error: UEFI OVMF firmware not found. Install edk2-ovmf or pass --bios." >&2
    exit 1
  fi

  OVMF_TMP_DIR="$(mktemp -d /tmp/exdexos-ovmf.XXXXXX)"
  cp "${OVMF_VARS}" "${OVMF_TMP_DIR}/OVMF_VARS.4m.fd"
  QEMU_ARGS+=(
    -drive "if=pflash,format=raw,readonly=on,file=${OVMF_CODE}"
    -drive "if=pflash,format=raw,file=${OVMF_TMP_DIR}/OVMF_VARS.4m.fd"
  )
fi

if [[ "${DRY_RUN}" == true ]]; then
  printf '%s\n' "${QEMU_ARGS[*]}"
  exit 0
fi

echo "==> Launching ExdexOS ISO (${BOOT_MODE^^}, ${RAM_MB} MiB RAM, ${CPUS} vCPUs): ${ISO_PATH}"
"${QEMU_ARGS[@]}"
