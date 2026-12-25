"""Automatic Windows .exe dependency detector, Wine log analyzer, and installer."""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import xml.etree.ElementTree as ET
from collections.abc import Callable
from dataclasses import asdict, dataclass, replace
from pathlib import Path
from typing import Any

import pefile

from exdex_runner.integration import harden_prefix_user_dirs
from exdex_runner.models import AppEntry, SystemCapabilities
from exdex_runner.paths import ExdexPaths
from exdex_runner.runner import (
    _ensure_wine_prefix_initialized,
    _format_dll_overrides,
    _prepare_prefix_dirs,
    _resolve_wine_sibling_tool,
    _wait_for_wineserver,
)


@dataclass(frozen=True)
class DependencySpec:
    """Static definition of a known Windows runtime dependency."""

    id: str
    name: str
    winetricks_verb: str | None
    tier: str  # "safe" | "heavy" | "advisory"
    category: str  # "vcredist" | "directx" | "dotnet" | "media" | "fonts" | "audio" | "physics" | "graphics_toggle"
    provides_dlls: tuple[str, ...] = ()
    proton_builtin: bool = False
    win32_only: bool = False
    recommended_toggle: str | None = None  # "dxvk" | "vkd3d" | None
    notes_key: str | None = None


@dataclass
class DetectedDependency:
    """A single dependency detected for a Windows application or prefix."""

    spec_id: str
    name: str
    winetricks_verb: str | None
    tier: str
    category: str
    source: str  # "pe_import" | "pe_delay_import" | "pe_clr" | "pe_manifest" | "runtimeconfig" | "app_config" | "bundled_redist" | "wine_log"
    evidence: str
    status: str = "missing"  # "missing" | "installed" | "bundled_locally" | "handled_by_proton" | "advisory"
    bundled_installer_path: str | None = None
    recommended_toggle: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class DependencyInstallResult:
    """Outcome of installing or applying one detected dependency."""

    spec_id: str
    success: bool
    method: str  # "winetricks" | "bundled_installer" | "profile_toggle" | "skipped"
    returncode: int = 0
    log_path: str | None = None
    error: str | None = None


