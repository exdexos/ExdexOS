# ExdexOS — Live ISO (`archiso` Milestone 1) Design Specification

**Date:** 2026-12-24  
**Track:** Track B (Milestone 1) — Bootable ExdexOS Live ISO (`archiso`)  
**Status:** Approved

---

## 1. Intent & Why

Track A (`packages/exdex-runner/` v1.0.0) proved ExdexOS's seamless Windows `.exe`/`.msi` integration on an existing Arch host. Track B builds **ExdexOS itself** using `archiso`.

To iterate quickly and keep live-desktop issues separate from installer/partitioning complexity, Track B is split into two milestones:
- **Milestone 1 (this spec):** A clean, reproducible, bootable **ExdexOS Live ISO** running `linux-zen`, Minimal KDE Plasma 6 (Wayland), Brave browser, `[multilib]`, first-class English & Turkish localization, `exdex-runner` v1.0.0, and the Wine/Proton gaming stack—complete with local packaging (`packages/` -> `[exdexos-local]`) and one-command build + QEMU/KVM boot-test scripts.
- **Milestone 2 (next):** Packaging Calamares into `packages/`, configuring the Btrfs subvolume layout, bootloader + Snapper bootable pre-update snapshots, NVIDIA (`nvidia-open-dkms`) hardware auto-setup, and publishing the `[exdexos]` GitHub Actions repository.

---

## 2. Goals, Non-Goals, and Anti-Goals

### Goals
- **Reproducible `archiso` profile (`iso/`):** Produces a hybrid UEFI + legacy BIOS bootable ISO (`exdexos-YYYY.MM.DD-x86_64.iso`) plus `.sha256` checksum.
- **Pure Arch + local `[exdexos-local]` repo pipeline:** Uses only official Arch repositories (`core`, `extra`, `multilib`) plus packages built locally from `packages/` (`exdex-runner` and `brave-bin`) via `makepkg` + `repo-add`. The live image's `/etc/pacman.conf` stays pure Arch (`core`, `extra`, `multilib`) with no dangling `file://` build repo.
- **Minimal KDE Plasma 6 (Wayland) daily-driver experience:** Auto-login live user `exdex` via SDDM into Plasma Wayland with Brave as default browser, Discover + Flatpak (Flathub configured), PipeWire audio, NetworkManager, Bluetooth, and essential KDE utilities—without office/PIM bloat.
- **Out-of-the-box `.exe` / `.msi` & gaming stack:** `exdex-runner` v1.0.0 preinstalled, system-wide MIME associations and `binfmt_misc` active on boot, plus `wine` (WoW64 + `ntsync-autoload`), `wine-gecko`, `wine-mono`, `winetricks`, `umu-launcher`, `bubblewrap`, `gamemode`, `gamescope`, `mangohud`, `vkd3d`, and 32-bit multilib libraries.
- **Open-source GPU & VM compatibility (M1):** 64-bit and 32-bit Mesa + Vulkan drivers (`vulkan-radeon`, `vulkan-intel`, `vulkan-nouveau`, `vulkan-swrast`, `vulkan-icd-loader`) and `qemu-guest-agent` for smooth booting across AMD, Intel, Nouveau, and QEMU/KVM.
- **First-class English & Turkish support:** Both `en_US.UTF-8` and `tr_TR.UTF-8` compiled into the ISO, booting into `en_US.UTF-8` by default with **US (`us`) and Turkish Q (`tr`)** keyboard layouts pre-configured in KDE Plasma, Turkish-complete fonts, and bilingual `exdex-runner` / `.desktop` files.
- **Turnkey build & VM testing:** `scripts/build-iso.sh` and `scripts/test-iso.sh` (QEMU + KVM + UEFI OVMF default, optional `--bios`).

### Non-Goals (Milestone 1)
- Calamares graphical installer, Btrfs subvolume installer layout, or installed-disk Snapper boot entries (Milestone 2).
- Bundling `nvidia-open-dkms` or proprietary NVIDIA drivers inside the Live ISO (Milestone 2).
- Custom KDE branding, custom SDDM theme, Plymouth splash, or bespoke wallpapers (per `GEMINI.md`: default minimal KDE Plasma first, custom configs later).
- GitHub Actions `[exdexos]` pacman repository publishing (separate follow-up).
- AUR helpers (`yay`/`paru`) or third-party repositories (Chaotic-AUR, CachyOS repos).

