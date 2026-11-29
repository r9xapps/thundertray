"""Tests the unread count. Usage: python3 tests/test_unread.py (needs PyQt6)."""
import json
import os
import pathlib
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))
import thundertray

INBOX = thundertray.FOLDER_FLAG_INBOX
VIRTUAL = thundertray.FOLDER_FLAG_VIRTUAL


class CountUnread(unittest.TestCase):
    def count(self, folders):
        with tempfile.TemporaryDirectory() as directory:
            path = pathlib.Path(directory, "folderCache.json")
            path.write_text(json.dumps(folders))
            return thundertray.count_unread(path)

    def test_sums_inboxes_only(self):
        self.assertEqual(self.count({
            "/a/INBOX.msf": {"flags": INBOX | 0x4, "totalUnreadMsgs": 3},
            "/b/INBOX.msf": {"flags": INBOX | 0x4, "totalUnreadMsgs": 2},
            "/a/Archive.msf": {"flags": 0x4, "totalUnreadMsgs": 50},
            "/a/Junk.msf": {"flags": 0x40000000, "totalUnreadMsgs": 50},
        }), 5)

    def test_unified_inbox_is_not_double_counted(self):
        self.assertEqual(self.count({
            "/a/INBOX.msf": {"flags": INBOX, "totalUnreadMsgs": 3},
            "/smart/Inbox.msf": {"flags": INBOX | VIRTUAL, "totalUnreadMsgs": 3},
        }), 3)

    def test_includes_pending_messages(self):
        self.assertEqual(self.count({"/a": {"flags": INBOX, "totalUnreadMsgs": 3, "pendingUnreadMsgs": 2}}), 5)
        self.assertEqual(self.count({"/a": {"flags": INBOX, "totalUnreadMsgs": 3, "pendingUnreadMsgs": -1}}), 2)

    def test_unknown_or_missing_counts_are_zero(self):
        self.assertEqual(self.count({"/a": {"flags": INBOX, "totalUnreadMsgs": -1}}), 0)
        self.assertEqual(self.count({"/a": {"flags": INBOX}}), 0)
        self.assertEqual(self.count({"/a": {"flags": INBOX, "totalUnreadMsgs": 0, "pendingUnreadMsgs": -4}}), 0)
        self.assertEqual(self.count({"/server": {"totalMsgs": 1}}), 0)
        self.assertEqual(self.count({}), 0)


class FindFolderCache(unittest.TestCase):
    def test_picks_most_recently_saved_profile_across_roots(self):
        with tempfile.TemporaryDirectory() as home:
            old = pathlib.Path(home, ".thunderbird/old.default/folderCache.json")
            new = pathlib.Path(home, ".var/app/org.mozilla.thunderbird/.thunderbird/new.default/folderCache.json")
            for path, stamp in ((old, 1000), (new, 2000)):
                path.parent.mkdir(parents=True)
                path.write_text("{}")
                os.utime(path, (stamp, stamp))
            with mock.patch.dict(os.environ, {"HOME": home}):
                self.assertEqual(thundertray.find_folder_cache(), str(new))

    def test_returns_none_without_a_profile(self):
        with tempfile.TemporaryDirectory() as home, mock.patch.dict(os.environ, {"HOME": home}):
            self.assertIsNone(thundertray.find_folder_cache())

    def test_finds_flatpak_profiles_under_any_app_id(self):
        # Flatpak IDs differ in case between repositories, and a rename leaves
        # the old directory behind. The most recently saved profile wins.
        with tempfile.TemporaryDirectory() as home:
            legacy = pathlib.Path(home, ".var/app/org.mozilla.Thunderbird/.thunderbird/old.default/folderCache.json")
            fedora = pathlib.Path(home, ".var/app/net.thunderbird.Thunderbird/config/thunderbird/mid.default/folderCache.json")
            current = pathlib.Path(home, ".var/app/org.mozilla.thunderbird/.thunderbird/new.default/folderCache.json")
            for path, stamp in ((legacy, 1000), (fedora, 1500), (current, 2000)):
                path.parent.mkdir(parents=True)
                path.write_text("{}")
                os.utime(path, (stamp, stamp))
            with mock.patch.dict(os.environ, {"HOME": home}):
                self.assertEqual(thundertray.find_folder_cache(), str(current))


