# ExdexOS — `exdex-runner` Design Specification

**Date:** 2026-12-24  
**Track:** Track A — Windows `.exe` / `.msi` Integration & Wine/Gaming Manager  
**Status:** Approved

---

## 1. Intent & Why

ExdexOS aims to make running and installing Windows `.exe` and `.msi` software on Arch Linux feel effortless—comparable to native apps—while staying lightweight, fast, and customizable for gamers and power users.

Today on Linux, users have to manually juggle Wine prefixes, Bottles, Lutris, Steam non-Steam games, environment variables, and `.desktop` shortcuts. `exdex-runner` unifies all of this into a single native KDE Plasma (Qt 6) subsystem: double-click an `.exe` or `.msi`, let ExdexOS recognize whether it is an installer or standalone app, run or install it in an isolated prefix, automatically publish its shortcuts to the KDE search menu, and expose clean per-app Wine/Proton and gaming performance controls.

---

## 2. Goals, Non-Goals, and Anti-Goals

### Goals
- **Two-click `.exe` / `.msi` execution:** Double-clicking any Windows executable or MSI launches `exdex-runner` directly via desktop MIME integration (and `binfmt_misc` on the full ExdexOS ISO).
- **Automatic installer recognition:** Accurately detect `.msi` and major Windows installer formats (Inno Setup, NSIS, InstallShield, WiX, Squirrel/Electron, self-extracting setups) and guide or automate system installation.
- **Automatic search menu integration:** Discover shortcuts created during installation (or pin portable `.exe`s on request) and create clean KDE/XDG `.desktop` entries with extracted icons so apps appear immediately in the search menu.
- **Dual-runner flexibility:** Default to lightweight `wine` for desktop apps and `umu-run` (Proton) for games, switchable per app at any time.
- **Gaming performance profiles:** Built-in presets (*Desktop*, *Gaming*, *Low-Spec*, *Custom*) integrating DXVK/VKD3D-Proton, `gamemode`, `gamescope`, `mangohud`, and sync primitives (Esync/Fsync/NTSync).
- **Full Wine customization:** Users can customize runner, Proton path, Windows version, DLL overrides, environment variables, virtual desktop, and open `winecfg` / prefix folders per app.
- **Safe isolation by default:** Every app/game lives in its own isolated prefix under `~/.local/share/exdex/prefixes/` with optional `bubblewrap` (`bwrap`) filesystem isolation and restricted `Z:` drive access.
- **Clean uninstall:** Removing an app deletes its prefix, `.desktop` menu entries, extracted icons, and registry metadata cleanly.

### Non-Goals (v0.1)
- Bypassing kernel-level Windows anti-cheat systems (unsupported on Linux).
- Managing Steam/Epic/GOG/EA store downloads or DRM libraries (users can still install standalone store/game `.exe`s).
- Downloading/compiling Wine/Proton builds inside `exdex-runner` v0.1 (v0.1 discovers system `wine`, `umu-run`, and installed Proton directories such as `~/.steam/steam/compatibilitytools.d` or `/usr/share/steam/compatibilitytools.d`, with custom path selection).
- Full `winetricks` GUI replacement (v0.1 can launch `winetricks` for a prefix if installed, and lets users set DLL overrides directly).

### Anti-Goals
- **No shared global `~/.wine` dumping ground:** Apps must never pollute a single shared prefix by default.
- **No silent host-filesystem exposure:** Double-clicking an untrusted `.exe` must not silently grant unrestricted write access to `$HOME` when sandboxing is enabled.
- **No hard crashes when optional gaming tools are missing:** Missing `gamemoderun`, `gamescope`, or `mangohud` must degrade gracefully with clear UI indicators.

---

## 3. Constraints & Target Environment

