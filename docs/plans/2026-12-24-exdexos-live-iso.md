# ExdexOS Live ISO (`archiso` Milestone 1) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build a reproducible, pure-Arch `archiso` profile (`iso/`), official Brave binary package (`packages/brave-bin/`), local pacman repo build script (`scripts/build-iso.sh`), and QEMU/KVM test launcher (`scripts/test-iso.sh`) producing a bootable ExdexOS Live ISO with Minimal KDE Plasma 6 (Wayland), `linux-zen`, `[multilib]`, EN/TR localization, and `exdex-runner` v1.0.0.

**Architecture:** Approach A — pure official Arch repositories (`core`, `extra`, `multilib`) plus a build-time local `[exdexos-local]` repository generated from `packages/` (`exdex-runner` + `brave-bin`) via non-root `makepkg` and `repo-add`. `scripts/build-iso.sh` injects `[exdexos-local]` into a temporary `pacman.conf` passed via `mkarchiso -C` so tracked files under `iso/` stay untouched and the live ISO's `/etc/pacman.conf` remains pure Arch with no dangling `file://` repo. `iso/` follows upstream Arch `archiso` v92 declarative conventions (`bootmodes=('bios.syslinux' 'uefi.grub')`, `file_permissions`, and self-cleaning `# remove from airootfs!` pacman hooks instead of deprecated `customize_airootfs.sh`).

**Tech Stack:** Arch Linux `archiso` v92 (`mkarchiso`, `pacstrap`, GRUB UEFI, Syslinux BIOS), Arch `PKGBUILD` / `makepkg` / `repo-add`, Bash, systemd, KDE Plasma 6 (Wayland) + SDDM, QEMU/KVM + OVMF, `pytest` (automated profile & script verification suite).

**Spec:** `docs/specs/2026-12-24-exdexos-live-iso-design.md`

## Global Constraints

- Base: Arch Linux `x86_64` + `[multilib]`, `linux-zen` kernel, `archiso` v92 (`bootmodes=('bios.syslinux' 'uefi.grub')`).
- Pure Arch upstream only: no CachyOS repos, no Chaotic-AUR, no AUR helpers, and no `file://` local repo remaining in the live ISO's `/etc/pacman.conf`.
- GPU stack (M1): open-source 64-bit & 32-bit Mesa/Vulkan + Nouveau only (no `nvidia*` packages in M1).
- Desktop: Minimal KDE Plasma 6 Wayland (`plasma-desktop`, `sddm` auto-login user `exdex`, password `exdex`, passwordless `%wheel` sudo in live session, default `breeze` theme); no `plasma-meta`, LibreOffice, or KDE PIM bloat.
- Browser: `brave-bin` packaged from official GitHub `brave-browser-1.101.68-linux-amd64.zip` (SHA-256 `16025d66821f88489aea93993f71c5d8136b779d2cce02b4dad3e63694fc9947`) with Wayland auto-detection wrapper and bilingual EN/TR `.desktop` entry.
- EN/TR localization: `en_US.UTF-8` and `tr_TR.UTF-8` enabled in `/etc/locale.gen` and precompiled via build-time pacman hook; default `LANG=en_US.UTF-8`; KDE Plasma `kxkbrc` pre-configured with `LayoutList=us,tr` and `DisplayNames=EN,TR`.
- `.exe`/`.msi` integration: `exdex-runner` installed, `/etc/xdg/mimeapps.list` & user `mimeapps.list` mapping `.exe`/`.msi` to `exdex-runner.desktop` and `http`/`https`/`text/html` to `brave-browser.desktop`, `exdex-manager.desktop` on live Desktop.
- Non-root safety: `scripts/build-iso.sh` refuses `$EUID -eq 0` and uses `sudo` strictly for `mkarchiso` and root-owned `iso/work/` cleanup.
- Git hygiene: `iso/work/`, `iso/out/`, `iso/local-repo/`, and `*.iso` git-ignored; Conventional Commits on every commit.

## Review Focus

