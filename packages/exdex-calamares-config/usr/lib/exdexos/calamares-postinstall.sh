#!/usr/bin/env bash
set -euo pipefail

# ExdexOS Calamares post-install configuration script.
# Runs on the Live ISO host (dontChroot: true) with the mounted target root as $1.

TARGET_ROOT="${1:-}"
ASSETS_DIR="${EXDEX_INSTALLER_ASSETS_DIR:-/usr/share/exdexos/installer-assets}"
SKIP_CHROOT="${EXDEX_POSTINSTALL_SKIP_CHROOT:-0}"
FSTYPE_OVERRIDE="${EXDEX_POSTINSTALL_FSTYPE:-}"

if [[ -z "${TARGET_ROOT}" || ! -d "${TARGET_ROOT}" ]]; then
  echo "Usage: $0 <target_root_mountpoint>" >&2
  exit 1
fi

if [[ ! -d "${ASSETS_DIR}" ]]; then
  echo "Error: Installer assets directory not found at ${ASSETS_DIR}" >&2
  exit 1
fi

run_in_target() {
  if [[ "${SKIP_CHROOT}" == "1" ]]; then
    return 0
  fi
  # Calamares's mount module already mounts /proc, /sys, /dev, /run in TARGET_ROOT;
  # use plain chroot so we never double-mount or tear down Calamares's mounts on exit.
  chroot "${TARGET_ROOT}" "$@"
}

# 1. ExdexOS os-release identity + persistent pacman hook
echo "==> [1/8] Applying ExdexOS branding and system defaults..."
install -Dm644 "${ASSETS_DIR}/exdex-os-release" "${TARGET_ROOT}/etc/exdex-os-release"
install -Dm644 "${ASSETS_DIR}/exdex-os-release" "${TARGET_ROOT}/usr/lib/os-release"
ln -sf ../usr/lib/os-release "${TARGET_ROOT}/etc/os-release"

install -dm755 "${TARGET_ROOT}/etc/pacman.d/hooks"
cat > "${TARGET_ROOT}/etc/pacman.d/hooks/90-exdex-os-release.hook" <<'EOF'
[Trigger]
Operation = Install
Operation = Upgrade
Type = Package
Target = filesystem

[Action]
Description = Preserving ExdexOS branding in /usr/lib/os-release...
When = PostTransaction
Exec = /usr/bin/cp -f /etc/exdex-os-release /usr/lib/os-release
EOF

# 2. ExdexOS visual branding assets
install -Dm644 "${ASSETS_DIR}/ExdexOS-Logo.png" "${TARGET_ROOT}/usr/share/pixmaps/exdexos-logo.png"
install -Dm644 "${ASSETS_DIR}/ExdexOS-Logo.svg" "${TARGET_ROOT}/usr/share/icons/hicolor/scalable/apps/exdexos-logo.svg"
install -Dm644 "${ASSETS_DIR}/ExdexOS-Logo.png" "${TARGET_ROOT}/usr/share/exdexos/branding/ExdexOS-Logo.png"
install -Dm644 "${ASSETS_DIR}/ExdexOS-Logo.svg" "${TARGET_ROOT}/usr/share/exdexos/branding/ExdexOS-Logo.svg"
install -Dm644 "${ASSETS_DIR}/ExdexOS-Banner.png" "${TARGET_ROOT}/usr/share/exdexos/branding/ExdexOS-Banner.png"
install -Dm644 "${ASSETS_DIR}/ExdexOS-Banner.svg" "${TARGET_ROOT}/usr/share/exdexos/branding/ExdexOS-Banner.svg"
install -Dm644 "${ASSETS_DIR}/fastfetch-logo.txt" "${TARGET_ROOT}/usr/share/exdexos/branding/fastfetch-logo.txt"

# 3. System desktop defaults (MIME, fastfetch, About This System, zram, SDDM Breeze theme)
install -Dm644 "${ASSETS_DIR}/60-exdex-editor.conf" "${TARGET_ROOT}/etc/environment.d/60-exdex-editor.conf"
install -Dm644 "${ASSETS_DIR}/mimeapps.list" "${TARGET_ROOT}/etc/xdg/mimeapps.list"
install -Dm644 "${ASSETS_DIR}/fastfetch-config.jsonc" "${TARGET_ROOT}/etc/xdg/fastfetch/config.jsonc"
install -Dm644 "${ASSETS_DIR}/kcm-about-distrorc" "${TARGET_ROOT}/etc/xdg/kcm-about-distrorc"
install -Dm644 "${ASSETS_DIR}/zram-generator.conf" "${TARGET_ROOT}/etc/systemd/zram-generator.conf"

