"""Automated verification tests for ExdexOS Track B Milestone 2 (Part 2):
Online Calamares Installer, Btrfs/Snapper, GRUB, and optional NVIDIA."""

from __future__ import annotations

import importlib.util
import json
import os
import shutil
import subprocess
import sys
import types
from pathlib import Path
from typing import Any

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
CALAMARES_PKG_DIR = REPO_ROOT / "packages" / "calamares"
CONFIG_PKG_DIR = REPO_ROOT / "packages" / "exdex-calamares-config"
ETC_CALAMARES = CONFIG_PKG_DIR / "etc" / "calamares"
MODULES_DIR = ETC_CALAMARES / "modules"
BRANDING_DIR = ETC_CALAMARES / "branding" / "exdexos"
PACSTRAP_MOD_DIR = CONFIG_PKG_DIR / "usr" / "lib" / "calamares" / "modules" / "pacstrap"
POSTINSTALL_SCRIPT = CONFIG_PKG_DIR / "usr" / "lib" / "exdexos" / "calamares-postinstall.sh"
GPU_DETECT_SCRIPT = CONFIG_PKG_DIR / "usr" / "lib" / "exdexos" / "calamares-detect-gpu.sh"
INSTALLER_DESKTOP = CONFIG_PKG_DIR / "usr" / "share" / "applications" / "exdex-installer.desktop"
INSTALLER_ASSETS_DIR = CONFIG_PKG_DIR / "usr" / "share" / "exdexos" / "installer-assets"
ISO_DIR = REPO_ROOT / "iso"
SCRIPTS_DIR = REPO_ROOT / "scripts"

CALAMARES_SHA256 = "144cbbf6bdcebfb21685950db4f0777218519df095f62f4aa392f28348110d18"
REPO_URL = "https://github.com/exdexos/ExdexOS/releases/download/repo-x86_64"


def _load_yaml(path: Path) -> Any:
    """Load YAML using PyYAML in current interpreter or system python3 fallback."""
    try:
        import yaml  # type: ignore[import-untyped]

        return yaml.safe_load(path.read_text(encoding="utf-8"))
    except ModuleNotFoundError:
        py3 = shutil.which("python3")
        assert py3 is not None, "python3 with PyYAML is required to validate YAML files"
        res = subprocess.run(
            [
                py3,
                "-c",
                "import json, pathlib, sys, yaml; "
                "print(json.dumps(yaml.safe_load(pathlib.Path(sys.argv[1]).read_text(encoding='utf-8'))))",
                str(path),
            ],
            capture_output=True,
            text=True,
            check=True,
        )
        return json.loads(res.stdout)


def _official_arch_packages() -> set[str]:
    res = subprocess.run(
        ["pacman", "-Slq", "core", "extra", "multilib"],
        capture_output=True,
        text=True,
        check=True,
    )
    return set(res.stdout.splitlines())


def _local_packages() -> set[str]:
    return {p.parent.name for p in (REPO_ROOT / "packages").glob("*/PKGBUILD")}


def _strip_dep_version(dep: str) -> str:
    for op in (">=", "<=", "=", ">", "<"):
        if op in dep:
            dep = dep.split(op, 1)[0]
    return dep.strip()


def _parse_srcinfo_field(srcinfo: str, key: str) -> list[str]:
    values: list[str] = []
    prefix = f"\t{key} = "
    for line in srcinfo.splitlines():
        if line.startswith(prefix):
            values.append(line[len(prefix) :].strip())
    return values


# ---------------------------------------------------------------------------
# 1. packages/calamares/PKGBUILD & .gitignore
# ---------------------------------------------------------------------------


def test_gitignore_ignores_calamares_tarballs_and_qcow2() -> None:
    gitignore = (REPO_ROOT / ".gitignore").read_text(encoding="utf-8")
    lines = {line.strip() for line in gitignore.splitlines()}
    assert "packages/calamares/*.tar.gz" in lines
    assert "*.qcow2" in lines


def test_calamares_pkgbuild_metadata_flags_and_deps(tmp_path: Path) -> None:
    pkgbuild = CALAMARES_PKG_DIR / "PKGBUILD"
    assert pkgbuild.is_file(), f"Missing {pkgbuild}"

    res = subprocess.run(["bash", "-n", str(pkgbuild)], capture_output=True, text=True)
    assert res.returncode == 0, res.stderr

    text = pkgbuild.read_text(encoding="utf-8")
    assert "pkgname=calamares" in text
    assert "pkgver=3.4.3" in text
    assert "https://codeberg.org/Calamares/calamares/releases/download/v${pkgver}" in text or (
        "https://codeberg.org/Calamares/calamares/releases/download/v3.4.3/calamares-3.4.3.tar.gz" in text
    )
    assert CALAMARES_SHA256 in text
    assert "FileSystem.cpp" in text and ".toLower()" in text
    for flag in (
        "-G Ninja",
        "-DCMAKE_BUILD_TYPE=Release",
        "-DCMAKE_INSTALL_PREFIX=/usr",
        "-DCMAKE_INSTALL_LIBDIR=lib",
        "-DWITH_QT6=ON",
        "-DWITH_PYBIND11=ON",
        "-DINSTALL_CONFIG=OFF",
        "-DBUILD_TESTING=OFF",
        "-DSKIP_MODULES=",
    ):
        assert flag in text, f"Missing CMake flag {flag} in {pkgbuild}"

    for skipped in (
        "dracut",
        "dracutlukscfg",
        "dummycpp",
        "dummyprocess",
        "dummypython",
        "dummypythonqt",
        "initramfs",
        "initramfscfg",
        "interactiveterminal",
        "openrcdmcryptcfg",
        "packagechooserq",
        "plymouthcfg",
        "services-openrc",
        "tracking",
        "unpackfs",
        "webview",
        "zfs",
        "zfshostid",
    ):
        assert skipped in text, f"Expected unused module '{skipped}' in SKIP_MODULES"

    srcinfo_env = {
        **os.environ,
        "BUILDDIR": str(tmp_path),
        "PKGDEST": str(tmp_path),
        "SRCDEST": str(tmp_path),
        "SRCPKGDEST": str(tmp_path),
        "LOGDEST": str(tmp_path),
    }
    srcinfo_res = subprocess.run(
        ["makepkg", "--printsrcinfo"],
        cwd=CALAMARES_PKG_DIR,
        env=srcinfo_env,
        capture_output=True,
        text=True,
    )
    assert srcinfo_res.returncode == 0, srcinfo_res.stderr
    srcinfo = srcinfo_res.stdout
    assert "\tpkgver = 3.4.3" in srcinfo
    assert f"\tsha256sums = {CALAMARES_SHA256}" in srcinfo

    avail = _official_arch_packages()
    deps = _parse_srcinfo_field(srcinfo, "depends") + _parse_srcinfo_field(srcinfo, "makedepends")
    assert deps, "Expected depends/makedepends in calamares .SRCINFO"
    missing = [_strip_dep_version(d) for d in deps if _strip_dep_version(d) not in avail]
    assert not missing, f"calamares PKGBUILD has non-Arch dependencies: {missing}"


