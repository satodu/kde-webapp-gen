"""Reads the webapps (SSBs) installed in Floorp profiles.

Floorp has no --app=URL mode: a webapp must be installed from inside Floorp, which stores it in
<profile>/ssb/ssb.json and opens it with --start-ssb <id>. This module never writes there.
"""
import os
import re
import json
import configparser
from dataclasses import dataclass
from typing import List

FLATPAK_ID = "one.ablaze.floorp"

_NATIVE_ROOTS = ("~/.floorp", "~/.config/floorp")
_FLATPAK_ROOTS = (f"~/.var/app/{FLATPAK_ID}/.floorp", f"~/.var/app/{FLATPAK_ID}/config/floorp")

_SSB_ID = re.compile(r"\{[0-9a-fA-F]{8}(?:-[0-9a-fA-F]{4}){3}-[0-9a-fA-F]{12}\}")
# Characters that are special inside a quoted argument of a desktop entry Exec key.
_UNSAFE_PATH_CHARS = re.compile(r'["`$\\%\x00-\x1f\x7f]')


@dataclass(frozen=True)
class FloorpSsb:
    id: str
    name: str
    url: str
    profile: str


def is_floorp(browser_cmd: str) -> bool:
    parts = browser_cmd.split()
    if parts[:2] == ["flatpak", "run"]:
        return FLATPAK_ID in parts
    return bool(parts) and os.path.basename(parts[0]) == "floorp"


def is_valid_id(ssb_id: str) -> bool:
    return bool(_SSB_ID.fullmatch(ssb_id))


def window_class(ssb_id: str) -> str:
    """Same identity Floorp gives the window in the launchers it generates itself."""
    token = re.sub(r"[^a-z0-9]+", "-", ssb_id.lower()).strip("-")[:64]
    return f"floorp-{token}"


def _profile_dirs(browser_cmd: str) -> List[str]:
    roots = _FLATPAK_ROOTS if "flatpak run" in browser_cmd else _NATIVE_ROOTS
    dirs: List[str] = []
    for root in map(os.path.expanduser, roots):
        ini = configparser.ConfigParser(interpolation=None)
        try:
            ini.read(os.path.join(root, "profiles.ini"), encoding="utf-8")
        except (configparser.Error, UnicodeDecodeError):
            continue
        for section in ini.sections():
            path = ini.get(section, "Path", fallback="")
            if not section.startswith("Profile") or not path:
                continue
            if ini.get(section, "IsRelative", fallback="1") == "1":
                path = os.path.join(root, path)
            path = os.path.normpath(path)
            if path not in dirs and os.path.isdir(path) and not _UNSAFE_PATH_CHARS.search(path):
                dirs.append(path)
    return dirs


def list_ssbs(browser_cmd: str) -> List[FloorpSsb]:
    ssbs: List[FloorpSsb] = []
    for profile in _profile_dirs(browser_cmd):
        try:
            with open(os.path.join(profile, "ssb", "ssb.json"), encoding="utf-8") as f:
                data = json.load(f)
        except (OSError, ValueError):
            continue
        if not isinstance(data, dict):
            continue
        for entry in data.values():
            if not isinstance(entry, dict):
                continue
            ssb_id, url, name = entry.get("id"), entry.get("start_url"), entry.get("name")
            if not isinstance(ssb_id, str) or not is_valid_id(ssb_id):
                continue
            if not isinstance(url, str) or not re.fullmatch(r"https?://\S+", url):
                continue
            # The name is written to a .desktop file, where a line break would start a new key.
            name = " ".join(name.split()) if isinstance(name, str) else ""
            ssbs.append(FloorpSsb(ssb_id, name or url, url, profile))
    ssbs.sort(key=lambda ssb: ssb.name.lower())
    return ssbs
