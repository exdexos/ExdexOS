"""Wine/Proton Start Menu shortcut diffing and XDG .desktop menu synchronization."""

from __future__ import annotations

import getpass
import re
import shutil
import subprocess
from pathlib import Path

from exdex_runner.inspector import inspect_binary, save_icon_png
from exdex_runner.lnk_parser import parse_lnk
from exdex_runner.models import AppEntry
from exdex_runner.paths import ExdexPaths

_NOISE_NAME_RE = re.compile(
    r"(uninstall|unins\d*|readme|read me|help|manual|license|licence|website|homepage|changelog|release notes)",
    re.IGNORECASE,
)
_SLUG_RE = re.compile(r"[^a-z0-9]+")


def _slugify(value: str) -> str:
    slug = _SLUG_RE.sub("-", value.lower()).strip("-")
    return (slug[:32].rstrip("-")) or "app"


def _desktop_exec_quote(arg: str) -> str:
    """Quote an argument safely for an XDG Desktop Entry ``Exec=`` line."""
    needs_quotes = any(ch in arg for ch in ' \t\n"\'\\><~|&;$*?#()`')
    if not needs_quotes and arg:
        return arg
    escaped = (
        arg.replace("\\", "\\\\")
        .replace('"', '\\"')
        .replace("$", "\\$")
        .replace("`", "\\`")
    )
    return f'"{escaped}"'


def windows_to_prefix_path(win_path: str, prefix_path: Path) -> Path | None:
    """Translate a Windows path like ``C:\\Program Files\\App\\app.exe`` into a prefix path."""
    cleaned = win_path.strip().strip('"')
    if len(cleaned) < 3 or cleaned[1] != ":":
        return None
    drive = cleaned[0].lower()
    if drive == "c":
        root = prefix_path / "drive_c"
    else:
        root = prefix_path / "dosdevices" / f"{drive}:"
    if not root.exists():
        return None

    rel_parts = [part for part in cleaned[2:].replace("\\", "/").split("/") if part]
    current = root
    for part in rel_parts:
        direct = current / part
        if direct.exists():
            current = direct
            continue
        if not current.is_dir():
            return None
        match = next(
            (child for child in current.iterdir() if child.name.lower() == part.lower()),
            None,
        )
        if match is None:
            return None
        current = match
    return current


def _prefix_shortcut_roots(prefix_path: Path) -> list[Path]:
    drive_c = prefix_path / "drive_c"
    roots: list[Path] = [
        drive_c / "ProgramData" / "Microsoft" / "Windows" / "Start Menu" / "Programs",
        drive_c / "users" / "Public" / "Desktop",
        drive_c / "users" / "Public" / "Start Menu" / "Programs",
    ]

    user_names: set[str] = {"steamuser"}
    try:
        user_names.add(getpass.getuser())
    except Exception:
        pass

    users_dir = drive_c / "users"
    if users_dir.is_dir():
        for child in users_dir.iterdir():
            if child.is_dir():
                user_names.add(child.name)

    for user in sorted(user_names):
        user_root = users_dir / user
        roots.extend(
            [
                user_root / "AppData" / "Roaming" / "Microsoft" / "Windows" / "Start Menu" / "Programs",
                user_root / "Start Menu" / "Programs",
                user_root / "Desktop",
            ]
        )
    return roots


def snapshot_prefix_lnks(prefix_path: Path) -> set[Path]:
    """Collect all ``.lnk`` files across Start Menu and Desktop locations in *prefix_path*."""
    found: set[Path] = set()
    for root in _prefix_shortcut_roots(prefix_path):
        if root.is_dir():
            for lnk in root.rglob("*.lnk"):
                if lnk.is_file():
                    found.add(lnk)
    return found


def is_noise_shortcut(name: str, target_path: Path) -> bool:
    if target_path.suffix.lower() != ".exe":
        return True
    if _NOISE_NAME_RE.search(name) or _NOISE_NAME_RE.search(target_path.stem):
        return True
    return False


def refresh_desktop_caches(applications_dir: Path) -> None:
    """Refresh XDG and KDE application menu caches (best-effort, non-fatal)."""
    update_db = shutil.which("update-desktop-database")
    if update_db:
        subprocess.run([update_db, str(applications_dir)], check=False, capture_output=True)
    kbuild = shutil.which("kbuildsycoca6") or shutil.which("kbuildsycoca5")
    if kbuild:
        subprocess.run([kbuild], check=False, capture_output=True)


