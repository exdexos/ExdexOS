<p align="center">
  <img src="assets/branding/ExdexOS-Banner.png" alt="ExdexOS Banner" width="720" />
</p>

# ExdexOS

A lightweight, high-performance **Arch Linux–based** distribution built for easy daily usage, first-class **English & Turkish** support, and seamless Windows `.exe` integration.

## Primary Languages
ExdexOS officially ships with **English (`en`)** and **Turkish (`tr`)** as its primary languages. ExdexOS GUI tools auto-detect the system locale (`LANG` / `LC_ALL`), support instant live switching in **Global Preferences**, and ship bilingual `.desktop` metadata.

## Current Status
- **Track A (`packages/exdex-runner/`) — v1.0.0+ (100/100 tests passing; 140/140 total repo tests):**
  - Two-click `.exe`/`.msi` MIME handler (`exdex-run`) and PySide6 Qt 6 App Manager (`exdex-manager`).
  - Named Wine & Proton discovery (`wine --version`, `compatibilitytool.vdf`, Steam/Flatpak/secondary Steam libraries, Lutris, Heroic, Bottles, `/opt`) with quick selection in the double-click prompt, App Manager, Settings, and Global Preferences.
  - Full **English & Turkish** UI localization with live switching and bilingual `.desktop` entries.
  - PE/MSI installer detection (MSI, Inno Setup, NSIS, WiX, InstallShield, Squirrel, SFX), icon extraction, isolated per-app prefixes, dual-runner (`wine` + `umu-run`/Proton), ephemeral standalone runs, existing-prefix installs, KDE/GNOME search menu sync, Linux Desktop shortcut mirroring, and production-ready Arch `PKGBUILD` + `exdex-runner.install`.
  - **Automatic dependency detection & installation:** 3-layer static PE/CLR/manifest/`.runtimeconfig.json`/sibling DLL/bundled-redist scanner, Wine launch-log error diagnosis, unattended `winetricks -q` + offline bundled installer support, CLI (`--deps-scan`, `--install-deps`), and bilingual `DependenciesDialog`.
  - **Game-focused settings:** Hardened **NTSync** (`PROTON_USE_NTSYNC`/`PROTON_NO_NTSYNC`, `WINE_DISABLE_NTSYNC`, ISO `ntsync.conf` autoload), **VKD3D-Proton** (DX12), pure-Python hybrid-laptop **Discrete GPU** offload (NVIDIA PRIME / AMD `MESA_VK_DEVICE_SELECT`), and dual-path **HDR** support (native KDE Plasma 6 Wayland vs. Gamescope `--hdr-enabled`).
  - **Flatseal-style Sandbox & Lockdown:** 4 ready-made profiles (`Off`, `Low`, `Standard`, `Maximum`) + `Custom`, `Z:` drive removal (`C:\...` path launching & read-only `ExdexStage`), network kill switch (`--unshare-net` / `unshare --net`), minimal `/dev` with full GPU passthrough, private `/tmp`, namespace/capability isolation, customized `pressure-vessel` (`PRESSURE_VESSEL_SHARE_HOME=0`, `PRESSURE_VESSEL_SHARE_PID=0`, RO/RW shares), optional `pressure-vessel` bypass into ExdexOS `bwrap`, and per-folder RO/RW shares.
- **Track B (`iso/` — Minimal KDE Plasma + `linux-zen` `archiso`):**
  - **Milestone 1 (Live ISO) Verified & Booted (19/19 ISO profile & script tests; 91/91 total tests passing):** Pure-Arch `archiso` v92 profile (`bios.syslinux` + `uefi.grub`), `linux-zen`, Minimal KDE Plasma 6 (Wayland) with SDDM auto-login (`exdex`), official Brave package (`packages/brave-bin/`), ExdexOS branding (logo, banner, `kcm-about-distrorc`, Syslinux splash, and `fastfetch` config), open-source 64-bit/32-bit Mesa/Vulkan + Nouveau, EN/TR precompiled locales & US/Turkish Q keyboard switcher, preinstalled `exdex-runner` v1.0.0 + Wine/`umu-launcher`/gaming stack, `zram-generator`, `scripts/build-iso.sh`, and `scripts/test-iso.sh` (QEMU/KVM).
  - **Milestone 2 (Part 1 — `[exdexos]` CI & GPG-Signed Pacman Repo):** GitHub Actions PR test suite (`.github/workflows/ci.yml`) and automated GPG-signed `[exdexos]` pacman repository publisher (`.github/workflows/build-repo.yml` -> `repo-x86_64` GitHub Release) with `packages/exdexos-keyring/` and `SigLevel = Required DatabaseRequired` enforced in live and installed `/etc/pacman.conf`.
  - **Milestone 2 (Part 2 — Online Calamares Installer):** Calamares `v3.4.3` (`packages/calamares/`) + self-contained `exdex-calamares-config` (`packages/exdex-calamares-config/`) with custom `pacstrap` online installer module, Btrfs subvolumes (`@`, `@home`, `@log`, `@cache`, `@.snapshots`), GRUB + `grub-btrfs` + `snapper` + `snap-pac`, ExdexOS branding + bilingual EN/TR desktop launcher, optional `netinstall` software groups (Gaming & Proton Suite, NVIDIA Open Kernel Driver `nvidia-open-dkms` with automatic `nvidia_drm.modeset=1`, Multimedia, Developer Essentials), and QEMU virtual disk install testing (`scripts/test-iso.sh --disk`).

