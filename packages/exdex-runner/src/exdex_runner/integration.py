"""System tool discovery, MIME integration, prefix hardening, and Wine DXVK/VKD3D helpers."""

from __future__ import annotations

import shutil
import subprocess
import sys
from pathlib import Path

from exdex_runner.models import SystemCapabilities
from exdex_runner.paths import ExdexPaths

WINDOWS_MIME_TYPES: tuple[str, ...] = (
    "application/x-ms-dos-executable",
    "application/vnd.microsoft.portable-executable",
    "application/x-msdos-program",
    "application/x-msi",
)

_SANDBOX_USER_SUBDIRS: tuple[str, ...] = (
    "Desktop",
    "Documents",
    "Downloads",
    "Music",
    "Pictures",
    "Videos",
    "Templates",
)

_DXVK_DLLS: tuple[str, ...] = ("d3d9.dll", "d3d10core.dll", "d3d11.dll", "dxgi.dll")
_VKD3D_DLLS: tuple[str, ...] = ("d3d12.dll", "d3d12core.dll")


def _default_proton_roots() -> list[Path]:
    home = Path.home()
    return [
        home / ".steam" / "steam" / "compatibilitytools.d",
        home / ".local" / "share" / "Steam" / "compatibilitytools.d",
        Path("/usr/share/steam/compatibilitytools.d"),
        home / ".steam" / "steam" / "steamapps" / "common",
        home / ".local" / "share" / "Steam" / "steamapps" / "common",
    ]


def discover_proton_installations(search_roots: list[Path] | None = None) -> list[Path]:
    """Return sorted Proton directories containing a ``proton`` launcher script."""
    roots = _default_proton_roots() if search_roots is None else search_roots
    found: list[Path] = []
    seen: set[Path] = set()
    for root in roots:
        if not root.is_dir():
            continue
        for child in sorted(root.iterdir()):
            if not child.is_dir():
                continue
            proton_bin = child / "proton"
            if proton_bin.is_file():
                resolved = child.resolve()
                if resolved not in seen:
                    seen.add(resolved)
                    found.append(child)
    return found


def _find_first_existing_dir(candidates: tuple[str, ...]) -> str | None:
    for candidate in candidates:
        path = Path(candidate)
        if path.is_dir():
            return str(path)
    return None


def detect_capabilities(search_roots: list[Path] | None = None) -> SystemCapabilities:
    """Inspect the host environment for Wine, Proton/umu, gaming wrappers, and DXVK/VKD3D."""
    proton_dirs = [str(p) for p in discover_proton_installations(search_roots)]
    return SystemCapabilities(
        wine=shutil.which("wine"),
        umu_run=shutil.which("umu-run"),
        gamemode=shutil.which("gamemoderun"),
        gamescope=shutil.which("gamescope"),
        mangohud=shutil.which("mangohud"),
        bwrap=shutil.which("bwrap"),
        winetricks=shutil.which("winetricks"),
        proton_paths=proton_dirs,
        dxvk_dir=_find_first_existing_dir(("/usr/share/dxvk", "/usr/lib/dxvk")),
        vkd3d_dir=_find_first_existing_dir(("/usr/share/vkd3d-proton", "/usr/lib/vkd3d-proton")),
        ntsync_available=Path("/dev/ntsync").exists(),
    )


def harden_prefix_user_dirs(prefix_path: Path) -> None:
    """Replace Wine's default ``$HOME`` folder symlinks with prefix-local real directories."""
    users_root = prefix_path / "drive_c" / "users"
    if not users_root.is_dir():
        return
    for user_dir in users_root.iterdir():
        if not user_dir.is_dir() or user_dir.is_symlink():
            continue
        for sub in _SANDBOX_USER_SUBDIRS:
            target = user_dir / sub
            if target.is_symlink():
                target.unlink()
                target.mkdir(parents=True, exist_ok=True)


def _install_dll_set(
    src_root: Path,
    prefix_path: Path,
    dlls: tuple[str, ...],
    wine_arch: str = "win64",
) -> dict[str, str]:
    sys32 = prefix_path / "drive_c" / "windows" / "system32"
    syswow64 = prefix_path / "drive_c" / "windows" / "syswow64"
    x64_dir = src_root / "x64"
    x32_dir = src_root / "x32" if (src_root / "x32").is_dir() else src_root / "x86"

    overrides: dict[str, str] = {}
    for dll in dlls:
        stem = Path(dll).stem
        installed_any = False
        if wine_arch == "win32":
            # In a 32-bit prefix, system32 holds 32-bit DLLs
            if x32_dir.is_dir() and (x32_dir / dll).is_file() and sys32.is_dir():
                dest = sys32 / dll
                if dest.exists() or dest.is_symlink():
                    dest.unlink()
                shutil.copy2(x32_dir / dll, dest)
                installed_any = True
        else:
            if x64_dir.is_dir() and (x64_dir / dll).is_file() and sys32.is_dir():
                dest = sys32 / dll
                if dest.exists() or dest.is_symlink():
                    dest.unlink()
                shutil.copy2(x64_dir / dll, dest)
                installed_any = True
            if x32_dir.is_dir() and (x32_dir / dll).is_file() and syswow64.is_dir():
                dest = syswow64 / dll
                if dest.exists() or dest.is_symlink():
                    dest.unlink()
                shutil.copy2(x32_dir / dll, dest)
                installed_any = True
        if installed_any:
            overrides[stem] = "n,b"
    return overrides