# ---------------------------------------------------------------------------
# 2. packages/exdex-calamares-config/PKGBUILD (self-contained + builds cleanly)
# ---------------------------------------------------------------------------


def test_exdex_calamares_config_pkgbuild_self_contained_and_builds(tmp_path: Path) -> None:
    pkgbuild = CONFIG_PKG_DIR / "PKGBUILD"
    assert pkgbuild.is_file(), f"Missing {pkgbuild}"

    res = subprocess.run(["bash", "-n", str(pkgbuild)], capture_output=True, text=True)
    assert res.returncode == 0, res.stderr

    text = pkgbuild.read_text(encoding="utf-8")
    assert "pkgname=exdex-calamares-config" in text
    assert "pkgver=1.0.0" in text
    assert "arch=('any')" in text
    # Must be self-contained inside packages/exdex-calamares-config/ for build-repo.yml CI
    assert "../.." not in text, "exdex-calamares-config PKGBUILD must not reference ../../ outside its directory"

    srcinfo_env = {
        **os.environ,
        "BUILDDIR": str(tmp_path),
        "PKGDEST": str(tmp_path),
        "SRCDEST": str(tmp_path),
        "SRCPKGDEST": str(tmp_path),
        "LOGDEST": str(tmp_path),
    }
    srcinfo_res = subprocess.run(
        ["makepkg", "--printsrcinfo"],
        cwd=CONFIG_PKG_DIR,
        env=srcinfo_env,
        capture_output=True,
        text=True,
    )
    assert srcinfo_res.returncode == 0, srcinfo_res.stderr
    srcinfo = srcinfo_res.stdout
    deps = set(_parse_srcinfo_field(srcinfo, "depends"))
    for req in ("calamares", "arch-install-scripts", "btrfs-progs", "dosfstools", "grub", "efibootmgr", "os-prober", "polkit"):
        assert req in deps, f"Missing dependency '{req}' in exdex-calamares-config"

    # Copy ONLY packages/exdex-calamares-config to an isolated temp dir (exact mirror of build-repo.yml)
    # and run makepkg -fc -d to verify it packages cleanly with zero missing files!
    isolated = tmp_path / "exdex-calamares-config"
    shutil.copytree(CONFIG_PKG_DIR, isolated)
    out_dir = tmp_path / "out"
    out_dir.mkdir()
    env = os.environ.copy()
    env["PKGDEST"] = str(out_dir)
    build_res = subprocess.run(
        ["makepkg", "-fc", "-d", "--noconfirm"],
        cwd=isolated,
        env=env,
        capture_output=True,
        text=True,
    )
    assert build_res.returncode == 0, build_res.stdout + build_res.stderr
    built = list(out_dir.glob("exdex-calamares-config-*.pkg.tar.*"))
    assert len(built) == 1, f"Expected 1 built package, found: {built}"

    # Inspect packaged file list
    tar_res = subprocess.run(["tar", "-tf", str(built[0])], capture_output=True, text=True, check=True)
    members = set(tar_res.stdout.splitlines())
    for expected in (
        "etc/calamares/settings.conf",
        "etc/calamares/pacman-online.conf",
        "etc/calamares/netinstall-groups.yaml",
        "etc/calamares/branding/exdexos/branding.desc",
        "etc/calamares/branding/exdexos/show.qml",
        "etc/calamares/branding/exdexos/exdexos-logo.png",
        "etc/calamares/branding/exdexos/exdexos-banner.png",
        "etc/calamares/modules/pacstrap.conf",
        "etc/calamares/modules/packagechooser-gpu.conf",
        "etc/calamares/modules/mount.conf",
        "etc/calamares/modules/partition.conf",
        "etc/calamares/modules/netinstall.conf",
        "etc/calamares/modules/packages.conf",
        "etc/calamares/modules/umount.conf",
        "etc/calamares/modules/shellprocess-exdex-postinstall.conf",
        "usr/lib/calamares/modules/pacstrap/module.desc",
        "usr/lib/calamares/modules/pacstrap/main.py",
        "usr/lib/exdexos/calamares-postinstall.sh",
        "usr/lib/exdexos/calamares-detect-gpu.sh",
        "usr/lib/systemd/system/exdex-calamares-gpu-detect.service",
        "usr/share/applications/exdex-installer.desktop",
    ):
        assert expected in members, f"Built package missing {expected}"


# ---------------------------------------------------------------------------
# 3. Calamares YAML configs, package validation, branding & desktop entry
# ---------------------------------------------------------------------------


def test_all_calamares_yaml_files_parse_cleanly() -> None:
    yaml_files = (
        [
            ETC_CALAMARES / "settings.conf",
            ETC_CALAMARES / "netinstall-groups.yaml",
            BRANDING_DIR / "branding.desc",
            PACSTRAP_MOD_DIR / "module.desc",
        ]
        + sorted(MODULES_DIR.glob("*.conf"))
    )
    assert len(yaml_files) >= 15, f"Expected Calamares YAML configs, found {len(yaml_files)}"
    for path in yaml_files:
        assert path.is_file(), f"Missing {path}"
        parsed = _load_yaml(path)
        assert parsed is not None, f"YAML parsed as None: {path}"


