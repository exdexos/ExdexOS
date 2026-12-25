# Maintainer: ExdexOS Team
pkgname=exdex-runner
pkgver=1.0.0
pkgrel=1
pkgdesc="ExdexOS seamless Windows .exe/.msi launcher, installer detector, and Wine/Proton manager (EN/TR)"
arch=('any')
url="https://github.com/exdexos/ExdexOS"
license=('MIT')
depends=(
  'python'
  'pyside6'
  'python-pefile'
  'wine'
  'xdg-utils'
  'desktop-file-utils'
)
makedepends=(
  'python-build'
  'python-installer'
  'python-setuptools'
  'python-wheel'
)
checkdepends=(
  'python-pytest'
)
optdepends=(
  'umu-launcher: Proton runtime support for Windows games'
  'bubblewrap: Filesystem sandboxing for Wine prefixes'
  'gamemode: Feral GameMode performance profile support'
  'gamescope: Micro-compositor upscaling and frame limiting'
  'mangohud: In-game performance overlay'
  'winetricks: Install additional Windows runtime DLLs/components'
  'cabextract: Extract Microsoft cabinet archives for automatic dependency installation'
  'unzip: Extract zipped redistributables for winetricks'
  'dxvk-bin: DirectX 9/10/11 Vulkan translation for plain Wine prefixes'
  'vkd3d-proton-bin: DirectX 12 Vulkan translation for plain Wine prefixes'
)
install="${pkgname}.install"

prepare() {
  rm -rf "${srcdir}/${pkgname}-${pkgver}"
  mkdir -p "${srcdir}/${pkgname}-${pkgver}"
  cp -a \
    "${startdir}/pyproject.toml" \
    "${startdir}/README.md" \
    "${startdir}/LICENSE" \
    "${startdir}/exdex_runner" \
    "${startdir}/data" \
    "${startdir}/tests" \
    "${srcdir}/${pkgname}-${pkgver}/"
  find "${srcdir}/${pkgname}-${pkgver}" -name '__pycache__' -type d -exec rm -rf {} +
}

build() {
  cd "${srcdir}/${pkgname}-${pkgver}"
  rm -rf "${srcdir}/dist"
  python -m build --wheel --no-isolation --outdir "${srcdir}/dist"
}

check() {
  cd "${srcdir}/${pkgname}-${pkgver}"
  QT_QPA_PLATFORM=offscreen PYTHONPATH="${srcdir}/${pkgname}-${pkgver}" pytest -q
}

package() {
  cd "${srcdir}/${pkgname}-${pkgver}"
  python -m installer --destdir="${pkgdir}" "${srcdir}/dist"/*.whl
  install -Dm644 data/exdex-runner.desktop "${pkgdir}/usr/share/applications/exdex-runner.desktop"
  install -Dm644 data/exdex-manager.desktop "${pkgdir}/usr/share/applications/exdex-manager.desktop"
  install -Dm644 data/binfmt-exdex-runner.conf "${pkgdir}/usr/lib/binfmt.d/exdex-runner.conf"
  install -Dm644 LICENSE "${pkgdir}/usr/share/licenses/${pkgname}/LICENSE"
}
