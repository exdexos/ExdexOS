# `exdex-runner` Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build `exdex-runner`, ExdexOS's Python + PySide6 (Qt 6) subsystem for two-click `.exe`/`.msi` execution, installer recognition, isolated Wine/Proton prefixes, automatic KDE search menu integration, and per-app Wine & gaming performance profiles.

**Architecture:** Modular Python package under `packages/exdex-runner/` split cleanly into pure core modules (`models`, `paths`, `profiles`, `registry`, `inspector`, `lnk_parser`, `menu_sync`, `integration`, `runner`), a PySide6 Qt 6 UI layer (`gui/`), and CLI entrypoints (`exdex-run`, `exdex-manager`) plus desktop MIME files and an Arch `PKGBUILD`. Every core subsystem is unit-tested in isolation with `pytest` without requiring real Wine/Proton execution during unit tests, and GUI components are smoke-tested with `QT_QPA_PLATFORM=offscreen`.

**Tech Stack:** Python `>=3.11` (developed in a `uv` virtualenv on Python 3.13/3.14), `PySide6` (Qt 6), `pefile`, `pytest`, `wine`, `umu-run`, `bwrap`, `gamescope`, `gamemode`, `mangohud`.

**Spec:** `docs/specs/2026-12-24-exdex-runner-design.md`

## Global Constraints

- Package lives in `packages/exdex-runner/` with `src/exdex_runner/` layout, `pyproject.toml`, `PKGBUILD`, `data/`, and `tests/`.
- All Git commits MUST follow Conventional Commits (`<type>(<scope>): <summary>`, e.g., `feat(wine): ...`, `feat(ui): ...`, `test(wine): ...`).
- XDG paths: config at `~/.config/exdex/settings.json`, persistent data at `~/.local/share/exdex/` (`apps.json`, `prefixes/<app-id>/`, `icons/`, `logs/`), ephemeral prefixes at `~/.cache/exdex/tmp-prefixes/<run-id>/`, menu shortcuts at `~/.local/share/applications/exdex-<app-id>[-<slug>].desktop`.
- Dual-runner backend: `wine` default for Desktop/Low-Spec apps, `umu` (`umu-run`/Proton) default for Gaming apps, switchable per app.
- Always merge `winemenubuilder.exe=d` into `WINEDLLOVERRIDES` for ExdexOS-managed prefixes.
- Unpinned **Run Standalone** uses an ephemeral temporary prefix cleaned up on exit and is never written to `apps.json`.
- v0.1 MUST support targeting an existing app's prefix (patches, DLC, `vcredist`, mod tools) and merging newly created shortcuts without clobbering existing ones.
- Optional gaming binaries (`gamemoderun`, `gamescope`, `mangohud`, `umu-run`, `bwrap`, system DXVK/VKD3D) MUST degrade gracefully when absent.
- `wine_arch` (`win64`/`win32`) is immutable after prefix creation; `umu` always requires `win64`.

## Review Focus

1. **Spaces, quotes, and non-ASCII characters in paths and app names:** `.desktop` `Exec=` entries, `.lnk` paths, and `bwrap` bind arguments must quote/escape cleanly without breaking argument boundaries (pinned in Tasks 4 and 6).
2. **Corrupt, empty, or non-PE files named `.exe`:** A 0-byte or plain-text file renamed `.exe` must return `is_valid_windows_binary=False` without raising an unhandled exception (pinned in Task 3).
3. **Missing optional tools & offline `umu` with no local Proton:** Missing `gamemoderun`/`gamescope`/`mangohud`/`umu-run` must be omitted cleanly or fall back to `wine`, and `umu` with no local Proton must be flagged so the UI confirms before auto-download (pinned in Tasks 5, 6, and 7).
4. **Idempotent uninstall & dual-runner shortcut discovery:** Uninstalling an app whose prefix or `.desktop` file was already deleted must still clean up `apps.json` cleanly, and shortcut scanning must cover both `users/<linux-user>` and `users/steamuser` (pinned in Task 4).
5. **Ephemeral prefix cleanup on error:** If an unpinned standalone launch crashes or fails to spawn, its `~/.cache/exdex/tmp-prefixes/<run-id>` directory must still be deleted in a `finally` block (pinned in Task 6).

---

## File Structure

