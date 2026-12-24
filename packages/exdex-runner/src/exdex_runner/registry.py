"""Atomic JSON persistence for ExdexOS apps registry and global settings."""

from __future__ import annotations

import json
import os
import re
import secrets
import shutil
import tempfile
from pathlib import Path
from typing import Any

from exdex_runner.models import AppEntry, GlobalSettings
from exdex_runner.paths import ExdexPaths

_SLUG_RE = re.compile(r"[^a-z0-9]+")


def make_app_id(name: str, existing_ids: set[str] | None = None) -> str:
    """Create a slugified unique app identifier like ``notepad-a1b2``."""
    base = _SLUG_RE.sub("-", name.lower()).strip("-")
    if not base:
        base = "app"
    base = base[:32].rstrip("-") or "app"
    taken = existing_ids or set()
    while True:
        candidate = f"{base}-{secrets.token_hex(2)}"
        if candidate not in taken:
            return candidate


def _atomic_write_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(prefix=f".{path.name}.", dir=str(path.parent))
    tmp_path = Path(tmp_name)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump(payload, handle, indent=2, ensure_ascii=False)
            handle.write("\n")
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp_path, path)
    except Exception:
        tmp_path.unlink(missing_ok=True)
        raise


def _read_json_safe(path: Path, default: Any) -> Any:
    if not path.exists():
        return default
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError, ValueError):
        backup = path.with_suffix(path.suffix + ".bak")
        try:
            shutil.copy2(path, backup)
        except OSError:
            pass
        return default


class AppRegistry:
    """Manages ``apps.json`` and ``settings.json`` under :class:`ExdexPaths`."""

    def __init__(self, paths: ExdexPaths) -> None:
        self.paths = paths

    def load_settings(self) -> GlobalSettings:
        raw = _read_json_safe(self.paths.settings_file, None)
        if not isinstance(raw, dict):
            return GlobalSettings()
        return GlobalSettings.from_dict(raw)

    def save_settings(self, settings: GlobalSettings) -> None:
        self.paths.ensure_dirs()
        _atomic_write_json(self.paths.settings_file, settings.to_dict())

    def list_apps(self) -> list[AppEntry]:
        raw = _read_json_safe(self.paths.apps_file, None)
        if not isinstance(raw, dict) or not isinstance(raw.get("apps"), list):
            return []
        entries: list[AppEntry] = []
        for item in raw["apps"]:
            if isinstance(item, dict) and "id" in item and "name" in item:
                entries.append(AppEntry.from_dict(item))
        return entries

    def _save_apps(self, apps: list[AppEntry]) -> None:
        self.paths.ensure_dirs()
        payload = {"version": 1, "apps": [app.to_dict() for app in apps]}
        _atomic_write_json(self.paths.apps_file, payload)

    def get_app(self, app_id: str) -> AppEntry | None:
        for app in self.list_apps():
            if app.id == app_id:
                return app
        return None

    def find_by_exe(self, exe_path: Path | str) -> AppEntry | None:
        try:
            target = Path(exe_path).expanduser().resolve()
        except OSError:
            target = Path(exe_path)
        for app in self.list_apps():
            try:
                registered = Path(app.source_path).expanduser().resolve()
            except OSError:
                registered = Path(app.source_path)
            if registered == target:
                return app
        return None

    def upsert_app(self, entry: AppEntry) -> None:
        apps = self.list_apps()
        replaced = False
        for idx, existing in enumerate(apps):
            if existing.id == entry.id:
                apps[idx] = entry
                replaced = True
                break
        if not replaced:
            apps.append(entry)
        self._save_apps(apps)

    def remove_app(self, app_id: str) -> bool:
        apps = self.list_apps()
        remaining = [app for app in apps if app.id != app_id]
        if len(remaining) == len(apps):
            return False
        self._save_apps(remaining)
        return True
