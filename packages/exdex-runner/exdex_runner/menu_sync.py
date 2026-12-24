"""Wine/Proton Start Menu shortcut diffing and XDG .desktop menu synchronization."""

from __future__ import annotations

import getpass
import re
import shlex
import shutil
import subprocess
from pathlib import Path

from exdex_runner.inspector import inspect_binary, save_icon_png
from exdex_runner.integration import resolve_exdex_binary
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


def _sanitize_single_line(value: str) -> str:
    """Strip NUL and CR/LF characters so single-line .desktop values remain valid UTF-8."""
    no_nul = value.replace("\x00", "")
    return re.sub(r"[\r\n]+", " ", no_nul).strip()


def _safe_desktop_filename(name: str) -> str:
    """Build a safe human-readable filename for a Linux Desktop ``.desktop`` shortcut."""
    clean = _sanitize_single_line(name).replace("/", "-").replace("\\", "-")
    return clean or "Application"


def _is_windows_desktop_lnk(lnk_path: Path, prefix_path: Path) -> bool:
    """Return True if *lnk_path* lives inside a Windows Desktop folder within *prefix_path*."""
    try:
        rel_parts = [p.lower() for p in lnk_path.relative_to(prefix_path / "drive_c").parts]
    except ValueError:
        return False
    # e.g. users/<name>/desktop/<file.lnk>
    return len(rel_parts) >= 4 and rel_parts[0] == "users" and rel_parts[2] == "desktop"


def _desktop_exec_quote(arg: str) -> str:
    r"""Escape and quote an argument per the XDG Desktop Entry Specification.

    Desktop Entry files undergo two unescape passes:
    1. General string value unescaping (``\\``, ``\n``, ``\r``, ``\t``, ``\s``)
    2. ``Exec`` key quoting & field-code expansion (``%%``, ``\"``, ``\` ``, ``\$``, ``\\``)
    """
    clean = _sanitize_single_line(arg)
    # Field code escape (% -> %%)
    field_safe = clean.replace("%", "%%")
    needs_quotes = (not field_safe) or any(
        ch in field_safe for ch in ' \t"\'\\><~|&;$*?#()`='
    )
    if needs_quotes:
        # Exec-level escaping inside double quotes
        exec_escaped = (
            field_safe.replace("\\", "\\\\")
            .replace('"', '\\"')
            .replace("$", "\\$")
            .replace("`", "\\`")
        )
        # Desktop-entry general string escaping pass
        ini_escaped = exec_escaped.replace("\\", "\\\\")
        return f'"{ini_escaped}"'
    return field_safe.replace("\\", "\\\\")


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
    """Collect all ``.lnk`` files (case-insensitive) across Start Menu and Desktop locations."""
    found: set[Path] = set()
    for root in _prefix_shortcut_roots(prefix_path):
        if root.is_dir():
            for candidate in root.rglob("*"):
                if candidate.is_file() and candidate.suffix.lower() == ".lnk":
                    found.add(candidate)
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


def _split_windows_args(args: str) -> list[str]:
    """Split a Windows argument string while preserving backslashes inside quotes."""
    try:
        tokens = shlex.split(args, posix=False)
        return [tok[1:-1] if len(tok) >= 2 and tok[0] == '"' and tok[-1] == '"' else tok for tok in tokens]
    except ValueError:
        return args.split()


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

    runner_bin = resolve_exdex_binary("exdex-run")
    exec_parts = [
        _desktop_exec_quote(runner_bin),
        "--app-id",
        _desktop_exec_quote(entry.id),
        "--exe",
        _desktop_exec_quote(str(exe_path)),
    ]
    clean_args = _sanitize_single_line(args)
    if clean_args:
        exec_parts.append("--")
        for token in _split_windows_args(clean_args):
            exec_parts.append(_desktop_exec_quote(token))

    category = "Game;" if entry.profile == "gaming" else "Utility;"
    icon_value = (
        _sanitize_single_line(str(icon_path))
        if icon_path and icon_path.exists()
        else "application-x-ms-dos-executable"
    )
    safe_name = _sanitize_single_line(name) or entry.name
    safe_id = _sanitize_single_line(entry.id)

    lines = [
        "[Desktop Entry]",
        "Type=Application",
        f"Name={safe_name}",
        f"Exec={' '.join(exec_parts)}",
        f"Icon={icon_value}",
        f"Categories={category}",
        "Terminal=false",
        "StartupNotify=true",
        "X-ExdexOS-Managed=true",
        f"X-ExdexOS-AppId={safe_id}",
    ]
    desktop_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return desktop_path


def create_linux_desktop_shortcut(
    menu_desktop_path: Path,
    paths: ExdexPaths,
    name: str,
) -> Path | None:
    """Mirror a ``.desktop`` file onto the user's Linux Desktop directory as an executable shortcut."""
    if not paths.desktop_dir.is_dir():
        return None
    dest = paths.desktop_dir / f"{_safe_desktop_filename(name)}.desktop"
    dest.write_text(menu_desktop_path.read_text(encoding="utf-8"), encoding="utf-8")
    dest.chmod(0o755)
    return dest


def sync_prefix_shortcuts_with_targets(
    entry: AppEntry,
    paths: ExdexPaths,
    before_lnks: set[Path] | None = None,
    refresh_cache: bool = True,
) -> list[tuple[Path, Path]]:
    """Sync new prefix ``.lnk`` files into the app menu (and Linux Desktop if created on Windows Desktop)."""
    prefix_path = Path(entry.prefix_path)
    current_lnks = snapshot_prefix_lnks(prefix_path)
    target_lnks = sorted(current_lnks - (before_lnks or set()))

    # Group by resolved target .exe so a target with BOTH Start Menu & Desktop .lnk gets both
    grouped: dict[Path, dict[str, object]] = {}
    for lnk_file in target_lnks:
        info = parse_lnk(lnk_file)
        if info is None or not info.target_windows_path:
            continue
        resolved = windows_to_prefix_path(info.target_windows_path, prefix_path)
        if resolved is None or not resolved.is_file():
            continue
        if is_noise_shortcut(info.name, resolved):
            continue
        is_desk = _is_windows_desktop_lnk(lnk_file, prefix_path)
        if resolved not in grouped:
            grouped[resolved] = {"info": info, "is_desktop": is_desk}
        elif is_desk:
            grouped[resolved]["is_desktop"] = True

    created: list[tuple[Path, Path]] = []
    for resolved, meta in grouped.items():
        info = meta["info"]
        has_win_desktop = bool(meta["is_desktop"])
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
        created.append((desktop_path, resolved))
        if str(desktop_path) not in entry.desktop_files:
            entry.desktop_files.append(str(desktop_path))

        if has_win_desktop:
            linux_desk = create_linux_desktop_shortcut(desktop_path, paths, info.name)
            if linux_desk is not None and str(linux_desk) not in entry.desktop_files:
                entry.desktop_files.append(str(linux_desk))

    if created and refresh_cache:
        refresh_desktop_caches(paths.applications_dir)

    return created


def sync_prefix_shortcuts(
    entry: AppEntry,
    paths: ExdexPaths,
    before_lnks: set[Path] | None = None,
    refresh_cache: bool = True,
) -> list[Path]:
    """Sync newly created (or all) non-noise prefix ``.lnk`` files into ``.desktop`` entries."""
    pairs = sync_prefix_shortcuts_with_targets(
        entry=entry, paths=paths, before_lnks=before_lnks, refresh_cache=refresh_cache
    )
    return [desktop for desktop, _exe in pairs]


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