### Anti-Goals
- **No host-repo leakage:** The developer host runs CachyOS repos; `iso/` must never copy host `/etc/pacman.conf` or reference non-Arch repos.
- **No broken live `pacman`:** The temporary build-time `[exdexos-local]` `file://` repo must never remain active in the live ISO's `/etc/pacman.conf`.
- **No running `makepkg` as root:** `scripts/build-iso.sh` must build packages as the normal user and elevate with `sudo` strictly for `mkarchiso` and root-owned workdir cleanup.
- **No KDE bloat:** Do not pull `plasma-meta` full bundles, KDE PIM, LibreOffice, or unused services.

---

## 3. Constraints & Target Environment

- **Base:** Arch Linux `x86_64` + `[multilib]`, `linux-zen` kernel, `archiso` tooling.
- **Host Build/Test Machine:** Arch-based Linux (`pacman`, `makepkg`, `repo-add`, `qemu-system-x86_64`, `/dev/kvm`, `/usr/share/edk2/x64/OVMF_CODE.4m.fd`, ~617 GB free). Host requires installing `archiso` (`sudo pacman -S archiso`) once before building.
- **Git Hygiene:** `iso/work/`, `iso/out/`, `iso/local-repo/`, and `*.iso` must be git-ignored (`.gitignore` updated to include `iso/local-repo/`). Tracked files under `iso/` must remain clean after a build.
- **Modern `archiso` Compliance:** Do not use deprecated `customize_airootfs.sh`; use `profiledef.sh` (`file_permissions`), `airootfs/` declarative files, systemd unit symlinks, and pacman hooks where build-time actions (such as `locale-gen`) are needed.

---

## 4. Approaches Considered & Selected

### 4.1 Track B Rollout Scope
| Approach | Summary | Trade-off | Decision |
| --- | --- | --- | --- |
| **Two milestones (Live ISO first -> Calamares second)** | Verify bootable Live ISO, KDE, `linux-zen`, EN/TR, and `exdex-runner` in QEMU before adding Calamares + Btrfs/Snapper. | Requires two focused iterations, cleanly isolates live-desktop issues from Calamares/partitioning work. | **Selected** |
| Full installable ISO in one shot | Package Calamares and build live + installable Btrfs/Snapper ISO immediately. | Longer compile/debug cycle and entangled failure modes on the first boot. | Rejected |

### 4.2 GPU Driver Strategy (Milestone 1)
| Approach | Summary | Trade-off | Decision |
| --- | --- | --- | --- |
| **Open-source Mesa + Vulkan + Nouveau** | Ship 64-bit/32-bit Mesa/Vulkan + Nouveau in M1; defer `nvidia-open-dkms` auto-setup to Milestone 2. | ~300 MB smaller ISO, faster builds (no DKMS compile), fewer live Wayland/hybrid-GPU glitches; no live NVIDIA Vulkan. | **Selected** |
| Pre-bundle `nvidia-open-dkms` | Include `linux-zen-headers` + NVIDIA open modules + dual boot entries in M1. | Live NVIDIA Vulkan on RTX 20xx+, at the cost of larger ISO, slower builds, and dual-entry complexity. | Rejected |

### 4.3 Non-Arch Packages (`exdex-runner`, `brave-bin`)
| Approach | Summary | Trade-off | Decision |
| --- | --- | --- | --- |
| **Approach A: Pure Arch + Local `[exdexos-local]` repo from `packages/`** | Maintain `packages/exdex-runner/` and `packages/brave-bin/` PKGBUILDs, build via `makepkg` + `repo-add` into `iso/local-repo/` during ISO build. | 100% pure Arch upstream, zero third-party trust/outage risk, directly establishes the `packages/ -> repo-add` pipeline for Milestone 2 (`calamares`) and CI. Requires bumping `brave-bin` `pkgver`. | **Selected** |
| Approach B: Chaotic-AUR third-party repo | Pull `brave-bin` from Chaotic-AUR keyring/mirrors. | No manual Brave bumps, but adds third-party outage/ABI risk and departs from pure Arch + `[exdexos]`. | Rejected |
| Approach C: Pre-seeded Flatpak Brave | Bake `com.brave.Browser` Flatpak into the ISO. | Auto-updates via Flathub, but adds ~400 MB runtime overhead and sandbox friction when downloading/opening `.exe` files with `exdex-runner`. | Rejected |

