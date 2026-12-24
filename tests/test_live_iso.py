"""Automated verification tests for ExdexOS Track B Milestone 1 (Live ISO)."""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
ISO_DIR = REPO_ROOT / "iso"
BRAVE_DIR = REPO_ROOT / "packages" / "brave-bin"
SCRIPTS_DIR = REPO_ROOT / "scripts"


def test_gitignore_ignores_local_repo() -> None:
    gitignore = (REPO_ROOT / ".gitignore").read_text(encoding="utf-8")
    lines = {line.strip() for line in gitignore.splitlines()}
    assert "iso/local-repo/" in lines


def test_brave_pkgbuild_metadata_and_checksum() -> None:
    pkgbuild = BRAVE_DIR / "PKGBUILD"
    assert pkgbuild.is_file(), f"Missing {pkgbuild}"

    text = pkgbuild.read_text(encoding="utf-8")
    assert "pkgname=brave-bin" in text
    assert "pkgver=1.101.68" in text
    assert "16025d66821f88489aea93993f71c5d8136b779d2cce02b4dad3e63694fc9947" in text
    assert "provides=('brave' 'brave-browser')" in text
    assert "options=('!strip')" in text

    res = subprocess.run(["bash", "-n", str(pkgbuild)], capture_output=True, text=True)
    assert res.returncode == 0, res.stderr


def test_brave_wrapper_script_syntax_and_wayland_flags(tmp_path: Path) -> None:
    wrapper = BRAVE_DIR / "brave-bin.sh"
    assert wrapper.is_file(), f"Missing {wrapper}"

    res = subprocess.run(["bash", "-n", str(wrapper)], capture_output=True, text=True)
    assert res.returncode == 0, res.stderr

    text = wrapper.read_text(encoding="utf-8")
    assert "--ozone-platform-hint=auto" in text
    assert "brave-flags.conf" in text

    # Verify wrapper gracefully skips absent brave-flags.conf and parses present flags
    fake_bin = tmp_path / "fake-brave"
    fake_bin.write_text("#!/usr/bin/env bash\nprintf '%s\\n' \"$@\"\n", encoding="utf-8")
    fake_bin.chmod(0o755)

    test_wrapper = tmp_path / "test-wrapper.sh"
    test_wrapper.write_text(text.replace("/opt/brave-bin/brave", str(fake_bin)), encoding="utf-8")
    test_wrapper.chmod(0o755)

    # Without brave-flags.conf
    env = {"HOME": str(tmp_path), "XDG_CONFIG_HOME": str(tmp_path / "cfg"), "PATH": "/usr/bin:/bin"}
    out = subprocess.run([str(test_wrapper), "https://exdexos.org"], env=env, capture_output=True, text=True)
    assert out.returncode == 0, out.stderr
    assert out.stdout.splitlines() == ["--ozone-platform-hint=auto", "https://exdexos.org"]

    # With brave-flags.conf containing comments, blank lines, and extra flags
    cfg_dir = tmp_path / "cfg"
    cfg_dir.mkdir(parents=True)
    (cfg_dir / "brave-flags.conf").write_text(
        "# comment line\n\n--enable-features=TouchpadOverscrollHistoryNavigation\n--disable-gpu-vsync\n",
        encoding="utf-8",
    )
    out2 = subprocess.run([str(test_wrapper), "https://exdexos.org"], env=env, capture_output=True, text=True)
    assert out2.returncode == 0, out2.stderr
    assert out2.stdout.splitlines() == [
        "--ozone-platform-hint=auto",
        "--enable-features=TouchpadOverscrollHistoryNavigation",
        "--disable-gpu-vsync",
        "https://exdexos.org",
    ]


def test_brave_desktop_entry_valid_and_bilingual() -> None:
    desktop = BRAVE_DIR / "brave-browser.desktop"
    assert desktop.is_file(), f"Missing {desktop}"

    text = desktop.read_text(encoding="utf-8")
    assert "Exec=/usr/bin/brave %U" in text
    assert "Name[tr]=" in text
    assert "Comment[tr]=" in text
    for mime in ("x-scheme-handler/http", "x-scheme-handler/https", "text/html"):
        assert mime in text

    validator = shutil.which("desktop-file-validate")
    assert validator is not None, "desktop-file-validate must be available"
    res = subprocess.run([validator, str(desktop)], capture_output=True, text=True)
    assert res.returncode == 0, res.stdout + res.stderr


def _parse_package_list(path: Path) -> list[str]:
    pkgs: list[str] = []
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.split("#", 1)[0].strip()
        if line:
            pkgs.append(line)
    return pkgs


