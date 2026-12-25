"""Flatseal-style sandbox policy, Z: drive isolation, hardened bwrap, and pressure-vessel helpers."""

from __future__ import annotations

import os
import re
import shutil
from collections.abc import Mapping
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Any

SANDBOX_PROFILES: tuple[str, ...] = ("off", "low", "standard", "maximum", "custom")
USER_DIR_KEYS: tuple[str, ...] = ("Downloads", "Documents", "Pictures", "Music", "Videos")

_USER_DIR_XDG_MAP: dict[str, str] = {
    "Downloads": "XDG_DOWNLOAD_DIR",
    "Documents": "XDG_DOCUMENTS_DIR",
    "Pictures": "XDG_PICTURES_DIR",
    "Music": "XDG_MUSIC_DIR",
    "Videos": "XDG_VIDEOS_DIR",
}

_DISPLAY_SOCKET_PREFIXES: tuple[str, ...] = ("wayland-",)
_AUDIO_SOCKET_PREFIXES: tuple[str, ...] = ("pipewire-", "pulse")


@dataclass(frozen=True)
class SandboxPathShare:
    """A host directory shared into the sandbox with explicit RO or RW permissions."""

    path: str
    mode: str = "ro"  # "ro" | "rw"

    def to_dict(self) -> dict[str, str]:
        return {"path": self.path, "mode": "rw" if self.mode == "rw" else "ro"}

    @classmethod
    def from_dict(cls, data: Any) -> SandboxPathShare | None:
        if isinstance(data, SandboxPathShare):
            return data
        if isinstance(data, str) and data.strip():
            return cls(path=data.strip(), mode="rw")
        if isinstance(data, Mapping):
            raw_path = str(data.get("path", "")).strip()
            if not raw_path:
                return None
            mode = str(data.get("mode", "ro")).strip().lower()
            return cls(path=raw_path, mode="rw" if mode == "rw" else "ro")
        return None


@dataclass
class SandboxConfig:
    """Granular Flatseal-style sandbox policy for a Windows app or game."""

    profile: str = "standard"  # "off" | "low" | "standard" | "maximum" | "custom"
    isolate_home: bool = True
    disable_z_drive: bool = True
    allow_network: bool = True
    allow_gpu: bool = True
    allow_audio: bool = True
    allow_input_devices: bool = True
    allow_webcam_usb: bool = False
    private_tmp: bool = True
    isolate_namespaces: bool = True
    isolate_ipc: bool = False
    minimal_dev: bool = True
    bypass_pressure_vessel: bool = False
    shared_user_dirs: list[str] = field(default_factory=list)
    shared_paths: list[SandboxPathShare] = field(default_factory=list)

    @property
    def is_enabled(self) -> bool:
        return self.profile != "off"

    def to_dict(self) -> dict[str, Any]:
        return {
            "profile": self.profile,
            "isolate_home": self.isolate_home,
            "disable_z_drive": self.disable_z_drive,
            "allow_network": self.allow_network,
            "allow_gpu": self.allow_gpu,
            "allow_audio": self.allow_audio,
            "allow_input_devices": self.allow_input_devices,
            "allow_webcam_usb": self.allow_webcam_usb,
            "private_tmp": self.private_tmp,
            "isolate_namespaces": self.isolate_namespaces,
            "isolate_ipc": self.isolate_ipc,
            "minimal_dev": self.minimal_dev,
            "bypass_pressure_vessel": self.bypass_pressure_vessel,
            "shared_user_dirs": list(self.shared_user_dirs),
            "shared_paths": [s.to_dict() for s in self.shared_paths],
        }

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> SandboxConfig:
        raw_profile = str(data.get("profile", "standard")).strip().lower()
        profile = raw_profile if raw_profile in SANDBOX_PROFILES else "standard"
        base = apply_sandbox_profile(profile) if profile != "custom" else cls(profile="custom")

        shares: list[SandboxPathShare] = []
        raw_shares = data.get("shared_paths")
        if isinstance(raw_shares, list):
            for item in raw_shares:
                parsed = SandboxPathShare.from_dict(item)
                if parsed is not None:
                    shares.append(parsed)

        raw_user_dirs = data.get("shared_user_dirs")
        user_dirs = (
            [str(k) for k in raw_user_dirs if str(k) in USER_DIR_KEYS]
            if isinstance(raw_user_dirs, list)
            else []
        )

        bool_fields = (
            "isolate_home",
            "disable_z_drive",
            "allow_network",
            "allow_gpu",
            "allow_audio",
            "allow_input_devices",
            "allow_webcam_usb",
            "private_tmp",
            "isolate_namespaces",
            "isolate_ipc",
            "minimal_dev",
            "bypass_pressure_vessel",
        )
        updates: dict[str, Any] = {
            "profile": profile,
            "shared_user_dirs": user_dirs,
            "shared_paths": shares,
        }
        for key in bool_fields:
            if key in data:
                updates[key] = bool(data[key])
        return replace(base, **updates)


