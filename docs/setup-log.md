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

8. **Code Review Hardening, Merge to `main`, and Live Testing Fixes**
   - Ran a fresh whole-branch code review and fixed all Critical & Important findings (`a7aaca5`):
     - Fixed Arch `PKGBUILD` dependency (`python-pyside6` → `pyside6`) and clean `${srcdir}/dist` wheel builds.
     - Hardened `bwrap` mount ordering (safe `/tmp` & `$HOME` launches) and narrowed runtime binds to `wayland-*`/`pipewire-*`/`pulse` (blocking D-Bus/`systemd/private` leaks).
     - Fixed plain-Wine DXVK/VKD3D initialization, `win32` DLL placement, `umu` fallback handling, and clean DLL revert.
     - Fixed `execute_install_flow` to prefer resolved `.lnk` targets over alphabetical fallback `.exe`s, enforced full XDG `.desktop` escaping (`%`, `\`, `"`, newlines), preserved host `XDG_*` caches for `umu-run`, wired `GlobalSettings` & `windows_version`, escaped HTML in `ManagerWindow`, and moved blocking installs onto a `QThread` worker.
   - Merged `feat/exdex-runner` into `main` (fast-forward) and deleted the feature branch.
   - **Live Notepad++ testing fixes (`6a72d67`, `e71afcd`):**
     - Stripped Wine `.lnk` NUL (`\x00`) terminators in `lnk_parser.py` / `menu_sync.py` so generated `.desktop` files pass `desktop-file-validate` cleanly.
     - Resolved `exdex-run` next to `sys.executable` when not on `$PATH` (so `.venv` installs appear in GNOME/KDE app menus immediately).
     - Added Linux Desktop shortcut mirroring: Windows Desktop `.lnk` shortcuts are mirrored as executable (`0o755`) `.desktop` files into the user's localized `XDG_DESKTOP_DIR` (e.g., `~/Masaüstü`) and cleaned up on uninstall.
     - Omitted `bwrap --die-with-parent` on detached launches (`wait=False`, `start_new_session=True`) and bound `$XAUTHORITY` read-only so app-menu launches stay alive and XWayland works cleanly on GNOME and KDE.
   - Verified **54/54 pytest tests passing** with zero warnings.

---

## Session Handoff — Current State & Next Steps

### What Is Ready on `main` (`e71afcd`)
- Clean Git history with Conventional Commits (`main` branch, working tree clean).
- `packages/exdex-runner/` v0.1 is complete, tested (`54 passed`), and installed editable in `packages/exdex-runner/.venv` (Python 3.13 + `PySide6-Essentials` + `pefile` + `pytest`).
- Host dev machine is Arch-based (**CachyOS**) with GNOME Wayland, `wine`, `umu-run`, `gamescope`, `mangohud`, `bwrap`, `magick`, and `uv` available.

### Suggested Next Steps in the New Session
1. **Finish live verification of `exdex-runner`:** Confirm Notepad++ launches cleanly from the app menu, test an `.msi` installer (e.g., 7-Zip) with *"Create Shortcut on Desktop"* checked (verifying `/home/fiatsiz/Masaüstü/*.desktop`), test a portable `.exe` (e.g., PuTTY) in ephemeral mode, and test a small DirectX app/game under the Gaming (`umu-run`) profile.
2. **Start Track B (`iso/`):** Design and build the minimal `archiso` profile (Minimal KDE Plasma + `linux-zen` + `[multilib]` + `exdex-runner` + Calamares Btrfs/Snapper setup) and boot-test it in QEMU/KVM.
3. **Set up `[exdexos]` CI repo:** Add a GitHub Actions workflow to build `packages/exdex-runner/PKGBUILD` and publish the custom pacman repo to GitHub Releases/Pages.
