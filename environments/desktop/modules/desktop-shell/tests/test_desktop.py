"""Run in the devcontainer: python3 -m unittest discover -s .../tests."""

import json
import os
from pathlib import Path
import re
import subprocess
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
        self.windows = [{"address": "0xabc", "title": "日本語 — Zen", "class": "zen",
                         "workspace": {"name": "2"}}]
        self.clips = ["10\t日本語 copied", "11\t$(touch /tmp/should-not-exist)"]

    def rows(self, text):
        return backend.search_rows(text, self.apps, self.windows, self.clips,
                                   "https://example.org/?q={query}")

    def test_unprefixed_search_includes_every_category(self):
        self.assertEqual({row["kind"] for row in self.rows("e")}, {"app", "window", "clip", "web"})

    def test_prefixes_and_unicode(self):
        for query, kind in (("@ zen", "app"), ("% 日本語", "window"),
                            ("$ 日本語", "clip"), ("& 日本語", "web")):
            with self.subTest(query=query):
                self.assertEqual([row["kind"] for row in self.rows(query)], [kind])

    def test_web_query_is_encoded_not_interpreted(self):
        row = self.rows("& x&y #日本語")[0]
        self.assertEqual(row["value"], "https://example.org/?q=x%26y%20%23%E6%97%A5%E6%9C%AC%E8%AA%9E")
        with patch.object(backend, "spawn") as spawn:
            backend.activate(row, {})
        spawn.assert_called_once_with("xdg-open", row["value"])

    def test_window_addresses_cannot_inject_lua(self):
        with self.assertRaises(ValueError):
            backend.selector('0xabc"}); os.execute("bad")')

    def test_clipboard_selection_decodes_binary_and_promotes_without_pasting(self):
        row = self.rows("$ 日本語")[0]
        with patch.object(backend, "run", return_value=b"\x89PNG\x00") as run:
            backend.activate(row, {})
        self.assertEqual(run.call_args_list[0].args, ("cliphist", "decode"))
        self.assertEqual(run.call_args_list[1].args, ("wl-copy",))
        self.assertEqual(run.call_args_list[1].kwargs["data"], b"\x89PNG\x00")
        self.assertEqual(run.call_args_list[2].args, ("cliphist", "store"))

    def test_many_apps_do_not_hide_other_categories(self):
        self.apps *= 100
        self.assertEqual({row["kind"] for row in self.rows("e")}, {"app", "window", "clip", "web"})

    def test_only_empty_input_has_no_candidates(self):
        for text in ("", "  "):
            with self.subTest(text=text):
                self.assertEqual(self.rows(text), [])

    def test_bare_prefixes_show_their_scope_immediately(self):
        for text, expected in (("@", "app"), ("% ", "window"), ("$", "clip"), ("& ", "web")):
            with self.subTest(text=text):
                rows = self.rows(text)
                self.assertTrue(rows)
                self.assertEqual({row["kind"] for row in rows}, {expected})


class ShortcutTests(unittest.TestCase):
    def test_reads_active_super_bindings_including_local_overrides_and_release(self):
        bindings = [
            {"modmask": 64, "key": "B", "description": "Toggle touchpad"},
            {"modmask": 69, "key": "1", "description": "Send window"},
            {"modmask": 0, "key": "Super_R", "release": True, "description": "Toggle search"},
            {"modmask": 8, "key": "Tab", "description": "Other shortcut"},
            {"modmask": 64, "key": "F12", "dispatcher": "exec", "arg": "local-tool", "submap": "custom"},
            {"modmask": 64, "key": "", "keycode": 42, "description": "By keycode"},
        ]
        with patch.object(backend, "hypr_json", return_value=bindings) as query:
            rows = backend.shortcut_rows()
        query.assert_called_once_with("binds")
        self.assertEqual(len(rows), 5)
        self.assertIn({"keys": "Super + B", "description": "Toggle touchpad"}, rows)
        self.assertIn({"keys": "Super + Ctrl + Shift + 1", "description": "Send window"}, rows)
        self.assertIn({"keys": "Super_R (release)", "description": "Toggle search"}, rows)
        self.assertIn({"keys": "Super + F12", "description": "exec local-tool · custom"}, rows)
        self.assertIn({"keys": "Super + code:42", "description": "By keycode"}, rows)


