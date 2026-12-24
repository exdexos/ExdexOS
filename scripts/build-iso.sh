#!/usr/bin/env bash
set -euo pipefail

# Build the ExdexOS Live ISO (Track B Milestone 1) via archiso.
# Runs makepkg/repo-add as the invoking non-root user and uses sudo strictly
# for mkarchiso and root-owned workdir cleanup.

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
ISO_DIR="${REPO_ROOT}/iso"
ISO_WORK_DIR="${ISO_DIR}/work"
ISO_OUT_DIR="${ISO_DIR}/out"
LOCAL_REPO_DIR="${EXDEX_LOCAL_REPO_DIR:-${ISO_DIR}/local-repo}"
LOCAL_REPO_NAME="exdexos-local"

CLEAN_WORK=false
SKIP_PKGS=false
ONLY_PKGS=false
PKG_FILTER=()

usage() {
  cat <<'EOF'
Usage: ./scripts/build-iso.sh [OPTIONS]

Build local ExdexOS packages into iso/local-repo/ and generate the ExdexOS Live ISO.

Options:
  --clean          Remove iso/work/ before running mkarchiso
  --skip-pkgs      Reuse existing iso/local-repo/ database without rebuilding packages
  --only-pkgs      Build packages and update iso/local-repo/ without running mkarchiso
  --pkg <name>     Build only the named package under packages/ (repeatable; implies local repo update)
  -h, --help       Show this help message

Host prerequisites (one-time on Arch):
  sudo pacman -S --needed archiso grub python-build python-installer python-pytest pyside6
EOF
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    --clean)
      CLEAN_WORK=true
      shift
      ;;
    --skip-pkgs)
      SKIP_PKGS=true
      shift
      ;;
    --only-pkgs)
      ONLY_PKGS=true
      shift
      ;;
    --pkg)
      if [[ $# -lt 2 ]]; then
        echo "Error: --pkg requires a package name" >&2
        exit 1
      fi
      PKG_FILTER+=("$2")
      shift 2
      ;;
    -h|--help)
      usage
      exit 0
      ;;
    *)
      echo "Unknown option: $1" >&2
      usage >&2
      exit 1
      ;;
  esac
done

if [[ "${EUID}" -eq 0 ]]; then
  echo "Error: Do not run build-iso.sh as root (makepkg refuses root)." >&2
  echo "Run as your normal user; sudo will be invoked only for mkarchiso." >&2
  exit 1
fi

