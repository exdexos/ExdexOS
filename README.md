<p align="center">
  <img src="assets/branding/ExdexOS-Banner.png" alt="ExdexOS Banner" width="720" />
</p>

# ExdexOS

A lightweight, high-performance **Arch Linux–based** distribution built for easy daily usage, first-class **English & Turkish** support, and seamless Windows `.exe` integration.

## Primary Languages
ExdexOS officially ships with **English (`en`)** and **Turkish (`tr`)** as its primary languages. ExdexOS GUI tools auto-detect the system locale (`LANG` / `LC_ALL`), support instant live switching in **Global Preferences**, and ship bilingual `.desktop` metadata.

## Current Status
- **Track A (`packages/exdex-runner/`) — v1.0.0+ (100/100 tests passing; 140/140 total repo tests):**
  - Two-click `.exe`/`.msi` MIME handler (`exdex-run`) and PySide6 Qt 6 App Manager (`exdex-manager`).
  - Named Wine & Proton discovery (`wine --version`, `compatibilitytool.vdf`, Steam/Flatpak/secondary Steam libraries, Lutris, Heroic, Bottles, `/opt`) with quick selection in the double-click prompt, App Manager, Settings, and Global Preferences.
  - Full **English & Turkish** UI localization with live switching and bilingual `.desktop` entries.
  - PE/MSI installer detection (MSI, Inno Setup, NSIS, WiX, InstallShield, Squirrel, SFX), icon extraction, isolated per-app prefixes, dual-runner (`wine` + `umu-run`/Proton), ephemeral standalone runs, existing-prefix installs, KDE/GNOME search menu sync, Linux Desktop shortcut mirroring, and production-ready Arch `PKGBUILD` + `exdex-runner.install`.
  - **Automatic dependency detection & installation:** 3-layer static PE/CLR/manifest/`.runtimeconfig.json`/sibling DLL/bundled-redist scanner, Wine launch-log error diagnosis, unattended `winetricks -q` + offline bundled installer support, CLI (`--deps-scan`, `--install-deps`), and bilingual `DependenciesDialog`.
  - **Game-focused settings:** Hardened **NTSync** (`PROTON_USE_NTSYNC`/`PROTON_NO_NTSYNC`, `WINE_DISABLE_NTSYNC`, ISO `ntsync.conf` autoload), **VKD3D-Proton** (DX12), pure-Python hybrid-laptop **Discrete GPU** offload (NVIDIA PRIME / AMD `MESA_VK_DEVICE_SELECT`), and dual-path **HDR** support (native KDE Plasma 6 Wayland vs. Gamescope `--hdr-enabled`).
  - **Flatseal-style Sandbox & Lockdown:** 4 ready-made profiles (`Off`, `Low`, `Standard`, `Maximum`) + `Custom`, `Z:` drive removal (`C:\...` path launching & read-only `ExdexStage`), network kill switch (`--unshare-net` / `unshare --net`), minimal `/dev` with full GPU passthrough, private `/tmp`, namespace/capability isolation, customized `pressure-vessel` (`PRESSURE_VESSEL_SHARE_HOME=0`, `PRESSURE_VESSEL_SHARE_PID=0`, RO/RW shares), optional `pressure-vessel` bypass into ExdexOS `bwrap`, and per-folder RO/RW shares.
- **Track B (`iso/` — Minimal KDE Plasma + `linux-zen` `archiso`):**
  - **Milestone 1 (Live ISO) Verified & Booted (19/19 ISO profile & script tests; 91/91 total tests passing):** Pure-Arch `archiso` v92 profile (`bios.syslinux` + `uefi.grub`), `linux-zen`, Minimal KDE Plasma 6 (Wayland) with SDDM auto-login (`exdex`), official Brave package (`packages/brave-bin/`), ExdexOS branding (logo, banner, `kcm-about-distrorc`, Syslinux splash, and `fastfetch` config), open-source 64-bit/32-bit Mesa/Vulkan + Nouveau, EN/TR precompiled locales & US/Turkish Q keyboard switcher, preinstalled `exdex-runner` v1.0.0 + Wine/`umu-launcher`/gaming stack, `zram-generator`, `scripts/build-iso.sh`, and `scripts/test-iso.sh` (QEMU/KVM).
  - **Milestone 2 (Part 1 — `[exdexos]` CI & Pacman Repo):** GitHub Actions PR test suite (`.github/workflows/ci.yml`) and automated `[exdexos]` pacman repository publisher (`.github/workflows/build-repo.yml` -> `repo-x86_64` GitHub Release), wired into live `/etc/pacman.conf` (unsigned during v0.1; see **GPG Signing Roadmap** below).
  - **Milestone 2 (Part 2 — Online Calamares Installer):** Calamares `v3.4.3` (`packages/calamares/`) + self-contained `exdex-calamares-config` (`packages/exdex-calamares-config/`) with custom `pacstrap` online installer module, Btrfs subvolumes (`@`, `@home`, `@log`, `@cache`, `@.snapshots`), GRUB + `grub-btrfs` + `snapper` + `snap-pac`, ExdexOS branding + bilingual EN/TR desktop launcher, optional `netinstall` software groups (Gaming & Proton Suite, NVIDIA Open Kernel Driver `nvidia-open-dkms` with automatic `nvidia_drm.modeset=1`, Multimedia, Developer Essentials), and QEMU virtual disk install testing (`scripts/test-iso.sh --disk`).

