# ExdexOS Project Structure

This document describes the current layout of the `ExdexOS` repository so every contributor and future session knows where files live.

```text
ExdexOS/
├── GEMINI.md                              # Project rules, locked tech stack, Conventional Commits policy
├── README.md                              # Overview, banner, status, quick dev commands, and doc links
├── .gitignore                             # Ignores ISO build outputs, package builds, .venv, caches
├── .github/
│   └── workflows/
│       ├── ci.yml                         # PR/main pytest CI suite in archlinux:base-devel
│       └── build-repo.yml                 # Builds packages/* and publishes [exdexos] to repo-x86_64 Release
├── assets/
│   └── branding/                          # Official ExdexOS logo & banner (PNG + SVG) and fastfetch ASCII logo
├── docs/                                  # Living documentation, specs, plans, roadmap, and logs
│   ├── README.md                          # Documentation index
│   ├── roadmap.md                         # Milestones & GPG-signed [exdexos] packages roadmap
│   ├── project-structure.md               # This file
│   ├── architecture.md                    # System architecture & locked decisions
│   ├── setup-log.md                       # Chronological log + session handoff notes
│   ├── specs/
│   │   ├── 2026-12-24-exdex-runner-design.md
│   │   └── 2026-12-24-exdexos-live-iso-design.md
│   └── plans/
│       ├── 2026-12-24-exdex-runner.md
│       └── 2026-12-24-exdexos-live-iso.md
├── iso/                                   # Track B (M1) — archiso v92 profile (Minimal KDE + linux-zen + EN/TR)
│   ├── profiledef.sh                      # ISO metadata, bootmodes (bios.syslinux + uefi.grub), file_permissions
│   ├── pacman.conf                        # Clean pure-Arch pacman.conf template (core, extra, multilib)
│   ├── packages.x86_64                    # Categorized minimal Live ISO package manifest
│   ├── grub/                              # UEFI GRUB boot configs (linux-zen)
│   ├── syslinux/                          # Legacy BIOS Syslinux boot configs (linux-zen)
│   └── airootfs/                          # Declarative live overlay (KDE, SDDM, EN/TR, MIME, zram, systemd, hooks)
├── packages/                              # ExdexOS-maintained packages and PKGBUILDs
│   ├── brave-bin/                         # Official Brave Linux amd64 binary PKGBUILD (Wayland wrapper + EN/TR .desktop)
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
├── scripts/                               # Developer, packaging, ISO build & VM test automation
│   ├── build-pkg.sh                       # Builds/installs packages/<name> via makepkg
│   ├── build-iso.sh                       # Builds packages/ into iso/local-repo/ and runs sudo mkarchiso
│   └── test-iso.sh                        # Boots newest ExdexOS ISO in QEMU/KVM (UEFI OVMF default, --bios)
└── tests/
    └── test_live_iso.py                   # Automated pytest checks for packages/brave-bin, iso/, and ISO scripts
```

## Directory Responsibilities

### `docs/`
Holds all living architecture docs, approved specs (`docs/specs/`), implementation plans (`docs/plans/`), and chronological setup/session handoff logs (`docs/setup-log.md`).

### `packages/`
- `packages/exdex-runner/` — Complete **v1.0.0** implementation of Track A, installable directly on Arch Linux / ExdexOS via `makepkg -sic` (or `./scripts/build-pkg.sh exdex-runner --install`). Uses a flat `exdex_runner/` layout so `makepkg`'s `src/` build folder never collides with source files. Local dev virtualenv lives at `packages/exdex-runner/.venv` (git-ignored, Python 3.13 + `PySide6-Essentials` + `pefile` + `pytest`).
- `packages/brave-bin/` — Official Brave Linux `amd64` binary release (`1.101.68`) with verified SHA-256 checksum, `--ozone-platform-hint=auto` Wayland wrapper (`/usr/bin/brave`), and bilingual EN/TR `.desktop` entry.

### `iso/` (Track B — Milestone 1 Ready)
Contains the `archiso` v92 profile for ExdexOS Live ISO:
- `profiledef.sh` — ExdexOS ISO metadata, hybrid UEFI GRUB + BIOS Syslinux bootmodes, `zstd` squashfs, and explicit `file_permissions`.
- `pacman.conf` — Clean pure-Arch repository template (`core`, `extra`, `multilib`); `scripts/build-iso.sh` appends `[exdexos-local]` only to a temporary build-time copy passed via `mkarchiso -C`.
- `packages.x86_64` — Minimal KDE Plasma 6 (Wayland), `linux-zen`, `[multilib]`, open-source 64-bit/32-bit Mesa/Vulkan + Nouveau, Brave, `exdex-runner`, Wine/`umu-launcher`/`bubblewrap`/gaming tools, `btrfs-progs`/`snapper`, `zram-generator`.
- `airootfs/` — Declarative overlay filesystem (OS identity via self-cleaning build-time pacman hook, live user `exdex` with SDDM auto-login, EN/TR locales & US/Turkish Q Plasma keyboard layouts, system-wide `.exe`/`.msi` & Brave MIME defaults, Flathub unit, clean pure-Arch live `/etc/pacman.conf`).

### `scripts/`
Contains developer, packaging, and ISO automation:
- `build-pkg.sh` — Builds (and optionally installs with `--install`) any Arch package under `packages/<name>/` via `makepkg`.
- `build-iso.sh` — Builds `packages/exdex-runner` and `packages/brave-bin` into `iso/local-repo/` as a non-root user, runs `repo-add`, invokes `sudo mkarchiso`, and writes a `.sha256` checksum.
- `test-iso.sh` — Boots the newest `iso/out/exdexos-*.iso` in QEMU/KVM with UEFI OVMF by default (or `--bios`).
