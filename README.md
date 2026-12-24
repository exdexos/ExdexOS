<p align="center">
  <img src="assets/branding/ExdexOS-Banner.png" alt="ExdexOS Banner" width="720" />
</p>

# ExdexOS

A lightweight, high-performance **Arch Linux–based** distribution built for easy daily usage, first-class **English & Turkish** support, and seamless Windows `.exe` integration.

## Primary Languages
ExdexOS officially ships with **English (`en`)** and **Turkish (`tr`)** as its primary languages. ExdexOS GUI tools auto-detect the system locale (`LANG` / `LC_ALL`), support instant live switching in **Global Preferences**, and ship bilingual `.desktop` metadata.

## Current Status
- **Track A (`packages/exdex-runner/`) — v1.0.0 Released (72/72 tests passing):**
  - Two-click `.exe`/`.msi` MIME handler (`exdex-run`) and PySide6 Qt 6 App Manager (`exdex-manager`).
  - Named Wine & Proton discovery (`wine --version`, `compatibilitytool.vdf`, Steam/Flatpak/secondary Steam libraries, Lutris, Heroic, Bottles, `/opt`) with quick selection in the double-click prompt, App Manager, Settings, and Global Preferences.
  - Full **English & Turkish** UI localization with live switching and bilingual `.desktop` entries.
  - PE/MSI installer detection (MSI, Inno Setup, NSIS, WiX, InstallShield, Squirrel, SFX), icon extraction, isolated per-app prefixes, dual-runner (`wine` + `umu-run`/Proton), `bwrap` sandboxing, ephemeral standalone runs, existing-prefix installs, KDE/GNOME search menu sync, Linux Desktop shortcut mirroring, and production-ready Arch `PKGBUILD` + `exdex-runner.install`.
- **Track B (`iso/` — Minimal KDE Plasma + `linux-zen` `archiso`):**
  - **Milestone 1 (Live ISO) Verified & Booted (19/19 ISO profile & script tests; 91/91 total tests passing):** Pure-Arch `archiso` v92 profile (`bios.syslinux` + `uefi.grub`), `linux-zen`, Minimal KDE Plasma 6 (Wayland) with SDDM auto-login (`exdex`), official Brave package (`packages/brave-bin/`), ExdexOS branding (logo, banner, `kcm-about-distrorc`, Syslinux splash, and `fastfetch` config), open-source 64-bit/32-bit Mesa/Vulkan + Nouveau, EN/TR precompiled locales & US/Turkish Q keyboard switcher, preinstalled `exdex-runner` v1.0.0 + Wine/`umu-launcher`/gaming stack, `zram-generator`, `scripts/build-iso.sh`, and `scripts/test-iso.sh` (QEMU/KVM).
  - **Milestone 2 (Part 1 — `[exdexos]` CI & Pacman Repo):** GitHub Actions PR test suite (`.github/workflows/ci.yml`) and automated `[exdexos]` pacman repository publisher (`.github/workflows/build-repo.yml` -> `repo-x86_64` GitHub Release), wired into live `/etc/pacman.conf` (unsigned during v0.1; see [docs/roadmap.md](docs/roadmap.md) for the GPG signing roadmap).
  - **Milestone 2 (Part 2 — Next):** Online Calamares installer (`packages/calamares/`), Btrfs subvolumes (`@`, `@home`, `@log`, `@cache`, `@.snapshots`), GRUB + `grub-btrfs` + `snapper` + `snap-pac`, and optional NVIDIA (`nvidia-open-dkms`) setup.

## Build & Boot-Test the ExdexOS Live ISO (Track B Milestone 1)
```bash
# 1. Install host build prerequisites (Arch Linux, one-time)
sudo pacman -S --needed archiso grub python-build python-installer python-pytest pyside6

# 2. Build local packages (exdex-runner + brave-bin) and generate the ISO
./scripts/build-iso.sh

# 3. Boot-test the generated ISO in QEMU/KVM (UEFI default; pass --bios for legacy BIOS)
./scripts/test-iso.sh

# Run full repository automated tests (ISO profile + exdex-runner)
QT_QPA_PLATFORM=offscreen packages/exdex-runner/.venv/bin/pytest tests/test_live_iso.py packages/exdex-runner/tests -v
```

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

# Inspect or run/install a Windows .exe/.msi
.venv/bin/exdex-run --inspect /path/to/setup.exe
.venv/bin/exdex-run /path/to/setup.exe
```

## Documentation
- [Project Rules (`GEMINI.md`)](GEMINI.md)
- [Documentation Index](docs/README.md)
- [Project Structure](docs/project-structure.md)
- [Architecture Overview](docs/architecture.md)
- [Roadmap (incl. GPG Signing Plan)](docs/roadmap.md)
- [Setup & Initialization Log](docs/setup-log.md)
- [`exdex-runner` Design Spec](docs/specs/2026-12-24-exdex-runner-design.md)
- [`exdex-runner` Implementation Plan](docs/plans/2026-12-24-exdex-runner.md)
- [ExdexOS Live ISO (M1) Design Spec](docs/specs/2026-12-24-exdexos-live-iso-design.md)
- [ExdexOS Live ISO (M1) Implementation Plan](docs/plans/2026-12-24-exdexos-live-iso.md)