def apply_sandbox_profile(
    profile: str,
    existing: SandboxConfig | None = None,
) -> SandboxConfig:
    """Return a :class:`SandboxConfig` configured for *profile*."""
    normalized = profile.strip().lower()
    if normalized not in SANDBOX_PROFILES:
        raise ValueError(f"Unknown sandbox profile: {profile!r}")

    shared_user_dirs = list(existing.shared_user_dirs) if existing else []
    shared_paths = list(existing.shared_paths) if existing else []

    if normalized == "custom":
        if existing is not None:
            return replace(existing, profile="custom")
        return SandboxConfig(profile="custom")

    if normalized == "off":
        return SandboxConfig(
            profile="off",
            isolate_home=False,
            disable_z_drive=False,
            allow_network=True,
            allow_gpu=True,
            allow_audio=True,
            allow_input_devices=True,
            allow_webcam_usb=True,
            private_tmp=False,
            isolate_namespaces=False,
            isolate_ipc=False,
            minimal_dev=False,
            bypass_pressure_vessel=False,
            shared_user_dirs=shared_user_dirs,
            shared_paths=shared_paths,
        )

    if normalized == "low":
        return SandboxConfig(
            profile="low",
            isolate_home=True,
            disable_z_drive=False,
            allow_network=True,
            allow_gpu=True,
            allow_audio=True,
            allow_input_devices=True,
            allow_webcam_usb=False,
            private_tmp=False,
            isolate_namespaces=False,
            isolate_ipc=False,
            minimal_dev=False,
            bypass_pressure_vessel=False,
            shared_user_dirs=shared_user_dirs,
            shared_paths=shared_paths,
        )

    if normalized == "maximum":
        return SandboxConfig(
            profile="maximum",
            isolate_home=True,
            disable_z_drive=True,
            allow_network=False,
            allow_gpu=True,
            allow_audio=True,
            allow_input_devices=False,
            allow_webcam_usb=False,
            private_tmp=True,
            isolate_namespaces=True,
            isolate_ipc=True,
            minimal_dev=True,
            bypass_pressure_vessel=True,
            shared_user_dirs=shared_user_dirs,
            shared_paths=shared_paths,
        )

    # normalized == "standard"
    return SandboxConfig(
        profile="standard",
        isolate_home=True,
        disable_z_drive=True,
        allow_network=True,
        allow_gpu=True,
        allow_audio=True,
        allow_input_devices=True,
        allow_webcam_usb=False,
        private_tmp=True,
        isolate_namespaces=True,
        isolate_ipc=False,
        minimal_dev=True,
        bypass_pressure_vessel=False,
        shared_user_dirs=shared_user_dirs,
        shared_paths=shared_paths,
    )


def is_subpath(child: Path, parent: Path) -> bool:
    try:
        child.resolve().relative_to(parent.resolve())
        return True
    except ValueError:
        return False


def is_unsafe_ro_dir(directory: Path, prefix_path: Path, runtime_dir: Path | None) -> bool:
    """Return True if ro-binding *directory* would shadow writable mounts or expose $HOME."""
    resolved = directory.resolve()
    home = Path.home().resolve()
    unsafe_roots = {Path("/").resolve(), Path("/tmp").resolve(), home}
    if runtime_dir is not None:
        unsafe_roots.add(runtime_dir.resolve())
    if resolved in unsafe_roots:
        return True
    if is_subpath(prefix_path, resolved):
        return True
    return False


