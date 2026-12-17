import json
import os
import shlex
import tempfile
import unittest
from unittest.mock import patch

from webapp_manager import floorp, import_export
from webapp_manager.desktop_manager import DesktopManager
from webapp_manager.models import Webapp

SSB_ID = "{2378b2c2-2e0f-413c-acdc-434440e22e7f}"
CLASS = "floorp-2378b2c2-2e0f-413c-acdc-434440e22e7f"
FLATPAK = "flatpak run one.ablaze.floorp"


class FloorpTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = tmp.name
        env = patch.dict(os.environ, {"HOME": self.home})
        env.start()
        self.addCleanup(env.stop)

    def make_profile(self, root=".floorp", entries=None):
        profile = os.path.join(self.home, root, "abc.default")
        os.makedirs(os.path.join(profile, "ssb"))
        with open(os.path.join(self.home, root, "profiles.ini"), "w") as f:
            f.write("[Profile0]\nName=default\nIsRelative=1\nPath=abc.default\n")
        if entries is None:
            entries = {"k": {"id": SSB_ID, "name": "YouTube", "start_url": "https://www.youtube.com/"}}
        with open(os.path.join(profile, "ssb", "ssb.json"), "w") as f:
            json.dump(entries, f)
        return profile

    def test_lists_native_ssbs(self):
        profile = self.make_profile()
        self.assertEqual(floorp.list_ssbs("floorp"),
                         [floorp.FloorpSsb(SSB_ID, "YouTube", "https://www.youtube.com/", profile)])
        self.assertEqual(floorp.list_ssbs(FLATPAK), [])

    def test_lists_flatpak_ssbs(self):
        profile = self.make_profile(".var/app/one.ablaze.floorp/.floorp")
        self.assertEqual([s.profile for s in floorp.list_ssbs(FLATPAK)], [profile])

    def test_skips_invalid_entries(self):
        self.make_profile(entries={
            "a": {"id": "$(touch pwn)", "name": "A", "start_url": "https://a.test/"},
            "b": {"id": SSB_ID, "name": "B", "start_url": "file:///etc/passwd"},
            "c": "garbage",
        })
        self.assertEqual(floorp.list_ssbs("floorp"), [])

    def test_name_cannot_inject_desktop_keys(self):
        self.make_profile(entries={"a": {"id": SSB_ID, "name": "A\nExec=evil", "start_url": "https://a.test/"}})
        self.assertEqual(floorp.list_ssbs("floorp")[0].name, "A Exec=evil")

    def test_native_exec_line(self):
        app = Webapp("YT", "https://www.youtube.com/", "floorp", user_data_dir="/p/a b", ssb_id=SSB_ID)
        self.assertEqual(shlex.split(app.exec_line),
                         ["floorp", "--name", CLASS, "--class", CLASS, "--profile", "/p/a b", "--start-ssb", SSB_ID])
        self.assertEqual(app.get_real_wm_class(), CLASS)

    def test_flatpak_exec_line_uses_xwayland(self):
        app = Webapp("YT", "https://www.youtube.com/", FLATPAK, user_data_dir="/p/x", ssb_id=SSB_ID)
        self.assertEqual(shlex.split(app.exec_line)[:6],
                         ["flatpak", "run", "--env=MOZ_ENABLE_WAYLAND=0", "--socket=x11",
                          "--nosocket=wayland", "one.ablaze.floorp"])
        self.assertEqual(app.get_kwin_match(), (CLASS, False))

    def test_desktop_entry_round_trip(self):
        apps_dir = os.path.join(self.home, "applications")
        os.makedirs(apps_dir)
        app = Webapp("YT", "https://www.youtube.com/", "floorp", user_data_dir="/p/x", ssb_id=SSB_ID,
                     icon="youtube", filepath=os.path.join(apps_dir, "yt.desktop"))
        manager = DesktopManager()
        with patch("webapp_manager.desktop_manager.APPLICATIONS_DIR", apps_dir), \
             patch.object(DesktopManager, "update_desktop_db"):
            manager.create_entry(app)
            loaded = manager.load_all_entries([])
        self.assertEqual(len(loaded), 1)
        self.assertEqual(loaded[0].ssb_id, SSB_ID)
        self.assertEqual(loaded[0].exec_line, app.exec_line)

    def test_import_resolves_local_profile(self):
        profile = self.make_profile()
        source = Webapp("YT", "https://www.youtube.com/", "floorp", user_data_dir="/other/pc", ssb_id=SSB_ID)
        imported = import_export.webapp_from_dict(import_export.webapp_to_dict(source))
        webapp = import_export.resolve_for_install(imported, [], import_export.CONFLICT_RENAME, ["floorp"], "floorp")
        self.assertEqual((webapp.ssb_id, webapp.user_data_dir), (SSB_ID, profile))

    def test_import_skips_webapp_not_installed_in_floorp(self):
        source = Webapp("YT", "https://www.youtube.com/", "floorp", user_data_dir="/other/pc", ssb_id=SSB_ID)
        imported = import_export.webapp_from_dict(import_export.webapp_to_dict(source))
        self.assertIsNone(import_export.resolve_for_install(
            imported, [], import_export.CONFLICT_RENAME, ["floorp"], "floorp"))


if __name__ == "__main__":
    unittest.main()
