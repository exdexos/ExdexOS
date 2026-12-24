# ExdexOS — Project Guidelines

## Overview
**ExdexOS** is a lightweight, high-performance **Arch Linux–based** distribution designed for effortless daily use and seamless Windows `.exe` / `.msi` integration (double-click execution, installer detection, search menu integration, customizable Wine/Proton settings, and gaming performance profiles).

## Locked Tech Stack
- **Base:** Arch Linux (`x86_64` + `[multilib]`) built via `archiso`
- **Desktop:** Minimal KDE Plasma (default minimal first, custom configs later)
- **Primary Languages:** **English (`en`)** and **Turkish (`tr`)** (first-class bilingual support across ExdexOS tools, GUI apps, `.desktop` files, and future ISO/Calamares defaults)
- **Kernel:** `linux-zen`
- **Installer:** Calamares (with Btrfs subvolume layout)
- **ExdexOS Tools & GUI:** Python + PySide6 (Qt 6)
- **Updates & Rollback:** Btrfs + Snapper bootable pre-update snapshots + GUI updater
- **Custom Repo (`[exdexos]`):** Built via GitHub Actions, hosted on GitHub Releases / Pages

## Git & Commit Rules
- **Always use Conventional Commits** for every commit message:
  ```text
  <type>(<scope>): <short imperative summary>
  ```
- **Examples:**
  - `feat(ui): add Wine prefix settings dialog`
  - `fix(core): handle spaces in .exe file paths`
  - `perf(gaming): add gamescope and gamemode default profile`
  - `docs(arch): document installer detection pipeline`
  - `chore(iso): configure archiso base package list`
- **Allowed types:** `feat`, `fix`, `docs`, `refactor`, `perf`, `test`, `build`, `ci`, `chore`
- **Recommended scopes:** `core`, `ui`, `wine`, `gaming`, `iso`, `pkg`, `scripts`, `docs`, `repo`
- Keep commits atomic and focused on a single logical change.

## Documentation Rules
- Keep `docs/` up to date whenever project structure, architecture, or major design decisions change so co-founders and future sessions always have accurate context.
- Record significant architectural decisions (desktop environment choice, installer choice, Wine/Proton runtime strategy, sandboxing model) in `docs/architecture.md` or dedicated ADRs inside `docs/`.
- Log notable setup or build workflow changes in `docs/setup-log.md`.

## Engineering Principles
- **Arch base, easy daily usage:** Preserve Arch's speed, minimal footprint, and up-to-date packages while hiding raw Arch friction behind sane defaults, graphical tools, and safe update flows.
- **Per-app isolation:** Keep Windows apps and games in isolated Wine/Proton prefixes rather than one shared `~/.wine` prefix, and apply sandboxing defaults to protect the host filesystem.
- **Modular components:** Separate OS image building (`iso/`), custom packages (`packages/`), helper automation (`scripts/`), and documentation (`docs/`).
- **Avoid bloating the base:** Only include packages that directly support ExdexOS's lightweight, high-performance, and daily-driver goals.
