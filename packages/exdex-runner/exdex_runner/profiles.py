"""Built-in performance and compatibility profile presets."""

from __future__ import annotations

from dataclasses import replace

from exdex_runner.models import AppEntry, GlobalSettings, SystemCapabilities

PROFILE_NAMES: tuple[str, ...] = ("desktop", "gaming", "low_spec", "custom")


def apply_profile(
    entry: AppEntry,
    profile: str,
    capabilities: SystemCapabilities | None = None,
    settings: GlobalSettings | None = None,
) -> AppEntry:
    """Return a copy of *entry* updated with the requested built-in profile preset."""
    if profile not in PROFILE_NAMES:
        raise ValueError(f"Unknown profile: {profile!r}")

    caps = capabilities or SystemCapabilities(wine="wine")
    wine_default = (
        entry.wine_binary
        or (settings.default_wine_binary if settings and settings.default_wine_binary else None)
    )
    proton_default = (
        entry.proton_path
        or (settings.default_proton_path if settings and settings.default_proton_path else None)
    )

    if profile == "custom":
        return replace(entry, profile="custom")

    if profile == "desktop":
        desired_runner = settings.default_desktop_runner if settings else "wine"
        use_umu = desired_runner == "umu" and bool(caps.umu_run)
        return replace(
            entry,
            profile="desktop",
            runner="umu" if use_umu else "wine",
            wine_binary=entry.wine_binary if use_umu else wine_default,
            proton_path=proton_default if use_umu else entry.proton_path,
            wine_arch="win64" if use_umu else entry.wine_arch,
            dxvk=False,
            vkd3d=False,
            esync=True,
            fsync=True,
            ntsync=False,
            gamemode=False,
            gamescope=False,
            mangohud=False,
            use_discrete_gpu=bool(settings.default_use_discrete_gpu) if settings else False,
        )

    if profile == "gaming":
        desired_runner = settings.default_game_runner if settings else "umu"
        use_umu = desired_runner == "umu" and bool(caps.umu_run)
        return replace(
            entry,
            profile="gaming",
            runner="umu" if use_umu else "wine",
            wine_binary=entry.wine_binary if use_umu else wine_default,
            proton_path=proton_default if use_umu else entry.proton_path,
            wine_arch="win64" if use_umu else entry.wine_arch,
            dxvk=True if use_umu else bool(caps.dxvk_dir),
            vkd3d=True if use_umu else bool(caps.vkd3d_dir),
            esync=True,
            fsync=True,
            ntsync=bool(caps.ntsync_available),
            gamemode=bool(caps.gamemode),
            gamescope=False,
            mangohud=False,
            use_discrete_gpu=bool(caps.has_discrete_gpu),
        )

    # profile == "low_spec"
    return replace(
        entry,
        profile="low_spec",
        runner="wine",
        wine_binary=wine_default,
        dxvk=bool(caps.dxvk_dir),
        vkd3d=False,
        esync=True,
        fsync=True,
        ntsync=False,
        gamemode=bool(caps.gamemode),
        gamescope=False,
        mangohud=False,
        use_discrete_gpu=bool(settings.default_use_discrete_gpu) if settings else False,
    )
