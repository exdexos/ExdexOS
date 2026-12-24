import struct
from pathlib import Path

from exdex_runner.lnk_parser import parse_lnk

_LNK_CLSID = bytes.fromhex("0114020000000000c000000000000046")


def _build_lnk(
    local_base_path: str,
    *,
    working_dir: str = "",
    arguments: str = "",
    unicode_strings: bool = True,
) -> bytes:
    """Build a minimal valid MS-SHLLINK (.lnk) binary for testing."""
    flags = 0x02  # HasLinkInfo
    if working_dir:
        flags |= 0x10  # HasWorkingDir
    if arguments:
        flags |= 0x20  # HasArguments
    if unicode_strings:
        flags |= 0x80  # IsUnicode

    header = bytearray(76)
    struct.pack_into("<I", header, 0, 0x4C)
    header[4:20] = _LNK_CLSID
    struct.pack_into("<I", header, 20, flags)

    # LinkInfo with VolumeIDAndLocalBasePath (flag 0x01)
    vol_id = struct.pack("<IIII", 16, 3, 0, 16)
    local_bytes = local_base_path.encode("cp1252", errors="replace") + b"\x00"
    common_suffix = b"\x00"

    if unicode_strings:
        header_size = 36
        vol_offset = header_size
        local_offset = vol_offset + len(vol_id)
        common_offset = local_offset + len(local_bytes)
        local_unicode = local_base_path.encode("utf-16le") + b"\x00\x00"
        common_unicode = b"\x00\x00"
        local_u_offset = common_offset + len(common_suffix)
        common_u_offset = local_u_offset + len(local_unicode)
        link_info_size = common_u_offset + len(common_unicode)
        link_info = (
            struct.pack(
                "<IIIIIIIII",
                link_info_size,
                header_size,
                0x01,  # VolumeIDAndLocalBasePath
                vol_offset,
                local_offset,
                0,
                common_offset,
                local_u_offset,
                common_u_offset,
            )
            + vol_id
            + local_bytes
            + common_suffix
            + local_unicode
            + common_unicode
        )
    else:
        header_size = 28
        vol_offset = header_size
        local_offset = vol_offset + len(vol_id)
        common_offset = local_offset + len(local_bytes)
        link_info_size = common_offset + len(common_suffix)
        link_info = (
            struct.pack(
                "<IIIIIII",
                link_info_size,
                header_size,
                0x01,
                vol_offset,
                local_offset,
                0,
                common_offset,
            )
            + vol_id
            + local_bytes
            + common_suffix
        )

    string_data = bytearray()
    for text in (working_dir, arguments):
        if text:
            if unicode_strings:
                string_data += struct.pack("<H", len(text)) + text.encode("utf-16le")
            else:
                encoded = text.encode("cp1252")
                string_data += struct.pack("<H", len(encoded)) + encoded

    return bytes(header) + link_info + bytes(string_data)


def test_parse_lnk_with_spaces_unicode_and_args(tmp_path: Path):
    lnk = tmp_path / "My App.lnk"
    lnk.write_bytes(
        _build_lnk(
            r"C:\Program Files\My App\My App.exe",
            working_dir=r"C:\Program Files\My App",
            arguments='--lang "tr" --fast',
            unicode_strings=True,
        )
    )
    info = parse_lnk(lnk)
    assert info is not None
    assert info.name == "My App"
    assert info.target_windows_path == r"C:\Program Files\My App\My App.exe"
    assert info.working_dir == r"C:\Program Files\My App"
    assert info.arguments == '--lang "tr" --fast'


def test_parse_lnk_rejects_invalid_file(tmp_path: Path):
    bad = tmp_path / "not_a_lnk.lnk"
    bad.write_bytes(b"definitely not a windows shortcut")
    assert parse_lnk(bad) is None


def test_parse_lnk_strips_nul_bytes_from_wine_strings(tmp_path: Path):
    lnk = tmp_path / "Notepad++.lnk"
    lnk.write_bytes(
        _build_lnk(
            r"C:\Program Files\Notepad++\notepad++.exe",
            working_dir="C:\\Program Files\\Notepad++\x00",
            arguments="\x00",
            unicode_strings=True,
        )
    )
    info = parse_lnk(lnk)
    assert info is not None
    assert info.arguments == ""
    assert info.working_dir == r"C:\Program Files\Notepad++"
