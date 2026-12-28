"""Internationalization (i18n) support for ExdexOS (English & Turkish)."""

from __future__ import annotations

import locale
import os
from collections.abc import Mapping
from typing import Any

SUPPORTED_LANGUAGES: tuple[str, ...] = ("en", "tr")
LANGUAGE_OPTIONS: tuple[str, ...] = ("auto", "en", "tr")

_TRANSLATIONS: dict[str, dict[str, str]] = {
    "en": {
        # Common
        "common.ok": "OK",
        "common.cancel": "Cancel",
        "common.yes": "Yes",
        "common.no": "No",
        "common.on": "On",
        "common.off": "Off",
        "common.browse": "Browse...",
        "common.remove_selected": "Remove Selected",
        "common.missing": "Missing",
        "common.installed_count": "{count} installed",
        "common.ok_zero_local": "OK (0 local)",
        "common.custom": "Custom",
        "common.system": "System",
        "common.local": "Local",
        "common.system_wine": "System Wine",
        "common.auto_value": "Auto ({value})",
        "common.auto_system_wine": "Auto (System Wine)",
        "common.auto_ge_proton": "Auto-detect / GE-Proton",
        "common.file_filter_windows": "Windows Executables (*.exe *.msi);;All Files (*)",
        # Languages
        "lang.auto": "Auto (System)",
        "lang.en": "English",
        "lang.tr": "Türkçe",
        # Profiles
        "profile.desktop": "Desktop",
        "profile.gaming": "Gaming",
        "profile.low_spec": "Low-Spec",
        "profile.custom": "Custom",
        "profile.desktop_desc": "Desktop (Wine - Fast & Lightweight)",
        "profile.gaming_desc": "Gaming (Proton / umu-run - DXVK/VKD3D)",
        "profile.low_spec_desc": "Low-Spec (Wine - Lightweight)",
        # Runtime widgets
        "runtime.wine_prefix": "Wine: {label}",
        "runtime.proton_prefix": "Proton: {label}",
        "runtime.tooltip_auto_uses": "Uses {label} ({path})",
        "runtime.tooltip_browse_proton": "Select a custom Proton installation directory",
        "runtime.tooltip_browse_wine": "Select a custom Wine executable binary",
        "runtime.dialog_browse_proton": "Select Proton Installation Directory",
        "runtime.dialog_browse_wine": "Select Wine Executable Binary",
        "runtime.path_selected": "Path: {path}",
        "runtime.path_auto": "Auto path: {path}",
        "runtime.hint_no_proton": "No local Proton found (umu-run can download GE-Proton)",
        "runtime.hint_system_wine": "Uses system wine from PATH",
        "runtime.tooltip_install_umu": "Install umu-run to use Proton",
        "runtime.tooltip_path_install_umu": "{path} (Install umu-run to use Proton)",
        # Proton download confirmation
        "proton_dl.title": "Proton Runtime Required",
        "proton_dl.text": "No local Proton installation was found for umu-run.",
        "proton_dl.info": (
            "umu-run can automatically download GE-Proton (~400 MB) on first launch, "
            "or you can fall back to system Wine right now."
        ),
        "proton_dl.download_btn": "Download GE-Proton",
        "proton_dl.wine_btn": "Use Wine Instead",
        # Prompt dialog
        "prompt.title": "ExdexOS - Run Windows Application",
        "prompt.app_name": "Application Name:",
        "prompt.target_prefix": "Target Prefix:",
        "prompt.new_prefix": "Create new isolated prefix",
        "prompt.existing_prefix": "Existing prefix: {name} ({id})",
        "prompt.profile": "Performance Profile:",
        "prompt.runtime": "Wine / Proton:",
        "prompt.add_menu": "Add to KDE search menu",
        "prompt.sandbox": "Enable filesystem isolation (Sandbox)",
        "prompt.auto_install": "Automatically install detected installers next time",
        "prompt.configure": "Configure...",
        "prompt.run_temp": "Run Standalone (Temp)",
        "prompt.install": "Install to System",
        "prompt.badge_installer": "Windows Installer Detected{fw}",
        "prompt.badge_application": "Windows Application ({arch})",
        "prompt.badge_executable": "Windows Executable ({arch})",
        # Preferences dialog
        "prefs.title": "ExdexOS Runner Preferences",
        "prefs.language": "Language:",
        "prefs.auto_install": "Automatically install detected Windows installers without prompting",
        "prefs.auto_pin": "Automatically pin standalone portable apps to the search menu",
        "prefs.sandbox": "Enable filesystem sandboxing by default for new apps",
        "prefs.desktop_runner": "Default Desktop Runner:",
        "prefs.game_runner": "Default Gaming Runner:",
        "prefs.wine_recommended": "Wine (Recommended)",
        "prefs.proton_umu": "Proton via umu-run",
        "prefs.proton_umu_recommended": "Proton via umu-run (Recommended)",
        "prefs.wine": "Wine",
        "prefs.default_wine": "Default Wine Version:",
        "prefs.default_proton": "Default Proton Version:",
        # Settings dialog
        "settings.title": "Settings - {name}",
        "settings.tab_general": "General & Profile",
        "settings.tab_wine": "Wine / Proton",
        "settings.tab_gaming": "Gaming & Performance",
        "settings.tab_overrides": "Overrides & Environment",
        "settings.tab_sandbox": "Isolation & Sandbox",
        "settings.app_name": "App Name:",
        "settings.exe_path": "Executable Path:",
        "settings.working_dir": "Working Directory:",
        "settings.extra_args": "Extra Arguments:",
        "settings.profile": "Performance Profile:",
        "settings.runner": "Runner:",
        "settings.runner_wine": "Wine (Lightweight)",
        "settings.runner_umu": "Proton via umu-run (Gaming)",
        "settings.tooltip_no_umu": "umu-run is not installed; Wine will be used.",
        "settings.wine_version": "Wine Version:",
        "settings.proton_version": "Proton Version:",
        "settings.win_version": "Windows Version:",
        "settings.arch": "Architecture:",
        "settings.tooltip_arch_locked": "Wine architecture cannot be changed after prefix creation.",
        "settings.virtual_desktop": "Virtual Desktop:",
        "settings.virtual_desktop_placeholder": "e.g. 1920x1080 (leave blank to disable)",
        "settings.dxvk": "Enable DXVK (DirectX 9/10/11)",
        "settings.vkd3d": "Enable VKD3D-Proton (DirectX 12)",
        "settings.esync": "Enable Esync",
        "settings.fsync": "Enable Fsync",
        "settings.ntsync": "Enable NTSync",
        "settings.tooltip_no_ntsync": "/dev/ntsync is not available on this kernel (requires linux-zen >= 6.14 or modprobe ntsync).",
        "settings.open_winecfg": "Open winecfg",
        "settings.open_winetricks": "Open winetricks",
        "settings.tooltip_need_prefix_winecfg": "Create or install the prefix first before running winecfg.",
        "settings.tooltip_need_prefix_winetricks": "Create or install the prefix first before running winetricks.",
        "settings.tooltip_install_winetricks": "Install winetricks to enable this button.",
        "settings.gamemode": "Enable Feral GameMode (gamemoderun)",
        "settings.tooltip_install_gamemode": "Install gamemode to enable GameMode.",
        "settings.gamescope": "Enable Gamescope micro-compositor",
        "settings.tooltip_install_gamescope": "Install gamescope to enable Gamescope.",
        "settings.gamescope_flags": "Gamescope Flags:",
        "settings.mangohud": "Enable MangoHud performance overlay",
        "settings.tooltip_install_mangohud": "Install mangohud to enable MangoHud.",
        "settings.dll_header": "DLL Overrides (e.g. d3d11 -> n,b):",
        "settings.dll_col_name": "DLL Name",
        "settings.dll_col_mode": "Mode (n,b / b / n / d)",
        "settings.add_dll": "Add DLL Override",
        "settings.env_header": "Custom Environment Variables:",
        "settings.env_col_var": "Variable",
        "settings.env_col_val": "Value",
        "settings.add_env": "Add Env Var",
        "settings.sandbox_info": (
            "Wine apps run inside bubblewrap (bwrap) with an isolated HOME and read-only host access. "
            "Proton/umu apps run inside pressure-vessel with an isolated HOME and prefix-local user folders."
        ),
        "settings.sandbox_extra_label": "Additional Host Folders Accessible to this App:",
        "settings.add_folder": "Add Folder...",
        "settings.select_folder_title": "Select Host Folder to Share",
        "settings.tooltip_switch_wine": "Switch Runner to Wine to select a Wine version.",
        "settings.tooltip_switch_proton": "Switch Runner to Proton via umu-run to select a Proton version.",
        "settings.tooltip_dxvk_proton": "Controlled via Proton (PROTON_USE_WINED3D).",
        "settings.tooltip_vkd3d_proton": "Controlled via Proton (PROTON_NO_D3D12).",
        "settings.tooltip_install_dxvk": "Install dxvk-bin or switch runner to Proton (umu-run).",
        "settings.tooltip_install_vkd3d": "Install vkd3d-proton-bin or switch runner to Proton (umu-run).",
        "settings.launch_failed_title": "Launch Failed",
        "settings.launch_failed_text": "Could not launch {tool}: {error}",
        "settings.runner_changed_title": "Runner Changed",
        "settings.runner_changed_text": "Switching runner from {old} to {new}.",
        "settings.runner_changed_info": (
            "Wine and Proton use different prefix internals (users/<user> vs users/steamuser). "
            "Keep drive_c in-place or reset the prefix?"
        ),
        "settings.switch_inplace": "Switch In-Place",
        "settings.reset_prefix": "Reset Prefix",
        # Manager window
        "manager.title": "ExdexOS App Manager",
        "manager.toolbar_add": "Install / Add .exe...",
        "manager.toolbar_prefs": "Global Preferences",
        "manager.toolbar_refresh": "Refresh Runtimes",
        "manager.search_placeholder": "Search installed Windows apps & games...",
        "manager.select_app": "Select an application",
        "manager.no_app_selected": "No application selected",
        "manager.no_app_hint": "Click 'Install / Add .exe...' or double-click any .exe/.msi file.",
        "manager.profile": "Performance Profile:",
        "manager.runtime": "Wine / Proton:",
        "manager.launch": "Launch",
        "manager.settings": "Wine & Performance Settings",
        "manager.run_in_prefix": "Run .exe / Installer in this Prefix...",
        "manager.open_prefix": "Open Prefix Folder",
        "manager.view_log": "View Last Log",
        "manager.rescan_shortcuts": "Rescan Shortcuts",
        "manager.uninstall": "Uninstall",
        "manager.status_wine": "Wine: {status}",
        "manager.status_proton": "Proton/umu: {status}",
        "manager.status_sandbox": "Sandbox (bwrap): {status}",
        "manager.status_gamemode": "GameMode: {status}",
        "manager.status_gamescope": "Gamescope: {status}",
        "manager.status_mangohud": "MangoHud: {status}",
        "manager.meta_template": (
            "Runner: {runner_kind} - {runtime_desc}  |  Arch: {arch}  |  Sandbox: {sandbox}\n"
            "Executable: {exe}\n"
            "Prefix: {prefix}\n"
            "Menu Shortcuts: {shortcuts}"
        ),
        "manager.op_failed": "Operation Failed",
        "manager.runner_change_title": "Runner Change",
        "manager.profile_runner_change_text": (
            "Applying the '{profile}' profile switches runner from {old} to {new}.\n"
            "Wine and Proton use different prefix internals. Continue?"
        ),
        "manager.runtime_runner_change_text": (
            "Switching runtime changes runner from {old} to {new}.\n"
            "Wine and Proton use different prefix internals. Continue?"
        ),
        "manager.missing_exe_title": "Missing Executable",
        "manager.missing_exe_text": "File not found:\n{path}",
        "manager.run_in_prefix_dialog": "Run .exe or .msi inside {name}'s Prefix",
        "manager.invalid_file_title": "Invalid File",
        "manager.invalid_file_text": "Selected file is not a valid Windows .exe or .msi.",
        "manager.running_in_prefix": "Running {file} inside {name}'s prefix...",
        "manager.log_title": "Last Log - {name}",
        "manager.no_log": "No log recorded yet.",
        "manager.shortcuts_synced_title": "Shortcuts Synced",
        "manager.shortcuts_synced_text": "Synced {count} shortcut(s) into the KDE search menu.",
        "manager.uninstall_title": "Uninstall Application",
        "manager.uninstall_text": "Remove '{name}', its isolated prefix, and all its search menu shortcuts?",
        "manager.add_exe_dialog": "Select Windows .exe or .msi",
        "manager.processing_app": "Processing {name}... syncing menu shortcuts when done.",
        # CLI interactive picker
        "cli.invalid_binary": "exdex-run: not a valid Windows .exe/.msi binary: {path}",
        "cli.pick_exe_title": "Select Main Executable - {name}",
        "cli.pick_exe_prompt": "No Start Menu shortcut was created. Pick the main executable to register:",
        # Auto-dependencies
        "prompt.install_deps": "Install detected dependencies before launch ({deps})",
        "prefs.auto_deps": "Automatic Dependencies:",
        "prefs.auto_deps_ask": "Ask before installing (Recommended)",
        "prefs.auto_deps_safe": "Auto-install safe dependencies (VC++, DirectX, fonts)",
        "prefs.auto_deps_off": "Manual only (Off)",
        "prefs.prefer_bundled": "Prefer app-bundled offline redistributables when available",
        "manager.dependencies": "Dependencies...",
        "manager.dependencies_issues": "Dependencies ({count} issue)...",
        "deps.title": "Dependencies & Diagnostics - {name}",
        "deps.header": "Detected Windows runtime dependencies for {name}:",
        "deps.empty": "No missing or recommended Windows runtime dependencies detected.",
        "deps.warn_no_winetricks": "winetricks is not installed. Install winetricks, cabextract, and unzip to enable automatic runtime installation.",
        "deps.warn_no_cabextract": "cabextract is not installed. Some Microsoft redistributables require cabextract to extract archives.",
        "deps.col_name": "Dependency",
        "deps.col_tier": "Tier",
        "deps.col_source": "Source",
        "deps.col_status": "Status",
        "deps.col_evidence": "Evidence",
        "deps.tier_safe": "Safe",
        "deps.tier_heavy": "Heavy",
        "deps.tier_advisory": "Advisory",
        "deps.status_missing": "Missing",
        "deps.status_installed": "Installed",
        "deps.status_bundled_locally": "Bundled",
        "deps.status_handled_by_proton": "Handled by Proton",
        "deps.status_advisory": "Optional",
        "deps.source_pe_import": "PE Import",
        "deps.source_pe_delay_import": "PE Delay Import",
        "deps.source_pe_clr": ".NET CLR",
        "deps.source_pe_manifest": "PE Manifest",
        "deps.source_runtimeconfig": ".NET Config",
        "deps.source_app_config": "App Config",
        "deps.source_bundled_redist": "Bundled Redist",
        "deps.source_wine_log": "Wine Log",
        "deps.note_dotnet_mono": "Wine Mono handles many .NET Framework apps automatically; install Microsoft .NET only if the app fails.",
        "deps.install_selected": "Install Selected",
        "deps.cancel_install": "Stop",
        "deps.rescan": "Rescan & Diagnose Log",
        "deps.open_winetricks": "Open Winetricks...",
        "deps.close": "Close",
        "deps.installing_item": "Installing {name} ({idx}/{total})...",
        "deps.done_summary": "Finished: {ok} installed, {failed} failed.",
        "deps.none_selected": "Select at least one dependency to install.",
        # Game-focused settings (Discrete GPU, HDR, NTSync status)
        "settings.discrete_gpu": "Use discrete GPU (Laptop PRIME offload)",
        "settings.tooltip_discrete_gpu": "Offload rendering to detected {vendor} discrete GPU.",
        "settings.tooltip_no_discrete_gpu": "No secondary or discrete GPU was detected on this system.",
        "settings.hdr": "Enable HDR (Wayland / Gamescope)",
        "settings.tooltip_hdr": "Enables DXVK/Proton HDR output. Requires KDE Display Settings HDR to be turned on.",
        "settings.tooltip_no_hdr": "HDR requires a Wayland session (KDE Plasma 6) or Gamescope.",
        "prefs.discrete_gpu": "Use discrete GPU by default on hybrid laptops",
        "manager.status_ntsync": "NTSync: {status}",
        "manager.status_dgpu": "dGPU: {vendor}",
        # Flatseal-style sandbox
        "sandbox.profile_label": "Sandbox Profile:",
        "sandbox.profile_off": "Off (No Sandbox)",
        "sandbox.profile_low": "Low (Basic Home Isolation)",
        "sandbox.profile_standard": "Standard (Recommended)",
        "sandbox.profile_maximum": "Maximum (Lockdown / Offline)",
        "sandbox.profile_custom": "Custom",
        "sandbox.short_off": "Off",
        "sandbox.short_low": "Low",
        "sandbox.short_standard": "Standard",
        "sandbox.short_maximum": "Maximum",
        "sandbox.short_custom": "Custom",
        "sandbox.group_system": "Network & System Isolation",
        "sandbox.group_hardware": "Hardware & Peripherals",
        "sandbox.group_proton": "Proton Runtime Confinement",
        "sandbox.group_files": "Filesystem Shares (Flatseal-Style)",
        "sandbox.allow_network": "Allow network / internet access",
        "sandbox.tooltip_network": "Uncheck to block all internet and LAN access (--unshare-net / unshare --net).",
        "sandbox.disable_z_drive": "Disable Z: drive (hide Linux / root from Wine)",
        "sandbox.tooltip_z_drive": "Removes Wine dosdevices/z: and launches apps via C:\\ paths.",
        "sandbox.isolate_home": "Isolate home directory and user folders",
        "sandbox.isolate_namespaces": "Isolate processes, hostname, and drop capabilities",
        "sandbox.private_tmp": "Use private temporary directory (/tmp)",
        "sandbox.isolate_ipc": "Isolate IPC namespace (--unshare-ipc)",
        "sandbox.minimal_dev": "Minimal /dev (expose only allowed devices)",
        "sandbox.display_always": "Display & Window Input (Wayland / X11): Always enabled so apps remain visible and interactive.",
        "sandbox.allow_gpu": "GPU Acceleration (/dev/dri, NVIDIA, NTSync)",
        "sandbox.allow_audio": "Audio (PipeWire / PulseAudio)",
        "sandbox.allow_input": "Gamepads & Raw Input (/dev/input, /dev/hidraw)",
        "sandbox.tooltip_input": "Disable in Maximum mode to prevent raw input sniffing; enable for offline games with controllers.",
        "sandbox.allow_webcam_usb": "Webcam & Raw USB (/dev/video*, /dev/bus/usb)",
        "sandbox.bypass_pv": "Bypass pressure-vessel (use ExdexOS bwrap sandbox directly)",
        "sandbox.tooltip_bypass_pv": "Runs local Proton directly inside ExdexOS bwrap for full /dev, /tmp, and capability lockdown. Disable if an SLR Proton game has missing cutscenes.",
        "sandbox.proton_note_umu": "Proton (umu-run) uses customized pressure-vessel (isolated HOME, PID, RO/RW shares, Z: removal, and unshare --net) unless bypass is enabled.",
        "sandbox.proton_note_wine": "Wine uses ExdexOS bubblewrap (bwrap) directly with full control over every switch above.",
        "sandbox.security_note": "Note: Maximum mode blocks host files, internet, and host processes while keeping display and GPU active. Use a VM (QEMU/KVM) to analyze known live malware.",
        "sandbox.quick_dirs_label": "Quick User Folder Access (Read-Write, off by default):",
        "sandbox.user_dir_downloads": "Downloads",
        "sandbox.user_dir_documents": "Documents",
        "sandbox.user_dir_pictures": "Pictures",
        "sandbox.user_dir_music": "Music",
        "sandbox.user_dir_videos": "Videos",
        "sandbox.col_folder": "Folder Path",
        "sandbox.col_access": "Access",
        "sandbox.mode_ro": "Read-Only",
        "sandbox.mode_rw": "Read-Write",
        "prefs.default_sandbox_profile": "Default Sandbox Profile:",
        "prompt.sandbox_profile": "Sandbox Profile:",
    },
    "tr": {
        # Common
        "common.ok": "Tamam",
        "common.cancel": "İptal",
        "common.yes": "Evet",
        "common.no": "Hayır",
        "common.on": "Açık",
        "common.off": "Kapalı",
        "common.browse": "Gözat...",
        "common.remove_selected": "Seçileni Kaldır",
        "common.missing": "Eksik",
        "common.installed_count": "{count} kurulu",
        "common.ok_zero_local": "Tamam (0 yerel)",
        "common.custom": "Özel",
        "common.system": "Sistem",
        "common.local": "Yerel",
        "common.system_wine": "Sistem Wine",
        "common.auto_value": "Otomatik ({value})",
        "common.auto_system_wine": "Otomatik (Sistem Wine)",
        "common.auto_ge_proton": "Otomatik algıla / GE-Proton",
        "common.file_filter_windows": "Windows Çalıştırılabilirleri (*.exe *.msi);;Tüm Dosyalar (*)",
        # Languages
        "lang.auto": "Otomatik (Sistem)",
        "lang.en": "English",
        "lang.tr": "Türkçe",
        # Profiles
        "profile.desktop": "Masaüstü",
        "profile.gaming": "Oyun",
        "profile.low_spec": "Düşük Sistem",
        "profile.custom": "Özel",
        "profile.desktop_desc": "Masaüstü (Wine - Hızlı ve Hafif)",
        "profile.gaming_desc": "Oyun (Proton / umu-run - DXVK/VKD3D)",
        "profile.low_spec_desc": "Düşük Sistem (Wine - Hafif)",
        # Runtime widgets
        "runtime.wine_prefix": "Wine: {label}",
        "runtime.proton_prefix": "Proton: {label}",
        "runtime.tooltip_auto_uses": "{label} kullanılır ({path})",
        "runtime.tooltip_browse_proton": "Özel bir Proton kurulum klasörü seçin",
        "runtime.tooltip_browse_wine": "Özel bir Wine çalıştırılabilir dosyası seçin",
        "runtime.dialog_browse_proton": "Proton Kurulum Klasörü Seç",
        "runtime.dialog_browse_wine": "Wine Çalıştırılabilir Dosyası Seç",
        "runtime.path_selected": "Yol: {path}",
        "runtime.path_auto": "Otomatik yol: {path}",
        "runtime.hint_no_proton": "Yerel Proton bulunamadı (umu-run GE-Proton indirebilir)",
        "runtime.hint_system_wine": "PATH üzerindeki sistem Wine kullanılır",
        "runtime.tooltip_install_umu": "Proton kullanmak için umu-run kurun",
        "runtime.tooltip_path_install_umu": "{path} (Proton kullanmak için umu-run kurun)",
        # Proton download confirmation
        "proton_dl.title": "Proton Çalışma Zamanı Gerekli",
        "proton_dl.text": "umu-run için yerel Proton kurulumu bulunamadı.",
        "proton_dl.info": (
            "umu-run ilk çalıştırmada GE-Proton'u (~400 MB) otomatik indirebilir "
            "ya da şimdilik sistem Wine ile devam edebilirsiniz."
        ),
        "proton_dl.download_btn": "GE-Proton İndir",
        "proton_dl.wine_btn": "Bunun Yerine Wine Kullan",
        # Prompt dialog
        "prompt.title": "ExdexOS - Windows Uygulaması Çalıştır",
        "prompt.app_name": "Uygulama Adı:",
        "prompt.target_prefix": "Hedef Prefix:",
        "prompt.new_prefix": "Yeni yalıtılmış prefix oluştur",
        "prompt.existing_prefix": "Mevcut prefix: {name} ({id})",
        "prompt.profile": "Performans Profili:",
        "prompt.runtime": "Wine / Proton:",
        "prompt.add_menu": "KDE arama menüsüne ekle",
        "prompt.sandbox": "Dosya sistemi yalıtımını etkinleştir (Sandbox)",
        "prompt.auto_install": "Algılanan kurulum dosyalarını bir dahaki sefere otomatik kur",
        "prompt.configure": "Yapılandır...",
        "prompt.run_temp": "Tek Seferlik Çalıştır (Geçici)",
        "prompt.install": "Sisteme Kur",
        "prompt.badge_installer": "Windows Kurulum Dosyası Algılandı{fw}",
        "prompt.badge_application": "Windows Uygulaması ({arch})",
        "prompt.badge_executable": "Windows Çalıştırılabilir Dosyası ({arch})",
        # Preferences dialog
        "prefs.title": "ExdexOS Çalıştırıcı Tercihleri",
        "prefs.language": "Dil:",
        "prefs.auto_install": "Algılanan Windows kurulum dosyalarını sormadan otomatik kur",
        "prefs.auto_pin": "Taşınabilir uygulamaları otomatik olarak arama menüsüne sabitle",
        "prefs.sandbox": "Yeni uygulamalar için dosya sistemi yalıtımını varsayılan yap",
        "prefs.desktop_runner": "Varsayılan Masaüstü Çalıştırıcısı:",
        "prefs.game_runner": "Varsayılan Oyun Çalıştırıcısı:",
        "prefs.wine_recommended": "Wine (Önerilen)",
        "prefs.proton_umu": "umu-run ile Proton",
        "prefs.proton_umu_recommended": "umu-run ile Proton (Önerilen)",
        "prefs.wine": "Wine",
        "prefs.default_wine": "Varsayılan Wine Sürümü:",
        "prefs.default_proton": "Varsayılan Proton Sürümü:",
        # Settings dialog
        "settings.title": "Ayarlar - {name}",
        "settings.tab_general": "Genel ve Profil",
        "settings.tab_wine": "Wine / Proton",
        "settings.tab_gaming": "Oyun ve Performans",
        "settings.tab_overrides": "Geçersiz Kılmalar ve Ortam",
        "settings.tab_sandbox": "Yalıtım ve Sandbox",
        "settings.app_name": "Uygulama Adı:",
        "settings.exe_path": "Çalıştırılabilir Dosya Yolu:",
        "settings.working_dir": "Çalışma Klasörü:",
        "settings.extra_args": "Ek Parametreler:",
        "settings.profile": "Performans Profili:",
        "settings.runner": "Çalıştırıcı:",
        "settings.runner_wine": "Wine (Hafif)",
        "settings.runner_umu": "umu-run ile Proton (Oyun)",
        "settings.tooltip_no_umu": "umu-run kurulu değil; Wine kullanılacak.",
        "settings.wine_version": "Wine Sürümü:",
        "settings.proton_version": "Proton Sürümü:",
        "settings.win_version": "Windows Sürümü:",
        "settings.arch": "Mimari:",
        "settings.tooltip_arch_locked": "Wine mimarisi prefix oluşturulduktan sonra değiştirilemez.",
        "settings.virtual_desktop": "Sanal Masaüstü:",
        "settings.virtual_desktop_placeholder": "ör. 1920x1080 (devre dışı bırakmak için boş bırakın)",
        "settings.dxvk": "DXVK Etkinleştir (DirectX 9/10/11)",
        "settings.vkd3d": "VKD3D-Proton Etkinleştir (DirectX 12)",
        "settings.esync": "Esync Etkinleştir",
        "settings.fsync": "Fsync Etkinleştir",
        "settings.ntsync": "NTSync Etkinleştir",
        "settings.tooltip_no_ntsync": "/dev/ntsync bu çekirdekte kullanılamıyor (linux-zen >= 6.14 veya modprobe ntsync gerekir).",
        "settings.open_winecfg": "winecfg Aç",
        "settings.open_winetricks": "winetricks Aç",
        "settings.tooltip_need_prefix_winecfg": "winecfg çalıştırmadan önce prefix oluşturun veya kurulum yapın.",
        "settings.tooltip_need_prefix_winetricks": "winetricks çalıştırmadan önce prefix oluşturun veya kurulum yapın.",
        "settings.tooltip_install_winetricks": "Bu düğmeyi etkinleştirmek için winetricks kurun.",
        "settings.gamemode": "Feral GameMode Etkinleştir (gamemoderun)",
        "settings.tooltip_install_gamemode": "GameMode için gamemode paketini kurun.",
        "settings.gamescope": "Gamescope Mikro-Bileştiriciyi Etkinleştir",
        "settings.tooltip_install_gamescope": "Gamescope için gamescope paketini kurun.",
        "settings.gamescope_flags": "Gamescope Parametreleri:",
        "settings.mangohud": "MangoHud Performans Göstergesini Etkinleştir",
        "settings.tooltip_install_mangohud": "MangoHud için mangohud paketini kurun.",
        "settings.dll_header": "DLL Geçersiz Kılmaları (ör. d3d11 -> n,b):",
        "settings.dll_col_name": "DLL Adı",
        "settings.dll_col_mode": "Mod (n,b / b / n / d)",
        "settings.add_dll": "DLL Geçersiz Kılma Ekle",
        "settings.env_header": "Özel Ortam Değişkenleri:",
        "settings.env_col_var": "Değişken",
        "settings.env_col_val": "Değer",
        "settings.add_env": "Ortam Değişkeni Ekle",
        "settings.sandbox_info": (
            "Wine uygulamaları, yalıtılmış HOME ve salt okunur sistem erişimiyle bubblewrap (bwrap) içinde çalışır. "
            "Proton/umu uygulamaları, yalıtılmış HOME ve prefix içi kullanıcı klasörleriyle pressure-vessel içinde çalışır."
        ),
        "settings.sandbox_extra_label": "Bu Uygulamanın Erişebileceği Ek Sistem Klasörleri:",
        "settings.add_folder": "Klasör Ekle...",
        "settings.select_folder_title": "Paylaşılacak Klasörü Seç",
        "settings.tooltip_switch_wine": "Wine sürümü seçmek için Çalıştırıcıyı Wine olarak değiştirin.",
        "settings.tooltip_switch_proton": "Proton sürümü seçmek için Çalıştırıcıyı umu-run ile Proton olarak değiştirin.",
        "settings.tooltip_dxvk_proton": "Proton üzerinden yönetilir (PROTON_USE_WINED3D).",
        "settings.tooltip_vkd3d_proton": "Proton üzerinden yönetilir (PROTON_NO_D3D12).",
        "settings.tooltip_install_dxvk": "dxvk-bin kurun veya çalıştırıcıyı Proton (umu-run) olarak değiştirin.",
        "settings.tooltip_install_vkd3d": "vkd3d-proton-bin kurun veya çalıştırıcıyı Proton (umu-run) olarak değiştirin.",
        "settings.launch_failed_title": "Başlatma Başarısız",
        "settings.launch_failed_text": "{tool} başlatılamadı: {error}",
        "settings.runner_changed_title": "Çalıştırıcı Değiştirildi",
        "settings.runner_changed_text": "Çalıştırıcı {old} yerine {new} olarak değiştiriliyor.",
        "settings.runner_changed_info": (
            "Wine ve Proton farklı prefix yapıları kullanır (users/<user> ve users/steamuser). "
            "drive_c yerinde kalsın mı yoksa prefix sıfırlansın mı?"
        ),
        "settings.switch_inplace": "Yerinde Değiştir",
        "settings.reset_prefix": "Prefix'i Sıfırla",
        # Manager window
        "manager.title": "ExdexOS Uygulama Yöneticisi",
        "manager.toolbar_add": "Kur / .exe Ekle...",
        "manager.toolbar_prefs": "Genel Tercihler",
        "manager.toolbar_refresh": "Çalışma Zamanlarını Yenile",
        "manager.search_placeholder": "Kurulu Windows uygulamaları ve oyunlarında ara...",
        "manager.select_app": "Bir uygulama seçin",
        "manager.no_app_selected": "Uygulama seçilmedi",
        "manager.no_app_hint": "'Kur / .exe Ekle...' düğmesine tıklayın veya herhangi bir .exe/.msi dosyasına çift tıklayın.",
        "manager.profile": "Performans Profili:",
        "manager.runtime": "Wine / Proton:",
        "manager.launch": "Başlat",
        "manager.settings": "Wine ve Performans Ayarları",
        "manager.run_in_prefix": "Bu Prefix İçinde .exe / Kurulum Çalıştır...",
        "manager.open_prefix": "Prefix Klasörünü Aç",
        "manager.view_log": "Son Günlüğü Gör",
        "manager.rescan_shortcuts": "Kısayolları Yeniden Tara",
        "manager.uninstall": "Kaldır",
        "manager.status_wine": "Wine: {status}",
        "manager.status_proton": "Proton/umu: {status}",
        "manager.status_sandbox": "Sandbox (bwrap): {status}",
        "manager.status_gamemode": "GameMode: {status}",
        "manager.status_gamescope": "Gamescope: {status}",
        "manager.status_mangohud": "MangoHud: {status}",
        "manager.meta_template": (
            "Çalıştırıcı: {runner_kind} - {runtime_desc}  |  Mimari: {arch}  |  Sandbox: {sandbox}\n"
            "Çalıştırılabilir: {exe}\n"
            "Prefix: {prefix}\n"
            "Menü Kısayolları: {shortcuts}"
        ),
        "manager.op_failed": "İşlem Başarısız",
        "manager.runner_change_title": "Çalıştırıcı Değişikliği",
        "manager.profile_runner_change_text": (
            "'{profile}' profilini uygulamak çalıştırıcıyı {old} yerine {new} yapar.\n"
            "Wine ve Proton farklı prefix yapıları kullanır. Devam edilsin mi?"
        ),
        "manager.runtime_runner_change_text": (
            "Çalışma zamanını değiştirmek çalıştırıcıyı {old} yerine {new} yapar.\n"
            "Wine ve Proton farklı prefix yapıları kullanır. Devam edilsin mi?"
        ),
        "manager.missing_exe_title": "Çalıştırılabilir Bulunamadı",
        "manager.missing_exe_text": "Dosya bulunamadı:\n{path}",
        "manager.run_in_prefix_dialog": "{name} Prefix'i İçinde .exe veya .msi Çalıştır",
        "manager.invalid_file_title": "Geçersiz Dosya",
        "manager.invalid_file_text": "Seçilen dosya geçerli bir Windows .exe veya .msi dosyası değil.",
        "manager.running_in_prefix": "{file}, {name} prefix'i içinde çalıştırılıyor...",
        "manager.log_title": "Son Günlük - {name}",
        "manager.no_log": "Henüz günlük kaydı yok.",
        "manager.shortcuts_synced_title": "Kısayollar Eşitlendi",
        "manager.shortcuts_synced_text": "KDE arama menüsüne {count} kısayol eşitlendi.",
        "manager.uninstall_title": "Uygulamayı Kaldır",
        "manager.uninstall_text": "'{name}', yalıtılmış prefix'i ve tüm arama menüsü kısayolları kaldırılsın mı?",
        "manager.add_exe_dialog": "Windows .exe veya .msi Seç",
        "manager.processing_app": "{name} işleniyor... bitince menü kısayolları eşitlenecek.",
        # CLI interactive picker
        "cli.invalid_binary": "exdex-run: geçerli bir Windows .exe/.msi dosyası değil: {path}",
        "cli.pick_exe_title": "Ana Çalıştırılabilir Seç - {name}",
        "cli.pick_exe_prompt": "Başlat Menüsü kısayolu oluşturulmadı. Kaydedilecek ana çalıştırılabilir dosyayı seçin:",
        # Auto-dependencies
        "prompt.install_deps": "Başlatmadan önce algılanan bağımlılıkları kur ({deps})",
        "prefs.auto_deps": "Otomatik Bağımlılıklar:",
        "prefs.auto_deps_ask": "Kurmadan önce sor (Önerilen)",
        "prefs.auto_deps_safe": "Güvenli bağımlılıkları otomatik kur (VC++, DirectX, yazı tipleri)",
        "prefs.auto_deps_off": "Yalnızca manuel (Kapalı)",
        "prefs.prefer_bundled": "Varsa uygulamanın içindeki çevrimdışı kurulumları tercih et",
        "manager.dependencies": "Bağımlılıklar...",
        "manager.dependencies_issues": "Bağımlılıklar ({count} sorun)...",
        "deps.title": "Bağımlılıklar ve Tanılama - {name}",
        "deps.header": "{name} için algılanan Windows çalışma zamanı bağımlılıkları:",
        "deps.empty": "Eksik veya önerilen Windows çalışma zamanı bağımlılığı algılanmadı.",
        "deps.warn_no_winetricks": "winetricks kurulu değil. Otomatik bağımlılık kurulumu için winetricks, cabextract ve unzip paketlerini kurun.",
        "deps.warn_no_cabextract": "cabextract kurulu değil. Bazı Microsoft paketleri arşiv açmak için cabextract gerektirir.",
        "deps.col_name": "Bağımlılık",
        "deps.col_tier": "Seviye",
        "deps.col_source": "Kaynak",
        "deps.col_status": "Durum",
        "deps.col_evidence": "Kanıt",
        "deps.tier_safe": "Güvenli",
        "deps.tier_heavy": "Ağır",
        "deps.tier_advisory": "Öneri",
        "deps.status_missing": "Eksik",
        "deps.status_installed": "Kurulu",
        "deps.status_bundled_locally": "Uygulama İçi",
        "deps.status_handled_by_proton": "Proton Tarafından Sağlanır",
        "deps.status_advisory": "İsteğe Bağlı",
        "deps.source_pe_import": "PE İçe Aktarma",
        "deps.source_pe_delay_import": "PE Gecikmeli İçe Aktarma",
        "deps.source_pe_clr": ".NET CLR",
        "deps.source_pe_manifest": "PE Bildirimi",
        "deps.source_runtimeconfig": ".NET Yapılandırması",
        "deps.source_app_config": "Uygulama Yapılandırması",
        "deps.source_bundled_redist": "Paket İçi Kurulum",
        "deps.source_wine_log": "Wine Günlüğü",
        "deps.note_dotnet_mono": "Wine Mono birçok .NET Framework uygulamasını otomatik çalıştırır; Microsoft .NET'i yalnızca uygulama hata verirse kurun.",
        "deps.install_selected": "Seçilenleri Kur",
        "deps.cancel_install": "Durdur",
        "deps.rescan": "Yeniden Tara ve Günlüğü Tanıla",
        "deps.open_winetricks": "Winetricks Aç...",
        "deps.close": "Kapat",
        "deps.installing_item": "{name} kuruluyor ({idx}/{total})...",
        "deps.done_summary": "Tamamlandı: {ok} kuruldu, {failed} başarısız.",
        "deps.none_selected": "Kurmak için en az bir bağımlılık seçin.",
        # Game-focused settings (Discrete GPU, HDR, NTSync status)
        "settings.discrete_gpu": "Harici GPU kullan (Dizüstü PRIME)",
        "settings.tooltip_discrete_gpu": "Grafik işlemesini algılanan {vendor} harici GPU üzerine yönlendirir.",
        "settings.tooltip_no_discrete_gpu": "Bu sistemde ikincil veya harici GPU algılanmadı.",
        "settings.hdr": "HDR Etkinleştir (Wayland / Gamescope)",
        "settings.tooltip_hdr": "DXVK/Proton HDR çıkışını açar. KDE Ekran Ayarları üzerinden HDR açık olmalıdır.",
        "settings.tooltip_no_hdr": "HDR için Wayland oturumu (KDE Plasma 6) veya Gamescope gerekir.",
        "prefs.discrete_gpu": "Hibrit dizüstü bilgisayarlarda varsayılan olarak harici GPU kullan",
        "manager.status_ntsync": "NTSync: {status}",
        "manager.status_dgpu": "dGPU: {vendor}",
        # Flatseal-style sandbox
        "sandbox.profile_label": "Sandbox Profili:",
        "sandbox.profile_off": "Kapalı (Sandbox Yok)",
        "sandbox.profile_low": "Düşük (Temel Ev Klasörü Yalıtımı)",
        "sandbox.profile_standard": "Standart (Önerilen)",
        "sandbox.profile_maximum": "Maksimum (Tam Kilit / Çevrimdışı)",
        "sandbox.profile_custom": "Özel",
        "sandbox.short_off": "Kapalı",
        "sandbox.short_low": "Düşük",
        "sandbox.short_standard": "Standart",
        "sandbox.short_maximum": "Maksimum",
        "sandbox.short_custom": "Özel",
        "sandbox.group_system": "Ağ ve Sistem Yalıtımı",
        "sandbox.group_hardware": "Donanım ve Çevre Birimleri",
        "sandbox.group_proton": "Proton Çalışma Zamanı Kısıtlaması",
        "sandbox.group_files": "Dosya Sistemi Paylaşımları (Flatseal Tarzı)",
        "sandbox.allow_network": "Ağ / internet erişimine izin ver",
        "sandbox.tooltip_network": "Tüm internet ve yerel ağ erişimini kesmek için işareti kaldırın (--unshare-net / unshare --net).",
        "sandbox.disable_z_drive": "Z: sürücüsünü devre dışı bırak (Linux / kök dizinini gizle)",
        "sandbox.tooltip_z_drive": "Wine dosdevices/z: bağlantısını kaldırır ve uygulamaları C:\\ yollarıyla başlatır.",
        "sandbox.isolate_home": "Ev klasörünü ve kullanıcı klasörlerini yalıt",
        "sandbox.isolate_namespaces": "Süreçleri, makine adını yalıt ve yetkileri düşür",
        "sandbox.private_tmp": "Özel geçici dizin kullan (/tmp)",
        "sandbox.isolate_ipc": "IPC ad alanını yalıt (--unshare-ipc)",
        "sandbox.minimal_dev": "Minimal /dev (yalnızca izinli aygıtları göster)",
        "sandbox.display_always": "Ekran ve Pencere Girişi (Wayland / X11): Uygulamaların görünür ve etkileşimli kalması için her zaman açık.",
        "sandbox.allow_gpu": "GPU Hızlandırma (/dev/dri, NVIDIA, NTSync)",
        "sandbox.allow_audio": "Ses (PipeWire / PulseAudio)",
        "sandbox.allow_input": "Oyun Kumandaları ve Ham Giriş (/dev/input, /dev/hidraw)",
        "sandbox.tooltip_input": "Ham giriş dinlemeyi önlemek için Maksimum modda kapalıdır; çevrimdışı kumandalı oyunlar için açabilirsiniz.",
        "sandbox.allow_webcam_usb": "Kamera ve Ham USB (/dev/video*, /dev/bus/usb)",
        "sandbox.bypass_pv": "pressure-vessel atla (doğrudan ExdexOS bwrap sandbox kullan)",
        "sandbox.tooltip_bypass_pv": "Tam /dev, /tmp ve yetki kilidi için yerel Proton'u doğrudan ExdexOS bwrap içinde çalıştırır. SLR Proton oyunlarında ara sahne sorunu olursa kapatın.",
        "sandbox.proton_note_umu": "Proton (umu-run), atlama açık değilse özelleştirilmiş pressure-vessel kullanır (yalıtılmış HOME, PID, RO/RW paylaşım, Z: kaldırma ve unshare --net).",
        "sandbox.proton_note_wine": "Wine, yukarıdaki tüm anahtarlar üzerinde tam kontrolle doğrudan ExdexOS bubblewrap (bwrap) kullanır.",
        "sandbox.security_note": "Not: Maksimum mod, ekran ve GPU'yu açık tutarken sistem dosyalarını, interneti ve süreçleri engeller. Bilinen canlı zararlı yazılım analizi için sanal makine (QEMU/KVM) kullanın.",
        "sandbox.quick_dirs_label": "Hızlı Kullanıcı Klasörü Erişimi (Okuma-Yazma, varsayılan kapalı):",
        "sandbox.user_dir_downloads": "İndirilenler",
        "sandbox.user_dir_documents": "Belgeler",
        "sandbox.user_dir_pictures": "Resimler",
        "sandbox.user_dir_music": "Müzik",
        "sandbox.user_dir_videos": "Videolar",
        "sandbox.col_folder": "Klasör Yolu",
        "sandbox.col_access": "Erişim",
        "sandbox.mode_ro": "Salt Okunur",
        "sandbox.mode_rw": "Okuma-Yazma",
        "prefs.default_sandbox_profile": "Varsayılan Sandbox Profili:",
        "prompt.sandbox_profile": "Sandbox Profili:",
    },
}

