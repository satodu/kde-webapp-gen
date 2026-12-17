import os
import glob
import re
import shutil
import subprocess
import configparser
from typing import List, Dict, Tuple, Any
from webapp_manager import constants
from webapp_manager.constants import APPLICATIONS_DIR, NO_ICON, VIDEO_FIX_FLAG
from webapp_manager.models import Webapp
from webapp_manager.browser_detector import BrowserDetector

class DesktopManager:
    _instance = None

    def __new__(cls, *args, **kwargs):
        if not cls._instance:
            cls._instance = super().__new__(cls, *args, **kwargs)
        return cls._instance

    @staticmethod
    def update_desktop_db() -> None:
        """Tells the desktop environment to reload application shortcuts."""
        try:
            subprocess.run(["update-desktop-database", APPLICATIONS_DIR], check=False)
        except Exception:
            pass

    @staticmethod
    def pin_shared_profile(webapp: Webapp) -> None:
        # Without a pinned profile the browser opens its last used one, so the app_id (and icon) would drift.
        if not webapp.isolated_profile and not webapp.profile_directory:
            webapp.profile_directory = BrowserDetector.detect_last_used_profile(webapp.browser)

    @staticmethod
    def choose_new_filepath(webapp: Webapp) -> str:
        """Names a new launcher after the window app_id, so compositors match it without KWin rules.

        Falls back to webapp_<slug>.desktop when another launcher already owns that app_id
        (same site, browser and profile). Existing launchers are never renamed, since that
        would break shortcuts pinned to the panel.
        """
        DesktopManager.pin_shared_profile(webapp)
        preferred = os.path.join(APPLICATIONS_DIR, f"{webapp.get_real_wm_class()}.desktop")
        if not os.path.exists(preferred):
            return preferred
        return os.path.join(APPLICATIONS_DIR, f"webapp_{webapp.get_slug()}.desktop")

    @staticmethod
    def resolve_launcher_icon(icon: str) -> str:
        """Icon value for the .desktop file: the app logo when no icon was chosen."""
        if icon and icon != NO_ICON:
            return icon
        try:
            os.makedirs(os.path.dirname(constants.DEFAULT_ICON_PATH), exist_ok=True)
            shutil.copyfile(constants.DEFAULT_ICON_SOURCE, constants.DEFAULT_ICON_PATH)
        except OSError as e:
            print(f"Error copying default icon: {e}")
            return NO_ICON
        return constants.DEFAULT_ICON_PATH

    def create_entry(self, webapp: Webapp) -> None:
        """Writes the .desktop file with all necessary KDE webapp keys from a Webapp instance."""
        self.pin_shared_profile(webapp)
        config = configparser.ConfigParser(interpolation=None)
        config.optionxform = str
        config['Desktop Entry'] = {
            'Version': '1.0',
            'Type': 'Application',
            'Name': webapp.name,
            'Comment': f'Webapp for {webapp.name}',
            'Exec': webapp.exec_line,
            'Icon': self.resolve_launcher_icon(webapp.icon),
            'Terminal': 'false',
            'StartupWMClass': webapp.get_real_wm_class(),
            'X-KDE-Webapp': 'true',
            'X-KDE-Webapp-Url': webapp.url,
            'X-KDE-Webapp-Browser': webapp.browser,
            'X-KDE-Webapp-Width': str(webapp.width),
            'X-KDE-Webapp-Height': str(webapp.height),
            'X-KDE-Webapp-UserDataDir': webapp.user_data_dir,
            'X-KDE-Webapp-Class': webapp.wm_class,
            'X-KDE-Webapp-Isolated': 'true' if webapp.isolated_profile else 'false',
            'X-KDE-Webapp-Profile': webapp.profile_directory,
            'X-KDE-Webapp-VideoFix': 'true' if webapp.video_fix else 'false'
        }
        if webapp.ssb_id:
            config['Desktop Entry']['X-KDE-Webapp-SsbId'] = webapp.ssb_id
        
        with open(webapp.filepath, 'w') as f:
            config.write(f, space_around_delimiters=False)
        os.chmod(webapp.filepath, 0o755)
        self.update_desktop_db()
        webapp._saved_memento = webapp.create_memento()

    def delete_entry(self, filepath: str) -> None:
        """Removes the .desktop file and updates database."""
        if os.path.exists(filepath):
            os.remove(filepath)
            self.update_desktop_db()

    def load_all_entries(self, browsers: List[Tuple[str, str]]) -> List[Webapp]:
        """Loads and parses all webapp .desktop entries in the applications directory."""
        desktop_files = glob.glob(os.path.join(APPLICATIONS_DIR, "*.desktop"))
        webapps: List[Webapp] = []
        
        for filepath in desktop_files:
            try:
                parser = configparser.ConfigParser(interpolation=None)
                parser.optionxform = str
                parser.read(filepath)
                
                if 'Desktop Entry' in parser:
                    entry = parser['Desktop Entry']
                    is_webapp = False
                    ssb_id = entry.get('X-KDE-Webapp-SsbId', '')
                    
                    if entry.get('X-KDE-Webapp') == 'true':
                        is_webapp = True
                        url = entry.get('X-KDE-Webapp-Url', '')
                        browser_cmd = entry.get('X-KDE-Webapp-Browser', '')
                        try:
                            width = int(entry.get('X-KDE-Webapp-Width', '1024'))
                        except ValueError:
                            width = 1024
                        try:
                            height = int(entry.get('X-KDE-Webapp-Height', '768'))
                        except ValueError:
                            height = 768
                        user_data_dir = entry.get('X-KDE-Webapp-UserDataDir', '')
                        wm_class = entry.get('X-KDE-Webapp-Class', '')
                        
                        exec_line = entry.get('Exec', '')
                        profile_directory = entry.get('X-KDE-Webapp-Profile', '')
                        video_fix = VIDEO_FIX_FLAG in exec_line
                        if 'X-KDE-Webapp-Isolated' in entry:
                            isolated_profile = entry.get('X-KDE-Webapp-Isolated') == 'true'
                        else:
                            isolated_profile = '--user-data-dir' in exec_line
                    else:
                        # Fallback heuristic: check if it runs a site-specific browser using --app=
                        exec_line = entry.get('Exec', '')
                        if '--app=http' in exec_line or '--app=https' in exec_line:
                            is_webapp = True
                            
                            # Parse URL
                            url_match = re.search(r'--app=["\']?(https?://[^\s"\']+)["\']?', exec_line)
                            url = url_match.group(1) if url_match else ""
                            
                            # Parse size
                            width, height = 1024, 768
                            size_match = re.search(r'--window-size=(\d+),(\d+)', exec_line)
                            if size_match:
                                try:
                                    width = int(size_match.group(1))
                                    height = int(size_match.group(2))
                                except ValueError:
                                    pass
                                
                            # Parse User Data Dir
                            user_data_dir = ""
                            ud_match = re.search(r'--user-data-dir=["\']?([^\s"\']+)["\']?', exec_line)
                            if ud_match:
                                user_data_dir = ud_match.group(1)
                                isolated_profile = True
                            else:
                                isolated_profile = False
                                
                            video_fix = VIDEO_FIX_FLAG in exec_line

                            # Parse Class
                            wm_class = ""
                            class_match = re.search(r'--class=["\']?([^\s"\']+)["\']?', exec_line)
                            if class_match:
                                wm_class = class_match.group(1)

                            profile_match = re.search(r'--profile-directory=(?:"([^"]+)"|(\S+))', exec_line)
                            profile_directory = (profile_match.group(1) or profile_match.group(2)) if profile_match else ""
                                
                            # Parse Browser
                            first_part = exec_line.split('--')[0].strip()
                            browser_cmd = "google-chrome-stable"
                            for b_name, b_cmd in browsers:
                                if b_cmd in first_part:
                                    browser_cmd = b_cmd
                                    break
                            else:
                                tokens = exec_line.split()
                                if tokens:
                                    browser_cmd = os.path.basename(tokens[0].replace('"', '').replace("'", ""))

                    if is_webapp:
                        icon = entry.get('Icon', '')
                        if icon == constants.DEFAULT_ICON_PATH:
                            icon = NO_ICON
                        app = Webapp(
                            name=entry.get('Name', 'Untitled'),
                            url=url,
                            browser=browser_cmd,
                            width=width,
                            height=height,
                            user_data_dir=user_data_dir,
                            wm_class=wm_class,
                            icon=icon,
                            filepath=filepath,
                            isolated_profile=isolated_profile,
                            profile_directory=profile_directory,
                            video_fix=video_fix,
                            ssb_id=ssb_id
                        )
                        app._saved_memento = app.create_memento()
                        webapps.append(app)
            except Exception as e:
                print(f"Error reading {filepath}: {e}")
        
        # Sort alphabetically
        webapps.sort(key=lambda x: x.name.lower())
        return webapps
