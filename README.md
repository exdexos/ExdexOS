# ExdexOS

A lightweight, high-performance **Arch Linux–based** distribution built for easy daily usage and seamless Windows `.exe` integration.

## Current Status
- **Track A (`packages/exdex-runner/`) — Implemented (v0.1, 54/54 tests passing):**
  - Two-click `.exe`/`.msi` MIME handler (`exdex-run`) and PySide6 Qt 6 App Manager (`exdex-manager`).
  - PE/MSI installer detection (MSI, Inno Setup, NSIS, WiX, InstallShield, Squirrel, SFX), icon extraction, isolated per-app prefixes, dual-runner (`wine` + `umu-run`/Proton), `bwrap` sandboxing, ephemeral standalone runs, existing-prefix installs, KDE/GNOME search menu sync, Linux Desktop shortcut mirroring, and Arch `PKGBUILD`.
- **Track B (`iso/` — Minimal KDE Plasma + `linux-zen` `archiso`):** Next workstream.

## Quick Local Development (`exdex-runner`)
```bash
cd packages/exdex-runner
# Run full test suite (offscreen Qt)
QT_QPA_PLATFORM=offscreen .venv/bin/pytest -v

# Launch the GUI App Manager
.venv/bin/exdex-manager

# Inspect or run/install a Windows .exe/.msi
.venv/bin/exdex-run --inspect /path/to/setup.exe
.venv/bin/exdex-run /path/to/setup.exe

# Register user-level double-click MIME handling
.venv/bin/exdex-run --register-mime
```

## Documentation
- [Project Rules (`GEMINI.md`)](GEMINI.md)
- [Documentation Index](docs/README.md)
- [Project Structure](docs/project-structure.md)
- [Architecture Overview](docs/architecture.md)
- [Setup & Initialization Log](docs/setup-log.md)
- [`exdex-runner` Design Spec](docs/specs/2026-12-24-exdex-runner-design.md)
- [`exdex-runner` Implementation Plan](docs/plans/2026-12-24-exdex-runner.md)
