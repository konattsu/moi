"""Controls that augment niri's layout and Overview."""

import json
import socket

import backend
from gi.repository import Gdk, Gio, GLib, Gtk, GtkLayerShell
from .niri_scratchpad import WORKSPACE_ACTIONS


FOCUS_RING_OFF = b"layout { focus-ring { off; }; }\n"
FULL_WIDTH_BORDER = b'''window-rule {
    match is-focused=true
    border { active-color "transparent"; }
}
'''
TOUCHPAD_ON = b"// The desktop shell writes an override here while the touchpad is disabled.\n"
TOUCHPAD_OFF = b"input { touchpad { off; }; }\n"
WIDTH_PRESETS = (25, 50, 75, 100)
LAYOUT_GAP = 8
WIDTH_TOLERANCE = 1  # Logical pixels to allow for fractional scaling and rounding.


KEY_ACTIONS = {
    0: {
        Gdk.KEY_h: ("FocusColumnLeftOrLast", {}),
        Gdk.KEY_j: ("FocusWindowOrWorkspaceDown", {}),
        Gdk.KEY_k: ("FocusWindowOrWorkspaceUp", {}),
        Gdk.KEY_l: ("FocusColumnRightOrFirst", {}),
        Gdk.KEY_Left: ("FocusColumnLeftOrLast", {}),
        Gdk.KEY_Down: ("FocusWindowOrWorkspaceDown", {}),
        Gdk.KEY_Up: ("FocusWindowOrWorkspaceUp", {}),
        Gdk.KEY_Right: ("FocusColumnRightOrFirst", {}),
        Gdk.KEY_z: ("FocusWorkspacePrevious", {}),
        Gdk.KEY_c: ("CloseWindow", {}),
        Gdk.KEY_o: ("CloseOverview", {}),
        Gdk.KEY_Escape: ("CloseOverview", {}),
        Gdk.KEY_Return: ("CloseOverview", {}),
        Gdk.KEY_KP_Enter: ("CloseOverview", {}),
    },
    Gdk.ModifierType.MOD1_MASK: {
        Gdk.KEY_j: ("MoveWorkspaceDown", {}),
        Gdk.KEY_k: ("MoveWorkspaceUp", {}),
    },
    Gdk.ModifierType.SHIFT_MASK: {
        Gdk.KEY_h: ("MoveColumnLeft", {}),
        Gdk.KEY_l: ("MoveColumnRight", {}),
        Gdk.KEY_j: ("MoveColumnToWorkspaceDown", {"focus": True}),
        Gdk.KEY_k: ("MoveColumnToWorkspaceUp", {"focus": True}),
        # As in niri.kdl, niri clamps the index to the last workspace on this output.
        Gdk.KEY_n: ("MoveColumnToWorkspace", {"reference": {"Index": 255}, "focus": True}),
    },
    Gdk.ModifierType.CONTROL_MASK: {
        Gdk.KEY_j: ("SetColumnWidth", {"change": {"SetProportion": 50}}),
        Gdk.KEY_k: ("SetColumnWidth", {"change": {"SetProportion": 100}}),
        Gdk.KEY_t: ("ExpandColumnToAvailableWidth", {}),
        Gdk.KEY_bracketleft: ("CloseOverview", {}),
    },
}
WIDTH_STEP_KEYS = {Gdk.KEY_h: "narrower", Gdk.KEY_l: "wider"}
NON_REPEATING_KEYS = {
    (0, Gdk.KEY_c), (0, Gdk.KEY_f), (0, Gdk.KEY_o),
    (Gdk.ModifierType.CONTROL_MASK, Gdk.KEY_h),
    (Gdk.ModifierType.CONTROL_MASK, Gdk.KEY_l),
}