1. **`pacstrap` file-collision trap on `/usr/lib/os-release`:** `mkarchiso` copies `airootfs/` *before* `pacstrap`; placing `/usr/lib/os-release` or `/etc/os-release` directly in `airootfs/` conflicts with Arch's `filesystem` package. Must place `/etc/exdex-os-release` and install it over `/usr/lib/os-release` via a `# remove from airootfs!` `PostTransaction` pacman hook (so `_make_version` still appends `IMAGE_ID`/`IMAGE_VERSION`). Tested in Task 3.
2. **Dangerous recursive `file_permissions` in `profiledef.sh`:** In `archiso` v92, any key ending in `/` runs `chmod -fR` on every file inside it (turning `.conf` files executable or removing execute bits on dirs). Every entry in `profiledef.sh` must target exact paths without clobbering file modes inside `/home/exdex`. Tested in Task 2 & Task 3.
3. **Kernel filename mismatch (`vmlinuz-linux` vs `vmlinuz-linux-zen`):** Copying upstream `releng` GRUB/Syslinux/mkinitcpio configs leaves `vmlinuz-linux` / `initramfs-linux.img`, causing an unbootable ISO with `linux-zen`. Every boot config must reference `vmlinuz-linux-zen` and `initramfs-linux-zen.img`. Tested in Task 2.
4. **Dangling `[exdexos-local]` `file://` repo or host CachyOS repos leaking into live `/etc/pacman.conf`:** Both `iso/pacman.conf` and `iso/airootfs/etc/pacman.conf` must contain only official Arch `[core]`, `[extra]`, `[multilib]` and never contain `file://` or `cachyos`. Tested in Task 2 & Task 4.
5. **`scripts/build-iso.sh` failing silently or mutating tracked files when `archiso`/`grub` is absent or run as root:** Script must exit non-zero with clear actionable install instructions (`sudo pacman -S archiso grub`) when `mkarchiso` or `grub-mkstandalone` is missing, reject root execution, clean up temp pacman.conf via `trap`, and never modify tracked `iso/pacman.conf`. Tested in Task 4.

---

### Task 1: Repo Hygiene & `packages/brave-bin` Official Binary Package

**Files:**
- Modify: `.gitignore`
- Create: `packages/brave-bin/PKGBUILD`
- Create: `packages/brave-bin/brave-bin.sh`
- Create: `packages/brave-bin/brave-browser.desktop`
- Create: `tests/test_live_iso.py`

**Interfaces:**
- Consumes: Brave upstream `1.101.68` zip URL + SHA-256 (`16025d66821f88489aea93993f71c5d8136b779d2cce02b4dad3e63694fc9947`).
- Produces: Installable Arch package `brave-bin` providing `brave` and `brave-browser`, wrapper `/usr/bin/brave` (symlinked at `/usr/bin/brave-browser`), desktop entry `/usr/share/applications/brave-browser.desktop`, and `tests/test_live_iso.py` test harness (run via `packages/exdex-runner/.venv/bin/pytest`).

- [ ] **Step 1: Write failing tests for `.gitignore` and `packages/brave-bin`**

Create `tests/test_live_iso.py` with tests:
- `test_gitignore_ignores_local_repo`: asserts `iso/local-repo/` is in `.gitignore`.
- `test_brave_pkgbuild_metadata_and_checksum`: parses `packages/brave-bin/PKGBUILD`, asserts `pkgname=brave-bin`, `pkgver=1.101.68`, pinned official SHA-256 `16025d66821f88489aea93993f71c5d8136b779d2cce02b4dad3e63694fc9947`, `provides=('brave' 'brave-browser')`, `options=('!strip')`, and `bash -n` passes.
- `test_brave_wrapper_script_syntax_and_wayland_flags`: asserts `packages/brave-bin/brave-bin.sh` passes `bash -n`, passes `--ozone-platform-hint=auto`, and reads `~/.config/brave-flags.conf` without failing when the flags file is absent.
- `test_brave_desktop_entry_valid_and_bilingual`: asserts `packages/brave-bin/brave-browser.desktop` passes `desktop-file-validate`, has `Exec=/usr/bin/brave %U`, `Comment[tr]=`, and `MimeType=` covering `x-scheme-handler/http`, `x-scheme-handler/https`, and `text/html`.

- [ ] **Step 2: Run tests to verify they fail**

Run: `packages/exdex-runner/.venv/bin/pytest tests/test_live_iso.py -v`
Expected: FAIL (4 failures: `iso/local-repo/` missing, `packages/brave-bin/*` not found).

- [ ] **Step 3: Update `.gitignore` and create `packages/brave-bin/` files**

