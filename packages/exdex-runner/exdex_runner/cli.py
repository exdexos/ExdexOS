"""CLI entrypoints and end-to-end orchestration for ``exdex-run`` and ``exdex-manager``."""

from __future__ import annotations

import argparse
import json
import shutil
import sys
from dataclasses import replace
from pathlib import Path
from typing import Any

from exdex_runner import __version__
from exdex_runner.deps import (
    DEPENDENCY_CATALOG,
    DetectedDependency,
    analyze_app_log,
    install_dependencies,
    merge_and_resolve_dependencies,
    resolve_dependency_statuses,
    scan_binary_dependencies,
)
from exdex_runner.gui.prompt_dialog import PromptDecision
from exdex_runner.i18n import set_language, t
from exdex_runner.inspector import inspect_binary, save_icon_png
from exdex_runner.integration import detect_capabilities, register_user_mime
from exdex_runner.menu_sync import (
    _slugify,
    create_desktop_entry,
    find_fallback_executables,
    refresh_desktop_caches,
    snapshot_prefix_lnks,
    sync_prefix_shortcuts_with_targets,
)
from exdex_runner.models import (
    AppEntry,
    InspectionResult,
    SystemCapabilities,
)
from exdex_runner.paths import ExdexPaths
from exdex_runner.profiles import apply_profile
from exdex_runner.registry import AppRegistry, make_app_id
from exdex_runner.runner import build_launch_spec, launch_app, launch_ephemeral
from exdex_runner.sandbox import apply_sandbox_profile


def _ensure_qapp() -> Any:
    from PySide6.QtWidgets import QApplication

    app = QApplication.instance()
    if app is None:
        app = QApplication(sys.argv[:1])
    return app


def _resolve_proton_if_needed(
    entry: AppEntry,
    target: Path,
    capabilities: SystemCapabilities,
    is_msi: bool = False,
    interactive: bool = True,
    parent: Any = None,
) -> AppEntry | None:
    """Confirm before allowing umu-run to auto-download GE-Proton when none is local."""
    spec = build_launch_spec(entry, target, capabilities, is_msi=is_msi)
    if not spec.needs_proton_download or not interactive:
        return entry
    from exdex_runner.gui import confirm_proton_download

    _ensure_qapp()
    choice = confirm_proton_download(parent)
    if choice == "cancel":
        return None
    if choice == "fallback_wine":
        return replace(entry, runner="wine")
    return entry


def _pick_fallback_exe_if_interactive(
    candidates: list[Path],
    app_name: str,
    parent: Any = None,
) -> Path | None:
    if not candidates:
        return None
    if len(candidates) == 1:
        return candidates[0]
    try:
        from PySide6.QtWidgets import QInputDialog

        _ensure_qapp()
        labels = [str(p) for p in candidates]
        chosen, ok = QInputDialog.getItem(
            parent,
            t("cli.pick_exe_title", name=app_name),
            t("cli.pick_exe_prompt"),
            labels,
            0,
            False,
        )
        if ok and chosen:
            return Path(chosen)
        return None
    except Exception:
        return candidates[0]


def _apply_decision_runtime(entry: AppEntry, decision: PromptDecision) -> AppEntry:
    """Apply an explicit runtime choice made in ``PromptDialog`` onto *entry*."""
    updates: dict[str, Any] = {}
    if decision.runner:
        updates["runner"] = decision.runner
        if decision.runner == "umu":
            updates["wine_arch"] = "win64"
    if decision.wine_binary is not None:
        updates["wine_binary"] = decision.wine_binary or None
    if decision.proton_path is not None:
        updates["proton_path"] = decision.proton_path or None
    if not updates:
        return entry
    return replace(entry, **updates)


