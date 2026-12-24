"""Core typed data models for exdex-runner."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any


@dataclass
class InspectionResult:
    """Result of inspecting a Windows .exe or .msi binary."""

    is_valid_windows_binary: bool
    file_type: str = "unknown"  # "msi" | "pe_exe" | "unknown"
    classification: str = "ambiguous"  # "installer" | "application" | "ambiguous"
    installer_framework: str | None = None
    confidence: float = 0.0
    app_name: str = ""
    architecture: str = "unknown"  # "x86" | "x64" | "unknown"
    requires_admin: bool = False
    icon_bytes: bytes | None = None

    def to_summary_dict(self) -> dict[str, Any]:
        return {
            "is_valid_windows_binary": self.is_valid_windows_binary,
            "file_type": self.file_type,
            "classification": self.classification,
            "installer_framework": self.installer_framework,
            "confidence": self.confidence,
            "app_name": self.app_name,
            "architecture": self.architecture,
            "requires_admin": self.requires_admin,
            "has_icon": self.icon_bytes is not None,
        }


@dataclass
class LnkInfo:
    """Parsed metadata from a Windows .lnk (MS-SHLLINK) shortcut."""

    lnk_path: str
    name: str
    target_windows_path: str | None = None
    arguments: str = ""
    working_dir: str | None = None
    icon_location: str | None = None


@dataclass
class SystemCapabilities:
    """Detected local Linux runtimes, gaming wrappers, and compatibility tools."""

    wine: str | None = None
    umu_run: str | None = None
    gamemode: str | None = None
    gamescope: str | None = None
    mangohud: str | None = None
    bwrap: str | None = None
    winetricks: str | None = None
    proton_paths: list[str] = field(default_factory=list)
    dxvk_dir: str | None = None
    vkd3d_dir: str | None = None
    ntsync_available: bool = False


@dataclass
class GlobalSettings:
    """Persistent user preferences stored in ~/.config/exdex/settings.json."""

    auto_install_detected: bool = False
    default_desktop_runner: str = "wine"
    default_game_runner: str = "umu"
    default_proton_path: str | None = None
    default_sandbox_enabled: bool = True
    auto_pin_portable_apps: bool = False

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> GlobalSettings:
        valid_fields = cls.__dataclass_fields__.keys()
        filtered = {k: v for k, v in data.items() if k in valid_fields}
        return cls(**filtered)


@dataclass
class AppEntry:
    """Registered Windows application or game managed by ExdexOS."""

    id: str
    name: str
    source_path: str
    prefix_path: str
    working_dir: str | None = None
    kind: str = "installed"  # "installed" | "portable"
    profile: str = "desktop"  # "desktop" | "gaming" | "low_spec" | "custom"
    runner: str = "wine"  # "wine" | "umu"
    proton_path: str | None = None
    wine_binary: str | None = None
    windows_version: str = "win10"
    wine_arch: str = "win64"  # "win64" | "win32"
    dxvk: bool = False
    vkd3d: bool = False
    esync: bool = True
    fsync: bool = True
    ntsync: bool = False
    virtual_desktop: str | None = None
    dll_overrides: dict[str, str] = field(default_factory=dict)
    env_vars: dict[str, str] = field(default_factory=dict)
    extra_args: list[str] = field(default_factory=list)
    gamemode: bool = False
    gamescope: bool = False
    gamescope_args: list[str] = field(default_factory=lambda: ["-f", "-W", "1920", "-H", "1080"])
    mangohud: bool = False
    sandbox_enabled: bool = True
    sandbox_extra_paths: list[str] = field(default_factory=list)
    icon_path: str | None = None
    desktop_files: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> AppEntry:
        valid_fields = cls.__dataclass_fields__.keys()
        filtered = {k: v for k, v in data.items() if k in valid_fields}
        return cls(**filtered)
