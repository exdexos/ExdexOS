#!/usr/bin/env bash
# shellcheck disable=SC2034

iso_name="exdexos"
iso_label="EXDEXOS_$(date --date="@${SOURCE_DATE_EPOCH:-$(date +%s)}" +%Y%m)"
iso_publisher="ExdexOS <https://github.com/exdexos/ExdexOS>"
iso_application="ExdexOS Live ISO"
iso_version="$(date --date="@${SOURCE_DATE_EPOCH:-$(date +%s)}" +%Y.%m.%d)"
install_dir="exdexos"
buildmodes=('iso')
bootmodes=('bios.syslinux'
           'uefi.grub')
arch="x86_64"
pacman_conf="pacman.conf"
airootfs_image_type="squashfs"
airootfs_image_tool_options=('-comp' 'zstd' '-Xcompression-level' '15' '-b' '1M')
bootstrap_tarball_compression=('zstd' '-c' '-T0' '--auto-threads=logical' '--long' '-19')
file_permissions=(
  ["/etc/shadow"]="0:0:400"
  ["/etc/gshadow"]="0:0:400"
  ["/etc/sudoers.d"]="0:0:750"
  ["/etc/sudoers.d/10-exdex-live"]="0:0:440"
  ["/root"]="0:0:750"
  ["/home/exdex"]="1000:1000:755"
  ["/home/exdex/.zshrc"]="1000:1000:644"
  ["/home/exdex/.config"]="1000:1000:755"
  ["/home/exdex/.config/kxkbrc"]="1000:1000:644"
  ["/home/exdex/.config/mimeapps.list"]="1000:1000:644"
  ["/home/exdex/Desktop"]="1000:1000:755"
  ["/home/exdex/Desktop/exdex-manager.desktop"]="1000:1000:755"
  ["/home/exdex/Desktop/exdex-installer.desktop"]="1000:1000:755"
  ["/etc/skel/Desktop/exdex-manager.desktop"]="0:0:755"
  ["/etc/skel/Desktop/exdex-installer.desktop"]="0:0:755"
)