def _remove_dll_set(prefix_path: Path, dlls: tuple[str, ...]) -> bool:
    removed = False
    for sub in ("system32", "syswow64"):
        folder = prefix_path / "drive_c" / "windows" / sub
        if not folder.is_dir():
            continue
        for dll in dlls:
            target = folder / dll
            if target.exists() or target.is_symlink():
                target.unlink()
                removed = True
    return removed


def configure_wine_dxvk(
    prefix_path: Path,
    enable_dxvk: bool,
    enable_vkd3d: bool,
    capabilities: SystemCapabilities,
    wine_arch: str = "win64",
) -> dict[str, str]:
    """Install or revert system DXVK/VKD3D DLLs in a plain Wine prefix."""
    overrides: dict[str, str] = {}
    dxvk_marker = prefix_path / ".exdex-dxvk"
    vkd3d_marker = prefix_path / ".exdex-vkd3d"
    needs_wineboot_restore = False

    if enable_dxvk and capabilities.dxvk_dir:
        installed = _install_dll_set(
            Path(capabilities.dxvk_dir), prefix_path, _DXVK_DLLS, wine_arch=wine_arch
        )
        overrides.update(installed)
        if installed:
            dxvk_marker.write_text("installed\n", encoding="utf-8")
    elif not enable_dxvk and dxvk_marker.exists():
        if _remove_dll_set(prefix_path, _DXVK_DLLS):
            needs_wineboot_restore = True
        dxvk_marker.unlink(missing_ok=True)

    if enable_vkd3d and capabilities.vkd3d_dir:
        installed = _install_dll_set(
            Path(capabilities.vkd3d_dir), prefix_path, _VKD3D_DLLS, wine_arch=wine_arch
        )
        overrides.update(installed)
        if installed:
            vkd3d_marker.write_text("installed\n", encoding="utf-8")
    elif not enable_vkd3d and vkd3d_marker.exists():
        if _remove_dll_set(prefix_path, _VKD3D_DLLS):
            needs_wineboot_restore = True
        vkd3d_marker.unlink(missing_ok=True)

    if needs_wineboot_restore:
        wineboot = shutil.which("wineboot")
        if wineboot and prefix_path.is_dir():
            env = {
                "WINEPREFIX": str(prefix_path),
                "WINEARCH": wine_arch,
                "WINEDLLOVERRIDES": "winemenubuilder.exe=d",
            }
            subprocess.run([wineboot, "-u"], env=env, check=False, capture_output=True)

    return overrides


def _quote_desktop_bin(binary: str) -> str:
    if any(ch in binary for ch in ' \t\n"\'\\><~|&;$*?#()`%'):
        escaped = (
            binary.replace("\\", "\\\\")
            .replace('"', '\\"')
            .replace("$", "\\$")
            .replace("`", "\\`")
            .replace("%", "%%")
        )
        escaped = escaped.replace("\\", "\\\\")
        return f'"{escaped}"'
    return binary


def _runner_desktop_content(exec_bin: str = "exdex-run") -> str:
    mime_str = ";".join(WINDOWS_MIME_TYPES) + ";"
    return (
        "[Desktop Entry]\n"
        "Type=Application\n"
        "Name=ExdexOS Windows Runner\n"
        "Comment=Run or install Windows .exe and .msi files seamlessly\n"
        f"Exec={_quote_desktop_bin(exec_bin)} %f\n"
        "Icon=application-x-ms-dos-executable\n"
        f"MimeType={mime_str}\n"
        "NoDisplay=true\n"
        "Terminal=false\n"
        "Categories=Utility;\n"
    )


def _manager_desktop_content(exec_bin: str = "exdex-manager") -> str:
    return (
        "[Desktop Entry]\n"
        "Type=Application\n"
        "Name=ExdexOS App Manager\n"
        "Comment=Manage Windows apps, games, Wine settings, and performance profiles\n"
        f"Exec={_quote_desktop_bin(exec_bin)}\n"
        "Icon=applications-games\n"
        "Terminal=false\n"
        "Categories=System;Utility;Game;\n"
    )


def resolve_exdex_binary(name: str) -> str:
    """Resolve an ExdexOS executable via ``PATH`` or next to ``sys.executable`` (e.g. ``.venv/bin``)."""
    found = shutil.which(name)
    if found:
        return found
    sibling = Path(sys.executable).parent / name
    if sibling.is_file():
        return str(sibling)
    return name


def register_user_mime(paths: ExdexPaths, run_xdg_mime: bool = True) -> list[Path]:
    """Install ExdexOS ``.desktop`` handlers into the user's XDG applications dir."""
    paths.applications_dir.mkdir(parents=True, exist_ok=True)
    run_bin = resolve_exdex_binary("exdex-run")
    mgr_bin = resolve_exdex_binary("exdex-manager")

    runner_desktop = paths.applications_dir / "exdex-runner.desktop"
    manager_desktop = paths.applications_dir / "exdex-manager.desktop"

    runner_desktop.write_text(_runner_desktop_content(run_bin), encoding="utf-8")
    manager_desktop.write_text(_manager_desktop_content(mgr_bin), encoding="utf-8")

    if run_xdg_mime:
        xdg_mime = shutil.which("xdg-mime")
        if xdg_mime:
            for mime in WINDOWS_MIME_TYPES:
                subprocess.run(
                    [xdg_mime, "default", "exdex-runner.desktop", mime],
                    check=False,
                    capture_output=True,
                )
        update_db = shutil.which("update-desktop-database")
        if update_db:
            subprocess.run(
                [update_db, str(paths.applications_dir)],
                check=False,
                capture_output=True,
            )

    return [runner_desktop, manager_desktop]