def execute_install_flow(
    file_path: Path,
    decision: PromptDecision,
    inspection: InspectionResult,
    paths: ExdexPaths,
    registry: AppRegistry,
    capabilities: SystemCapabilities,
    parent: Any = None,
    interactive: bool = False,
) -> AppEntry:
    """Install a Windows installer or portable .exe into a new or existing prefix."""
    paths.ensure_dirs()
    settings = registry.load_settings()
    is_msi = inspection.file_type == "msi" or file_path.suffix.lower() == ".msi"

    # Case 1: Target an existing app's prefix (patches, DLC, vcredist, mod tools)
    if decision.target_prefix_app_id:
        existing = registry.get_app(decision.target_prefix_app_id)
        if existing is None:
            raise ValueError(f"Target app prefix not found: {decision.target_prefix_app_id}")
        entry = _resolve_proton_if_needed(
            existing, file_path, capabilities, is_msi=is_msi, interactive=interactive, parent=parent
        )
        if entry is None:
            return existing
        before = snapshot_prefix_lnks(Path(existing.prefix_path))
        launch_app(entry, file_path, paths, capabilities, wait=True, is_msi=is_msi)
        if decision.add_to_menu:
            sync_prefix_shortcuts_with_targets(existing, paths, before_lnks=before)
        registry.upsert_app(existing)
        return existing

    # Case 2: New isolated prefix
    existing_ids = {app.id for app in registry.list_apps()}
    app_id = make_app_id(decision.app_name or file_path.stem, existing_ids)
    prefix_path = paths.prefixes_dir / app_id

    if decision.custom_entry is not None:
        entry = replace(
            decision.custom_entry,
            id=app_id,
            name=decision.app_name or decision.custom_entry.name,
            prefix_path=str(prefix_path),
        )
    else:
        sb_profile = "off" if not decision.sandbox_enabled else (decision.sandbox_profile or settings.default_sandbox_profile)
        sb_cfg = apply_sandbox_profile(sb_profile)
        base = AppEntry(
            id=app_id,
            name=decision.app_name or file_path.stem,
            source_path=str(file_path.resolve()),
            prefix_path=str(prefix_path),
            sandbox_enabled=sb_cfg.is_enabled,
            sandbox_config=sb_cfg.to_dict(),
        )
        entry = apply_profile(base, decision.profile, capabilities, settings=settings)
        entry = _apply_decision_runtime(entry, decision)

    # Portable / standalone app chosen for "Install to System": copy into prefix drive_c/ExdexApps
    if inspection.classification == "application" and not is_msi:
        if inspection.icon_bytes:
            saved_icon = save_icon_png(inspection.icon_bytes, paths.icons_dir / f"{app_id}.png")
            if saved_icon:
                entry.icon_path = str(saved_icon)
        slug = _slugify(entry.name)
        dest_dir = prefix_path / "drive_c" / "ExdexApps" / slug
        dest_dir.mkdir(parents=True, exist_ok=True)
        dest_exe = dest_dir / file_path.name
        shutil.copy2(file_path, dest_exe)
        entry.source_path = str(dest_exe)
        entry.kind = "portable"
        if decision.add_to_menu:
            desktop = create_desktop_entry(
                entry=entry,
                paths=paths,
                name=entry.name,
                exe_path=dest_exe,
                slug=slug,
                icon_path=Path(entry.icon_path) if entry.icon_path else None,
            )
            entry.desktop_files.append(str(desktop))
            refresh_desktop_caches(paths.applications_dir)
        registry.upsert_app(entry)
        return entry

    # Standard installer (or ambiguous binary run as installer): confirm Proton BEFORE saving artifacts
    resolved_entry = _resolve_proton_if_needed(
        entry, file_path, capabilities, is_msi=is_msi, interactive=interactive, parent=parent
    )
    if resolved_entry is None:
        return entry
    entry = resolved_entry

    if inspection.icon_bytes:
        saved_icon = save_icon_png(inspection.icon_bytes, paths.icons_dir / f"{app_id}.png")
        if saved_icon:
            entry.icon_path = str(saved_icon)

    before = snapshot_prefix_lnks(prefix_path)
    rc = launch_app(entry, file_path, paths, capabilities, wait=True, is_msi=is_msi)

    created_pairs: list[tuple[Path, Path]] = []
    if decision.add_to_menu:
        created_pairs = sync_prefix_shortcuts_with_targets(entry, paths, before_lnks=before)

    fallback_exes = find_fallback_executables(prefix_path)

    # Prefer the resolved .lnk target over alphabetical fallback
    if created_pairs:
        entry.source_path = str(created_pairs[0][1])
    elif fallback_exes:
        chosen_exe = (
            _pick_fallback_exe_if_interactive(fallback_exes, entry.name, parent=parent)
            if interactive
            else fallback_exes[0]
        )
        if chosen_exe:
            entry.source_path = str(chosen_exe)
            if decision.add_to_menu:
                desktop = create_desktop_entry(
                    entry=entry,
                    paths=paths,
                    name=entry.name,
                    exe_path=chosen_exe,
                    slug=_slugify(entry.name),
                    icon_path=Path(entry.icon_path) if entry.icon_path else None,
                )
                entry.desktop_files.append(str(desktop))
                refresh_desktop_caches(paths.applications_dir)
    elif isinstance(rc, int) and rc != 0:
        # Failed/cancelled install with nothing installed -> do not register an empty broken entry
        return entry

    registry.upsert_app(entry)

    # Post-install dependency detection on the resolved installed executable (not installer wrapper)
    if settings.auto_install_deps != "off" and entry.source_path and Path(entry.source_path).is_file():
        entry = _handle_post_install_deps(
            entry=entry,
            paths=paths,
            registry=registry,
            capabilities=capabilities,
            settings=settings,
            interactive=interactive,
            parent=parent,
        )

    return entry


