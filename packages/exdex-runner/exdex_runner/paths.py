"""XDG-compliant filesystem paths for ExdexOS runner data and configuration."""

from __future__ import annotations

import os
import re
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path

_USER_DIRS_DESKTOP_RE = re.compile(r'^\s*XDG_DESKTOP_DIR\s*=\s*"?([^"\r\n]+)"?\s*$')


def _resolve_desktop_dir(
    source: Mapping[str, str],
    home: Path,
    xdg_config: Path,
) -> Path:
    explicit = source.get("XDG_DESKTOP_DIR")
    if explicit:
        return Path(explicit.replace("$HOME", str(home))).expanduser()

    user_dirs = xdg_config / "user-dirs.dirs"
    if user_dirs.is_file():
        try:
            for line in user_dirs.read_text(encoding="utf-8", errors="ignore").splitlines():
                match = _USER_DIRS_DESKTOP_RE.match(line)
                if match:
                    raw = match.group(1).strip().replace("$HOME", str(home))
                    return Path(raw).expanduser()
        except OSError:
            pass

    return home / "Desktop"


@dataclass(frozen=True)
class ExdexPaths:
    """Resolved XDG directory and file locations for ExdexOS."""

    config_dir: Path
    data_dir: Path
    cache_dir: Path
    applications_dir: Path
    desktop_dir: Path

    @classmethod
    def from_env(cls, env: Mapping[str, str] | None = None) -> ExdexPaths:
        source = os.environ if env is None else env
        home = Path(source.get("HOME") or Path.home())

        xdg_config = Path(source.get("XDG_CONFIG_HOME") or (home / ".config"))
        xdg_data = Path(source.get("XDG_DATA_HOME") or (home / ".local" / "share"))
        xdg_cache = Path(source.get("XDG_CACHE_HOME") or (home / ".cache"))
        desktop_dir = _resolve_desktop_dir(source, home, xdg_config)

        return cls(
            config_dir=xdg_config / "exdex",
            data_dir=xdg_data / "exdex",
            cache_dir=xdg_cache / "exdex",
            applications_dir=xdg_data / "applications",
            desktop_dir=desktop_dir,
        )

    @property
    def settings_file(self) -> Path:
        return self.config_dir / "settings.json"

    @property
    def apps_file(self) -> Path:
        return self.data_dir / "apps.json"

    @property
    def prefixes_dir(self) -> Path:
        return self.data_dir / "prefixes"

    @property
    def icons_dir(self) -> Path:
        return self.data_dir / "icons"

    @property
    def logs_dir(self) -> Path:
        return self.data_dir / "logs"

    @property
    def tmp_prefixes_dir(self) -> Path:
        return self.cache_dir / "tmp-prefixes"

    def ensure_dirs(self) -> None:
        for directory in (
            self.config_dir,
            self.data_dir,
            self.prefixes_dir,
            self.icons_dir,
            self.logs_dir,
            self.tmp_prefixes_dir,
            self.applications_dir,
        ):
            directory.mkdir(parents=True, exist_ok=True)