def test_profiledef_valid_archiso_v92() -> None:
    profiledef = ISO_DIR / "profiledef.sh"
    assert profiledef.is_file(), f"Missing {profiledef}"

    res = subprocess.run(["bash", "-n", str(profiledef)], capture_output=True, text=True)
    assert res.returncode == 0, res.stderr

    text = profiledef.read_text(encoding="utf-8")
    assert 'iso_name="exdexos"' in text
    assert 'install_dir="exdexos"' in text
    assert "'bios.syslinux'" in text
    assert "'uefi.grub'" in text
    assert 'airootfs_image_type="squashfs"' in text
    assert '["/etc/shadow"]="0:0:400"' in text
    assert '["/etc/sudoers.d/10-exdex-live"]="0:0:440"' in text
    # Guard against archiso recursive chmod bug on trailing-slash /home/exdex/
    assert '["/home/exdex/"]' not in text


def test_iso_pacman_conf_is_pure_arch() -> None:
    pacman_conf = ISO_DIR / "pacman.conf"
    assert pacman_conf.is_file(), f"Missing {pacman_conf}"

    text = pacman_conf.read_text(encoding="utf-8")
    lower = text.lower()
    assert "[core]" in text
    assert "[extra]" in text
    assert "[multilib]" in text
    assert "cachyos" not in lower
    assert "chaotic" not in lower
    assert "file://" not in lower


def test_packages_list_valid_and_no_bloat() -> None:
    pkg_file = ISO_DIR / "packages.x86_64"
    assert pkg_file.is_file(), f"Missing {pkg_file}"

    pkgs = _parse_package_list(pkg_file)
    assert len(pkgs) == len(set(pkgs)), f"Duplicate packages found in {pkg_file}"

    required = {
        "base",
        "linux-zen",
        "exdex-runner",
        "brave-bin",
        "plasma-desktop",
        "sddm",
        "wine",
        "umu-launcher",
        "bubblewrap",
        "gamemode",
        "gamescope",
        "mangohud",
        "zram-generator",
        "btrfs-progs",
        "snapper",
    }
    missing_req = required - set(pkgs)
    assert not missing_req, f"Missing required packages: {missing_req}"

    for pkg in pkgs:
        assert pkg != "plasma-meta", "Avoid bloated plasma-meta"
        assert not pkg.startswith("libreoffice"), f"Bloat package not allowed: {pkg}"
        assert not pkg.startswith("nvidia"), f"M1 must not bundle NVIDIA drivers: {pkg}"

    # Verify every non-local package exists strictly in official Arch repos (core/extra/multilib)
    local_pkgs = {"exdex-runner", "brave-bin"}
    arch_pkgs = [p for p in pkgs if p not in local_pkgs]
    res = subprocess.run(
        ["pacman", "-Slq", "core", "extra", "multilib"],
        capture_output=True,
        text=True,
        check=True,
    )
    available = set(res.stdout.splitlines())
    missing_arch = [p for p in arch_pkgs if p not in available]
    assert not missing_arch, f"Packages not found in official Arch repos: {missing_arch}"


def test_bootloaders_use_linux_zen_and_exdexos() -> None:
    grub_cfg = ISO_DIR / "grub" / "grub.cfg"
    loopback_cfg = ISO_DIR / "grub" / "loopback.cfg"
    syslinux_linux = ISO_DIR / "syslinux" / "archiso_sys-linux.cfg"

    for path in (grub_cfg, loopback_cfg, syslinux_linux):
        assert path.is_file(), f"Missing bootloader config {path}"
        text = path.read_text(encoding="utf-8")
        assert "ExdexOS" in text, f"Missing ExdexOS branding in {path}"
        assert "vmlinuz-linux-zen" in text, f"Missing vmlinuz-linux-zen in {path}"
        assert "initramfs-linux-zen.img" in text, f"Missing initramfs-linux-zen.img in {path}"
        assert "vmlinuz-linux " not in text and "vmlinuz-linux\n" not in text
        assert "initramfs-linux.img" not in text

    # Verify every INCLUDE / CONFIG target in syslinux/*.cfg exists
    syslinux_dir = ISO_DIR / "syslinux"
    assert (syslinux_dir / "syslinux.cfg").is_file()
    for cfg in syslinux_dir.glob("*.cfg"):
        for line in cfg.read_text(encoding="utf-8").splitlines():
            parts = line.strip().split()
            if len(parts) >= 2 and parts[0].upper() in {"INCLUDE", "CONFIG"}:
                target = syslinux_dir / parts[1]
                assert target.is_file(), f"{cfg.name} references missing syslinux file {parts[1]}"