- Add `iso/local-repo/` under `# Archiso build artifacts` in `.gitignore`.
- Create `packages/brave-bin/brave-bin.sh`: reads optional `${XDG_CONFIG_HOME:-$HOME/.config}/brave-flags.conf` (ignoring blank lines and `#` comments) into an array and `exec /opt/brave-bin/brave --ozone-platform-hint=auto "${USER_FLAGS[@]}" "$@"`.
- Create `packages/brave-bin/brave-browser.desktop`: standard `Application` entry with `Name=Brave Web Browser`, `Name[tr]=Brave Web Tarayıcısı`, `Comment` & `Comment[tr]`, `Exec=/usr/bin/brave %U`, `Icon=brave-desktop`, `Categories=Network;WebBrowser;`, `MimeType=text/html;text/xml;application/xhtml+xml;x-scheme-handler/http;x-scheme-handler/https;application/pdf;`, plus New Window / New Private Window actions.
- Create `packages/brave-bin/PKGBUILD`: downloads `brave-browser-${pkgver}-linux-amd64.zip` from GitHub releases, verifies SHA-256 `16025d66821f88489aea93993f71c5d8136b779d2cce02b4dad3e63694fc9947` alongside `brave-bin.sh` and `brave-browser.desktop`, installs zip contents into `/opt/brave-bin/`, wrapper at `/usr/bin/brave` + symlink `/usr/bin/brave-browser`, desktop entry, and hicolor icons (`product_logo_*.png` extracted from `/opt/brave-bin/`).

- [ ] **Step 4: Verify tests pass and build `packages/brave-bin` with `makepkg`**

Run: `packages/exdex-runner/.venv/bin/pytest tests/test_live_iso.py -v`
Expected: 4/4 PASS.
Run: `cd packages/brave-bin && makepkg --printsrcinfo > /dev/null && makepkg -fc && ls -lh brave-bin-*.pkg.tar.zst && rm -f brave-bin-*.pkg.tar.zst brave-browser-*.zip`
Expected: Clean `makepkg` build producing `brave-bin-1.101.68-1-x86_64.pkg.tar.zst` with verified SHA-256 and zero errors.

- [ ] **Step 5: Commit**

```bash
git add .gitignore packages/brave-bin/ tests/test_live_iso.py
git commit -m "build(pkg): add official brave-bin PKGBUILD and ISO test harness"
```

---

### Task 2: Core `archiso` Profile, Bootloaders (UEFI GRUB + BIOS Syslinux), & Package Manifest

**Files:**
- Delete: `iso/.gitkeep`
- Create: `iso/profiledef.sh`
- Create: `iso/pacman.conf`
- Create: `iso/packages.x86_64`
- Create: `iso/grub/grub.cfg`
- Create: `iso/grub/loopback.cfg`
- Create: `iso/syslinux/syslinux.cfg`
- Create: `iso/syslinux/archiso_head.cfg`
- Create: `iso/syslinux/archiso_sys.cfg`
- Create: `iso/syslinux/archiso_sys-linux.cfg`
- Create: `iso/syslinux/archiso_tail.cfg`
- Modify: `tests/test_live_iso.py`

**Interfaces:**
- Consumes: `exdex-runner` (Task A) and `brave-bin` (Task 1) package names.
- Produces: Valid `archiso` v92 profile root (`iso/profiledef.sh`, `iso/pacman.conf`, `iso/packages.x86_64`, `iso/grub/`, `iso/syslinux/`) targeting `linux-zen`, `install_dir="exdexos"`, `iso_name="exdexos"`, `bootmodes=('bios.syslinux' 'uefi.grub')`.

- [ ] **Step 1: Write failing tests for `iso/` profile, `pacman.conf`, `packages.x86_64`, and boot configs**

