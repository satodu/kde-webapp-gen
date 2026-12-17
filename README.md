# KDE Webapp Manager

<p align="center">
  <img src="images/kde-webapp-gen-icon-logo.png" width="128" height="128" alt="KDE Webapp Manager Logo" />
</p>

> [!NOTE]
> This is not an official KDE project. The name is only to indicate that it works specifically on the KDE Plasma desktop environment.

A native, high-fidelity **Qt6 (PyQt6)** utility designed for the **KDE Plasma** desktop environment. It allows you to easily generate, edit, list, and delete custom desktop shortcuts for web applications (like WhatsApp, Netflix, Gemini, Monday, etc.) using Chromium-based browsers (both native and Flatpak installations of Chrome, Brave, Edge, Vivaldi, Chromium).

It features isolated browser profiles, custom window dimensions, rounded custom icons, and automatic Wayland/X11 window task grouping via KWin.


## Documentation

**[satodu.github.io/kde-webapp-gen](https://satodu.github.io/kde-webapp-gen)**: installation, usage, Floorp webapps and troubleshooting, in [English](https://satodu.github.io/kde-webapp-gen/?lang=en), [Português](https://satodu.github.io/kde-webapp-gen/?lang=pt) and [Español](https://satodu.github.io/kde-webapp-gen/?lang=es).

If this project is useful to you, consider [giving it a star on GitHub](https://github.com/satodu/kde-webapp-gen).

![KDE Webapp Manager Screenshot](images/screenshot.png)

### Demonstration

[Watch the demonstration video](assets/screen_video.webm)

---

## Features

- **Native Qt6 Dark Theme:** Adapts automatically to modern KDE dark styles with clean layout margins, borders, and shadows.
- **Browser Auto-Detection:** Automatically scans the system for installed Chromium-based browsers (both native and Flatpak) supporting the `--app` flag (Google Chrome, Brave Browser, Microsoft Edge, Vivaldi, Chromium).
- **Smart Legacy Scanner:** Automatically imports and parses manual webapp shortcuts (e.g., created using `kmenuedit`) that run via `--app=`, letting you upgrade and edit them seamlessly.
- **Floorp Webapps:** Creates launchers for webapps already installed in [Floorp](https://floorp.app) (native or Flatpak). Enable Web Apps in the Floorp Hub, install the site as a webapp in Floorp, then pick Floorp as the browser and select the webapp. Firefox itself has no app mode and is not supported.
- **Isolated Profile Management:** Runs each webapp under a separate, dedicated browser profile (`--user-data-dir`) so you don't share cookies, sessions, or caches with your main browser windows.
- **Profile Migration Tool:** Automatically detects and migrates session directories previously created inside literal `/home/user/$HOME` folders (due to lack of shell expansion in manual shortcut launchers), keeping your logins intact and your home directory clean.
- **Black Video Fix (Netflix & DRM players):** Per-webapp checkbox that adds `--disable-gpu-compositing` to the launch command. Enable it when a streaming app plays audio but shows a black screen, which happens with some graphics drivers (notably NVIDIA on Wayland) and protected video. Only GPU compositing is turned off; video decoding stays on the GPU. Leave it off for other sites.
- **Import / Export (JSON):** Back up or move your webapps between machines through a human-readable `.json` file, picking exactly which webapps to export and import. Custom icons are embedded, profile paths are regenerated on the target machine, and name conflicts can be renamed, overwritten, or skipped.
- **Integrated Dimensions Editor:** Custom QSpinBox styling with nested up/down arrows and CSS controls for a clean numeric entry.
- **Wayland Window Rules (KWin Integration):** 
  - Automatically generates and registers KWin window rules inside `~/.config/kwinrulesrc` when saving a webapp.
  - Dynamically calculates the Wayland App ID / WM_CLASS used by Chromium (e.g. `chrome-web.whatsapp.com__-Default`).
  - Forces the window manager to map the window directly to your custom `.desktop` launcher.
  - **Result:** Custom webapp icons display perfectly on your Task Manager / Dock, and windows are grouped separately from your normal browser instances!
  - Reloads KWin rules instantly on save/delete via DBus (`qdbus` / `dbus-send`) without needing to restart Plasma.

---

## Installation

### Arch Linux (AUR)
If you are running Arch Linux or any of its derivatives (such as Manjaro or EndeavourOS), you can install the package directly from the AUR using your favorite helper (like `yay` or `paru`):
```bash
# Using yay
yay -S kde-webapp-manager-git

# Using paru
paru -S kde-webapp-manager-git
```

### Other Distributions (Manual Install)

1. **Install Prerequisites:**
   Ensure you have Python 3 and PyQt6 installed on your system:
   ```bash
   # Ubuntu / Debian
   sudo apt install python3-pyqt6
   
   # Fedora
   sudo dnf install python3-pyqt6
   ```

2. **Clone and Install:**
   ```bash
   git clone https://github.com/satodu/kde-webapp-gen.git
   cd kde-webapp-gen
   ./install.sh
   ```

---

## How to Run

After running the installer:
- **KDE Application Menu (K-Menu):** Simply search for **"Webapp Manager"** and click to open.
- **Terminal:** You can launch the manager from anywhere by running:
  ```bash
  kde-webapp-manager
  ```

---

## File Paths & Architecture

- **Manager Executable:** Installed to `~/.local/bin/kde-webapp-manager`.
- **Manager Menu Launcher:** Installed to `~/.local/share/applications/kde-webapp-manager.desktop`.
- **Created Webapps Location:** Stored as `~/.local/share/applications/webapp_*.desktop`.
- **Custom Icons Cache:** Copied locally to `~/.local/share/icons/webapp_*` to prevent path breaking.
- **KWin Rules Location:** Updated in `~/.config/kwinrulesrc`.

---

## License

This project is open-source and available under the MIT License.

---

## Releasing (maintainers)

```bash
packaging/release.sh 1.3.4
```

This runs the tests, bumps `APP_VERSION`, commits, tags and pushes, then updates the AUR package. The pushed tag triggers `.github/workflows/release.yml`, which builds the AppImage and attaches it to the GitHub release.

- Build the AppImage locally: `packaging/appimage/build.sh`
- Publish only to the AUR: `packaging/aur/publish.sh [VERSION]`
- The AUR step runs locally on purpose: only the maintainer's SSH key can push to it.