def resolve_user_dir(key: str, env: Mapping[str, str] | None = None) -> Path:
    """Resolve a localized XDG user folder (e.g. Downloads -> ~/İndirilenler or ~/Downloads)."""
    source = os.environ if env is None else env
    home = Path(source.get("HOME") or Path.home())
    xdg_var = _USER_DIR_XDG_MAP.get(key)
    if xdg_var:
        explicit = source.get(xdg_var)
        if explicit:
            return Path(explicit.replace("$HOME", str(home))).expanduser()
        xdg_config = Path(source.get("XDG_CONFIG_HOME") or (home / ".config"))
        user_dirs = xdg_config / "user-dirs.dirs"
        if user_dirs.is_file():
            pattern = re.compile(rf'^\s*{re.escape(xdg_var)}\s*=\s*"?([^"\r\n]+)"?\s*$')
            try:
                for line in user_dirs.read_text(encoding="utf-8", errors="ignore").splitlines():
                    match = pattern.match(line)
                    if match:
                        raw = match.group(1).strip().replace("$HOME", str(home))
                        return Path(raw).expanduser()
            except OSError:
                pass
    return home / key


def configure_z_drive(prefix_path: Path, disable_z_drive: bool) -> None:
    """Remove or restore Wine's ``dosdevices/z:`` symlink (Linux root exposure)."""
    drive_c = prefix_path / "drive_c"
    dosdevices = prefix_path / "dosdevices"
    if not drive_c.is_dir() and not dosdevices.is_dir():
        return
    dosdevices.mkdir(parents=True, exist_ok=True)

    c_link = dosdevices / "c:"
    if drive_c.is_dir() and not c_link.exists() and not c_link.is_symlink():
        try:
            c_link.symlink_to("../drive_c")
        except OSError:
            pass

    z_link = dosdevices / "z:"
    if disable_z_drive:
        if z_link.is_symlink() or z_link.is_file():
            z_link.unlink(missing_ok=True)
    else:
        if not z_link.exists() and not z_link.is_symlink():
            try:
                z_link.symlink_to("/")
            except OSError:
                pass


@dataclass(frozen=True)
class ResolvedTarget:
    """Resolved Windows/Linux launch argument and optional read-only staging metadata."""

    launch_arg: str
    stage_ro_bind: tuple[Path, Path] | None = None
    staged_copy: Path | None = None
    warning: str | None = None


def resolve_wine_launch_target(
    target_path: Path,
    prefix_path: Path,
    disable_z_drive: bool,
    bwrap_mode: bool,
    create_stage_dirs: bool = False,
    runtime_dir: Path | None = None,
) -> ResolvedTarget:
    """Translate *target_path* to a ``C:\\...`` path when ``Z:`` is disabled."""
    if not disable_z_drive:
        return ResolvedTarget(launch_arg=str(target_path))

    drive_c = prefix_path / "drive_c"
    try:
        rel = target_path.resolve().relative_to(drive_c.resolve())
        win_path = "C:\\" + "\\".join(rel.parts)
        return ResolvedTarget(launch_arg=win_path)
    except ValueError:
        pass

    stage_dir = drive_c / "ExdexStage"
    win_staged = f"C:\\ExdexStage\\{target_path.name}"

    if bwrap_mode:
        tdir = target_path.parent
        if is_unsafe_ro_dir(tdir, prefix_path, runtime_dir):
            dest_file = stage_dir / target_path.name
            if create_stage_dirs:
                stage_dir.mkdir(parents=True, exist_ok=True)
                if not dest_file.exists():
                    dest_file.touch()
            return ResolvedTarget(
                launch_arg=win_staged,
                stage_ro_bind=(target_path, dest_file),
            )
        if create_stage_dirs:
            stage_dir.mkdir(parents=True, exist_ok=True)
        return ResolvedTarget(
            launch_arg=win_staged,
            stage_ro_bind=(tdir, stage_dir),
        )

    # Non-bwrap mode (e.g. umu / pressure-vessel): stage a copy inside drive_c/ExdexStage
    dest_file = stage_dir / target_path.name
    if create_stage_dirs and target_path.is_file():
        stage_dir.mkdir(parents=True, exist_ok=True)
        shutil.copy2(target_path, dest_file)
    return ResolvedTarget(
        launch_arg=win_staged,
        staged_copy=dest_file,
    )


