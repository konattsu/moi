"""Run in the devcontainer: python3 -m unittest discover -s .../tests."""

import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

FILES = Path(__file__).resolve().parents[1] / "files"
sys.path.insert(0, str(FILES))
import backend
from render_theme import palette
import status


class SearchTests(unittest.TestCase):
    def setUp(self):
        self.apps = [{"id": "zen.desktop", "name": "Zen", "search": "Zen Browser"}]
        self.windows = [{"id": 42, "title": "日本語 — Zen", "app_id": "zen",
                         "workspace_id": 9, "workspace_name": "2"}]
        self.clips = ["10\t日本語 copied", "11\t$(touch /tmp/should-not-exist)"]

    def rows(self, text, kind=None):
        return backend.search_rows(text, self.apps, self.windows, self.clips,
                                   "https://example.org/?q={query}", kind=kind)

    def test_unprefixed_search_includes_every_category(self):
        self.assertEqual({row["kind"] for row in self.rows("e")}, {"app", "window", "clip", "web"})

    def test_dedicated_modes_and_unicode(self):
        for query, kind in (("zen", "app"), ("日本語", "window"),
                            ("日本語", "clip"), ("日本語", "web")):
            with self.subTest(query=query):
                self.assertEqual([row["kind"] for row in self.rows(query, kind)], [kind])

    def test_web_query_is_encoded_not_interpreted(self):
        row = self.rows("x&y #日本語", "web")[0]
        self.assertEqual(row["value"], "https://example.org/?q=x%26y%20%23%E6%97%A5%E6%9C%AC%E8%AA%9E")
        with patch.object(backend, "spawn") as spawn:
            backend.activate(row, {})
        spawn.assert_called_once_with("xdg-open", row["value"])

    def test_window_selection_focuses_the_niri_id(self):
        row = self.rows("Zen", "window")[0]
        with patch.object(backend, "run") as run:
            backend.activate(row, {})
        run.assert_called_once_with("niri", "msg", "action", "focus-window", "--id", "42")
        self.assertEqual(row["detail"], "Zen · 2")

    def test_niri_workspace_and_window_queries_resolve_workspace_names(self):
        workspaces = [
            {"id": 3, "idx": 2, "name": None, "is_focused": False},
            {"id": 9, "idx": 1, "name": "Notes", "is_focused": True},
        ]
        windows = [
            {"id": 42, "title": "Draft", "app_id": "kitty", "workspace_id": 9},
            {"id": 43, "title": None, "app_id": None, "workspace_id": 3},
            {"id": 44, "title": "New", "app_id": "kitty", "workspace_id": None},
            {"id": 45, "title": "Scratchpad", "app_id": "moi-scratchpad", "workspace_id": 9},
        ]
        reply = {"workspaces": workspaces, "windows": windows}
        with patch.object(backend, "niri_json", side_effect=reply.__getitem__):
            self.assertEqual(backend.search_workspace(), workspaces[1])
            self.assertEqual([window["workspace_name"] for window in backend.search_windows()], ["Notes", "2", ""])

    def test_clipboard_selection_decodes_binary_and_promotes_without_pasting(self):
        row = self.rows("日本語", "clip")[0]
        with patch.object(backend, "run", return_value=b"\x89PNG\x00") as run:
            backend.activate(row, {})
        self.assertEqual(run.call_args_list[0].args, ("cliphist", "decode"))
        self.assertEqual(run.call_args_list[1].args, ("wl-copy",))
        self.assertEqual(run.call_args_list[1].kwargs["data"], b"\x89PNG\x00")
        self.assertEqual(run.call_args_list[2].args, ("cliphist", "store"))

    def test_many_apps_do_not_hide_other_categories(self):
        self.apps *= 100
        self.assertEqual([row["kind"] for row in self.rows("e")],
                         ["window"] + ["app"] * 25 + ["clip", "clip", "web"])

    def test_empty_global_and_web_have_no_candidates(self):
        for text in ("", "  "):
            with self.subTest(text=text):
                self.assertEqual(self.rows(text), [])
                self.assertEqual(self.rows(text, "web"), [])

    def test_empty_local_modes_list_their_candidates(self):
        for kind in ("app", "window", "clip"):
            with self.subTest(kind=kind):
                self.assertEqual({row["kind"] for row in self.rows("", kind)}, {kind})

    def test_search_text_is_literal_in_every_mode(self):
        self.assertEqual([row["label"] for row in self.rows("$ 日本語")], ["$ 日本語"])
        self.assertEqual([row["label"] for row in self.rows("$", "clip")], ["$(touch /tmp/should-not-exist)"])


class ShortcutTests(unittest.TestCase):
    def test_reads_desktop_shortcuts(self):
        rows = backend.shortcut_rows()
        self.assertIn({"keys": "Super (release)", "description": "Toggle search"}, rows)
        self.assertIn({"keys": "Super + B", "description": "Toggle touchpad"}, rows)