---

## 5. Repository & Directory Layout

```text
ExdexOS/
├── .gitignore                                # Adds iso/local-repo/
├── packages/
│   ├── exdex-runner/                         # Existing v1.0.0 PKGBUILD
│   └── brave-bin/                            # New: official Brave Linux amd64 binary PKGBUILD
│       ├── PKGBUILD
│       ├── brave-bin.sh                      # Wrapper enabling Wayland/XWayland auto-detection & user flags
│       └── brave-browser.desktop             # Bilingual (EN/TR) desktop entry
├── iso/
│   ├── profiledef.sh                         # ExdexOS ISO metadata, bootmodes, and file_permissions
│   ├── pacman.conf                           # Clean Arch Linux pacman.conf template (core, extra, multilib)
│   ├── packages.x86_64                       # Categorized minimal ExdexOS Live ISO package list
│   ├── bootstrap_packages.x86_64             # Minimal archiso bootstrap packages (if required by host archiso)
│   ├── grub/                                 # UEFI GRUB boot menu config (ExdexOS entries for linux-zen)
│   ├── syslinux/                             # Legacy BIOS Syslinux boot menu config (ExdexOS entries for linux-zen)
│   ├── efiboot/                              # (If required by host archiso bootmode)
│   └── airootfs/
│       ├── etc/
│       │   ├── hostname                      # exdexos
│       │   ├── os-release                    # ExdexOS identity (ID=exdexos, ID_LIKE=arch)
│       │   ├── locale.gen                    # en_US.UTF-8 and tr_TR.UTF-8 enabled
│       │   ├── locale.conf                   # LANG=en_US.UTF-8
│       │   ├── vconsole.conf                 # KEYMAP=us
│       │   ├── pacman.conf                   # Clean live Arch pacman.conf (core, extra, multilib — no file:// repo)
│       │   ├── passwd / shadow / group / gshadow   # root + live user exdex (uid 1000)
│       │   ├── sudoers.d/10-exdex-live       # Passwordless sudo for %wheel in live session
│       │   ├── sddm.conf.d/10-exdex-autologin.conf # Auto-login exdex into Plasma Wayland (breeze theme)
│       │   ├── mkinitcpio.conf.d/archiso.conf      # archiso initramfs hooks
│       │   ├── mkinitcpio.d/linux-zen.preset       # linux-zen preset for archiso
│       │   ├── systemd/
│       │   │   ├── zram-generator.conf       # Compressed zstd zram swap (up to 4 GiB)
│       │   │   └── system/                   # Enabled service symlinks + Flathub setup unit
│       │   ├── pacman.d/hooks/               # Build-time locale-gen hook so EN/TR locales are precompiled
│       │   ├── xdg/mimeapps.list             # System-wide .exe/.msi -> exdex-runner, http/https -> brave-browser
│       │   └── skel/
│       │       ├── .config/kxkbrc            # US + Turkish Q keyboard layouts in KDE Plasma
│       │       ├── .config/mimeapps.list     # User-level MIME defaults (.exe/.msi + Brave)
│       │       └── Desktop/exdex-manager.desktop   # Convenient live desktop launcher for ExdexOS App Manager
│       └── home/exdex/                       # Pre-seeded live user home matching /etc/skel (owned 1000:1000)
└── scripts/
    ├── build-pkg.sh                          # Existing package build helper
    ├── build-iso.sh                          # Orchestrates local pkg builds -> repo-add -> sudo mkarchiso
    └── test-iso.sh                           # Boots latest ExdexOS ISO in QEMU/KVM (UEFI default, --bios option)
```