DEPENDENCY_CATALOG: dict[str, DependencySpec] = {
    "vcrun2022": DependencySpec(
        id="vcrun2022",
        name="Visual C++ 2015-2022",
        winetricks_verb="vcrun2022",
        tier="safe",
        category="vcredist",
        provides_dlls=(
            "vcruntime140.dll",
            "vcruntime140_1.dll",
            "msvcp140.dll",
            "msvcp140_1.dll",
            "concrt140.dll",
            "mfc140u.dll",
            "vcomp140.dll",
        ),
    ),
    "vcrun2013": DependencySpec(
        id="vcrun2013",
        name="Visual C++ 2013",
        winetricks_verb="vcrun2013",
        tier="safe",
        category="vcredist",
        provides_dlls=("msvcr120.dll", "msvcp120.dll", "mfc120u.dll", "vcomp120.dll"),
    ),
    "vcrun2012": DependencySpec(
        id="vcrun2012",
        name="Visual C++ 2012",
        winetricks_verb="vcrun2012",
        tier="safe",
        category="vcredist",
        provides_dlls=("msvcr110.dll", "msvcp110.dll", "mfc110u.dll", "vcomp110.dll"),
    ),
    "vcrun2010": DependencySpec(
        id="vcrun2010",
        name="Visual C++ 2010",
        winetricks_verb="vcrun2010",
        tier="safe",
        category="vcredist",
        provides_dlls=("msvcr100.dll", "msvcp100.dll", "mfc100u.dll", "vcomp100.dll"),
    ),
    "vcrun2008": DependencySpec(
        id="vcrun2008",
        name="Visual C++ 2008",
        winetricks_verb="vcrun2008",
        tier="safe",
        category="vcredist",
        provides_dlls=("msvcr90.dll", "msvcp90.dll"),
    ),
    "vcrun2005": DependencySpec(
        id="vcrun2005",
        name="Visual C++ 2005",
        winetricks_verb="vcrun2005",
        tier="safe",
        category="vcredist",
        provides_dlls=("msvcr80.dll", "msvcp80.dll"),
    ),
    "d3dx9": DependencySpec(
        id="d3dx9",
        name="DirectX 9 (D3DX9)",
        winetricks_verb="d3dx9",
        tier="safe",
        category="directx",
        provides_dlls=("d3dx9_43.dll",),
    ),
    "d3dx10": DependencySpec(
        id="d3dx10",
        name="DirectX 10 (D3DX10)",
        winetricks_verb="d3dx10",
        tier="safe",
        category="directx",
        provides_dlls=("d3dx10_43.dll",),
    ),
    "d3dx11_43": DependencySpec(
        id="d3dx11_43",
        name="DirectX 11 (D3DX11)",
        winetricks_verb="d3dx11_43",
        tier="safe",
        category="directx",
        provides_dlls=("d3dx11_43.dll",),
    ),
    "d3dcompiler_43": DependencySpec(
        id="d3dcompiler_43",
        name="DirectX Shader Compiler 43",
        winetricks_verb="d3dcompiler_43",
        tier="safe",
        category="directx",
        provides_dlls=("d3dcompiler_43.dll",),
    ),
    "d3dcompiler_47": DependencySpec(
        id="d3dcompiler_47",
        name="DirectX Shader Compiler 47",
        winetricks_verb="d3dcompiler_47",
        tier="safe",
        category="directx",
        provides_dlls=("d3dcompiler_47.dll",),
    ),
    "xact": DependencySpec(
        id="xact",
        name="DirectX Audio (XACT / XAudio)",
        winetricks_verb="xact",
        tier="safe",
        category="audio",
        provides_dlls=("xaudio2_7.dll", "x3daudio1_7.dll", "xapofx1_5.dll"),
    ),
    "openal": DependencySpec(
        id="openal",
        name="OpenAL Audio",
        winetricks_verb="openal",
        tier="safe",
        category="audio",
        provides_dlls=("openal32.dll",),
    ),
    "physx": DependencySpec(
        id="physx",
        name="NVIDIA PhysX",
        winetricks_verb="physx",
        tier="safe",
        category="physics",
        provides_dlls=("physxloader.dll",),
    ),
    "corefonts": DependencySpec(
        id="corefonts",
        name="Windows Core Fonts",
        winetricks_verb="corefonts",
        tier="safe",
        category="fonts",
    ),
    "gdiplus": DependencySpec(
        id="gdiplus",
        name="Windows GDI+",
        winetricks_verb="gdiplus",
        tier="safe",
        category="fonts",
        provides_dlls=("gdiplus.dll",),
    ),
    "mf": DependencySpec(
        id="mf",
        name="Windows Media Foundation",
        winetricks_verb="mf",
        tier="heavy",
        category="media",
        provides_dlls=("mfplat.dll", "mfreadwrite.dll", "mf.dll"),
        proton_builtin=True,
    ),
    "webview2": DependencySpec(
        id="webview2",
        name="Microsoft Edge WebView2",
        winetricks_verb="webview2",
        tier="heavy",
        category="media",
        provides_dlls=("webview2loader.dll",),
    ),
    "dotnet48": DependencySpec(
        id="dotnet48",
        name=".NET Framework 4.8",
        winetricks_verb="dotnet48",
        tier="advisory",
        category="dotnet",
        provides_dlls=("mscoree.dll",),
        notes_key="deps.note_dotnet_mono",
    ),
    "dotnet35": DependencySpec(
        id="dotnet35",
        name=".NET Framework 3.5",
        winetricks_verb="dotnet35",
        tier="advisory",
        category="dotnet",
        win32_only=True,
        notes_key="deps.note_dotnet_mono",
    ),
    "dotnetdesktop6": DependencySpec(
        id="dotnetdesktop6",
        name=".NET Desktop Runtime 6",
        winetricks_verb="dotnetdesktop6",
        tier="heavy",
        category="dotnet",
    ),
    "dotnetdesktop7": DependencySpec(
        id="dotnetdesktop7",
        name=".NET Desktop Runtime 7",
        winetricks_verb="dotnetdesktop7",
        tier="heavy",
        category="dotnet",
    ),
    "dotnetdesktop8": DependencySpec(
        id="dotnetdesktop8",
        name=".NET Desktop Runtime 8",
        winetricks_verb="dotnetdesktop8",
        tier="heavy",
        category="dotnet",
    ),
    "dotnetdesktop9": DependencySpec(
        id="dotnetdesktop9",
        name=".NET Desktop Runtime 9",
        winetricks_verb="dotnetdesktop9",
        tier="heavy",
        category="dotnet",
    ),
    "dxvk_hint": DependencySpec(
        id="dxvk_hint",
        name="DXVK (DirectX 9/10/11)",
        winetricks_verb=None,
        tier="advisory",
        category="graphics_toggle",
        provides_dlls=("d3d9.dll", "d3d10.dll", "d3d10core.dll", "d3d11.dll", "dxgi.dll"),
        proton_builtin=True,
        recommended_toggle="dxvk",
    ),
    "vkd3d_hint": DependencySpec(
        id="vkd3d_hint",
        name="VKD3D-Proton (DirectX 12)",
        winetricks_verb=None,
        tier="advisory",
        category="graphics_toggle",
        provides_dlls=("d3d12.dll",),
        proton_builtin=True,
        recommended_toggle="vkd3d",
    ),
}

_EXACT_DLL_MAP: dict[str, str] = {}
for _spec in DEPENDENCY_CATALOG.values():
    for _dll in _spec.provides_dlls:
        if _dll != "mscoree.dll":
            _EXACT_DLL_MAP[_dll.lower()] = _spec.id

_PREFIX_DLL_RULES: tuple[tuple[str, str], ...] = (
    ("d3dx9_", "d3dx9"),
    ("d3dx10_", "d3dx10"),
    ("d3dx11_", "d3dx11_43"),
    ("physx", "physx"),
)

_MANIFEST_SXS_RULES: dict[str, str] = {
    "microsoft.vc80.crt": "vcrun2005",
    "microsoft.vc90.crt": "vcrun2008",
}

