# Maintainer: ExdexOS Team
pkgname=exdex-runner
pkgver=0.1.0
pkgrel=1
pkgdesc="ExdexOS seamless Windows .exe/.msi launcher, installer detector, and Wine/Proton manager"
arch=('any')
url="https://github.com/exdexos/ExdexOS"
license=('MIT')
depends=(
  'python'
  'pyside6'
  'python-pefile'
  'wine'
  'xdg-utils'
)
makedepends=(
  'python-build'
  'python-installer'
  'python-setuptools'
  'python-wheel'
)
optdepends=(
  'umu-launcher: Proton runtime support for Windows games'
  'bubblewrap: Filesystem sandboxing for Wine prefixes'
  'gamemode: Feral GameMode performance profile support'
  'gamescope: Micro-compositor upscaling and frame limiting'
  'mangohud: In-game performance overlay'
  'winetricks: Install additional Windows runtime DLLs/components'
  'dxvk-bin: DirectX 9/10/11 Vulkan translation for plain Wine prefixes'
  'vkd3d-proton-bin: DirectX 12 Vulkan translation for plain Wine prefixes'
)

build() {
  cd "${startdir}"
  rm -rf "${srcdir}/dist"
  python -m build --wheel --no-isolation --outdir "${srcdir}/dist"
}

package() {
  cd "${startdir}"
  python -m installer --destdir="${pkgdir}" "${srcdir}/dist"/*.whl
  install -Dm644 data/exdex-runner.desktop "${pkgdir}/usr/share/applications/exdex-runner.desktop"
  install -Dm644 data/exdex-manager.desktop "${pkgdir}/usr/share/applications/exdex-manager.desktop"
  install -Dm644 data/binfmt-exdex-runner.conf "${pkgdir}/usr/lib/binfmt.d/exdex-runner.conf"
}