- `packages/exdex-runner/pyproject.toml` — Package metadata, dependencies (`pefile`, `PySide6`), dev dependencies (`pytest`), console scripts `exdex-run` and `exdex-manager`.
- `packages/exdex-runner/PKGBUILD` — Arch Linux build recipe with runtime deps and `optdepends`.
- `packages/exdex-runner/data/exdex-runner.desktop` — XDG MIME handler for `.exe` and `.msi`.
- `packages/exdex-runner/data/exdex-manager.desktop` — Application menu entry for ExdexOS App Manager.
- `packages/exdex-runner/data/binfmt-exdex-runner.conf` — `binfmt_misc` template for ExdexOS ISO.
- `packages/exdex-runner/src/exdex_runner/paths.py` — XDG directory resolution with override support for tests.
- `packages/exdex-runner/src/exdex_runner/models.py` — Typed dataclasses + JSON serialization helpers.
- `packages/exdex-runner/src/exdex_runner/profiles.py` — Built-in Desktop, Gaming, Low-Spec, Custom presets.
- `packages/exdex-runner/src/exdex_runner/registry.py` — Atomic `apps.json` and `settings.json` persistence & queries.
- `packages/exdex-runner/src/exdex_runner/inspector.py` — PE/.msi installer detection, manifest/version parsing, `.ico` extraction.
- `packages/exdex-runner/src/exdex_runner/lnk_parser.py` — Pure-Python MS-SHLLINK `.lnk` parser.
- `packages/exdex-runner/src/exdex_runner/menu_sync.py` — Prefix shortcut diffing, `.desktop` generation/merging, fallback `.exe` scan, uninstall cleanup.
- `packages/exdex-runner/src/exdex_runner/integration.py` — System capability/Proton/DXVK discovery, `xdg-mime` registration, sandbox user-dir hardening, plain-Wine DXVK setup/revert.
- `packages/exdex-runner/src/exdex_runner/runner.py` — Command/env builder, `bwrap`/gaming wrappers, process launcher, ephemeral prefix lifecycle, log capture.
- `packages/exdex-runner/src/exdex_runner/gui/prompt_dialog.py` — Smart double-click Install / Run prompt (including Target Prefix selector).
- `packages/exdex-runner/src/exdex_runner/gui/settings_dialog.py` — Per-app Wine/Proton, Gaming, Overrides, Sandbox editor.
- `packages/exdex-runner/src/exdex_runner/gui/preferences_dialog.py` — Global preferences dialog.
- `packages/exdex-runner/src/exdex_runner/gui/manager_window.py` — ExdexOS App Manager main window.
- `packages/exdex-runner/src/exdex_runner/cli.py` — `exdex-run` and `exdex-manager` entrypoints and orchestration.

---

### Task 1: Package Scaffold, Paths, Data Models & Performance Profiles

**Files:**
- Create: `packages/exdex-runner/pyproject.toml`
- Create: `packages/exdex-runner/src/exdex_runner/__init__.py`
- Create: `packages/exdex-runner/src/exdex_runner/paths.py`
- Create: `packages/exdex-runner/src/exdex_runner/models.py`
- Create: `packages/exdex-runner/src/exdex_runner/profiles.py`
- Test: `packages/exdex-runner/tests/test_models_profiles.py`

**Interfaces:**
- Consumes: standard library only (`dataclasses`, `pathlib`, `os`, `typing`).
- Produces:
  - `ExdexPaths` (`paths.py`) with `config_dir`, `data_dir`, `cache_dir`, `applications_dir`, `settings_file`, `apps_file`, `prefixes_dir`, `icons_dir`, `logs_dir`, `tmp_prefixes_dir`, and `ExdexPaths.from_env(env=None) -> ExdexPaths` + `ensure_dirs() -> None`.
  - Dataclasses in `models.py`: `InspectionResult`, `AppEntry`, `GlobalSettings`, `SystemCapabilities`, `LnkInfo`, with `.to_dict()` and `.from_dict()` on `AppEntry` and `GlobalSettings`.
  - `PROFILE_NAMES = ("desktop", "gaming", "low_spec", "custom")`, `apply_profile(entry: AppEntry, profile: str, capabilities: SystemCapabilities | None = None) -> AppEntry` in `profiles.py`.

- [ ] **Step 1: Create `packages/exdex-runner/pyproject.toml` and set up dev virtualenv**

Define package `exdex-runner` (`version = "0.1.0"`, `requires-python = ">=3.11"`), `dependencies = ["pefile>=2024.8.26", "PySide6>=6.7"]`, `[project.optional-dependencies] dev = ["pytest>=8.0"]`, `[project.scripts]` mapping `exdex-run = "exdex_runner.cli:main_run"` and `exdex-manager = "exdex_runner.cli:main_manager"`, using `setuptools.build_meta` with `src/` discovery. Create `.venv` via `uv venv --python 3.13` and install editable with `uv pip install -e ".[dev]"`.

- [ ] **Step 2: Write the failing tests in `packages/exdex-runner/tests/test_models_profiles.py`**