_CLR_VERSION_RE = re.compile(rb"v(\d+\.\d+\.\d+)")
_LOG_IMPORT_DLL_RE = re.compile(
    r"(?:err:module:import_dll\s+Library|err:module:load_so_dll.*|LdrInitializeThunk.*)\s+([A-Za-z0-9._-]+\.dll)\b.*(?:not found|failed to load)",
    re.IGNORECASE,
)
_LOG_MONO_RE = re.compile(
    r"(?:Wine Mono is not installed|could not load Wine Mono|fixme:mscoree:.*not found)",
    re.IGNORECASE,
)
_LOG_MF_RE = re.compile(r"(?:err:mfplat:|mfplat\.dll.*not found|Media Foundation)", re.IGNORECASE)
_LOG_FONT_RE = re.compile(r"err:font:", re.IGNORECASE)
_LOG_GDIPLUS_RE = re.compile(r"gdiplus\.dll.*(?:not found|failed)", re.IGNORECASE)

_REDIST_PRIORITY_DIRS: tuple[str, ...] = ("_commonredist", "redist", "directx", "support", "vcredist")
_SKIP_REDIST_DIRS: set[str] = {".git", "__pycache__", "node_modules", "windows", "users"}


def match_dll_to_spec(dll_name: str) -> DependencySpec | None:
    """Return the :class:`DependencySpec` matching *dll_name*, or ``None``."""
    lower = dll_name.strip().lower()
    if not lower:
        return None
    if not lower.endswith(".dll"):
        lower = f"{lower}.dll"
    spec_id = _EXACT_DLL_MAP.get(lower)
    if spec_id:
        return DEPENDENCY_CATALOG[spec_id]
    for prefix, target_id in _PREFIX_DLL_RULES:
        if lower.startswith(prefix):
            return DEPENDENCY_CATALOG[target_id]
    return None


def _extract_manifest_assemblies(manifest_bytes: bytes) -> list[str]:
    if not manifest_bytes:
        return []
    found: list[str] = []
    try:
        root = ET.fromstring(manifest_bytes.decode("utf-8", errors="ignore"))
        for elem in root.iter():
            if elem.tag.lower().endswith("assemblyidentity"):
                name = elem.attrib.get("name", "").strip()
                if name:
                    found.append(name)
    except ET.ParseError:
        text = manifest_bytes.decode("utf-8", errors="ignore")
        for match in re.finditer(r'assemblyIdentity[^>]*\bname=["\']([^"\']+)["\']', text, re.IGNORECASE):
            found.append(match.group(1).strip())
    return found


def _extract_clr_version(pe: pefile.PE) -> str | None:
    com_dir = getattr(pe, "DIRECTORY_ENTRY_COM_DESCRIPTOR", None)
    if com_dir is None:
        return None
    try:
        meta_rva = com_dir.struct.MetaDataVirtualAddress
        meta_size = min(getattr(com_dir.struct, "MetaDataSize", 256) or 256, 256)
        if meta_rva:
            raw = pe.get_data(meta_rva, meta_size)
            if raw.startswith(b"BSJB"):
                match = _CLR_VERSION_RE.search(raw[:128])
                if match:
                    return "v" + match.group(1).decode("ascii", errors="ignore")
    except Exception:
        pass
    return "v4.0"


def _extract_manifest_from_pe(pe: pefile.PE) -> bytes:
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


def extract_pe_dependency_signals(pe_path: Path) -> tuple[set[str], str | None, list[str]]:
    """Extract imported/delay-imported DLLs, CLR version, and manifest SxS assemblies."""
    imports: set[str] = set()
    clr_version: str | None = None
    manifest_assemblies: list[str] = []

    if not pe_path.is_file():
        return imports, clr_version, manifest_assemblies

    pe: pefile.PE | None = None
    try:
        pe = pefile.PE(str(pe_path), fast_load=True)
        pe.parse_data_directories(
            directories=[
                pefile.DIRECTORY_ENTRY["IMAGE_DIRECTORY_ENTRY_IMPORT"],
                pefile.DIRECTORY_ENTRY["IMAGE_DIRECTORY_ENTRY_DELAY_IMPORT"],
                pefile.DIRECTORY_ENTRY["IMAGE_DIRECTORY_ENTRY_COM_DESCRIPTOR"],
                pefile.DIRECTORY_ENTRY["IMAGE_DIRECTORY_ENTRY_RESOURCE"],
            ]
        )
        for attr in ("DIRECTORY_ENTRY_IMPORT", "DIRECTORY_ENTRY_DELAY_IMPORT"):
            entries = getattr(pe, attr, None) or []
            for entry in entries:
                raw_dll = getattr(entry, "dll", None)
                if raw_dll:
                    dll_name = (
                        raw_dll.decode("utf-8", errors="ignore")
                        if isinstance(raw_dll, (bytes, bytearray))
                        else str(raw_dll)
                    ).strip().lower()
                    if dll_name:
                        imports.add(dll_name)

        clr_version = _extract_clr_version(pe)
        if clr_version is None and "mscoree.dll" in imports:
            clr_version = "v4.0"

        manifest_bytes = _extract_manifest_from_pe(pe)
        manifest_assemblies = _extract_manifest_assemblies(manifest_bytes)
    except (pefile.PEFormatError, OSError, ValueError):
        return imports, clr_version, manifest_assemblies
    finally:
        if pe is not None:
            pe.close()

    return imports, clr_version, manifest_assemblies