## Build & Boot-Test the ExdexOS Live ISO (Track B Milestone 1)
```bash
# 1. Install host build prerequisites (Arch Linux, one-time)
sudo pacman -S --needed archiso grub python-build python-installer python-pytest pyside6

# 2. Build local packages (exdex-runner + brave-bin) and generate the ISO
./scripts/build-iso.sh

# 3. Boot-test the generated ISO in QEMU/KVM (UEFI default; pass --bios for legacy BIOS)
./scripts/test-iso.sh

# 4. Boot-test and perform a full Calamares installation onto a 30 GiB QCOW2 virtual disk
./scripts/test-iso.sh --disk exdexos-test.qcow2 --disk-size 30G

# Run full repository automated tests (ISO profile + CI/repo + Calamares + exdex-runner)
QT_QPA_PLATFORM=offscreen packages/exdex-runner/.venv/bin/pytest tests/ packages/exdex-runner/tests -v
```

### Calamares installation progress

Calamares estimates progress from the number of packages pacman downloads and installs, including dependencies. The percentage can pause during a large download. Calamares logs `pacstrap` output as it runs.

During setup and downloads, ten minutes without output or a recently updated partial download triggers an error showing the last log lines. Check the live system's internet connection and the mirror named in the error before retrying. This timeout ends before pacman installs packages and runs post-install hooks.

To rebuild the ISO after changing the installer configuration or branding, run `./scripts/build-iso.sh --clean --pkg exdex-calamares-config` if the other packages are already in `iso/local-repo/`. Otherwise, run `./scripts/build-iso.sh --clean`.

## Install `exdex-runner` via `PKGBUILD` (Arch Linux / ExdexOS)
```bash
# Build and install directly via makepkg
cd packages/exdex-runner
makepkg -sic

# Or use the repo helper script
./scripts/build-pkg.sh exdex-runner --install

# Optional: apply user-level double-click MIME defaults for your current user
exdex-run --register-mime
```

## Quick Local Development (`exdex-runner`)
```bash
cd packages/exdex-runner
# Run full test suite (offscreen Qt)
QT_QPA_PLATFORM=offscreen .venv/bin/pytest -v

# Check version or launch the GUI App Manager
.venv/bin/exdex-run --version
.venv/bin/exdex-manager

# Inspect, scan dependencies, or run/install a Windows .exe/.msi
.venv/bin/exdex-run --inspect /path/to/setup.exe
.venv/bin/exdex-run --deps-scan /path/to/app.exe
.venv/bin/exdex-run --install-deps <app-id> --auto-safe
.venv/bin/exdex-run /path/to/setup.exe
```

## Security Roadmap: GPG-Signed `[exdexos]` Packages
During v0.1 rapid development, `[exdexos]` serves packages over HTTPS from GitHub Releases (`repo-x86_64`) without PGP signatures (`SigLevel = Optional TrustAll`). Before public beta, ExdexOS will migrate to full cryptographic package and database signing:
1. Generate an offline maintainer master GPG key and a dedicated expiring CI signing subkey.
2. Store the signing subkey in GitHub Actions Secrets and update `.github/workflows/build-repo.yml` to sign every `.pkg.tar.zst` and run `repo-add --sign`, publishing `.sig` assets to `repo-x86_64`.
3. Ship `packages/exdexos-keyring/` installing ExdexOS trust files and populating `pacman-key`.
4. Upgrade `[exdexos]` in `/etc/pacman.conf` to `SigLevel = Required DatabaseRequired`.
