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
