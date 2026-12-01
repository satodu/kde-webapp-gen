import os

APP_NAME: str = "KDE Webapp Manager"
APP_VERSION: str = "1.3.5"
APP_AUTHOR: str = "satodu"
APP_AUTHOR_URL: str = "https://github.com/satodu"
APP_REPO_URL: str = "https://github.com/satodu/kde-webapp-gen"

APPLICATIONS_DIR: str = os.path.expanduser("~/.local/share/applications/")
ICONS_DIR: str = os.path.expanduser("~/.local/share/icons/")
# Stored value meaning "no icon chosen"; launchers then get a copy of the app logo.
NO_ICON: str = "applications-internet"
DEFAULT_ICON_SOURCE: str = os.path.join(os.path.dirname(os.path.abspath(__file__)), "default-icon.png")
DEFAULT_ICON_PATH: str = os.path.join(ICONS_DIR, "kde-webapp-manager-default.png")
DEFAULT_USER_DATA_BASE: str = os.path.expanduser("~/.config/webapps/")

# Chromium flag that fixes a black screen on DRM video players (e.g. Netflix) on some GPU/Wayland setups.
VIDEO_FIX_FLAG = "--disable-gpu-compositing"
