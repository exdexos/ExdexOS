# ExdexOS Architecture Overview

## 1. Vision & Core Pillars
ExdexOS is built on **Arch Linux** with three main pillars:
1. **Lightweight & High Performance:** Minimal system overhead, modern kernel/graphics stacks, and tuned gaming defaults.
2. **Easy Daily Usage:** Friendly graphical setup, sensible out-of-the-box defaults, and safe update workflows—unlike raw Arch.
3. **First-Class `.exe` Integration:** Windows applications and installers behave like native desktop apps with per-app Wine/Proton customization.

---

## 2. System Layers

```text
+-------------------------------------------------------------------+
|  User Experience Layer                                            |
|  Lightweight DE + App Launcher + ExdexOS Control Center / GUI     |
+-------------------------------------------------------------------+
|  ExdexOS Compatibility & Gaming Layer                             |
|  - .exe / .msi MIME + binfmt_misc Handler                         |
|  - Installer Detector (PE headers / NSIS / Inno / MSI / Squirrel) |
|  - Isolated Prefix Manager (Wine / Proton / umu-launcher)         |
|  - Start Menu (.lnk) -> Linux Search Menu (.desktop) Sync         |
|  - Performance Profiles (GameMode, Gamescope, MangoHud, DXVK/VKD3D)|
+-------------------------------------------------------------------+
|  Daily-Driver Usability Layer                                     |
|  Graphical Installer, Driver Auto-Setup, Safe Update Helper       |
+-------------------------------------------------------------------+
|  Arch Linux Base (x86_64 + multilib)                              |
|  archiso + Tuned Kernel (e.g. linux-zen / CachyOS) + Mesa/NVIDIA  |
+-------------------------------------------------------------------+
```

---

## 3. Windows `.exe` Integration Pipeline

1. **Trigger:** User double-clicks an `.exe` or `.msi` file (handled via desktop MIME association and optional `binfmt_misc` kernel registration).
2. **Inspection:** The ExdexOS `.exe` handler inspects the binary:
   - File extension (`.msi` is always an installer).
   - PE metadata, manifest (`requestedExecutionLevel`), and known installer signatures (Inno Setup, NSIS, InstallShield, WiX, Squirrel/Electron).
3. **Action Path:**
   - **Detected Installer:** Prompts (or runs automatically per user preference) to install into a new isolated prefix—or into an existing app's prefix for patches, DLC, `vcredist`, or mod tools.
   - **Portable / Standalone App:** Unpinned *Run Standalone (Temp)* launches in an ephemeral temporary prefix (`~/.cache/exdex/tmp-prefixes/`) deleted on exit; choosing *Add to Search Menu* or *Install to System* copies it into a persistent prefix (`drive_c/ExdexApps/`) and registers it.
   - **Ambiguous `.exe`:** Shows the Smart Prompt offering both *"Install to System"* and *"Run Standalone (Temp)"*.
4. **Menu & Desktop Integration:** Snapshots/diffs Windows Start Menu and Desktop `.lnk` entries across both `users/<linux-user>` and `users/steamuser` (with `Program Files` `.exe` fallback), extracts icons in pure Python, generates XDG-escaped `.desktop` files under `~/.local/share/applications/` pointing to the resolved `exdex-run` binary, and mirrors Windows Desktop shortcuts onto the user's localized Linux Desktop (`XDG_DESKTOP_DIR`, e.g., `~/Desktop` or `~/Masaüstü`) as executable `.desktop` launchers.
5. **Customization:** Each app/game exposes named Wine/Proton runtime selection right in the double-click prompt and App Manager (auto-discovering system Wine versions, Lutris/Heroic/Bottles/ExdexOS/`/opt` Wine builds, and Steam/Flatpak/secondary-library/Heroic/Lutris/System Proton builds with display names from `compatibilitytool.vdf` or `wine --version`), plus a 5-tab settings panel for Wine/Proton runner version, Windows version, DXVK/VKD3D-Proton, DLL overrides, Esync/Fsync/NTSync, `gamemode`/`gamescope`/`mangohud`, custom environment variables, and sandbox folder exceptions.

---

## 4. Performance Profiles & Gaming Stack
- **Graphics Translation:** DXVK (DX9/10/11) and VKD3D-Proton (DX12) enabled cleanly per profile.
- **Runtime:** Wine / Wine-GE / Proton via `umu-launcher` so Proton fixes work outside Steam as well.
- **Performance Presets:**
  - *Balanced / Desktop:* Standard Wine/Proton runtime, low background resource usage.
  - *Gaming Performance:* Enables `gamemode`, optional `gamescope` (FSR/upscaling, frame cap), `mangohud` toggle, shader cache optimizations, and CPU scheduler tuning.
  - *Low-Spec / Lightweight:* Minimal compositor overhead, lower resource profile for older hardware.

---

## 5. Security & Constraints
- **Prefix Isolation & Sandboxing:**
  - Every app gets an isolated prefix under `~/.local/share/exdex/prefixes/<app-id>/`, with Wine's default `$HOME` folder symlinks (`Desktop`, `Documents`, `Downloads`, etc.) replaced by prefix-local directories.
  - Plain `wine` apps run inside `bubblewrap` (`bwrap`) with an isolated `HOME=<prefix>/sandbox_home`, read-only system dirs, socket-scoped runtime binds (`wayland-*`, `pipewire-*`, `pulse`, plus read-only `$XAUTHORITY` — never binding host D-Bus or `systemd/private`), and detached execution on background launches.
  - `umu-run` (Proton) apps run inside Valve's `pressure-vessel` with isolated `HOME=<prefix>/sandbox_home` while preserving host `XDG_DATA_HOME`/`XDG_CACHE_HOME` so `umu` shares its runtime/Proton cache across prefixes.