def _bind_runtime_sockets(
    args: list[str],
    runtime_dir: Path,
    allow_audio: bool,
) -> None:
    """Bind Wayland display sockets (always) and PipeWire/PulseAudio sockets (when allowed)."""
    if not runtime_dir.is_dir():
        return
    try:
        entries = sorted(runtime_dir.iterdir())
    except OSError:
        return
    prefixes = _DISPLAY_SOCKET_PREFIXES + (_AUDIO_SOCKET_PREFIXES if allow_audio else ())
    for item in entries:
        if any(item.name.startswith(pref) for pref in prefixes):
            args.extend(["--bind", str(item), str(item)])


def _bind_minimal_dev(
    args: list[str],
    config: SandboxConfig,
    dev_root: Path = Path("/dev"),
) -> None:
    """Mount minimal ``--dev /dev`` and selectively pass through allowed hardware devices."""
    args.extend(["--dev", "/dev"])
    bound: set[Path] = set()

    def _dev_bind(node: Path) -> None:
        if node.exists() and node not in bound:
            args.extend(["--dev-bind", str(node), str(node)])
            bound.add(node)

    if config.allow_gpu:
        _dev_bind(dev_root / "dri")
        _dev_bind(dev_root / "kfd")
        _dev_bind(dev_root / "ntsync")
        if dev_root.is_dir():
            for nv in sorted(dev_root.glob("nvidia*")):
                _dev_bind(nv)

    if config.allow_input_devices:
        _dev_bind(dev_root / "input")
        if dev_root.is_dir():
            for hid in sorted(dev_root.glob("hidraw*")):
                _dev_bind(hid)

    if config.allow_webcam_usb:
        if dev_root.is_dir():
            for vid in sorted(dev_root.glob("video*")):
                _dev_bind(vid)
        _dev_bind(dev_root / "bus" / "usb")


