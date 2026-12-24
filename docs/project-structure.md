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
│   └── exdex-runner/                      # Track A — v1.0.0 Windows .exe/.msi integration & Wine/Proton GUI (EN/TR)
│       ├── pyproject.toml                 # Python packaging (v1.0.0; pefile, PySide6-Essentials, pytest)
│       ├── PKGBUILD                       # Arch Linux package recipe (stages cleanly in $srcdir, runs check())
│       ├── exdex-runner.install           # Pacman post_install/upgrade/remove hook (desktop DB + systemd-binfmt)
│       ├── LICENSE                        # MIT license installed to /usr/share/licenses/exdex-runner/
│       ├── README.md                      # Package build & installation guide
│       ├── data/
│       │   ├── exdex-runner.desktop       # Bilingual (EN/TR) MIME handler for .exe and .msi
│       │   ├── exdex-manager.desktop      # Bilingual (EN/TR) App Manager desktop entry
│       │   └── binfmt-exdex-runner.conf   # binfmt_misc rule for /usr/lib/binfmt.d/
│       ├── exdex_runner/                  # Flat Python package layout (avoids makepkg src/ collision)
│       │   ├── __init__.py                # Package version (__version__ = "1.0.0")
│       │   ├── paths.py                   # XDG dirs (config, data, cache, applications, localized Desktop)
│       │   ├── i18n.py                    # English & Turkish localization catalogs and locale auto-detection
│       │   ├── models.py                  # Dataclasses: InspectionResult, RuntimeInstallation, AppEntry, GlobalSettings
│       │   ├── profiles.py                # Desktop / Gaming / Low-Spec / Custom presets
│       │   ├── registry.py                # Atomic JSON persistence for apps.json & settings.json
│       │   ├── inspector.py               # PE/.msi installer detection & .ico -> .png extraction
│       │   ├── lnk_parser.py              # Pure-Python Windows MS-SHLLINK (.lnk) parser
│       │   ├── menu_sync.py               # Start Menu/Desktop .lnk diffing, XDG .desktop sync & cleanup
│       │   ├── integration.py             # Named Wine/Proton/DXVK discovery, MIME registration, prefix hardening
│       │   ├── runner.py                  # Dual-runner (Wine + umu-run), bwrap sandbox, ephemeral runs
│       │   ├── cli.py                     # exdex-run & exdex-manager CLI entrypoints
│       │   └── gui/
│       │       ├── __init__.py            # Proton auto-download confirmation dialog
│       │       ├── runtime_widgets.py     # Reusable named Wine/Proton dropdown selectors & Browse pickers
│       │       ├── prompt_dialog.py       # Smart double-click Install / Run prompt (with Wine/Proton picker)
│       │       ├── manager_window.py      # ExdexOS App Manager main window (quick runtime switcher + live i18n)
│       │       ├── settings_dialog.py     # 5-tab per-app Wine/Proton/Gaming/Sandbox settings
│       │       └── preferences_dialog.py  # Global preferences dialog (language, default Wine & Proton versions)
│       └── tests/                         # 72 pytest unit, i18n parity & offscreen Qt smoke tests
└── scripts/                               # Developer & packaging automation scripts
    └── build-pkg.sh                       # Builds/installs packages/<name> via makepkg
```

## Directory Responsibilities

### `docs/`
Holds all living architecture docs, approved specs (`docs/specs/`), implementation plans (`docs/plans/`), and chronological setup/session handoff logs (`docs/setup-log.md`).

### `packages/exdex-runner/`
Complete **v1.0.0** implementation of Track A, installable directly on Arch Linux / ExdexOS via `makepkg -sic` (or `./scripts/build-pkg.sh exdex-runner --install`). Uses a flat `exdex_runner/` layout so `makepkg`'s `src/` build folder never collides with source files. Local dev virtualenv lives at `packages/exdex-runner/.venv` (git-ignored, Python 3.13 + `PySide6-Essentials` + `pefile` + `pytest`).

### `iso/` (Track B — Upcoming)
Will contain the `archiso` profile for ExdexOS:
- `profiledef.sh` — ISO metadata and permissions
- `packages.x86_64` — Minimal KDE Plasma, `linux-zen`, `[multilib]`, Calamares, Btrfs/Snapper, English/Turkish locales, Wine/`exdex-runner`
- `airootfs/` — Overlay filesystem (default configs, MIME associations, `binfmt_misc` rules, Calamares branding)

### `scripts/`
Contains developer and packaging automation:
- `build-pkg.sh` — Builds (and optionally installs with `--install`) any Arch package under `packages/<name>/` via `makepkg`.
