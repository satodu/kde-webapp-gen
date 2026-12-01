import unittest
import os
from webapp_manager.models import Webapp, WebappMemento
from webapp_manager.constants import APPLICATIONS_DIR, DEFAULT_USER_DATA_BASE

class TestWebappModels(unittest.TestCase):
    def test_default_calculations(self):
        webapp = Webapp(
            name="Test Web App",
            url="https://example.com/app/path",
            browser="google-chrome-stable"
        )
        self.assertEqual(webapp.name, "Test Web App")
        self.assertEqual(webapp.get_slug(), "test_web_app")
        self.assertEqual(webapp.wm_class, "test_web_app")
        self.assertEqual(webapp.filepath, os.path.join(APPLICATIONS_DIR, "webapp_test_web_app.desktop"))
        self.assertEqual(webapp.user_data_dir, os.path.join(DEFAULT_USER_DATA_BASE, "test_web_app"))
        self.assertEqual(webapp.icon, "applications-internet")

    def test_video_fix_exec_line(self):
        webapp = Webapp(
            name="Netflix",
            url="https://www.netflix.com/br/",
            browser="google-chrome-stable",
            user_data_dir="/tmp/netflix",
            wm_class="netflix",
            video_fix=True
        )
        self.assertEqual(
            webapp.exec_line,
            "google-chrome-stable --window-size=1024,768 --class=netflix --disable-gpu-compositing --app=https://www.netflix.com/br/ --user-data-dir=/tmp/netflix"
        )
        webapp.video_fix = False
        self.assertNotIn("--disable-gpu-compositing", webapp.exec_line)

    def test_video_fix_dirty_and_restore(self):
        webapp = Webapp(name="A", url="https://a.com", browser="chrome")
        webapp._saved_memento = webapp.create_memento()
        webapp.video_fix = True
        self.assertTrue(webapp.is_dirty)
        webapp.restore(webapp._saved_memento)
        self.assertFalse(webapp.video_fix)

    def test_exec_line_generation(self):
        webapp = Webapp(
            name="Gemini",
            url="https://gemini.google.com",
            browser="brave",
            width=800,
            height=600,
            user_data_dir="/tmp/gemini_profile",
            wm_class="my-custom-class"
        )
        expected = "brave --window-size=800,600 --class=my-custom-class --app=https://gemini.google.com --user-data-dir=/tmp/gemini_profile"
        self.assertEqual(webapp.exec_line, expected)

    def test_non_isolated_exec_line(self):
        webapp = Webapp(
            name="Gemini",
            url="https://gemini.google.com",
            browser="brave",
            width=800,
            height=600,
            user_data_dir="/tmp/gemini_profile",
            wm_class="my-custom-class",
            isolated_profile=False
        )
        expected = "brave --window-size=800,600 --class=my-custom-class --app=https://gemini.google.com"
        self.assertEqual(webapp.exec_line, expected)

    def test_memento_draft_tracking(self):
        webapp = Webapp(
            name="WhatsApp",
            url="https://web.whatsapp.com",
            browser="chromium"
        )
        
        # Initially, with no saved memento, it counts as dirty/unsaved
        self.assertTrue(webapp.is_dirty)
        
        # Save a memento (simulate successful save to disk)
        webapp._saved_memento = webapp.create_memento()
        self.assertFalse(webapp.is_dirty)
        
        # Edit an attribute
        webapp.name = "WhatsApp Web"
        self.assertTrue(webapp.is_dirty)
        
        # Restore from memento
        webapp.restore(webapp._saved_memento)
        self.assertFalse(webapp.is_dirty)
        self.assertEqual(webapp.name, "WhatsApp")

    def test_real_wm_class(self):
        # Test Google Chrome with trailing slash
        webapp1 = Webapp(
            name="YouTube",
            url="https://www.youtube.com/",
            browser="google-chrome-stable"
        )
        self.assertEqual(webapp1.get_real_wm_class(), "chrome-www.youtube.com__-Default")

        # Test Google Chrome without trailing slash (normalization)
        webapp1_noslash = Webapp(
            name="YouTube",
            url="https://www.youtube.com",
            browser="google-chrome-stable"
        )
        self.assertEqual(webapp1_noslash.get_real_wm_class(), "chrome-www.youtube.com__-Default")

        # Test Vivaldi with isolated profile and without trailing slash
        webapp_vivaldi = Webapp(
            name="WhatsApp",
            url="https://web.whatsapp.com",
            browser="vivaldi-stable"
        )
        self.assertEqual(webapp_vivaldi.get_real_wm_class(), "vivaldi-web.whatsapp.com__-Default")

        # Test Brave Browser
        webapp2 = Webapp(
            name="Docker",
            url="http://localhost:9000/#!/3/docker/dashboard",
            browser="brave-browser"
        )
        self.assertEqual(webapp2.get_real_wm_class(), "brave-localhost__-Default")

        # Test Microsoft Edge
        webapp3 = Webapp(
            name="Gemini",
            url="https://gemini.google.com/app",
            browser="microsoft-edge-stable"
        )
        self.assertEqual(webapp3.get_real_wm_class(), "msedge-gemini.google.com__app-Default")

        # Chromium uses the 'chrome' app_id prefix, like Google Chrome
        webapp_chromium = Webapp(
            name="YouTube",
            url="https://www.youtube.com",
            browser="chromium"
        )
        self.assertEqual(webapp_chromium.get_real_wm_class(), "chrome-www.youtube.com__-Default")

    def test_flatpak_isolated_runs_on_xwayland_with_unique_class(self):
        chrome = Webapp(name="GitHub", url="https://github.com", browser="flatpak run com.google.Chrome")
        chromium = Webapp(name="GitHub", url="https://github.com", browser="flatpak run org.chromium.Chromium")

        self.assertEqual(chrome.get_real_wm_class(), "webapp-com-google-chrome-github")
        self.assertEqual(chromium.get_real_wm_class(), "webapp-org-chromium-chromium-github")
        self.assertIn("--ozone-platform=x11 --class=webapp-com-google-chrome-github ", chrome.exec_line)
        self.assertEqual(chrome.exec_line.count("--class="), 1)

    def test_flatpak_shared_profile_keeps_wayland(self):
        webapp = Webapp(name="GitHub", url="https://github.com",
                        browser="flatpak run com.google.Chrome", isolated_profile=False)

        self.assertNotIn("--ozone-platform", webapp.exec_line)
        self.assertEqual(webapp.get_real_wm_class(), "chrome-github.com__-Default")

    def test_vivaldi_flatpak_kwin_matches_instance_and_class(self):
        webapp = Webapp(name="Docker", url="http://localhost:3000", browser="flatpak run com.vivaldi.Vivaldi")
        self.assertEqual(webapp.get_kwin_match(), ("localhost Vivaldi-flatpak", True))

        chrome = Webapp(name="Docker", url="http://localhost:3000", browser="flatpak run com.google.Chrome")
        self.assertEqual(chrome.get_kwin_match(), ("webapp-com-google-chrome-docker", False))

    def test_native_browser_keeps_wayland(self):
        webapp = Webapp(name="GitHub", url="https://github.com", browser="brave-browser")

        self.assertNotIn("--ozone-platform", webapp.exec_line)
        self.assertEqual(webapp.get_real_wm_class(), "brave-github.com__-Default")

    def test_shared_profile_pins_profile_directory(self):
        webapp = Webapp(
            name="YouTube",
            url="https://www.youtube.com",
            browser="google-chrome-stable",
            isolated_profile=False,
            profile_directory="Profile 1"
        )
        self.assertEqual(webapp.get_real_wm_class(), "chrome-www.youtube.com__-Profile_1")
        self.assertTrue(webapp.exec_line.endswith('--app=https://www.youtube.com --profile-directory="Profile 1"'))

        # Isolated profiles always run as 'Default', whatever was pinned before
        webapp.isolated_profile = True
        self.assertEqual(webapp.get_real_wm_class(), "chrome-www.youtube.com__-Default")
        self.assertNotIn("--profile-directory", webapp.exec_line)