- **32-bit Multilib Requirement:** Arch's `[multilib]` repository must be enabled by default for 32-bit Windows compatibility.
- **Anti-Cheat Reality:** Kernel-level Windows anti-cheat systems (e.g., Vanguard, EAC/BattlEye titles that block Linux) remain unsupported regardless of distro configuration.

---

## 6. Localization Strategy (English & Turkish)
**English (`en`)** and **Turkish (`tr`)** are the primary first-class languages of ExdexOS:
- **System & ISO Defaults (Track B):** ExdexOS ISO and Calamares installer will ship with `en_US.UTF-8` and `tr_TR.UTF-8` locales pre-configured, Turkish Q/F and US keyboard layouts ready, and KDE Plasma language packs for both languages.
- **ExdexOS Native Apps (`exdex-runner` & future tools):**
  - Pure-Python `i18n.py` catalog architecture with 100% key/placeholder parity verified by automated tests.
  - Default `language: "auto"` detects Turkish or English automatically from `LC_ALL`/`LC_MESSAGES`/`LANGUAGE`/`LANG`, with instant live switching in **Global Preferences** (`~/.config/exdex/settings.json`).
  - All system and generated `.desktop` launchers include bilingual `Name[tr]` and `Comment[tr]` metadata and respect localized XDG user directories (e.g., `~/Masaüstü` via `user-dirs.dirs`).

---

## 7. Locked Architecture Decisions

All core architectural choices for ExdexOS v0.1 are now finalized:

| Area | Decision | Notes |
| --- | --- | --- |
| **Base Distribution** | Arch Linux (`x86_64` + `[multilib]`) via `archiso` | Minimal base, rolling packages, full 32-bit compatibility for Wine/Proton. |
| **Desktop Environment** | Minimal KDE Plasma | Start with clean default minimal KDE Plasma; layer custom ExdexOS configs and branding incrementally. |
| **Kernel** | `linux-zen` | Official Arch repository kernel tuned for desktop responsiveness and gaming latency. |
| **System Installer** | Calamares | Friendly graphical installer configured for Btrfs subvolumes and ExdexOS defaults. |
| **ExdexOS App & GUI Stack** | Python + PySide6 (Qt 6) | Native KDE Plasma integration, fast 2-person development, strong PE inspection ecosystem (`pefile`). |
| **Updates & Safety** | Btrfs + Snapper bootable pre-update snapshots + GUI updater | Automatic pre-update snapshots exposed in boot menu for fast rollback; KDE Discover (Flatpak) + lightweight pacman update helper. |
| **Custom Package Repo (`[exdexos]`)** | GitHub Actions + GitHub Releases / Pages | Automated `PKGBUILD` builds and `repo-add` publishing with zero server maintenance. |
| **Default Browser** | Brave (`packages/brave-bin/`) | Packaged from official Brave GitHub Linux `amd64` releases into `[exdexos-local]` / `[exdexos]` with `--ozone-platform-hint=auto` Wayland wrapper and bilingual EN/TR `.desktop` entry. |
| **Live ISO Boot & GPU (M1)** | Hybrid UEFI GRUB + BIOS Syslinux; Open-source Mesa/Vulkan + Nouveau | Pure Arch repos (`core`, `extra`, `multilib`) + local `[exdexos-local]` build repo; `nvidia-open-dkms` auto-setup deferred to Milestone 2 (Calamares). |
| **Primary Languages** | English (`en`) & Turkish (`tr`) | Auto-detected from system locale (`LANG`/`LC_ALL`), switchable live in ExdexOS GUI tools and persisted in `~/.config/exdex/settings.json`; `.desktop` entries ship bilingual metadata. |

---

## 8. Workstreams & Progress
ExdexOS is split into two independent tracks:
1. **Track A — `exdex-runner` (Python + PySide6 `.exe` Integration):** **v1.0.0 Ready** (72 passing tests; named Wine/Proton discovery & quick selection across all dialogs; full English & Turkish localization; production `PKGBUILD` + `exdex-runner.install` + `scripts/build-pkg.sh`; verified live with Notepad++ installer on Arch/CachyOS + GNOME/Wayland).
2. **Track B — `iso/` (`archiso` Minimal KDE + `linux-zen` Image):**
   - **Milestone 1 (Live ISO — Implemented & Verified Locally):** `archiso` v92 profile under `iso/`, `packages/brave-bin/` official binary PKGBUILD, `scripts/build-iso.sh` (non-root `makepkg` + `repo-add` + `sudo mkarchiso`), `scripts/test-iso.sh` (QEMU/KVM UEFI + BIOS), and 16 automated profile/script pytest checks (88/88 total tests passing). Ready to build the full `.iso` and boot-test in QEMU once host prerequisites (`archiso`, `grub`, Python build deps) are installed.
   - **Milestone 2 (Next):** Calamares packaging in `packages/`, Btrfs subvolumes, bootloader + Snapper bootable pre-update snapshots, `nvidia-open-dkms` hardware auto-setup, and `[exdexos]` GitHub Actions pacman repository publishing.