if [[ "${SKIP_PKGS}" == true && ${#PKG_FILTER[@]} -gt 0 ]]; then
  echo "Error: --skip-pkgs cannot be combined with --pkg." >&2
  exit 1
fi

require_tool() {
  local tool="$1"
  local hint="$2"
  if ! command -v "${tool}" >/dev/null 2>&1; then
    echo "Error: Required tool '${tool}' not found." >&2
    echo "Install host prerequisites with:" >&2
    echo "  ${hint}" >&2
    exit 1
  fi
}

if [[ "${SKIP_PKGS}" == false ]]; then
  require_tool makepkg "sudo pacman -S --needed base-devel"
  require_tool repo-add "sudo pacman -S --needed pacman"
fi

if [[ "${ONLY_PKGS}" == false ]]; then
  require_tool mkarchiso "sudo pacman -S --needed archiso grub"
  require_tool grub-mkstandalone "sudo pacman -S --needed archiso grub"
fi

discover_local_packages() {
  local pkgbuild
  for pkgbuild in "${REPO_ROOT}"/packages/*/PKGBUILD; do
    [[ -f "${pkgbuild}" ]] || continue
    basename "$(dirname "${pkgbuild}")"
  done | sort
}

build_local_repo() {
  mkdir -p "${LOCAL_REPO_DIR}"
  local packages_to_build=()
  if [[ ${#PKG_FILTER[@]} -gt 0 ]]; then
    packages_to_build=("${PKG_FILTER[@]}")
  else
    mapfile -t packages_to_build < <(discover_local_packages)
  fi

  local pkg pkg_dir
  for pkg in "${packages_to_build[@]}"; do
    pkg_dir="${REPO_ROOT}/packages/${pkg}"
    if [[ ! -f "${pkg_dir}/PKGBUILD" ]]; then
      echo "Error: PKGBUILD not found at ${pkg_dir}/PKGBUILD" >&2
      exit 1
    fi

    echo "==> Building package '${pkg}' into ${LOCAL_REPO_DIR}"
    # Remove older builds of this package from the local repo to avoid duplicates
    rm -f "${LOCAL_REPO_DIR}/${pkg}"-*.pkg.tar.*
    (
      cd "${pkg_dir}"
      PKGDEST="${LOCAL_REPO_DIR}" makepkg -sfc --noconfirm
    )
  done

  shopt -s nullglob
  local built_pkgs=("${LOCAL_REPO_DIR}"/*.pkg.tar.zst "${LOCAL_REPO_DIR}"/*.pkg.tar.xz)
  shopt -u nullglob

  if [[ ${#built_pkgs[@]} -eq 0 ]]; then
    echo "Error: No built packages found in ${LOCAL_REPO_DIR}" >&2
    exit 1
  fi

  echo "==> Generating pacman repository database (${LOCAL_REPO_NAME}.db.tar.gz)"
  rm -f "${LOCAL_REPO_DIR}/${LOCAL_REPO_NAME}".{db,files}*
  repo-add "${LOCAL_REPO_DIR}/${LOCAL_REPO_NAME}.db.tar.gz" "${built_pkgs[@]}"
}

if [[ "${SKIP_PKGS}" == false ]]; then
  build_local_repo
else
  if [[ ! -f "${LOCAL_REPO_DIR}/${LOCAL_REPO_NAME}.db.tar.gz" ]]; then
    echo "Error: --skip-pkgs specified, but ${LOCAL_REPO_DIR}/${LOCAL_REPO_NAME}.db.tar.gz does not exist." >&2
    echo "Run without --skip-pkgs (or run --only-pkgs first) to populate the local repo." >&2
    exit 1
  fi
fi

if [[ "${ONLY_PKGS}" == true ]]; then
  echo "==> Local repository ready at ${LOCAL_REPO_DIR}"
  ls -lh "${LOCAL_REPO_DIR}"
  exit 0
fi

# Verify every required local package exists in exdexos-local.db.tar.gz before calling mkarchiso
REPO_DB="${LOCAL_REPO_DIR}/${LOCAL_REPO_NAME}.db.tar.gz"
if [[ ! -f "${REPO_DB}" ]]; then
  echo "Error: Local repository database missing at ${REPO_DB}." >&2
  exit 1
fi
DB_ENTRIES="$(tar -tzf "${REPO_DB}" | awk -F/ 'NF==2 && $2=="desc" {print $1}')"
mapfile -t REQUIRED_LOCAL_PKGS < <(discover_local_packages)
missing_pkgs=()
for req_pkg in "${REQUIRED_LOCAL_PKGS[@]}"; do
  if ! grep -Eq "^${req_pkg}-[^-]+-[0-9]+$" <<< "${DB_ENTRIES}"; then
    missing_pkgs+=("${req_pkg}")
  fi
done
if [[ ${#missing_pkgs[@]} -gt 0 ]]; then
  echo "Error: Local repo ${REPO_DB} is missing required package(s): ${missing_pkgs[*]}." >&2
  echo "Rebuild local packages with: ./scripts/build-iso.sh --only-pkgs" >&2
  exit 1
fi

TMP_PACMAN_CONF="$(mktemp /tmp/exdexos-pacman.XXXXXX.conf)"
cleanup() {
  rm -f "${TMP_PACMAN_CONF}"
}
trap cleanup EXIT

cat "${ISO_DIR}/pacman.conf" > "${TMP_PACMAN_CONF}"
cat >> "${TMP_PACMAN_CONF}" <<EOF

[${LOCAL_REPO_NAME}]
SigLevel = Optional TrustAll
Server = file://${LOCAL_REPO_DIR}
EOF

if [[ "${CLEAN_WORK}" == true && -d "${ISO_WORK_DIR}" ]]; then
  echo "==> Cleaning ${ISO_WORK_DIR}"
  sudo rm -rf "${ISO_WORK_DIR}"
fi

mkdir -p "${ISO_OUT_DIR}"

echo "==> Running mkarchiso (output: ${ISO_OUT_DIR})"
sudo mkarchiso -v \
  -C "${TMP_PACMAN_CONF}" \
  -w "${ISO_WORK_DIR}" \
  -o "${ISO_OUT_DIR}" \
  "${ISO_DIR}"

USER_NAME="$(id -un)"
GROUP_NAME="$(id -gn)"
sudo chown -R "${USER_NAME}:${GROUP_NAME}" "${ISO_OUT_DIR}"

LATEST_ISO="$(find "${ISO_OUT_DIR}" -maxdepth 1 -type f -name 'exdexos-*.iso' -printf '%T@ %p\n' | sort -nr | head -n 1 | cut -d' ' -f2-)"
if [[ -n "${LATEST_ISO}" && -f "${LATEST_ISO}" ]]; then
  echo "==> Writing SHA-256 checksum for $(basename "${LATEST_ISO}")"
  (
    cd "${ISO_OUT_DIR}"
    sha256sum "$(basename "${LATEST_ISO}")" > "$(basename "${LATEST_ISO}").sha256"
  )
  echo "==> Build complete:"
  ls -lh "${LATEST_ISO}" "${LATEST_ISO}.sha256"
  echo "==> Boot-test in QEMU/KVM with: ./scripts/test-iso.sh"
fi
