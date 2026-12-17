import os
import re
from typing import Tuple, Optional
from webapp_manager import floorp
from webapp_manager.constants import APPLICATIONS_DIR, DEFAULT_USER_DATA_BASE, NO_ICON, VIDEO_FIX_FLAG

class WebappMemento:
    def __init__(
        self,
        name: str,
        url: str,
        browser: str,
        width: int,
        height: int,
        user_data_dir: str,
        wm_class: str,
        icon: str,
        isolated_profile: bool = True,
        profile_directory: str = "",
        video_fix: bool = False,
        ssb_id: str = ""
    ) -> None:
        self.ssb_id = ssb_id
        self.name = name
        self.url = url
        self.browser = browser
        self.width = width
        self.height = height
        self.user_data_dir = user_data_dir
        self.wm_class = wm_class
        self.icon = icon
        self.isolated_profile = isolated_profile
        self.profile_directory = profile_directory
        self.video_fix = video_fix

class Webapp:
    def __init__(
        self,
        name: str,
        url: str,
        browser: str,
        width: int = 1024,
        height: int = 768,
        user_data_dir: str = "",
        wm_class: str = "",
        icon: str = "",
        filepath: str = "",
        isolated_profile: bool = True,
        profile_directory: str = "",
        video_fix: bool = False,
        ssb_id: str = ""
    ) -> None:
        # Id of the webapp installed in Floorp. For those, user_data_dir is the Floorp profile.
        self.ssb_id = ssb_id.strip()
        self.name = name.strip()
        self.url = url.strip()
        self.browser = browser.strip()
        self.width = width
        self.height = height
        self.isolated_profile = isolated_profile
        # Browser profile folder pinned for shared-profile webapps (e.g. "Profile 1").
        self.profile_directory = profile_directory.strip()
        # Black-video workaround: turns off GPU compositing so DRM players (Netflix) render.
        self.video_fix = video_fix
        
        # Heuristics for default values if not supplied
        self.user_data_dir = user_data_dir.strip() if user_data_dir else self.generate_default_user_data_dir()
        self.wm_class = wm_class.strip() if wm_class else self.get_slug()
        self.filepath = filepath.strip() if filepath else self.generate_default_filepath()
        self.icon = icon.strip() if icon else NO_ICON
        
        # Baseline memento to track unsaved edits/drafts
        self._saved_memento: Optional[WebappMemento] = None

    def get_slug(self) -> str:
        """Generates a clean slug from the app name (e.g. 'WhatsApp' -> 'whatsapp')."""
        return re.sub(r'[^a-zA-Z0-9]', '_', self.name.lower())

    def generate_default_user_data_dir(self) -> str:
        """Calculates default user data directory path based on flatpak or native browser runtime."""
        slug = self.get_slug()
        if not slug:
            return ""
            
        if "flatpak run" in self.browser:
            parts = self.browser.split()
            if len(parts) >= 3:
                app_id = parts[2]
            else:
                app_id = "com.unknown.Browser"
            return os.path.expanduser(f"~/.var/app/{app_id}/config/webapps/{slug}")
        else:
            return os.path.join(DEFAULT_USER_DATA_BASE, slug)

    def generate_default_filepath(self) -> str:
        """Calculates default .desktop file path."""
        slug = self.get_slug()
        return os.path.join(APPLICATIONS_DIR, f"webapp_{slug}.desktop")

    def get_browser_prefixes(self) -> Tuple[str, str]:
        """Detects the prefix of the executable and sub-prefix for KWin/WM_CLASS."""
        main_prefix = "chrome"
        sub_prefix = "chrome"
        cmd_lower = self.browser.lower()
        
        if "com.brave.browser" in cmd_lower:
            main_prefix = "com.brave.Browser"
            sub_prefix = "brave"
        elif "com.google.chrome" in cmd_lower:
            main_prefix = "com.google.Chrome"
            sub_prefix = "chrome"
        elif "org.chromium.chromium" in cmd_lower:
            main_prefix = "org.chromium.Chromium"
            sub_prefix = "chrome"
        elif "com.microsoft.edge" in cmd_lower:
            main_prefix = "com.microsoft.Edge"
            sub_prefix = "msedge"
        elif "com.vivaldi.vivaldi" in cmd_lower:
            main_prefix = "com.vivaldi.Vivaldi"
            sub_prefix = "vivaldi"
        elif "brave" in cmd_lower:
            main_prefix = "brave-browser"
            sub_prefix = "brave"
        elif "edge" in cmd_lower:
            main_prefix = "microsoft-edge"
            sub_prefix = "msedge"
        elif "chromium" in cmd_lower:
            main_prefix = "chromium-browser"
            sub_prefix = "chrome"
        elif "vivaldi" in cmd_lower:
            main_prefix = "vivaldi-stable"
            sub_prefix = "vivaldi"
            
        return main_prefix, sub_prefix

    @property
    def needs_xwayland(self) -> bool:
        """KWin replaces the Wayland app_id of sandboxed windows with the Flatpak ID, so the
        webapp can't be told apart from its browser. XWayland keeps the --class we pass.

        Isolated profiles only: a shared profile joins the running browser, which ignores
        these flags, or would apply them to the user's whole browser session.
        """
        if self.is_floorp:
            return "flatpak run" in self.browser
        return "flatpak run" in self.browser and self.isolated_profile and bool(self.user_data_dir)

    @property
    def is_floorp(self) -> bool:
        return floorp.is_floorp(self.browser)

    def get_xwayland_class(self) -> str:
        """WM_CLASS of a Flatpak webapp, unique per browser so Chrome and Chromium don't collide."""
        parts = self.browser.split()
        flatpak_id = parts[2] if len(parts) >= 3 else "flatpak"
        raw = f"webapp-{flatpak_id}-{self.wm_class or self.get_slug()}"
        return re.sub(r'[^a-z0-9_]+', '-', raw.lower()).strip("-")

    def get_kwin_match(self) -> Tuple[str, bool]:
        """Window class the KWin rule matches, and whether it covers the complete class.

        The Vivaldi Flatpak wrapper appends its own --class after ours, so only the X11
        instance name (host and path of the URL) tells its webapps apart.
        """
        if self.needs_xwayland and "com.vivaldi.vivaldi" in self.browser.lower():
            domain, path_clean = self.get_url_parts()
            instance = f"{domain}_{path_clean}".strip("_")
            return f"{instance} Vivaldi-flatpak", True
        return self.get_real_wm_class(), False

    def get_url_parts(self) -> Tuple[str, str]:
        """Host and underscore-separated path, as Chromium uses them to name app windows."""
        import urllib.parse
        url_to_parse = self.url
        if not url_to_parse.startswith("http://") and not url_to_parse.startswith("https://"):
            url_to_parse = "https://" + url_to_parse
        parsed = urllib.parse.urlparse(url_to_parse)
        
        # Get hostname (strips port numbers automatically)
        domain = parsed.hostname or ""
        
        # Get path and ensure default "/" to mirror Chromium/Vivaldi URL normalization
        path = parsed.path or "/"
        if path.endswith("/") and path != "/":
            path = path[:-1]
            
        return domain, path.replace("/", "_")

    def get_real_wm_class(self) -> str:
        """Calculates the actual WM_CLASS/app_id generated by the browser for this webapp."""
        if self.is_floorp:
            return floorp.window_class(self.ssb_id)
        if self.needs_xwayland:
            return self.get_xwayland_class()
        domain, path_clean = self.get_url_parts()
        _, sub_prefix = self.get_browser_prefixes()
        return f"{sub_prefix}-{domain}_{path_clean}-{self.get_profile_suffix()}"

    def get_profile_suffix(self) -> str:
        """Profile part of the app_id: isolated profiles always use 'Default', shared ones the pinned folder."""
        if self.isolated_profile or not self.profile_directory:
            return "Default"
        return self.profile_directory.replace(" ", "_")

    @property
    def exec_line(self) -> str:
        """Constructs the complete Exec string for the desktop entry."""
        if self.is_floorp:
            return self._floorp_exec_line()
        exec_str = f"{self.browser} --window-size={self.width},{self.height}"
        if self.needs_xwayland:
            exec_str += f" --ozone-platform=x11 --class={self.get_xwayland_class()}"
        elif self.wm_class:
            exec_str += f" --class={self.wm_class}"
        if self.video_fix:
            exec_str += f" {VIDEO_FIX_FLAG}"
        exec_str += f" --app={self.url}"
        if self.isolated_profile and self.user_data_dir:
            resolved_ud = os.path.expandvars(os.path.expanduser(self.user_data_dir))
            exec_str += f" --user-data-dir={resolved_ud}"
        elif not self.isolated_profile and self.profile_directory:
            profile = self.profile_directory
            exec_str += f' --profile-directory="{profile}"' if " " in profile else f" --profile-directory={profile}"
        return exec_str

    def _floorp_exec_line(self) -> str:
        command = self.browser
        if self.needs_xwayland:
            command = command.replace(
                "flatpak run", "flatpak run --env=MOZ_ENABLE_WAYLAND=0 --socket=x11 --nosocket=wayland", 1
            )
        app_class = floorp.window_class(self.ssb_id)
        profile = self.user_data_dir
        if re.search(r"[\s'<>~|&;*?#()]", profile):
            profile = f'"{profile}"'
        return f"{command} --name {app_class} --class {app_class} --profile {profile} --start-ssb {self.ssb_id}"

    def create_memento(self) -> WebappMemento:
        """Creates a snapshot of the current state of this webapp."""
        return WebappMemento(
            name=self.name,
            url=self.url,
            browser=self.browser,
            width=self.width,
            height=self.height,
            user_data_dir=self.user_data_dir,
            wm_class=self.wm_class,
            icon=self.icon,
            isolated_profile=self.isolated_profile,
            profile_directory=self.profile_directory,
            video_fix=self.video_fix,
            ssb_id=self.ssb_id
        )

    def restore(self, memento: Optional[WebappMemento]) -> None:
        """Restores this webapp's attributes from the given memento."""
        if not memento:
            return
        self.name = memento.name
        self.url = memento.url
        self.browser = memento.browser
        self.width = memento.width
        self.height = memento.height
        self.user_data_dir = memento.user_data_dir
        self.wm_class = memento.wm_class
        self.icon = memento.icon
        self.isolated_profile = memento.isolated_profile
        self.profile_directory = memento.profile_directory
        self.video_fix = memento.video_fix
        self.ssb_id = memento.ssb_id

    @property
    def is_dirty(self) -> bool:
        """Checks if the current in-memory attributes differ from the saved baseline."""
        if not self._saved_memento:
            return True
        m = self._saved_memento
        return (self.name != m.name or
                self.url != m.url or
                self.browser != m.browser or
                self.width != m.width or
                self.height != m.height or
                self.user_data_dir != m.user_data_dir or
                self.wm_class != m.wm_class or
                self.icon != m.icon or
                self.isolated_profile != m.isolated_profile or
                self.profile_directory != m.profile_directory or
                self.video_fix != m.video_fix or
                self.ssb_id != m.ssb_id)