```python
from pathlib import Path
from exdex_runner.paths import ExdexPaths
from exdex_runner.models import AppEntry, GlobalSettings, SystemCapabilities
from exdex_runner.profiles import apply_profile


def test_paths_respect_xdg_env(tmp_path: Path):
    paths = ExdexPaths.from_env({
        "XDG_CONFIG_HOME": str(tmp_path / "cfg"),
        "XDG_DATA_HOME": str(tmp_path / "data"),
        "XDG_CACHE_HOME": str(tmp_path / "cache"),
    })
    assert paths.settings_file == tmp_path / "cfg" / "exdex" / "settings.json"
    assert paths.apps_file == tmp_path / "data" / "exdex" / "apps.json"
    assert paths.prefixes_dir == tmp_path / "data" / "exdex" / "prefixes"
    assert paths.tmp_prefixes_dir == tmp_path / "cache" / "exdex" / "tmp-prefixes"
    assert paths.applications_dir == tmp_path / "data" / "applications"


def test_app_entry_roundtrip():
    entry = AppEntry(
        id="notepadpp-a1b2",
        name="Notepad++",
        source_path="/tmp/npp.exe",
        prefix_path="/tmp/pfx/notepadpp-a1b2",
        dll_overrides={"d3d11": "n,b"},
        env_vars={"FOO": "bar"},
    )
    restored = AppEntry.from_dict(entry.to_dict())
    assert restored == entry


def test_apply_gaming_profile_with_and_without_umu():
    entry = AppEntry(id="g-1234", name="Game", source_path="/tmp/g.exe", prefix_path="/tmp/p")
    full_caps = SystemCapabilities(wine="/usr/bin/wine", umu_run="/usr/bin/umu-run", gamemode="/usr/bin/gamemoderun", ntsync_available=True)
    updated = apply_profile(entry, "gaming", full_caps)
    assert updated.profile == "gaming"
    assert updated.runner == "umu"
    assert updated.dxvk is True and updated.vkd3d is True
    assert updated.gamemode is True and updated.ntsync is True

    no_umu_caps = SystemCapabilities(wine="/usr/bin/wine", umu_run=None, gamemode=None, ntsync_available=False)
    fallback = apply_profile(entry, "gaming", no_umu_caps)
    assert fallback.runner == "wine"
    assert fallback.gamemode is False and fallback.ntsync is False


def test_apply_low_spec_enables_dxvk_only_when_available():
    entry = AppEntry(id="a-1234", name="App", source_path="/tmp/a.exe", prefix_path="/tmp/p")
    with_dxvk = apply_profile(entry, "low_spec", SystemCapabilities(wine="/usr/bin/wine", dxvk_dir="/usr/share/dxvk"))
    without_dxvk = apply_profile(entry, "low_spec", SystemCapabilities(wine="/usr/bin/wine", dxvk_dir=None))
    assert with_dxvk.runner == "wine" and with_dxvk.dxvk is True and with_dxvk.vkd3d is False
    assert without_dxvk.dxvk is False
```

- [ ] **Step 3: Run test to verify it fails**

Run: `cd packages/exdex-runner && .venv/bin/pytest tests/test_models_profiles.py -v`
Expected: FAIL (`ModuleNotFoundError: No module named 'exdex_runner'`).

- [ ] **Step 4: Implement `paths.py`, `models.py`, `profiles.py`, and `__init__.py`**

Implement the exact fields from Spec §6 and preset table from Spec §7.2. `GlobalSettings` defaults: `auto_install_detected=False`, `default_desktop_runner="wine"`, `default_game_runner="umu"`, `default_proton_path=None`, `default_sandbox_enabled=True`, `auto_pin_portable_apps=False`. `AppEntry` defaults match Spec §6 (`wine_arch="win64"`, `windows_version="win10"`, `sandbox_enabled=True`).

- [ ] **Step 5: Run tests to verify they pass**

Run: `cd packages/exdex-runner && .venv/bin/pytest tests/test_models_profiles.py -v`
Expected: PASS (4 passed).

- [ ] **Step 6: Commit**

```bash
git add packages/exdex-runner/pyproject.toml packages/exdex-runner/src/ packages/exdex-runner/tests/test_models_profiles.py
git commit -m "feat(core): scaffold exdex-runner package, models, paths, and profiles"
```

---

### Task 2: Persistent App Registry & Global Settings

**Files:**
- Create: `packages/exdex-runner/src/exdex_runner/registry.py`
- Test: `packages/exdex-runner/tests/test_registry.py`

**Interfaces:**
- Consumes: `ExdexPaths` (`paths.py`), `AppEntry`, `GlobalSettings` (`models.py`).
- Produces:
  - `make_app_id(name: str, existing_ids: set[str] | None = None) -> str`
  - `AppRegistry(paths: ExdexPaths)` with methods:
    - `load_settings() -> GlobalSettings`
    - `save_settings(settings: GlobalSettings) -> None`
    - `list_apps() -> list[AppEntry]`
    - `get_app(app_id: str) -> AppEntry | None`
    - `find_by_exe(exe_path: Path | str) -> AppEntry | None`
    - `upsert_app(entry: AppEntry) -> None`
    - `remove_app(app_id: str) -> bool`

- [ ] **Step 1: Write the failing tests in `packages/exdex-runner/tests/test_registry.py`**

```python
from pathlib import Path
from exdex_runner.models import AppEntry, GlobalSettings
from exdex_runner.paths import ExdexPaths
from exdex_runner.registry import AppRegistry, make_app_id


def test_make_app_id_slugifies_and_avoids_collisions():
    aid = make_app_id("Notepad++ (64-bit)!")
    assert aid.startswith("notepad-")
    assert len(aid.split("-")[-1]) == 4
    aid2 = make_app_id("Notepad++ (64-bit)!", existing_ids={aid})
    assert aid2 != aid


def test_registry_crud_and_lookup_by_exe(tmp_path: Path):
    paths = ExdexPaths.from_env({"XDG_CONFIG_HOME": str(tmp_path / "c"), "XDG_DATA_HOME": str(tmp_path / "d"), "XDG_CACHE_HOME": str(tmp_path / "k")})
    reg = AppRegistry(paths)
    exe = tmp_path / "My App" / "app.exe"
    exe.parent.mkdir()
    exe.write_bytes(b"MZ")
    entry = AppEntry(id="myapp-1234", name="My App", source_path=str(exe), prefix_path=str(paths.prefixes_dir / "myapp-1234"))
    reg.upsert_app(entry)
    assert reg.get_app("myapp-1234") == entry
    assert reg.find_by_exe(exe) == entry
    assert len(reg.list_apps()) == 1
    assert reg.remove_app("myapp-1234") is True
    assert reg.get_app("myapp-1234") is None


def test_corrupt_json_falls_back_safely(tmp_path: Path):
    paths = ExdexPaths.from_env({"XDG_CONFIG_HOME": str(tmp_path / "c"), "XDG_DATA_HOME": str(tmp_path / "d"), "XDG_CACHE_HOME": str(tmp_path / "k")})
    paths.ensure_dirs()
    paths.settings_file.write_text("{broken json", encoding="utf-8")
    paths.apps_file.write_text("{broken json", encoding="utf-8")
    reg = AppRegistry(paths)
    assert reg.load_settings() == GlobalSettings()
    assert reg.list_apps() == []
```