## Build & Boot-Test the ExdexOS Live ISO (Track B Milestone 1)
```bash
# 1. Install host build prerequisites (Arch Linux, one-time)
sudo pacman -S --needed archiso grub python-build python-installer python-pytest pyside6

# 2. Build local packages (exdex-runner + brave-bin) and generate the ISO
./scripts/build-iso.sh

# 3. Boot-test the generated ISO in QEMU/KVM (UEFI default; pass --bios for legacy BIOS)
./scripts/test-iso.sh

# 4. Boot-test and perform a full Calamares installation onto a 30 GiB QCOW2 virtual disk
./scripts/test-iso.sh --disk exdexos-test.qcow2 --disk-size 30G

# Run full repository automated tests (ISO profile + CI/repo + Calamares + exdex-runner)
QT_QPA_PLATFORM=offscreen packages/exdex-runner/.venv/bin/pytest tests/ packages/exdex-runner/tests -v
```

### Calamares installation progress

Calamares estimates progress from the number of packages pacman downloads and installs, including dependencies. The percentage can pause during a large download. Calamares logs `pacstrap` output as it runs.

During setup and downloads, ten minutes without output or a recently updated partial download triggers an error showing the last log lines. Check the live system's internet connection and the mirror named in the error before retrying. This timeout ends before pacman installs packages and runs post-install hooks.

To rebuild the ISO after changing the installer configuration or branding, run `./scripts/build-iso.sh --clean --pkg exdex-calamares-config` if the other packages are already in `iso/local-repo/`. Otherwise, run `./scripts/build-iso.sh --clean`.

## Install `exdex-runner` via `PKGBUILD` (Arch Linux / ExdexOS)
```bash
# Build and install directly via makepkg
cd packages/exdex-runner
makepkg -sic

# Or use the repo helper script
./scripts/build-pkg.sh exdex-runner --install

# Optional: apply user-level double-click MIME defaults for your current user
exdex-run --register-mime
```

## Quick Local Development (`exdex-runner`)
```bash
cd packages/exdex-runner
# Run full test suite (offscreen Qt)
QT_QPA_PLATFORM=offscreen .venv/bin/pytest -v

# Check version or launch the GUI App Manager
.venv/bin/exdex-run --version
.venv/bin/exdex-manager

# Inspect, scan dependencies, or run/install a Windows .exe/.msi
.venv/bin/exdex-run --inspect /path/to/setup.exe
.venv/bin/exdex-run --deps-scan /path/to/app.exe
.venv/bin/exdex-run --install-deps <app-id> --auto-safe
.venv/bin/exdex-run /path/to/setup.exe
```

## Package Signing & Verification (`[exdexos]`)
All packages and repository databases published to `[exdexos]` (`repo-x86_64`) are cryptographically signed with GPG and verified by `pacman` using `SigLevel = Required DatabaseRequired`:

- **Key Architecture:** Offline Ed25519 certification-only master key (`ExdexOS Release Signing`, no expiration) + dedicated 2-year expiring Ed25519 CI signing subkey stored in GitHub Actions Secrets (`EXDEXOS_GPG_PRIVATE_KEY` and `EXDEXOS_GPG_PASSPHRASE` with an independent passphrase).
- **Master Key Fingerprint:** `2668019FE639F35E2754FE79647BDFB2E366AC02`
- **Keyring Package:** `packages/exdexos-keyring/` installs `/usr/share/pacman/keyrings/exdexos.{gpg,-trusted,-revoked}` and populates `pacman-key --populate exdexos` automatically on the Live ISO and installed systems.
- **Repository Configuration (`/etc/pacman.conf`):**
  ```ini
  [exdexos]
  SigLevel = Required DatabaseRequired
  Server = https://github.com/exdexos/ExdexOS/releases/download/repo-x86_64
  ```
- **Key Rotation & Revocation:** Rotate the CI signing subkey before expiration, publish updated `exdexos-keyring` releases ahead of expiry, and publish revoked fingerprints in `exdexos-revoked` if a signing key is ever compromised.

## Desktop defaults

Fresh live and installed sessions use Exdex Night for Plasma, Zsh with an offline Powerlevel10k prompt, and Giga for terminal editing. The system selects scx_lavd where sched_ext is available. Dolphin sends Windows executables and MSI installers to Exdex Runner.

## Optional game launchers

Select **Game Launchers** in Calamares or install the setup tool with `sudo pacman -S exdex-games`. Open **Install Game Launchers** from the application menu while online, or run `exdex-games` as your regular user. This downloads Steam, Heroic, Faugus and Lutris from Flathub for your account. Run it again to retry interrupted downloads. Existing user and system installations are skipped.

Remove the setup tool with `sudo pacman -R exdex-games`. To remove launchers installed for your account, pass the desired IDs to `flatpak uninstall --user`. The four IDs are `com.valvesoftware.Steam`, `com.heroicgameslauncher.hgl`, `io.github.Faugus.faugus-launcher` and `net.lutris.Lutris`.

### İsteğe bağlı oyun başlatıcıları

Calamares'te **Oyun Başlatıcıları** seçeneğini işaretleyin veya `sudo pacman -S exdex-games` komutunu kullanın. İnternete bağlıyken **Oyun Başlatıcılarını Kur** uygulamasını açın. Yarım kalan indirmeleri tamamlamak için uygulamayı tekrar çalıştırın. `sudo pacman -R exdex-games` yalnızca kurulum aracını kaldırır. Hesabınıza kurulan uygulamaları kaldırmak için `flatpak uninstall --user` komutuna yukarıdaki uygulama kimliklerini ekleyin.