def _handle_post_install_deps(
    entry: AppEntry,
    paths: ExdexPaths,
    registry: AppRegistry,
    capabilities: SystemCapabilities,
    settings: Any,
    interactive: bool = False,
    parent: Any = None,
) -> AppEntry:
    effective_runner = "wine" if (entry.runner == "umu" and not capabilities.umu_run) else entry.runner
    arch = "x86" if entry.wine_arch == "win32" else "x64"
    static_deps = scan_binary_dependencies(Path(entry.source_path), arch=arch)
    if not static_deps:
        return entry
    resolved = resolve_dependency_statuses(static_deps, entry, effective_runner)
    safe_missing = [d for d in resolved if d.status == "missing" and d.tier == "safe"]
    any_missing = [d for d in resolved if d.status == "missing"]

    if settings.auto_install_deps == "safe" and safe_missing:
        updated, _results = install_dependencies(
            deps=safe_missing,
            entry=entry,
            paths=paths,
            capabilities=capabilities,
            prefer_bundled=settings.prefer_bundled_redists,
        )
        registry.upsert_app(updated)
        return updated

    if settings.auto_install_deps == "ask" and interactive and any_missing:
        from exdex_runner.gui.deps_dialog import DependenciesDialog

        _ensure_qapp()
        dlg = DependenciesDialog(
            entry=entry,
            detected_deps=resolved,
            paths=paths,
            registry=registry,
            capabilities=capabilities,
            settings=settings,
            parent=parent,
        )
        dlg.exec()
        return registry.get_app(entry.id) or entry

    return entry