def test_settings_conf_wires_online_pipeline_and_instances() -> None:
    settings = _load_yaml(ETC_CALAMARES / "settings.conf")
    assert settings["branding"] == "exdexos"
    assert settings["dont-chroot"] is False

    # Verify instances map packagechooser@gpu-drivers and shellprocess@exdex-postinstall
    instances = {item["id"]: item for item in settings.get("instances", [])}
    assert "gpu-drivers" in instances
    assert instances["gpu-drivers"]["module"] == "packagechooser"
    assert (MODULES_DIR / instances["gpu-drivers"]["config"]).is_file()
    assert "exdex-postinstall" in instances
    assert instances["exdex-postinstall"]["module"] == "shellprocess"
    assert (MODULES_DIR / instances["exdex-postinstall"]["config"]).is_file()

    # Flatten sequence
    seq = settings["sequence"]
    show_steps: list[str] = []
    exec_steps: list[str] = []
    for block in seq:
        if "show" in block:
            show_steps.extend(block["show"])
        if "exec" in block:
            exec_steps.extend(block["exec"])

    for step in (
        "welcome",
        "locale",
        "keyboard",
        "partition",
        "packagechooser@gpu-drivers",
        "netinstall",
        "users",
        "summary",
        "finished",
    ):
        assert step in show_steps, f"Missing UI step '{step}' in settings.conf"
    assert show_steps.index("partition") < show_steps.index("packagechooser@gpu-drivers") < show_steps.index("netinstall")

    required_exec = [
        "partition",
        "mount",
        "pacstrap",
        "machineid",
        "fstab",
        "locale",
        "keyboard",
        "localecfg",
        "luksbootkeyfile",
        "luksopenswaphookcfg",
        "packages",
        "users",
        "displaymanager",
        "networkcfg",
        "hwclock",
        "services-systemd",
        "initcpiocfg",
        "initcpio",
        "grubcfg",
        "shellprocess@exdex-postinstall",
        "bootloader",
        "umount",
    ]
    for step in required_exec:
        assert step in exec_steps, f"Missing exec step '{step}' in settings.conf"

    # Critical ordering invariants
    assert exec_steps.index("mount") < exec_steps.index("pacstrap") < exec_steps.index("packages")
    assert exec_steps.index("grubcfg") < exec_steps.index("shellprocess@exdex-postinstall") < exec_steps.index("bootloader")
    assert exec_steps.index("bootloader") < exec_steps.index("umount")


def test_pacman_online_conf_has_pure_arch_and_exdexos() -> None:
    conf = (ETC_CALAMARES / "pacman-online.conf").read_text(encoding="utf-8")
    assert "[core]" in conf
    assert "[extra]" in conf
    assert "[multilib]" in conf
    assert "[exdexos]" in conf
    assert "SigLevel = Required DatabaseRequired" in conf
    assert "TrustAll" not in conf
    assert f"Server = {REPO_URL}" in conf
    assert "file://" not in conf.lower()
    assert "cachyos" not in conf.lower()


def test_partition_mount_grub_bootloader_and_services_configs() -> None:
    partition = _load_yaml(MODULES_DIR / "partition.conf")
    assert partition["defaultFileSystemType"] == "btrfs"
    assert "btrfs" in partition["availableFileSystemTypes"]
    assert "ext4" in partition["availableFileSystemTypes"]
    assert partition["efiSystemPartition"] == "/boot/efi"
    assert partition["efiSystemPartitionSize"] == "512M"
    assert partition["initialSwapChoice"] == "none"

    mount = _load_yaml(MODULES_DIR / "mount.conf")
    subvols = {sv["subvolume"]: sv["mountPoint"] for sv in mount["btrfsSubvolumes"]}
    assert subvols == {
        "/@": "/",
        "/@home": "/home",
        "/@log": "/var/log",
        "/@cache": "/var/cache",
        "/@.snapshots": "/.snapshots",
    }
    btrfs_opts = mount["mountOptions"]
    btrfs_entry = [entry for entry in btrfs_opts if entry["filesystem"] == "btrfs"][0]
    for opt in ("noatime", "compress=zstd:1", "space_cache=v2"):
        assert opt in btrfs_entry["options"], f"Missing Btrfs mount option {opt}"

    packages_cfg = _load_yaml(MODULES_DIR / "packages.conf")
    assert packages_cfg["backend"] == "pacman"

    initcpio = _load_yaml(MODULES_DIR / "initcpio.conf")
    assert initcpio["kernel"] == "linux-zen"

    grubcfg = _load_yaml(MODULES_DIR / "grubcfg.conf")
    assert grubcfg["always_use_defaults"] is True
    assert grubcfg["keep_distributor"] is False
    defaults = grubcfg["defaults"]
    assert defaults["GRUB_DISTRIBUTOR"] == "ExdexOS"
    assert defaults["GRUB_DISABLE_OS_PROBER"] is False
    # GRUB cannot write grubenv on Btrfs ("sparse file not allowed")
    assert defaults["GRUB_DEFAULT"] == 0
    assert defaults["GRUB_SAVEDEFAULT"] is False

    shellprocess_cfg = _load_yaml(MODULES_DIR / "shellprocess-exdex-postinstall.conf")
    assert shellprocess_cfg["dontChroot"] is True
    script_entries = shellprocess_cfg["script"]
    cmd_str = script_entries[0]["command"] if isinstance(script_entries[0], dict) else script_entries[0]
    assert "${ROOT}" in cmd_str, "Calamares 3.4.3 shellprocess requires ${ROOT} macro syntax"
    assert "@@ROOT@@" not in cmd_str, "Legacy @@ROOT@@ macro is not expanded in Calamares 3.4.3"

    umount_cfg = _load_yaml(MODULES_DIR / "umount.conf")
    assert umount_cfg["emergency"] is True

    bootloader = _load_yaml(MODULES_DIR / "bootloader.conf")
    assert bootloader["efiBootLoader"] == "grub"
    assert bootloader["kernel"] == "/vmlinuz-linux-zen"
    assert bootloader["img"] == "/initramfs-linux-zen.img"
    assert bootloader["fallback"] == "/initramfs-linux-zen-fallback.img"

    services = _load_yaml(MODULES_DIR / "services-systemd.conf")
    unit_names = {u["name"] for u in services["units"]}
    for svc in (
        "sddm",
        "NetworkManager",
        "bluetooth",
        "systemd-timesyncd",
        "power-profiles-daemon",
        "grub-btrfsd",
        "snapper-timeline.timer",
        "snapper-cleanup.timer",
    ):
        assert svc in unit_names, f"Missing systemd unit '{svc}' in services-systemd.conf"

    users = _load_yaml(MODULES_DIR / "users.conf")
    user_groups = {g["name"] if isinstance(g, dict) else g for g in users["defaultGroups"]}
    for grp in ("wheel", "audio", "video", "storage", "network", "power", "gamemode"):
        assert grp in user_groups
    assert users["sudoersGroup"] == "wheel"
    assert users["setRootPassword"] is True