- **Target OS:** ExdexOS (Arch Linux `x86_64` + `[multilib]`, Minimal KDE Plasma on Wayland/X11, `linux-zen`).
- **Development/Test Host:** Arch-based Linux (CachyOS), Python 3.14, `pefile`, `wine`, `umu-run`, `gamescope`, `mangohud`, `bwrap`, `magick` available; `pyside6` to be installed as dependency (`python-pyside6` on Arch or virtualenv).
- **Tech Stack (Locked):** Python 3 + PySide6 (Qt 6) for native KDE Plasma appearance and rapid 2-person iteration.
- **Packaging Target:** Standard Python package (`pyproject.toml`) inside `packages/exdex-runner/` accompanied by an Arch `PKGBUILD` so it installs cleanly into both dev machines and the ExdexOS ISO.

---

## 4. Approaches Considered & Selected

### 4.1 Runtime Backend
| Approach | Summary | Trade-off | Decision |
| --- | --- | --- | --- |
| **Dual-runner (`wine` + `umu-run`/Proton)** | Use `wine` by default for desktop apps and `umu-run`/Proton for games; switchable per app. | Slightly more runner-adapter code, best balance of fast utility startup and high game compatibility. | **Selected** |
| `umu-run` / Proton only | Single runtime for all `.exe`s. | Heavier startup and disk overhead for tiny Windows utilities. | Rejected |
| Plain `wine` only | Minimal dependencies. | Poor out-of-the-box game compatibility without manually maintaining DXVK/VKD3D/Proton fixes. | Rejected |

### 4.2 Double-Click UX for Installers
| Approach | Summary | Trade-off | Decision |
| --- | --- | --- | --- |
| **Smart Prompt + Auto-install toggle** | Show a fast native Qt prompt when an installer is detected (showing app name, profile picker, Install button, and optional "Auto-install next time" preference). Unregistered portable `.exe`s can run immediately or be pinned to the menu. | One extra click on first install (unless auto-install is enabled), much safer and clearer profile selection. | **Selected** |
| Zero-prompt fully automatic | Always create a prefix and launch detected installers silently. | Risky for accidental clicks and forces users to change Desktop vs Gaming profiles after install. | Rejected |

---

## 5. Package & Directory Layout

All Track A code lives under `packages/exdex-runner/`:

```text
packages/exdex-runner/
├── pyproject.toml
├── PKGBUILD
├── data/
│   ├── exdex-runner.desktop            # MIME handler for .exe and .msi
│   ├── exdex-manager.desktop           # ExdexOS Windows App Manager menu entry
│   └── binfmt-exdex-runner.conf        # Optional binfmt_misc template for ExdexOS ISO
├── src/exdex_runner/
│   ├── __init__.py
│   ├── paths.py                        # XDG data/config/cache paths
│   ├── models.py                       # Dataclasses: InspectionResult, AppEntry, Profiles, GlobalSettings
│   ├── inspector.py                    # PE/.msi installer detection, metadata & icon extraction
│   ├── registry.py                     # Persistent app & prefix registry + global settings
│   ├── profiles.py                     # Built-in Desktop / Gaming / Low-Spec profile presets
│   ├── runner.py                       # Command/env builder + execution for wine, umu-run, bwrap, gaming wrappers
│   ├── lnk_parser.py                   # Pure-Python Windows .lnk (MS-SHLLINK) parser
│   ├── menu_sync.py                    # Prefix shortcut diffing & XDG .desktop generation/cleanup
│   ├── integration.py                  # User-level xdg-mime registration & system tool discovery
│   ├── cli.py                          # exdex-run & exdex-manager entrypoints
│   └── gui/
│       ├── __init__.py
│       ├── prompt_dialog.py            # Smart double-click Install / Run prompt
│       ├── manager_window.py           # ExdexOS App Manager main window
│       ├── settings_dialog.py          # Per-app Wine/Proton & performance settings dialog
│       └── preferences_dialog.py       # Global preferences (auto-install, default runners, sandbox)
└── tests/
    ├── test_inspector.py
    ├── test_lnk_parser.py
    ├── test_registry.py
    ├── test_runner.py
    ├── test_menu_sync.py
    └── test_gui_smoke.py
```

---

## 6. Data Model & Filesystem Layout