_SOURCE_KEY_MAP: dict[str, str] = {
    "System": "common.system",
    "Custom": "common.custom",
    "Local": "common.local",
}

_configured_language: str = "auto"


def detect_system_language(env: Mapping[str, str] | None = None) -> str:
    """Detect the active UI language (``"tr"`` or ``"en"``) from system locale."""
    source = os.environ if env is None else env
    for var in ("LC_ALL", "LC_MESSAGES", "LANGUAGE", "LANG"):
        raw = source.get(var, "").strip()
        if not raw:
            continue
        first = raw.split(":")[0].strip().lower()
        if first.startswith("tr"):
            return "tr"
        if first and first not in ("c", "posix"):
            return "en"

    if env is None:
        try:
            loc, _ = locale.getlocale()
            if loc and loc.lower().startswith("tr"):
                return "tr"
        except ValueError:
            pass
    return "en"


def set_language(lang: str | None) -> str:
    """Configure the active UI language (``"auto"``, ``"en"``, or ``"tr"``)."""
    global _configured_language
    normalized = (lang or "auto").strip().lower()
    if normalized.startswith("tr"):
        _configured_language = "tr"
    elif normalized.startswith("en"):
        _configured_language = "en"
    else:
        _configured_language = "auto"
    return get_language()


def get_configured_language() -> str:
    """Return the configured language setting (``"auto"``, ``"en"``, or ``"tr"``)."""
    return _configured_language


