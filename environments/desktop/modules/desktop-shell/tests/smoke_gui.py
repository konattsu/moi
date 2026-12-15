"""Headless layer-shell/DBus smoke test; run inside dbus-run-session in devcontainer.

Uses a private compositor and temporary XDG directories. Hardware actions are faked.
"""

import importlib.util
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import threading
import time


FILES = Path(__file__).resolve().parents[1] / "files"


def main():
    with tempfile.TemporaryDirectory(prefix="moi-desktop-smoke-") as directory:
        root = Path(directory)
        for name in ("runtime", "config", "cache", "data", "bin"):
            (root / name).mkdir(mode=0o700)
        os.environ.update({
            "XDG_RUNTIME_DIR": str(root / "runtime"), "XDG_CONFIG_HOME": str(root / "config"),
            "XDG_CACHE_HOME": str(root / "cache"), "XDG_DATA_HOME": str(root / "data"),
            "WLR_BACKENDS": "headless", "WLR_RENDERER": "pixman", "WLR_HEADLESS_OUTPUTS": "1",
            "GDK_BACKEND": "wayland", "NO_AT_BRIDGE": "1",
        })
        config = root / "sway.conf"
        size = os.environ.get("MOI_DESKTOP_TEST_SIZE", "1600x1000")
        width, height = (int(part) for part in size.split("x"))
        config.write_text(f"output HEADLESS-1 mode {width}x{height}\nseat seat0 fallback true\n")
        with (root / "sway.log").open("w+") as log:
            sway = subprocess.Popen(["sway", "-c", str(config)], stdout=log, stderr=log)
            app = None
            try:
                for _ in range(100):
                    sockets = [p for p in (root / "runtime").glob("wayland-*") if not p.name.endswith(".lock")]
                    if sockets:
                        os.environ["WAYLAND_DISPLAY"] = sockets[0].name
                        break
                    if sway.poll() is not None:
                        log.seek(0)
                        raise RuntimeError(log.read())
                    time.sleep(.02)
                else:
                    raise RuntimeError("Headless compositor startup timed out")

                # Use the real Waybar and wl-paste with fixture clipboard data.
                path = root / "bin/cliphist"
                path.write_text("#!/bin/sh\nif [ \"$1\" = list ]; then printf '1\\tClipboard draft for the release notes\\n'; else cat >/dev/null; fi\n")
                path.chmod(0o755)
                os.environ["PATH"] = str(root / "bin") + ":" + os.environ["PATH"]
                sys.path.insert(0, str(FILES))
                import backend
                source = root / "config/moi-desktop"
                shutil.copytree(FILES, source)
                # The headless Sway output has no hardware or niri Waybar modules.
                waybar = json.loads((source / "config/waybar.json").read_text())
                waybar.update({"modules-left": [], "modules-right": ["custom/notifications", "custom/session"]})
                (source / "config/waybar.json").write_text(json.dumps(waybar))
                shortcuts = source / "config/shortcuts.json"
                rows = json.loads(shortcuts.read_text())
                rows.extend({"keys": f"Super + Shift + {i}", "description": f"Move window to workspace {i}"}
                            for i in range(1, 31))
                shortcuts.write_text(json.dumps(rows))
                backend.ROOT = source
                backend.render(source / "generated")
                fixtures = {
                    "windows": [
                        {"id": 101, "title": "backend.py — Editor", "app_id": "kitty", "workspace_id": 8,
                         "is_floating": False, "layout": {"tile_size": [(width - 8) / 2 - 8, height]}},
                        {"id": 102, "title": "Research — Zen", "app_id": "zen", "workspace_id": 2},
                        {"id": 103, "title": "Development server", "app_id": "kitty", "workspace_id": 8},
                    ],
                    "workspaces": [
                        {"id": 8, "idx": 3, "name": None, "output": "HEADLESS-1",
                         "is_focused": True, "active_window_id": 101},
                        {"id": 2, "idx": 4, "name": None, "output": "HEADLESS-1",
                         "is_focused": False, "active_window_id": 102},
                    ],
                    "focusedwindow": None,
                    "focusedoutput": {"logical": {"width": width}},
                }
                backend.niri_json = fixtures.__getitem__
                backend.get_level = lambda _: 42
                spec = importlib.util.spec_from_file_location("desktop", FILES / "desktop.py")
                module = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(module)
                from ui import app as app_module
                from ui.niri_overview import Overview
                from gi.repository import Gdk, Gtk

                actions = []

                class FixtureOverview(Overview):
                    def __init__(self, desktop, _socket_path):
                        self.desktop = desktop
                        self.is_open = False
                        self.after_close = None
                        self.confirming = False
                        self.held_keys = set()
                        self.windows = {}
                        self.display = Gdk.Display.get_default()
                        self.transparent = Gtk.CssProvider()
                        self.transparent.load_from_data(b"window { background: transparent; }")

                    def schedule_focus_sync(self):
                        pass

                    def action(self, name, **args):
                        actions.append((name, args))
                        if name == "OpenOverview":
                            self.set_open(True)
                        elif name == "CloseOverview":
                            self.set_open(False)

                    def request(self, request):
                        if request == "OverviewState":
                            return {request: {"is_open": self.is_open}}
                        return {request: fixtures[request.lower()]}

                os.environ["NIRI_SOCKET"] = str(root / "runtime/niri-fixture.sock")
                app_module.Overview = FixtureOverview
                app = module.Desktop()
                assert app.register(None)
                from gi.repository import Gio, GLib
                context = GLib.MainContext.default()

                def spin(seconds=.2):
                    end = time.monotonic() + seconds
                    while time.monotonic() < end:
                        while context.pending():
                            context.iteration(False)
                        time.sleep(.005)

                def visible_text(widget):
                    text = [widget.get_text()] if isinstance(widget, Gtk.Label) and widget.get_visible() else []
                    if isinstance(widget, Gtk.Container):
                        for child in widget.get_children():
                            text.extend(visible_text(child))
                    return text

                def screenshot(name):
                    output = Path(os.environ.get("MOI_DESKTOP_PREVIEW_DIR", str(root / "screens")))
                    output.mkdir(parents=True, exist_ok=True)
                    path = output / (name + ".png")
                    subprocess.run(["grim", "-o", "HEADLESS-1", str(path)], check=True, timeout=5)
                    return path

                spin(1.2)
                assert app.bar.poll() is None
                # Open a real tiled client before toggling the layer surface.
                client = Gtk.Window(title="moi-bar-reservation")
                client.show_all()
                def client_top():
                    ipc = next((root / "runtime").glob("sway-ipc.*.sock"))
                    tree = json.loads(subprocess.check_output(["swaymsg", "-s", str(ipc), "-t", "get_tree", "-r"]))
                    def find(node):
                        if node.get("name") == "moi-bar-reservation":
                            return node["rect"]["y"]
                        for child in node.get("nodes", []) + node.get("floating_nodes", []):
                            result = find(child)
                            if result is not None:
                                return result
                    return find(tree)
                spin()
                reserved_top = client_top()
                assert reserved_top >= 34, "The bar must reserve room above an existing window"
                assert app.state.pinned and app.state.bar, "The bar must start visible"
                app.state.toggle()
                app.sync_bar()
                spin()
                assert not app.state.bar, "Super+Space must hide the permanent bar"
                assert client_top() < reserved_top, "Hiding the bar must release its reserved area"
                app.state.toggle()
                app.sync_bar()
                spin()
                assert app.state.open and not app.overlay.get_visible(), "Super+Space must reveal only the bar"
                assert client_top() == reserved_top, "Showing the bar must move existing tiled windows out of the way"
                client.destroy()
                app.flash()
                spin()
                assert app.state.open
                bar_capture = screenshot("bar")
                from gi.repository import GdkPixbuf
                rendered = GdkPixbuf.Pixbuf.new_from_file(str(bar_capture))
                offset = 10 * rendered.get_rowstride() + 30 * rendered.get_n_channels()
                actual = tuple(rendered.get_pixels()[offset:offset+3])
                expected = (32, 36, 45)
                assert actual == expected, ("Waybar must actually render, not merely keep its process alive", actual, expected)
                class CommandLine:
                    def __init__(self, *args):
                        self.args = args

                    def get_arguments(self):
                        return ["desktop.py", *self.args]

                def super_release():
                    assert app.do_command_line(CommandLine("toggle-search")) == 0
                    spin()

                super_release()
                assert app.mode == "search" and app.state.bar, "A permanent bar must not prevent search"
                super_release()
                assert not app.mode and app.state.bar, "Closing search must keep the permanent bar"
                super_release()
                assert app.mode == "search" and app.overlay.get_visible(), "Super must open search when closed"
                super_release()
                assert not app.mode and not app.overlay.get_visible(), "Super must close search"
                app.state.toggle()
                app.flash()
                super_release()
                assert not app.state.bar and not app.overlay.get_visible(), "Super must also dismiss a temporary bar"
                super_release()
                spin()
                assert app.content.get_allocated_width() <= width, "Search must fit the logical screen"
                assert not app.results.get_children(), "An empty query must show no candidates"
                assert not app.scroll.get_visible()
                assert not visible_text(app.content), "Empty search must not contain instruction labels"
                border = app.content.get_style_context().get_border_color(Gtk.StateFlags.NORMAL)
                assert tuple(round(channel * 255) for channel in (border.red, border.green, border.blue)) == (235, 70, 130), "Search border must be #EB4682"
                screenshot("search-empty")
                entry = app.entry
                app.entry.set_text("f editor")
                spin(.2)
                assert app.search_kind is None, "A longer pasted query must stay in Global Search"
                app.entry.set_text("")
                keyboard = subprocess.Popen(["wtype", "-s", "100", "f ", "-s", "100"])
                spin(.5)
                assert keyboard.wait(timeout=2) == 0
                assert app.entry is entry and app.search_kind == "window" and app.entry.get_text() == "", (
                    app.search_kind, app.entry.get_text())
                assert app.search_scope == "current" and len(app.results.get_children()) == 2
                screenshot("search-prefix")
                app.entry.set_text("editor")
                spin(.5)
                assert app.results.get_row_at_index(0).item["kind"] == "window"
                screenshot("search-results")
                keyboard = subprocess.Popen(["wtype", "-s", "150", "-M", "ctrl", "-k", "bracketleft", "-m", "ctrl", "-s", "150"])
                spin(.5)
                assert keyboard.wait(timeout=2) == 0
                assert not app.overlay.get_visible(), "Ctrl+[ must close the palette"
                assert app.do_command_line(CommandLine("search-mode", "clip")) == 0
                spin(.5)
                row = app.results.get_row_at_index(0)
                assert row is not None and row.item["kind"] == "clip"
                app.entry.set_text("")
                spin(.2)
                assert app.results.get_children(), "An empty clipboard mode must list history"
                app.entry.emit("preedit-changed", "入力中")
                keyboard = subprocess.Popen(["wtype", "-s", "100", "-k", "BackSpace", "-s", "100"])
                spin(.35)
                assert keyboard.wait(timeout=2) == 0 and app.search_kind == "clip"
                app.entry.emit("preedit-changed", "")
                keyboard = subprocess.Popen(["wtype", "-s", "100", "-k", "BackSpace", "-s", "100"])
                spin(.35)
                assert keyboard.wait(timeout=2) == 0 and app.search_kind is None
                assert not app.results.get_children() and not app.scroll.get_visible()
                assert app.do_command_line(CommandLine("search-mode", "app")) == 0
                spin(.2)
                assert app.search_kind == "app" and app.entry.get_text() == ""
                app.open_window_search("current")
                spin(.4)
                assert len(app.results.get_children()) == 2
                app.entry.set_text("Research")
                spin(.3)
                assert not app.results.get_children(), "A local miss must not broaden the scope"
                keyboard = subprocess.Popen(["wtype", "-s", "150", "-M", "ctrl", "-k", "Tab", "-m", "ctrl", "-s", "150"])
                spin(.5)
                assert keyboard.wait(timeout=2) == 0
                assert app.search_scope == "all" and app.entry.get_text() == "Research"
                assert len(app.results.get_children()) == 1
                app.close()
                spin(.1)
                assert not actions, "Cancelling search must not change compositor focus"

                # A slow history or window provider must not consume every worker as the query changes.
                release_sources = threading.Event()
                source_calls = []
                search_windows, run = backend.search_windows, backend.run

                def slow_windows():
                    source_calls.append("windows")
                    release_sources.wait(timeout=5)
                    return search_windows()

                def slow_run(*args, **kwargs):
                    if args == ("cliphist", "list"):
                        source_calls.append("clipboard")
                        release_sources.wait(timeout=5)
                    return run(*args, **kwargs)

                backend.search_windows, backend.run = slow_windows, slow_run
                try:
                    app.open_search()
                    spin(.2)
                    for query in ("draft", "editor", "Research", "release", "Zen"):
                        app.entry.set_text(query)
                        spin(.13)
                    assert sorted(source_calls) == ["clipboard", "windows"], source_calls
                    assert app.do_command_line(CommandLine("search-mode", "web")) == 0
                    assert app.search_kind == "web" and app.entry.get_text() == ""
                    app.entry.set_text("newest web query")
                    assert app.results.get_selected_row().item["label"] == "newest web query"
                    super_release()
                    assert not app.overlay.get_visible()
                    release_sources.set()
                    spin(.3)
                    assert not app.overlay.get_visible()
                    app.open_search()
                    spin(.2)
                    app.entry.set_text("Research")
                    spin(.3)
                    assert "Research" in app.results.get_selected_row().item["label"]
                    app.close()
                finally:
                    release_sources.set()
                    backend.search_windows, backend.run = search_windows, run

                def unavailable_clipboard(*args, **kwargs):
                    if args == ("cliphist", "list"):
                        raise subprocess.CalledProcessError(1, args)
                    return run(*args, **kwargs)

                backend.run = unavailable_clipboard
                try:
                    app.open_search()
                    spin(.2)
                    app.entry.set_text("Research")
                    spin(.3)
                    assert [row.item["kind"] for row in app.results.get_children()] == ["window", "web"]
                    assert "Clipboard history is unavailable" in app.results.get_accessible().get_description()
                    app.close()
                finally:
                    backend.run = run

                for mode in ("app", "clip", "web", "window"):
                    for dismiss in ("super", "escape", "control-bracket"):
                        if mode == "window":
                            command = CommandLine("window-search", "current")
                        else:
                            command = CommandLine("search-mode", mode)
                        assert app.do_command_line(command) == 0
                        spin(.2)
                        assert app.mode == "search" and app.search_kind == mode
                        app.entry.set_text("draft")
                        if dismiss == "super":
                            super_release()
                        else:
                            chord = ["-k", "Escape"] if dismiss == "escape" else ["-M", "ctrl", "-k", "bracketleft", "-m", "ctrl"]
                            keyboard = subprocess.Popen(["wtype", "-s", "80", *chord, "-s", "80"])
                            spin(.3)
                            assert keyboard.wait(timeout=2) == 0
                        assert not app.mode and not app.overlay.get_visible(), (mode, dismiss)

                app.open_search()
                spin(.2)
                app.entry.set_text("o ")
                spin(.5)
                assert actions == [("OpenOverview", {})]
                assert not app.overlay.get_visible()

                def overview_keys(*keys):
                    keyboard = subprocess.Popen(["wtype", "-s", "80", *keys, "-s", "80"])
                    spin(.4)
                    assert keyboard.wait(timeout=2) == 0

                overview_keys(
                    "-k", "y", "-k", "m", "-k", "j", "-k", "z", "-k", "c",
                    "-M", "alt", "-k", "h", "-k", "l", "-k", "j", "-k", "k", "-m", "alt",
                    "-M", "shift", "-k", "h", "-k", "l", "-k", "j", "-k", "k", "-k", "n", "-m", "shift",
                    "-M", "ctrl", "-k", "h", "-k", "l", "-k", "j", "-k", "k", "-k", "t", "-m", "ctrl",
                )
                assert actions[1:] == [
                    ("FocusWindowOrWorkspaceDown", {}), ("FocusWorkspacePrevious", {}), ("CloseWindow", {}),
                    ("MoveWorkspaceDown", {}), ("MoveWorkspaceUp", {}),
                    ("MoveColumnLeft", {}), ("MoveColumnRight", {}),
                    ("MoveColumnToWorkspaceDown", {"focus": True}), ("MoveColumnToWorkspaceUp", {"focus": True}),
                    ("MoveColumnToWorkspace", {"reference": {"Index": 255}, "focus": True}),
                    ("SetWindowWidth", {"id": 101, "change": {"SetProportion": 25}}),
                    ("SetWindowWidth", {"id": 101, "change": {"SetProportion": 75}}),
                    ("SetColumnWidth", {"change": {"SetProportion": 50}}),
                    ("SetColumnWidth", {"change": {"SetProportion": 100}}),
                    ("ExpandColumnToAvailableWidth", {}),
                ], actions
                overview_keys("-k", "o")
                assert actions[-1] == ("CloseOverview", {}) and not app.niri_overview.is_open
                app.activate_action("niri-workspace", GLib.Variant("s", "FocusWorkspaceDown"))
                assert actions[-1] == ("FocusWorkspaceDown", {}), actions
                app.niri_overview.action("OpenOverview")
                spin()
                overview_keys("-k", "f")
                assert not app.niri_overview.is_open and app.mode == "search"
                assert app.search_scope == "current" and app.search_workspace == 8
                assert len(app.results.get_children()) == 2
                app.close()
                app.show("audio")
                spin()
                screenshot("sound")
                app.close()
                spin()

                class ShortcutsCommand:
                    def get_arguments(self):
                        return ["desktop.py", "shortcuts"]

                assert app.do_command_line(ShortcutsCommand()) == 0
                spin()
                # This headless seat has no keyboard between wtype processes;
                # check GTK's target here and actual key delivery below.
                assert app.mode == "shortcuts" and app.overlay.get_focus() is app.entry
                assert len(app.shortcut_list.get_children()) == len(rows)
                assert app.content.get_allocated_width() <= width
                assert app.content.get_allocated_height() + app.content.get_margin_top() <= height
                screenshot("shortcuts")
                keyboard = subprocess.Popen(["wtype", "-s", "150", "-k", "Page_Down", "-s", "150"])
                spin(.5)
                assert keyboard.wait(timeout=2) == 0
                assert app.shortcut_scroll.get_vadjustment().get_value() > 0
                keyboard = subprocess.Popen(["wtype", "-s", "150", "touchpad", "-s", "150"])
                spin(.5)
                assert keyboard.wait(timeout=2) == 0
                visible = [row for row in app.shortcut_list.get_children() if row.get_child_visible()]
                assert len(visible) == 1 and "touchpad" in visible[0].search_text
                screenshot("shortcuts-filtered")
                app.entry.set_text("no such shortcut")
                spin()
                assert "No matching shortcuts" in visible_text(app.content)
                assert app.do_command_line(ShortcutsCommand()) == 0
                assert not app.overlay.get_visible()
                shortcuts.unlink()
                app.show("shortcuts")
                spin()
                assert "Unable to load shortcuts" in visible_text(app.content)
                app.entry.set_text("touchpad")
                spin()
                assert "Unable to load shortcuts" in visible_text(app.content)
                shortcuts.write_text(json.dumps(rows))
                app.close()

                # Real keyboard input must cancel by default and confirm only explicitly.
                # Keep a keyboard attached as on a desktop; each short-lived
                # wtype otherwise removes the seat's last keyboard on exit.
                confirmation_keyboard = app.child("wtype", "-s", "300000")
                spin()
                deleted = []
                app.niri_overview.delete_workspace = deleted.append
                for key in ("Return", "n", "Escape", "y"):
                    app.niri_overview.confirm_workspace_delete()
                    spin()
                    text = visible_text(app.content)
                    assert "Workspace 3" in text, "Show the visible workspace number instead of its IPC ID"
                    assert "Delete this workspace?" in text
                    assert ("Regular windows in this workspace will be closed. "
                            "The scratchpad will be put away if open here.") in text
                    assert app.confirm_action_button.get_accessible().get_name() == "Delete workspace"
                    caption = app.confirm_action_button.get_child().get_children()[0]
                    assert not caption.get_layout().is_ellipsized(), "The full action must stay readable"
                    assert app.overlay.get_focus() is app.confirm_cancel_button
                    allocation = app.content.get_allocation()
                    assert abs(2 * allocation.x + allocation.width - app.overlay.get_allocated_width()) <= 2
                    assert abs(2 * allocation.y + allocation.height - app.overlay.get_allocated_height()) <= 2
                    assert allocation.width <= width - 48 and allocation.height <= height - 48
                    if key == "Return":
                        screenshot("workspace-delete-confirmation")
                    keyboard = subprocess.Popen(["wtype", "-s", "150", "-k", key, "-s", "150"])
                    spin(.5)
                    assert keyboard.wait(timeout=2) == 0
                    assert not app.overlay.get_visible()
                    assert deleted == ([8] if key == "y" else [])
                app.niri_overview.confirm_workspace_delete()
                fixtures["workspaces"][0]["is_focused"] = False
                fixtures["workspaces"][1]["is_focused"] = True
                app.niri_overview.confirm_workspace_delete()
                keyboard = subprocess.Popen(["wtype", "-s", "150", "-k", "Tab", "-k", "Return", "-s", "150"])
                spin(.5)
                assert keyboard.wait(timeout=2) == 0
                assert deleted == [8, 2], "The new confirmation must target the new workspace"

                spawned = []
                spawn = backend.spawn
                backend.spawn = lambda *args: spawned.append(args)
                app.confirm("Restart", "reboot")
                assert app.overlay.get_focus() is app.confirm_cancel_button
                app.confirm_cancel_button.clicked()
                assert not spawned
                app.confirm("Restart", "reboot")
                app.confirm_action_button.clicked()
                assert spawned == [("systemctl", "reboot")]
                backend.spawn = spawn
                confirmation_keyboard.terminate()
                confirmation_keyboard.wait(timeout=2)
                app.show("audio")
                spin()
                assert app.content.get_valign() == Gtk.Align.START
                assert not app.content.get_style_context().has_class("confirm-surface")
                app.close()

                # Exercise the actual exported notification API via the session bus.
                replies = []
                bus = Gio.bus_get_sync(Gio.BusType.SESSION, None)
                bus.call("org.freedesktop.Notifications", "/org/freedesktop/Notifications",
                         "org.freedesktop.Notifications", "Notify",
                         GLib.Variant("(susssasa{sv}i)", ("Build", 0, "", "Ready to review", "All checks passed. Your workspace is up to date.", [], {}, 1000)),
                         GLib.VariantType.new("(u)"), Gio.DBusCallFlags.NONE, 2000, None,
                         lambda connection, result: replies.append(connection.call_finish(result).unpack()))
                spin(.2)
                assert len(replies) == 1
                assert len(app.notifications) == 1
                item = next(iter(app.notifications.values()))
                assert 0 < item["progress"].get_fraction() < 1
                screenshot("notification")
                spin(.9)
                assert not app.notifications
                assert app.notification_timer == 0
                assert json.loads((app.runtime / "notifications.json").read_text())["count"] == 1
                app.state.show()
                app.sync_bar()
                spin(2.1)
                screenshot("bar-notification")
                app.show("notifications")
                spin()
                assert json.loads((app.runtime / "notifications.json").read_text())["count"] == 0
                app.close()
                print("PASS: bar, search modes and Overview routing, shortcuts, confirm dialogs, and notification DBus")
            finally:
                if app:
                    app.shutdown()
                sway.terminate()
                sway.wait(timeout=5)


if __name__ == "__main__":
    main()