install -dm755 "${TARGET_ROOT}/etc/sddm.conf.d"
cat > "${TARGET_ROOT}/etc/sddm.conf.d/10-exdex-theme.conf" <<'EOF'
[Theme]
Current=breeze
EOF

# 4. EN/TR keyboard layout switcher & MIME defaults for /etc/skel and newly created users
install -Dm644 "${ASSETS_DIR}/kxkbrc" "${TARGET_ROOT}/etc/skel/.config/kxkbrc"
install -Dm644 "${ASSETS_DIR}/mimeapps.list" "${TARGET_ROOT}/etc/skel/.config/mimeapps.list"

if [[ -d "${TARGET_ROOT}/home" ]]; then
  for user_home in "${TARGET_ROOT}"/home/*; do
    [[ -d "${user_home}" ]] || continue
    owner="$(stat -c '%u:%g' "${user_home}")"
    install -dm755 "${user_home}/.config"
    install -Dm644 "${ASSETS_DIR}/kxkbrc" "${user_home}/.config/kxkbrc"
    install -Dm644 "${ASSETS_DIR}/mimeapps.list" "${user_home}/.config/mimeapps.list"
    if [[ "${EUID}" -eq 0 ]]; then
      chown -R "${owner}" "${user_home}/.config"
    fi
  done
fi

# 5. Offline Flathub remote registration
echo "==> [5/8] Registering Flathub remote..."
install -Dm644 "${ASSETS_DIR}/flathub.flatpakrepo" "${TARGET_ROOT}/etc/flatpak/remotes.d/flathub.flatpakrepo"
if [[ "${SKIP_CHROOT}" != "1" && -x "${TARGET_ROOT}/usr/bin/flatpak" ]]; then
  run_in_target flatpak remote-add --if-not-exists --from flathub /etc/flatpak/remotes.d/flathub.flatpakrepo || true
fi

# 6. Guarantee both English (en_US.UTF-8) and Turkish (tr_TR.UTF-8) locales are generated
echo "==> [6/8] Generating EN/TR locales..."
LOCALE_GEN="${TARGET_ROOT}/etc/locale.gen"
touch "${LOCALE_GEN}"
for locale_entry in "en_US.UTF-8 UTF-8" "tr_TR.UTF-8 UTF-8"; do
  if grep -Eq "^#?[[:space:]]*${locale_entry}$" "${LOCALE_GEN}"; then
    sed -i -E "s|^#?[[:space:]]*(${locale_entry})$|\1|" "${LOCALE_GEN}"
  else
    printf '%s\n' "${locale_entry}" >> "${LOCALE_GEN}"
  fi
done
run_in_target locale-gen

# 7. Snapper setup (Btrfs root only; safely skipped on ext4)
echo "==> [7/8] Configuring Snapper..."
ROOT_FSTYPE="${FSTYPE_OVERRIDE}"
if [[ -z "${ROOT_FSTYPE}" ]]; then
  ROOT_FSTYPE="$(findmnt -n -o FSTYPE --target "${TARGET_ROOT}" 2>/dev/null || true)"
fi

if [[ "${ROOT_FSTYPE}" == "btrfs" ]]; then
  if [[ "${SKIP_CHROOT}" != "1" && -x "${TARGET_ROOT}/usr/bin/snapper" ]]; then
    run_in_target bash -euo pipefail -c '
      if [[ ! -f /etc/snapper/configs/root ]]; then
        if mountpoint -q /.snapshots; then
          umount /.snapshots
        fi
        rm -rf /.snapshots
        snapper --no-dbus -c root create-config /
        if btrfs subvolume show /.snapshots >/dev/null 2>&1; then
          btrfs subvolume delete /.snapshots
        fi
        mkdir -p /.snapshots
        mount /.snapshots
        chmod 750 /.snapshots
      fi
    '
  fi

  install -dm755 "${TARGET_ROOT}/etc/conf.d"
  cat > "${TARGET_ROOT}/etc/conf.d/snapper" <<'EOF'
SNAPPER_CONFIGS="root"
EOF

  SNAPPER_CFG="${TARGET_ROOT}/etc/snapper/configs/root"
  if [[ -f "${SNAPPER_CFG}" ]]; then
    sed -i -E \
      -e 's|^ALLOW_GROUPS=.*|ALLOW_GROUPS="wheel"|' \
      -e 's|^SYNC_ACL=.*|SYNC_ACL="yes"|' \
      -e 's|^TIMELINE_LIMIT_HOURLY=.*|TIMELINE_LIMIT_HOURLY="5"|' \
      -e 's|^TIMELINE_LIMIT_DAILY=.*|TIMELINE_LIMIT_DAILY="7"|' \
      -e 's|^TIMELINE_LIMIT_WEEKLY=.*|TIMELINE_LIMIT_WEEKLY="0"|' \
      -e 's|^TIMELINE_LIMIT_MONTHLY=.*|TIMELINE_LIMIT_MONTHLY="0"|' \
      -e 's|^TIMELINE_LIMIT_YEARLY=.*|TIMELINE_LIMIT_YEARLY="0"|' \
      -e 's|^NUMBER_LIMIT=.*|NUMBER_LIMIT="10"|' \
      -e 's|^NUMBER_LIMIT_IMPORTANT=.*|NUMBER_LIMIT_IMPORTANT="5"|' \
      "${SNAPPER_CFG}"
  fi
else
  echo "==> Root filesystem is '${ROOT_FSTYPE:-unknown}' (not Btrfs); skipping Snapper setup."
  if [[ "${SKIP_CHROOT}" != "1" ]]; then
    run_in_target systemctl disable grub-btrfsd.service snapper-timeline.timer snapper-cleanup.timer || true
  fi
fi

# 8. Optional NVIDIA kernel modesetting & power services when NVIDIA DKMS driver is installed
echo "==> [8/8] Checking optional NVIDIA GRUB and systemd configuration..."
shopt -s nullglob
NVIDIA_DB_MATCHES=(
  "${TARGET_ROOT}"/var/lib/pacman/local/nvidia-open-dkms-*
  "${TARGET_ROOT}"/var/lib/pacman/local/nvidia-dkms-*
)
shopt -u nullglob

GRUB_DEFAULT="${TARGET_ROOT}/etc/default/grub"
if [[ ${#NVIDIA_DB_MATCHES[@]} -gt 0 ]]; then
  if [[ -f "${GRUB_DEFAULT}" ]]; then
    if grep -Eq '^GRUB_CMDLINE_LINUX_DEFAULT=' "${GRUB_DEFAULT}"; then
      if ! grep -Eq '^GRUB_CMDLINE_LINUX_DEFAULT=.*nvidia_drm\.modeset=1' "${GRUB_DEFAULT}"; then
        python3 - "${GRUB_DEFAULT}" <<'PY'
import pathlib, re, sys

grub_path = pathlib.Path(sys.argv[1])
text = grub_path.read_text(encoding="utf-8")

def _add_modeset(match: re.Match[str]) -> str:
    quote = match.group(1)
    inner = match.group(2).strip()
    updated = f"{inner} nvidia_drm.modeset=1" if inner else "nvidia_drm.modeset=1"
    return f"GRUB_CMDLINE_LINUX_DEFAULT={quote}{updated}{quote}"

new_text = re.sub(
    r'^GRUB_CMDLINE_LINUX_DEFAULT=(["\'])(.*?)\1',
    _add_modeset,
    text,
    count=1,
    flags=re.MULTILINE,
)
grub_path.write_text(new_text, encoding="utf-8")
PY
      fi
    else
      printf 'GRUB_CMDLINE_LINUX_DEFAULT="quiet nvidia_drm.modeset=1"\n' >> "${GRUB_DEFAULT}"
    fi
  fi

  if [[ "${SKIP_CHROOT}" != "1" ]]; then
    for nv_svc in nvidia-suspend.service nvidia-hibernate.service nvidia-resume.service; do
      if [[ -f "${TARGET_ROOT}/usr/lib/systemd/system/${nv_svc}" ]]; then
        run_in_target systemctl enable "${nv_svc}" || true
      fi
    done
  fi
fi