def execute_prompt_decision(
    file_path: Path,
    decision: PromptDecision,
    inspection: InspectionResult,
    paths: ExdexPaths,
    registry: AppRegistry,
    capabilities: SystemCapabilities,
    parent: Any = None,
    interactive: bool = True,
) -> int:
    """Execute the action returned by :class:`PromptDialog`."""
    if decision.action == "cancel":
        return 0

    settings = registry.load_settings()
    if decision.auto_install_next_time and not settings.auto_install_detected:
        settings.auto_install_detected = True
        registry.save_settings(settings)

    is_msi = inspection.file_type == "msi" or file_path.suffix.lower() == ".msi"

    if decision.action == "run_standalone":
        if decision.add_to_menu:
            already_executed = (
                bool(decision.target_prefix_app_id)
                or inspection.classification != "application"
                or is_msi
            )
            entry = execute_install_flow(
                file_path=file_path,
                decision=decision,
                inspection=inspection,
                paths=paths,
                registry=registry,
                capabilities=capabilities,
                parent=parent,
                interactive=interactive,
            )
            # Only launch immediately when execute_install_flow copied a portable app without executing it
            if not already_executed:
                if decision.install_detected_deps:
                    effective_runner = (
                        "wine" if (entry.runner == "umu" and not capabilities.umu_run) else entry.runner
                    )
                    arch = "x86" if entry.wine_arch == "win32" else "x64"
                    detected = resolve_dependency_statuses(
                        scan_binary_dependencies(Path(entry.source_path), arch=arch),
                        entry,
                        effective_runner,
                    )
                    safe_missing = [d for d in detected if d.status == "missing" and d.tier == "safe"]
                    if safe_missing:
                        entry, _ = install_dependencies(
                            deps=safe_missing,
                            entry=entry,
                            paths=paths,
                            capabilities=capabilities,
                            prefer_bundled=settings.prefer_bundled_redists,
                        )
                        registry.upsert_app(entry)
                launch_app(
                    entry, Path(entry.source_path), paths, capabilities, wait=False, is_msi=is_msi
                )
            return 0

        # Ephemeral temporary prefix cleaned up on exit
        if decision.custom_entry is not None:
            draft = decision.custom_entry
        else:
            sb_profile = "off" if not decision.sandbox_enabled else (decision.sandbox_profile or settings.default_sandbox_profile)
            sb_cfg = apply_sandbox_profile(sb_profile)
            draft = apply_profile(
                AppEntry(
                    id="ephemeral",
                    name=decision.app_name or file_path.stem,
                    source_path=str(file_path),
                    prefix_path="",
                    sandbox_enabled=sb_cfg.is_enabled,
                    sandbox_config=sb_cfg.to_dict(),
                ),
                decision.profile,
                capabilities,
                settings=settings,
            )
            draft = _apply_decision_runtime(draft, decision)
        draft = _resolve_proton_if_needed(
            draft, file_path, capabilities, is_msi=is_msi, interactive=interactive, parent=parent
        )
        if draft is None:
            return 0
        return launch_ephemeral(file_path, draft, paths, capabilities, is_msi=is_msi)

    # action == "install"
    execute_install_flow(
        file_path=file_path,
        decision=decision,
        inspection=inspection,
        paths=paths,
        registry=registry,
        capabilities=capabilities,
        parent=parent,
        interactive=interactive,
    )
    return 0


def _run_deps_scan(
    target_arg: str,
    paths: ExdexPaths,
    registry: AppRegistry,
    capabilities: SystemCapabilities,
) -> int:
    entry = registry.get_app(target_arg)
    if entry is not None:
        effective_runner = "wine" if (entry.runner == "umu" and not capabilities.umu_run) else entry.runner
        arch = "x86" if entry.wine_arch == "win32" else "x64"
        static_deps = (
            scan_binary_dependencies(Path(entry.source_path), arch=arch)
            if entry.source_path and Path(entry.source_path).is_file()
            else []
        )
        log_deps = analyze_app_log(paths.logs_dir / f"{entry.id}.log")
        resolved = merge_and_resolve_dependencies(static_deps, log_deps, entry, effective_runner)
        print(
            json.dumps(
                {
                    "app_id": entry.id,
                    "source_path": entry.source_path,
                    "dependencies": [d.to_dict() for d in resolved],
                },
                indent=2,
            )
        )
        return 0

    file_path = Path(target_arg).expanduser().resolve()
    if not file_path.is_file():
        print(f"exdex-run: target not found: {target_arg}", file=sys.stderr)
        return 1
    deps = scan_binary_dependencies(file_path)
    print(
        json.dumps(
            {
                "file": str(file_path),
                "dependencies": [d.to_dict() for d in deps],
            },
            indent=2,
        )
    )
    return 0