def _scan_dotnet_configs(exe_path: Path) -> list[tuple[str, str, str]]:
    """Return ``(spec_id, source, evidence)`` tuples from ``.runtimeconfig.json`` and ``.exe.config``."""
    results: list[tuple[str, str, str]] = []

    rc_candidates = [
        exe_path.with_suffix(".runtimeconfig.json"),
        exe_path.parent / f"{exe_path.name}.runtimeconfig.json",
    ]
    for rc_path in rc_candidates:
        if not rc_path.is_file():
            continue
        try:
            data = json.loads(rc_path.read_text(encoding="utf-8", errors="ignore"))
        except (OSError, json.JSONDecodeError):
            continue
        opts = data.get("runtimeOptions") if isinstance(data, dict) else None
        if not isinstance(opts, dict):
            continue
        frameworks: list[dict[str, Any]] = []
        if isinstance(opts.get("framework"), dict):
            frameworks.append(opts["framework"])
        if isinstance(opts.get("frameworks"), list):
            frameworks.extend(f for f in opts["frameworks"] if isinstance(f, dict))
        for fw in frameworks:
            fw_name = str(fw.get("name", ""))
            fw_ver = str(fw.get("version", ""))
            if fw_name not in ("Microsoft.WindowsDesktop.App", "Microsoft.NETCore.App"):
                continue
            major_match = re.match(r"^(\d+)", fw_ver.strip())
            if major_match:
                major = int(major_match.group(1))
                spec_id = f"dotnetdesktop{major}"
                if spec_id in DEPENDENCY_CATALOG:
                    results.append(
                        (spec_id, "runtimeconfig", f"{rc_path.name} ({fw_name} {fw_ver})")
                    )
        break

    config_path = exe_path.parent / f"{exe_path.name}.config"
    if config_path.is_file():
        try:
            root = ET.fromstring(config_path.read_text(encoding="utf-8", errors="ignore"))
            for elem in root.iter():
                if elem.tag.lower().endswith("supportedruntime"):
                    ver = elem.attrib.get("version", "")
                    sku = elem.attrib.get("sku", "")
                    combined = f"{ver} {sku}".lower()
                    if "v2.0" in combined or "v3.5" in combined:
                        results.append(("dotnet35", "app_config", f"{config_path.name} ({ver or sku})"))
                    elif "v4." in combined:
                        results.append(("dotnet48", "app_config", f"{config_path.name} ({sku or ver})"))
        except (OSError, ET.ParseError):
            pass

    return results


def _match_bundled_redist_file(file_path: Path, arch: str) -> str | None:
    name = file_path.name.lower()
    if name == "dxsetup.exe":
        return "d3dx9"
    if "vcredist" not in name and "vc_redist" not in name:
        return None
    if arch == "x64" and ("x86" in name and "x64" not in name):
        return None
    if arch == "x86" and ("x64" in name and "x86" not in name):
        return None

    parent_chain = " ".join(p.name.lower() for p in file_path.parents[:3])
    combined = f"{parent_chain} {name}"
    for year, spec_id in (
        ("2022", "vcrun2022"),
        ("2019", "vcrun2022"),
        ("2017", "vcrun2022"),
        ("2015", "vcrun2022"),
        ("2013", "vcrun2013"),
        ("2012", "vcrun2012"),
        ("2010", "vcrun2010"),
        ("2008", "vcrun2008"),
        ("2005", "vcrun2005"),
    ):
        if year in combined:
            return spec_id
    return "vcrun2022"


def discover_bundled_redists(app_dir: Path, arch: str = "x64") -> dict[str, Path]:
    """Shallowly discover app-bundled VC++/DirectX redistributable installers."""
    found: dict[str, Path] = {}
    if not app_dir.is_dir():
        return found

    queue: list[tuple[Path, int]] = [(app_dir, 0)]
    visited = 0
    while queue and visited < 120:
        current, depth = queue.pop(0)
        visited += 1
        try:
            children = sorted(current.iterdir(), key=lambda p: (0 if p.name.lower() in _REDIST_PRIORITY_DIRS else 1, p.name.lower()))
        except OSError:
            continue
        for child in children:
            if child.is_symlink():
                continue
            if child.is_dir():
                if depth < 3 and child.name.lower() not in _SKIP_REDIST_DIRS:
                    queue.append((child, depth + 1))
            elif child.is_file() and child.suffix.lower() == ".exe":
                spec_id = _match_bundled_redist_file(child, arch)
                if spec_id and spec_id not in found:
                    found[spec_id] = child
    return found