---

## 6. Subsystem Specifications

### 6.1 `packages/brave-bin/`
- **Source:** Official Brave GitHub release archive `https://github.com/brave/brave-browser/releases/download/v${pkgver}/brave-browser-${pkgver}-linux-amd64.zip` (starting at current stable `1.101.68`), verified by `sha256sums`.
- **Installation:**
  - Unpacks into `/opt/brave-bin/` with `chrome-sandbox` permissions set appropriately (`4755` if present, or standard Chromium unprivileged userns behavior on `linux-zen`).
  - Installs wrapper `/usr/bin/brave` (and symlink `/usr/bin/brave-browser -> brave`) passing `--ozone-platform-hint=auto` plus any flags from `~/.config/brave-flags.conf`.
  - Installs `/usr/share/applications/brave-browser.desktop` with English + Turkish `Comment[tr]` metadata and icons under `/usr/share/icons/hicolor/`.
- **Metadata:** `arch=('x86_64')`, `depends=('alsa-lib' 'gtk3' 'libxss' 'nss' 'ttf-font')`, `provides=('brave' 'brave-browser')`, `conflicts=('brave')`, `options=('!strip')`.

### 6.2 ISO Package List (`iso/packages.x86_64`)
All packages except `exdex-runner` and `brave-bin` come strictly from official Arch `core`, `extra`, and `multilib`:

1. **Base, Kernel, Boot & Storage:**
   `base`, `linux-zen`, `linux-firmware`, `amd-ucode`, `intel-ucode`, `mkinitcpio-archiso`, `syslinux`, `grub`, `efibootmgr`, `edk2-shell`, `sudo`, `zram-generator`, `btrfs-progs`, `snapper`, `dosfstools`, `ntfs-3g`, `exfatprogs`, `pacman-mirrorlist`, `arch-install-scripts`
2. **Networking, Audio & Hardware:**
   `networkmanager`, `bluez`, `bluez-utils`, `pipewire`, `pipewire-alsa`, `pipewire-pulse`, `pipewire-jack`, `wireplumber`, `lib32-pipewire`, `power-profiles-daemon`, `usbutils`, `pciutils`, `qemu-guest-agent`
3. **Open-Source Graphics & Vulkan (64-bit + 32-bit):**
   `mesa`, `lib32-mesa`, `vulkan-radeon`, `lib32-vulkan-radeon`, `vulkan-intel`, `lib32-vulkan-intel`, `vulkan-nouveau`, `lib32-vulkan-nouveau`, `vulkan-swrast`, `vulkan-icd-loader`, `lib32-vulkan-icd-loader`, `xorg-xwayland`, `mesa-utils`, `vulkan-tools`
4. **Minimal KDE Plasma 6 & Daily-Driver Apps:**
   `plasma-desktop`, `plasma-workspace`, `breeze`, `breeze-gtk`, `kde-gtk-config`, `sddm`, `sddm-kcm`, `kscreen`, `plasma-nm`, `plasma-pa`, `powerdevil`, `bluedevil`, `xdg-desktop-portal-kde`, `polkit-kde-agent`, `qt6-wayland`, `dolphin`, `kio-extras`, `konsole`, `kate`, `ark`, `7zip`, `unzip`, `zip`, `spectacle`, `gwenview`, `discover`, `flatpak`, `packagekit-qt6`, `plasma-systemmonitor`, `kinfocenter`, `xdg-user-dirs`, `brave-bin`
5. **Fonts & EN/TR Support:**
   `ttf-dejavu`, `ttf-liberation`, `noto-fonts`, `noto-fonts-emoji`
6. **Windows `.exe` Integration & Gaming Stack:**
   `exdex-runner`, `wine`, `wine-gecko`, `wine-mono`, `winetricks`, `umu-launcher`, `bubblewrap`, `gamemode`, `lib32-gamemode`, `gamescope`, `mangohud`, `lib32-mangohud`, `vkd3d`, `lib32-vkd3d`, `gst-libav`, `gst-plugins-base`, `gst-plugins-good`, `gst-plugins-bad`, `gst-plugins-ugly`, `lib32-alsa-plugins`, `lib32-libpulse`, `lib32-gnutls`, `lib32-gtk3`, `lib32-libva`, `lib32-ocl-icd`, `lib32-sqlite`