### User Directories (XDG-compliant)
- **Config:** `~/.config/exdex/settings.json`
  - `auto_install_detected: bool` (default: `false`)
  - `default_desktop_runner: "wine" | "umu"` (default: `"wine"`)
  - `default_game_runner: "wine" | "umu"` (default: `"umu"`)
  - `default_proton_path: str | null` (auto-discovered if null)
  - `default_sandbox_enabled: bool` (default: `true`)
  - `auto_pin_portable_apps: bool` (default: `false`)
- **Data:** `~/.local/share/exdex/`
  - `apps.json` — Registry of installed/pinned Windows apps & games (atomic write via temp file + rename).
  - `prefixes/<app-id>/` — Dedicated persistent Wine/Proton prefix per installed or pinned app.
  - `icons/<app-id>.png` — Extracted application icons.
  - `logs/<app-id>.log` — Last launch stdout/stderr log for easy troubleshooting in the UI.
- **Cache (Ephemeral Runs):** `~/.cache/exdex/tmp-prefixes/<run-id>/`
  - Temporary prefixes created for unpinned **Run Standalone** launches; removed cleanly once the app exits (`wineserver -w` for `wine`) and never written to `apps.json`.
- **Search Menu Shortcuts:** `~/.local/share/applications/exdex-<app-id>[-<slug>].desktop`

### `AppEntry` Schema (stored in `apps.json`)
- `id: str` (slug + short unique suffix, e.g. `notepadpp-a1b2`)
- `name: str`
- `source_path: str` (original `.exe`/`.msi` or primary installed `.exe` inside prefix)
- `working_dir: str | null`
- `prefix_path: str`
- `kind: "installed" | "portable"`
- `profile: "desktop" | "gaming" | "low_spec" | "custom"`
- `runner: "wine" | "umu"`
- `proton_path: str | null`
- `wine_binary: str | null` (defaults to system `wine`)
- `windows_version: str` (e.g. `"win10"`, `"win11"`, `"win7"`)
- `wine_arch: "win64" | "win32"` (default `"win64"`)
- `dxvk: bool`
- `vkd3d: bool`
- `esync: bool`
- `fsync: bool`
- `ntsync: bool`
- `virtual_desktop: str | null` (e.g. `"1920x1080"` or `null`)
- `dll_overrides: dict[str, str]` (e.g. `{"d3d11": "n,b"}`)
- `env_vars: dict[str, str]`
- `extra_args: list[str]`
- `gamemode: bool`
- `gamescope: bool`
- `gamescope_args: list[str]` (e.g. `["-f", "-W", "1920", "-H", "1080"]`)
- `mangohud: bool`
- `sandbox_enabled: bool`
- `sandbox_extra_paths: list[str]` (optional host folders explicitly shared with the app)
- `icon_path: str | null`
- `desktop_files: list[str]` (exact `.desktop` paths owned by this app for clean uninstall)

---

## 7. Subsystem Design

### 7.1 PE / Installer Inspector (`inspector.py`)
Given any file path, returns an `InspectionResult`:
- `is_valid_windows_binary: bool`
- `file_type: "msi" | "pe_exe" | "unknown"`
- `classification: "installer" | "application" | "ambiguous"`
- `installer_framework: str | null` (e.g. `"MSI"`, `"Inno Setup"`, `"NSIS"`, `"InstallShield"`, `"WiX"`, `"Squirrel"`, `"SFX"`)
- `confidence: float` (`0.0`–`1.0`)
- `app_name: str` (from PE `StringFileInfo` `ProductName` / `FileDescription`, falling back to cleaned filename)
- `architecture: "x86" | "x64" | "unknown"`
- `requires_admin: bool` (from embedded XML manifest `requireAdministrator` / `highestAvailable`)
- `icon_bytes: bytes | null` (raw `.ico` reconstructed from PE `RT_GROUP_ICON` + `RT_ICON` resources via `pefile`)