Append tests to `tests/test_live_iso.py`:
- `test_profiledef_valid_archiso_v92`: asserts `bash -n iso/profiledef.sh` passes, `iso_name="exdexos"`, `install_dir="exdexos"`, `bootmodes` includes `bios.syslinux` and `uefi.grub`, `airootfs_image_type="squashfs"`, and `file_permissions` contains `/etc/shadow` (`0:0:400`) and `/etc/sudoers.d/10-exdex-live` (`0:0:440`) with **no** trailing-slash recursive permission key on `/home/exdex/`.
- `test_iso_pacman_conf_is_pure_arch`: asserts `iso/pacman.conf` enables `[core]`, `[extra]`, `[multilib]`, and contains NO `cachyos`, NO `chaotic`, and NO `file://` local repo.
- `test_packages_list_valid_and_no_bloat`: parses `iso/packages.x86_64` (ignoring comments/blanks), asserts zero duplicates, includes `linux-zen`, `exdex-runner`, `brave-bin`, `plasma-desktop`, `sddm`, `wine`, `umu-launcher`, `bubblewrap`, `gamemode`, `gamescope`, `mangohud`, `zram-generator`, `btrfs-progs`, `snapper`, excludes `plasma-meta`, `libreoffice*`, `nvidia*`, and verifies every non-local package exists in official Arch repos (`pacman -Si` via `core`/`extra`/`multilib`).
- `test_bootloaders_use_linux_zen_and_exdexos`: checks `iso/grub/grub.cfg`, `iso/grub/loopback.cfg`, and `iso/syslinux/archiso_sys-linux.cfg` reference `vmlinuz-linux-zen` and `initramfs-linux-zen.img`, never reference bare `vmlinuz-linux ` or `initramfs-linux.img`, display `ExdexOS`, and every `INCLUDE`/`CONFIG` target in `iso/syslinux/*.cfg` exists.

- [ ] **Step 2: Run tests to verify they fail**

Run: `packages/exdex-runner/.venv/bin/pytest tests/test_live_iso.py -v`
Expected: FAIL on all 4 new tests (files do not exist yet).

- [ ] **Step 3: Create `iso/profiledef.sh`, `iso/pacman.conf`, `iso/packages.x86_64`, `iso/grub/*`, and `iso/syslinux/*`**

- Remove `iso/.gitkeep`.
- Write `iso/profiledef.sh` matching `archiso` v92 schema (`iso_name="exdexos"`, `iso_label="EXDEXOS_$(date --date="@${SOURCE_DATE_EPOCH:-$(date +%s)}" +%Y%m)"`, `iso_publisher="ExdexOS <https://github.com/exdexos/ExdexOS>"`, `iso_application="ExdexOS Live ISO"`, `install_dir="exdexos"`, `bootmodes=('bios.syslinux' 'uefi.grub')`, `airootfs_image_type="squashfs"`, `airootfs_image_tool_options=('-comp' 'zstd' '-Xcompression-level' '15' '-b' '1M')` for fast builds & fast live squashfs boot, and explicit non-recursive `file_permissions` for `/etc/shadow`, `/etc/gshadow`, `/etc/sudoers.d/10-exdex-live`, `/root`, `/home/exdex`, `/home/exdex/.config`, `/home/exdex/.config/kxkbrc`, `/home/exdex/.config/mimeapps.list`, `/home/exdex/Desktop`, `/home/exdex/Desktop/exdex-manager.desktop`, `/etc/skel/Desktop/exdex-manager.desktop`).
- Write `iso/pacman.conf`: pure Arch `[core]`, `[extra]`, `[multilib]` using `Include = /etc/pacman.d/mirrorlist`, `Color`, `ParallelDownloads = 5`, `Architecture = auto`, `SigLevel = Required DatabaseOptional`.
- Write `iso/packages.x86_64`: cleanly commented sections matching Spec Section 6.2 verbatim.
- Write `iso/grub/grub.cfg` and `iso/grub/loopback.cfg`: adapted from upstream `archiso` v92 for `ExdexOS` and `vmlinuz-linux-zen` / `initramfs-linux-zen.img` (default entry + copy-to-RAM entry + UEFI Shell/Firmware/Reboot/Shutdown).
- Write `iso/syslinux/syslinux.cfg`, `archiso_head.cfg`, `archiso_sys.cfg`, `archiso_sys-linux.cfg`, `archiso_tail.cfg`: adapted from upstream `archiso` v92 for `ExdexOS` and `vmlinuz-linux-zen` / `initramfs-linux-zen.img` (routing directly to `archiso_sys.cfg`, no broken missing `archiso_pxe.cfg`).

- [ ] **Step 4: Run tests to verify they pass**

Run: `packages/exdex-runner/.venv/bin/pytest tests/test_live_iso.py -v`
Expected: 8/8 PASS.

- [ ] **Step 5: Commit**