class Overview:
    def __init__(self, desktop, socket_path):
        self.desktop = desktop
        self.socket_path = socket_path
        config_directory = backend.ROOT.parent / "niri"
        self.focus_ring_config = config_directory / "moi-overview-focus.kdl"
        self.touchpad_config = config_directory / "moi-touchpad.kdl"
        self.focus_sync = 0
        self.windows = {}
        self.is_open = False
        self.after_close = None
        self.confirming = False
        self.deleting_workspaces = {}
        self.held_keys = set()
        client = Gio.SocketClient.new()
        client.set_timeout(2)
        self.connection = client.connect(Gio.UnixSocketAddress.new(socket_path), None)
        self.connection.get_output_stream().write_all(b'"EventStream"\n', None)
        # The stream is idle between compositor events.
        self.connection.get_socket().set_timeout(0)
        self.stream = Gio.DataInputStream.new(self.connection.get_input_stream())
        self.display = Gdk.Display.get_default()
        self.display.connect("monitor-added", self.monitor_added)
        self.display.connect("monitor-removed", self.monitor_removed)
        self.desktop.overlay.connect("notify::visible", self.overlay_visibility_changed)
        self.desktop.connect("shutdown", self.reset_focus_config)
        self.transparent = Gtk.CssProvider()
        self.transparent.load_from_data(b"window { background: transparent; }")
        self.read_event()

    def request(self, request):
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as connection:
            connection.settimeout(0.5)
            connection.connect(self.socket_path)
            connection.sendall(json.dumps(request).encode() + b"\n")
            with connection.makefile("rb") as stream:
                reply = json.loads(stream.readline())
        if "Err" in reply:
            raise ValueError(reply["Err"])
        return reply["Ok"]

    def action(self, name, **args):
        self.request({"Action": {name: args}})

    def read_event(self):
        self.stream.read_line_async(GLib.PRIORITY_DEFAULT, None, self.on_event)

    def on_event(self, stream, result):
        try:
            line, _ = stream.read_line_finish_utf8(result)
            if line is None:
                self.stop_events()
                return
            event = json.loads(line)
            if "Err" in event:
                raise ValueError(event["Err"])
            if self.desktop.scratchpad:
                try:
                    self.desktop.scratchpad.observe(event)
                except (OSError, ValueError) as error:
                    self.desktop.error(f"Scratchpad: {error}")
            if self.deleting_workspaces and event.keys() & {
                "WorkspacesChanged", "WindowsChanged", "WindowClosed", "WindowOpenedOrChanged",
            }:
                try:
                    self.finish_workspace_deletions()
                except (OSError, ValueError) as error:
                    self.desktop.error(f"Delete workspace: {error}")
            if state := event.get("OverviewOpenedOrClosed"):
                self.set_open(state["is_open"])
            elif not self.is_open and event.keys() & {
                "WindowsChanged", "WindowOpenedOrChanged", "WindowClosed", "WindowFocusChanged",
                "WindowLayoutsChanged", "WorkspaceActivated", "WorkspacesChanged",
            }:
                self.schedule_focus_sync()
        except (GLib.Error, ValueError) as error:
            self.stop_events()
            self.desktop.error(f"Overview event stream: {error}")
            return
        self.read_event()

    def stop_events(self):
        if self.after_close is not None:
            self.after_close = None
            self.desktop.close()
        self.set_open(False)

    def close_if_open(self, after_close=None):
        try:
            is_open = self.request("OverviewState")["OverviewState"]["is_open"]
            if not is_open and not self.is_open:
                return False
            self.after_close = after_close
            if is_open:
                self.action("CloseOverview")
        except (OSError, ValueError) as error:
            self.after_close = None
            if after_close is not None:
                self.desktop.close()
            self.desktop.error(f"Close Overview: {error}")
        return True

    def set_open(self, is_open):
        self.is_open = is_open
        if is_open and (self.desktop.mode == "search" or
                        (self.desktop.search_request is not None and self.after_close is None)):
            self.desktop.close()
        if not is_open and self.confirming:
            self.confirming = False
            if self.desktop.mode == "confirm":
                self.desktop.close()
        self.update_capture()
        if not is_open and self.after_close is not None:
            callback, self.after_close = self.after_close, None
            callback()

    def overlay_visibility_changed(self, overlay, _property):
        if not overlay.get_visible():
            self.confirming = False
        if self.is_open:
            self.update_capture()

    def captures_keys(self):
        return self.is_open and not self.desktop.overlay.get_visible()

    def write_config(self, path, contents):
        if path.read_bytes() != contents:
            GLib.file_set_contents(str(path), contents)
            self.action("LoadConfigFile")

    def toggle_touchpad(self):
        disabled = self.touchpad_config.read_bytes() == TOUCHPAD_OFF
        self.write_config(self.touchpad_config, TOUCHPAD_ON if disabled else TOUCHPAD_OFF)

    def focused_width(self):
        if self.is_open:
            # Overview takes keyboard focus. The workspace still tracks its selected window.
            workspace = self.focused_workspace()
            if not workspace or workspace["active_window_id"] is None:
                return None
            selected_id = workspace["active_window_id"]
            windows = self.request("Windows")["Windows"]
            window = next((window for window in windows if window["id"] == selected_id), None)
        else:
            window = self.request("FocusedWindow")["FocusedWindow"]
        if not window:
            return None
        output = self.request("FocusedOutput")["FocusedOutput"]
        if not output or not output["logical"]:
            return None

        # The session has no horizontal struts. niri spaces tiled presets with gaps,
        # while floating presets are proportions of the whole working width.
        output_width = output["logical"]["width"]
        gap = 0 if window["is_floating"] else LAYOUT_GAP
        return window["id"], window["layout"]["tile_size"][0], output_width, gap

    def step_width(self, direction):
        if not (focused := self.focused_width()):
            return
        window_id, current_width, output_width, gap = focused
        presets = WIDTH_PRESETS if direction == "wider" else reversed(WIDTH_PRESETS)
        for percent in presets:
            target_width = (output_width - gap) * percent / 100 - gap
            difference = target_width - current_width
            if direction == "narrower":
                difference = -difference
            if difference > WIDTH_TOLERANCE:
                self.action("SetWindowWidth", id=window_id, change={"SetProportion": percent})
                return

    def schedule_focus_sync(self):
        if not self.focus_sync:
            self.focus_sync = GLib.idle_add(self.sync_focus_config)

    def sync_focus_config(self):
        self.focus_sync = 0
        try:
            contents = b"" if self.captures_keys() else FOCUS_RING_OFF
            if not self.is_open and (focused := self.focused_width()):
                _, width, output_width, gap = focused
                if width >= output_width - 2 * gap - WIDTH_TOLERANCE:
                    contents += FULL_WIDTH_BORDER
            self.write_config(self.focus_ring_config, contents)
        except (GLib.Error, OSError, ValueError) as error:
            self.desktop.error(f"niri focus decoration: {error}")
        return GLib.SOURCE_REMOVE

    def reset_focus_config(self, _app):
        if self.focus_sync:
            GLib.source_remove(self.focus_sync)
            self.focus_sync = 0
        try:
            self.write_config(self.focus_ring_config, FOCUS_RING_OFF)
        except (GLib.Error, OSError, ValueError) as error:
            self.desktop.error(f"niri focus decoration: {error}")

    def update_capture(self):
        capture = self.captures_keys()
        self.schedule_focus_sync()
        if capture:
            for index in range(self.display.get_n_monitors()):
                self.monitor_added(self.display, self.display.get_monitor(index))
        else:
            for window in self.windows.values():
                window.destroy()
            self.windows.clear()
            self.held_keys.clear()

    def monitor_added(self, _display, monitor):
        if not self.captures_keys() or monitor in self.windows:
            return
        window = Gtk.Window()
        window.set_app_paintable(True)
        if visual := window.get_screen().get_rgba_visual():
            window.set_visual(visual)
        window.get_style_context().add_provider(self.transparent, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
        GtkLayerShell.init_for_window(window)
        GtkLayerShell.set_namespace(window, "moi-niri-overview-keys")
        GtkLayerShell.set_monitor(window, monitor)
        GtkLayerShell.set_layer(window, GtkLayerShell.Layer.OVERLAY)
        GtkLayerShell.set_keyboard_mode(window, GtkLayerShell.KeyboardMode.EXCLUSIVE)
        GtkLayerShell.set_exclusive_zone(window, -1)
        GtkLayerShell.set_anchor(window, GtkLayerShell.Edge.BOTTOM, True)
        surface = Gtk.Box()
        surface.set_size_request(1, 1)
        window.add(surface)
        # Pointer input still goes to niri's previews.
        window.connect("realize", lambda widget: widget.get_window().set_pass_through(True))
        window.connect("key-press-event", self.on_key)
        window.connect("key-release-event", self.on_key_release)
        window.connect("focus-out-event", self.clear_held_keys)
        self.windows[monitor] = window
        window.show_all()

    def monitor_removed(self, _display, monitor):
        if window := self.windows.pop(monitor, None):
            window.destroy()

    def on_key(self, _window, event):
        if not self.captures_keys():
            return False

        modifiers = event.state & Gtk.accelerator_get_default_mod_mask()
        keyval = Gdk.keyval_to_lower(event.keyval)
        if (modifiers, keyval) in NON_REPEATING_KEYS:
            if event.hardware_keycode in self.held_keys:
                return True
            self.held_keys.add(event.hardware_keycode)

        try:
            if not modifiers and keyval == Gdk.KEY_d:
                self.confirm_workspace_delete()
            elif not modifiers and keyval == Gdk.KEY_f:
                self.desktop.open_window_search("current")
            elif modifiers == Gdk.ModifierType.CONTROL_MASK and keyval in WIDTH_STEP_KEYS:
                self.step_width(WIDTH_STEP_KEYS[keyval])
            elif binding := KEY_ACTIONS.get(modifiers, {}).get(keyval):
                action, options = binding
                if action in WORKSPACE_ACTIONS and self.desktop.scratchpad:
                    self.desktop.scratchpad.navigate(action, **options)
                else:
                    self.action(action, **options)
            else:
                return False
        except (OSError, ValueError) as error:
            self.desktop.error(f"Overview: {error}")
        return True

    def on_key_release(self, _window, event):
        self.held_keys.discard(event.hardware_keycode)

    def clear_held_keys(self, _window, _event):
        self.held_keys.clear()

    def focused_workspace(self):
        workspaces = self.request("Workspaces")["Workspaces"]
        return next((workspace for workspace in workspaces if workspace["is_focused"]), None)

    def confirm_workspace_delete(self):
        workspace = self.focused_workspace()
        if (not workspace or workspace["name"] == backend.SCRATCHPAD_WORKSPACE
                or (workspace["active_window_id"] is None and not workspace["name"])):
            return
        identity = workspace["id"]

        def delete_confirmed():
            try:
                self.delete_workspace(identity)
            except (OSError, ValueError) as error:
                self.desktop.error(f"Delete workspace: {error}")

        self.confirming = True
        self.desktop.show_confirmation(
            f"Workspace {workspace['name'] or workspace['idx']}",
            "Delete this workspace?", "Delete workspace",
            delete_confirmed, "focus-windows-symbolic",
            "Regular windows in this workspace will be closed. The scratchpad will be put away if open here.",
        )

    def delete_workspace(self, identity):
        workspaces = self.request("Workspaces")["Workspaces"]
        workspace = next((ws for ws in workspaces if ws["id"] == identity), None)
        if workspace is None or workspace["name"] == backend.SCRATCHPAD_WORKSPACE:
            return
        windows = [window for window in self.request("Windows")["Windows"] if window["workspace_id"] == identity]
        scratchpad = self.desktop.scratchpad
        # Park the terminal before sending any close requests. This shares the same
        # main-loop ordering as the scratchpad shortcut and window-open events.
        for window in windows:
            if window["app_id"] == backend.SCRATCHPAD_APP_ID:
                scratchpad.park(window, workspaces)
        closing = {window["id"] for window in windows if window["app_id"] != backend.SCRATCHPAD_APP_ID}
        for window_id in closing:
            self.action("CloseWindow", id=window_id)
        self.deleting_workspaces[identity] = closing
        self.finish_workspace_deletions()

    def finish_workspace_deletions(self):
        workspaces = {ws["id"]: ws for ws in self.request("Workspaces")["Workspaces"]}
        windows = self.request("Windows")["Windows"]
        for identity, closing in list(self.deleting_workspaces.items()):
            workspace = workspaces.get(identity)
            remaining = {window["id"] for window in windows if window["workspace_id"] == identity}
            if workspace is None or workspace["name"] == backend.SCRATCHPAD_WORKSPACE or remaining - closing:
                del self.deleting_workspaces[identity]
            elif not remaining:
                del self.deleting_workspaces[identity]
                # Keep the workspace available while clients handle their close requests.
                # Once empty, niri removes it after it is unnamed and loses focus.
                if workspace["name"]:
                    self.action("UnsetWorkspaceName", reference={"Id": identity})
                if workspace["is_focused"]:
                    self.desktop.scratchpad.navigate("FocusWorkspaceDown", focused_id=identity)