def scan_binary_dependencies(
    target_path: Path,
    scan_siblings: bool = True,
    max_sibling_pes: int = 64,
    arch: str = "x64",
) -> list[DetectedDependency]:
    """Statically detect Windows runtime dependencies for *target_path* and its directory."""
    target = Path(target_path)
    if not target.is_file():
        return []

    app_dir = target.parent
    local_dlls: set[str] = set()
    sibling_dll_paths: list[Path] = []
    if scan_siblings and app_dir.is_dir():
        scan_dirs = [app_dir]
        for sub_name in ("bin", "Plugins", "plugins"):
            sub = app_dir / sub_name
            if sub.is_dir() and not sub.is_symlink():
                scan_dirs.append(sub)
        for folder in scan_dirs:
            try:
                for item in sorted(folder.iterdir()):
                    if item.is_file() and item.suffix.lower() == ".dll":
                        local_dlls.add(item.name.lower())
                        if len(sibling_dll_paths) < max_sibling_pes:
                            sibling_dll_paths.append(item)
            except OSError:
                continue

    # Collect (spec_id -> (source, set[evidence], set[triggered_dlls]))
    hits: dict[str, tuple[str, list[str], set[str]]] = {}

    def _record(spec_id: str, source: str, evidence: str, dll_name: str | None = None) -> None:
        if spec_id not in DEPENDENCY_CATALOG:
            return
        if spec_id not in hits:
            hits[spec_id] = (source, [evidence], set())
        else:
            prev_source, ev_list, dll_set = hits[spec_id]
            if evidence not in ev_list:
                ev_list.append(evidence)
            hits[spec_id] = (prev_source, ev_list, dll_set)
        if dll_name:
            hits[spec_id][2].add(dll_name.lower())

    pe_targets = [target, *sibling_dll_paths]
    for pe_file in pe_targets:
        imports, clr_ver, assemblies = extract_pe_dependency_signals(pe_file)
        for dll in sorted(imports):
            spec = match_dll_to_spec(dll)
            if spec is not None:
                ev = dll if pe_file == target else f"{dll} ({pe_file.name})"
                _record(spec.id, "pe_import", ev, dll_name=dll)
        if pe_file == target and clr_ver:
            if clr_ver.startswith("v2.") or clr_ver.startswith("v3."):
                _record("dotnet35", "pe_clr", f"CLR {clr_ver}")
            else:
                _record("dotnet48", "pe_clr", f"CLR {clr_ver}")
        for asm in assemblies:
            spec_id = _MANIFEST_SXS_RULES.get(asm.lower())
            if spec_id:
                _record(spec_id, "pe_manifest", asm)

    for spec_id, source, evidence in _scan_dotnet_configs(target):
        _record(spec_id, source, evidence)

    bundled_redists = discover_bundled_redists(app_dir, arch=arch) if scan_siblings else {}
    for spec_id, redist_path in bundled_redists.items():
        if spec_id not in hits:
            _record(spec_id, "bundled_redist", redist_path.name)

    detected: list[DetectedDependency] = []
    for spec_id, (source, ev_list, triggered_dlls) in hits.items():
        spec = DEPENDENCY_CATALOG[spec_id]
        if triggered_dlls and triggered_dlls.issubset(local_dlls):
            status = "bundled_locally"
        elif spec.tier == "advisory":
            status = "advisory"
        else:
            status = "missing"
        bundled_path = bundled_redists.get(spec_id)
        detected.append(
            DetectedDependency(
                spec_id=spec.id,
                name=spec.name,
                winetricks_verb=spec.winetricks_verb,
                tier=spec.tier,
                category=spec.category,
                source=source,
                evidence=", ".join(ev_list[:4]),
                status=status,
                bundled_installer_path=str(bundled_path) if bundled_path else None,
                recommended_toggle=spec.recommended_toggle,
            )
        )

    tier_order = {"safe": 0, "heavy": 1, "advisory": 2}
    detected.sort(key=lambda d: (tier_order.get(d.tier, 9), d.name.lower()))
    return detected


def analyze_wine_log(log_text: str) -> list[DetectedDependency]:
    """Parse Wine/Proton stderr/stdout logs for missing DLLs, Mono, Media Foundation, or font errors."""
    if not log_text:
        return []

    found: dict[str, DetectedDependency] = {}

    def _add(spec_id: str, evidence: str, escalate_heavy: bool = False) -> None:
        spec = DEPENDENCY_CATALOG.get(spec_id)
        if spec is None:
            return
        tier = "heavy" if escalate_heavy else spec.tier
        if spec_id not in found:
            found[spec_id] = DetectedDependency(
                spec_id=spec.id,
                name=spec.name,
                winetricks_verb=spec.winetricks_verb,
                tier=tier,
                category=spec.category,
                source="wine_log",
                evidence=evidence,
                status="missing",
                recommended_toggle=spec.recommended_toggle,
            )

    for match in _LOG_IMPORT_DLL_RE.finditer(log_text):
        dll = match.group(1).strip()
        spec = match_dll_to_spec(dll)
        if spec is not None:
            _add(spec.id, f"wine log: {dll} not found")

    if _LOG_MONO_RE.search(log_text):
        _add("dotnet48", "wine log: Wine Mono missing or failed", escalate_heavy=True)

    if _LOG_MF_RE.search(log_text):
        _add("mf", "wine log: Media Foundation error")

    if _LOG_FONT_RE.search(log_text):
        _add("corefonts", "wine log: missing Windows fonts")

    if _LOG_GDIPLUS_RE.search(log_text):
        _add("gdiplus", "wine log: gdiplus.dll error")

    return list(found.values())


def analyze_app_log(log_path: Path, max_bytes: int = 524_288) -> list[DetectedDependency]:
    """Read the tail of an app's launch log and analyze it for missing dependencies."""
    if not log_path.is_file():
        return []
    try:
        size = log_path.stat().st_size
        with log_path.open("rb") as handle:
            if size > max_bytes:
                handle.seek(size - max_bytes)
            text = handle.read().decode("utf-8", errors="replace")
    except OSError:
        return []
    return analyze_wine_log(text)


