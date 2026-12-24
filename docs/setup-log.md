# ExdexOS Setup & Initialization Log

This log documents the chronological steps taken to initialize and configure the ExdexOS repository.

## 2026-12-24 — Project Initialization

1. **Selected Base & Identity**
   - Base distribution: **Arch Linux** (targeting easier daily usage than raw Arch, while staying lightweight and high-performance).
   - Distribution name: **ExdexOS**.

2. **Created Directory Structure**
   - Created project root at `ExdexOS/`.
   - Created top-level directories:
     - `docs/` — Architecture, project layout, and setup documentation.
     - `iso/` — Placeholder for the `archiso` build profile.
     - `packages/` — Placeholder for custom ExdexOS `PKGBUILD`s and app sources.
     - `scripts/` — Placeholder for build, VM testing, and release scripts.
   - Added `.gitkeep` files to empty scaffold directories so Git tracks the layout.

3. **Added Project Rules & Repo Hygiene**
   - Created `GEMINI.md` defining ExdexOS project context, **Conventional Commits** rules (`feat(ui): ...`, `fix(core): ...`, etc.), documentation upkeep expectations, and core engineering principles.
   - Created `README.md` with project overview and documentation links.
   - Created `.gitignore` covering `archiso` build outputs (`iso/work/`, `iso/out/`, `*.iso`), Arch package build artifacts, and editor/OS clutter.

4. **Authored Initial Documentation**
   - `docs/README.md` — Documentation index.
   - `docs/project-structure.md` — Repository structure and directory roles.
   - `docs/architecture.md` — Initial architecture covering Arch base, `.exe` execution & installer detection pipeline, gaming performance profiles, security considerations, and open decisions.
   - `docs/setup-log.md` — This initialization log.

5. **Initialized Git Repository**
   - Ran `git init -b main` inside `ExdexOS/`.
   - Created the initial commit following the Conventional Commits format (`chore(repo): initialize ExdexOS project structure and documentation`).

6. **Locked Core Architecture Decisions**
   - Finalized all core technical choices in `docs/architecture.md` and `GEMINI.md`:
     - **Desktop Environment:** Minimal KDE Plasma (default minimal initially, custom configs later)
     - **Kernel:** `linux-zen`
     - **Installer:** Calamares
     - **ExdexOS Tools / GUI Stack:** Python + PySide6 (Qt 6)
     - **Updates & Safety:** Btrfs + Snapper bootable pre-update snapshots + GUI updater
     - **Custom Package Repo (`[exdexos]`):** GitHub Actions + GitHub Releases / Pages

7. **Implemented Track A (`packages/exdex-runner/`) v0.1**
   - Approved design spec (`docs/specs/2026-12-24-exdex-runner-design.md`) and TDD plan (`docs/plans/2026-12-24-exdex-runner.md`).
   - Built modular Python + PySide6 (Qt 6) package under `packages/exdex-runner/`:
     - XDG paths, typed models, built-in performance profiles (`Desktop`, `Gaming`, `Low-Spec`, `Custom`), and atomic `apps.json`/`settings.json` registry.
     - `pefile`-based PE/MSI installer detector (Inno Setup, NSIS, WiX, InstallShield, Squirrel, SFX, manifest/filename heuristics) and `.ico` → `.png` icon extractor.
     - Pure-Python MS-SHLLINK `.lnk` parser and KDE search menu `.desktop` sync (scanning both `users/<user>` and `users/steamuser`, uninstaller filtering, fallback `.exe` discovery, idempotent uninstall cleanup).
     - System capability / Proton / DXVK discovery, user-level `--register-mime`, prefix `$HOME` symlink hardening, dual-runner (`wine` + `umu-run`) launcher with `bwrap`/isolated `HOME` sandboxing, and ephemeral temporary prefix cleanup.
     - PySide6 Qt 6 GUI (`PromptDialog`, `ManagerWindow`, `SettingsDialog`, `PreferencesDialog`), `exdex-run`/`exdex-manager` CLIs, desktop MIME/binfmt data files, and Arch `PKGBUILD`.
