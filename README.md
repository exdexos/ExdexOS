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
- **Track B (`iso/` — Minimal KDE Plasma + `linux-zen` `archiso`):** Next workstream.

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
- [Setup & Initialization Log](docs/setup-log.md)
- [`exdex-runner` Design Spec](docs/specs/2026-12-24-exdex-runner-design.md)
- [`exdex-runner` Implementation Plan](docs/plans/2026-12-24-exdex-runner.md)