**Detection Signals (layered heuristics):**
1. `.msi` extension or OLE2 compound file magic → `installer` (`confidence = 1.0`, `"MSI"`).
2. PE binary parsed via `pefile` + bounded binary signature scan (sections + overlay tail/head) for known installer markers:
   - **Inno Setup:** `"Inno Setup Setup Data"`, `"Inno Setup Messages"`
   - **NSIS:** `"NullsoftInst"`, `.ndata` section
   - **InstallShield:** `"InstallShield"`, `"ISSetup"`
   - **WiX / Burn:** `"WixBundle"`, `".wixburn"`
   - **Squirrel / Electron:** `"Squirrel"`, `"Update.exe"` metadata
   - **7-Zip / WinRAR SFX:** `";!@Install@!UTF-8!"`, `"Rar!"` + setup manifest
3. Manifest & filename tie-breakers: `requireAdministrator` manifest + filename matching `setup|install|installer|update|redist` → `installer` (moderate confidence); plain PE without installer markers → `application`; ambiguous cases return `ambiguous` so the Smart Prompt offers both *"Install to System"* and *"Run Standalone"*.

**Icon Extraction:**
- Reconstruct `.ico` bytes directly in Python from PE `RT_GROUP_ICON` / `RT_ICON` entries (picking the highest resolution/color-depth entry) and save as `.png` via Qt `QImage.fromData()` (or `magick` fallback in headless CLI). No `wrestool` dependency required.

### 7.2 Built-In Performance Profiles (`profiles.py`)
| Profile | Default Runner | DXVK / VKD3D | Sync | Wrappers |
| --- | --- | --- | --- | --- |
| **Desktop** | `wine` | Off (user toggle if installed) | Esync + Fsync | None |
| **Gaming** | `umu` (Proton) | On (built into Proton) | Esync + Fsync + NTSync (if kernel supports) | `gamemode` (if installed), optional `gamescope` & `mangohud` |
| **Low-Spec** | `wine` | DXVK On (if system DXVK installed), VKD3D Off | Esync + Fsync | `gamemode` (if installed), MangoHud/Gamescope Off |
| **Custom** | User-selected | User-selected | User-selected | User-selected |

Switching a profile updates the preset fields while allowing the user to customize any individual setting afterward (automatically switching the label to `custom`).

### 7.3 Runtime Launcher, DXVK/VKD3D & Sandboxing (`runner.py`)
- **Command assembly:**
  - `wine` mode: `[wine_binary, target_exe, *extra_args]` (or `[wine_binary, "msiexec", "/i", target_msi]` for `.msi` files).
  - `umu` mode: `["umu-run", target_exe, *extra_args]` with `WINEPREFIX`, `PROTONPATH` (auto-discovered or configured), `GAMEID=0` (or user override). For `.msi` under `umu`, passes `msiexec /i <path>`.
  - Environment construction merges profile defaults + `WINEPREFIX` + `WINEARCH` + `WINEDLLOVERRIDES` + `WINEESYNC`/`WINEFSYNC`/`WINENTSYNC` + user `env_vars`.
  - Wrappers applied in safe outer-to-inner order when enabled *and* binary exists on `$PATH`:
    1. `gamescope <args> --`
    2. `gamemoderun`
    3. `mangohud`
    4. Optional `bwrap` sandbox (for `wine` mode; see Sandboxing below).
- **DXVK & VKD3D-Proton provisioning *(engineering call)*:**
  - Under `umu` (Proton): DXVK and VKD3D-Proton are built into Proton and toggled cleanly via env vars (`PROTON_USE_WINED3D=1` when `dxvk=False`; `PROTON_NO_D3D12=1` when `vkd3d=False`).
  - Under plain `wine`: `integration.py` discovers system DXVK / VKD3D-Proton installations (`/usr/share/dxvk`, `/usr/share/vkd3d-proton`, or `setup_dxvk`/`setup_vkd3d_proton`). Enabling DXVK/VKD3D copies/symlinks DLLs into the prefix's `system32`/`syswow64` and adds native `WINEDLLOVERRIDES`; disabling removes the overrides and runs `wineboot -u` to restore Wine builtin DLLs. If system DXVK/VKD3D packages are not present, the toggles are disabled for `wine` with a tooltip recommending `dxvk-bin` or switching to `umu` (Proton).
