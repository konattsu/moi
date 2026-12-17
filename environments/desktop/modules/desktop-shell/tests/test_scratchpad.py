import sys
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

import gi

gi.require_versions({"Gtk": "3.0", "Gdk": "3.0", "GtkLayerShell": "0.1"})
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "files"))
from ui.niri_overview import Overview
from ui.niri_scratchpad import Scratchpad


class ScratchpadTests(unittest.TestCase):
    def setUp(self):
        self.stash = {"id": 10, "name": "scratchpad", "output": "eDP-1", "idx": 2,
                      "is_focused": False, "is_active": False, "active_window_id": None}
        self.current = {"id": 20, "name": None, "output": "eDP-1", "idx": 1,
                        "is_focused": True, "is_active": True, "active_window_id": 50}
        self.next = {"id": 30, "name": None, "output": "eDP-1", "idx": 3,
                     "is_focused": False, "is_active": False, "active_window_id": None}
        self.window = {"id": 40, "app_id": "moi-scratchpad", "workspace_id": 10}
        self.workspaces = [self.stash, self.current, self.next]
        self.windows = []
        self.overview = Mock(is_open=False)
        self.overview.request.side_effect = lambda query: {
            query: self.workspaces if query == "Workspaces" else self.windows,
        }
        self.overview.focused_workspace.return_value = self.current
        self.scratchpad = Scratchpad(self.overview)
        self.action = self.overview.action

    def test_keyboard_jumps_past_stash_to_empty_workspace(self):
        self.scratchpad.navigate("MoveWorkspaceDown")
        self.action.assert_not_called()
        self.scratchpad.navigate("FocusWorkspaceDown")
        self.action.assert_called_once_with("FocusWorkspace", reference={"Id": 30})
        self.scratchpad.navigate("MoveColumnToWorkspaceDown", focus=True)
        self.action.assert_called_with("MoveColumnToWorkspace", reference={"Id": 30}, focus=True)
        self.current["is_focused"] = False
        self.next["is_focused"] = True
        self.scratchpad.navigate("FocusWorkspaceUp")
        self.action.assert_called_with("FocusWorkspace", reference={"Id": 20})

    def test_overview_selects_a_window_before_jumping_past_stash(self):
        self.overview.focused_workspace.return_value = {**self.current, "active_window_id": 51}
        self.scratchpad.navigate("FocusWindowOrWorkspaceDown")
        self.action.assert_called_once_with("FocusWindowDown")
        self.overview.focused_workspace.return_value = self.current
        self.scratchpad.navigate("FocusWindowOrWorkspaceDown")
        self.action.assert_called_with("FocusWorkspace", reference={"Id": 30})

    def test_new_trailing_empty_workspace_moves_stash_below_new_work(self):
        self.scratchpad.observe({"WorkspacesChanged": {"workspaces": self.workspaces}})
        self.action.assert_not_called()
        self.next["active_window_id"] = 52
        empty = {**self.next, "id": 31, "idx": 4, "active_window_id": None}
        other_output = {**empty, "id": 100, "idx": 8, "output": "DP-1"}
        self.scratchpad.observe({"WorkspacesChanged": {"workspaces": [*self.workspaces, empty, other_output]}})
        self.action.assert_called_once_with("MoveWorkspaceToIndex", index=3, reference={"Id": 10})
        self.stash["idx"], self.next["idx"] = 3, 2
        self.scratchpad.observe({"WorkspacesChanged": {"workspaces": [*self.workspaces, empty, other_output]}})
        self.assertEqual(self.action.call_count, 1)

    def test_previous_workspace_ignores_stash_visits(self):
        self.scratchpad.observe({"WorkspacesChanged": {"workspaces": self.workspaces}})
        for identity in (30, 10, 20):
            self.scratchpad.observe({"WorkspaceActivated": {"id": identity}})
        self.scratchpad.navigate("FocusWorkspacePrevious")
        self.action.assert_called_once_with("FocusWorkspace", reference={"Id": 30})

    def test_toggle_moves_the_same_window_and_hides_without_following(self):
        self.windows.append(self.window)
        self.scratchpad.toggle()
        self.action.assert_any_call("MoveWindowToWorkspace", window_id=40, reference={"Id": 20}, focus=False)
        self.action.assert_called_with("FocusWindow", id=40)
        self.action.reset_mock()
        self.window["workspace_id"] = 20
        self.scratchpad.toggle()
        self.action.assert_called_once_with("MoveWindowToWorkspace", window_id=40,
                                          reference={"Id": 10}, focus=False)

    def test_rapid_first_toggle_only_starts_one_kitty(self):
        with (patch("backend.spawn") as spawn,
              patch("ui.niri_scratchpad.GLib.timeout_add_seconds", return_value=1),
              patch("ui.niri_scratchpad.GLib.source_remove")):
            self.scratchpad.toggle()
            self.scratchpad.toggle()
            self.scratchpad.observe({"WindowOpenedOrChanged": {"window": self.window}})
        spawn.assert_called_once_with(
            "kitty", "--single-instance", "--instance-group", "moi-scratchpad",
            "--wait-for-single-instance-window-close", "--app-id", "moi-scratchpad",
            "-o", "background_opacity=0.90",
        )
        self.action.assert_called_with("FocusWindow", id=40)
        self.assertFalse(self.scratchpad.launch_timeout)


class WorkspaceDeletionTests(unittest.TestCase):
    def setUp(self):
        self.overview = Overview.__new__(Overview)
        self.overview.deleting_workspaces = {}
        self.overview.desktop = Mock()
        self.overview.desktop.scratchpad = Scratchpad(self.overview)
        self.overview.action = Mock(side_effect=self.apply_action)
        self.workspace = {"id": 20, "name": None, "idx": 1, "output": "eDP-1", "is_focused": True}
        self.stash = {"id": 10, "name": "scratchpad", "idx": 2, "output": "eDP-1",
                      "is_focused": False, "is_active": False}
        self.empty = {"id": 30, "name": None, "idx": 3, "output": "eDP-1", "is_focused": False}
        self.windows = [{"id": 40, "app_id": "moi-scratchpad", "workspace_id": 20},
                        {"id": 50, "app_id": "kitty", "workspace_id": 20}]
        self.overview.request = lambda query: {
            "Workspaces": {"Workspaces": [self.workspace, self.stash, self.empty]},
            "Windows": {"Windows": self.windows},
        }[query]

    def apply_action(self, name, **options):
        if name == "MoveWindowToWorkspace":
            window = next(win for win in self.windows if win["id"] == options["window_id"])
            window["workspace_id"] = options["reference"]["Id"]

    def test_delete_parks_scratchpad_then_waits_for_normal_window(self):
        self.overview.delete_workspace(20)
        self.assertEqual([call.args[0] for call in self.overview.action.call_args_list],
                         ["MoveWindowToWorkspace", "CloseWindow"])
        self.assertEqual(self.windows[0]["workspace_id"], 10)
        self.overview.action.assert_called_with("CloseWindow", id=50)
        self.overview.action.reset_mock()

        self.windows.pop()
        self.overview.finish_workspace_deletions()
        self.overview.action.assert_called_once_with("FocusWorkspace", reference={"Id": 30})

    def test_reusing_a_pending_workspace_cancels_deletion(self):
        self.workspace["name"] = "work"
        self.overview.delete_workspace(20)
        self.overview.action.reset_mock()
        self.windows[1]["id"] = 51
        self.overview.finish_workspace_deletions()
        self.assertFalse(self.overview.deleting_workspaces)
        self.overview.action.assert_not_called()
