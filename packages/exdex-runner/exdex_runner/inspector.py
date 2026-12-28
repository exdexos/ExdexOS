"""PE/.msi installer inspector, metadata reader, and PE icon extractor."""

from __future__ import annotations

import re
import shutil
import struct
import subprocess
import tempfile
from pathlib import Path

import pefile

from exdex_runner.models import InspectionResult

_OLE2_MAGIC = b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"
_PNG_MAGIC = b"\x89PNG\r\n\x1a\n"
_HEAD_SCAN_BYTES = 4 * 1024 * 1024
_TAIL_SCAN_BYTES = 2 * 1024 * 1024

_INSTALLER_NAME_RE = re.compile(
    r"(^|[\s._-]|(?<=[a-z0-9]))(setup|install|installer|update|updater|redist|vcredist|directx)([\s._-]|$|\d)",
    re.IGNORECASE,
)

_SIGNATURE_RULES: tuple[tuple[str, tuple[bytes, ...], float], ...] = (
    ("Inno Setup", (b"Inno Setup Setup Data", b"Inno Setup Messages"), 0.96),
    ("NSIS", (b"NullsoftInst", b"Nullsoft.NSIS"), 0.96),
    ("WiX", (b"WixBundle", b".wixburn"), 0.95),
    ("InstallShield", (b"InstallShield", b"ISSetup"), 0.92),
    ("Squirrel", (b"Squirrel.Windows", b"SquirrelAwareVersion"), 0.90),
    ("SFX", (b";!@Install@!UTF-8!",), 0.88),
)

_SECTION_RULES: dict[str, tuple[str, float]] = {
    ".ndata": ("NSIS", 0.95),
    ".wixburn": ("WiX", 0.95),
}

_ADMIN_MARKERS = (
    b"requireAdministrator",
    b"highestAvailable",
)


def _clean_filename_to_name(path: Path) -> str:
    stem = path.stem.strip()
    cleaned = re.sub(r"[_]+", " ", stem)
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    return cleaned or path.name


def _read_scan_sample(path: Path) -> bytes:
    size = path.stat().st_size
    with path.open("rb") as handle:
        if size <= _HEAD_SCAN_BYTES + _TAIL_SCAN_BYTES:
            return handle.read()
        head = handle.read(_HEAD_SCAN_BYTES)
        handle.seek(max(0, size - _TAIL_SCAN_BYTES))
        tail = handle.read(_TAIL_SCAN_BYTES)
        return head + tail


def _extract_version_name(pe: pefile.PE) -> str | None:
    fileinfo_list = getattr(pe, "FileInfo", None) or []
    for entry_group in fileinfo_list:
        items = entry_group if isinstance(entry_group, list) else [entry_group]
        for fileinfo in items:
            if getattr(fileinfo, "Key", None) == b"StringFileInfo":
                for st in getattr(fileinfo, "StringTable", []):
                    entries = getattr(st, "entries", {})
                    for key in (b"ProductName", b"FileDescription"):
                        raw = entries.get(key)
                        if raw:
                            val = raw.decode("utf-8", errors="ignore").strip()
                            if val:
                                return val
    return None


def _extract_manifest_bytes(pe: pefile.PE) -> bytes:
    rsrc = getattr(pe, "DIRECTORY_ENTRY_RESOURCE", None)
    if not rsrc:
        return b""
    rt_manifest = pefile.RESOURCE_TYPE.get("RT_MANIFEST", 24)
    for res_type in rsrc.entries:
        if res_type.id == rt_manifest and hasattr(res_type, "directory"):
            for res_id in res_type.directory.entries:
                if hasattr(res_id, "directory"):
                    for res_lang in res_id.directory.entries:
                        data_rva = res_lang.data.struct.OffsetToData
                        size = res_lang.data.struct.Size
                        return pe.get_data(data_rva, size)
    return b""