- [ ] **Step 2: Run test to verify it fails**

Run: `cd packages/exdex-runner && .venv/bin/pytest tests/test_registry.py -v`
Expected: FAIL (`ModuleNotFoundError: No module named 'exdex_runner.registry'`).

- [ ] **Step 3: Implement `registry.py`**

Use atomic write (`tempfile.NamedTemporaryFile` in same parent directory + `os.replace`) for both `settings.json` and `apps.json`. Resolve paths with `Path.resolve()` in `find_by_exe`. Back up corrupt JSON to `.bak` and return defaults instead of crashing.

- [ ] **Step 4: Run tests to verify they pass**

Run: `cd packages/exdex-runner && .venv/bin/pytest tests/test_registry.py -v`
Expected: PASS (3 passed).

- [ ] **Step 5: Commit**

```bash
git add packages/exdex-runner/src/exdex_runner/registry.py packages/exdex-runner/tests/test_registry.py
git commit -m "feat(core): add atomic app registry and global settings storage"
```

---

### Task 3: PE / MSI Inspector & Icon Extractor

**Files:**
- Create: `packages/exdex-runner/src/exdex_runner/inspector.py`
- Test: `packages/exdex-runner/tests/test_inspector.py`

**Interfaces:**
- Consumes: `InspectionResult` (`models.py`), `pefile`.
- Produces:
  - `inspect_binary(path: Path | str) -> InspectionResult`
  - `save_icon_png(icon_bytes: bytes, output_path: Path) -> Path | None`

- [ ] **Step 1: Write the failing tests in `packages/exdex-runner/tests/test_inspector.py`**

Include synthetic minimal valid PE builder helper in the test file (DOS header + PE header + optional header + section table, plus optional overlay bytes) to test:
1. `.msi` with OLE2 magic (`\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1`) → `file_type="msi"`, `classification="installer"`, `installer_framework="MSI"`, `confidence=1.0`.
2. Synthetic PE with `"Inno Setup Setup Data"` / `"NullsoftInst"` / `"WixBundle"` overlay → `classification="installer"` with matching `installer_framework`.
3. Synthetic plain PE named `MyTool.exe` → `classification="application"`, `is_valid_windows_binary=True`, `architecture="x64"`.
4. Synthetic plain PE named `GameSetup.exe` with `<requestedExecutionLevel level="requireAdministrator"/>` in overlay/manifest → `classification="installer"`, `requires_admin=True`.
5. **Review Focus #2:** Empty file and plain-text file renamed `.exe` → `is_valid_windows_binary=False`, `file_type="unknown"`, no exception.
6. `save_icon_png` with a valid minimal 1x1 `.ico` payload writes a valid PNG file (via Qt or `magick`).

- [ ] **Step 2: Run test to verify it fails**

Run: `cd packages/exdex-runner && .venv/bin/pytest tests/test_inspector.py -v`
Expected: FAIL (`ModuleNotFoundError: No module named 'exdex_runner.inspector'`).

- [ ] **Step 3: Implement `inspector.py`**

Implement layered detection per Spec §7.1:
- Check OLE2 magic / `.msi` extension first.
- Parse PE with `pefile.PE(str(path), fast_load=False)` wrapped in `try/except pefile.PEFormatError`; always call `pe.close()`.
- Extract architecture (`FILE_HEADER.Machine`: `0x8664` → `"x64"`, `0x014c` → `"x86"`), `StringFileInfo` (`ProductName` / `FileDescription`), RT_MANIFEST (`requireAdministrator` / `highestAvailable`), and bounded signature scan (first 4 MB + last 2 MB of file + section names `.ndata`, `.wixburn`) for Inno Setup, NSIS, InstallShield, WiX, Squirrel, 7-Zip/WinRAR SFX.
- Reconstruct `.ico` bytes from `RT_GROUP_ICON` (type 14) + `RT_ICON` (type 3) picking the highest width/bit-count icon entry.
- `save_icon_png` converts `.ico` bytes to `.png` using `PySide6.QtGui.QImage.fromData()` when available, falling back to `magick` CLI if headless/unavailable.

- [ ] **Step 4: Run tests to verify they pass**