class ZenCloseTests(unittest.TestCase):
    def test_confirmation_closes_original_zen_even_when_another_window_has_focus(self):
        for class_name in ("zen", "zen-browser"):
            with self.subTest(class_name=class_name), patch.object(backend, "hypr_json", return_value=[
                    {"address": "0xdef", "class": class_name}, {"address": "0xabc", "class": "kitty"}
            ]), patch.object(backend, "dispatch") as dispatch:
                backend.close_zen("0xdef")
                dispatch.assert_called_once_with('hl.dsp.window.close({window="address:0xdef"})')

    def test_missing_or_non_zen_target_is_never_closed(self):
        for clients in ([], [{"address": "0xdef", "class": "kitty"}],
                        [{"address": "0xabc", "class": "zen"}]):
            with self.subTest(clients=clients), patch.object(backend, "hypr_json", return_value=clients), \
                    patch.object(backend, "dispatch") as dispatch:
                backend.close_zen("0xdef")
                dispatch.assert_not_called()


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


class WorkspaceTests(unittest.TestCase):
    def test_group_empty_named_and_extra_workspaces_without_scratchpad(self):
        windows = [
            {"address": "0xa", "workspace": {"id": 1}},
            {"address": "0xb", "workspace": {"id": 1}},
            {"address": "0xc", "workspace": {"id": -99, "name": "special:moi-scratch"}},
            {"address": "0xd", "workspace": {"id": 12, "name": "Notes"}},
        ]
        state = {"workspaces": [{"id": 1, "position": 1}, {"id": 8, "position": 2}, {"id": 12, "position": 3}]}
        with patch.object(backend, "workspace_state", return_value=state):
            cards = backend.workspace_cards([{"id": 1, "name": "Browser"}, {"id": -99}], windows, {"id": 12})
        self.assertEqual([c["id"] for c in cards], [1, 8, 12])
        self.assertEqual(len(cards[0]["windows"]), 2)
        self.assertEqual(cards[0]["name"], "1 · Browser")
        self.assertEqual(cards[1]["windows"], [])
        self.assertTrue(cards[-1]["active"])

    def test_workspace_snapshot_ignores_special_workspace_without_id(self):
        special = {"type": "special", "name": "special:moi-scratch"}
        normal_window = {"address": "0xa", "workspace": {"id": 2}}
        reply = {
            "activewindow": normal_window,
            "workspaces": [{"id": 7, "name": "Notes"}, special, {"id": 2, "name": "2"}],
            "clients": [normal_window, {"address": "0xb", "workspace": special}],
            "activeworkspace": {"id": 2},
        }
        state = {"workspaces": [{"id": 7, "position": 1}, {"id": 2, "position": 2}]}
        for saved_state, expected in ((state, [(7, "1 · Notes"), (2, "2")]),
                                      (None, [(2, "1"), (7, "2 · Notes")])):
            with self.subTest(saved_state=saved_state):
                with patch.object(backend, "workspace_state", return_value=saved_state), \
                     patch.object(backend, "hypr_json", side_effect=reply.__getitem__):
                    cards, address = backend.workspace_snapshot()
                self.assertEqual([(card["id"], card["name"]) for card in cards], expected)
                self.assertEqual([card["id"] for card in cards if card["active"]], [2])
                self.assertEqual([window for card in cards for window in card["windows"]], [normal_window])
                self.assertEqual(address, "0xa")

    def test_thumbnail_preserves_arrangement_and_fits_negative_monitor_coordinates(self):
        windows = [{"at": [-1200, 100], "size": [600, 800]},
                   {"at": [-600, 100], "size": [600, 800]}]
        tiles = backend.window_tiles(windows, 240, 120)
        self.assertLess(tiles[0][1], tiles[1][1])
        self.assertEqual(tiles[0][2], tiles[1][2])
        for _, x, y, width, height in tiles:
            self.assertGreaterEqual(x, 0)
            self.assertGreaterEqual(y, 0)
            self.assertLessEqual(x + width, 240)
            self.assertLessEqual(y + height, 120)
        self.assertEqual(backend.window_tiles([], 240, 120), [])

    def test_move_uses_original_window_and_explicit_follow(self):
        with patch.object(backend, "run", return_value=b"ok\n") as run:
            backend.move_to_workspace("0xabc", 3, follow=False)
        run.assert_called_once_with("hyprctl", "eval", 'moi.action("move",3,"0xabc",false)')
        for value in (0, -99, "1", True):
            with self.assertRaises(ValueError):
                backend.move_to_workspace("0xabc", value)

    def test_search_scope_excludes_unrelated_special_windows(self):
        windows = [{"address": "0xa", "workspace": {"id": 1}},
                   {"address": "0xb", "workspace": {"id": 2}},
                   {"address": "0xc", "workspace": {"id": -99, "name": "special:moi-scratch"}},
                   {"address": "0xd", "workspace": {"id": -98}}]
        with patch.object(backend, "workspace_state", return_value={}):
            self.assertEqual(backend.scoped_windows(windows, 1), windows[:1])
            self.assertEqual(backend.scoped_windows(windows), windows[:3])

    def test_logical_positions_do_not_follow_numeric_ids(self):
        state = {"workspaces": [{"id": 7, "position": 1}, {"id": 2, "position": 2}]}
        with patch.object(backend, "workspace_state", return_value=state):
            cards = backend.workspace_cards([], [], {"id": 2})
        self.assertEqual([(c["id"], c["name"]) for c in cards], [(7, "1"), (2, "2")])
        self.assertTrue(cards[1]["active"])

    def test_controller_failure_is_reported(self):
        with patch.object(backend, "run", return_value=b"Lua error"):
            with self.assertRaisesRegex(RuntimeError, "Lua error"):
                backend.workspace_action("next")


class ScratchTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.pad = backend.Scratchpad(self.temp.name)
        self.old = {"address": "0xabc", "pid": 123, "class": "moi-scratchpad",
                    "workspace": {"name": "special:moi-scratch"}}
        self.active = {"address": "0xdef", "pid": 456, "class": "kitty",
                       "workspace": {"name": "2"}}
        self.clients = [self.old, self.active]
        self.commands = []
        self.monitor = {"name": "TEST-1", "x": 0, "y": 0, "focused": True, "width": 2000, "height": 1200, "scale": 1.25,
                        "specialWorkspace": {"name": ""}}

    def query(self, what):
        return {"clients": self.clients, "activeworkspace": {"id": 2},
                "activewindow": self.active,
                "monitors": [self.monitor]}[what]

    def dispatch(self, command):
        self.commands.append(command)
        match = re.search(r'address:(0x[0-9a-f]+)', command)
        target = next((w for w in self.clients if match and w["address"] == match[1]), None)
        if target and "window.fullscreen_state" in command:
            self.assertIn("internal=0,client=0", command)
            target["fullscreen"] = target["fullscreenClient"] = 0
        if target and any(name in command for name in ("window.resize", "window.float")):
            if target.get("fullscreen", 0) or target.get("fullscreenClient", 0):
                raise RuntimeError("Window is fullscreen")
        if target and "window.resize" in command:
            size = re.search(r'x=(\d+),y=(\d+)', command)
            target["size"] = [int(size[1]), int(size[2])]
        if target and "window.move" in command:
            position = re.search(r'x=(\d+),y=(\d+)', command)
            if position:
                target["at"] = [int(position[1]), int(position[2])]
        if "window.close" in command:
            self.clients.remove(self.old)

    def execute(self, action):
        with patch.object(backend, "hypr_json", side_effect=self.query), \
             patch.object(backend, "dispatch", side_effect=self.dispatch):
            self.pad.execute(action)

    def test_tile_releases_scratch_ownership_without_closing_terminal(self):
        self.pad.remember(self.old)
        self.execute("tile")
        self.assertFalse(self.pad.path.exists())
        self.assertIn(self.old, self.clients)
        self.assertTrue(any("workspace=2" in c for c in self.commands))
        self.assertTrue(any('tag="-moi-scratch"' in c for c in self.commands))

    def launch(self, identity):
        pid = 789 + len(self.clients)
        Path(identity).write_text(str(pid))
        self.clients.append({"address": hex(pid), "pid": pid, "class": "kitty", "floating": True,
                             "workspace": {"name": "special:moi-scratch"}, "fullscreen": 0, "fullscreenClient": 0})

    def test_launch_rules_apply_before_mapping_without_persistent_suppression(self):
        identity = Path(self.temp.name) / "pid with spaces"
        with patch.object(backend, "hypr_json", side_effect=self.query), patch.object(backend, "dispatch") as dispatch:
            self.pad.launch(identity)
        expression = dispatch.call_args.args[0]
        command, end = json.JSONDecoder().raw_decode(expression[len("hl.dsp.exec_cmd("):])
        self.assertIn('env HL_EXEC_RULE_TOKEN="$HL_EXEC_RULE_TOKEN"', command)
        self.assertIn(backend.shlex.quote(str(identity)), command)
        self.assertNotIn("--class", command)
        self.assertNotIn("suppress_event", expression)
        self.assertIn('workspace="special:moi-scratch silent",float=true,no_initial_focus=true', expression)
        self.assertIn('fullscreen_state="0 0",monitor="TEST-1",size={1280,768},move={160,24}', expression)

    def test_waits_for_initial_rules_before_changing_geometry(self):
        mapped = False
        def launch(identity):
            self.launch(identity)
            self.clients[-1].update(floating=False, fullscreen=1, fullscreenClient=1,
                                    workspace={"name": "2"})
        def finish_mapping(_):
            nonlocal mapped
            mapped = True
            self.clients[-1].update(floating=True, fullscreen=0, fullscreenClient=0,
                                    workspace={"name": "special:moi-scratch"})
        def dispatch(command):
            self.assertTrue(mapped, "Do not manipulate a partially initialized window")
            self.dispatch(command)
        with patch.object(self.pad, "launch", side_effect=launch), \
             patch.object(backend.time, "sleep", side_effect=finish_mapping), \
             patch.object(backend, "hypr_json", side_effect=self.query), \
             patch.object(backend, "dispatch", side_effect=dispatch):
            self.pad.execute("toggle")
        self.assertTrue(self.pad.path.exists())

    def test_launch_token_survives_service_environment_reset(self):
        root = Path(self.temp.name)
        identity = root / "pid with spaces and $literal"
        report = root / "report"
        uwsm = root / "uwsm"
        uwsm.write_text("#!" + backend.sys.executable + "\n" +
                        "import os, sys\n" +
                        "assert sys.argv[1:6] == ['app', '-t', 'service', '--', 'env']\n" +
                        "os.environ.pop('HL_EXEC_RULE_TOKEN', None)\n" +
                        "os.execvp('env', sys.argv[5:])\n")
        kitty = root / "kitty"
        kitty.write_text("#!" + backend.sys.executable + "\n" +
                         "import json, os, sys\nfrom pathlib import Path\n" +
                         "Path(os.environ['MOI_PID_REPORT']).write_text(json.dumps([os.getpid(), os.environ['HL_EXEC_RULE_TOKEN'], sys.argv[1:]]))\n")
        uwsm.chmod(0o755)
        kitty.chmod(0o755)
        with patch.object(backend, "hypr_json", side_effect=self.query), patch.object(backend, "dispatch") as dispatch:
            self.pad.launch(identity)
        expression = dispatch.call_args.args[0]
        command, _ = json.JSONDecoder().raw_decode(expression[len("hl.dsp.exec_cmd("):])
        env = {**os.environ, "PATH": str(root) + os.pathsep + os.environ["PATH"],
               "MOI_PID_REPORT": str(report), "HL_EXEC_RULE_TOKEN": "launch-only-token"}
        subprocess.run(("sh", "-c", command), env=env, check=True, timeout=5, capture_output=True)
        pid, token, args = json.loads(report.read_text())
        self.assertEqual(pid, int(identity.read_text()))
        self.assertEqual(token, "launch-only-token")
        self.assertEqual(args, ["--start-as", "normal", "--override", "remember_window_size=no"])

    def test_repeated_release_and_start_uses_normal_kitty_and_original_geometry(self):
        self.pad.remember(self.old)
        with patch.object(self.pad, "launch", side_effect=self.launch) as spawn:
            for _ in range(3):
                self.execute("tile")
                old = list(self.clients)
                self.execute("toggle")
                current = self.clients[-1]
                self.assertEqual(current["class"], "kitty")
                self.assertEqual(current["size"], [1280, 768])
                self.assertEqual(current["at"], [160, 24])
                self.assertTrue(all(w in self.clients for w in old))
                self.assertEqual(json.loads(self.pad.path.read_text())["pid"], current["pid"])
            self.assertEqual(spawn.call_count, 3)

    def test_display_failure_retries_same_initialized_window(self):
        with patch.object(self.pad, "launch", side_effect=self.launch) as launch:
            with patch.object(self.pad, "show", side_effect=RuntimeError("display failed")):
                with self.assertRaisesRegex(RuntimeError, "display failed"):
                    self.execute("toggle")
            saved = self.pad.path.read_text()
            self.execute("show")
            self.assertEqual(launch.call_count, 1)
            self.assertEqual(self.pad.path.read_text(), saved)

    def test_startup_timeout_does_not_prevent_next_launch(self):
        with patch.object(self.pad, "launch"), patch.object(backend.time, "sleep"):
            with self.assertRaisesRegex(RuntimeError, "initial floating state"):
                self.execute("toggle")
        self.assertFalse(self.pad.path.exists())
        with patch.object(self.pad, "launch", side_effect=self.launch):
            self.execute("toggle")
        self.assertTrue(self.pad.path.exists())

    def test_show_does_not_hide_visible_scratchpad(self):
        self.pad.remember(self.old)
        self.monitor["specialWorkspace"]["name"] = "special:moi-scratch"
        self.execute("show")
        self.assertFalse(any("toggle_special" in c for c in self.commands))

    def test_search_reopens_owned_scratchpad_without_toggling_it_away(self):
        self.pad.remember(self.old)
        self.monitor["specialWorkspace"]["name"] = "special:moi-scratch"
        with patch.object(backend, "configured_scratchpad", return_value=self.pad), \
             patch.object(backend, "hypr_json", side_effect=self.query), \
             patch.object(backend, "dispatch", side_effect=self.dispatch):
            backend.activate({"kind": "window", "value": self.old["address"]}, {})
        self.assertFalse(any("toggle_special" in c for c in self.commands))
        self.assertTrue(any("hl.dsp.focus" in c for c in self.commands))

    def test_launch_wrapper_preserves_pid_and_kitty_class(self):
        identity = Path(self.temp.name) / "pid"
        with patch.object(backend.os, "execvp") as execute:
            backend.launch_kitty(identity)
        self.assertEqual(int(identity.read_text()), os.getpid())
        execute.assert_called_once_with("kitty", ("kitty", "--start-as", "normal", "--override", "remember_window_size=no"))

    def test_real_exec_wrapper_reports_the_client_pid(self):
        root = Path(self.temp.name)
        identity, report = root / "identity", root / "report"
        kitty = root / "kitty"
        kitty.write_text("#!" + backend.sys.executable + "\n" +
                         "import json, os, sys\n" +
                         "from pathlib import Path\n" +
                         "Path(os.environ['MOI_PID_REPORT']).write_text(json.dumps([os.getpid(), sys.argv[1:]]))\n")
        kitty.chmod(0o755)
        env = {**os.environ, "PATH": str(root) + os.pathsep + os.environ["PATH"],
               "MOI_PID_REPORT": str(report)}
        subprocess.run((backend.sys.executable, str(FILES / "backend.py"), "launch-kitty", str(identity)),
                       env=env, check=True, timeout=5, capture_output=True)
        pid, args = json.loads(report.read_text())
        self.assertEqual(pid, int(identity.read_text()))
        self.assertEqual(args, ["--start-as", "normal", "--override", "remember_window_size=no"])

    def test_adopt_replaces_old_scratch_and_scales_size(self):
        self.pad.remember(self.old)
        self.execute("adopt")
        self.assertNotIn(self.old, self.clients)
        self.assertEqual(json.loads(self.pad.path.read_text())["address"], "0xdef")
        self.assertTrue(any("x=1280,y=768" in c for c in self.commands))
        self.assertTrue(any("x=160,y=24" in c for c in self.commands))
        self.assertLess(next(i for i, c in enumerate(self.commands) if "toggle_special" in c),
                        next(i for i, c in enumerate(self.commands) if "window.resize" in c))

    def test_non_terminal_adoption_never_closes_old_scratch(self):
        self.pad.remember(self.old)
        self.active["class"] = "zen"
        with self.assertRaises(RuntimeError):
            self.execute("adopt")
        self.assertEqual(self.commands, [])

    def test_reused_address_with_other_pid_is_not_owned(self):
        self.pad.remember(self.old)
        self.old["pid"] = 999
        with patch.object(backend, "hypr_json", side_effect=self.query):
            self.assertIsNone(self.pad.current())

    def test_reported_maximized_scratchpad_at_scale_two_is_recovered(self):
        self.monitor.update(width=2560, height=1600, scale=2, reserved=[0, 0, 0, 0])
        self.old.update(fullscreen=1, fullscreenClient=1, floating=True, size=[1278, 798], at=[1, 1])
        self.pad.remember(self.old)
        self.execute("toggle")
        self.assertEqual(self.old["fullscreen"], 0)
        self.assertEqual(self.old["fullscreenClient"], 0)
        self.assertEqual(self.old["size"], [1024, 640])
        self.assertEqual(self.old["at"], [128, 24])

    def test_adopting_fullscreen_terminal_clears_both_states_before_resize(self):
        self.active.update(fullscreen=2, fullscreenClient=2)
        self.execute("adopt")
        self.assertEqual(self.active["fullscreen"], 0)
        self.assertEqual(self.active["fullscreenClient"], 0)
        self.assertEqual(self.active["size"], [1280, 768])

    def test_tiling_maximized_scratchpad_clears_fullscreen_before_float(self):
        self.old.update(fullscreen=1, fullscreenClient=1)
        self.pad.remember(self.old)
        self.execute("tile")
        self.assertEqual(self.old["fullscreen"], 0)
        self.assertFalse(self.pad.path.exists())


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
            self.assertIn("あ", (Path(output) / "icons/fcitx_mozc_hiragana.svg").read_text())
            self.assertIn('keyboard_layout = "jp"', (Path(output) / "settings.lua").read_text())
            self.assertIn("keyboard-jp", (Path(output) / "fcitx-profile").read_text())
            before = {p.name: p.stat().st_mtime_ns for p in files}
            backend.render(output)
            for path in files:
                self.assertNotIn("{{", path.read_text())
                if path.name in before:
                    self.assertEqual(path.stat().st_mtime_ns, before[path.name])