def read_prefix_installed_deps(prefix_path: Path) -> set[str]:
    """Return dependency IDs/verbs recorded as installed in *prefix_path*.

    Deliberately does NOT check raw file existence in ``drive_c/windows/system32``
    because Wine populates ``system32`` with builtin stub DLLs on prefix init.
    """
    installed: set[str] = set()
    if not prefix_path.is_dir():
        return installed

    marker = prefix_path / ".exdex-deps.json"
    if marker.is_file():
        try:
            data = json.loads(marker.read_text(encoding="utf-8"))
            if isinstance(data, list):
                installed.update(str(x).strip().lower() for x in data if x)
            elif isinstance(data, dict) and isinstance(data.get("installed"), list):
                installed.update(str(x).strip().lower() for x in data["installed"] if x)
        except (OSError, json.JSONDecodeError):
            pass

    wt_log = prefix_path / "winetricks.log"
    if wt_log.is_file():
        try:
            for line in wt_log.read_text(encoding="utf-8", errors="ignore").splitlines():
                verb = line.strip().lower()
                if verb:
                    installed.add(verb)
        except OSError:
            pass

    return installed


def _record_prefix_installed_dep(prefix_path: Path, spec_id: str) -> None:
    prefix_path.mkdir(parents=True, exist_ok=True)
    existing = read_prefix_installed_deps(prefix_path)
    existing.add(spec_id.lower())
    marker = prefix_path / ".exdex-deps.json"
    marker.write_text(
        json.dumps({"installed": sorted(existing)}, indent=2) + "\n",
        encoding="utf-8",
    )


def resolve_dependency_statuses(
    detected: list[DetectedDependency],
    entry: AppEntry,
    effective_runner: str,
) -> list[DetectedDependency]:
    """Resolve final status of each detected dependency against *entry* and its prefix."""
    prefix_path = Path(entry.prefix_path) if entry.prefix_path else Path("")
    prefix_installed = read_prefix_installed_deps(prefix_path) if entry.prefix_path else set()
    tracked = {d.lower() for d in entry.installed_deps} | prefix_installed

    resolved: list[DetectedDependency] = []
    for dep in detected:
        spec = DEPENDENCY_CATALOG.get(dep.spec_id)
        from_log = dep.source == "wine_log"
        verb_lc = (dep.winetricks_verb or "").lower()

        if dep.status == "bundled_locally" and not from_log:
            status = "bundled_locally"
        elif dep.spec_id.lower() in tracked or (verb_lc and verb_lc in tracked):
            status = "installed"
        elif dep.recommended_toggle == "dxvk" and entry.dxvk:
            status = "installed"
        elif dep.recommended_toggle == "vkd3d" and entry.vkd3d:
            status = "installed"
        elif effective_runner == "umu" and spec is not None and spec.proton_builtin and not from_log:
            status = "handled_by_proton"
        elif spec is not None and spec.tier == "advisory" and not from_log:
            status = "advisory"
        else:
            status = "missing"

        resolved.append(replace(dep, status=status))
    return resolved


def merge_and_resolve_dependencies(
    static_deps: list[DetectedDependency],
    log_deps: list[DetectedDependency],
    entry: AppEntry,
    effective_runner: str,
) -> list[DetectedDependency]:
    """Merge static scan findings with Wine log findings (allowing log escalation) and resolve statuses."""
    merged: dict[str, DetectedDependency] = {d.spec_id: d for d in static_deps}
    for log_dep in log_deps:
        if log_dep.spec_id in merged:
            prev = merged[log_dep.spec_id]
            merged[log_dep.spec_id] = replace(
                prev,
                source="wine_log",
                tier=log_dep.tier,
                status="missing",
                evidence=f"{prev.evidence}; {log_dep.evidence}",
            )
        else:
            merged[log_dep.spec_id] = log_dep

    tier_order = {"safe": 0, "heavy": 1, "advisory": 2}
    ordered = sorted(merged.values(), key=lambda d: (tier_order.get(d.tier, 9), d.name.lower()))
    return resolve_dependency_statuses(ordered, entry, effective_runner)


def resolve_proton_wine_binaries(proton_path: str | Path) -> tuple[str | None, str | None]:
    """Locate ``wine`` and ``wineserver`` inside a Proton installation directory."""
    root = Path(proton_path).expanduser()
    for rel in (("files", "bin"), ("dist", "bin")):
        bin_dir = root.joinpath(*rel)
        wine_bin = bin_dir / "wine"
        if wine_bin.is_file():
            ws = bin_dir / "wineserver"
            return str(wine_bin), str(ws) if ws.is_file() else None
    return None, None