def create_desktop_entry(
    entry: AppEntry,
    paths: ExdexPaths,
    name: str,
    exe_path: Path,
    slug: str,
    icon_path: Path | None = None,
    args: str = "",
) -> Path:
    """Create or update an XDG ``.desktop`` entry for *entry* pointing to ``exdex-run``."""
    paths.applications_dir.mkdir(parents=True, exist_ok=True)
    safe_slug = _slugify(slug)
    desktop_path = paths.applications_dir / f"exdex-{entry.id}-{safe_slug}.desktop"

    exec_parts = [
        "exdex-run",
        "--app-id",
        _desktop_exec_quote(entry.id),
        "--exe",
        _desktop_exec_quote(str(exe_path)),
    ]
    if args.strip():
        exec_parts.extend(["--", args.strip()])

    category = "Game;" if entry.profile == "gaming" else "Utility;"
    icon_value = str(icon_path) if icon_path and icon_path.exists() else "application-x-ms-dos-executable"

    lines = [
        "[Desktop Entry]",
        "Type=Application",
        f"Name={name}",
        f"Exec={' '.join(exec_parts)}",
        f"Icon={icon_value}",
        f"Categories={category}",
        "Terminal=false",
        "StartupNotify=true",
        "X-ExdexOS-Managed=true",
        f"X-ExdexOS-AppId={entry.id}",
    ]
    desktop_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return desktop_path


def sync_prefix_shortcuts(
    entry: AppEntry,
    paths: ExdexPaths,
    before_lnks: set[Path] | None = None,
    refresh_cache: bool = True,
) -> list[Path]:
    """Sync newly created (or all) non-noise prefix ``.lnk`` files into ``.desktop`` entries."""
    prefix_path = Path(entry.prefix_path)
    current_lnks = snapshot_prefix_lnks(prefix_path)
    target_lnks = sorted(current_lnks - (before_lnks or set()))

    created: list[Path] = []
    seen_targets: set[Path] = set()

    for lnk_file in target_lnks:
        info = parse_lnk(lnk_file)
        if info is None or not info.target_windows_path:
            continue
        resolved = windows_to_prefix_path(info.target_windows_path, prefix_path)
        if resolved is None or not resolved.is_file():
            continue
        if is_noise_shortcut(info.name, resolved):
            continue
        if resolved in seen_targets:
            continue
        seen_targets.add(resolved)

        shortcut_slug = _slugify(info.name)
        icon_path: Path | None = None
        inspected = inspect_binary(resolved)
        if inspected.icon_bytes:
            icon_out = paths.icons_dir / f"{entry.id}-{shortcut_slug}.png"
            icon_path = save_icon_png(inspected.icon_bytes, icon_out)
            if icon_path and not entry.icon_path:
                entry.icon_path = str(icon_path)

        desktop_path = create_desktop_entry(
            entry=entry,
            paths=paths,
            name=info.name,
            exe_path=resolved,
            slug=shortcut_slug,
            icon_path=icon_path or (Path(entry.icon_path) if entry.icon_path else None),
            args=info.arguments,
        )
        created.append(desktop_path)
        if str(desktop_path) not in entry.desktop_files:
            entry.desktop_files.append(str(desktop_path))

    if created and refresh_cache:
        refresh_desktop_caches(paths.applications_dir)

    return created


def find_fallback_executables(prefix_path: Path) -> list[Path]:
    """Scan ``Program Files`` dirs inside *prefix_path* for candidate main executables."""
    drive_c = prefix_path / "drive_c"
    candidates: list[Path] = []
    for folder_name in ("Program Files", "Program Files (x86)", "ExdexApps"):
        root = drive_c / folder_name
        if not root.is_dir():
            continue
        for exe in sorted(root.rglob("*.exe")):
            if not exe.is_file():
                continue
            if _NOISE_NAME_RE.search(exe.stem):
                continue
            candidates.append(exe)
    return candidates


def cleanup_app_artifacts(entry: AppEntry, paths: ExdexPaths) -> None:
    """Idempotently remove all `.desktop` files, icons, logs, and prefix files owned by *entry*."""
    for desktop_str in list(entry.desktop_files):
        Path(desktop_str).unlink(missing_ok=True)

    # Also clean any stray icons belonging to this app id
    if entry.icon_path:
        Path(entry.icon_path).unlink(missing_ok=True)
    if paths.icons_dir.is_dir():
        for icon in paths.icons_dir.glob(f"{entry.id}*.png"):
            icon.unlink(missing_ok=True)

    log_file = paths.logs_dir / f"{entry.id}.log"
    log_file.unlink(missing_ok=True)

    prefix = Path(entry.prefix_path)
    if prefix.exists():
        shutil.rmtree(prefix, ignore_errors=True)

    if paths.applications_dir.is_dir():
        refresh_desktop_caches(paths.applications_dir)
