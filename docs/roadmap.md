# ExdexOS Roadmap

This document tracks completed milestones, upcoming work, and planned security/hardening upgrades for **ExdexOS**.

---

## Completed Milestones

### Track A — `exdex-runner` v1.0.0
- Seamless Windows `.exe`/`.msi` double-click handler (`exdex-run`) and PySide6 Qt 6 App Manager (`exdex-manager`).
- Named Wine/Proton discovery, per-app isolated prefixes, `bwrap` sandboxing, gaming profiles (`gamemode`, `gamescope`, `mangohud`), search menu & Desktop shortcut sync, full English & Turkish localization, and Arch `PKGBUILD` (72 unit/smoke tests).

### Track B Milestone 1 — Bootable ExdexOS Live ISO (`archiso` v92)
- Pure-Arch `x86_64` + `[multilib]` Live ISO with `linux-zen`, Minimal KDE Plasma 6 (Wayland), SDDM auto-login (`exdex`), official Brave (`packages/brave-bin/`), open-source 64-bit/32-bit Mesa/Vulkan + Nouveau, EN/TR precompiled locales & keyboard switcher, `exdex-runner`, Wine/Proton stack, `zram-generator`, ExdexOS logo/banner branding, and system-wide `fastfetch` config.
- Turnkey `scripts/build-iso.sh` and `scripts/test-iso.sh` (QEMU/KVM UEFI + BIOS), verified live in QEMU/KVM.

### Track B Milestone 2 (Part 1) — `[exdexos]` GitHub Actions Pacman Repository & CI
- Automated PR & `main` test workflow (`.github/workflows/ci.yml`) running the full pytest suite in `archlinux:base-devel`.
- Automated package build & publish workflow (`.github/workflows/build-repo.yml`) compiling all `packages/*/PKGBUILD` entries in parallel Arch containers and publishing `exdexos.db` + `exdexos.files` + `.pkg.tar.zst` assets to the rolling `repo-x86_64` GitHub Release (`https://github.com/exdexos/ExdexOS/releases/download/repo-x86_64`).
- Configured `[exdexos]` in `iso/airootfs/etc/pacman.conf` (unsigned during v0.1, `SigLevel = Optional TrustAll`).

---

## Next Up

### Track B Milestone 2 (Part 2) — Online Calamares Installer + Btrfs/Snapper + NVIDIA
- Package `calamares` (Qt 6 / KF6) under `packages/calamares/` and ExdexOS installer configuration/branding under `packages/exdex-calamares-config/`.
- Configure **online installation** (`pacstrap` / `netinstall`) pulling directly from official Arch mirrors + `[exdexos]` (`repo-x86_64`).
- Configure **Btrfs subvolume layout** (`@`, `@home`, `@log`, `@cache`, `@.snapshots` with `compress=zstd,noatime`), **GRUB** bootloader, and automatic **bootable pre-update snapshots** (`snapper` + `snap-pac` + `grub-btrfs`).
- Add optional automatic **NVIDIA (`nvidia-open-dkms`)** driver installation for Turing/RTX 20xx+ GPUs during install.
- Verify end-to-end virtual disk installation & reboot into installed ExdexOS in QEMU/KVM.

---

## Security Roadmap — GPG-Signed `[exdexos]` Packages (Pre-Beta Gate)

During v0.1 rapid development, `[exdexos]` serves packages over HTTPS from GitHub Releases (`repo-x86_64`) without PGP signatures (`SigLevel = Optional TrustAll`). Before public beta / general release, ExdexOS will migrate to full cryptographic package and database signing:

1. **Generate Release Signing Keypair (Offline Master + CI Subkey):**
   - Generate an Ed25519 / RSA-4096 master key kept offline by the ExdexOS maintainers.
   - Create a dedicated signing subkey (2-year expiry) exported cleanly for CI automation.
2. **Store Signing Key in GitHub Actions Secrets:**
   - Add `EXDEXOS_GPG_PRIVATE_KEY` and `EXDEXOS_GPG_PASSPHRASE` as repository secrets (scoped to `main` / protected environment).
   - Update `.github/workflows/build-repo.yml` to import the subkey during `publish`, sign every `.pkg.tar.zst` (`gpg --detach-sign --use-agent`), run `repo-add --sign exdexos.db.tar.gz *.pkg.tar.zst`, and upload `.sig` files (`*.pkg.tar.zst.sig`, `exdexos.db.sig`, `exdexos.db.tar.gz.sig`, `exdexos.files.sig`, `exdexos.files.tar.gz.sig`) to `repo-x86_64`.
3. **Create `packages/exdexos-keyring/`:**
   - Ship the ExdexOS public key and trust files under `/usr/share/pacman/keyrings/exdexos.gpg`, `exdexos-trusted`, and `exdexos-revoked` with an `.install` scriptlet running `pacman-key --populate exdexos`.
   - Include `exdexos-keyring` in `iso/packages.x86_64` and Calamares's base package list.
4. **Enforce Strict Verification in `pacman.conf`:**
   - Upgrade `[exdexos]` in `iso/airootfs/etc/pacman.conf` and installed systems from:
     ```ini
     SigLevel = Optional TrustAll
     ```
     to:
     ```ini
     SigLevel = Required DatabaseRequired
     ```
5. **Key Rotation & Revocation Policy:**
   - Rotate the CI signing subkey before expiration, publish updated `exdexos-keyring` releases at least 60 days ahead of expiry, and publish revocation certificates via `exdexos-revoked` if a CI key is ever compromised.

---

## Future Milestones (Post-Milestone 2)

- **ExdexOS GUI Updater & Snapshot Manager (Python + PySide6):** Friendly graphical system updater integrated with `pacman` + `snap-pac` + `snapper` rollback preview.
- **`exdex-runner` Advanced Sandboxing:** Per-app network isolation toggle, granular filesystem read-only/read-write directory rules, and Wine/Proton runtime downloader UI.
- **Automated `brave-bin` Update Checks:** Scheduled GitHub Actions workflow opening automated PRs when Brave publishes a new stable `linux-amd64.zip` release with verified SHA-256.
- **Custom KDE Plasma ExdexOS Look & Feel:** Optional default wallpaper, curated dark/light accent palette (`#3B82F6`), and polished SDDM/Plymouth visuals without sacrificing minimal footprint.
