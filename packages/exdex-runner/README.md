# exdex-runner (v1.0.0)

ExdexOS's native PySide6 (Qt 6) Windows `.exe` / `.msi` launcher, installer detector, and Wine/Proton manager with full **English** and **Turkish** localization.

## Key Features
- **Installer & App Detection:** Identifies MSI, Inno Setup, NSIS, WiX, InstallShield, Squirrel, and SFX installers, extracts PE icons, and syncs Start Menu / Desktop `.lnk` shortcuts into KDE/GNOME search menus.
- **Named Wine & Proton Runtimes:** Auto-discovers system Wine, Lutris, Heroic, Bottles, Steam/Flatpak, and secondary Steam library Proton builds with clean display names.
- **Automatic Dependency Detector & Installer:** Scans PE imports, CLR/.NET configs, manifests, sibling DLLs, bundled redistributables, and Wine launch logs; installs missing runtimes via `winetricks -q` or offline bundled installers (`--deps-scan`, `--install-deps`, and the `Dependencies...` GUI dialog).
- **Game-Focused Settings:** Hardened **NTSync** (Wine + Proton), **DXVK / VKD3D-Proton**, hybrid-laptop **Discrete GPU** offload (NVIDIA PRIME / AMD `MESA_VK_DEVICE_SELECT`), **HDR** (native Wayland & Gamescope `--hdr-enabled`), GameMode, Gamescope, and MangoHud.
- **Flatseal-Style Sandbox & Lockdown:** Ready-made profiles (`Off`, `Low`, `Standard`, `Maximum`, `Custom`), `Z:` drive removal (`C:\...` path launching), internet/LAN kill switch (`--unshare-net` / `unshare --net`), minimal `/dev` with full GPU passthrough, private `/tmp`, customized `pressure-vessel`, optional `pressure-vessel` bypass into ExdexOS `bwrap`, and per-folder Read-Only / Read-Write shares.

## Install on Arch Linux / ExdexOS via `PKGBUILD`

```bash
cd packages/exdex-runner
makepkg -sic
```

Or from the repository root:

```bash
./scripts/build-pkg.sh exdex-runner --install
```

After installation, optionally register user-level double-click defaults for your existing user profile:

```bash
exdex-run --register-mime
```

## Run Tests Locally

```bash
cd packages/exdex-runner
QT_QPA_PLATFORM=offscreen .venv/bin/pytest -v
```