Run: `cd packages/exdex-runner && .venv/bin/pytest tests/test_inspector.py -v`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add packages/exdex-runner/src/exdex_runner/inspector.py packages/exdex-runner/tests/test_inspector.py
git commit -m "feat(wine): add PE/MSI installer inspector and icon extractor"
```

---

### Task 4: Windows `.lnk` Parser & Search Menu `.desktop` Sync

**Files:**
- Create: `packages/exdex-runner/src/exdex_runner/lnk_parser.py`
- Create: `packages/exdex-runner/src/exdex_runner/menu_sync.py`
- Test: `packages/exdex-runner/tests/test_lnk_parser.py`
- Test: `packages/exdex-runner/tests/test_menu_sync.py`

**Interfaces:**
- Consumes: `AppEntry`, `LnkInfo` (`models.py`), `ExdexPaths` (`paths.py`), `inspect_binary`, `save_icon_png` (`inspector.py`).
- Produces:
  - `parse_lnk(path: Path | str) -> LnkInfo | None` (`lnk_parser.py`)
  - `windows_to_prefix_path(win_path: str, prefix_path: Path) -> Path | None` (`menu_sync.py`)
  - `snapshot_prefix_lnks(prefix_path: Path) -> set[Path]` (`menu_sync.py`)
  - `sync_prefix_shortcuts(entry: AppEntry, paths: ExdexPaths, before_lnks: set[Path] | None = None, refresh_cache: bool = True) -> list[Path]` (`menu_sync.py`)
  - `create_desktop_entry(entry: AppEntry, paths: ExdexPaths, name: str, exe_path: Path, slug: str, icon_path: Path | None = None, args: str = "") -> Path` (`menu_sync.py`)
  - `find_fallback_executables(prefix_path: Path) -> list[Path]` (`menu_sync.py`)
  - `cleanup_app_artifacts(entry: AppEntry, paths: ExdexPaths) -> None` (`menu_sync.py`)

- [ ] **Step 1: Write the failing tests in `tests/test_lnk_parser.py` and `tests/test_menu_sync.py`**

Test:
1. Synthetic MS-SHLLINK `.lnk` binary (header `0x4C`, `HasLinkInfo`, `HasArguments`, `HasWorkingDir`, `IsUnicode`) with target `C:\Program Files\My App\My App.exe` (spaces!) parses accurately.
2. `windows_to_prefix_path("C:\\Program Files\\My App\\app.exe", prefix)` resolves case-insensitively inside `<prefix>/drive_c/...`.
3. **Review Focus #4:** `snapshot_prefix_lnks` scans `ProgramData`, `users/<linux-user>`, AND `users/steamuser` Start Menu & Desktop directories.
4. `sync_prefix_shortcuts` diffs new `.lnk`s, filters out `Uninstall MyApp.lnk` and `ReadMe.lnk`, creates properly quoted `.desktop` entries (**Review Focus #1** — spaces & Unicode in app name and exe path), and merges into `entry.desktop_files` without duplicating existing entries.
5. `find_fallback_executables` finds non-uninstaller `.exe`s in `Program Files` when no `.lnk` files exist.
6. **Review Focus #4:** `cleanup_app_artifacts` deletes owned `.desktop` files, icons, logs, and prefix directory, and succeeds idempotently even if some files were already deleted manually.

- [ ] **Step 2: Run tests to verify they fail**

Run: `cd packages/exdex-runner && .venv/bin/pytest tests/test_lnk_parser.py tests/test_menu_sync.py -v`
Expected: FAIL (`ModuleNotFoundError`).

- [ ] **Step 3: Implement `lnk_parser.py` and `menu_sync.py`**

In `lnk_parser.py`: parse MS-SHLLINK 76-byte ShellLinkHeader (validate size `0x4C` and CLSID `00021401-0000-0000-C000-000000000046`), skip optional LinkTargetIDList, parse LinkInfo (`LocalBasePath` / `LocalBasePathUnicode` + `CommonPathSuffix`), and read StringData (`Name`, `RelativePath`, `WorkingDir`, `CommandLineArguments`, `IconLocation`) handling both ANSI and UTF-16LE (`IsUnicode`).
In `menu_sync.py`: format `.desktop` `Exec=` with `shlex.quote` / desktop-entry escaping so spaces/quotes/Unicode never break KDE launch, set `Categories=Game;` when `entry.profile == "gaming"` else `Categories=Utility;`, and run `update-desktop-database` / `kbuildsycoca6` best-effort when `refresh_cache=True`.

- [ ] **Step 4: Run tests to verify they pass**

Run: `cd packages/exdex-runner && .venv/bin/pytest tests/test_lnk_parser.py tests/test_menu_sync.py -v`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add packages/exdex-runner/src/exdex_runner/lnk_parser.py packages/exdex-runner/src/exdex_runner/menu_sync.py packages/exdex-runner/tests/test_lnk_parser.py packages/exdex-runner/tests/test_menu_sync.py
git commit -m "feat(wine): add Windows .lnk parser and KDE search menu desktop sync"
```

---

### Task 5: System Capabilities, MIME Integration & Prefix Hardening

**Files:**
- Create: `packages/exdex-runner/src/exdex_runner/integration.py`
- Create: `packages/exdex-runner/data/exdex-runner.desktop`
- Create: `packages/exdex-runner/data/exdex-manager.desktop`
- Create: `packages/exdex-runner/data/binfmt-exdex-runner.conf`
- Test: `packages/exdex-runner/tests/test_integration.py`