def build_winetricks_command(
    spec: DependencySpec,
    entry: AppEntry,
    capabilities: SystemCapabilities,
) -> tuple[list[str], dict[str, str]]:
    """Build ``winetricks -q <verb>`` argv and environment for plain Wine or Proton prefixes."""
    if not spec.winetricks_verb:
        raise ValueError(f"Dependency {spec.id!r} has no winetricks verb.")
    winetricks_bin = capabilities.winetricks or shutil.which("winetricks")
    if not winetricks_bin:
        raise FileNotFoundError("winetricks is not installed.")
    if not entry.prefix_path or not entry.prefix_path.strip():
        raise ValueError("Cannot install dependencies without a prefix_path.")

    effective_runner = "wine" if (entry.runner == "umu" and not capabilities.umu_run) else entry.runner
    env = dict(os.environ)
    env["WINEPREFIX"] = entry.prefix_path
    env["WINEARCH"] = "win64" if effective_runner == "umu" else entry.wine_arch
    env["WINEDLLOVERRIDES"] = _format_dll_overrides(entry.dll_overrides)

    if effective_runner == "umu":
        discovered = capabilities.resolved_proton_runtimes()
        proton_path = entry.proton_path or (discovered[0].path if discovered else None)
        if not proton_path:
            raise RuntimeError("No local Proton installation found for winetricks on umu prefix.")
        wine_bin, ws_bin = resolve_proton_wine_binaries(proton_path)
        if not wine_bin:
            raise RuntimeError(f"Could not find wine binary inside Proton directory: {proton_path}")
        env["WINE"] = wine_bin
        if ws_bin:
            env["WINESERVER"] = ws_bin
    else:
        wine_bin = entry.wine_binary or capabilities.wine
        if wine_bin:
            env["WINE"] = wine_bin
        ws_bin = _resolve_wine_sibling_tool(wine_bin, "wineserver")
        if ws_bin:
            env["WINESERVER"] = ws_bin

    return [winetricks_bin, "-q", spec.winetricks_verb], env


def _bundled_installer_args(installer_path: Path, spec_id: str) -> list[str]:
    name = installer_path.name.lower()
    if name == "dxsetup.exe":
        return ["/silent"]
    if spec_id == "vcrun2022" or name.startswith("vc_redist"):
        return ["/install", "/quiet", "/norestart"]
    return ["/q", "/norestart"]


def _run_bundled_installer(
    installer_path: Path,
    spec: DependencySpec,
    entry: AppEntry,
    capabilities: SystemCapabilities,
    log_handle: Any,
    log_callback: Callable[[str], None] | None = None,
) -> int:
    effective_runner = "wine" if (entry.runner == "umu" and not capabilities.umu_run) else entry.runner
    env = dict(os.environ)
    env["WINEPREFIX"] = entry.prefix_path
    env["WINEARCH"] = "win64" if effective_runner == "umu" else entry.wine_arch
    env["WINEDLLOVERRIDES"] = _format_dll_overrides(entry.dll_overrides)
    silent_args = _bundled_installer_args(installer_path, spec.id)

    if effective_runner == "umu" and capabilities.umu_run:
        discovered = capabilities.resolved_proton_runtimes()
        proton_path = entry.proton_path or (discovered[0].path if discovered else None)
        if proton_path:
            env["PROTONPATH"] = proton_path
        env.setdefault("GAMEID", "0")
        cmd = [capabilities.umu_run, str(installer_path), *silent_args]
    else:
        wine_bin = entry.wine_binary or capabilities.wine or "wine"
        cmd = [wine_bin, str(installer_path), *silent_args]

    header = f"[ExdexOS deps] Running bundled installer: {' '.join(cmd)}\n"
    log_handle.write(header)
    log_handle.flush()
    if log_callback:
        log_callback(header)

    proc = subprocess.run(
        cmd,
        env=env,
        cwd=str(installer_path.parent),
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        errors="replace",
        check=False,
    )
    if proc.stdout:
        log_handle.write(proc.stdout)
        log_handle.flush()
        if log_callback:
            log_callback(proc.stdout)
    if effective_runner == "wine":
        _wait_for_wineserver(Path(entry.prefix_path), env, wine_binary=entry.wine_binary)
    return int(proc.returncode)


def _ensure_prefix_ready_for_deps(
    entry: AppEntry,
    capabilities: SystemCapabilities,
) -> None:
    prefix_path = Path(entry.prefix_path)
    _prepare_prefix_dirs(prefix_path, entry.sandbox_enabled)
    effective_runner = "wine" if (entry.runner == "umu" and not capabilities.umu_run) else entry.runner
    if effective_runner == "wine":
        _ensure_wine_prefix_initialized(prefix_path, entry, capabilities)
    else:
        sys32 = prefix_path / "drive_c" / "windows" / "system32"
        if not sys32.is_dir() and capabilities.umu_run:
            env = dict(os.environ)
            env["WINEPREFIX"] = str(prefix_path)
            env["WINEARCH"] = "win64"
            env["WINEDLLOVERRIDES"] = "winemenubuilder.exe=d"
            discovered = capabilities.resolved_proton_runtimes()
            proton_path = entry.proton_path or (discovered[0].path if discovered else None)
            if proton_path:
                env["PROTONPATH"] = proton_path
            subprocess.run([capabilities.umu_run, "wineboot", "-u"], env=env, check=False, capture_output=True)


