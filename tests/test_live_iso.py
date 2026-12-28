"""Automated verification tests for ExdexOS Track B Milestone 1 (Live ISO)."""

from __future__ import annotations

import os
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

    # With brave-flags.conf containing comments, blank lines, quoted spaces, and NO trailing newline
    cfg_dir = tmp_path / "cfg"
    cfg_dir.mkdir(parents=True)
    (cfg_dir / "brave-flags.conf").write_text(
        "# comment line\n\n--user-data-dir=\"/tmp/my brave dir\"\n--disable-gpu-vsync",
        encoding="utf-8",
    )
    out2 = subprocess.run([str(test_wrapper), "https://exdexos.org"], env=env, capture_output=True, text=True)
    assert out2.returncode == 0, out2.stderr
    assert out2.stdout.splitlines() == [
        "--ozone-platform-hint=auto",
        "--user-data-dir=/tmp/my brave dir",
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
    assert '["/etc/sudoers.d"]="0:0:750"' in text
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
        "exdexos-keyring",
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
    local_pkgs = {p.parent.name for p in (REPO_ROOT / "packages").glob("*/PKGBUILD")}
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
        assert "cow_spacesize=" in text, f"Missing cow_spacesize= in {path}"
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


def test_airootfs_identity_and_no_os_release_collision() -> None:
    airootfs = ISO_DIR / "airootfs"
    assert (airootfs / "etc" / "hostname").read_text(encoding="utf-8").strip() == "exdexos"

    # Must not place /etc/os-release or /usr/lib/os-release directly (collides with filesystem pkg during pacstrap)
    assert not (airootfs / "etc" / "os-release").exists()
    assert not (airootfs / "usr" / "lib" / "os-release").exists()

    os_rel = (airootfs / "etc" / "exdex-os-release").read_text(encoding="utf-8")
    assert 'NAME="ExdexOS"' in os_rel
    assert "ID=exdexos" in os_rel
    assert "ID_LIKE=arch" in os_rel

    hook = (airootfs / "etc" / "pacman.d" / "hooks" / "90-exdex-os-release.hook").read_text(encoding="utf-8")
    assert "# remove from airootfs!" in hook
    assert "/etc/exdex-os-release" in hook
    assert "/usr/lib/os-release" in hook


def test_airootfs_live_user_auth_and_sddm() -> None:
    airootfs = ISO_DIR / "airootfs"

    passwd = (airootfs / "etc" / "passwd").read_text(encoding="utf-8")
    assert "exdex:x:1000:1000:" in passwd
    assert ":/home/exdex:/usr/bin/zsh" in passwd

    shadow = (airootfs / "etc" / "shadow").read_text(encoding="utf-8")
    exdex_shadow = [line for line in shadow.splitlines() if line.startswith("exdex:")]
    assert len(exdex_shadow) == 1
    pw_hash = exdex_shadow[0].split(":")[1]
    assert pw_hash.startswith(("$6$", "$y$")), f"Expected hashed password for exdex, got {pw_hash!r}"

    group = (airootfs / "etc" / "group").read_text(encoding="utf-8")
    assert "exdex:x:1000:" in group

    sysusers = (airootfs / "etc" / "sysusers.d" / "exdex-live.conf").read_text(encoding="utf-8")
    for grp in ("wheel", "audio", "video", "storage", "network", "power", "gamemode"):
        assert f"m exdex {grp}" in sysusers

    sudoers = (airootfs / "etc" / "sudoers.d" / "10-exdex-live").read_text(encoding="utf-8")
    assert "%wheel ALL=(ALL:ALL) NOPASSWD: ALL" in sudoers

    sddm = (airootfs / "etc" / "sddm.conf.d" / "10-exdex-autologin.conf").read_text(encoding="utf-8")
    assert "User=exdex" in sddm
    assert "Session=plasma" in sddm
    assert "[Theme]" in sddm
    assert "Current=breeze" in sddm


def test_airootfs_localization_and_hooks() -> None:
    airootfs = ISO_DIR / "airootfs"

    locale_gen_lines = {
        line.strip()
        for line in (airootfs / "etc" / "locale.gen").read_text(encoding="utf-8").splitlines()
    }
    assert "en_US.UTF-8 UTF-8" in locale_gen_lines
    assert "tr_TR.UTF-8 UTF-8" in locale_gen_lines

    locale_conf = (airootfs / "etc" / "locale.conf").read_text(encoding="utf-8")
    assert "LANG=en_US.UTF-8" in locale_conf

    for kxkb in (
        airootfs / "etc" / "skel" / ".config" / "kxkbrc",
        airootfs / "home" / "exdex" / ".config" / "kxkbrc",
    ):
        text = kxkb.read_text(encoding="utf-8")
        assert "Use=true" in text
        assert "LayoutList=us,tr" in text
        assert "DisplayNames=EN,TR" in text

    locale_hook = (airootfs / "etc" / "pacman.d" / "hooks" / "80-exdex-locale-gen.hook").read_text(encoding="utf-8")
    assert "# remove from airootfs!" in locale_hook
    assert "locale-gen" in locale_hook

    rm_hook = (
        airootfs / "etc" / "pacman.d" / "hooks" / "zzzz99-remove-custom-hooks-from-airootfs.hook"
    ).read_text(encoding="utf-8")
    assert "# remove from airootfs!" in rm_hook


def test_airootfs_mime_defaults_and_live_pacman() -> None:
    airootfs = ISO_DIR / "airootfs"

    live_pacman = (airootfs / "etc" / "pacman.conf").read_text(encoding="utf-8")
    lower = live_pacman.lower()
    assert "[core]" in live_pacman
    assert "[extra]" in live_pacman
    assert "[multilib]" in live_pacman
    assert "file://" not in lower
    assert "cachyos" not in lower
    assert "exdexos-local" not in lower

    expected_mimes = [
        "application/x-ms-dos-executable=exdex-runner.desktop",
        "application/vnd.microsoft.portable-executable=exdex-runner.desktop",
        "application/x-msdos-program=exdex-runner.desktop",
        "application/x-msi=exdex-runner.desktop",
        "x-scheme-handler/http=brave-browser.desktop",
        "x-scheme-handler/https=brave-browser.desktop",
        "text/html=brave-browser.desktop",
    ]
    for mimeapps in (
        airootfs / "etc" / "xdg" / "mimeapps.list",
        airootfs / "etc" / "skel" / ".config" / "mimeapps.list",
        airootfs / "home" / "exdex" / ".config" / "mimeapps.list",
    ):
        text = mimeapps.read_text(encoding="utf-8")
        for mapping in expected_mimes:
            assert mapping in text, f"Missing {mapping} in {mimeapps}"

    desktop_launcher = airootfs / "home" / "exdex" / "Desktop" / "exdex-manager.desktop"
    validator = shutil.which("desktop-file-validate")
    assert validator is not None
    res = subprocess.run([validator, str(desktop_launcher)], capture_output=True, text=True)
    assert res.returncode == 0, res.stdout + res.stderr


def test_airootfs_systemd_mkinitcpio_and_profiledef_permissions_exist() -> None:
    airootfs = ISO_DIR / "airootfs"

    mkinitcpio_archiso = (airootfs / "etc" / "mkinitcpio.conf.d" / "archiso.conf").read_text(encoding="utf-8")
    assert "archiso" in mkinitcpio_archiso
    # Critical: do not enable PXE hooks without mkinitcpio-nfs-utils/nbd in packages.x86_64
    for pxe_hook in ("archiso_pxe_common", "archiso_pxe_nbd", "archiso_pxe_http", "archiso_pxe_nfs"):
        assert pxe_hook not in mkinitcpio_archiso

    # Flathub must register offline from local flathub.flatpakrepo (no network-online hang)
    flathub_repo = airootfs / "etc" / "flatpak" / "remotes.d" / "flathub.flatpakrepo"
    assert flathub_repo.is_file(), f"Missing offline {flathub_repo}"
    assert "https://dl.flathub.org/repo/" in flathub_repo.read_text(encoding="utf-8")
    flathub_unit = (airootfs / "etc" / "systemd" / "system" / "exdex-flathub.service").read_text(encoding="utf-8")
    assert "/etc/flatpak/remotes.d/flathub.flatpakrepo" in flathub_unit
    assert "network-online.target" not in flathub_unit

    preset = (airootfs / "etc" / "mkinitcpio.d" / "linux-zen.preset").read_text(encoding="utf-8")
    assert "/boot/vmlinuz-linux-zen" in preset
    assert "/boot/initramfs-linux-zen.img" in preset
    # Must NOT set *_config= in preset, because mkinitcpio -c bypasses /etc/mkinitcpio.conf.d/archiso.conf
    for raw_line in preset.splitlines():
        stripped = raw_line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        assert "_config=" not in stripped, f"Preset must not override config (bypasses mkinitcpio.conf.d): {stripped}"

    zram = (airootfs / "etc" / "systemd" / "zram-generator.conf").read_text(encoding="utf-8")
    assert "[zram0]" in zram
    assert "zstd" in zram

    sys_dir = airootfs / "etc" / "systemd" / "system"
    expected_symlinks = {
        sys_dir / "display-manager.service": "/usr/lib/systemd/system/sddm.service",
        sys_dir / "multi-user.target.wants" / "NetworkManager.service": "/usr/lib/systemd/system/NetworkManager.service",
        sys_dir / "multi-user.target.wants" / "bluetooth.service": "/usr/lib/systemd/system/bluetooth.service",
        sys_dir / "multi-user.target.wants" / "pacman-init.service": "/etc/systemd/system/pacman-init.service",
        sys_dir / "multi-user.target.wants" / "power-profiles-daemon.service": "/usr/lib/systemd/system/power-profiles-daemon.service",
        sys_dir / "multi-user.target.wants" / "qemu-guest-agent.service": "/usr/lib/systemd/system/qemu-guest-agent.service",
        sys_dir / "multi-user.target.wants" / "exdex-flathub.service": "/etc/systemd/system/exdex-flathub.service",
        sys_dir / "sysinit.target.wants" / "systemd-timesyncd.service": "/usr/lib/systemd/system/systemd-timesyncd.service",
    }
    for link_path, target in expected_symlinks.items():
        assert link_path.is_symlink(), f"Expected symlink at {link_path}"
        assert str(link_path.readlink()) == target

    # Every file_permissions entry in profiledef.sh must exist in airootfs/
    profiledef_text = (ISO_DIR / "profiledef.sh").read_text(encoding="utf-8")
    import re

    perm_paths = re.findall(r'\["([^"]+)"\]="[^"]+"', profiledef_text)
    assert perm_paths, "Expected file_permissions entries in profiledef.sh"
    for p in perm_paths:
        rel = p.lstrip("/")
        if rel == "root":
            # /root is created by filesystem pkg or airootfs; verify if present or tracked
            assert (airootfs / rel).exists(), f"Missing {p} in airootfs"
        else:
            assert (airootfs / rel).exists(), f"Missing file_permissions path {p} in airootfs"


def test_build_iso_script_syntax_help_and_guards() -> None:
    script = SCRIPTS_DIR / "build-iso.sh"
    assert script.is_file(), f"Missing {script}"
    assert script.stat().st_mode & 0o111, f"{script} must be executable"

    res = subprocess.run(["bash", "-n", str(script)], capture_output=True, text=True)
    assert res.returncode == 0, res.stderr

    help_res = subprocess.run([str(script), "--help"], capture_output=True, text=True)
    assert help_res.returncode == 0, help_res.stderr
    for flag in ("--clean", "--skip-pkgs", "--only-pkgs"):
        assert flag in help_res.stdout

    text = script.read_text(encoding="utf-8")
    assert '"${EUID}" -eq 0' in text or "EUID -eq 0" in text
    assert "trap " in text
    assert "sudo pacman -S --needed archiso grub" in text


def test_build_iso_missing_archiso_preflight(tmp_path: Path) -> None:
    script = SCRIPTS_DIR / "build-iso.sh"
    pacman_before = (ISO_DIR / "pacman.conf").read_text(encoding="utf-8")

    # Provide a fake PATH containing bash/coreutils/makepkg/repo-add stubs but NOT mkarchiso
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    for tool in ("bash", "env", "mkdir", "rm", "cp", "mktemp", "id", "cat", "chmod", "chown", "sha256sum", "find", "sort", "head", "sed", "grep", "dirname", "basename", "realpath", "makepkg", "repo-add"):
        found = shutil.which(tool)
        if found:
            (bin_dir / tool).symlink_to(found)

    env = {"PATH": str(bin_dir), "HOME": str(tmp_path)}
    res = subprocess.run([str(script), "--skip-pkgs"], env=env, capture_output=True, text=True)
    assert res.returncode != 0
    combined = res.stdout + res.stderr
    assert "archiso" in combined.lower()
    assert (ISO_DIR / "pacman.conf").read_text(encoding="utf-8") == pacman_before


def test_test_iso_script_dry_run_uefi_and_bios(tmp_path: Path) -> None:
    script = SCRIPTS_DIR / "test-iso.sh"
    assert script.is_file(), f"Missing {script}"
    assert script.stat().st_mode & 0o111, f"{script} must be executable"

    res = subprocess.run(["bash", "-n", str(script)], capture_output=True, text=True)
    assert res.returncode == 0, res.stderr

    dummy_iso = tmp_path / "exdexos-2026.12.24-x86_64.iso"
    dummy_iso.write_bytes(b"dummy")

    uefi = subprocess.run([str(script), str(dummy_iso), "--dry-run"], capture_output=True, text=True)
    assert uefi.returncode == 0, uefi.stderr
    assert "qemu-system-x86_64" in uefi.stdout
    kvm_dev = Path("/dev/kvm")
    if kvm_dev.exists() and os.access(kvm_dev, os.R_OK | os.W_OK):
        assert "-enable-kvm" in uefi.stdout
    else:
        assert "-cpu max" in uefi.stdout
    assert "-m 4096" in uefi.stdout
    assert "-smp 4" in uefi.stdout
    assert "OVMF_CODE.4m.fd" in uefi.stdout
    assert "virtio" in uefi.stdout
    assert str(dummy_iso) in uefi.stdout

    bios = subprocess.run(
        [str(script), str(dummy_iso), "--bios", "--ram", "2048", "--cpus", "2", "--dry-run"],
        capture_output=True,
        text=True,
    )
    assert bios.returncode == 0, bios.stderr
    assert "-m 2048" in bios.stdout
    assert "-smp 2" in bios.stdout
    assert "OVMF_CODE" not in bios.stdout


def test_build_iso_rejects_skip_pkgs_with_pkg_and_incomplete_repo(tmp_path: Path) -> None:
    script = SCRIPTS_DIR / "build-iso.sh"

    # Combining --skip-pkgs with --pkg must fail clearly
    res = subprocess.run([str(script), "--skip-pkgs", "--pkg", "brave-bin"], capture_output=True, text=True)
    assert res.returncode != 0
    assert "--skip-pkgs" in (res.stdout + res.stderr)

    # With fake mkarchiso/grub-mkstandalone on PATH and an incomplete local repo (missing exdex-runner),
    # --skip-pkgs must fail BEFORE calling mkarchiso
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    for tool in (
        "bash", "env", "mkdir", "rm", "cp", "mktemp", "id", "cat", "chmod",
        "chown", "sha256sum", "find", "sort", "head", "sed", "grep", "dirname",
        "basename", "realpath", "tar", "gzip", "awk", "cut", "ls",
    ):
        found = shutil.which(tool)
        if found:
            (bin_dir / tool).symlink_to(found)
    for stub in ("mkarchiso", "grub-mkstandalone"):
        p = bin_dir / stub
        p.write_text("#!/usr/bin/env bash\necho SHOULD_NOT_RUN >&2\nexit 99\n", encoding="utf-8")
        p.chmod(0o755)

    # Create an isolated incomplete local repo DB containing only brave-bin (missing exdex-runner)
    fake_repo = tmp_path / "local-repo"
    fake_repo.mkdir()
    desc_dir = tmp_path / "db-stage" / "brave-bin-1.101.68-1"
    desc_dir.mkdir(parents=True)
    (desc_dir / "desc").write_text("%NAME%\nbrave-bin\n", encoding="utf-8")
    subprocess.run(
        ["tar", "-czf", str(fake_repo / "exdexos-local.db.tar.gz"), "-C", str(tmp_path / "db-stage"), "brave-bin-1.101.68-1"],
        check=True,
    )

    res2 = subprocess.run(
        [str(script), "--skip-pkgs"],
        env={"PATH": str(bin_dir), "HOME": str(tmp_path), "EXDEX_LOCAL_REPO_DIR": str(fake_repo)},
        capture_output=True,
        text=True,
    )
    assert res2.returncode != 0
    combined = res2.stdout + res2.stderr
    assert "SHOULD_NOT_RUN" not in combined
    assert "exdex-runner" in combined


def test_test_iso_spice_localhost_and_audio_fallback(tmp_path: Path) -> None:
    script = SCRIPTS_DIR / "test-iso.sh"
    dummy_iso = tmp_path / "exdexos-2026.12.24-x86_64.iso"
    dummy_iso.write_bytes(b"dummy")

    # --display spice must disable default GUI and bind SPICE strictly to 127.0.0.1
    spice = subprocess.run(
        [str(script), str(dummy_iso), "--display", "spice", "--dry-run"],
        env={"PATH": "/usr/bin:/bin", "HOME": str(tmp_path), "XDG_RUNTIME_DIR": str(tmp_path / "empty-run")},
        capture_output=True,
        text=True,
    )
    assert spice.returncode == 0, spice.stderr
    assert "-display none" in spice.stdout
    assert "addr=127.0.0.1" in spice.stdout
    # Without a PulseAudio socket or PULSE_SERVER, audio must fall back to none
    assert "-audiodev none,id=snd0" in spice.stdout


def test_branding_assets_and_fastfetch_config(tmp_path: Path) -> None:
    branding_dir = REPO_ROOT / "assets" / "branding"
    for name in (
        "ExdexOS-Logo.png",
        "ExdexOS-Logo.svg",
        "ExdexOS-Banner.png",
        "ExdexOS-Banner.svg",
        "fastfetch-logo.txt",
    ):
        assert (branding_dir / name).is_file(), f"Missing repo branding asset {branding_dir / name}"

    # README references banner
    readme = (REPO_ROOT / "README.md").read_text(encoding="utf-8")
    assert "assets/branding/ExdexOS-Banner.png" in readme

    # ISO package list includes fastfetch
    pkgs = _parse_package_list(ISO_DIR / "packages.x86_64")
    assert "fastfetch" in pkgs

    # ISO airootfs branding files and os-release LOGO/ANSI_COLOR
    airootfs = ISO_DIR / "airootfs"
    assert (airootfs / "usr" / "share" / "pixmaps" / "exdexos-logo.png").is_file()
    assert (airootfs / "usr" / "share" / "icons" / "hicolor" / "scalable" / "apps" / "exdexos-logo.svg").is_file()
    assert (airootfs / "usr" / "share" / "exdexos" / "branding" / "ExdexOS-Logo.png").is_file()
    assert (airootfs / "usr" / "share" / "exdexos" / "branding" / "ExdexOS-Banner.png").is_file()
    assert (airootfs / "usr" / "share" / "exdexos" / "branding" / "fastfetch-logo.txt").is_file()
    assert (ISO_DIR / "syslinux" / "splash.png").is_file()

    os_rel = (airootfs / "etc" / "exdex-os-release").read_text(encoding="utf-8")
    assert "LOGO=exdexos-logo" in os_rel
    assert 'ANSI_COLOR="38;2;59;130;246"' in os_rel

    about_distro = (airootfs / "etc" / "xdg" / "kcm-about-distrorc").read_text(encoding="utf-8")
    assert "LogoPath=/usr/share/pixmaps/exdexos-logo.png" in about_distro

    # Fastfetch config exists, references the installed logo, and executes cleanly via real fastfetch
    ff_cfg = airootfs / "etc" / "xdg" / "fastfetch" / "config.jsonc"
    assert ff_cfg.is_file(), f"Missing {ff_cfg}"
    ff_text = ff_cfg.read_text(encoding="utf-8")
    assert "/usr/share/exdexos/branding/fastfetch-logo.txt" in ff_text
    assert "38;2;59;130;246" in ff_text

    fastfetch_bin = shutil.which("fastfetch")
    if fastfetch_bin:
        local_logo = airootfs / "usr" / "share" / "exdexos" / "branding" / "fastfetch-logo.txt"
        test_cfg = tmp_path / "config.jsonc"
        test_cfg.write_text(
            ff_text.replace("/usr/share/exdexos/branding/fastfetch-logo.txt", str(local_logo)),
            encoding="utf-8",
        )
        res = subprocess.run([fastfetch_bin, "--config", str(test_cfg), "--pipe"], capture_output=True, text=True)
        assert res.returncode == 0, res.stderr
        assert "██████" in res.stdout
