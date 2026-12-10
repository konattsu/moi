import subprocess
import time

from gi.repository import Gdk, Gio, GLib, Gtk
import backend
from .widgets import box, icon, label, style


SEARCH_PREFIXES = {"p ": "clip", "f ": "window", "w ": "web", "a ": "app"}
SEARCH_ICONS = {None: "search", "clip": "content_paste", "window": "filter_none",
                "web": "language", "app": "apps"}
SEARCH_NAMES = {None: "Search applications, windows, clipboard and the web",
                "clip": "Search clipboard history", "web": "Search the web",
                "app": "Search applications"}
SEARCH_CACHE_SECONDS = 0.5
SEARCH_SOURCE_WARNINGS = {"window": "Window search is unavailable",
                          "clip": "Clipboard history is unavailable", "app": "Application search is unavailable"}


class SearchView:
    def open_search(self, query="", *, kind=None, scope="all"):
        if self.mode == "search":
            self.set_search_kind(kind, scope)
            self.entry.reset_im_context()
            with self.entry.handler_block(self.search_changed_handler):
                self.entry.set_text(query)
            self.entry.grab_focus()
            self.entry.set_position(-1)
            self.schedule_search()
            return
        # Capture identity before our exclusive layer takes keyboard focus.
        self.close()
        self.search_session += 1
        self.search_cache.clear()
        request = self.search_request = object()

        def workspace_id():
            try:
                return backend.search_workspace().get("id", -1)
            except (OSError, ValueError, subprocess.SubprocessError):
                return -1

        def loaded(workspace):
            if self.search_request is request:
                self.show("search", query, search_kind=kind, window_scope=scope, search_workspace=workspace)

        def load_workspace():
            if self.search_request is request:
                self.later(workspace_id, loaded)

        if not self.niri_overview or not self.niri_overview.close_if_open(load_workspace):
            load_workspace()

    def open_window_search(self, scope):
        self.open_search(kind="window", scope=scope)

    def open_overview_from_search(self):
        if self.niri_overview:
            try:
                self.niri_overview.action("OpenOverview")
            except (OSError, ValueError) as error:
                self.error(f"Open Overview: {error}")

    def update_search_accessible_name(self):
        if self.search_kind == "window":
            name = "Search current workspace windows" if self.search_scope == "current" else "Search all workspace windows"
            description = "Ctrl+Tab switches the search scope"
        else:
            name = SEARCH_NAMES[self.search_kind]
            description = ""
        self.entry.get_accessible().set_name(name)
        self.entry.get_accessible().set_description(description)

    def update_search_icon(self):
        for child in self.search_icon.get_children():
            child.destroy()
        self.search_icon.add(icon(SEARCH_ICONS[self.search_kind], 18))
        self.search_icon.show_all()

    def set_search_kind(self, kind, scope="all"):
        self.search_kind = kind
        self.search_scope = scope
        self.update_search_icon()
        self.update_search_accessible_name()

    def build_search(self, query):
        search = style(box(False, 16), "search-input")
        self.search_icon = box(False, 0)
        self.search_icon.set_size_request(18, 18)
        search.pack_start(self.search_icon, False, False, 0)
        self.update_search_icon()
        self.entry = Gtk.Entry()
        self.entry.set_width_chars(1)
        self.entry.set_hexpand(True)
        search.pack_start(self.entry, True, True, 0)
        self.content.pack_start(search, False, False, 0)
        self.scroll = Gtk.ScrolledWindow()
        self.scroll.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        self.scroll.set_propagate_natural_height(True)
        self.scroll.set_max_content_height(max(120, min(420, self.screen_height - 280)))
        self.scroll.set_no_show_all(True)
        self.results = Gtk.ListBox(selection_mode=Gtk.SelectionMode.SINGLE)
        self.results.set_activate_on_single_click(True)
        self.results.connect("row-activated", self.choose)
        self.scroll.add(self.results)
        self.content.pack_start(self.scroll, False, False, 0)
        self.search_preedit = False
        self.entry.set_text(query)
        self.search_changed_handler = self.entry.connect("changed", self.search_changed)
        self.entry.connect("preedit-changed", self.search_preedit_changed)
        self.entry.connect("key-press-event", self.search_entry_key_press)
        self.entry.connect("activate", lambda _: self.choose(self.results, self.results.get_selected_row()))
        self.update_search_accessible_name()
        self.schedule_search()

    def search_changed(self, entry):
        text = entry.get_text()
        if self.search_kind is None and text == "o ":
            entry.set_text("")
            self.open_overview_from_search()
        elif self.search_kind is None and (kind := SEARCH_PREFIXES.get(text)):
            self.set_search_kind(kind, scope="current" if kind == "window" else "all")
            entry.set_text("")
        else:
            self.schedule_search()

    def search_preedit_changed(self, _entry, text):
        self.search_preedit = bool(text)

    def search_entry_key_press(self, entry, event):
        if (event.keyval == Gdk.KEY_BackSpace and not event.state & Gtk.accelerator_get_default_mod_mask()
                and self.search_kind is not None and not entry.get_text() and not self.search_preedit):
            self.set_search_kind(None)
            self.schedule_search()
            return True
        return self.key_press(entry, event)

    def search_key_press(self, event):
        if (event.keyval in (Gdk.KEY_Tab, Gdk.KEY_ISO_Left_Tab)
                and event.state & Gdk.ModifierType.CONTROL_MASK and self.search_kind == "window"):
            self.search_scope = "all" if self.search_scope == "current" else "current"
            self.update_search_accessible_name()
            self.schedule_search()
            return True
        return False

    def clear_results(self):
        for child in self.results.get_children():
            child.destroy()
        self.scroll.hide()

    def cancel_search_timer(self):
        if self.search_timer:
            GLib.source_remove(self.search_timer)
            self.search_timer = 0

    def schedule_search(self):
        self.cancel_search_timer()
        self.clear_results()
        if self.search_kind == "web":
            self.display_search()
        elif self.entry.get_text().strip() or self.search_kind is not None:
            self.search_timer = GLib.timeout_add(80, self.search)

    def needed_search_sources(self):
        if self.search_kind is None:
            return tuple(SEARCH_SOURCE_WARNINGS) if self.entry.get_text().strip() else ()
        return () if self.search_kind == "web" else (self.search_kind,)

    def collect_search_source(self, source):
        try:
            if source == "window":
                return backend.search_windows(), ""
            if source == "clip":
                return backend.run("cliphist", "list").decode(errors="replace").splitlines(), ""
            applications = sorted((app for app in Gio.AppInfo.get_all() if app.should_show() and app.get_id()),
                                  key=lambda app: app.get_display_name().casefold())
            lookup = {app.get_id(): app for app in applications}
            apps = [{"id": app.get_id(), "name": app.get_display_name(),
                     "search": app.get_display_name() + " " + (app.get_description() or "")}
                    for app in applications]
            return (lookup, apps), ""
        except (GLib.Error, OSError, ValueError, subprocess.SubprocessError):
            return None, SEARCH_SOURCE_WARNINGS[source]

    def search_source_loaded(self, source, session, result):
        self.search_loading.remove(source)
        current = session == self.search_session
        if current:
            self.search_cache[source] = (time.monotonic(), result)
        if self.mode != "search" or self.search_timer or source not in self.needed_search_sources():
            return
        if current:
            self.display_search()
        else:
            self.search()

    def search(self):
        self.search_timer = 0
        if self.mode != "search":
            return GLib.SOURCE_REMOVE
        session = self.search_session
        for source in self.needed_search_sources():
            cached = self.search_cache.get(source)
            if source in self.search_loading or (cached and time.monotonic() - cached[0] < SEARCH_CACHE_SECONDS):
                continue
            self.search_loading.add(source)
            self.later(lambda source=source: self.collect_search_source(source),
                       lambda result, source=source: self.search_source_loaded(source, session, result),
                       pool=self.search_pool)
        self.display_search()
        return GLib.SOURCE_REMOVE

    def display_search(self):
        sources = self.needed_search_sources()
        if any(source in self.search_loading or source not in self.search_cache for source in sources):
            return
        data = {}
        warnings = []
        for source in sources:
            value, warning = self.search_cache[source][1]
            data[source] = value
            if warning:
                warnings.append(warning)

        self.app_lookup, apps = data.get("app") or ({}, [])
        windows = data.get("window") or []
        if self.search_kind == "window" and self.search_scope == "current":
            windows = [window for window in windows if window["workspace_id"] == self.search_workspace]
        rows = backend.search_rows(self.entry.get_text(), apps, windows, data.get("clip") or [],
                                   self.settings["search_url"], kind=self.search_kind)
        self.clear_results()
        for item in rows:
            row = Gtk.ListBoxRow()
            row.item = item
            row.add(self.result_content(item))
            self.results.add(row)
        if rows:
            self.scroll.show()
            self.scroll.get_child().show_all()
            self.results.select_row(self.results.get_row_at_index(0))
        self.results.get_accessible().set_description(" · ".join(warnings))

    def result_content(self, item):
        row = style(box(False, 14), "result-content")
        names = {"window": "focus-windows-symbolic", "app": "application-x-executable-symbolic",
                 "clip": "edit-paste-symbolic", "web": "web-browser-symbolic"}
        image = icon(names[item["kind"]], 18)
        if item["kind"] == "app":
            app = self.app_lookup.get(item["value"])
            if app and app.get_icon():
                image = Gtk.Image.new_from_gicon(app.get_icon(), Gtk.IconSize.LARGE_TOOLBAR)
        row.pack_start(image, False, False, 0)
        texts = box(spacing=4)
        texts.pack_start(label(item["label"].replace("\n", " "), "result-title"), False, False, 0)
        if item["detail"]:
            texts.pack_start(label(item["detail"], "caption"), False, False, 0)
        row.pack_start(texts, True, True, 0)
        return row

    def choose(self, _, row):
        if row is not None:
            self.activate_item(row.item)

    def activate_item(self, item):
        app_lookup = getattr(self, "app_lookup", {})
        self.close()
        self.later(lambda: backend.activate(item, app_lookup))
