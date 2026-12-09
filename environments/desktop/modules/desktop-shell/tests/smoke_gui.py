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

                # Keep the real Waybar and wl-paste, replace unavailable system tools.
                for name in ("fcitx5", "hypridle"):
                    path = root / "bin" / name
                    path.write_text("#!/bin/sh\nexec sleep 300\n")
                    path.chmod(0o755)
                path = root / "bin/cliphist"
                path.write_text("#!/bin/sh\nif [ \"$1\" = list ]; then printf '1\\tClipboard draft for the release notes\\n'; else cat >/dev/null; fi\n")
                path.chmod(0o755)
                os.environ["PATH"] = str(root / "bin") + ":" + os.environ["PATH"]
                sys.path.insert(0, str(FILES))
                import backend
                source = root / "config/moi-desktop"
                shutil.copytree(FILES, source)
                # No audio, battery or Hyprland IPC exists in this private Sway.
                waybar = json.loads((source / "config/waybar.json").read_text())
                waybar.update({"modules-left": [], "modules-right": ["custom/notifications", "custom/session"]})
                (source / "config/waybar.json").write_text(json.dumps(waybar))
                backend.ROOT = source
                backend.render(source / "generated")
                fixtures = [
                    {"address": "0xabc", "title": "backend.py — Editor", "class": "kitty", "workspace": {"name": "1", "id": 1}},
                    {"address": "0xdef", "title": "Research — Zen", "class": "zen", "workspace": {"name": "2", "id": 2}},
                    {"address": "0xaaa", "title": "Development server", "class": "kitty", "workspace": {"name": "1", "id": 1}},
                ]
                def fixture_query(what):
                    if what == "activewindow":
                        assert app is not None and not app.overlay.get_visible(), "Capture the source before the layer takes focus"
                    return {"clients": fixtures,
                            "binds": [{"modmask": 64, "key": "B", "description": "Toggle touchpad"},
                                      {"modmask": 64, "key": "slash", "description": "Keyboard shortcuts"},
                                      *[{"modmask": 65, "key": str(i), "description": f"Move window to workspace {i}"}
                                        for i in range(1, 31)]],
                            "workspaces": [{"id": 1, "name": "1"}, {"id": 2, "name": "2"}],
                            "activeworkspace": {"id": 1}, "activewindow": fixtures[0]}[what]
                backend.hypr_json = fixture_query
                backend.workspace_state = lambda: {"workspaces": [
                    {"id": 1, "position": 1}, {"id": 2, "position": 2}, {"id": 8, "position": 3}]}
                backend.get_level = lambda _: 42
                spec = importlib.util.spec_from_file_location("desktop", FILES / "desktop.py")
                module = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(module)
                app = module.Desktop()
                assert app.register(None)
                from gi.repository import Gio, GLib, Gtk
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
                from render_theme import palette
                rendered = GdkPixbuf.Pixbuf.new_from_file(str(bar_capture))
                offset = 10 * rendered.get_rowstride() + 30 * rendered.get_n_channels()
                actual = tuple(rendered.get_pixels()[offset:offset+3])
                surface = palette(json.loads((source / "config/theme.json").read_text()))["surface"]
                expected = tuple(int(surface[i:i+2], 16) for i in (1, 3, 5))
                assert actual == expected, ("Waybar must actually render, not merely keep its process alive", actual, expected)
                class CommandLine:
                    def get_arguments(self):
                        return ["desktop.py", "toggle-search"]

                def super_release():
                    assert app.do_command_line(CommandLine()) == 0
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
                app.entry.set_text("%")
                spin(.3)
                assert len(app.results.get_children()) == 3, "A bare prefix must show candidates"
                screenshot("search-prefix")
                app.entry.set_text("% editor")
                spin(.5)
                assert app.results.get_row_at_index(0).item["kind"] == "window"
                screenshot("search-results")
                keyboard = subprocess.Popen(["wtype", "-s", "150", "-M", "ctrl", "-k", "bracketleft", "-m", "ctrl", "-s", "150"])
                spin(.5)
                assert keyboard.wait(timeout=2) == 0
                assert not app.overlay.get_visible(), "Ctrl+[ must close the palette"
                app.show("search", "$ draft")
                spin(.5)
                row = app.results.get_row_at_index(0)
                assert row is not None and row.item["kind"] == "clip"
                app.entry.set_text("")
                spin(.2)
                assert not app.results.get_children() and not app.scroll.get_visible()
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
                actions = []
                workspace_action = backend.workspace_action
                backend.workspace_action = lambda *args, **kwargs: actions.append((args, kwargs))
                app.close()
                spin(.1)
                assert not actions, "Cancelling search must not change compositor focus"
                backend.workspace_action = workspace_action
                app.show("overview")
                spin(.5)
                assert not app.content.get_style_context().has_class("search-surface"), "Search border must not leak into overview"
                assert len(app.grid.get_children()) == 3
                assert app.content.get_allocated_width() <= width, "Overview must fit the logical screen"
                assert app.content.get_allocated_height() + app.content.get_margin_top() <= height, "Overview must fit vertically"
                screenshot("overview")
                assert not any(text in {"Windows", "Esc", "A view across your workspaces", "Preview unavailable"}
                               or "Arrows to navigate" in text for text in visible_text(app.content))
                # Exercise the image decode/fit path with a known PNG fixture.
                from gi.repository import GdkPixbuf, Gtk
                pixbuf = GdkPixbuf.Pixbuf.new(GdkPixbuf.Colorspace.RGB, False, 8, 640, 320)
                pixbuf.fill(0x222730ff)
                _, png = pixbuf.save_to_bufferv("png", [], [])
                capture = backend.capture_preview
                backend.capture_preview = lambda _: png
                image = Gtk.Image()
                app.request_preview(fixtures[0], image, app.search_generation)
                spin(.2)
                backend.capture_preview = capture
                fitted = image.get_pixbuf()
                assert fitted is not None and fitted.get_width() <= app.preview_width
                assert abs(fitted.get_width() / fitted.get_height() - 2) < .02, "Previews must preserve aspect ratio"
                app.entry.set_text("Zen")
                spin()
                assert len(app.grid.get_children()) == 1
                assert app.grid.get_child_at_index(0).item["value"] == "0xdef"
                query = backend.hypr_json
                def delayed_query(_):
                    time.sleep(.2)
                    return fixtures
                backend.hypr_json = delayed_query
                app.show("overview")
                app.entry.set_text("Zen")
                spin(.4)
                assert len(app.grid.get_children()) == 1, "Typing while loading must not discard the window list"
                backend.hypr_json = query
                app.show("workspaces")
                spin(.4)
                assert len(app.grid.get_children()) == 3, "Only actual concerns, including empty ones, must be selectable"
                assert app.grid.get_selected_children()[0].item["value"] == 1
                assert app.content.get_allocated_width() <= width
                assert app.content.get_allocated_height() + app.content.get_margin_top() <= height
                screenshot("workspaces")
                # This headless seat has no physical keyboard. Give the virtual
                # device time to enter the newly mapped layer before sending keys.
                keyboard = subprocess.Popen(["wtype", "-s", "150", "-k", "Right", "-s", "150"])
                spin(.5)
                assert keyboard.wait(timeout=2) == 0
                selected_workspace = app.grid.get_selected_children()[0].item["value"]
                assert selected_workspace == 2, ("Arrow keys must work from the filter", selected_workspace,
                                                  app.entry.has_focus(), app.overlay.is_active())
                moved = []
                move = backend.move_to_workspace
                backend.move_to_workspace = lambda *args: moved.append(args)
                keyboard = subprocess.Popen(["wtype", "-s", "150", "-M", "ctrl", "-k", "Return", "-m", "ctrl", "-s", "150"])
                spin(.5)
                assert keyboard.wait(timeout=2) == 0
                assert moved == [("0xabc", 2, False)], "Move the original window, without following"
                backend.move_to_workspace = move
                assert not app.overlay.get_visible()
                app.show("workspaces")
                spin(.3)
                app.entry.set_text("Research")
                spin(.2)
                assert len(app.grid.get_children()) == 1
                assert app.grid.get_child_at_index(0).item["value"] == 2
                app.entry.set_text("no matching workspace")
                spin(.2)
                assert not app.grid.get_children()
                app.close()
                app.show("workspaces")
                spin(.3)
                backend.move_to_workspace = lambda *args: moved.append(args)
                keyboard = subprocess.Popen(["wtype", "-s", "150", "-M", "ctrl", "l", "-m", "ctrl",
                                             "-M", "shift", "-k", "Return", "-m", "shift", "-s", "150"])
                spin(.5)
                assert keyboard.wait(timeout=2) == 0
                assert moved[-1] == ("0xabc", 2, True), "Ctrl+L selects and Shift+Enter moves with follow"
                backend.move_to_workspace = move
                focused = []
                focus = backend.focus_workspace
                backend.focus_workspace = lambda workspace: focused.append(workspace)
                app.show("workspaces")
                spin(.3)
                keyboard = subprocess.Popen(["wtype", "-s", "150", "-k", "Return", "-s", "150"])
                spin(.5)
                assert keyboard.wait(timeout=2) == 0
                assert focused == [1], "Enter must activate the selected workspace"
                backend.focus_workspace = focus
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
                assert len(app.shortcut_list.get_children()) == 32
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
                query = backend.hypr_json
                def unavailable(_):
                    raise OSError("No compositor IPC")
                backend.hypr_json = unavailable
                app.show("shortcuts")
                spin()
                assert "Unable to load shortcuts" in visible_text(app.content)
                app.entry.set_text("touchpad")
                spin()
                assert "Unable to load shortcuts" in visible_text(app.content)
                backend.hypr_json = query
                app.close()

                # Real keyboard input must cancel by default and confirm only explicitly.
                # Keep a keyboard attached as on a desktop; each short-lived
                # wtype otherwise removes the seat's last keyboard on exit.
                confirmation_keyboard = app.child("wtype", "-s", "300000")
                spin()
                closed = []
                close_zen = backend.close_zen
                backend.close_zen = lambda address: closed.append(address)
                for key in ("Return", "n", "Escape", "y"):
                    app.confirm_zen_close("0xdef")
                    spin()
                    assert "Close this window?" in visible_text(app.content)
                    assert "Zen Browser" in visible_text(app.content)
                    assert app.overlay.get_visible()
                    allocation = app.content.get_allocation()
                    assert abs(2 * allocation.x + allocation.width - app.overlay.get_allocated_width()) <= 2, "Confirmation must be horizontally centered"
                    assert abs(2 * allocation.y + allocation.height - app.overlay.get_allocated_height()) <= 2, "Confirmation must be vertically centered"
                    assert allocation.width <= width - 48 and allocation.height <= height - 48
                    assert app.overlay.get_focus().get_accessible().get_name() == "Cancel", "Cancel must have initial focus"
                    if key == "Return":
                        screenshot("zen-close-confirmation")
                    keyboard = subprocess.Popen(["wtype", "-s", "150", "-k", key, "-s", "150"])
                    spin(.5)
                    assert keyboard.wait(timeout=2) == 0
                    assert not app.overlay.get_visible(), ("Confirmation must respond to keyboard", key)
                    assert closed == (["0xdef"] if key == "y" else []), (key, closed)
                app.confirm_zen_close("0xdef")
                spin()
                keyboard = subprocess.Popen(["wtype", "-s", "150", "-k", "Tab", "-s", "150"])
                spin(.5)
                assert keyboard.wait(timeout=2) == 0
                assert app.overlay.get_focus() == app.confirm_action_button, "Tab must select Close after Cancel"
                assert app.overlay.get_focus_visible(), "Keyboard selection must be visible"
                keyboard = subprocess.Popen(["wtype", "-s", "150", "-M", "shift", "-k", "Tab", "-m", "shift", "-s", "150"])
                spin(.5)
                assert keyboard.wait(timeout=2) == 0
                assert app.overlay.get_focus() == app.confirm_cancel_button, "Shift+Tab must return to Cancel"
                keyboard = subprocess.Popen(["wtype", "-s", "150", "-k", "Right", "-s", "150"])
                spin(.5)
                assert keyboard.wait(timeout=2) == 0
                assert app.overlay.get_focus() == app.confirm_action_button, "Right must select Close"
                screenshot("zen-close-focused")
                keyboard = subprocess.Popen(["wtype", "-s", "150", "-k", "Return", "-s", "150"])
                spin(.5)
                assert keyboard.wait(timeout=2) == 0
                assert closed == ["0xdef", "0xdef"] and not app.overlay.get_visible()
                app.confirm_zen_close("0xdef")
                app.close()
                app.confirm_zen_close("0xaaa")
                app.confirm_action_button.clicked()
                spin()
                assert closed == ["0xdef", "0xdef", "0xaaa"], "A new prompt must replace the previous target"
                backend.close_zen = close_zen

                deleted = []
                workspace_action = backend.workspace_action
                backend.workspace_action = lambda action, identity: deleted.append((action, identity))
                class DeleteWorkspaceCommand:
                    def get_arguments(self):
                        return ["desktop.py", "confirm-workspace-delete", "8"]

                for key in ("Return", "n", "Escape", "y"):
                    assert app.do_command_line(DeleteWorkspaceCommand()) == 0
                    spin()
                    text = visible_text(app.content)
                    assert "Workspace 3" in text, "Show the logical number, not compositor ID 8"
                    assert "Delete this workspace?" in text
                    assert "All windows in this workspace will be closed." in text
                    assert app.confirm_action_button.get_accessible().get_name() == "Delete workspace"
                    caption = app.confirm_action_button.get_child().get_children()[0]
                    assert not caption.get_layout().is_ellipsized(), "The full destructive action must stay readable"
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
                    assert deleted == ([("delete-confirmed", 8)] if key == "y" else [])
                app.confirm_workspace_delete(8)
                app.confirm_workspace_delete(2)
                app.confirm_action_button.clicked()
                spin()
                assert deleted == [("delete-confirmed", 8), ("delete-confirmed", 2)], "Replacement must capture the new workspace ID"
                backend.workspace_action = workspace_action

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
                print("PASS: pinned bar/search, shortcuts filter/scroll/toggle/IPC failure, shared Zen/workspace/session confirmation and keyboard/target handling, workspace arrows/Ctrl+L/Enter/move/filter, overview previews, notification DBus/progress/expiry")
            finally:
                if app:
                    app.shutdown()
                sway.terminate()
                sway.wait(timeout=5)


if __name__ == "__main__":
    main()
