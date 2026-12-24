"""XDG-compliant filesystem paths for ExdexOS runner data and configuration."""

from __future__ import annotations

import os
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class ExdexPaths:
    """Resolved XDG directory and file locations for ExdexOS."""

    config_dir: Path
    data_dir: Path
    cache_dir: Path
    applications_dir: Path

    @classmethod
    def from_env(cls, env: Mapping[str, str] | None = None) -> ExdexPaths:
        source = os.environ if env is None else env
        home = Path(source.get("HOME") or Path.home())

        xdg_config = Path(source.get("XDG_CONFIG_HOME") or (home / ".config"))
        xdg_data = Path(source.get("XDG_DATA_HOME") or (home / ".local" / "share"))
        xdg_cache = Path(source.get("XDG_CACHE_HOME") or (home / ".cache"))

        return cls(
            config_dir=xdg_config / "exdex",
            data_dir=xdg_data / "exdex",
            cache_dir=xdg_cache / "exdex",
            applications_dir=xdg_data / "applications",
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