def install_dependency(
    dep: DetectedDependency,
    entry: AppEntry,
    paths: ExdexPaths,
    capabilities: SystemCapabilities,
    prefer_bundled: bool = True,
    log_callback: Callable[[str], None] | None = None,
) -> DependencyInstallResult:
    """Install a single dependency into *entry*'s prefix."""
    spec = DEPENDENCY_CATALOG.get(dep.spec_id)
    if spec is None:
        return DependencyInstallResult(
            spec_id=dep.spec_id,
            success=False,
            method="skipped",
            returncode=1,
            error=f"Unknown dependency: {dep.spec_id}",
        )

    if spec.recommended_toggle in ("dxvk", "vkd3d"):
        return DependencyInstallResult(
            spec_id=spec.id,
            success=True,
            method="profile_toggle",
            returncode=0,
        )

    paths.ensure_dirs()
    log_path = paths.logs_dir / f"{entry.id}-deps.log"
    prefix_path = Path(entry.prefix_path)

    _ensure_prefix_ready_for_deps(entry, capabilities)

    try:
        with log_path.open("a", encoding="utf-8", errors="replace") as log_handle:
            # 1. Try bundled offline redistributable first if preferred and present
            if prefer_bundled and dep.bundled_installer_path:
                bundled = Path(dep.bundled_installer_path)
                if bundled.is_file():
                    rc = _run_bundled_installer(
                        bundled, spec, entry, capabilities, log_handle, log_callback=log_callback
                    )
                    if rc in (0, 3010):
                        _record_prefix_installed_dep(prefix_path, spec.id)
                        if entry.sandbox_enabled:
                            harden_prefix_user_dirs(prefix_path)
                        return DependencyInstallResult(
                            spec_id=spec.id,
                            success=True,
                            method="bundled_installer",
                            returncode=rc,
                            log_path=str(log_path),
                        )
                    fallback_msg = (
                        f"[ExdexOS deps] Bundled installer exited with {rc}; "
                        f"falling back to winetricks.\n"
                    )
                    log_handle.write(fallback_msg)
                    log_handle.flush()
                    if log_callback:
                        log_callback(fallback_msg)

            # 2. Fall back to winetricks -q <verb>
            try:
                cmd, env = build_winetricks_command(spec, entry, capabilities)
            except (FileNotFoundError, RuntimeError, ValueError) as exc:
                return DependencyInstallResult(
                    spec_id=spec.id,
                    success=False,
                    method="winetricks",
                    returncode=1,
                    log_path=str(log_path),
                    error=str(exc),
                )

            header = f"[ExdexOS deps] Running: {' '.join(cmd)}\n"
            log_handle.write(header)
            log_handle.flush()
            if log_callback:
                log_callback(header)

            proc = subprocess.run(
                cmd,
                env=env,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                errors="replace",
                check=False,
            )
            if proc.stdout:
                log_handle.write(proc.stdout)
                log_handle.flush()
                if log_callback:
                    log_callback(proc.stdout)

            if entry.sandbox_enabled:
                harden_prefix_user_dirs(prefix_path)

            if proc.returncode == 0:
                _record_prefix_installed_dep(prefix_path, spec.id)
                return DependencyInstallResult(
                    spec_id=spec.id,
                    success=True,
                    method="winetricks",
                    returncode=0,
                    log_path=str(log_path),
                )
            return DependencyInstallResult(
                spec_id=spec.id,
                success=False,
                method="winetricks",
                returncode=int(proc.returncode),
                log_path=str(log_path),
                error=f"winetricks exited with code {proc.returncode}",
            )
    except OSError as exc:
        return DependencyInstallResult(
            spec_id=spec.id,
            success=False,
            method="winetricks",
            returncode=1,
            log_path=str(log_path),
            error=str(exc),
        )


def install_dependencies(
    deps: list[DetectedDependency],
    entry: AppEntry,
    paths: ExdexPaths,
    capabilities: SystemCapabilities,
    prefer_bundled: bool = True,
    progress_callback: Callable[[int, int, DetectedDependency], None] | None = None,
    log_callback: Callable[[str], None] | None = None,
    cancel_check: Callable[[], bool] | None = None,
) -> tuple[AppEntry, list[DependencyInstallResult]]:
    """Install *deps* sequentially into *entry*'s prefix and return updated ``AppEntry`` + results."""
    updated = replace(entry, installed_deps=list(entry.installed_deps))
    results: list[DependencyInstallResult] = []
    total = len(deps)

    for idx, dep in enumerate(deps, start=1):
        if cancel_check and cancel_check():
            results.append(
                DependencyInstallResult(
                    spec_id=dep.spec_id,
                    success=False,
                    method="skipped",
                    returncode=0,
                    error="Cancelled",
                )
            )
            continue
        if progress_callback:
            progress_callback(idx, total, dep)

        res = install_dependency(
            dep=dep,
            entry=updated,
            paths=paths,
            capabilities=capabilities,
            prefer_bundled=prefer_bundled,
            log_callback=log_callback,
        )
        results.append(res)
        if res.success:
            if res.method == "profile_toggle":
                spec = DEPENDENCY_CATALOG.get(dep.spec_id)
                if spec and spec.recommended_toggle == "dxvk":
                    updated = replace(updated, dxvk=True)
                elif spec and spec.recommended_toggle == "vkd3d":
                    updated = replace(updated, vkd3d=True)
            elif dep.spec_id not in updated.installed_deps:
                updated = replace(updated, installed_deps=[*updated.installed_deps, dep.spec_id])

    return updated, results