```bash
git add iso/ tests/test_live_iso.py
git commit -m "feat(iso): add archiso v92 profile, bootloaders, and package manifest"
```

---

### Task 3: Live Rootfs Configuration (`iso/airootfs/`)

**Files:**
- Create: `iso/airootfs/etc/hostname`
- Create: `iso/airootfs/etc/exdex-os-release`
- Create: `iso/airootfs/etc/issue`
- Create: `iso/airootfs/etc/locale.gen`
- Create: `iso/airootfs/etc/locale.conf`
- Create: `iso/airootfs/etc/vconsole.conf`
- Create: `iso/airootfs/etc/pacman.conf`
- Create: `iso/airootfs/etc/passwd`
- Create: `iso/airootfs/etc/shadow`
- Create: `iso/airootfs/etc/group`
- Create: `iso/airootfs/etc/gshadow`
- Create: `iso/airootfs/etc/sysusers.d/exdex-live.conf`
- Create: `iso/airootfs/etc/sudoers.d/10-exdex-live`
- Create: `iso/airootfs/etc/sddm.conf.d/10-exdex-autologin.conf`
- Create: `iso/airootfs/etc/mkinitcpio.conf.d/archiso.conf`
- Create: `iso/airootfs/etc/mkinitcpio.d/linux-zen.preset`
- Create: `iso/airootfs/etc/pacman.d/hooks/80-exdex-locale-gen.hook`
- Create: `iso/airootfs/etc/pacman.d/hooks/90-exdex-os-release.hook`
- Create: `iso/airootfs/etc/pacman.d/hooks/uncomment-mirrors.hook`
- Create: `iso/airootfs/etc/pacman.d/hooks/zzzz99-remove-custom-hooks-from-airootfs.hook`
- Create: `iso/airootfs/etc/systemd/zram-generator.conf`
- Create: `iso/airootfs/etc/systemd/journald.conf.d/volatile-storage.conf`
- Create: `iso/airootfs/etc/systemd/logind.conf.d/do-not-suspend.conf`
- Create: `iso/airootfs/etc/systemd/system/pacman-init.service`
- Create: `iso/airootfs/etc/systemd/system/etc-pacman.d-gnupg.mount`
- Create: `iso/airootfs/etc/systemd/system/exdex-flathub.service`
- Create: `iso/airootfs/etc/systemd/system/display-manager.service` (symlink -> `/usr/lib/systemd/system/sddm.service`)
- Create: `iso/airootfs/etc/systemd/system/multi-user.target.wants/{NetworkManager.service,bluetooth.service,pacman-init.service,power-profiles-daemon.service,qemu-guest-agent.service,exdex-flathub.service}` (symlinks)
- Create: `iso/airootfs/etc/systemd/system/sysinit.target.wants/systemd-timesyncd.service` (symlink)
- Create: `iso/airootfs/etc/xdg/mimeapps.list`
- Create: `iso/airootfs/etc/skel/.config/kxkbrc`
- Create: `iso/airootfs/etc/skel/.config/mimeapps.list`
- Create: `iso/airootfs/etc/skel/Desktop/exdex-manager.desktop`
- Create: `iso/airootfs/home/exdex/.config/kxkbrc`
- Create: `iso/airootfs/home/exdex/.config/mimeapps.list`
- Create: `iso/airootfs/home/exdex/Desktop/exdex-manager.desktop`
- Modify: `tests/test_live_iso.py`

**Interfaces:**
- Consumes: `iso/profiledef.sh` (`file_permissions` paths must all exist in `iso/airootfs/`).
- Produces: Complete declarative `iso/airootfs/` live environment ready for `mkarchiso`.

- [ ] **Step 1: Write failing tests for `iso/airootfs/` invariants**

