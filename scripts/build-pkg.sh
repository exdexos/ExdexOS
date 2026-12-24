#!/usr/bin/env bash
set -euo pipefail

# Build (and optionally install) an ExdexOS Arch package via makepkg.
# Usage:
#   ./scripts/build-pkg.sh exdex-runner
#   ./scripts/build-pkg.sh exdex-runner --install
#   ./scripts/build-pkg.sh exdex-runner --nocheck

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
PKG_NAME="${1:-exdex-runner}"
shift || true

INSTALL_PKG=false
MAKEPKG_ARGS=(-sfc)

for arg in "$@"; do
  case "$arg" in
    --install|-i)
      INSTALL_PKG=true
      ;;
    --nocheck)
      MAKEPKG_ARGS+=(--nocheck)
      ;;
    *)
      echo "Unknown option: $arg" >&2
      echo "Usage: $0 [package-name] [--install] [--nocheck]" >&2
      exit 1
      ;;
  esac
done

PKG_DIR="${REPO_ROOT}/packages/${PKG_NAME}"
if [[ ! -f "${PKG_DIR}/PKGBUILD" ]]; then
  echo "PKGBUILD not found at ${PKG_DIR}/PKGBUILD" >&2
  exit 1
fi

if [[ "${INSTALL_PKG}" == true ]]; then
  MAKEPKG_ARGS+=(-i)
fi

echo "==> Building ${PKG_NAME} in ${PKG_DIR} (makepkg ${MAKEPKG_ARGS[*]})"
cd "${PKG_DIR}"
exec makepkg "${MAKEPKG_ARGS[@]}"
