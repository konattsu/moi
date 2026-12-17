"""Dedicated terminal and keyboard navigation around its holding workspace."""

from gi.repository import GLib

import backend


WORKSPACE_DIRECTIONS = {
    "FocusWorkspaceDown": 1,
    "FocusWorkspaceUp": -1,
    "FocusWindowOrWorkspaceDown": 1,
    "FocusWindowOrWorkspaceUp": -1,
    "MoveColumnToWorkspaceDown": 1,
    "MoveColumnToWorkspaceUp": -1,
    "MoveWorkspaceDown": 1,
    "MoveWorkspaceUp": -1,
}
WORKSPACE_ACTIONS = WORKSPACE_DIRECTIONS.keys() | {"FocusWorkspacePrevious"}


class Scratchpad:
    def __init__(self, overview):
        self.overview = overview
        self.workspaces = {}
        self.recent = {}
        self.launch_workspace = None
        self.launch_timeout = 0

    def workspace_list(self):
        return self.overview.request("Workspaces")["Workspaces"]

    def remember(self, workspace):
        if workspace["name"] == backend.SCRATCHPAD_WORKSPACE:
            return
        recent = self.recent.setdefault(workspace["output"], [])
        identity = workspace["id"]
        if not recent or recent[0] != identity:
            recent[:] = [identity, *[other for other in recent if other != identity][:1]]

    def observe(self, event):
        if changed := event.get("WorkspacesChanged"):
            initial = not self.workspaces
            self.workspaces = {ws["id"]: ws for ws in changed["workspaces"]}
            for workspace in self.workspaces.values():
                if workspace["is_active"]:
                    self.remember(workspace)
            stash = next((ws for ws in self.workspaces.values()
                          if ws["name"] == backend.SCRATCHPAD_WORKSPACE), None)
            if stash and stash["output"] is not None:
                # niri keeps an empty workspace at the end of each output.
                last_index = max(ws["idx"] for ws in self.workspaces.values()
                                 if ws["output"] == stash["output"])
                if last_index > 1 and stash["idx"] != last_index - 1:
                    self.overview.action("MoveWorkspaceToIndex", index=last_index - 1,
                                         reference={"Id": stash["id"]})
                if initial and stash["is_focused"]:
                    self.leave_stash(stash, self.workspaces.values())
        elif activated := event.get("WorkspaceActivated"):
            if workspace := self.workspaces.get(activated["id"]):
                self.remember(workspace)

        if self.launch_timeout:
            if changed := event.get("WindowOpenedOrChanged"):
                self.finish_launch(changed["window"])
            elif changed := event.get("WindowsChanged"):
                for window in changed["windows"]:
                    if self.finish_launch(window):
                        break

    def navigate(self, action, *, focused_id=None, **options):
        workspaces = self.workspace_list()
        current = next((ws for ws in workspaces if ws["is_focused"]), None)
        if current is None or (focused_id is not None and current["id"] != focused_id):
            return
        on_output = sorted((ws for ws in workspaces if ws["output"] == current["output"]),
                           key=lambda ws: ws["idx"])
        stash = next((ws for ws in on_output if ws["name"] == backend.SCRATCHPAD_WORKSPACE), None)
        if stash is None:
            self.overview.action(action, **options)
            return

        if action == "FocusWorkspacePrevious":
            candidates = {ws["id"] for ws in on_output if ws not in (stash, current)}
            if previous := next((identity for identity in self.recent.get(current["output"], [])
                                 if identity in candidates), None):
                self.overview.action("FocusWorkspace", reference={"Id": previous})
            return

        direction = WORKSPACE_DIRECTIONS[action]
        index = on_output.index(current) + direction
        neighbor = on_output[index] if 0 <= index < len(on_output) else None
        if action.startswith("MoveWorkspace") and current == stash:
            return
        if neighbor != stash:
            self.overview.action(action, **options)
            return

        index += direction
        target = on_output[index] if 0 <= index < len(on_output) else None
        if action.startswith("FocusWindowOrWorkspace"):
            self.overview.action("FocusWindowDown" if direction > 0 else "FocusWindowUp")
            if target is not None:
                selected = self.overview.focused_workspace()
                if not selected or selected["id"] != current["id"] or (
                        selected["active_window_id"] != current["active_window_id"]):
                    return
        if target is None:
            return
        reference = {"Id": target["id"]}
        if action.startswith("Focus"):
            self.overview.action("FocusWorkspace", reference=reference)
        elif action.startswith("MoveColumn"):
            self.overview.action("MoveColumnToWorkspace", reference=reference, **options)

    def toggle(self):
        if self.launch_timeout:
            return
        workspaces = self.workspace_list()
        stash = next((ws for ws in workspaces if ws["name"] == backend.SCRATCHPAD_WORKSPACE), None)
        if stash is None:
            raise ValueError("The scratchpad workspace is missing from the niri configuration.")
        current = next((ws for ws in workspaces if ws["is_focused"]), None)
        if current is None:
            return
        if current == stash:
            current = self.leave_stash(stash, workspaces)
            if current is None:
                return

        window = next((win for win in self.overview.request("Windows")["Windows"]
                       if win["app_id"] == backend.SCRATCHPAD_APP_ID), None)
        if window is None:
            backend.spawn(
                "kitty", "--single-instance", "--instance-group", backend.SCRATCHPAD_APP_ID,
                "--wait-for-single-instance-window-close", "--app-id", backend.SCRATCHPAD_APP_ID,
                "-o", "background_opacity=0.90",
            )
            self.launch_workspace = current["id"]
            self.launch_timeout = GLib.timeout_add_seconds(5, self.expire_launch)
        elif window["workspace_id"] == current["id"]:
            self.park(window, workspaces)
        else:
            self.show(window, current["id"])

    def park(self, window, workspaces):
        stash = next((ws for ws in workspaces if ws["name"] == backend.SCRATCHPAD_WORKSPACE), None)
        if stash is None:
            raise ValueError("The scratchpad workspace is missing from the niri configuration.")
        if stash["is_active"] and not stash["is_focused"]:
            current = next((ws for ws in workspaces if ws["is_focused"]), None)
            if current and self.leave_stash(stash, workspaces):
                self.overview.action("FocusWorkspace", reference={"Id": current["id"]})
        self.move(window, stash["id"])

    def leave_stash(self, stash, workspaces):
        target = min((ws for ws in workspaces if ws["output"] == stash["output"] and ws != stash),
                     key=lambda ws: ws["idx"], default=None)
        if target is not None:
            self.overview.action("FocusWorkspace", reference={"Id": target["id"]})
        return target

    def move(self, window, workspace):
        self.overview.action("MoveWindowToWorkspace", window_id=window["id"],
                             reference={"Id": workspace}, focus=False)

    def show(self, window, workspace):
        identity = window["id"]
        if window["workspace_id"] != workspace:
            self.move(window, workspace)
        self.overview.action("MoveWindowToFloating", id=identity)
        for dimension in ("Width", "Height"):
            self.overview.action(f"SetWindow{dimension}", id=identity, change={"SetProportion": 80})
        self.overview.action("CenterWindow", id=identity)
        self.overview.action("FocusWindow", id=identity)

    def finish_launch(self, window):
        if window["app_id"] != backend.SCRATCHPAD_APP_ID or window["workspace_id"] is None:
            return False
        target = self.launch_workspace
        GLib.source_remove(self.launch_timeout)
        self.cancel_launch()
        current = self.overview.focused_workspace()
        if current and current["id"] == target and not self.overview.is_open:
            self.show(window, target)
        return True

    def cancel_launch(self):
        self.launch_workspace = None
        self.launch_timeout = 0

    def expire_launch(self):
        self.cancel_launch()
        self.overview.desktop.error("Scratchpad: kitty did not open.")
        return GLib.SOURCE_REMOVE