- **Missing `umu-run` or local Proton *(engineering call)*:**
  - If `umu-run` is missing from `$PATH`, `umu` is disabled in the UI with a tooltip and launches gracefully fall back to `wine`.
  - If `umu-run` is present but no local Proton directory is found in standard paths (`~/.steam/steam/compatibilitytools.d`, `~/.local/share/Steam/compatibilitytools.d`, `/usr/share/steam/compatibilitytools.d`, Steam `common/Proton*`), show a clear first-run confirmation dialog before letting `umu-run` auto-download `GE-Proton` (~400 MB) — with a 1-click option to run with `wine` instead if offline.
- **Prefix isolation & sandboxing contract *(engineering call)*:**
  - On prefix initialization when `sandbox_enabled=True` (for **both** `wine` and `umu`), replace Wine's default `users/<user>/{Desktop,Documents,Downloads,Music,Pictures,Videos}` symlinks to `$HOME/*` with real prefix-local directories so apps cannot read/write host user folders by default.
  - Keep `dosdevices/z:` intact so host-path `.exe` launching works, and isolate at the mount/environment layer:
    - **`wine` + `sandbox_enabled=True`:** Wrap with `bwrap` using read-only system dirs (`/usr`, `/lib`, `/lib64`, `/etc`), an isolated `HOME` pointing to `<prefix>/sandbox_home`, writable access only to `<prefix>`, `/tmp`, GPU/Wayland/X11/audio sockets, and any user-approved `sandbox_extra_paths`. Mount the launched `.exe`'s parent directory **read-only** when it sits outside `<prefix>` (unless the user explicitly adds it to `sandbox_extra_paths`).
    - **`umu` + `sandbox_enabled=True`:** Do **not** wrap `umu-run` in an outer `bwrap` (which conflicts with Valve's `pressure-vessel`); instead set `HOME=<prefix>/sandbox_home` alongside prefix-local user folders and document the distinction clearly in the Settings UI.
- **Runner switching & `wine_arch` immutability *(engineering call)*:**
  - `wine_arch` (`win64` / `win32`) is read-only after prefix creation (`umu` always requires `win64`).
  - Changing `runner` (`wine` ↔ `umu`) on an existing app displays a confirmation warning about prefix differences (`users/<linux-user>` vs `users/steamuser` and runtime DLLs) and lets the user choose between switching in-place (preserving `drive_c`) or creating a fresh prefix.
- **Process logging:** Captures stdout/stderr to `~/.local/share/exdex/logs/<app-id>.log` (or a temporary log for ephemeral runs) so users can inspect failures directly from the Manager UI.

### 7.4 Installer Workflow, Existing-Prefix Runs & Search Menu `.desktop` Sync (`lnk_parser.py`, `menu_sync.py`)
1. **Prefix selection:**
   - **New App Install (default):** Create a new isolated prefix under `~/.local/share/exdex/prefixes/<app-id>/`.
   - **Existing App Prefix (v0.1 supported):** Users can target an existing registered app's prefix (for patches, DLC, `vcredist`, or mod tools) directly from `PromptDialog`, `ManagerWindow`, or `exdex-run --target-prefix <app-id> <file>`.
   - **Standalone / Portable `.exe`:**
     - If **Run Standalone** is chosen with *Add to Search Menu* unchecked: launch in an ephemeral prefix under `~/.cache/exdex/tmp-prefixes/<run-id>/`, wait for exit (`wineserver -w` for `wine`), and delete the temporary prefix cleanly without creating an `apps.json` entry.
     - If **Add to Search Menu** is checked (or the user picks **Install to System** on an ambiguous standalone `.exe`): create a persistent prefix under `~/.local/share/exdex/prefixes/<app-id>/`. If installing a single standalone `.exe` (not an installer), optionally copy it into `<prefix>/drive_c/ExdexApps/<slug>/` so it keeps working even if the downloaded file is deleted, register it in `apps.json`, and generate its `.desktop` shortcut.
2. **Pre/Post Shortcut Diffing:**
   - Before running an installer, snapshot existing `.lnk` files across both `<prefix>/drive_c/ProgramData/Microsoft/Windows/Start Menu/Programs/`, `<prefix>/drive_c/users/<linux-user>/...`, `<prefix>/drive_c/users/steamuser/...`, and Desktop folders (so both `wine` and `umu`/Proton prefixes are covered).
   - Run the installer and wait for completion (including child Wine processes via `wineserver -w` when using `wine`).
   - Diff newly created `.lnk` files, parse them with `lnk_parser.py` to resolve Windows target paths (`C:\...` → `<prefix>/drive_c/...`), arguments, and working directory, and filter out noise shortcuts (`uninstall`, `unins000`, `readme`, `help`, `license`, `website`, `.url`, `.chm`, `.txt`).
   - Extract the target `.exe`'s icon via `inspector.py` into `~/.local/share/exdex/icons/`.
   - Generate `~/.local/share/applications/exdex-<app-id>-<slug>.desktop` and append (merging without duplicates when targeting an existing prefix) to `entry.desktop_files`:
     ```ini
     [Desktop Entry]
     Type=Application
     Name=<Shortcut Name>
     Exec=exdex-run --app-id <app-id> --exe "<resolved-exe-path>"
     Icon=/home/<user>/.local/share/exdex/icons/<app-id>-<slug>.png
     Categories=Utility; # or Game; for Gaming profile
     Terminal=false
     StartupNotify=true
     ```
   - Refresh menu cache (`update-desktop-database` and `kbuildsycoca6` if present, non-fatal).
3. **Fallback if an installer creates no `.lnk` files:** Scan `<prefix>/drive_c/Program Files*` for newly created `.exe` files (excluding uninstallers) and let the user pick the main `.exe` in a small picker dialog (or later from App Manager).
4. **Disable Wine's noisy `winemenubuilder`:** Always merge `winemenubuilder.exe=d` into `WINEDLLOVERRIDES` inside ExdexOS-managed prefixes so Wine does not create duplicate, broken `.desktop` entries alongside ExdexOS's clean ones.

### 7.5 CLI Entrypoints (`cli.py`)
- `exdex-run <file>` — Main entrypoint bound to `.exe` / `.msi` MIME types:
  - If `<file>` matches an already-registered app's target `.exe`, launch immediately using its saved profile/settings.
  - Otherwise inspect with `inspector.py`:
    - If `installer` and `settings.auto_install_detected` is `True`: create prefix, run installer, sync `.desktop` shortcuts, and show a desktop notification / completion summary.
    - Otherwise open `PromptDialog` with smart defaults pre-selected.
- `exdex-run --app-id <id> [--exe <path>]` — Direct headless launch used by `.desktop` search menu entries (fast path, no prompt).
- `exdex-run --target-prefix <app-id> <file>` — Runs/installs `<file>` inside an existing app's prefix and merges any newly created shortcuts.
- `exdex-run --inspect <file>` — Prints JSON `InspectionResult` to stdout.
- `exdex-run --register-mime` — Installs `~/.local/share/applications/exdex-runner.desktop` & `exdex-manager.desktop` and binds `.exe`/`.msi` MIME types via `xdg-mime`.
- `exdex-manager` — Launches the PySide6 `ManagerWindow`.

### 7.6 PySide6 Qt 6 GUI (`gui/`)
1. **Smart Prompt Dialog (`prompt_dialog.py`)**
   - Clean, compact KDE-native dialog shown when opening an unregistered `.exe`/`.msi`.
   - Displays: extracted icon, detected app name (editable), binary type & detected installer framework badge, **Target Prefix** selector (*Create new isolated prefix* or choose an existing registered app), Profile selector (*Desktop (Wine)* / *Gaming (Proton)* / *Low-Spec*), checkboxes (*Add to Search Menu*, *Enable Filesystem Sandbox*, *Auto-install detected installers next time*), and buttons (*Install to System* / *Run Standalone (Temp)* / *Configure...* / *Cancel*).
   - During installation, shows a non-blocking progress indicator (*Installing... syncing menu shortcuts when done*).
2. **ExdexOS App Manager (`manager_window.py`)**
   - Sidebar/list of all installed & pinned Windows apps with icons, runner badge (`Wine` / `Proton`), profile badge, and search bar.
   - Right-hand detail pane: **Launch**, quick **Performance Profile** dropdown, **Wine & Performance Settings**, **Run `.exe` / Installer in this Prefix...**, **Open Prefix Folder**, **View Last Log**, **Rescan Shortcuts**, and **Uninstall** (with confirmation).
   - Top toolbar: **Install / Add `.exe`...**, **Global Preferences**, and **System Capabilities** status bar (shows detected `wine`, `umu-run`, `gamemode`, `gamescope`, `mangohud`, `bwrap`).
3. **Per-App Wine & Performance Settings (`settings_dialog.py`)**
   - Tabbed Qt dialog:
     - *General & Profile:* Name, executable path, working dir, extra CLI args, Profile preset selector, Search Menu toggle.
     - *Wine / Proton:* Runner (`Wine` vs `Proton / umu-run`, with confirmation when changing runner on an existing prefix), custom binary/Proton path picker, Windows version (`win11`/`win10`/`win7`), Architecture (read-only after creation), DXVK/VKD3D toggles, Esync/Fsync/NTSync toggles, Virtual Desktop resolution, quick buttons for **Run `winecfg`** and **Run `winetricks`**.
     - *Gaming & Performance:* `gamemode`, `gamescope` + arguments field, `mangohud` toggles (disabled with helpful tooltip if tool isn't installed).
     - *Overrides & Environment:* Editable key-value tables for `WINEDLLOVERRIDES` and custom environment variables.
     - *Isolation & Sandbox:* Sandbox toggle (showing `bwrap` for `wine` or isolated `HOME` / `pressure-vessel` for `umu`) + list of extra allowed host directories.

---

## 8. Testing & Verification Strategy

- **Unit tests (`pytest`):**
  - `test_inspector.py`: Synthetic PE/MSI fixtures testing installer signature detection (Inno, NSIS, WiX, MSI, plain PE), manifest parsing, and icon extraction.
  - `test_lnk_parser.py`: Binary MS-SHLLINK fixtures testing path resolution (`C:\Program Files\...`), arguments, and Unicode strings.
  - `test_registry.py`: Atomic JSON persistence, CRUD, unique ID generation, settings defaults.
  - `test_runner.py`: Exact command/env generation for `wine`, `umu-run`, `msiexec`, `gamescope`/`gamemode`/`mangohud`, `bwrap` sandbox args, and graceful degradation when optional binaries are missing.
  - `test_menu_sync.py`: Shortcut diffing, uninstaller filtering, `.desktop` generation, and complete uninstall cleanup.
  - `test_gui_smoke.py`: PySide6 dialog/window instantiation under `QT_QPA_PLATFORM=offscreen`.
- **Manual integration testing (on CachyOS host):**
  - Run `exdex-run --register-mime`, test double-clicking a real portable `.exe` and a real Windows installer `.exe` (e.g., Notepad++ or 7-Zip), verify isolated prefix creation, KDE search menu entry appearance, custom Wine setting application, and clean uninstall.

---

## 9. Left to the Builder

- Exact Qt widget layout spacing, stylesheet polishing, and icon fallbacks (following standard Breeze/KDE Qt palette).
- Exact `bwrap` bind-mount helper flags needed for PipeWire/PulseAudio/Wayland/X11/DRI sockets on Arch/KDE.
- Internal helper decomposition and exact pytest fixture construction.
- `PKGBUILD` metadata details (versioning, `optdepends` list for `gamemode`, `gamescope`, `mangohud`, `umu-launcher`).