def _run_install_deps(
    app_id: str,
    verbs_arg: str | None,
    paths: ExdexPaths,
    registry: AppRegistry,
    capabilities: SystemCapabilities,
    prefer_bundled: bool = True,
) -> int:
    entry = registry.get_app(app_id)
    if entry is None:
        print(f"exdex-run: unknown app-id: {app_id}", file=sys.stderr)
        return 1

    to_install: list[DetectedDependency] = []
    if verbs_arg:
        for raw in verbs_arg.split(","):
            verb = raw.strip().lower()
            if not verb:
                continue
            spec = DEPENDENCY_CATALOG.get(verb)
            if spec is not None:
                to_install.append(
                    DetectedDependency(
                        spec_id=spec.id,
                        name=spec.name,
                        winetricks_verb=spec.winetricks_verb,
                        tier=spec.tier,
                        category=spec.category,
                        source="cli",
                        evidence=f"--verbs {verb}",
                        status="missing",
                        recommended_toggle=spec.recommended_toggle,
                    )
                )
            else:
                print(f"exdex-run: unknown dependency verb: {verb}", file=sys.stderr)
                return 1
    else:
        effective_runner = "wine" if (entry.runner == "umu" and not capabilities.umu_run) else entry.runner
        arch = "x86" if entry.wine_arch == "win32" else "x64"
        static_deps = (
            scan_binary_dependencies(Path(entry.source_path), arch=arch)
            if entry.source_path and Path(entry.source_path).is_file()
            else []
        )
        log_deps = analyze_app_log(paths.logs_dir / f"{entry.id}.log")
        resolved = merge_and_resolve_dependencies(static_deps, log_deps, entry, effective_runner)
        to_install = [d for d in resolved if d.status == "missing" and d.tier == "safe"]

    if not to_install:
        print(json.dumps({"app_id": entry.id, "installed": [], "results": []}, indent=2))
        return 0

    updated, results = install_dependencies(
        deps=to_install,
        entry=entry,
        paths=paths,
        capabilities=capabilities,
        prefer_bundled=prefer_bundled,
    )
    registry.upsert_app(updated)
    print(
        json.dumps(
            {
                "app_id": updated.id,
                "installed": updated.installed_deps,
                "results": [
                    {
                        "spec_id": r.spec_id,
                        "success": r.success,
                        "method": r.method,
                        "returncode": r.returncode,
                        "error": r.error,
                    }
                    for r in results
                ],
            },
            indent=2,
        )
    )
    return 0 if all(r.success for r in results) else 1


def _build_run_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="exdex-run",
        description="ExdexOS Windows .exe/.msi launcher and installer handler",
    )
    parser.add_argument("file", nargs="?", help="Path to a Windows .exe or .msi file")
    parser.add_argument("--app-id", help="Launch a registered app directly by its ExdexOS ID")
    parser.add_argument("--exe", help="Override executable path when launching with --app-id")
    parser.add_argument(
        "--target-prefix",
        help="Run or install the given file inside an existing registered app's prefix",
    )
    parser.add_argument(
        "--inspect",
        metavar="FILE",
        help="Inspect a Windows binary and print detection results as JSON",
    )
    parser.add_argument(
        "--deps-scan",
        metavar="TARGET",
        help="Scan a Windows binary or registered app-id for runtime dependencies as JSON",
    )
    parser.add_argument(
        "--install-deps",
        metavar="APP_ID",
        help="Install detected or specified runtime dependencies into a registered app's prefix",
    )
    parser.add_argument(
        "--verbs",
        help="Comma-separated dependency IDs/winetricks verbs for --install-deps",
    )
    parser.add_argument(
        "--auto-safe",
        action="store_true",
        help="Install all missing safe dependencies when used with --install-deps",
    )
    parser.add_argument(
        "--register-mime",
        action="store_true",
        help="Install user-level .desktop MIME associations for .exe and .msi files",
    )
    parser.add_argument(
        "-V",
        "--version",
        action="version",
        version=f"%(prog)s {__version__}",
    )
    return parser