7. **Minimal CLI Tools:**
   `git`, `nano`, `curl`, `wget`

*(Note: Modern Arch `extra/wine` 11.x ships WoW64 and depends on `ntsync-autoload`; `multilib/umu-launcher` pulls its own required `lib32-*` runtime libs.)*

### 6.3 Live Session, Localization, & Integration (`iso/airootfs/`)
- **Live Account:** User `exdex` (`uid=1000`, `gid=1000`), password `exdex`, member of `wheel,audio,video,storage,network,power,gamemode`. `root` password `exdex`. Passwordless sudo for `%wheel` via `/etc/sudoers.d/10-exdex-live`.
- **SDDM Auto-Login:** `/etc/sddm.conf.d/10-exdex-autologin.conf` auto-logs `exdex` into `plasma` (Plasma 6 Wayland) using the default `breeze` theme.
- **Locale & Keyboard (EN/TR):**
  - Both `en_US.UTF-8` and `tr_TR.UTF-8` uncommented in `/etc/locale.gen` and pre-generated during ISO build via an `airootfs` pacman hook (so `/usr/lib/locale/locale-archive` has both locales ready immediately at boot with zero delay).
  - System default `LANG=en_US.UTF-8` in `/etc/locale.conf`.
  - Plasma keyboard layout config (`kxkbrc`) pre-populated with `LayoutList=us,tr` and `DisplayNames=EN,TR` for instant tray switching between US and Turkish Q.
- **Default Associations & `binfmt_misc`:**
  - `/etc/xdg/mimeapps.list` and user `mimeapps.list` map `.exe`/`.msi` MIME types (`application/x-ms-dos-executable`, `application/vnd.microsoft.portable-executable`, `application/x-msdos-program`, `application/x-msi`) to `exdex-runner.desktop` and web links (`http`, `https`, `text/html`) to `brave-browser.desktop`.
  - `exdex-runner` installs `/usr/lib/binfmt.d/exdex-runner.conf`; `systemd-binfmt` automatically registers it on boot.
  - `exdex-manager.desktop` is placed on the live user's Desktop (executable `0755`) for immediate discovery.
- **Enabled Services:** `sddm` (as `display-manager.service`), `NetworkManager`, `bluetooth`, `systemd-timesyncd`, `power-profiles-daemon`, `qemu-guest-agent`, plus a non-blocking one-shot unit (or pre-configured repo file) adding Flathub for Flatpak/Discover.
- **Swap / Memory:** `/etc/systemd/zram-generator.conf` configures a `zstd`-compressed `zram0` swap device (`min(ram / 2, 4096)` MiB) so the live environment stays responsive in 4 GiB VMs and low-RAM hardware.
- **Live `/etc/pacman.conf`:** Contains official Arch `[core]`, `[extra]`, `[multilib]` (`Include = /etc/pacman.d/mirrorlist`), `Color`, and `ParallelDownloads = 5`, with **no** `[exdexos-local]` entry.

### 6.4 Build & QEMU Test Scripts (`scripts/`)
- **`scripts/build-iso.sh`:**
  - Must be invoked as a normal user (exits with an error if `$EUID -eq 0`).
  - Supports `--clean` (wipe `iso/work/` before building), `--skip-pkgs` (skip rebuilding `packages/*` if `iso/local-repo/exdexos-local.db.tar.gz` already exists), and `--only-pkgs` (build local repo only).
  - Checks for `mkarchiso`, `makepkg`, `repo-add` upfront and prints exact installation instructions (`sudo pacman -S archiso`) if missing.
  - Builds `exdex-runner` and `brave-bin` into `iso/local-repo/` via `makepkg`, runs `repo-add iso/local-repo/exdexos-local.db.tar.gz iso/local-repo/*.pkg.tar.zst`.
  - Injects `[exdexos-local]` (pointing to `file://${REPO_ROOT}/iso/local-repo`, `SigLevel = Optional TrustAll`) into a **temporary build-time `pacman.conf`** (never mutating tracked `iso/pacman.conf`) and invokes `sudo mkarchiso` writing work files to `iso/work/` and output ISO to `iso/out/`.
  - Generates a `.sha256` checksum alongside the ISO and fixes ownership of `iso/out/*` back to the invoking user.
