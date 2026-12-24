# exdex-runner (v1.0.0)

ExdexOS's native PySide6 (Qt 6) Windows `.exe` / `.msi` launcher, installer detector, and Wine/Proton manager with full **English** and **Turkish** localization.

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