class ThunderbirdCommand(unittest.TestCase):
    def setUp(self):
        thundertray.flatpak_thunderbird_id.cache_clear()

    def tearDown(self):
        thundertray.flatpak_thunderbird_id.cache_clear()

    def command(self, installed=(), native=False, flatpak=True):
        def which(name):
            if name == "thunderbird":
                return "/usr/bin/thunderbird" if native else None
            if name == "flatpak":
                return "/usr/bin/flatpak" if flatpak else None
            return None

        def run(cmd, **kwargs):
            result = mock.Mock()
            result.returncode = 0 if cmd[:2] == ["flatpak", "info"] and cmd[-1] in installed else 1
            return result

        with mock.patch("thundertray.shutil.which", side_effect=which), \
                mock.patch("thundertray.subprocess.run", side_effect=run) as run_mock:
            return thundertray.thunderbird_command(), run_mock

    def test_native_binary_wins(self):
        command, run = self.command(installed=("org.mozilla.thunderbird",), native=True)
        self.assertEqual(command, ["thunderbird"])
        run.assert_not_called()

    def test_lowercase_flatpak_id_is_found(self):
        command, _ = self.command(installed=("org.mozilla.thunderbird",))
        self.assertEqual(command, ["flatpak", "run", "org.mozilla.thunderbird"])

    def test_legacy_capital_flatpak_id_is_found(self):
        command, _ = self.command(installed=("org.mozilla.Thunderbird",))
        self.assertEqual(command, ["flatpak", "run", "org.mozilla.Thunderbird"])

    def test_fedora_net_flatpak_id_is_found(self):
        command, _ = self.command(installed=("net.thunderbird.Thunderbird",))
        self.assertEqual(command, ["flatpak", "run", "net.thunderbird.Thunderbird"])

    def test_esr_flatpak_id_is_found(self):
        command, _ = self.command(installed=("org.mozilla.thunderbird_esr",))
        self.assertEqual(command, ["flatpak", "run", "org.mozilla.thunderbird_esr"])

    def test_returns_none_when_nothing_is_installed(self):
        command, _ = self.command()
        self.assertIsNone(command)
        command, _ = self.command(flatpak=False)
        self.assertIsNone(command)

    def test_env_var_overrides_the_id_list(self):
        with mock.patch.dict(os.environ, {"THUNDERTRAY_FLATPAK_ID": "com.example.Thunderbird"}):
            command, run = self.command(installed=("org.mozilla.thunderbird", "com.example.Thunderbird"))
        self.assertEqual(command, ["flatpak", "run", "com.example.Thunderbird"])
        self.assertEqual(run.call_count, 1)  # only the override is probed

    def test_flatpak_lookup_is_cached(self):
        def which(name):
            return "/usr/bin/flatpak" if name == "flatpak" else None

        def run(cmd, **kwargs):
            result = mock.Mock()
            result.returncode = 0 if cmd[-1] == "org.mozilla.thunderbird" else 1
            return result

        with mock.patch("thundertray.shutil.which", side_effect=which), \
                mock.patch("thundertray.subprocess.run", side_effect=run) as run_mock:
            self.assertEqual(thundertray.thunderbird_command(), ["flatpak", "run", "org.mozilla.thunderbird"])
            probes = run_mock.call_count
            self.assertEqual(thundertray.thunderbird_command(), ["flatpak", "run", "org.mozilla.thunderbird"])
            self.assertEqual(run_mock.call_count, probes)


if __name__ == "__main__":
    unittest.main()