- **`scripts/test-iso.sh`:**
  - Automatically picks the newest `iso/out/exdexos-*.iso` (or accepts an explicit `.iso` path).
  - Defaults to UEFI boot (`/usr/share/edk2/x64/OVMF_CODE.4m.fd` + writable copy of `OVMF_VARS.4m.fd` in a temp directory) with `--bios` flag for legacy BIOS testing.
  - Configurable `--ram` (default `4096`), `--cpus` (default `4`), and `--display` (default `gtk`, supporting `sdl`/`spice`).
  - Launches `qemu-system-x86_64` with KVM (`-enable-kvm -cpu host`), VirtIO GPU, USB tablet pointer, VirtIO user-mode networking, and PipeWire/Pulse audio when available.

---

## 7. Verification & Acceptance Criteria

Milestone 1 is complete when all of the following pass with direct evidence:
1. **Static & packaging checks:**
   - `bash -n` passes on `scripts/build-iso.sh`, `scripts/test-iso.sh`, `iso/profiledef.sh`, and `packages/brave-bin/brave-bin.sh`.
   - `packages/exdex-runner` (72 pytest tests in `check()`) and `packages/brave-bin` build cleanly via `makepkg` and index cleanly into `iso/local-repo/exdexos-local.db.tar.gz`.
   - `git status` shows no untracked build artifacts (`iso/work/`, `iso/out/`, `iso/local-repo/` ignored).
2. **ISO build:**
   - `./scripts/build-iso.sh` succeeds end-to-end and outputs `iso/out/exdexos-*.iso` + `.sha256`.
3. **Live boot verification in QEMU/KVM:**
   - `./scripts/test-iso.sh` (UEFI) boots GRUB -> `linux-zen` -> SDDM auto-login -> KDE Plasma 6 Wayland as `exdex`.
   - Inside the live VM (verified via live session / serial or interactive test):
     - `uname -r` reports `linux-zen`.
     - `/etc/os-release` identifies ExdexOS; `/etc/pacman.conf` enables `[multilib]` and has no `file://` local repo.
     - `locale -a` includes both `en_US.utf8` and `tr_TR.utf8`; Plasma displays the EN/TR keyboard switcher.
     - Brave launches cleanly; `exdex-manager` launches in English and switches live to Turkish; `exdex-run` is registered for `.exe`/`.msi` MIME types and `/proc/sys/fs/binfmt_misc/DOSWin` is active.
4. **Documentation sync:**
   - Update `docs/project-structure.md`, `docs/architecture.md`, `docs/setup-log.md`, and `README.md`.

---

## 8. Left to the Builder

The following implementation details are intentionally left to the builder to adapt accurately once `archiso` is installed on the host:
- Matching exact `archiso` `bootmodes`, `grub/grub.cfg`, `syslinux/*.cfg`, and `efiboot/` structure against the host's installed `/usr/share/archiso/configs/releng/` templates (substituting `linux-zen` kernel/initramfs filenames and ExdexOS boot menu labels).
- Choosing the cleanest `mkarchiso` config-injection mechanism for `[exdexos-local]` (e.g., staging a temporary profile copy in `/tmp` vs. `mkarchiso` config flags) while keeping tracked `iso/` files untouched and the live `/etc/pacman.conf` clean.
- Selecting the exact pacman hook trigger for build-time `locale-gen` and removing any temporary build-only hook if desired, provided both `en_US.UTF-8` and `tr_TR.UTF-8` are compiled into `/usr/lib/locale/locale-archive`.
- Choosing the best QEMU VirtIO GPU/display flags (`virtio-vga-gl` vs `virtio-vga` with automatic fallback) for smooth KDE Plasma Wayland rendering on the host.
- Handling Flathub registration cleanly (static `.flatpakrepo` / first-boot oneshot that never blocks boot when offline).
