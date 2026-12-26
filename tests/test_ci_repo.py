"""Tests for ExdexOS GitHub Actions CI, signed [exdexos] pacman repo publishing, and exdexos-keyring."""

from __future__ import annotations

import os
import shutil
import subprocess
import time
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
WORKFLOWS_DIR = REPO_ROOT / ".github" / "workflows"
KEYRING_PKG_DIR = REPO_ROOT / "packages" / "exdexos-keyring"
REPO_URL = "https://github.com/exdexos/ExdexOS/releases/download/repo-x86_64"
MASTER_FPR = "2668019FE639F35E2754FE79647BDFB2E366AC02"


def test_ci_workflow_runs_pytest_in_arch_container() -> None:
    ci = WORKFLOWS_DIR / "ci.yml"
    assert ci.is_file(), f"Missing {ci}"

    text = ci.read_text(encoding="utf-8")
    assert "pull_request:" in text
    assert "archlinux:base-devel" in text
    assert "[multilib]" in text
    assert "QT_QPA_PLATFORM=offscreen" in text
    assert "pytest" in text
    assert "tests/" in text
    assert "packages/exdex-runner/tests" in text


def test_build_repo_workflow_publishes_signed_pacman_repo_to_github_releases() -> None:
    wf = WORKFLOWS_DIR / "build-repo.yml"
    assert wf.is_file(), f"Missing {wf}"

    text = wf.read_text(encoding="utf-8")
    assert "workflow_dispatch:" in text
    assert "contents: write" in text
    assert "concurrency:" in text
    assert "archlinux:base-devel" in text
    # Must discover packages dynamically under packages/*/PKGBUILD
    assert "packages/*/PKGBUILD" in text or "packages/" in text
    # Must build packages as a non-root user via makepkg
    assert "useradd" in text
    assert "makepkg" in text
    # Must wire GPG signing secrets, preset passphrase, sign packages, and run repo-add --sign
    assert "EXDEXOS_GPG_PRIVATE_KEY" in text
    assert "EXDEXOS_GPG_PASSPHRASE" in text
    assert "gpg-preset-passphrase" in text
    assert "--no-armor --detach-sign" in text
    assert "REPO_NAME: exdexos" in text
    assert "repo-add --include-sigs --sign --key" in text
    assert "${REPO_NAME}.db.tar.gz" in text
    assert '== *.sig' in text
    # Must materialize real .db, .db.sig, .files, .files.sig copies (GitHub Releases does not support symlinks)
    assert 'cp -f "${REPO_NAME}.db.tar.gz" "${REPO_NAME}.db"' in text
    assert 'cp -f "${REPO_NAME}.db.tar.gz.sig" "${REPO_NAME}.db.sig"' in text
    assert 'cp -f "${REPO_NAME}.files.tar.gz" "${REPO_NAME}.files"' in text
    assert 'cp -f "${REPO_NAME}.files.tar.gz.sig" "${REPO_NAME}.files.sig"' in text
    # Must verify signatures and %PGPSIG% before publishing
    assert "gpg --batch --verify" in text
    assert "%PGPSIG%" in text
    assert "repo-x86_64" in text
    assert "SigLevel = Required DatabaseRequired" in text
    assert "TrustAll" not in text


def test_live_pacman_conf_enables_signed_exdexos_remote_repo() -> None:
    live_pacman = (REPO_ROOT / "iso" / "airootfs" / "etc" / "pacman.conf").read_text(encoding="utf-8")
    assert "[exdexos]" in live_pacman
    assert "SigLevel = Required DatabaseRequired" in live_pacman
    assert "TrustAll" not in live_pacman
    assert f"Server = {REPO_URL}" in live_pacman
    # Must still never leak local file:// build repo or host CachyOS repo
    assert "file://" not in live_pacman.lower()
    assert "exdexos-local" not in live_pacman.lower()
    assert "cachyos" not in live_pacman.lower()


def test_readme_documents_gpg_signed_packages_and_gitignore_rules() -> None:
    readme = (REPO_ROOT / "README.md").read_text(encoding="utf-8")
    assert "GPG" in readme
    assert "exdexos-keyring" in readme
    assert "SigLevel = Required DatabaseRequired" in readme
    assert "repo-x86_64" in readme
    assert MASTER_FPR in readme

    gitignore = (REPO_ROOT / ".gitignore").read_text(encoding="utf-8")
    ignored = {line.strip() for line in gitignore.splitlines()}
    assert "GEMINI.md" in ignored
    assert "docs/" in ignored