Append tests to `tests/test_live_iso.py`:
- `test_airootfs_identity_and_no_os_release_collision`: asserts `etc/hostname == "exdexos"`, neither `etc/os-release` nor `usr/lib/os-release` exists directly in `iso/airootfs/` (avoiding `filesystem` collision), `etc/exdex-os-release` sets `ID=exdexos` and `ID_LIKE=arch`, and `etc/pacman.d/hooks/90-exdex-os-release.hook` installs it to `/usr/lib/os-release` and is marked `# remove from airootfs!`.
- `test_airootfs_live_user_auth_and_sddm`: asserts `exdex` (`uid=1000`, `gid=1000`, `/home/exdex`, `/bin/bash`) is in `etc/passwd` and `etc/shadow` (with a valid `$6$`/`$y$` hash, not empty/locked), `exdex` group `1000` is in `etc/group`, `etc/sysusers.d/exdex-live.conf` adds `exdex` to `wheel`, `audio`, `video`, `storage`, `network`, `power` (via `m exdex <group>`), `etc/sudoers.d/10-exdex-live` grants `%wheel ALL=(ALL:ALL) NOPASSWD: ALL`, and `etc/sddm.conf.d/10-exdex-autologin.conf` sets `User=exdex`, `Session=plasma`, `Theme=breeze`.
- `test_airootfs_localization_and_hooks`: asserts `etc/locale.gen` uncomments `en_US.UTF-8 UTF-8` and `tr_TR.UTF-8 UTF-8`, `etc/locale.conf` sets `LANG=en_US.UTF-8`, `etc/skel/.config/kxkbrc` and `home/exdex/.config/kxkbrc` configure `LayoutList=us,tr` and `DisplayNames=EN,TR`, `80-exdex-locale-gen.hook` runs `locale-gen` and is marked `# remove from airootfs!`, and `zzzz99-remove-custom-hooks-from-airootfs.hook` exists.
- `test_airootfs_mime_defaults_and_live_pacman`: asserts `etc/pacman.conf` enables `[core]`, `[extra]`, `[multilib]` with NO `file://` or `cachyos`; asserts both `etc/xdg/mimeapps.list` and `home/exdex/.config/mimeapps.list` map all 4 `.exe`/`.msi` MIME types to `exdex-runner.desktop` and `http`/`https`/`text/html` to `brave-browser.desktop`; asserts `home/exdex/Desktop/exdex-manager.desktop` passes `desktop-file-validate`.
- `test_airootfs_systemd_mkinitcpio_and_profiledef_permissions_exist`: asserts `etc/mkinitcpio.conf.d/archiso.conf` contains `archiso` hook, `etc/mkinitcpio.d/linux-zen.preset` targets `/boot/vmlinuz-linux-zen` and `/boot/initramfs-linux-zen.img`, `etc/systemd/zram-generator.conf` configures `zram0` with `zstd`, required systemd unit symlinks exist and point to valid `/usr/lib/systemd/system/...` or `/etc/systemd/system/...` targets, and EVERY path listed in `iso/profiledef.sh` `file_permissions` exists in `iso/airootfs/`.

- [ ] **Step 2: Run tests to verify they fail**

Run: `packages/exdex-runner/.venv/bin/pytest tests/test_live_iso.py -v`
Expected: FAIL on all 5 new tests.

- [ ] **Step 3: Create all `iso/airootfs/` config files, pacman hooks, and systemd symlinks**

- Generate a proper SHA-512 crypt hash for password `exdex` via `openssl passwd -6 exdex` for `root` and `exdex` in `etc/shadow`.
- Create all files listed in the Task 3 file list, ensuring `exdex-flathub.service` runs `flatpak remote-add --if-not-exists flathub https://dl.flathub.org/repo/flathub.flatpakrepo` with `After=network-online.target` and `TimeoutStartSec=20` (non-blocking, `SuccessExitStatus=0 1` so offline live boots never show a failed unit!).
- Ensure `etc/pacman.d/hooks/zzzz99-remove-custom-hooks-from-airootfs.hook` also removes `/etc/exdex-os-release`, `/etc/pacman.conf.pacnew`, and `/etc/locale.gen.pacnew` if present.
- Ensure `iso/airootfs/etc/mkinitcpio.d/linux-zen.preset` sets `PRESETS=('archiso')`, `ALL_kver='/boot/vmlinuz-linux-zen'`, `archiso_image="/boot/initramfs-linux-zen.img"`, `archiso_config='/etc/mkinitcpio.conf'` (note: `mkinitcpio` automatically loads drop-ins from `/etc/mkinitcpio.conf.d/*.conf`!).

- [ ] **Step 4: Run tests to verify they pass**

Run: `packages/exdex-runner/.venv/bin/pytest tests/test_live_iso.py -v`
Expected: 13/13 PASS.

- [ ] **Step 5: Commit**

