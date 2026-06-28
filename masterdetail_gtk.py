#!/usr/bin/env python3
"""masterdetail_gtk.py - A native GTK3 desktop master-detail viewer.

A traditional GNOME2/MATE-style desktop application (menubar, toolbar,
draggable master/detail split, statusbar) for viewing master-detail YAML
data. It uses the same renderer-neutral logic as the TUI via
masterdetail_core, and maps the render tree (SPEC §5) onto GTK widgets.

Usage:
    masterdetail_gtk.py [file.yml]

If no file is given, use File > Open to choose one. Requires PyGObject and
GTK 3 (Debian/Ubuntu: python3-gi gir1.2-gtk-3.0; Fedora: python3-gobject
gtk3) -- both are normally already present on a MATE desktop.
"""

import os
import sys

import gi
gi.require_version("Gtk", "3.0")
from gi.repository import Gtk, Gdk, GLib, Pango  # noqa: E402

import masterdetail_core as mdcore  # noqa: E402
from masterdetail_core import (  # noqa: E402
    load_items, build_render_tree, title_of,
)

APP_NAME = "Master-Detail Viewer"

# Sort modes for the master list.
SORT_FILE = "file"
SORT_ALPHA = "alpha"


class MasterDetailWindow(Gtk.Window):
    def __init__(self, path=None):
        super().__init__(title=APP_NAME)
        self.set_default_size(820, 560)
        self.set_icon_name("system-file-manager")

        self.items = []          # source-order list of items
        self.order = []          # item indices in current display order
        self.sort_mode = SORT_FILE
        self.current_path = None

        self._accels = Gtk.AccelGroup()
        self.add_accel_group(self._accels)

        outer = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        self.add(outer)

        outer.pack_start(self._build_menubar(), False, False, 0)
        outer.pack_start(self._build_toolbar(), False, False, 0)
        outer.pack_start(self._build_body(), True, True, 0)
        outer.pack_start(self._build_statusbar(), False, False, 0)

        self.connect("destroy", Gtk.main_quit)

        if path:
            self.open_path(path)
        else:
            self._refresh_status()

    # -- chrome ------------------------------------------------------------

    def _build_menubar(self):
        menubar = Gtk.MenuBar()

        # File
        file_menu = Gtk.Menu()
        file_item = Gtk.MenuItem(label="_File", use_underline=True)
        file_item.set_submenu(file_menu)

        mi_open = Gtk.MenuItem(label="_Open\u2026", use_underline=True)
        mi_open.add_accelerator(
            "activate", self._accels, ord("o"),
            Gdk.ModifierType.CONTROL_MASK, Gtk.AccelFlags.VISIBLE,
        )
        mi_open.connect("activate", self.on_open)
        file_menu.append(mi_open)

        file_menu.append(Gtk.SeparatorMenuItem())

        mi_quit = Gtk.MenuItem(label="_Quit", use_underline=True)
        mi_quit.add_accelerator(
            "activate", self._accels, ord("q"),
            Gdk.ModifierType.CONTROL_MASK, Gtk.AccelFlags.VISIBLE,
        )
        mi_quit.connect("activate", lambda *_: self.close())
        file_menu.append(mi_quit)

        menubar.append(file_item)

        # View
        view_menu = Gtk.Menu()
        view_item = Gtk.MenuItem(label="_View", use_underline=True)
        view_item.set_submenu(view_menu)

        self.mi_sort_file = Gtk.RadioMenuItem(label="Sort: _File order",
                                              use_underline=True)
        self.mi_sort_file.set_active(True)
        self.mi_sort_file.connect("toggled", self.on_sort_toggled, SORT_FILE)
        view_menu.append(self.mi_sort_file)

        self.mi_sort_alpha = Gtk.RadioMenuItem(
            label="Sort: _Alphabetical", use_underline=True,
            group=self.mi_sort_file,
        )
        self.mi_sort_alpha.connect("toggled", self.on_sort_toggled, SORT_ALPHA)
        view_menu.append(self.mi_sort_alpha)

        menubar.append(view_item)

        # Help
        help_menu = Gtk.Menu()
        help_item = Gtk.MenuItem(label="_Help", use_underline=True)
        help_item.set_submenu(help_menu)
        mi_about = Gtk.MenuItem(label="_About", use_underline=True)
        mi_about.connect("activate", self.on_about)
        help_menu.append(mi_about)
        menubar.append(help_item)

        return menubar

    def _build_toolbar(self):
        toolbar = Gtk.Toolbar()
        toolbar.set_style(Gtk.ToolbarStyle.BOTH_HORIZ)

        tb_open = Gtk.ToolButton()
        tb_open.set_icon_name("document-open")
        tb_open.set_label("Open")
        tb_open.set_is_important(True)
        tb_open.set_tooltip_text("Open a YAML file")
        tb_open.connect("clicked", self.on_open)
        toolbar.insert(tb_open, -1)

        toolbar.insert(Gtk.SeparatorToolItem(), -1)

        # Sort selector lives in the toolbar as a labelled combo.
        sort_item = Gtk.ToolItem()
        sort_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        sort_box.set_margin_start(6)
        sort_box.set_margin_end(6)
        sort_box.pack_start(Gtk.Label(label="Sort:"), False, False, 0)
        self.sort_combo = Gtk.ComboBoxText()
        self.sort_combo.append(SORT_FILE, "File order")
        self.sort_combo.append(SORT_ALPHA, "Alphabetical (A\u2013Z)")
        self.sort_combo.set_active_id(SORT_FILE)
        self.sort_combo.connect("changed", self.on_sort_combo)
        sort_box.pack_start(self.sort_combo, False, False, 0)
        sort_item.add(sort_box)
        toolbar.insert(sort_item, -1)

        return toolbar

    def _build_body(self):
        paned = Gtk.Paned(orientation=Gtk.Orientation.HORIZONTAL)
        paned.set_position(260)

        # Master: a single-column TreeView of titles.
        self.store = Gtk.ListStore(str, int)  # display title, source index
        self.tree = Gtk.TreeView(model=self.store)
        self.tree.set_headers_visible(False)
        renderer = Gtk.CellRendererText()
        renderer.set_property("ellipsize", Pango.EllipsizeMode.END)
        column = Gtk.TreeViewColumn("Items", renderer, text=0)
        self.tree.append_column(column)
        self.tree.get_selection().connect("changed", self.on_selection_changed)

        master_scroll = Gtk.ScrolledWindow()
        master_scroll.set_policy(Gtk.PolicyType.AUTOMATIC,
                                 Gtk.PolicyType.AUTOMATIC)
        master_scroll.set_shadow_type(Gtk.ShadowType.IN)
        master_scroll.add(self.tree)
        paned.pack1(master_scroll, resize=False, shrink=False)

        # Detail: a scrolled, vertically-packed grid of fields.
        self.detail_scroll = Gtk.ScrolledWindow()
        self.detail_scroll.set_policy(Gtk.PolicyType.AUTOMATIC,
                                      Gtk.PolicyType.AUTOMATIC)
        self.detail_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL,
                                  spacing=0)
        self.detail_box.set_margin_top(12)
        self.detail_box.set_margin_bottom(12)
        self.detail_box.set_margin_start(16)
        self.detail_box.set_margin_end(16)
        self.detail_scroll.add(self.detail_box)
        paned.pack2(self.detail_scroll, resize=True, shrink=True)

        return paned

    def _build_statusbar(self):
        self.statusbar = Gtk.Statusbar()
        self._status_ctx = self.statusbar.get_context_id("main")
        return self.statusbar

    # -- data / actions ----------------------------------------------------

    def open_path(self, path):
        try:
            items = load_items(path)
        except FileNotFoundError:
            self._error_dialog(f"File not found:\n{path}")
            return
        except (mdcore.yaml.YAMLError, ValueError) as e:
            self._error_dialog(f"Could not load file:\n{e}")
            return

        self.items = items
        self.current_path = path
        self.set_title(f"{os.path.basename(path)} \u2014 {APP_NAME}")
        self._rebuild_list(select_first=True)

    def _compute_order(self):
        idx = list(range(len(self.items)))
        if self.sort_mode == SORT_ALPHA:
            idx.sort(key=lambda i: title_of(self.items[i]).lower())
        self.order = idx

    def _rebuild_list(self, select_first=False, keep_index=None):
        self._compute_order()
        self.store.clear()
        for i in self.order:
            self.store.append([title_of(self.items[i]), i])

        if keep_index is not None:
            self._select_source_index(keep_index)
        elif select_first and len(self.order):
            self.tree.get_selection().select_path(Gtk.TreePath.new_first())
        self._refresh_status()

    def _select_source_index(self, source_index):
        # Find the row whose stored source index matches, and select it.
        it = self.store.get_iter_first()
        while it is not None:
            if self.store.get_value(it, 1) == source_index:
                self.tree.get_selection().select_iter(it)
                path = self.store.get_path(it)
                self.tree.scroll_to_cell(path, None, False, 0, 0)
                return
            it = self.store.iter_next(it)

    def _current_source_index(self):
        model, it = self.tree.get_selection().get_selected()
        if it is None:
            return None
        return model.get_value(it, 1)

    # -- detail rendering: render tree (SPEC §5) -> GTK widgets -------------

    def _render_detail(self, item):
        for child in self.detail_box.get_children():
            self.detail_box.remove(child)

        nodes = build_render_tree(item)
        for node in nodes:
            self._render_node(node, self.detail_box, depth=0)

        self.detail_box.show_all()
        # Reset scroll to top.
        adj = self.detail_scroll.get_vadjustment()
        if adj is not None:
            adj.set_value(adj.get_lower())

    def _render_node(self, node, container, depth):
        ntype = node["type"]

        if ntype == "title":
            lbl = Gtk.Label(xalign=0.0)
            lbl.set_markup(
                f"<span size='x-large' weight='bold'>"
                f"{GLib.markup_escape_text(node['text'])}</span>"
            )
            lbl.set_margin_bottom(10)
            lbl.set_line_wrap(True)
            container.pack_start(lbl, False, False, 0)

        elif ntype == "field":
            container.pack_start(
                self._kv_row(node["label"], node["text"]), False, False, 0)

        elif ntype == "section":
            sec_lbl = Gtk.Label(xalign=0.0)
            sec_lbl.set_markup(
                f"<span weight='bold'>"
                f"{GLib.markup_escape_text(node['label'])}</span>"
            )
            sec_lbl.set_margin_top(10)
            sec_lbl.set_margin_bottom(4)
            container.pack_start(sec_lbl, False, False, 0)

            indent = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
            indent.set_margin_start(16)
            for child in node["children"]:
                self._render_node(child, indent, depth + 1)
            container.pack_start(indent, False, False, 0)

        elif ntype == "record":
            frame = Gtk.Frame()
            frame.set_shadow_type(Gtk.ShadowType.IN)
            frame.set_margin_bottom(6)
            inner = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
            inner.set_margin_top(6)
            inner.set_margin_bottom(6)
            inner.set_margin_start(8)
            inner.set_margin_end(8)
            for child in node["children"]:
                self._render_node(child, inner, depth + 1)
            frame.add(inner)
            container.pack_start(frame, False, False, 0)

        elif ntype == "list":
            for text in node["items"]:
                row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
                bullet = Gtk.Label(label="\u2022", xalign=0.0)
                val = Gtk.Label(label=text, xalign=0.0)
                val.set_line_wrap(True)
                val.set_selectable(True)
                row.pack_start(bullet, False, False, 0)
                row.pack_start(val, False, False, 0)
                container.pack_start(row, False, False, 0)

        elif ntype == "value":
            val = Gtk.Label(label=node["text"], xalign=0.0)
            val.set_line_wrap(True)
            val.set_selectable(True)
            container.pack_start(val, False, False, 0)

    def _kv_row(self, label, value):
        """A native-style aligned key/value row (bold label : value)."""
        row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        row.set_margin_bottom(3)

        k = Gtk.Label(xalign=0.0, yalign=0.0)
        k.set_markup(f"<b>{GLib.markup_escape_text(label)}</b>")
        k.set_width_chars(16)
        k.set_max_width_chars(16)
        k.set_line_wrap(True)

        v = Gtk.Label(label=value, xalign=0.0, yalign=0.0)
        v.set_line_wrap(True)
        v.set_selectable(True)

        row.pack_start(k, False, False, 0)
        row.pack_start(v, True, True, 0)
        return row

    # -- status ------------------------------------------------------------

    def _refresh_status(self):
        self.statusbar.pop(self._status_ctx)
        n = len(self.items)
        total = f"{n} item" + ("" if n == 1 else "s")
        src = self._current_source_index()
        if n == 0 or src is None:
            msg = total
        else:
            pos = self.order.index(src) + 1
            msg = f"{total}    \u00b7    {pos} of {n}: {title_of(self.items[src])}"
        self.statusbar.push(self._status_ctx, msg)

    # -- signal handlers ---------------------------------------------------

    def on_selection_changed(self, _selection):
        src = self._current_source_index()
        if src is None:
            return
        self._render_detail(self.items[src])
        self._refresh_status()

    def on_sort_combo(self, combo):
        mode = combo.get_active_id()
        if mode == self.sort_mode:
            return
        self.sort_mode = mode
        # keep menu radio items in sync
        (self.mi_sort_alpha if mode == SORT_ALPHA
         else self.mi_sort_file).set_active(True)
        keep = self._current_source_index()
        self._rebuild_list(keep_index=keep)

    def on_sort_toggled(self, item, mode):
        if not item.get_active() or mode == self.sort_mode:
            return
        self.sort_mode = mode
        self.sort_combo.set_active_id(mode)  # triggers on_sort_combo -> rebuild

    def on_open(self, _widget):
        dialog = Gtk.FileChooserDialog(
            title="Open YAML file", parent=self,
            action=Gtk.FileChooserAction.OPEN,
        )
        dialog.add_buttons(
            "_Cancel", Gtk.ResponseType.CANCEL,
            "_Open", Gtk.ResponseType.OK,
        )
        flt = Gtk.FileFilter()
        flt.set_name("YAML files")
        flt.add_pattern("*.yml")
        flt.add_pattern("*.yaml")
        dialog.add_filter(flt)
        flt_all = Gtk.FileFilter()
        flt_all.set_name("All files")
        flt_all.add_pattern("*")
        dialog.add_filter(flt_all)

        if dialog.run() == Gtk.ResponseType.OK:
            path = dialog.get_filename()
            dialog.destroy()
            self.open_path(path)
        else:
            dialog.destroy()

    def on_about(self, _widget):
        about = Gtk.AboutDialog(transient_for=self, modal=True)
        about.set_program_name(APP_NAME)
        about.set_comments(
            "A read-only viewer for master-detail data defined in YAML."
        )
        about.set_logo_icon_name("system-file-manager")
        about.run()
        about.destroy()

    def _error_dialog(self, text):
        dlg = Gtk.MessageDialog(
            transient_for=self, modal=True,
            message_type=Gtk.MessageType.ERROR,
            buttons=Gtk.ButtonsType.CLOSE, text=text,
        )
        dlg.run()
        dlg.destroy()


def main():
    path = sys.argv[1] if len(sys.argv) > 1 else None
    win = MasterDetailWindow(path)
    win.show_all()
    Gtk.main()


if __name__ == "__main__":
    main()