def test_exdexos_keyring_pkgbuild_and_install_build_cleanly(tmp_path: Path) -> None:
    pkgbuild = KEYRING_PKG_DIR / "PKGBUILD"
    install_script = KEYRING_PKG_DIR / "exdexos-keyring.install"
    assert pkgbuild.is_file(), f"Missing {pkgbuild}"
    assert install_script.is_file(), f"Missing {install_script}"

    for path in (pkgbuild, install_script):
        res = subprocess.run(["bash", "-n", str(path)], capture_output=True, text=True)
        assert res.returncode == 0, res.stderr

    pkgbuild_text = pkgbuild.read_text(encoding="utf-8")
    assert "pkgname=exdexos-keyring" in pkgbuild_text
    assert "arch=('any')" in pkgbuild_text
    assert "depends=('pacman')" in pkgbuild_text
    assert 'install="${pkgname}.install"' in pkgbuild_text

    install_text = install_script.read_text(encoding="utf-8")
    assert "post_install()" in install_text
    assert "post_upgrade()" in install_text
    assert "usr/bin/pacman-key --populate exdexos" in install_text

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
        cwd=KEYRING_PKG_DIR,
        env=srcinfo_env,
        capture_output=True,
        text=True,
    )
    assert srcinfo_res.returncode == 0, srcinfo_res.stderr
    assert "pkgname = exdexos-keyring" in srcinfo_res.stdout
    assert "\tdepends = pacman" in srcinfo_res.stdout

    # Isolated build mirroring .github/workflows/build-repo.yml
    isolated = tmp_path / "exdexos-keyring"
    shutil.copytree(KEYRING_PKG_DIR, isolated)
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
    built = list(out_dir.glob("exdexos-keyring-*.pkg.tar.*"))
    assert len(built) == 1, f"Expected 1 built package, found: {built}"

    tar_res = subprocess.run(["tar", "-tf", str(built[0])], capture_output=True, text=True, check=True)
    members = set(tar_res.stdout.splitlines())
    for expected in (
        ".INSTALL",
        "usr/share/pacman/keyrings/exdexos.gpg",
        "usr/share/pacman/keyrings/exdexos-trusted",
        "usr/share/pacman/keyrings/exdexos-revoked",
    ):
        assert expected in members, f"Built exdexos-keyring missing {expected}"


def test_exdexos_keyring_gpg_key_and_trust_files_are_valid() -> None:
    gpg_file = KEYRING_PKG_DIR / "exdexos.gpg"
    trusted_file = KEYRING_PKG_DIR / "exdexos-trusted"
    revoked_file = KEYRING_PKG_DIR / "exdexos-revoked"

    assert gpg_file.is_file()
    assert trusted_file.is_file()
    assert revoked_file.is_file()

    gpg_text = gpg_file.read_text(encoding="utf-8")
    assert "-----BEGIN PGP PUBLIC KEY BLOCK-----" in gpg_text
    assert "PRIVATE KEY" not in gpg_text

    trusted_text = trusted_file.read_text(encoding="utf-8")
    assert trusted_text == f"{MASTER_FPR}:4:\n"

    res = subprocess.run(
        ["gpg", "--show-keys", "--with-colons", str(gpg_file)],
        capture_output=True,
        text=True,
        check=True,
    )
    lines = res.stdout.splitlines()

    pub_lines = [line.split(":") for line in lines if line.startswith("pub:")]
    assert len(pub_lines) == 1
    pub_fields = pub_lines[0]
    assert pub_fields[3] == "22", f"Expected Ed25519 (algo 22), got {pub_fields[3]}"
    assert "c" in pub_fields[11], f"Expected cert capability on master key, got {pub_fields[11]}"

    fpr_lines = [line.split(":")[9] for line in lines if line.startswith("fpr:")]
    assert len(fpr_lines) >= 2
    assert fpr_lines[0] == MASTER_FPR

    uid_lines = [line.split(":")[9] for line in lines if line.startswith("uid:")]
    assert uid_lines == ["ExdexOS Release Signing"]

    sub_lines = [line.split(":") for line in lines if line.startswith("sub:")]
    signing_subs = [s for s in sub_lines if "s" in s[11]]
    assert len(signing_subs) == 1
    sub = signing_subs[0]
    assert sub[3] == "22", f"Expected Ed25519 signing subkey (algo 22), got {sub[3]}"
    assert sub[6], "Expected non-empty expiration timestamp on CI signing subkey"
    assert int(sub[6]) > int(time.time()), "CI signing subkey must not be expired"