```bash
git add iso/airootfs/ tests/test_live_iso.py
git commit -m "feat(iso): configure airootfs for Minimal KDE, EN/TR, exdex-runner, and live services"
```

---

### Task 4: Build & QEMU Test Automation (`scripts/build-iso.sh` & `scripts/test-iso.sh`) + Real Local Repo Build

**Files:**
- Create: `scripts/build-iso.sh`
- Create: `scripts/test-iso.sh`
- Modify: `tests/test_live_iso.py`

**Interfaces:**
- Consumes: `packages/exdex-runner/PKGBUILD`, `packages/brave-bin/PKGBUILD`, `iso/pacman.conf`, `iso/profiledef.sh`.
- Produces:
  - `scripts/build-iso.sh` (`--clean`, `--skip-pkgs`, `--only-pkgs`, `--help`) populating `iso/local-repo/exdexos-local.db.tar.gz` and producing `iso/out/exdexos-*.iso` + `.sha256`.
  - `scripts/test-iso.sh` (`[iso-path]`, `--bios`, `--ram <MB>`, `--cpus <N>`, `--display <mode>`, `--dry-run`, `--help`) launching `qemu-system-x86_64` with KVM + UEFI OVMF (or BIOS).

- [ ] **Step 1: Write failing tests for `scripts/build-iso.sh` and `scripts/test-iso.sh`**

Append tests to `tests/test_live_iso.py`:
- `test_build_iso_script_syntax_help_and_guards`: asserts `scripts/build-iso.sh` is executable (`0o111`), passes `bash -n`, `--help` exits 0 documenting `--clean`, `--skip-pkgs`, `--only-pkgs`, and checks `EUID -eq 0` guard + temp `pacman.conf` cleanup via `trap` + missing-tool preflight printing `sudo pacman -S --needed archiso grub`.
- `test_build_iso_missing_archiso_preflight`: runs `PATH=/usr/bin` (or a temp PATH lacking `mkarchiso`) with `scripts/build-iso.sh --skip-pkgs` (when a dummy or missing repo exists) and verifies it fails cleanly with an actionable error mentioning `archiso` and does not modify `iso/pacman.conf`.
- `test_test_iso_script_dry_run_uefi_and_bios`: asserts `scripts/test-iso.sh` is executable, passes `bash -n`, and with a temporary dummy `.iso` file:
  - `--dry-run` emits a `qemu-system-x86_64` command containing `-enable-kvm`, `-m 4096`, `-smp 4`, `OVMF_CODE.4m.fd`, `virtio`, and the ISO path.
  - `--bios --ram 2048 --cpus 2 --dry-run` emits `-m 2048`, `-smp 2`, and omits `OVMF_CODE`.

- [ ] **Step 2: Run tests to verify they fail**

Run: `packages/exdex-runner/.venv/bin/pytest tests/test_live_iso.py -v`
Expected: FAIL on all 3 new tests.

- [ ] **Step 3: Implement `scripts/build-iso.sh` and `scripts/test-iso.sh`**

- Write `scripts/build-iso.sh` (`chmod +x`):
  - Refuses to run as root (`EUID -eq 0`).
  - Parses `--clean`, `--skip-pkgs`, `--only-pkgs`, `--pkg <name>` (optional filter), `-h|--help`.
  - Checks required host tools: `makepkg`, `repo-add` always; `mkarchiso` and `grub-mkstandalone` when not `--only-pkgs` (printing `sudo pacman -S --needed archiso grub` if missing).
  - Builds each package in `packages/` (`exdex-runner`, `brave-bin`) into `iso/local-repo/` via `PKGDEST="${LOCAL_REPO_DIR}" makepkg -sfc --noconfirm` (or if already built in `iso/local-repo/` and `--skip-pkgs`, reuses it), cleans stale versions of the same package, and runs `repo-add "${LOCAL_REPO_DIR}/exdexos-local.db.tar.gz" "${LOCAL_REPO_DIR}"/*.pkg.tar.zst`.
  - If `--only-pkgs`, exits cleanly after summarizing repo contents.
  - Creates temp `pacman.conf` via `mktemp` (cleaned up on `EXIT` via `trap`), copies `iso/pacman.conf`, appends `[exdexos-local]` (`SigLevel = Optional TrustAll`, `Server = file://${LOCAL_REPO_DIR}`).
  - Runs `sudo mkarchiso -v -C "${TMP_PACMAN_CONF}" -w "${ISO_WORK_DIR}" -o "${ISO_OUT_DIR}" "${ISO_DIR}"`.
  - Fixes ownership of `iso/out/` to invoking `$(id -un):$(id -gn)` and writes `<iso>.sha256`.