def get_language() -> str:
    """Return the resolved active language code (``"en"`` or ``"tr"``)."""
    if _configured_language in SUPPORTED_LANGUAGES:
        return _configured_language
    return detect_system_language()


def t(key: str, **kwargs: Any) -> str:
    """Translate *key* into the active language with optional ``str.format`` interpolation."""
    lang = get_language()
    template = _TRANSLATIONS.get(lang, _TRANSLATIONS["en"]).get(
        key, _TRANSLATIONS["en"].get(key, key)
    )
    if kwargs:
        return template.format(**kwargs)
    return template


def translate_profile(profile: str) -> str:
    """Return the localized display label for a profile identifier."""
    key = f"profile.{profile}"
    if key in _TRANSLATIONS["en"]:
        return t(key)
    return profile.replace("_", " ").title()


def translate_sandbox_profile(profile: str) -> str:
    """Return the short localized label for a sandbox profile identifier."""
    key = f"sandbox.short_{profile}"
    if key in _TRANSLATIONS["en"]:
        return t(key)
    return profile.replace("_", " ").title()


def translate_source(source: str) -> str:
    """Translate generic runtime source tags (System/Custom/Local) while keeping brand names."""
    key = _SOURCE_KEY_MAP.get(source)
    if key:
        return t(key)
    return source


def format_runtime_label(name: str, source: str = "") -> str:
    """Format a runtime name and optional localized source tag."""
    if source:
        return f"{name} [{translate_source(source)}]"
    return name
