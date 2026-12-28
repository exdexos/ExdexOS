// Plasma calls this layout for a fresh desktop. Preserve any existing panel.
if (panels().length === 0) {
    const screens = desktopsForActivity(currentActivity());
    for (const desktop of screens) {
        desktop.wallpaperPlugin = "org.kde.image";
        desktop.currentConfigGroup = ["Wallpaper", "org.kde.image", "General"];
        desktop.writeConfig("Image", "file:///usr/share/wallpapers/ExdexNight/night.png");
    }

    const panel = new Panel();
    panel.location = "bottom";
    panel.height = 40;
    panel.floating = false;
    panel.opacity = "opaque";
    panel.addWidget("org.kde.plasma.panelspacer");
    panel.addWidget("org.kde.plasma.kickoff");
    panel.addWidget("org.kde.plasma.pager");
    const tasks = panel.addWidget("org.kde.plasma.icontasks");
    tasks.currentConfigGroup = ["General"];
    tasks.writeConfig("launchers", [
        "applications:org.kde.dolphin.desktop",
        "applications:brave-browser.desktop",
        "applications:exdex-manager.desktop",
        "applications:org.kde.konsole.desktop"
    ]);
    panel.addWidget("org.kde.plasma.panelspacer");
    panel.addWidget("org.kde.plasma.systemtray");
    const clock = panel.addWidget("org.kde.plasma.digitalclock");
    clock.currentConfigGroup = ["Appearance"];
    clock.writeConfig("showDate", true);
    clock.writeConfig("dateDisplayFormat", "BesideTime");
    panel.addWidget("org.kde.plasma.lock_logout");
}
