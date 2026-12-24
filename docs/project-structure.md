# ExdexOS Project Structure

This document describes the current layout of the `ExdexOS` repository so every contributor and future session knows where files live.

```text
ExdexOS/
├── GEMINI.md                              # Project rules, locked tech stack, Conventional Commits policy
├── README.md                              # Overview, status, quick dev commands, and doc links
├── .gitignore                             # Ignores ISO build outputs, package builds, .venv, caches
├── docs/                                  # Living documentation, specs, plans, and logs
│   ├── README.md                          # Documentation index
│   ├── project-structure.md               # This file
│   ├── architecture.md                    # System architecture & locked decisions
│   ├── setup-log.md                       # Chronological log + session handoff notes
│   ├── specs/
│   │   └── 2026-12-24-exdex-runner-design.md
│   └── plans/
│       └── 2026-12-24-exdex-runner.md
├── iso/                                   # (Next: Track B) archiso profile (Minimal KDE + linux-zen + Calamares)
├── packages/                              # ExdexOS-maintained packages and PKGBUILDs
│   └── exdex-runner/                      # Track A — Windows .exe/.msi integration & Wine/Proton GUI
│       ├── pyproject.toml                 # Python packaging (pefile, PySide6-Essentials, pytest)
│       ├── PKGBUILD                       # Arch Linux package recipe (depends: pyside6, wine, etc.)
│       ├── data/
│       │   ├── exdex-runner.desktop       # MIME handler for .exe and .msi
│       │   ├── exdex-manager.desktop      # App Manager desktop entry
│       │   └── binfmt-exdex-runner.conf   # binfmt_misc rule template for ExdexOS ISO
│       ├── src/exdex_runner/
│       │   ├── paths.py                   # XDG dirs (config, data, cache, applications, localized Desktop)
│       │   ├── models.py                  # Dataclasses: InspectionResult, AppEntry, GlobalSettings, etc.
│       │   ├── profiles.py                # Desktop / Gaming / Low-Spec / Custom presets
│       │   ├── registry.py                # Atomic JSON persistence for apps.json & settings.json
│       │   ├── inspector.py               # PE/.msi installer detection & .ico -> .png extraction
│       │   ├── lnk_parser.py              # Pure-Python Windows MS-SHLLINK (.lnk) parser
│       │   ├── menu_sync.py               # Start Menu/Desktop .lnk diffing, XDG .desktop sync & cleanup
│       │   ├── integration.py             # Capability/Proton/DXVK discovery, MIME registration, prefix hardening
│       │   ├── runner.py                  # Dual-runner (Wine + umu-run), bwrap sandbox, ephemeral runs
│       │   ├── cli.py                     # exdex-run & exdex-manager CLI entrypoints
│       │   └── gui/
│       │       ├── __init__.py            # Proton auto-download confirmation dialog
│       │       ├── prompt_dialog.py       # Smart double-click Install / Run prompt
│       │       ├── manager_window.py      # ExdexOS App Manager main window
│       │       ├── settings_dialog.py     # 5-tab per-app Wine/Proton/Gaming/Sandbox settings
│       │       └── preferences_dialog.py  # Global preferences dialog
│       └── tests/                         # 54 pytest unit & offscreen Qt smoke tests
└── scripts/                               # (Planned) ISO build, QEMU/KVM testing, and repo publishing scripts
```

## Directory Responsibilities

### `docs/`
Holds all living architecture docs, approved specs (`docs/specs/`), implementation plans (`docs/plans/`), and chronological setup/session handoff logs (`docs/setup-log.md`).

### `packages/exdex-runner/`
Complete v0.1 implementation of Track A. Local dev virtualenv lives at `packages/exdex-runner/.venv` (git-ignored, Python 3.13 + `PySide6-Essentials` + `pefile` + `pytest`).

### `iso/` (Track B — Upcoming)
Will contain the `archiso` profile for ExdexOS:
- `profiledef.sh` — ISO metadata and permissions
- `packages.x86_64` — Minimal KDE Plasma, `linux-zen`, `[multilib]`, Calamares, Btrfs/Snapper, Wine/`exdex-runner`
- `airootfs/` — Overlay filesystem (default configs, MIME associations, `binfmt_misc` rules, Calamares branding)

### `scripts/` (Upcoming)
Will contain developer automation for building ISOs, booting test VMs in QEMU/KVM, and publishing the `[exdexos]` pacman repository via GitHub Actions.