class BrightnessTests(unittest.TestCase):
    def test_keyboard_steps_keep_a_five_percent_raw_minimum(self):
        for maximum, floor in ((100, 5), (255, 13), (1, 1), (96000, 4800)):
            for action, step in (("brightness-down", "5%-"), ("brightness-up", "5%+")):
                with self.subTest(maximum=maximum, action=action), patch.object(
                        backend, "run", return_value=str(maximum).encode()) as run:
                    backend.control(action)
                    self.assertEqual(run.call_args.args,
                                     ("brightnessctl", "--class=backlight", f"--min-value={floor}", "set", step))

    def test_slider_clamps_zero_and_audio_needs_no_backlight(self):
        with patch.object(backend, "run", return_value=b"255") as run:
            backend.set_level("brightness", 0)
            self.assertEqual(run.call_args.args,
                             ("brightnessctl", "--class=backlight", "--min-value=13", "set", "5%"))
        with patch.object(backend, "run") as run:
            backend.control("volume-down")
            run.assert_called_once_with("wpctl", "set-volume", "@DEFAULT_AUDIO_SINK@", "5%-")


class VisibilityTests(unittest.TestCase):
    def test_permanent_bar_survives_overlay_and_osd_but_can_be_hidden(self):
        state = backend.BarState(pinned=True)
        state.close()
        state.expire(state.flash())
        self.assertTrue(state.bar)
        state.toggle()
        self.assertFalse(state.bar)
        state.expire(state.flash())
        self.assertFalse(state.bar)

    def test_osd_timeout_does_not_close_pinned_bar(self):
        state = backend.BarState()
        state.show()
        state.expire(state.flash())
        self.assertTrue(state.open)
        self.assertTrue(state.bar)

    def test_old_timer_cannot_hide_new_osd_or_reopened_bar(self):
        state = backend.BarState()
        old = state.flash()
        new = state.flash()
        state.expire(old)
        self.assertTrue(state.bar)
        state.expire(new)
        self.assertFalse(state.bar)
        old = state.flash()
        state.close()
        state.show()
        state.expire(old)
        self.assertTrue(state.bar)

    def test_super_toggle_needs_no_panel_state(self):
        state = backend.BarState()
        state.toggle()
        self.assertTrue(state.bar)
        state.toggle()
        self.assertFalse(state.bar)


class RenderTests(unittest.TestCase):
    def test_readable_text_and_selection_contrast(self):
        theme = palette(json.loads((FILES / "config/theme.json").read_text()))
        def luminance(color):
            values = [int(color[i:i+2], 16) / 255 for i in (1, 3, 5)]
            linear = [v / 12.92 if v <= .04045 else ((v + .055) / 1.055) ** 2.4 for v in values]
            return sum(v * weight for v, weight in zip(linear, (.2126, .7152, .0722)))
        for foreground, background in (("foreground", "surface"), ("muted", "surface"),
                                       ("foreground", "raised"), ("background", "accent")):
            a, b = sorted((luminance(theme[foreground]), luminance(theme[background])))
            self.assertGreaterEqual((b + .05) / (a + .05), 4.5, (foreground, background))

    def test_applications_run_in_independent_session_units(self):
        with patch.object(backend.subprocess, "Popen") as popen:
            backend.spawn("kitty")
        self.assertEqual(popen.call_args.args[0], ("uwsm", "app", "-t", "service", "--", "kitty"))

    def test_render_is_complete_and_does_not_rewrite_unchanged_themes(self):
        with tempfile.TemporaryDirectory() as output:
            backend.render(output)
            files = [p for p in Path(output).rglob("*") if p.is_file()]
            self.assertTrue((Path(output) / "waybar.json").is_file())
            self.assertTrue((Path(output) / "icons/battery_full.svg").is_file())
            self.assertTrue((Path(output) / "icons/apps.svg").is_file())
            self.assertTrue((Path(output) / "icons/filter_none.svg").is_file())
            self.assertIn("あ", (Path(output) / "icons/fcitx_mozc_hiragana.svg").read_text())
            bar = json.loads((Path(output) / "waybar.json").read_text())
            self.assertIn("niri/workspaces", bar["modules-left"])
            self.assertIn("file://", (Path(output) / "waybar.css").read_text())
            self.assertIn("keyboard-jp", (Path(output) / "fcitx-profile").read_text())
            before = {p.name: p.stat().st_mtime_ns for p in files}
            backend.render(output)
            for path in files:
                self.assertNotIn("{{", path.read_text())
                if path.name in before:
                    self.assertEqual(path.stat().st_mtime_ns, before[path.name])


class BadgeTests(unittest.TestCase):
    def test_badge_is_a_number_without_a_text_prefix(self):
        with tempfile.TemporaryDirectory() as directory, patch.dict(os.environ, {
            "XDG_RUNTIME_DIR": directory,
        }):
            folder = Path(directory) / "moi-desktop"
            folder.mkdir()
            (folder / "notifications.json").write_text('{"count": 37}')
            self.assertEqual(status.badge(), {"text": "37", "class": "pending"})
            (folder / "notifications.json").write_text("invalid")
            self.assertEqual(status.badge(), {"text": "0", "class": "quiet"})


if __name__ == "__main__":
    unittest.main()
