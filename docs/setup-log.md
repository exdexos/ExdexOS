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
