import struct
from pathlib import Path

from exdex_runner.inspector import inspect_binary, save_icon_png


def _build_minimal_pe(
    machine: int = 0x8664,
    section_name: bytes = b".text\x00\x00\x00",
    overlay: bytes = b"",
) -> bytes:
    """Construct a minimal valid PE executable parseable by pefile."""
    dos_header = bytearray(0x80)
    dos_header[0:2] = b"MZ"
    struct.pack_into("<I", dos_header, 0x3C, 0x80)  # e_lfanew

    pe_sig = b"PE\x00\x00"
    is_pe64 = machine == 0x8664
    opt_size = 240 if is_pe64 else 224
    # FileHeader: Machine, NumberOfSections=1, TimeDateStamp, PtrSym, NumSym, SizeOfOpt, Characteristics=0x0002
    file_header = struct.pack("<HHIIIHH", machine, 1, 0, 0, 0, opt_size, 0x0002)

    opt = bytearray(opt_size)
    if is_pe64:
        struct.pack_into("<H", opt, 0, 0x20B)  # PE32+
        struct.pack_into("<I", opt, 32, 0x1000)  # SectionAlignment
        struct.pack_into("<I", opt, 36, 0x200)  # FileAlignment
        struct.pack_into("<I", opt, 56, 0x2000)  # SizeOfImage
        struct.pack_into("<I", opt, 60, 0x200)  # SizeOfHeaders
        struct.pack_into("<H", opt, 68, 2)  # Subsystem: GUI
        struct.pack_into("<I", opt, 108, 16)  # NumberOfRvaAndSizes
    else:
        struct.pack_into("<H", opt, 0, 0x10B)  # PE32
        struct.pack_into("<I", opt, 32, 0x1000)
        struct.pack_into("<I", opt, 36, 0x200)
        struct.pack_into("<I", opt, 56, 0x2000)
        struct.pack_into("<I", opt, 60, 0x200)
        struct.pack_into("<H", opt, 68, 2)
        struct.pack_into("<I", opt, 92, 16)

    sec_name = section_name[:8].ljust(8, b"\x00")
    section_header = struct.pack(
        "<8sIIIIIIHHI",
        sec_name,
        0x200,  # VirtualSize
        0x1000,  # VirtualAddress
        0x200,  # SizeOfRawData
        0x200,  # PointerToRawData
        0,
        0,
        0,
        0,
        0x60000020,
    )

    headers = bytes(dos_header) + pe_sig + file_header + bytes(opt) + section_header
    headers_padded = headers.ljust(0x200, b"\x00")
    section_data = b"\x90" * 0x200
    return headers_padded + section_data + overlay


def test_detects_msi_installer(tmp_path: Path):
    msi = tmp_path / "MyApp.msi"
    msi.write_bytes(b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1" + b"\x00" * 128)
    result = inspect_binary(msi)
    assert result.is_valid_windows_binary is True
    assert result.file_type == "msi"
    assert result.classification == "installer"
    assert result.installer_framework == "MSI"
    assert result.confidence == 1.0
    assert result.app_name == "MyApp"


def test_detects_inno_nsis_and_wix_installers(tmp_path: Path):
    inno = tmp_path / "npp.exe"
    inno.write_bytes(_build_minimal_pe(overlay=b"xxx Inno Setup Setup Data (6.2.0) yyy"))
    res_inno = inspect_binary(inno)
    assert res_inno.classification == "installer"
    assert res_inno.installer_framework == "Inno Setup"
    assert res_inno.detected_deps == []

    nsis = tmp_path / "tool.exe"
    nsis.write_bytes(_build_minimal_pe(section_name=b".ndata", overlay=b"NullsoftInst"))
    res_nsis = inspect_binary(nsis)
    assert res_nsis.classification == "installer"
    assert res_nsis.installer_framework == "NSIS"

    wix = tmp_path / "bundle.exe"
    wix.write_bytes(_build_minimal_pe(section_name=b".wixburn", overlay=b"WixBundle"))
    res_wix = inspect_binary(wix)
    assert res_wix.classification == "installer"
    assert res_wix.installer_framework == "WiX"


def test_detects_plain_pe_application_and_admin_setup_heuristic(tmp_path: Path):
    app = tmp_path / "MyTool.exe"
    app.write_bytes(_build_minimal_pe(machine=0x8664))
    res_app = inspect_binary(app)
    assert res_app.is_valid_windows_binary is True
    assert res_app.file_type == "pe_exe"
    assert res_app.classification == "application"
    assert res_app.architecture == "x64"
    assert res_app.app_name == "MyTool"

    manifest = b'<requestedExecutionLevel level="requireAdministrator" uiAccess="false"/>'
    setup = tmp_path / "GameSetup.exe"
    setup.write_bytes(_build_minimal_pe(machine=0x014C, overlay=manifest))
    res_setup = inspect_binary(setup)
    assert res_setup.classification == "installer"
    assert res_setup.requires_admin is True
    assert res_setup.architecture == "x86"


def test_corrupt_or_empty_exe_does_not_crash(tmp_path: Path):
    empty = tmp_path / "empty.exe"
    empty.write_bytes(b"")
    res_empty = inspect_binary(empty)
    assert res_empty.is_valid_windows_binary is False
    assert res_empty.file_type == "unknown"

    fake = tmp_path / "broken_setup.exe"
    fake.write_text("<html>404 Not Found</html>", encoding="utf-8")
    res_fake = inspect_binary(fake)
    assert res_fake.is_valid_windows_binary is False
    assert res_fake.file_type == "unknown"


def test_save_icon_png_from_png_backed_ico(tmp_path: Path):
    # Minimal valid 1x1 RGBA PNG embedded inside a valid ICO container
    png_1x1 = (
        b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01"
        b"\x08\x06\x00\x00\x00\x1f\x15\xc4\x89\x00\x00\x00\nIDATx\x9cc`\x00\x00"
        b"\x00\x02\x00\x01\xe2!\xbc3\x00\x00\x00\x00IEND\xaeB`\x82"
    )
    ico_header = struct.pack("<HHH", 0, 1, 1)
    ico_entry = struct.pack("<BBBBHHII", 1, 1, 0, 0, 1, 32, len(png_1x1), 6 + 16)
    ico_bytes = ico_header + ico_entry + png_1x1

    out_png = tmp_path / "icons" / "test.png"
    saved = save_icon_png(ico_bytes, out_png)
    assert saved == out_png
    assert out_png.exists()
    assert out_png.read_bytes().startswith(b"\x89PNG\r\n\x1a\n")