class WindowTests(unittest.TestCase):
    def test_scaled_rotated_monitor_uses_logical_top_edge(self):
        monitor = {"width": 1200, "height": 2000, "scale": 1.25, "transform": 1,
                   "x": 100, "y": 200, "reserved": [8, 32, 8, 8]}
        self.assertEqual(backend.scratch_geometry(monitor, {"width": .8, "height": .8, "top": 24}),
                         (266, 256, 1267, 736))

    def test_preview_uses_stable_toplevel_id_and_never_screen_crops(self):
        with patch.object(backend.subprocess, "run") as run:
            run.return_value.returncode = 0
            run.return_value.stdout = b"\x89PNG\r\n\x1a\nfixture"
            self.assertIsNotNone(backend.capture_preview({"stableId": "stable-window"}))
        self.assertEqual(run.call_args.args[0][:3], ("grim", "-T", "stable-window"))
        self.assertEqual(run.call_args.kwargs["timeout"], 2)

    def test_missing_or_invalid_preview_id_does_not_capture_the_screen(self):
        with patch.object(backend.subprocess, "run") as run:
            self.assertIsNone(backend.capture_preview({}))
            self.assertIsNone(backend.capture_preview({"stableId": "--output=screen"}))
        run.assert_not_called()

    def test_preview_failure_is_an_explicit_fallback(self):
        with patch.object(backend.subprocess, "run", side_effect=backend.subprocess.TimeoutExpired("grim", 2)):
            self.assertIsNone(backend.capture_preview({"stableId": "window"}))


class BadgeTests(unittest.TestCase):
    def test_badge_is_a_number_without_a_text_prefix(self):
        with tempfile.TemporaryDirectory() as directory, patch.dict(os.environ, {
            "XDG_RUNTIME_DIR": directory, "HYPRLAND_INSTANCE_SIGNATURE": "fixture",
        }):
            folder = Path(directory) / "moi-desktop-fixture"
            folder.mkdir()
            (folder / "notifications.json").write_text('{"count": 37}')
            self.assertEqual(status.badge(), {"text": "37", "class": "pending"})
            (folder / "notifications.json").write_text("invalid")
            self.assertEqual(status.badge(), {"text": "0", "class": "quiet"})


if __name__ == "__main__":
    unittest.main()
