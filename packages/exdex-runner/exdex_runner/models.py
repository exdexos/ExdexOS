"""Core typed data models for exdex-runner."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from pathlib import Path
import re
from typing import Any

from exdex_runner.i18n import format_runtime_label, t

_VDF_DISPLAY_NAME_RE = re.compile(r'"display_name"\s+"([^"]+)"', re.IGNORECASE)


def infer_proton_name(path: str | Path) -> str:
    """Return a clean human-readable display name for a Proton installation path."""
    p = Path(path)
    vdf = p / "compatibilitytool.vdf"
    if vdf.is_file():
        try:
            text = vdf.read_text(encoding="utf-8", errors="ignore")[:65536]
            match = _VDF_DISPLAY_NAME_RE.search(text)
            if match:
                display = match.group(1).strip()
                if display:
                    return display
        except OSError:
            pass
    return p.name or str(p)


def infer_wine_name(path: str | Path) -> str:
    """Return a clean human-readable display name for a Wine binary path."""
    p = Path(path)
    parent = p.parent
    if parent.name == "bin":
        grandparent = parent.parent
        if grandparent.name == "files" and grandparent.parent.name not in ("", "usr", "local"):
            return grandparent.parent.name
        if grandparent.name not in ("", "usr", "local"):
            return grandparent.name
    if p.name.lower() in ("wine", "wine64"):
        return "System Wine"
    return p.name or str(p)


@dataclass(frozen=True)
class GpuDevice:
    """A PCI GPU discovered under ``/sys/class/drm/card*``."""

    card: str
    vendor: str  # "nvidia" | "amd" | "intel" | "unknown"
    vendor_id: str
    device_id: str
    boot_vga: bool
    is_discrete: bool
    label: str


@dataclass(frozen=True)
class RuntimeInstallation:
    """A discovered local Wine or Proton runtime installation."""

    name: str
    path: str
    kind: str  # "wine" | "proton"
    source: str = ""  # e.g. "System", "Steam", "Lutris", "Heroic", "Bottles", "ExdexOS"

    @property
    def display_label(self) -> str:
        return format_runtime_label(self.name, self.source)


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
    detected_deps: list[dict[str, Any]] = field(default_factory=list)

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
            "detected_deps": list(self.detected_deps),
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
    unshare: str | None = None
    winetricks: str | None = None
    cabextract: str | None = None
    proton_paths: list[str] = field(default_factory=list)
    wine_runtimes: list[RuntimeInstallation] = field(default_factory=list)
    proton_runtimes: list[RuntimeInstallation] = field(default_factory=list)
    dxvk_dir: str | None = None
    vkd3d_dir: str | None = None
    ntsync_available: bool = False
    gpus: list[GpuDevice] = field(default_factory=list)
    has_discrete_gpu: bool = False
    discrete_gpu_vendor: str | None = None
    discrete_gpu_pci_id: str | None = None
    wayland_session: bool = False
    hdr_wsi_layer: bool = False

    def resolved_wine_runtimes(self) -> list[RuntimeInstallation]:
        """Return discovered Wine runtimes, falling back to ``self.wine`` when populated directly."""
        if self.wine_runtimes:
            return list(self.wine_runtimes)
        if self.wine:
            return [
                RuntimeInstallation(
                    name=infer_wine_name(self.wine),
                    path=self.wine,
                    kind="wine",
                    source="System",
                )
            ]
        return []

    def resolved_proton_runtimes(self) -> list[RuntimeInstallation]:
        """Return discovered Proton runtimes, falling back to ``self.proton_paths``."""
        if self.proton_runtimes:
            return list(self.proton_runtimes)
        return [
            RuntimeInstallation(name=infer_proton_name(p), path=p, kind="proton")
            for p in self.proton_paths
        ]

    def find_runtime(self, kind: str, path: str | None) -> RuntimeInstallation | None:
        """Look up a discovered runtime matching *kind* and *path*."""
        if not path:
            return None
        runtimes = (
            self.resolved_proton_runtimes()
            if kind == "proton"
            else self.resolved_wine_runtimes()
        )
        for rt in runtimes:
            if rt.path == path:
                return rt
        try:
            target_resolved = Path(path).expanduser().resolve()
        except OSError:
            return None
        for rt in runtimes:
            try:
                if Path(rt.path).expanduser().resolve() == target_resolved:
                    return rt
            except OSError:
                continue
        return None

    def describe_runtime(
        self,
        runner: str,
        wine_binary: str | None = None,
        proton_path: str | None = None,
        include_source: bool = False,
    ) -> str:
        """Return a user-friendly name for the active Wine or Proton runtime."""
        if runner == "umu":
            if proton_path:
                match = self.find_runtime("proton", proton_path)
                if match:
                    return match.display_label if include_source else match.name
                return infer_proton_name(proton_path)
            runtimes = self.resolved_proton_runtimes()
            if runtimes:
                label = runtimes[0].display_label if include_source else runtimes[0].name
                return t("common.auto_value", value=label)
            return t("common.auto_value", value="GE-Proton")

        if wine_binary:
            match = self.find_runtime("wine", wine_binary)
            if match:
                return match.display_label if include_source else match.name
            return infer_wine_name(wine_binary)
        runtimes = self.resolved_wine_runtimes()
        if runtimes:
            label = runtimes[0].display_label if include_source else runtimes[0].name
            return t("common.auto_value", value=label)
        return t("common.system_wine")


@dataclass
class GlobalSettings:
    """Persistent user preferences stored in ~/.config/exdex/settings.json."""

    language: str = "auto"  # "auto" | "en" | "tr"
    auto_install_detected: bool = False
    default_desktop_runner: str = "wine"
    default_game_runner: str = "umu"
    default_wine_binary: str | None = None
    default_proton_path: str | None = None
    default_sandbox_enabled: bool = True
    default_sandbox_profile: str = "standard"  # "off" | "low" | "standard" | "maximum"
    auto_pin_portable_apps: bool = False
    auto_install_deps: str = "ask"  # "ask" | "safe" | "off"
    prefer_bundled_redists: bool = True
    default_use_discrete_gpu: bool = False

    def __post_init__(self) -> None:
        if self.default_sandbox_profile == "off":
            self.default_sandbox_enabled = False
        elif not self.default_sandbox_enabled:
            self.default_sandbox_profile = "off"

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
    use_discrete_gpu: bool = False
    hdr: bool = False
    sandbox_enabled: bool = True
    sandbox_extra_paths: list[str] = field(default_factory=list)
    sandbox_config: dict[str, Any] | None = None
    icon_path: str | None = None
    desktop_files: list[str] = field(default_factory=list)
    installed_deps: list[str] = field(default_factory=list)

    def resolved_sandbox_config(self) -> Any:
        """Return resolved :class:`SandboxConfig`, migrating legacy sandbox fields if needed."""
        from exdex_runner.sandbox import SandboxConfig, SandboxPathShare, apply_sandbox_profile

        if isinstance(self.sandbox_config, dict):
            return SandboxConfig.from_dict(self.sandbox_config)
        if not self.sandbox_enabled:
            return apply_sandbox_profile("off")
        cfg = apply_sandbox_profile("standard")
        if self.sandbox_extra_paths:
            cfg.shared_paths = [
                SandboxPathShare(path=p, mode="rw")
                for p in self.sandbox_extra_paths
                if p and p.strip()
            ]
        return cfg

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> AppEntry:
        valid_fields = cls.__dataclass_fields__.keys()
        filtered = {k: v for k, v in data.items() if k in valid_fields}
        return cls(**filtered)