def main_run(argv: list[str] | None = None) -> int:
    """Entrypoint for the ``exdex-run`` command."""
    args_list = list(sys.argv[1:] if argv is None else argv)
    extra_passthrough: list[str] = []
    if "--" in args_list:
        sep = args_list.index("--")
        extra_passthrough = args_list[sep + 1 :]
        args_list = args_list[:sep]

    parser = _build_run_parser()
    args = parser.parse_args(args_list)

    if args.inspect:
        result = inspect_binary(args.inspect)
        print(json.dumps(result.to_summary_dict(), indent=2))
        return 0 if result.is_valid_windows_binary else 1

    paths = ExdexPaths.from_env()
    if args.register_mime:
        written = register_user_mime(paths, run_xdg_mime=True)
        for path in written:
            print(f"Installed {path}")
        return 0

    registry = AppRegistry(paths)
    settings = registry.load_settings()
    set_language(settings.language)
    capabilities = detect_capabilities()

    if args.deps_scan:
        return _run_deps_scan(args.deps_scan, paths, registry, capabilities)

    if args.install_deps:
        return _run_install_deps(
            app_id=args.install_deps,
            verbs_arg=args.verbs,
            paths=paths,
            registry=registry,
            capabilities=capabilities,
            prefer_bundled=settings.prefer_bundled_redists,
        )

    # Direct fast-launch by --app-id (used by KDE .desktop search menu shortcuts)
    if args.app_id:
        entry = registry.get_app(args.app_id)
        if entry is None:
            print(f"exdex-run: unknown app-id: {args.app_id}", file=sys.stderr)
            return 1
        target = Path(args.exe) if args.exe else Path(entry.source_path)
        if extra_passthrough:
            entry = replace(entry, extra_args=[*entry.extra_args, *extra_passthrough])
        resolved = _resolve_proton_if_needed(entry, target, capabilities, interactive=True)
        if resolved is None:
            return 0
        launch_app(resolved, target, paths, capabilities, wait=False)
        return 0

    if not args.file:
        parser.print_help()
        return 0

    file_path = Path(args.file).expanduser().resolve()
    if not file_path.is_file():
        print(f"exdex-run: file not found: {file_path}", file=sys.stderr)
        return 1

    if file_path.suffix.lower() not in {".exe", ".msi"}:
        print(f"exdex-run: expected an .exe or .msi file: {file_path}", file=sys.stderr)
        return 1

    # Explicit target-prefix execution / installation
    if args.target_prefix:
        inspection = inspect_binary(file_path)
        if not inspection.is_valid_windows_binary:
            print(f"exdex-run: not a valid Windows .exe/.msi binary: {file_path}", file=sys.stderr)
            return 1
        decision = PromptDecision(
            action="install",
            app_name=inspection.app_name or file_path.stem,
            profile="desktop",
            target_prefix_app_id=args.target_prefix,
            add_to_menu=True,
        )
        execute_install_flow(
            file_path=file_path,
            decision=decision,
            inspection=inspection,
            paths=paths,
            registry=registry,
            capabilities=capabilities,
            interactive=False,
        )
        return 0

    # Fast-launch if this exact executable is already registered
    existing = registry.find_by_exe(file_path)
    if existing is not None:
        resolved = _resolve_proton_if_needed(existing, file_path, capabilities, interactive=True)
        if resolved is None:
            return 0
        launch_app(resolved, file_path, paths, capabilities, wait=False)
        return 0

    inspection = inspect_binary(file_path)
    if not inspection.is_valid_windows_binary:
        print(f"exdex-run: not a valid Windows .exe/.msi binary: {file_path}", file=sys.stderr)
        return 1

    # Auto-install mode for detected installers
    if inspection.classification == "installer" and settings.auto_install_detected:
        decision = PromptDecision(
            action="install",
            app_name=inspection.app_name or file_path.stem,
            profile="desktop",
            add_to_menu=True,
            sandbox_enabled=settings.default_sandbox_enabled,
            sandbox_profile=settings.default_sandbox_profile,
        )
        execute_install_flow(
            file_path=file_path,
            decision=decision,
            inspection=inspection,
            paths=paths,
            registry=registry,
            capabilities=capabilities,
            interactive=False,
        )
        return 0

    # Interactive Smart Prompt
    from PySide6.QtWidgets import QDialog

    from exdex_runner.gui.prompt_dialog import PromptDialog

    _ensure_qapp()
    dlg = PromptDialog(
        inspection=inspection,
        file_path=file_path,
        existing_apps=registry.list_apps(),
        settings=settings,
        capabilities=capabilities,
    )
    if dlg.exec() != QDialog.DialogCode.Accepted:
        return 0

    return execute_prompt_decision(
        file_path=file_path,
        decision=dlg.decision(),
        inspection=inspection,
        paths=paths,
        registry=registry,
        capabilities=capabilities,
        interactive=True,
    )


def main_manager(argv: list[str] | None = None) -> int:
    """Entrypoint for the ``exdex-manager`` GUI application."""
    from exdex_runner.gui.manager_window import ManagerWindow

    app = _ensure_qapp()
    paths = ExdexPaths.from_env()
    paths.ensure_dirs()
    registry = AppRegistry(paths)
    set_language(registry.load_settings().language)
    capabilities = detect_capabilities()
    window = ManagerWindow(paths, registry, capabilities)
    window.show()
    return int(app.exec())