**Interfaces:**
- Consumes: `SystemCapabilities` (`models.py`), `ExdexPaths` (`paths.py`).
- Produces:
  - `detect_capabilities(search_roots: list[Path] | None = None) -> SystemCapabilities`
  - `discover_proton_installations(search_roots: list[Path] | None = None) -> list[Path]`
  - `harden_prefix_user_dirs(prefix_path: Path) -> None` (replaces Wine `$HOME` symlinks with real prefix-local dirs)
  - `configure_wine_dxvk(prefix_path: Path, enable_dxvk: bool, enable_vkd3d: bool, capabilities: SystemCapabilities) -> dict[str, str]` (returns needed `WINEDLLOVERRIDES` entries; installs/symlinks DLLs from system dirs if present)
  - `register_user_mime(paths: ExdexPaths, run_xdg_mime: bool = True) -> list[Path]`

- [ ] **Step 1: Write the failing tests in `packages/exdex-runner/tests/test_integration.py`**

Test:
1. `discover_proton_installations` finds mock `GE-Proton9-20` and `Proton - Experimental` dirs containing a `proton` executable across custom roots.
2. **Review Focus #3:** `detect_capabilities` reports `umu_run`, `proton_paths`, `dxvk_dir`, `vkd3d_dir`, `gamemode`, `gamescope`, `mangohud`, `bwrap`, `ntsync_available` accurately and handles missing tools without raising.
3. `harden_prefix_user_dirs` converts symlinks under `drive_c/users/<user>/{Desktop,Documents,Downloads,Music,Pictures,Videos}` and `users/steamuser/...` into real directories inside the prefix without deleting target host directories.
4. `configure_wine_dxvk` copies/symlinks mock `d3d11.dll`/`dxgi.dll` from a mock `dxvk_dir` into `system32`/`syswow64` and returns `{"d3d11": "n,b", "dxgi": "n,b", ...}`, and returns `{}` when `dxvk_dir` is `None`.
5. `register_user_mime(..., run_xdg_mime=False)` writes `exdex-runner.desktop` and `exdex-manager.desktop` into `paths.applications_dir` containing all four Windows MIME types (`application/x-ms-dos-executable`, `application/vnd.microsoft.portable-executable`, `application/x-msdos-program`, `application/x-msi`).

- [ ] **Step 2: Run tests to verify they fail**

Run: `cd packages/exdex-runner && .venv/bin/pytest tests/test_integration.py -v`
Expected: FAIL (`ModuleNotFoundError`).

- [ ] **Step 3: Implement `integration.py` and create `data/` files**

Write `data/exdex-runner.desktop`, `data/exdex-manager.desktop`, and `data/binfmt-exdex-runner.conf` (`:DOSWin:M::MZ::/usr/bin/exdex-run:`), and implement `integration.py`. Check `/dev/ntsync` existence for `ntsync_available`. Never follow symlinks when replacing user folders in `harden_prefix_user_dirs` (`path.unlink()` on symlink, then `path.mkdir()`).

- [ ] **Step 4: Run tests to verify they pass**

Run: `cd packages/exdex-runner && .venv/bin/pytest tests/test_integration.py -v`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add packages/exdex-runner/src/exdex_runner/integration.py packages/exdex-runner/data/ packages/exdex-runner/tests/test_integration.py
git commit -m "feat(core): add capability detection, MIME integration, and prefix hardening"
```

---

### Task 6: Runtime Command Builder, Sandboxing & Process Runner

**Files:**
- Create: `packages/exdex-runner/src/exdex_runner/runner.py`
- Test: `packages/exdex-runner/tests/test_runner.py`

**Interfaces:**
- Consumes: `AppEntry`, `SystemCapabilities` (`models.py`), `ExdexPaths` (`paths.py`), `harden_prefix_user_dirs`, `configure_wine_dxvk` (`integration.py`).
- Produces:
  - `LaunchSpec` dataclass (`argv: list[str]`, `env: dict[str, str]`, `cwd: Path`, `effective_runner: str`, `warnings: list[str]`, `needs_proton_download: bool`)
  - `build_launch_spec(entry: AppEntry, target_path: Path, capabilities: SystemCapabilities, is_msi: bool = False) -> LaunchSpec`
  - `launch_app(entry: AppEntry, target_path: Path, paths: ExdexPaths, capabilities: SystemCapabilities, wait: bool = False, is_msi: bool = False) -> subprocess.Popen | int`
  - `launch_ephemeral(target_path: Path, profile_entry: AppEntry, paths: ExdexPaths, capabilities: SystemCapabilities, is_msi: bool = False) -> int` (runs in `tmp_prefixes_dir/<run-id>` and always cleans up in `finally`)
  - `run_prefix_tool(entry: AppEntry, tool: str, capabilities: SystemCapabilities) -> subprocess.Popen` (`winecfg` / `winetricks`)

- [ ] **Step 1: Write the failing tests in `packages/exdex-runner/tests/test_runner.py`**

Test:
1. `wine` launch spec builds `[wine, exe]`, sets `WINEPREFIX`, `WINEARCH`, merges `winemenubuilder.exe=d` with user `dll_overrides`, sets `WINEESYNC`/`WINEFSYNC`/`WINENTSYNC`.
2. `.msi` launch spec invokes `msiexec /i <msi>` for both `wine` and `umu`.
3. `umu` launch spec uses `umu-run`, sets `PROTONPATH`, `GAMEID=0`, toggles `PROTON_USE_WINED3D=1` when `dxvk=False` and `PROTON_NO_D3D12=1` when `vkd3d=False`, sets isolated `HOME=<prefix>/sandbox_home` when `sandbox_enabled=True`, and does NOT wrap in outer `bwrap`.
4. **Review Focus #3:** Missing `gamemoderun`/`gamescope`/`mangohud` are skipped with warnings; missing `umu-run` falls back to `wine` with warning; `umu-run` present with empty `proton_paths` and `proton_path=None` sets `needs_proton_download=True`.
5. **Review Focus #1:** `wine` + `sandbox_enabled=True` wraps command with `bwrap` including `--ro-bind` for external `.exe` parent dir (with spaces in path!), `--bind` for `prefix_path` and `sandbox_extra_paths`, and `--setenv HOME <prefix>/sandbox_home`.
6. Wrapper ordering when all enabled & available: `gamescope ... -- gamemoderun mangohud bwrap ... wine <exe>`.
7. **Review Focus #5:** `launch_ephemeral` creates a temp dir under `paths.tmp_prefixes_dir` and removes it cleanly in `finally` even when `subprocess.Popen` raises `OSError` or exits with code `1`.

- [ ] **Step 2: Run tests to verify they fail**

Run: `cd packages/exdex-runner && .venv/bin/pytest tests/test_runner.py -v`
Expected: FAIL (`ModuleNotFoundError`).

- [ ] **Step 3: Implement `runner.py`**

Implement `build_launch_spec`, `launch_app`, `launch_ephemeral`, and `run_prefix_tool`. In `launch_app`, call `harden_prefix_user_dirs` when `sandbox_enabled=True`, apply `configure_wine_dxvk` for `wine`, open `paths.logs_dir / f"{entry.id}.log"` for stdout/stderr capture, and wait on `wineserver -w` when `wait=True` and `effective_runner == "wine"`.

- [ ] **Step 4: Run tests to verify they pass**

Run: `cd packages/exdex-runner && .venv/bin/pytest tests/test_runner.py -v`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add packages/exdex-runner/src/exdex_runner/runner.py packages/exdex-runner/tests/test_runner.py
git commit -m "feat(wine): add dual-runner command builder, bwrap sandbox, and ephemeral launcher"
```

