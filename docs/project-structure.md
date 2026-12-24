# ExdexOS Project Structure

This document describes the layout of the `ExdexOS` repository so every contributor knows where files belong.

```text
ExdexOS/
├── GEMINI.md              # Project rules, Conventional Commits policy, engineering principles
├── README.md              # High-level project introduction and doc links
├── .gitignore             # Ignores ISO build outputs, package artifacts, and local clutter
├── docs/                  # Architecture, structure, decisions, and setup logs
│   ├── README.md          # Documentation index
│   ├── project-structure.md
│   ├── architecture.md
│   └── setup-log.md
├── iso/                   # archiso profile (packages.x86_64, airootfs overlay, bootloader configs)
├── packages/              # PKGBUILDs and source for ExdexOS-specific packages (e.g. .exe manager, configs)
└── scripts/               # Build, VM testing (QEMU/KVM), repo publishing, and dev helper scripts
```

## Directory Responsibilities

### `docs/`
Holds all living design docs, architecture notes, decision records, and setup logs. Any major design change should be reflected here before or alongside code changes.

### `iso/`
Will contain the `archiso` profile used to produce bootable ExdexOS `.iso` images:
- `profiledef.sh` — ISO metadata and permissions
- `packages.x86_64` — Curated base, desktop, gaming, and daily-driver package list
- `airootfs/` — Overlay filesystem (default configs, MIME associations, `binfmt_misc` rules, theme defaults)

### `packages/`
Will contain ExdexOS-maintained packages and `PKGBUILD` recipes, such as:
- The `.exe` launcher / installer detector daemon & CLI
- The Wine/Proton & Game Performance Profile GUI manager
- ExdexOS system defaults, branding, and desktop presets

### `scripts/`
Will contain developer automation:
- Building the `archiso` image cleanly
- Booting built ISOs in QEMU/KVM for quick testing
- Building and signing custom Arch packages for an ExdexOS repository