- Write `scripts/test-iso.sh` (`chmod +x`):
  - Parses `[iso-path]`, `--bios`, `--ram <MB>`, `--cpus <N>`, `--display <gtk|sdl|spice>`, `--dry-run`, `-h|--help`.
  - Auto-selects newest `iso/out/exdexos-*.iso` if no path passed.
  - Configures UEFI via `/usr/share/edk2/x64/OVMF_CODE.4m.fd` + writable copy of `OVMF_VARS.4m.fd` in a `mktemp -d` directory cleaned up on exit (unless `--bios`).
  - Configures KVM (`-enable-kvm -cpu host` when `/dev/kvm` is accessible), VirtIO-GPU (`virtio-vga` for reliable Plasma Wayland rendering across QEMU GTK/SDL), USB tablet, VirtIO user-mode NIC, and PulseAudio/PipeWire sound (`-audiodev pa,id=snd0 -device intel-hda -device hda-duplex,audiodev=snd0`).

- [ ] **Step 4: Run full test suite and verify `brave-bin` local repo packaging**

Run: `packages/exdex-runner/.venv/bin/pytest tests/test_live_iso.py -v`
Expected: 16/16 PASS.
Run: `QT_QPA_PLATFORM=offscreen packages/exdex-runner/.venv/bin/pytest packages/exdex-runner/tests -v`
Expected: 72/72 PASS.
Run: `./scripts/build-iso.sh --only-pkgs --pkg brave-bin && ls -lh iso/local-repo/ && git status --short`
Expected: `brave-bin-1.101.68-1-x86_64.pkg.tar.zst` and `exdexos-local.db.tar.gz` created cleanly in `iso/local-repo/`, and `git status` ignores `iso/local-repo/`.

- [ ] **Step 5: Commit**

```bash
git add scripts/build-iso.sh scripts/test-iso.sh tests/test_live_iso.py
git commit -m "feat(scripts): add build-iso.sh and test-iso.sh automation for Live ISO"
```

---

### Task 5: Documentation Sync

**Files:**
- Modify: `docs/project-structure.md`
- Modify: `docs/architecture.md`
- Modify: `docs/setup-log.md`
- Modify: `docs/README.md`
- Modify: `README.md`

**Interfaces:**
- Consumes: Final directory layout and commands from Tasks 1–4.
- Produces: Accurate living documentation reflecting Track B Milestone 1 (`iso/`, `packages/brave-bin/`, `scripts/build-iso.sh`, `scripts/test-iso.sh`, `tests/test_live_iso.py`) and clear instructions for Milestone 1 ISO build/boot testing and Milestone 2 next steps.

- [ ] **Step 1: Update documentation files**

- Update `docs/project-structure.md` with the new `iso/`, `packages/brave-bin/`, `scripts/`, and `tests/` layout.
- Update `docs/architecture.md` Track B status and locked Live ISO M1 details (Brave via `packages/brave-bin/`, open-source Mesa/Vulkan/Nouveau M1 GPU policy, UEFI GRUB + BIOS Syslinux, local `[exdexos-local]` pipeline).
- Update `docs/README.md` linking the new spec and plan.
- Update `docs/setup-log.md` with a chronological entry for Track B Milestone 1 and updated session handoff notes.
- Update `README.md` with Track B Milestone 1 status and exact commands to install host prerequisites (`sudo pacman -S --needed archiso grub python-build python-installer python-pytest pyside6`), build the ISO (`./scripts/build-iso.sh`), and boot-test it in QEMU (`./scripts/test-iso.sh`).

- [ ] **Step 2: Run full test suite across the entire repository**

Run: `QT_QPA_PLATFORM=offscreen packages/exdex-runner/.venv/bin/pytest tests/test_live_iso.py packages/exdex-runner/tests -v`
Expected: All tests PASS (0 failures, 0 warnings).

- [ ] **Step 3: Commit**

```bash
git add README.md docs/
git commit -m "docs(iso): document Track B Milestone 1 archiso profile and build workflow"
```
