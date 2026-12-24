import QtQuick 2.15
import calamares.slideshow 1.0

Presentation {
    id: presentation

    function nextSlide() {
        presentation.goToNextSlide();
    }

    Timer {
        id: advanceTimer
        interval: 8000
        running: presentation.activatedInCalamares
        repeat: true
        onTriggered: nextSlide()
    }

    Slide {
        anchors.fill: parent
        Rectangle {
            anchors.fill: parent
            color: "#0F172A"
            Column {
                anchors.centerIn: parent
                spacing: 18
                width: parent.width * 0.82

                Image {
                    source: "exdexos-banner.png"
                    width: 420
                    fillMode: Image.PreserveAspectFit
                    anchors.horizontalCenter: parent.horizontalCenter
                    smooth: true
                }

                Text {
                    width: parent.width
                    horizontalAlignment: Text.AlignHCenter
                    wrapMode: Text.WordWrap
                    color: "#3B82F6"
                    font.pixelSize: 24
                    font.bold: true
                    text: qsTr("Pure Arch Linux + linux-zen Performance")
                }

                Text {
                    width: parent.width
                    horizontalAlignment: Text.AlignHCenter
                    wrapMode: Text.WordWrap
                    color: "#E2E8F0"
                    font.pixelSize: 15
                    text: qsTr("ExdexOS pairs a clean rolling Arch base and the responsive linux-zen kernel with Minimal KDE Plasma 6 on Wayland, Brave browser, and first-class English & Turkish localization.")
                }
            }
        }
    }

    Slide {
        anchors.fill: parent
        Rectangle {
            anchors.fill: parent
            color: "#0F172A"
            Column {
                anchors.centerIn: parent
                spacing: 18
                width: parent.width * 0.82

                Image {
                    source: "exdexos-logo.png"
                    width: 112
                    height: 112
                    fillMode: Image.PreserveAspectFit
                    anchors.horizontalCenter: parent.horizontalCenter
                    smooth: true
                }

                Text {
                    width: parent.width
                    horizontalAlignment: Text.AlignHCenter
                    wrapMode: Text.WordWrap
                    color: "#3B82F6"
                    font.pixelSize: 24
                    font.bold: true
                    text: qsTr("Seamless Windows .exe & .msi Integration")
                }

                Text {
                    width: parent.width
                    horizontalAlignment: Text.AlignHCenter
                    wrapMode: Text.WordWrap
                    color: "#E2E8F0"
                    font.pixelSize: 15
                    text: qsTr("Double-click any Windows .exe or .msi with exdex-runner to detect installers automatically, run isolated Wine or Proton prefixes, and manage apps in English or Turkish.")
                }
            }
        }
    }

    Slide {
        anchors.fill: parent
        Rectangle {
            anchors.fill: parent
            color: "#0F172A"
            Column {
                anchors.centerIn: parent
                spacing: 18
                width: parent.width * 0.82

                Image {
                    source: "exdexos-logo.png"
                    width: 112
                    height: 112
                    fillMode: Image.PreserveAspectFit
                    anchors.horizontalCenter: parent.horizontalCenter
                    smooth: true
                }

                Text {
                    width: parent.width
                    horizontalAlignment: Text.AlignHCenter
                    wrapMode: Text.WordWrap
                    color: "#3B82F6"
                    font.pixelSize: 24
                    font.bold: true
                    text: qsTr("Btrfs + Snapper Bootable Rollback")
                }

                Text {
                    width: parent.width
                    horizontalAlignment: Text.AlignHCenter
                    wrapMode: Text.WordWrap
                    color: "#E2E8F0"
                    font.pixelSize: 15
                    text: qsTr("Automatic pre-update Snapper snapshots appear directly inside the GRUB boot menu via grub-btrfs, keeping your rolling Arch system safe and recoverable.")
                }
            }
        }
    }
}