def _extract_ico_bytes(pe: pefile.PE) -> bytes | None:
    rsrc = getattr(pe, "DIRECTORY_ENTRY_RESOURCE", None)
    if not rsrc:
        return None
    rt_group_icon = pefile.RESOURCE_TYPE.get("RT_GROUP_ICON", 14)
    rt_icon = pefile.RESOURCE_TYPE.get("RT_ICON", 3)

    icons_by_id: dict[int, bytes] = {}
    group_data: bytes | None = None

    for res_type in rsrc.entries:
        if res_type.id == rt_icon and hasattr(res_type, "directory"):
            for res_id in res_type.directory.entries:
                if res_id.id is not None and hasattr(res_id, "directory"):
                    for res_lang in res_id.directory.entries:
                        rva = res_lang.data.struct.OffsetToData
                        size = res_lang.data.struct.Size
                        icons_by_id[res_id.id] = pe.get_data(rva, size)
                        break
        elif res_type.id == rt_group_icon and group_data is None and hasattr(res_type, "directory"):
            for res_id in res_type.directory.entries:
                if hasattr(res_id, "directory"):
                    for res_lang in res_id.directory.entries:
                        rva = res_lang.data.struct.OffsetToData
                        size = res_lang.data.struct.Size
                        group_data = pe.get_data(rva, size)
                        break
                if group_data:
                    break

    if not group_data or len(group_data) < 6 or not icons_by_id:
        return None

    _reserved, res_type_val, count = struct.unpack_from("<HHH", group_data, 0)
    if res_type_val != 1 or count == 0:
        return None

    best_entry: tuple[int, int, int, int, int, int, bytes] | None = None
    best_score = (-1, -1, -1)

    for idx in range(count):
        offset = 6 + idx * 14
        if offset + 14 > len(group_data):
            break
        width, height, color_count, reserved, planes, bit_count, bytes_in_res, icon_id = (
            struct.unpack_from("<BBBBHHIH", group_data, offset)
        )
        raw = icons_by_id.get(icon_id)
        if not raw:
            continue
        eff_w = 256 if width == 0 else width
        eff_h = 256 if height == 0 else height
        score = (eff_w * eff_h, bit_count, len(raw))
        if score > best_score:
            best_score = score
            best_entry = (width, height, color_count, reserved, planes, bit_count, raw)

    if best_entry is None:
        return None

    width, height, color_count, reserved, planes, bit_count, raw = best_entry
    ico_header = struct.pack("<HHH", 0, 1, 1)
    ico_dir_entry = struct.pack(
        "<BBBBHHII",
        width,
        height,
        color_count,
        reserved,
        planes or 1,
        bit_count or 32,
        len(raw),
        6 + 16,
    )
    return ico_header + ico_dir_entry + raw


