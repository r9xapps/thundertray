# AGENTS.md

Guidance for AI coding agents working in this repository.

## What this is

A tray icon for Thunderbird on KDE Plasma 6 (Wayland): `thundertray.py` is a
PyQt6 tray app, and `kwin-script/` is a KWin script that hides minimized
Thunderbird windows. The two talk over the session bus as `org.thundertray.Tray`:
the icon invokes the script's shortcuts, and the script reports window state
back with `SetState("<window count> <hidden count>")`.

## Layout

- `thundertray.py` — the whole tray app: one file, stdlib + PyQt6 only
- `kwin-script/` — the KWin script, installed with `kpackagetool6`
- `tests/` — `test_unread.py` (Python) and `test_kwin_script.js` (Node)
- `install.sh` / `uninstall.sh` — per-user installer; re-running it upgrades
  (it stops the running tray, reinstalls, and starts the new version)

## Running the tests

```sh
python3 tests/test_unread.py    # needs PyQt6 (dnf install python3-pyqt6)
node tests/test_kwin_script.js
```

The tests cover pure logic only. The tray icon and the KWin script need a
live Plasma 6 session to verify by hand: install, then check the tray icon,
the taskbar hiding, and the unread badge with Thunderbird running.

## Things to know before changing code

- **Flatpak app IDs vary by repository** (`FLATPAK_IDS`): Flathub, Fedora and
  ESR each spell Thunderbird's ID differently. Never assume one spelling.
  `THUNDERTRAY_FLATPAK_ID` overrides the list at runtime.
- **`find_folder_cache()` globs the profile roots.** Only the home prefix is
  `glob.escape`d, so wildcards in `PROFILE_ROOTS` must stay unescaped.
- **`flatpak_thunderbird_id()` is `@cache`d.** Tests must call
  `flatpak_thunderbird_id.cache_clear()` in `setUp` and `tearDown`; see the
  `ThunderbirdCommand` test case.
- **The unread count comes from `folderCache.json`**, which Thunderbird saves
  about a minute after a change. Only real (non-virtual) inboxes count.
- **Keep changes in the existing style:** small, dependency-free beyond
  PyQt6, with comments that explain the why rather than the what.