def test_pacstrap_and_netinstall_packages_exist_and_are_disjoint() -> None:
    pacstrap_cfg = _load_yaml(MODULES_DIR / "pacstrap.conf")
    base_pkgs = pacstrap_cfg["basePackages"]
    assert "exdexos-keyring" in base_pkgs
    assert len(base_pkgs) == len(set(base_pkgs)), "Duplicate packages in pacstrap.conf"

    netinstall_cfg = _load_yaml(MODULES_DIR / "netinstall.conf")
    assert netinstall_cfg["groupsUrl"] == "file:///etc/calamares/netinstall-groups.yaml"

    groups = _load_yaml(ETC_CALAMARES / "netinstall-groups.yaml")
    assert isinstance(groups, list) and len(groups) == 4

    # Verify expected groups & default selections
    gaming_group = next(g for g in groups if "Gaming" in g["name"])
    media_group = next(g for g in groups if "Multimedia" in g["name"])
    dev_group = next(g for g in groups if "Developer" in g["name"])

    assert gaming_group["selected"] is True
    bundle = next(g for g in groups if g["name"] == "Game Launchers / Oyun Başlatıcıları")
    assert bundle["selected"] is False and bundle["packages"] == ["exdex-games"]
    live = set((ISO_DIR / "packages.x86_64").read_text().splitlines())
    assert not {"exdex-games", "steam", "lutris", "heroic-games-launcher", "faugus-launcher"} & (live | set(base_pkgs))
    assert "exdex-runner" in live & set(base_pkgs)
    assert media_group["selected"] is False
    assert dev_group["selected"] is False

    gpu_cfg = _load_yaml(MODULES_DIR / "packagechooser-gpu.conf")
    assert gpu_cfg["mode"] == "required"
    assert gpu_cfg["method"] == "packages"
    assert gpu_cfg["labels"]["step"] == "Graphics Driver"
    assert "step[tr]" in gpu_cfg["labels"]
    assert gpu_cfg["default"] in ("open-source", "nvidia-proprietary")

    gpu_items = {item["id"]: item for item in gpu_cfg["items"]}
    assert set(gpu_items) == {"nvidia-proprietary", "open-source"}
    for item in gpu_items.values():
        assert "name[tr]" in item
        assert "description[tr]" in item

    nv_pkgs = gpu_items["nvidia-proprietary"]["packages"]
    for nv_pkg in ("nvidia-open-dkms", "linux-zen-headers", "nvidia-utils", "lib32-nvidia-utils", "nvidia-settings"):
        assert nv_pkg in nv_pkgs
    assert gpu_items["open-source"]["packages"] == []

    netinstall_pkgs: list[str] = []
    for g in groups:
        netinstall_pkgs.extend(g["packages"])
    assert len(netinstall_pkgs) == len(set(netinstall_pkgs)), "Duplicate packages across netinstall groups"

    # Base packages, GPU driver packages, and netinstall packages must be completely disjoint
    assert not (set(base_pkgs) & set(netinstall_pkgs)), "Overlap between pacstrap.conf and netinstall-groups.yaml"
    assert not (set(base_pkgs) & set(nv_pkgs)), "Overlap between pacstrap.conf and packagechooser-gpu.conf"
    assert not (set(netinstall_pkgs) & set(nv_pkgs)), "Overlap between netinstall-groups.yaml and packagechooser-gpu.conf"

    # Verify every single package exists in official Arch core/extra/multilib OR local packages/
    avail = _official_arch_packages() | _local_packages()
    all_target_pkgs = base_pkgs + netinstall_pkgs + nv_pkgs
    missing = [p for p in all_target_pkgs if p not in avail]
    assert not missing, f"Unknown packages in installer configs: {missing}"


def test_branding_and_installer_desktop_entry() -> None:
    branding = _load_yaml(BRANDING_DIR / "branding.desc")
    assert branding["componentName"] == "exdexos"
    assert branding["strings"]["productName"] == "ExdexOS"
    assert branding["images"]["productLogo"] == "exdexos-logo.png"
    assert branding["images"]["productWelcome"] == "exdexos-banner.png"
    assert branding["slideshow"] == "show.qml"
    assert branding["style"]["SidebarBackground"] == "#000000"
    slides = (BRANDING_DIR / "show.qml").read_text()
    assert slides.count('color: "#000000"') == slides.count("Slide {") > 0

    # Verify branding assets match canonical repo assets byte-for-byte
    assert (BRANDING_DIR / "exdexos-logo.png").read_bytes() == (
        REPO_ROOT / "assets" / "branding" / "ExdexOS-Logo.png"
    ).read_bytes()
    assert (BRANDING_DIR / "exdexos-banner.png").read_bytes() == (
        REPO_ROOT / "assets" / "branding" / "ExdexOS-Banner.png"
    ).read_bytes()
    assert (BRANDING_DIR / "show.qml").is_file()

    # Desktop launcher valid and bilingual
    assert INSTALLER_DESKTOP.is_file()
    text = INSTALLER_DESKTOP.read_text(encoding="utf-8")
    assert "Name=Install ExdexOS" in text
    assert "Name[tr]=ExdexOS'u Kur" in text
    assert "Comment[tr]=" in text
    assert "Exec=pkexec /usr/bin/calamares" in text
    assert "Icon=exdexos-logo" in text

    validator = shutil.which("desktop-file-validate")
    assert validator is not None
    res = subprocess.run([validator, str(INSTALLER_DESKTOP)], capture_output=True, text=True)
    assert res.returncode == 0, res.stdout + res.stderr


# ---------------------------------------------------------------------------
# 4. Custom pacstrap Python module unit tests
# ---------------------------------------------------------------------------


