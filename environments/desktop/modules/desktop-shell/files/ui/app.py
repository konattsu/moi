from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
import signal
import subprocess
import sys

from .widgets import box, icon, label, style
from gi.repository import Gdk, Gio, GLib, Gtk, GtkLayerShell
from .search import SearchView
from .niri_overview import Overview
from .niri_scratchpad import Scratchpad, WORKSPACE_ACTIONS
from .controls import ControlsView
from .notifications import Notifications
import backend


class Desktop(SearchView, ControlsView, Notifications, Gtk.Application):
    def __init__(self):
        self.niri_overview = None
        self.scratchpad = None
        super().__init__(application_id="io.github.konattsu.MoiNiri",
                         flags=Gio.ApplicationFlags.HANDLES_COMMAND_LINE)
        workspace_action = Gio.SimpleAction.new("niri-workspace", GLib.VariantType.new("s"))
        workspace_action.connect("activate", self.navigate_workspace)
        self.add_action(workspace_action)
        self.state = backend.BarState()
        self.pool = ThreadPoolExecutor(max_workers=3)
        self.search_pool = ThreadPoolExecutor(max_workers=3)
        self.children = []
        self.notifications = {}
        self.history = []
        self.unread = set()
        self.notification_timer = 0
        self.next_notification = 1
        self.search_generation = 0
        self.search_timer = 0
        self.search_session = 0
        self.search_cache = {}
        self.search_loading = set()
        self.level_timer = 0
        self.mode = ""
        self.search_request = None
        self.stopping = False

    def do_startup(self):
        Gtk.Application.do_startup(self)
        self.hold()
        self.settings = json.loads((backend.ROOT / "config/settings.json").read_text())
        self.state = backend.BarState(pinned=self.settings.get("bar_pinned", True))
        self.runtime = backend.runtime_directory()
        self.runtime.mkdir(mode=0o700, exist_ok=True)
        css = Gtk.CssProvider()
        css.load_from_path(str(backend.ROOT / "generated/shell.css"))
        Gtk.StyleContext.add_provider_for_screen(Gdk.Screen.get_default(), css,
                                                Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
        if self.settings.get("reduced_motion"):
            reduced = Gtk.CssProvider()
            reduced.load_from_data(b"* { transition: none; }")
            Gtk.StyleContext.add_provider_for_screen(Gdk.Screen.get_default(), reduced,
                                                    Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION + 1)
        self.build_overlay()
        self.build_notifications()
        self.bar_ready = False
        bar_config = backend.ROOT / "generated"
        self.bar = self.child("waybar", "--config", str(bar_config / "waybar.json"),
                              "--style", str(bar_config / "waybar.css"))
        GLib.timeout_add(1000, self.ready_bar)
        self.child("wl-paste", "--watch", "cliphist", "store")
        wallpaper = self.settings.get("wallpaper")
        if wallpaper:
            path = Path(wallpaper).expanduser()
            path = path if path.is_absolute() else backend.ROOT / path
            if path.is_file():
                self.child("swaybg", "-i", str(path), "-m", "fill")
        self.own_notifications()
        self.save_badge()
        self.connect("shutdown", self.shutdown)
        try:
            self.niri_overview = Overview(self, os.environ["NIRI_SOCKET"])
            self.scratchpad = Scratchpad(self.niri_overview)
        except (GLib.Error, KeyError) as error:
            self.error(f"Overview event stream: {error}")

    def child(self, *args):
        process = subprocess.Popen(args)
        self.children.append(process)
        return process

    def ready_bar(self):
        self.bar_ready = True
        self.sync_bar()
        self.refresh_badge()
        return GLib.SOURCE_REMOVE

    def sync_bar(self):
        if self.bar_ready and self.bar.poll() is None:
            try:
                self.bar.send_signal(signal.SIGUSR1 if self.state.bar else signal.SIGUSR2)
            except ProcessLookupError:
                pass

    def later(self, function, callback=None, *, pool=None):
        def finish(future):
            if self.stopping:
                return
            try:
                result = future.result()
            except Exception as error:
                GLib.idle_add(self.error, str(error))
            else:
                if callback:
                    GLib.idle_add(callback, result)
        (self.pool if pool is None else pool).submit(function).add_done_callback(finish)

    def error(self, message):
        print(message, file=sys.stderr)
        if not self.stopping:
            self.notify("Moi Desktop", "Unable to complete the action", message)
        return GLib.SOURCE_REMOVE

    def layer_window(self, namespace, keyboard=False):
        window = Gtk.Window()
        self.add_window(window)
        window.set_app_paintable(True)
        visual = window.get_screen().get_rgba_visual()
        if visual:
            window.set_visual(visual)
        GtkLayerShell.init_for_window(window)
        GtkLayerShell.set_namespace(window, namespace)
        GtkLayerShell.set_layer(window, GtkLayerShell.Layer.OVERLAY)
        GtkLayerShell.set_exclusive_zone(window, 0)
        GtkLayerShell.set_keyboard_mode(window, GtkLayerShell.KeyboardMode.EXCLUSIVE
                                      if keyboard else GtkLayerShell.KeyboardMode.NONE)
        return window

    def build_overlay(self):
        self.overlay = self.layer_window("moi-launcher", keyboard=True)
        for edge in (GtkLayerShell.Edge.TOP, GtkLayerShell.Edge.BOTTOM,
                     GtkLayerShell.Edge.LEFT, GtkLayerShell.Edge.RIGHT):
            GtkLayerShell.set_anchor(self.overlay, edge, True)
        self.background = Gtk.EventBox()
        self.background.set_visible_window(False)
        self.background.add_events(Gdk.EventMask.BUTTON_PRESS_MASK)
        self.background.connect("button-press-event", self.outside_click)
        self.overlay.add(self.background)
        self.content = style(box(spacing=0), "surface")
        self.content.set_valign(Gtk.Align.START)
        self.background.add(self.content)
        self.overlay.connect("key-press-event", self.key_press)

    def outside_click(self, _, event):
        allocation = self.content.get_allocation()
        if not (allocation.x <= event.x < allocation.x + allocation.width and
                allocation.y <= event.y < allocation.y + allocation.height):
            self.close()
            return True
        return False

    def close(self):
        self.search_request = None
        self.cancel_search_timer()
        self.search_generation += 1
        self.overlay.set_focus(None)
        self.overlay.hide()
        self.mode = ""
        self.state.close()
        self.sync_bar()

    def show(self, mode, query="", *, search_kind=None, window_scope="all", search_workspace=-1):
        self.search_request = None
        self.cancel_search_timer()
        self.search_generation += 1
        for widget in self.content.get_children():
            widget.destroy()
        self.mode = mode
        self.search_kind = search_kind
        self.search_scope = window_scope
        self.search_workspace = search_workspace
        context = self.content.get_style_context()
        if mode == "search":
            context.add_class("search-surface")
        else:
            context.remove_class("search-surface")
        centered = mode == "confirm"
        if centered:
            context.add_class("confirm-surface")
        else:
            context.remove_class("confirm-surface")
        geometry = Gdk.Display.get_default().get_monitor(0).get_geometry()
        self.screen_height = geometry.height
        detail = mode in ("audio", "brightness", "notifications", "session")
        self.surface_width = min(420 if centered else (360 if detail else 720), geometry.width - 48)
        self.content.set_size_request(self.surface_width, -1)
        self.content.set_valign(Gtk.Align.CENTER if centered else Gtk.Align.START)
        self.content.set_margin_top(0 if centered else (56 if detail else max(48, round(geometry.height * .16))))
        self.content.set_margin_end(24 if detail else 0)
        self.content.set_halign(Gtk.Align.END if detail else Gtk.Align.CENTER)
        if detail:
            self.state.show()
        else:
            self.state.close()
        if mode == "search":
            self.build_search(query)
        elif mode in ("audio", "brightness"):
            self.build_level(mode)
        elif mode == "notifications":
            self.build_history()
        elif mode == "session":
            self.build_session()
        elif mode == "shortcuts":
            self.build_shortcuts()
        self.overlay.show_all()
        self.sync_bar()
        if mode in ("search", "shortcuts"):
            self.entry.grab_focus()
            self.entry.set_position(-1)

    def key_press(self, _, event):
        key = Gdk.keyval_name(event.keyval)
        if key == "Escape" or (event.state & Gdk.ModifierType.CONTROL_MASK and key in ("bracketleft", "braceleft")):
            self.close()
            return True
        if self.mode == "search" and self.search_key_press(event):
            return True
        if self.mode == "shortcuts" and key in ("Up", "Down", "Page_Up", "Page_Down"):
            adjustment = self.shortcut_scroll.get_vadjustment()
            step = adjustment.get_page_size() * .9 if key.startswith("Page_") else 56
            direction = -1 if key in ("Up", "Page_Up") else 1
            adjustment.set_value(max(adjustment.get_lower(), min(
                adjustment.get_upper() - adjustment.get_page_size(),
                adjustment.get_value() + direction * step)))
            return True
        if self.mode == "confirm":
            modifiers = Gdk.ModifierType.CONTROL_MASK | Gdk.ModifierType.MOD1_MASK | Gdk.ModifierType.SUPER_MASK
            if not event.state & modifiers:
                if key in ("Tab", "ISO_Left_Tab", "Left", "Right"):
                    # Route focus explicitly alongside this modal's Y/N/Enter handling.
                    confirm = self.overlay.get_focus() != self.confirm_action_button
                    if key in ("Left", "Right"):
                        confirm = key == "Right"
                    (self.confirm_action_button if confirm else self.confirm_cancel_button).grab_focus()
                    self.overlay.set_focus_visible(True)
                    return True
                if key in ("Return", "KP_Enter"):
                    if self.overlay.get_focus() == self.confirm_action_button:
                        self.confirm_action_button.clicked()
                    else:
                        self.close()
                    return True
                if key.lower() == "y":
                    self.confirm_action_button.clicked()
                    return True
                if key.lower() == "n":
                    self.close()
                    return True
        if self.mode == "search" and key in ("Up", "Down"):
            selected = self.results.get_selected_row()
            index = selected.get_index() if selected else -1
            row = self.results.get_row_at_index(max(0, index + (-1 if key == "Up" else 1)))
            if row:
                self.results.select_row(row)
                allocation = row.get_allocation()
                adjustment = self.scroll.get_vadjustment()
                value, page = adjustment.get_value(), adjustment.get_page_size()
                if allocation.y < value:
                    adjustment.set_value(allocation.y)
                elif allocation.y + allocation.height > value + page:
                    adjustment.set_value(allocation.y + allocation.height - page)
            return True
        return False

    def do_command_line(self, command_line):
        args = command_line.get_arguments()[1:]
        action = args[0] if args else "start"
        if action == "scratchpad" and self.scratchpad and len(args) == 1:
            if self.overlay.get_visible() or self.search_request is not None:
                self.close()
            if not self.niri_overview.close_if_open(self.toggle_scratchpad):
                self.toggle_scratchpad()
        elif action == "niri-width" and self.niri_overview and args[1:] in (["narrower"], ["wider"]):
            try:
                self.niri_overview.step_width(args[1])
            except (OSError, ValueError) as error:
                self.error(f"niri window width: {error}")
                return 1
        elif action == "niri-touchpad" and self.niri_overview and len(args) == 1:
            try:
                self.niri_overview.toggle_touchpad()
            except (GLib.Error, OSError, ValueError) as error:
                self.error(f"niri touchpad: {error}")
                return 1
        elif action == "bar":
            self.state.toggle()
            self.sync_bar()
        elif action == "close":
            self.close()
        elif action == "toggle-search":
            if self.mode == "search" or self.search_request is not None:
                self.close()
                return 0
            if self.niri_overview and self.niri_overview.close_if_open():
                return 0
            if self.mode or (self.state.bar and not self.state.pinned):
                self.close()
            else:
                self.open_search()
        elif action == "search-mode" and len(args) == 2 and args[1] in ("clip", "app", "web"):
            self.open_search(kind=args[1])
        elif action == "window-search" and len(args) == 2 and args[1] in ("current", "all"):
            self.open_window_search(args[1])
        elif action in ("audio", "brightness", "notifications", "session", "shortcuts"):
            self.close() if self.mode == action else self.show(action)
        elif action in ("wifi", "bluetooth"):
            self.close()
            backend.spawn(*(("kitty", "-e", "nmtui-connect") if action == "wifi" else ("blueman-manager",)))
        elif action in ("volume-up", "volume-down", "mute", "brightness-up", "brightness-down"):
            self.adjust(action)
        elif action == "lock":
            self.close()
            self.lock()
        elif action == "quit":
            self.quit()
        elif action != "start":
            return 2
        return 0

    def toggle_scratchpad(self):
        try:
            self.scratchpad.toggle()
        except (OSError, ValueError) as error:
            self.error(f"Scratchpad: {error}")

    def navigate_workspace(self, _action, parameter):
        action = parameter.get_string()
        if self.scratchpad and action in WORKSPACE_ACTIONS:
            try:
                options = {"focus": True} if action.startswith("MoveColumn") else {}
                self.scratchpad.navigate(action, **options)
            except (OSError, ValueError) as error:
                self.error(f"Workspace: {error}")

    def shutdown(self, *_):
        if self.stopping:
            return
        self.stopping = True
        for process in self.children:
            if process.poll() is None:
                process.terminate()
        for process in self.children:
            try:
                process.wait(timeout=1)
            except subprocess.TimeoutExpired:
                process.kill()
        self.pool.shutdown(wait=False, cancel_futures=True)
        self.search_pool.shutdown(wait=False, cancel_futures=True)
        Gio.bus_unown_name(self.bus_owner)
