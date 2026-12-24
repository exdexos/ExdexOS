"""Tests for ExdexOS GitHub Actions CI, [exdexos] pacman repo publishing, and GPG signing roadmap."""

from __future__ import annotations

from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
WORKFLOWS_DIR = REPO_ROOT / ".github" / "workflows"
REPO_URL = "https://github.com/exdexos/ExdexOS/releases/download/repo-x86_64"


def test_ci_workflow_runs_pytest_in_arch_container() -> None:
    ci = WORKFLOWS_DIR / "ci.yml"
    assert ci.is_file(), f"Missing {ci}"

    text = ci.read_text(encoding="utf-8")
    assert "pull_request:" in text
    assert "archlinux:base-devel" in text
    assert "[multilib]" in text
    assert "QT_QPA_PLATFORM=offscreen" in text
    assert "pytest" in text
    assert "tests/test_live_iso.py" in text
    assert "tests/test_ci_repo.py" in text
    assert "packages/exdex-runner/tests" in text


def test_build_repo_workflow_publishes_pacman_repo_to_github_releases() -> None:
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
    # Must run repo-add and materialize real .db / .files copies (GitHub Releases does not support symlinks)
    assert "REPO_NAME: exdexos" in text
    assert "repo-add" in text
    assert "${REPO_NAME}.db.tar.gz" in text
    assert 'cp -f "${REPO_NAME}.db.tar.gz" "${REPO_NAME}.db"' in text
    assert 'cp -f "${REPO_NAME}.files.tar.gz" "${REPO_NAME}.files"' in text
    assert "repo-x86_64" in text


def test_live_pacman_conf_enables_exdexos_remote_repo() -> None:
    live_pacman = (REPO_ROOT / "iso" / "airootfs" / "etc" / "pacman.conf").read_text(encoding="utf-8")
    assert "[exdexos]" in live_pacman
    assert "SigLevel = Optional TrustAll" in live_pacman
    assert f"Server = {REPO_URL}" in live_pacman
    # Must still never leak local file:// build repo or host CachyOS repo
    assert "file://" not in live_pacman.lower()
    assert "exdexos-local" not in live_pacman.lower()
    assert "cachyos" not in live_pacman.lower()


def test_roadmap_documents_gpg_signed_packages_migration() -> None:
    readme = (REPO_ROOT / "README.md").read_text(encoding="utf-8")
    assert "GPG" in readme
    assert "exdexos-keyring" in readme
    assert "SigLevel = Required DatabaseRequired" in readme
    assert "repo-x86_64" in readme

    gitignore = (REPO_ROOT / ".gitignore").read_text(encoding="utf-8")
    ignored = {line.strip() for line in gitignore.splitlines()}
    assert "GEMINI.md" in ignored
    assert "docs/" in ignored