def build_bwrap_args(
    bwrap_bin: str,
    config: SandboxConfig,
    prefix_path: Path,
    target_path: Path,
    sandbox_home: Path,
    cwd: Path,
    die_with_parent: bool = False,
    extra_ro_roots: tuple[Path, ...] | list[Path] = (),
    stage_ro_bind: tuple[Path, Path] | None = None,
    dev_root: Path = Path("/dev"),
    runtime_dir: Path | None = None,
    env: Mapping[str, str] | None = None,
) -> list[str]:
    """Build a hardened ``bwrap`` prefix command implementing *config*."""
    source_env = os.environ if env is None else env
    if runtime_dir is None:
        rt_str = source_env.get("XDG_RUNTIME_DIR")
        runtime_dir = Path(rt_str) if rt_str else None

    args: list[str] = [bwrap_bin]
    if die_with_parent:
        args.append("--die-with-parent")

    if config.isolate_namespaces:
        args.extend(
            [
                "--unshare-pid",
                "--unshare-uts",
                "--unshare-cgroup",
                "--cap-drop",
                "ALL",
                "--new-session",
            ]
        )
    if not config.allow_network:
        args.append("--unshare-net")
    if config.isolate_ipc:
        args.append("--unshare-ipc")

    args.extend(["--proc", "/proc"])

    if config.minimal_dev:
        _bind_minimal_dev(args, config, dev_root=dev_root)
    else:
        args.extend(["--dev-bind", "/dev", "/dev"])

    for sys_dir in ("/usr", "/lib", "/lib64", "/bin", "/sbin", "/etc", "/sys"):
        if Path(sys_dir).exists():
            args.extend(["--ro-bind", sys_dir, sys_dir])

    bound_ro: set[Path] = set()
    for ro_root in extra_ro_roots:
        if ro_root.exists() and not is_subpath(ro_root, prefix_path) and ro_root not in bound_ro:
            args.extend(["--ro-bind", str(ro_root), str(ro_root)])
            bound_ro.add(ro_root)

    # Bind external target/cwd read-only when NOT using ExdexStage inside drive_c
    target_paths_to_expose: list[Path] = []
    if stage_ro_bind is None:
        target_paths_to_expose.append(target_path)
        resolved_target = target_path.resolve()
        if resolved_target != target_path:
            target_paths_to_expose.append(resolved_target)

        for tpath in target_paths_to_expose:
            tdir = tpath.parent
            if is_subpath(tdir, prefix_path):
                continue
            if is_unsafe_ro_dir(tdir, prefix_path, runtime_dir):
                if tpath.exists() and tpath not in bound_ro:
                    args.extend(["--ro-bind", str(tpath), str(tpath)])
                    bound_ro.add(tpath)
            elif tdir.exists() and tdir not in bound_ro:
                args.extend(["--ro-bind", str(tdir), str(tdir)])
                bound_ro.add(tdir)

        if (
            cwd.exists()
            and not is_subpath(cwd, prefix_path)
            and cwd not in bound_ro
            and not is_unsafe_ro_dir(cwd, prefix_path, runtime_dir)
        ):
            args.extend(["--ro-bind", str(cwd), str(cwd)])
            bound_ro.add(cwd)

    # Temporary filesystem: private --tmpfs /tmp + scoped X11 socket, or shared /tmp
    if config.private_tmp:
        args.extend(["--tmpfs", "/tmp"])
        x11_dir = Path("/tmp/.X11-unix")
        if x11_dir.exists():
            args.extend(["--bind", str(x11_dir), str(x11_dir)])
    else:
        args.extend(["--bind", "/tmp", "/tmp"])

    if runtime_dir is not None:
        _bind_runtime_sockets(args, runtime_dir, allow_audio=config.allow_audio)

    xauth_str = source_env.get("XAUTHORITY")
    if xauth_str:
        xauth_path = Path(xauth_str)
        if xauth_path.is_file():
            args.extend(["--ro-bind", str(xauth_path), str(xauth_path)])

    # Writable prefix mounts
    args.extend(["--bind", str(prefix_path), str(prefix_path)])
    if config.isolate_home and not is_subpath(sandbox_home, prefix_path):
        args.extend(["--bind", str(sandbox_home), str(sandbox_home)])

    # Staged external executable RO bind AFTER --bind <prefix_path> so it stays strictly RO
    if stage_ro_bind is not None:
        src_path, dest_path = stage_ro_bind
        if src_path.exists():
            args.extend(["--ro-bind", str(src_path), str(dest_path)])

    # Quick user-dir shares (localized XDG user folders)
    for key in config.shared_user_dirs:
        udir = resolve_user_dir(key, env=source_env)
        if udir.exists():
            args.extend(["--bind", str(udir), str(udir)])

    # Explicit Flatseal RO / RW path shares
    for share in config.shared_paths:
        spath = Path(share.path).expanduser()
        if spath.exists():
            flag = "--ro-bind" if share.mode == "ro" else "--bind"
            args.extend([flag, str(spath), str(spath)])

    # If host /tmp is bound RW and target sits directly in /tmp without staging, re-apply RO bind
    if not config.private_tmp and stage_ro_bind is None:
        for tpath in target_paths_to_expose:
            if tpath.parent.resolve() == Path("/tmp").resolve() and tpath.exists():
                args.extend(["--ro-bind", str(tpath), str(tpath)])

    if config.isolate_home:
        args.extend(["--setenv", "HOME", str(sandbox_home)])

    args.append("--")
    return args


def apply_pressure_vessel_sandbox(
    env: dict[str, str],
    config: SandboxConfig,
    sandbox_home: Path,
    env_source: Mapping[str, str] | None = None,
) -> None:
    """Configure native ``PRESSURE_VESSEL_*`` isolation env vars for ``umu-run``."""
    if config.isolate_home:
        env["PRESSURE_VESSEL_SHARE_HOME"] = "0"
        env["PRESSURE_VESSEL_HOME"] = str(sandbox_home)
        env["HOME"] = str(sandbox_home)

    if config.isolate_namespaces:
        env["PRESSURE_VESSEL_SHARE_PID"] = "0"

    ro_paths: list[str] = []
    rw_paths: list[str] = []

    for key in config.shared_user_dirs:
        udir = resolve_user_dir(key, env=env_source)
        if udir.exists():
            rw_paths.append(str(udir))

    for share in config.shared_paths:
        spath = Path(share.path).expanduser()
        if spath.exists():
            if share.mode == "ro":
                ro_paths.append(str(spath))
            else:
                rw_paths.append(str(spath))

    if ro_paths:
        env["PRESSURE_VESSEL_FILESYSTEMS_RO"] = ":".join(ro_paths)
    if rw_paths:
        env["PRESSURE_VESSEL_FILESYSTEMS_RW"] = ":".join(rw_paths)