---

### Task 7: PySide6 Qt 6 GUI (Smart Prompt, Settings, Preferences & App Manager)

**Files:**
- Create: `packages/exdex-runner/src/exdex_runner/gui/__init__.py`
- Create: `packages/exdex-runner/src/exdex_runner/gui/prompt_dialog.py`
- Create: `packages/exdex-runner/src/exdex_runner/gui/settings_dialog.py`
- Create: `packages/exdex-runner/src/exdex_runner/gui/preferences_dialog.py`
- Create: `packages/exdex-runner/src/exdex_runner/gui/manager_window.py`
- Test: `packages/exdex-runner/tests/test_gui_smoke.py`

**Interfaces:**
- Consumes: `models.py`, `paths.py`, `profiles.py`, `registry.py`, `integration.py`, `menu_sync.py`, `runner.py`.
- Produces:
  - `PromptDecision` dataclass (`action: "install" | "run_standalone" | "cancel"`, `app_name: str`, `profile: str`, `target_prefix_app_id: str | None`, `add_to_menu: bool`, `sandbox_enabled: bool`, `auto_install_next_time: bool`, `custom_entry: AppEntry | None`)
  - `PromptDialog(inspection: InspectionResult, file_path: Path, existing_apps: list[AppEntry], settings: GlobalSettings, capabilities: SystemCapabilities)` with `.decision() -> PromptDecision`
  - `SettingsDialog(entry: AppEntry, capabilities: SystemCapabilities, is_existing_prefix: bool = True)` with `.updated_entry() -> AppEntry` and `.reset_prefix_requested: bool`
  - `PreferencesDialog(settings: GlobalSettings, capabilities: SystemCapabilities)` with `.updated_settings() -> GlobalSettings`
  - `ManagerWindow(paths: ExdexPaths, registry: AppRegistry, capabilities: SystemCapabilities)`
  - `confirm_proton_download(parent=None) -> str` (`"download" | "fallback_wine" | "cancel"`)

- [ ] **Step 1: Write the failing smoke tests in `packages/exdex-runner/tests/test_gui_smoke.py`**

Run under `QT_QPA_PLATFORM=offscreen`:
1. `PromptDialog` instantiates for an installer `InspectionResult`, populates app name, lists existing apps in the Target Prefix combobox, defaults to `"Create new isolated prefix"`, and exposes `PromptDecision`.
2. `SettingsDialog` with `is_existing_prefix=True` makes `wine_arch` combo disabled (read-only), disables unavailable tools (`gamemode`/`gamescope`/`mangohud`) with tooltips, and preserves DLL overrides & env vars edits in `updated_entry()`.
3. `PreferencesDialog` round-trips `GlobalSettings` toggles (`auto_install_detected`, `default_sandbox_enabled`, default runners).
4. `ManagerWindow` renders registered apps from `AppRegistry`, filters by search text, and populates capability status text.

- [ ] **Step 2: Run tests to verify they fail**

Run: `cd packages/exdex-runner && QT_QPA_PLATFORM=offscreen .venv/bin/pytest tests/test_gui_smoke.py -v`
Expected: FAIL (`ModuleNotFoundError`).

- [ ] **Step 3: Implement the four Qt 6 GUI modules**

