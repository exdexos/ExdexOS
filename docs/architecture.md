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
   - **Detected Installer:** Prompts (or runs automatically per user preference) to install into a dedicated, isolated Wine/Proton prefix.
   - **Portable / Standalone App:** Launches immediately in an isolated prefix, with an option to pin/register it into the system search menu.
   - **Ambiguous `.exe`:** Shows a lightweight choice dialog (*"Run Standalone"* vs. *"Install to System"*).
4. **Menu Integration:** Watches the prefix's Windows Start Menu / Desktop `.lnk` entries (or scans post-install) and generates clean `.desktop` files under `~/.local/share/applications/` with extracted icons, pointing back to the ExdexOS launcher with that app's prefix and profile.
5. **Customization:** Each app/game exposes a per-app settings panel for Wine/Proton runner version, DXVK/VKD3D-Proton, DLL overrides, Esync/Fsync/NTSync, environment variables, and performance presets.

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
- **Prefix Isolation & Sandboxing:** Double-click `.exe` support increases exposure to Windows malware. Each app gets an isolated prefix, restricted host filesystem exposure (limiting `Z:` drive access / using `bubblewrap` where practical), and clear user prompts before system integration.
- **32-bit Multilib Requirement:** Arch's `[multilib]` repository must be enabled by default for 32-bit Windows compatibility.
- **Anti-Cheat Reality:** Kernel-level Windows anti-cheat systems (e.g., Vanguard, EAC/BattlEye titles that block Linux) remain unsupported regardless of distro configuration.

---

## 6. Open Decisions (To Decide Next)
The following choices are intentionally left open for the next planning phase:
- [ ] **Desktop Environment:** e.g., KDE Plasma (minimal), XFCE, LXQt, or COSMIC.
- [ ] **System Installer:** e.g., Calamares (most common for friendly Arch derivatives).
- [ ] **Kernel Choice:** Standard `linux`, `linux-zen`, or `linux-cachyos`.
- [ ] **ExdexOS App / GUI Tech Stack:** e.g., Rust (GTK4/Libadwaita or Slint/Tauri), Python + GTK4/Qt, or C++/Qt.
- [ ] **Update Experience:** Graphical pacman/AUR helper + Btrfs snapshots (Snapper/Timeshift) for safe rollbacks.
- [ ] **Custom Package Repo Hosting:** GitHub Releases / Cloudflare R2 / self-hosted Arch repo.
