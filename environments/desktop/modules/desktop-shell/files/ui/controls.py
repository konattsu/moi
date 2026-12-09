import subprocess

from gi.repository import Atk, GLib, Gtk, Pango
import backend
from .widgets import box, icon, label, style

class ControlsView:
    def build_shortcuts(self):
        generation = self.search_generation
        load_error = None
        header = style(box(spacing=4), "detail-body")
        header.pack_start(label("Keyboard shortcuts", "result-title"), False, False, 0)
        self.entry = style(Gtk.Entry(), "shortcut-filter")
        self.entry.set_width_chars(1)
        self.entry.set_placeholder_text("Filter by key or action")
        self.entry.get_accessible().set_name("Filter keyboard shortcuts")
        header.pack_start(self.entry, False, False, 0)
        self.content.pack_start(header, False, False, 0)
        scroll = Gtk.ScrolledWindow()
        self.shortcut_scroll = scroll
        scroll.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        scroll.set_propagate_natural_height(True)
        scroll.set_max_content_height(max(80, min(480, self.screen_height - 280)))
        self.shortcut_list = Gtk.ListBox(selection_mode=Gtk.SelectionMode.NONE)
        self.shortcut_list.set_filter_func(lambda row: all(
            word in row.search_text for word in self.entry.get_text().casefold().split()))
        scroll.add(self.shortcut_list)
        self.content.pack_start(scroll, False, False, 0)
        status = label("Loading shortcuts…", "muted")
        status.set_margin_start(16)
        status.set_margin_bottom(12)
        self.content.pack_start(status, False, False, 0)

        def filtered(*_):
            self.shortcut_list.invalidate_filter()
            empty = not any(row.get_child_visible() for row in self.shortcut_list.get_children())
            status.set_text(load_error or "No matching shortcuts")
            status.set_visible(empty)

        self.entry.connect("changed", filtered)

        def collect():
            try:
                return backend.shortcut_rows(), None
            except (OSError, ValueError, subprocess.SubprocessError):
                return [], "Unable to load shortcuts"

        def loaded(result):
            nonlocal load_error
            if self.mode != "shortcuts" or generation != self.search_generation:
                return
            rows, load_error = result
            for item in rows:
                row = Gtk.ListBoxRow(activatable=False, selectable=False)
                row.search_text = (item["keys"] + " " + item["description"]).casefold()
                contents = style(box(spacing=4), "result-content")
                keys = label(item["keys"], "shortcut-keys")
                keys.set_ellipsize(Pango.EllipsizeMode.NONE)
                keys.set_line_wrap(True)
                keys.set_line_wrap_mode(Pango.WrapMode.WORD_CHAR)
                keys.set_max_width_chars(max(20, self.surface_width // 9))
                contents.pack_start(keys, False, False, 0)
                description = label(item["description"])
                description.set_ellipsize(Pango.EllipsizeMode.NONE)
                description.set_line_wrap(True)
                description.set_line_wrap_mode(Pango.WrapMode.WORD_CHAR)
                description.set_max_width_chars(max(20, self.surface_width // 9))
                contents.pack_start(description, False, False, 0)
                row.add(contents)
                self.shortcut_list.add(row)
            self.shortcut_list.show_all()
            filtered()

        self.later(collect, loaded)

    def build_level(self, kind):
        generation = self.search_generation
        body = style(box(spacing=16), "detail-body")
        readout = label("—", "level-value")
        body.pack_start(readout, False, False, 0)
        scale = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, 0 if kind == "audio" else backend.BRIGHTNESS_MIN, 100, 1)
        scale.set_draw_value(False)
        scale.get_accessible().set_name("Volume" if kind == "audio" else "Screen brightness")
        body.pack_start(scale, False, False, 0)
        def loaded(value):
            if self.mode != kind or generation != self.search_generation:
                return
            scale.set_value(value)
            readout.set_text(f"{value:.0f}%")
            def changed(widget):
                value = round(widget.get_value())
                readout.set_text(f"{value}%")
                if self.level_timer:
                    GLib.source_remove(self.level_timer)
                def apply():
                    self.level_timer = 0
                    self.later(lambda: backend.set_level(kind, value))
                    return GLib.SOURCE_REMOVE
                self.level_timer = GLib.timeout_add(80, apply)
            scale.connect("value-changed", changed)
        self.content.pack_start(body, False, False, 0)
        self.later(lambda: backend.get_level(kind), loaded)
        if kind == "audio":
            self.action_row("Audio devices", "audio-speakers-symbolic", lambda: backend.spawn("pavucontrol"))

    def action_row(self, title, image, callback):
        button = style(Gtk.Button(), "action-row")
        contents = box(False, 12)
        contents.pack_start(icon(image), False, False, 0)
        contents.pack_start(label(title), True, True, 0)
        button.add(contents)
        def clicked(_):
            self.close()
            callback()
        button.connect("clicked", clicked)
        self.content.pack_start(button, False, False, 0)
        return button

    def build_session(self):
        self.action_row("Lock", "system-lock-screen-symbolic", self.lock)
        self.action_row("Sleep", "weather-clear-night-symbolic", lambda: backend.spawn("systemctl", "suspend"))
        self.action_row("Restart…", "system-reboot-symbolic", lambda: self.confirm("Restart", "reboot"))
        self.action_row("Shut down…", "system-shutdown-symbolic", lambda: self.confirm("Shut down", "poweroff"))

    def confirm(self, title, command):
        self.show_confirmation("Session", title + "?", title,
                               lambda: backend.spawn("systemctl", command), "system-shutdown-symbolic")

    def confirm_zen_close(self, address):
        backend.selector(address)
        self.show_confirmation("Zen Browser", "Close this window?", "Close window",
                               lambda: self.later(lambda: backend.close_zen(address)), "web-browser-symbolic")

    def confirm_workspace_delete(self, identity):
        backend.workspace_selector(identity)
        state = backend.workspace_state() or {}
        workspace = next((row for row in state.get("workspaces", []) if row["id"] == identity), None)
        context = f"Workspace {workspace['position']}" if workspace else "Workspace"
        self.show_confirmation(context, "Delete this workspace?", "Delete workspace",
                               lambda: self.later(lambda: backend.workspace_action("delete-confirmed", identity)),
                               "focus-windows-symbolic", "All windows in this workspace will be closed.")

    def show_confirmation(self, context, title, action_title, callback, image_name, description=""):
        self.show("confirm")
        body = style(box(spacing=24), "confirm-body")
        accessible = body.get_accessible()
        accessible.set_role(Atk.Role.DIALOG)
        accessible.set_name(context + ": " + title)
        accessible.set_description((description + " " if description else "") +
                                   "Y confirms. N or Escape cancels.")
        header = box(False, 14)
        image = icon(image_name, 24)
        image.get_accessible().set_role(Atk.Role.REDUNDANT_OBJECT)
        header.pack_start(image, False, False, 0)
        text = box(spacing=4)
        text.pack_start(label(context, "muted"), False, False, 0)
        heading = label(title, "confirm-title")
        heading.set_ellipsize(Pango.EllipsizeMode.NONE)
        heading.set_line_wrap(True)
        heading.set_max_width_chars(max(16, (self.surface_width - 88) // 11))
        text.pack_start(heading, False, False, 0)
        header.pack_start(text, True, True, 0)
        body.pack_start(header, False, False, 0)
        if description:
            explanation = label(description)
            explanation.set_ellipsize(Pango.EllipsizeMode.NONE)
            explanation.set_line_wrap(True)
            explanation.set_max_width_chars(max(20, (self.surface_width - 48) // 8))
            body.pack_start(explanation, False, False, 0)
        actions = box(False, 10)
        actions.set_homogeneous(True)

        def button(title, key, callback):
            widget = style(Gtk.Button(), "confirm-button")
            contents = box(False, 8)
            caption = label(title)
            caption.set_ellipsize(Pango.EllipsizeMode.NONE)
            caption.set_line_wrap(True)
            caption.set_max_width_chars(max(8, (self.surface_width - 140) // 16))
            contents.pack_start(caption, True, True, 0)
            contents.pack_end(label(key, "confirm-key"), False, False, 0)
            widget.add(contents)
            widget.get_accessible().set_name(title)
            def clicked(_):
                self.close()
                callback()
            widget.connect("clicked", clicked)
            actions.pack_start(widget, True, True, 0)
            return widget

        cancel = button("Cancel", "N", lambda: None)
        self.confirm_cancel_button = cancel
        cancel.get_accessible().set_description("Cancel this action. N or Escape.")
        self.confirm_action_button = style(button(action_title, "Y", callback), "confirm-close")
        self.confirm_action_button.get_accessible().set_description(action_title + ". Y.")
        body.pack_start(actions, False, False, 0)
        self.content.pack_start(body, False, False, 0)
        self.content.show_all()
        cancel.grab_focus()
        self.overlay.set_focus_visible(True)

    def lock(self):
        backend.spawn("hyprlock", "--no-fade-in", "--config", str(backend.ROOT / "generated/hyprlock.conf"))

    def adjust(self, action):
        self.later(lambda: backend.control(action), lambda _: self.flash())

    def flash(self):
        generation = self.state.flash()
        self.sync_bar()
        def expire():
            self.state.expire(generation)
            self.sync_bar()
            return GLib.SOURCE_REMOVE
        GLib.timeout_add(self.settings["bar_timeout_ms"], expire)