Follow Spec §7.6 strictly:
- Clean native KDE/Qt layouts (no hardcoded dark/light hex overrides that fight Breeze themes).
- `PromptDialog`: extracted icon preview, editable app name, installer framework badge, Target Prefix dropdown (new vs existing apps), Profile dropdown (*Desktop (Wine)* / *Gaming (Proton)* / *Low-Spec*), checkboxes (*Add to Search Menu*, *Enable Filesystem Sandbox*, *Auto-install detected installers next time*), buttons (*Install to System*, *Run Standalone (Temp)*, *Configure...*, *Cancel*).
- `SettingsDialog`: 5 tabs (*General & Profile*, *Wine / Proton*, *Gaming & Performance*, *Overrides & Environment*, *Isolation & Sandbox*), confirmation prompt when switching `wine` ↔ `umu` on an existing prefix, read-only `wine_arch` when `is_existing_prefix=True`, quick buttons for `winecfg` and `winetricks`.
- `ManagerWindow`: app list with search filter, detail pane (*Launch*, profile quick-switch, *Settings*, *Run `.exe`/Installer in this Prefix...*, *Open Prefix Folder*, *View Last Log*, *Rescan Shortcuts*, *Uninstall*), toolbar (*Install / Add `.exe`...*, *Preferences*), and status bar showing detected tools.

- [ ] **Step 4: Run tests to verify they pass**

Run: `cd packages/exdex-runner && QT_QPA_PLATFORM=offscreen .venv/bin/pytest tests/test_gui_smoke.py -v`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add packages/exdex-runner/src/exdex_runner/gui/ packages/exdex-runner/tests/test_gui_smoke.py
git commit -m "feat(ui): add PySide6 prompt, app manager, wine settings, and preferences dialogs"
```

---

### Task 8: CLI Entrypoints, End-to-End Orchestration & Arch `PKGBUILD`

**Files:**
- Create: `packages/exdex-runner/src/exdex_runner/cli.py`
- Create: `packages/exdex-runner/PKGBUILD`
- Test: `packages/exdex-runner/tests/test_cli.py`
- Modify: `docs/setup-log.md`

**Interfaces:**
- Consumes: all core and GUI modules.
- Produces:
  - `main_run(argv: list[str] | None = None) -> int` (`exdex-run`)
  - `main_manager(argv: list[str] | None = None) -> int` (`exdex-manager`)
  - `execute_install_flow(file_path: Path, decision: PromptDecision, inspection: InspectionResult, paths: ExdexPaths, registry: AppRegistry, capabilities: SystemCapabilities) -> AppEntry`

- [ ] **Step 1: Write the failing tests in `packages/exdex-runner/tests/test_cli.py`**

Test (mocking process launch & GUI prompts):
1. `exdex-run --inspect <synthetic-exe>` prints valid JSON matching `InspectionResult` and returns exit code `0`.
2. `exdex-run --register-mime` installs `.desktop` files into XDG `applications` dir.
3. `exdex-run --app-id <id>` launches registered app directly without opening `PromptDialog`.
4. `exdex-run <already-registered.exe>` skips `PromptDialog` and launches directly.
5. `exdex-run <installer.exe>` when `auto_install_detected=True` runs install flow automatically without `PromptDialog`, registers app, and syncs shortcuts.
6. `exdex-run --target-prefix <existing-id> <patch.exe>` launches inside existing prefix and merges newly created shortcuts into the existing `AppEntry`.
7. Portable `.exe` installed via `Install to System` (non-installer, no `.lnk` created) copies the `.exe` into `<prefix>/drive_c/ExdexApps/<slug>/`, registers `AppEntry`, and creates its `.desktop` shortcut.

- [ ] **Step 2: Run tests to verify they fail**

Run: `cd packages/exdex-runner && QT_QPA_PLATFORM=offscreen .venv/bin/pytest tests/test_cli.py -v`
Expected: FAIL (`ModuleNotFoundError`).

- [ ] **Step 3: Implement `cli.py`, `PKGBUILD`, and update `docs/setup-log.md`**

Implement `argparse`-based `main_run` supporting `<file>`, `--app-id`, `--exe`, `--target-prefix`, `--inspect`, `--register-mime`, and `main_manager`. Wire missing-Proton confirmation before `umu-run` first-run download, handle fallback `.exe` picker when an installer creates no `.lnk` shortcuts, and write `packages/exdex-runner/PKGBUILD` with `depends=('python' 'python-pyside6' 'python-pefile' 'wine' 'xdg-utils')` and `optdepends` for `umu-launcher`, `bubblewrap`, `gamemode`, `gamescope`, `mangohud`, `winetricks`, `dxvk-bin`, `vkd3d-proton-bin`.

- [ ] **Step 4: Run the full test suite and verify CLI entrypoints**

Run: `cd packages/exdex-runner && QT_QPA_PLATFORM=offscreen .venv/bin/pytest -v && .venv/bin/exdex-run --help`
Expected: All tests PASS and CLI help prints cleanly.

- [ ] **Step 5: Commit**

```bash
git add packages/exdex-runner/src/exdex_runner/cli.py packages/exdex-runner/PKGBUILD packages/exdex-runner/tests/test_cli.py docs/setup-log.md
git commit -m "feat(core): wire exdex-run and exdex-manager CLIs and add Arch PKGBUILD"
```
