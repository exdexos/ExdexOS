"""Pure-Python parser for Windows Shell Link (.lnk / MS-SHLLINK) files."""

from __future__ import annotations

import struct
from pathlib import Path

from exdex_runner.models import LnkInfo

_HEADER_SIZE = 0x4C
_LNK_CLSID = bytes.fromhex("0114020000000000c000000000000046")

_FLAG_HAS_IDLIST = 0x01
_FLAG_HAS_LINK_INFO = 0x02
_FLAG_HAS_NAME = 0x04
_FLAG_HAS_RELATIVE_PATH = 0x08
_FLAG_HAS_WORKING_DIR = 0x10
_FLAG_HAS_ARGUMENTS = 0x20
_FLAG_HAS_ICON_LOCATION = 0x40
_FLAG_IS_UNICODE = 0x80


def _read_cstr(data: bytes, offset: int) -> str:
    end = data.find(b"\x00", offset)
    if end == -1:
        end = len(data)
    return data[offset:end].decode("cp1252", errors="replace")


def _read_utf16_cstr(data: bytes, offset: int) -> str:
    pos = offset
    while pos + 1 < len(data):
        if data[pos] == 0 and data[pos + 1] == 0:
            break
        pos += 2
    return data[offset:pos].decode("utf-16le", errors="replace")


def _read_counted_string(data: bytes, offset: int, is_unicode: bool) -> tuple[str, int]:
    if offset + 2 > len(data):
        return "", offset
    count = struct.unpack_from("<H", data, offset)[0]
    offset += 2
    byte_len = count * 2 if is_unicode else count
    chunk = data[offset : offset + byte_len]
    offset += byte_len
    encoding = "utf-16le" if is_unicode else "cp1252"
    text = chunk.decode(encoding, errors="replace").replace("\x00", "")
    return text, offset


def parse_lnk(path: Path | str) -> LnkInfo | None:
    """Parse a Windows ``.lnk`` file into :class:`LnkInfo`, or return ``None`` if invalid."""
    lnk_path = Path(path)
    try:
        data = lnk_path.read_bytes()
    except OSError:
        return None

    if len(data) < _HEADER_SIZE:
        return None

    header_size = struct.unpack_from("<I", data, 0)[0]
    if header_size != _HEADER_SIZE or data[4:20] != _LNK_CLSID:
        return None

    flags = struct.unpack_from("<I", data, 20)[0]
    is_unicode = bool(flags & _FLAG_IS_UNICODE)
    pos = _HEADER_SIZE

    if flags & _FLAG_HAS_IDLIST:
        if pos + 2 > len(data):
            return None
        idlist_size = struct.unpack_from("<H", data, pos)[0]
        pos += 2 + idlist_size

    target_path: str | None = None

    if flags & _FLAG_HAS_LINK_INFO and pos + 28 <= len(data):
        li_start = pos
        (
            li_size,
            li_header_size,
            li_flags,
            _vol_off,
            local_base_off,
            _cnrl_off,
            common_suffix_off,
        ) = struct.unpack_from("<IIIIIII", data, li_start)

        if li_flags & 0x01:  # VolumeIDAndLocalBasePath
            local_path = ""
            common_suffix = ""
            if li_header_size >= 36 and li_start + 36 <= len(data):
                local_u_off, common_u_off = struct.unpack_from("<II", data, li_start + 28)
                if local_u_off:
                    local_path = _read_utf16_cstr(data, li_start + local_u_off)
                if common_u_off:
                    common_suffix = _read_utf16_cstr(data, li_start + common_u_off)
            if not local_path and local_base_off:
                local_path = _read_cstr(data, li_start + local_base_off)
            if not common_suffix and common_suffix_off:
                common_suffix = _read_cstr(data, li_start + common_suffix_off)
            combined = local_path + common_suffix
            if combined:
                target_path = combined

        pos = li_start + li_size

    relative_path = ""
    working_dir: str | None = None
    arguments = ""
    icon_location: str | None = None

    if flags & _FLAG_HAS_NAME:
        _, pos = _read_counted_string(data, pos, is_unicode)
    if flags & _FLAG_HAS_RELATIVE_PATH:
        relative_path, pos = _read_counted_string(data, pos, is_unicode)
    if flags & _FLAG_HAS_WORKING_DIR:
        working_dir, pos = _read_counted_string(data, pos, is_unicode)
    if flags & _FLAG_HAS_ARGUMENTS:
        arguments, pos = _read_counted_string(data, pos, is_unicode)
    if flags & _FLAG_HAS_ICON_LOCATION:
        icon_location, pos = _read_counted_string(data, pos, is_unicode)

    if not target_path and relative_path:
        target_path = relative_path

    return LnkInfo(
        lnk_path=str(lnk_path),
        name=lnk_path.stem,
        target_windows_path=target_path,
        arguments=arguments.strip(),
        working_dir=working_dir or None,
        icon_location=icon_location or None,
    )