def inspect_binary(path: Path | str) -> InspectionResult:
    """Inspect a Windows .exe or .msi binary and classify whether it is an installer."""
    target = Path(path)
    app_name = _clean_filename_to_name(target)
    if not target.is_file():
        return InspectionResult(is_valid_windows_binary=False, app_name=app_name)

    try:
        file_size = target.stat().st_size
    except OSError:
        return InspectionResult(is_valid_windows_binary=False, app_name=app_name)

    if file_size < 8:
        return InspectionResult(is_valid_windows_binary=False, app_name=app_name)

    try:
        with target.open("rb") as handle:
            magic = handle.read(8)
    except OSError:
        return InspectionResult(is_valid_windows_binary=False, app_name=app_name)

    if target.suffix.lower() == ".msi" and magic == _OLE2_MAGIC:
        return InspectionResult(
            is_valid_windows_binary=True,
            file_type="msi",
            classification="installer",
            installer_framework="MSI",
            confidence=1.0,
            app_name=app_name,
            architecture="unknown",
            requires_admin=True,
            icon_bytes=None,
        )

    if not magic.startswith(b"MZ"):
        return InspectionResult(is_valid_windows_binary=False, app_name=app_name)

    pe: pefile.PE | None = None
    try:
        pe = pefile.PE(str(target), fast_load=False)
        if pe.is_dll():
            return InspectionResult(is_valid_windows_binary=False, app_name=app_name)
        machine = pe.FILE_HEADER.Machine
        if machine == 0x8664:
            arch = "x64"
        elif machine == 0x014C:
            arch = "x86"
        else:
            arch = "unknown"

        version_name = _extract_version_name(pe)
        if version_name:
            app_name = version_name

        manifest_bytes = _extract_manifest_bytes(pe)
        icon_bytes = _extract_ico_bytes(pe)
        section_names = {
            sec.Name.rstrip(b"\x00").decode("ascii", errors="ignore").lower()
            for sec in pe.sections
        }
    except (pefile.PEFormatError, OSError, ValueError):
        return InspectionResult(is_valid_windows_binary=False, app_name=app_name)
    finally:
        if pe is not None:
            pe.close()

    sample = _read_scan_sample(target)
    requires_admin = any(
        marker in manifest_bytes or marker in sample for marker in _ADMIN_MARKERS
    )

    framework: str | None = None
    confidence = 0.0

    for sec_name, (fw, conf) in _SECTION_RULES.items():
        if sec_name in section_names and conf > confidence:
            framework, confidence = fw, conf

    for fw, markers, conf in _SIGNATURE_RULES:
        if any(marker in sample for marker in markers) and conf > confidence:
            framework, confidence = fw, conf

    if framework is not None:
        classification = "installer"
    else:
        name_looks_installer = bool(_INSTALLER_NAME_RE.search(target.stem))
        if name_looks_installer and requires_admin:
            classification = "installer"
            confidence = 0.80
        elif name_looks_installer or requires_admin:
            classification = "ambiguous"
            confidence = 0.55
        else:
            classification = "application"
            confidence = 0.85

    detected_deps: list[dict] = []
    if classification in ("application", "ambiguous"):
        from exdex_runner.deps import scan_binary_dependencies

        detected_deps = [d.to_dict() for d in scan_binary_dependencies(target)]

    return InspectionResult(
        is_valid_windows_binary=True,
        file_type="pe_exe",
        classification=classification,
        installer_framework=framework,
        confidence=confidence,
        app_name=app_name,
        architecture=arch,
        requires_admin=requires_admin,
        icon_bytes=icon_bytes,
        detected_deps=detected_deps,
    )


def _extract_embedded_png_from_ico(icon_bytes: bytes) -> bytes | None:
    if icon_bytes.startswith(_PNG_MAGIC):
        return icon_bytes
    if len(icon_bytes) < 22:
        return None
    reserved, img_type, count = struct.unpack_from("<HHH", icon_bytes, 0)
    if reserved != 0 or img_type != 1 or count < 1:
        return None
    for idx in range(count):
        off = 6 + idx * 16
        if off + 16 > len(icon_bytes):
            break
        _w, _h, _cc, _r, _p, _bc, size, data_offset = struct.unpack_from(
            "<BBBBHHII", icon_bytes, off
        )
        chunk = icon_bytes[data_offset : data_offset + size]
        if chunk.startswith(_PNG_MAGIC):
            return chunk
    return None


def save_icon_png(icon_bytes: bytes, output_path: Path) -> Path | None:
    """Convert raw ``.ico`` or ``.png`` bytes and save as a PNG file."""
    if not icon_bytes:
        return None
    output_path.parent.mkdir(parents=True, exist_ok=True)

    embedded_png = _extract_embedded_png_from_ico(icon_bytes)
    if embedded_png is not None:
        output_path.write_bytes(embedded_png)
        return output_path

    try:
        from PySide6.QtGui import QImage

        image = QImage.fromData(icon_bytes)
        if not image.isNull() and image.save(str(output_path), "PNG"):
            return output_path
    except Exception:
        pass

    magick = shutil.which("magick") or shutil.which("convert")
    if magick:
        with tempfile.NamedTemporaryFile(suffix=".ico", delete=False) as tmp:
            tmp.write(icon_bytes)
            tmp_path = Path(tmp.name)
        try:
            proc = subprocess.run(
                [magick, f"{tmp_path}[0]", str(output_path)],
                check=False,
                capture_output=True,
            )
            if proc.returncode == 0 and output_path.exists():
                return output_path
        finally:
            tmp_path.unlink(missing_ok=True)

    return None