def _load_pacstrap_module():
    mod_path = PACSTRAP_MOD_DIR / "main.py"
    assert mod_path.is_file(), f"Missing {mod_path}"
    spec = importlib.util.spec_from_file_location("exdex_calamares_pacstrap", mod_path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_pacstrap_helpers_dedup_command_and_config_sync(tmp_path: Path) -> None:
    mod = _load_pacstrap_module()

    assert mod.deduplicate_packages(["base", "linux-zen", "base", "  ", "grub"]) == [
        "base",
        "linux-zen",
        "grub",
    ]

    cmd = mod.build_pacstrap_command("/mnt/target", "/etc/calamares/pacman-online.conf", ["base", "linux-zen", "base"])
    assert cmd == [
        "unshare",
        "--mount",
        "--propagation",
        "slave",
        "pacstrap",
        "-K",
        "-C",
        "/etc/calamares/pacman-online.conf",
        "/mnt/target",
        "base",
        "linux-zen",
    ]

    target_root = tmp_path / "target"
    (target_root / "etc").mkdir(parents=True)
    (target_root / "etc" / "resolv.conf").symlink_to("/run/systemd/resolve/stub-resolv.conf")
    pacman_src = tmp_path / "pacman-online.conf"
    pacman_src.write_text("[exdexos]\nServer = https://example.test\n", encoding="utf-8")
    mirror_src = tmp_path / "mirrorlist"
    mirror_src.write_text("Server = https://geo.mirror.pkgbuild.com/$repo/os/$arch\n", encoding="utf-8")
    resolv_real = tmp_path / "resolv-real.conf"
    resolv_real.write_text("nameserver 1.1.1.1\n", encoding="utf-8")
    resolv_src = tmp_path / "resolv.conf"
    resolv_src.symlink_to(resolv_real)

    mod.sync_target_pacman_config(str(target_root), str(pacman_src), str(mirror_src), str(resolv_src))
    assert (target_root / "etc" / "pacman.conf").read_text(encoding="utf-8") == pacman_src.read_text(encoding="utf-8")
    assert (target_root / "etc" / "pacman.d" / "mirrorlist").read_text(encoding="utf-8") == mirror_src.read_text(
        encoding="utf-8"
    )
    target_resolv = target_root / "etc" / "resolv.conf"
    assert target_resolv.is_file() and not target_resolv.is_symlink()
    assert target_resolv.read_text(encoding="utf-8") == "nameserver 1.1.1.1\n"

    normalized, changed = mod.normalize_partition_filesystems(
        [{"mountPoint": "/", "fs": "Btrfs"}, {"mountPoint": "/boot/efi", "fs": "fat32"}]
    )
    assert changed is True
    assert normalized == [{"mountPoint": "/", "fs": "btrfs"}, {"mountPoint": "/boot/efi", "fs": "fat32"}]
    _, changed_again = mod.normalize_partition_filesystems(normalized)
    assert changed_again is False


def test_pacstrap_run_with_mocked_libcalamares(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    mod = _load_pacstrap_module()

    target_root = tmp_path / "root"
    target_root.mkdir()
    pacman_conf = tmp_path / "pacman-online.conf"
    pacman_conf.write_text("[core]\n[exdexos]\n", encoding="utf-8")
    mirrorlist = tmp_path / "mirrorlist"
    mirrorlist.write_text("Server = https://mirror.example/$repo/os/$arch\n", encoding="utf-8")
    resolv_conf = tmp_path / "resolv.conf"
    resolv_conf.write_text("nameserver 9.9.9.9\n", encoding="utf-8")

    progress_calls: list[float] = []
    gs_store: dict[str, Any] = {
        "rootMountPoint": str(target_root),
        "partitions": [{"mountPoint": "/", "fs": "Btrfs"}, {"mountPoint": "/boot/efi", "fs": "fat32"}],
    }
    fake_lib = types.SimpleNamespace(
        globalstorage=types.SimpleNamespace(
            value=lambda k: gs_store.get(k),
            insert=lambda k, v: gs_store.__setitem__(k, v),
        ),
        job=types.SimpleNamespace(
            configuration={
                "pacmanConf": str(pacman_conf),
                "mirrorlistPath": str(mirrorlist),
                "resolvConfPath": str(resolv_conf),
                "basePackages": ["base", "linux-zen", "base"],
            },
            setprogress=lambda v: progress_calls.append(v),
        ),
        utils=types.SimpleNamespace(debug=lambda msg: None),
    )
    monkeypatch.setattr(mod, "libcalamares", fake_lib)

    # Success case (stub unshare so test runs without root while verifying mount-isolation flags)
    unshare = tmp_path / "unshare"
    unshare.write_text(
        "#!/bin/sh\n"
        'if [ "$1" != "--mount" ] || [ "$2" != "--propagation" ] || [ "$3" != "slave" ]; then\n'
        '  echo "unexpected unshare args: $*" >&2\n'
        "  exit 99\n"
        "fi\n"
        "shift 3\n"
        'exec "$@"\n'
    )
    unshare.chmod(0o755)
    pacstrap = tmp_path / "pacstrap"
    pacstrap.write_text(
        "#!/bin/sh\n"
        'printf "%s\\n" "$@" > "$4/args"\n'
        'echo "Packages (3) base linux-zen dependency"\n'
        'echo " base downloading..."\n'
        "sleep 1.3\n"
        'echo "checking package integrity..."\n'
        'echo "installing base..."\n'
    )
    pacstrap.chmod(0o755)
    monkeypatch.setenv("PATH", f"{tmp_path}:{os.environ['PATH']}")
    assert mod.run() is None
    assert (target_root / "args").read_text().splitlines() == [
        "-K", "-C", str(pacman_conf), str(target_root), "base", "linux-zen"
    ]
    assert pytest.approx(0.10 + 0.55 / 3) in progress_calls
    assert progress_calls == sorted(progress_calls)
    assert (target_root / "etc" / "pacman.conf").is_file()
    assert (target_root / "etc" / "pacman.d" / "mirrorlist").is_file()
    assert (target_root / "etc" / "resolv.conf").read_text(encoding="utf-8") == resolv_conf.read_text(encoding="utf-8")
    assert gs_store["partitions"] == [{"mountPoint": "/", "fs": "btrfs"}, {"mountPoint": "/boot/efi", "fs": "fat32"}]
    assert progress_calls[-1] == 1.0

    # Non-zero pacstrap exit returns Calamares error tuple
    pacstrap.write_text("#!/bin/sh\necho 'error: failed retrieving file' >&2\nexit 1\n")
    err = mod.run()
    assert isinstance(err, tuple) and len(err) == 2
    assert "failed retrieving file" in err[1]

    # Missing rootMountPoint returns error tuple
    fake_lib.globalstorage = types.SimpleNamespace(value=lambda k: "")
    err_missing = mod.run()
    assert isinstance(err_missing, tuple) and len(err_missing) == 2
    assert "rootMountPoint" in err_missing[1]


def test_pacstrap_idle_timeout(tmp_path: Path) -> None:
    mod = _load_pacstrap_module()
    err = mod._run_pacstrap(["sleep", "5"], tmp_path, idle_seconds=0.1)
    assert err and "No pacstrap activity" in err

    # A quiet installation hook should not be interrupted.
    hook = ["sh", "-c", "echo ':: Running post-transaction hooks...'; sleep 0.4"]
    assert mod._run_pacstrap(hook, tmp_path, idle_seconds=0.1) is None


def test_pacstrap_partial_download_activity(tmp_path: Path) -> None:
    mod = _load_pacstrap_module()
    part = tmp_path / "var/cache/pacman/pkg/linux.pkg.tar.zst.part"
    part.parent.mkdir(parents=True)
    part.touch()
    assert mod._download_active(tmp_path, 600)
    os.utime(part, (1, 1))
    assert not mod._download_active(tmp_path, 600)


# ---------------------------------------------------------------------------
# 5. calamares-postinstall.sh syntax & dry temp-root behavioral tests
# ---------------------------------------------------------------------------


def test_postinstall_script_syntax_and_behavior(tmp_path: Path) -> None:
    assert POSTINSTALL_SCRIPT.is_file(), f"Missing {POSTINSTALL_SCRIPT}"
    script_text = POSTINSTALL_SCRIPT.read_text(encoding="utf-8")
    assert "arch-chroot" not in script_text, "Use plain chroot so Calamares mounts stay intact"
    assert "--from flathub /etc/flatpak/remotes.d/flathub.flatpakrepo" in script_text
    res = subprocess.run(["bash", "-n", str(POSTINSTALL_SCRIPT)], capture_output=True, text=True)
    assert res.returncode == 0, res.stderr

    # Prepare mock target root (ext4 + NVIDIA installed + created user home)
    target = tmp_path / "target"
    (target / "etc" / "default").mkdir(parents=True)
    (target / "etc" / "locale.gen").write_text("#en_US.UTF-8 UTF-8\n#tr_TR.UTF-8 UTF-8\n#de_DE.UTF-8 UTF-8\n", encoding="utf-8")
    (target / "etc" / "default" / "grub").write_text(
        'GRUB_DISTRIBUTOR="ExdexOS"\nGRUB_CMDLINE_LINUX_DEFAULT="quiet"\n',
        encoding="utf-8",
    )
    (target / "usr" / "lib").mkdir(parents=True)
    (target / "home" / "alice").mkdir(parents=True)
    (target / "var" / "lib" / "pacman" / "local" / "nvidia-open-dkms-590.48.01-1").mkdir(parents=True)

    env = os.environ.copy()
    env["EXDEX_INSTALLER_ASSETS_DIR"] = str(INSTALLER_ASSETS_DIR)
    env["EXDEX_POSTINSTALL_SKIP_CHROOT"] = "1"
    env["EXDEX_POSTINSTALL_FSTYPE"] = "ext4"

    run_res = subprocess.run([str(POSTINSTALL_SCRIPT), str(target)], env=env, capture_output=True, text=True)
    assert run_res.returncode == 0, run_res.stdout + run_res.stderr

    conf = Path("etc/environment.d/60-exdex-editor.conf")
    assert (target / conf).read_bytes() == (ISO_DIR / "airootfs" / conf).read_bytes()
    assert set((target / conf).read_text().splitlines()) == {"EDITOR=/usr/bin/giga", "VISUAL=/usr/bin/giga"}

    # Verify os-release, branding, mimeapps, fastfetch, kcm-about-distrorc, zram, sddm, kxkbrc, flathub
    os_rel = (target / "usr" / "lib" / "os-release").read_text(encoding="utf-8")
    assert 'NAME="ExdexOS"' in os_rel
    assert "LOGO=exdexos-logo" in os_rel
    assert 'ANSI_COLOR="38;2;59;130;246"' in os_rel
    assert (target / "etc" / "pacman.d" / "hooks" / "90-exdex-os-release.hook").is_file()
    assert (target / "usr" / "share" / "pixmaps" / "exdexos-logo.png").is_file()
    assert (target / "usr" / "share" / "exdexos" / "branding" / "fastfetch-logo.txt").is_file()
    assert (target / "etc" / "xdg" / "mimeapps.list").is_file()
    assert (target / "etc" / "xdg" / "fastfetch" / "config.jsonc").is_file()
    assert (target / "etc" / "xdg" / "kcm-about-distrorc").is_file()
    assert (target / "etc" / "systemd" / "zram-generator.conf").is_file()
    assert "Current=breeze" in (target / "etc" / "sddm.conf.d" / "10-exdex-theme.conf").read_text(encoding="utf-8")
    assert "LayoutList=us,tr" in (target / "etc" / "skel" / ".config" / "kxkbrc").read_text(encoding="utf-8")
    assert "LayoutList=us,tr" in (target / "home" / "alice" / ".config" / "kxkbrc").read_text(encoding="utf-8")
    assert (target / "etc" / "flatpak" / "remotes.d" / "flathub.flatpakrepo").is_file()

    # Bilingual EN/TR uncommented in locale.gen
    locale_lines = (target / "etc" / "locale.gen").read_text(encoding="utf-8").splitlines()
    assert "en_US.UTF-8 UTF-8" in locale_lines
    assert "tr_TR.UTF-8 UTF-8" in locale_lines

    # NVIDIA modeset added to GRUB_CMDLINE_LINUX_DEFAULT (and idempotent on re-run!)
    grub_text = (target / "etc" / "default" / "grub").read_text(encoding="utf-8")
    assert 'GRUB_CMDLINE_LINUX_DEFAULT="quiet nvidia_drm.modeset=1"' in grub_text
    run_res2 = subprocess.run([str(POSTINSTALL_SCRIPT), str(target)], env=env, capture_output=True, text=True)
    assert run_res2.returncode == 0, run_res2.stderr
    assert (target / "etc" / "default" / "grub").read_text(encoding="utf-8").count("nvidia_drm.modeset=1") == 1

    # Non-NVIDIA target must NOT get nvidia_drm.modeset=1
    target_no_nv = tmp_path / "target-no-nv"
    (target_no_nv / "etc" / "default").mkdir(parents=True)
    (target_no_nv / "etc" / "locale.gen").write_text("#en_US.UTF-8 UTF-8\n", encoding="utf-8")
    (target_no_nv / "etc" / "default" / "grub").write_text('GRUB_CMDLINE_LINUX_DEFAULT="quiet"\n', encoding="utf-8")
    (target_no_nv / "usr" / "lib").mkdir(parents=True)
    run_res3 = subprocess.run([str(POSTINSTALL_SCRIPT), str(target_no_nv)], env=env, capture_output=True, text=True)
    assert run_res3.returncode == 0, run_res3.stderr
    assert "nvidia_drm.modeset=1" not in (target_no_nv / "etc" / "default" / "grub").read_text(encoding="utf-8")

    # Btrfs target writes /etc/conf.d/snapper and tunes retention limits in /etc/snapper/configs/root
    target_btrfs = tmp_path / "target-btrfs"
    (target_btrfs / "etc" / "snapper" / "configs").mkdir(parents=True)
    (target_btrfs / "etc" / "snapper" / "configs" / "root").write_text(
        'ALLOW_GROUPS=""\nSYNC_ACL="no"\nTIMELINE_LIMIT_HOURLY="10"\n'
        'TIMELINE_LIMIT_DAILY="10"\nTIMELINE_LIMIT_WEEKLY="0"\n'
        'TIMELINE_LIMIT_MONTHLY="10"\nTIMELINE_LIMIT_YEARLY="10"\n'
        'NUMBER_LIMIT="50"\nNUMBER_LIMIT_IMPORTANT="10"\n',
        encoding="utf-8",
    )
    (target_btrfs / "etc" / "locale.gen").write_text("#en_US.UTF-8 UTF-8\n", encoding="utf-8")
    (target_btrfs / "usr" / "lib").mkdir(parents=True)
    env_btrfs = env.copy()
    env_btrfs["EXDEX_POSTINSTALL_FSTYPE"] = "btrfs"
    run_res4 = subprocess.run([str(POSTINSTALL_SCRIPT), str(target_btrfs)], env=env_btrfs, capture_output=True, text=True)
    assert run_res4.returncode == 0, run_res4.stderr
    assert 'SNAPPER_CONFIGS="root"' in (target_btrfs / "etc" / "conf.d" / "snapper").read_text(encoding="utf-8")
    snap_cfg = (target_btrfs / "etc" / "snapper" / "configs" / "root").read_text(encoding="utf-8")
    assert 'ALLOW_GROUPS="wheel"' in snap_cfg
    assert 'TIMELINE_LIMIT_HOURLY="5"' in snap_cfg
    assert 'TIMELINE_LIMIT_DAILY="7"' in snap_cfg
    assert 'NUMBER_LIMIT="10"' in snap_cfg


def test_gpu_detection_script_selects_default_driver(tmp_path: Path) -> None:
    assert GPU_DETECT_SCRIPT.is_file(), f"Missing {GPU_DETECT_SCRIPT}"
    res = subprocess.run(["bash", "-n", str(GPU_DETECT_SCRIPT)], capture_output=True, text=True)
    assert res.returncode == 0, res.stderr

    src_conf = (MODULES_DIR / "packagechooser-gpu.conf").read_text(encoding="utf-8")

    def _run_case(devices: list[tuple[str, str]]) -> str:
        pci_dir = tmp_path / f"pci-{len(devices)}-{devices[0][0] if devices else 'none'}-{devices[0][1] if devices else 'none'}"
        if pci_dir.exists():
            shutil.rmtree(pci_dir)
        pci_dir.mkdir(parents=True)
        for idx, (vendor, dev_class) in enumerate(devices):
            dev_dir = pci_dir / f"0000:01:0{idx}.0"
            dev_dir.mkdir()
            (dev_dir / "vendor").write_text(f"{vendor}\n", encoding="utf-8")
            (dev_dir / "class").write_text(f"{dev_class}\n", encoding="utf-8")

        conf_copy = tmp_path / "packagechooser-gpu.conf"
        conf_copy.write_text(src_conf, encoding="utf-8")
        env = {
            **os.environ,
            "EXDEX_PCI_SYSFS_DIR": str(pci_dir),
            "EXDEX_GPU_CHOOSER_CONF": str(conf_copy),
        }
        run_res = subprocess.run([str(GPU_DETECT_SCRIPT)], env=env, capture_output=True, text=True)
        assert run_res.returncode == 0, run_res.stdout + run_res.stderr
        return _load_yaml(conf_copy)["default"]

    # NVIDIA VGA controller -> nvidia-proprietary
    assert _run_case([("0x10de", "0x030000")]) == "nvidia-proprietary"
    # NVIDIA 3D controller (Optimus laptop) -> nvidia-proprietary
    assert _run_case([("0x8086", "0x030000"), ("0x10de", "0x030200")]) == "nvidia-proprietary"
    # AMD / Intel / NVIDIA HDMI audio-only -> open-source
    assert _run_case([("0x1002", "0x030000")]) == "open-source"
    assert _run_case([("0x8086", "0x030000")]) == "open-source"
    assert _run_case([("0x10de", "0x040300")]) == "open-source"


# ---------------------------------------------------------------------------
# 6. Live ISO integration & test-iso.sh virtual disk support
# ---------------------------------------------------------------------------


def test_live_iso_includes_calamares_and_desktop_launchers() -> None:
    pkgs = {
        raw.split("#", 1)[0].strip()
        for raw in (ISO_DIR / "packages.x86_64").read_text(encoding="utf-8").splitlines()
        if raw.split("#", 1)[0].strip()
    }
    assert "calamares" in pkgs
    assert "exdex-calamares-config" in pkgs

    for desktop in (
        ISO_DIR / "airootfs" / "etc" / "skel" / "Desktop" / "exdex-installer.desktop",
        ISO_DIR / "airootfs" / "home" / "exdex" / "Desktop" / "exdex-installer.desktop",
    ):
        assert desktop.is_file(), f"Missing {desktop}"
        assert desktop.read_bytes() == INSTALLER_DESKTOP.read_bytes()

    profiledef = (ISO_DIR / "profiledef.sh").read_text(encoding="utf-8")
    assert '["/home/exdex/Desktop/exdex-installer.desktop"]="1000:1000:755"' in profiledef
    assert '["/etc/skel/Desktop/exdex-installer.desktop"]="0:0:755"' in profiledef

    gpu_detect_link = (
        ISO_DIR
        / "airootfs"
        / "etc"
        / "systemd"
        / "system"
        / "multi-user.target.wants"
        / "exdex-calamares-gpu-detect.service"
    )
    assert gpu_detect_link.is_symlink(), f"Missing Live ISO symlink {gpu_detect_link}"
    assert str(gpu_detect_link.readlink()) == "/usr/lib/systemd/system/exdex-calamares-gpu-detect.service"


def test_test_iso_disk_and_disk_size_dry_run(tmp_path: Path) -> None:
    script = SCRIPTS_DIR / "test-iso.sh"
    dummy_iso = tmp_path / "exdexos-2026.12.24-x86_64.iso"
    dummy_iso.write_bytes(b"dummy")
    disk_path = tmp_path / "vm.qcow2"

    res = subprocess.run(
        [str(script), str(dummy_iso), "--disk", str(disk_path), "--disk-size", "20G", "--dry-run"],
        capture_output=True,
        text=True,
    )
    assert res.returncode == 0, res.stderr
    assert "virtio-blk-pci" in res.stdout
    assert str(disk_path) in res.stdout
    assert "format=qcow2" in res.stdout

    # Auto-created temp disk when only --disk-size is given
    res2 = subprocess.run(
        [str(script), str(dummy_iso), "--disk-size", "25G", "--dry-run"],
        capture_output=True,
        text=True,
    )
    assert res2.returncode == 0, res2.stderr
    assert "virtio-blk-pci" in res2.stdout
    assert "format=qcow2" in res2.stdout

    # Actual QCOW2 auto-creation via qemu-img when --disk does not exist (with stubbed qemu-system-x86_64)
    if shutil.which("qemu-img"):
        bin_dir = tmp_path / "bin"
        bin_dir.mkdir()
        fake_qemu = bin_dir / "qemu-system-x86_64"
        fake_qemu.write_text("#!/usr/bin/env bash\nprintf '%s\\n' \"$*\"\n", encoding="utf-8")
        fake_qemu.chmod(0o755)
        env = os.environ.copy()
        env["PATH"] = f"{bin_dir}:{env.get('PATH', '')}"
        created_disk = tmp_path / "auto-created.qcow2"
        res3 = subprocess.run(
            [str(script), str(dummy_iso), "--bios", "--disk", str(created_disk), "--disk-size", "10"],
            env=env,
            capture_output=True,
            text=True,
        )
        assert res3.returncode == 0, res3.stdout + res3.stderr
        assert created_disk.is_file(), "Expected test-iso.sh to auto-create missing QCOW2 disk"
        assert "virtio-blk-pci" in res3.stdout


def test_runner_mime_parity():
    from configparser import ConfigParser

    def section(path, key):
        parser = ConfigParser(interpolation=None)
        parser.read(path)
        return parser[key]

    entry = section(REPO_ROOT / "packages/exdex-runner/data/exdex-runner.desktop", "Desktop Entry")
    expected = {"application/x-msdownload", "application/x-ms-dos-executable",
                "application/vnd.microsoft.portable-executable", "application/x-msdos-program", "application/x-msi"}
    assert set(entry["MimeType"].strip(";").split(";")) == expected
    assert entry["Exec"] == "/usr/bin/exdex-run %f"
    root = ISO_DIR / "airootfs"
    for folder in (root / "etc/xdg", root / "etc/skel/.config", root / "home/exdex/.config", INSTALLER_ASSETS_DIR):
        defaults = section(folder / "mimeapps.list", "Default Applications")
        assert all(defaults[t] == "exdex-runner.desktop" for t in expected)
        assert defaults["x-scheme-handler/https"] == "brave-browser.desktop"


def _default_packages():
    live = set((ISO_DIR / "packages.x86_64").read_text().splitlines())
    base = set(_load_yaml(MODULES_DIR / "pacstrap.conf")["basePackages"])
    return live & base


def test_lavd_defaults():
    assert "exdex-scheduler" in _default_packages()
    link = ISO_DIR / "airootfs/etc/systemd/system/multi-user.target.wants/scx.service"
    assert link.readlink() == Path("/usr/lib/systemd/system/scx.service")
    assert {"name": "scx", "action": "enable", "mandatory": False} in _load_yaml(
        MODULES_DIR / "services-systemd.conf")["units"]
    conf = REPO_ROOT / "packages/exdex-scheduler/lavd.conf"
    assert "Environment=SCX_SCHEDULER_OVERRIDE=scx_lavd" in conf.read_text()


def test_zsh_accounts():
    assert "exdex-zsh" in _default_packages()
    assert _load_yaml(MODULES_DIR / "users.conf")["userShell"] == "/usr/bin/zsh"
    root = ISO_DIR / "airootfs"
    assert "root:/root:/bin/bash" in (root / "etc/passwd").read_text()
    assert (root / "home/exdex/.zshrc").read_bytes() == (REPO_ROOT / "packages/exdex-zsh/zshrc").read_bytes()
    assert '["/home/exdex/.zshrc"]="1000:1000:644"' in (ISO_DIR / "profiledef.sh").read_text()


def test_giga_default():
    assert "giga" in _default_packages()
    assert (REPO_ROOT / "packages/giga/PKGBUILD").is_file()
    zshrc = (REPO_ROOT / "packages/exdex-zsh/zshrc").read_text()
    for key in ("EDITOR", "VISUAL"):
        assert f"{key}=${{{key}:-/usr/bin/giga}}" in zshrc


def test_night_layout():
    theme = REPO_ROOT / "packages/exdex-plasma"
    assert "exdex-plasma" in _default_packages()
    plugin = json.loads((theme / "metadata.json").read_text())["KPlugin"]
    assert plugin["Id"] == "org.exdex.night.desktop" and plugin["Name[tr]"]
    assert "LookAndFeelPackage=org.exdex.night.desktop" in (theme / "kdeglobals").read_text()
    layout = (theme / "org.kde.plasma.desktop-layout.js").read_text()
    assert layout.count("new Panel") == 1 and 'location = "bottom"' in layout
    assert "panels().length" in layout and "org.kde.plasma.icontasks" in layout
    assert "steam.desktop" not in layout and "night.png" in layout
    assert (theme / "night.png").read_bytes().startswith(b"\x89PNG")
