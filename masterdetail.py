#!/usr/bin/env python3
"""masterdetail.py - A read-only TUI master-detail viewer for YAML data.

Usage:
    masterdetail.py example.yml

Layout:
    - Left sidebar ("master"): list of items, shown by their `title`.
    - Right pane ("detail"): all fields of the selected item.

Keys:
    Up / Down / j / k    Move selection (master) or scroll (detail)
    PgUp / PgDn          Page scroll the focused pane
    Home / End           Jump to top / bottom of focused pane
    Tab                  Switch focus between master and detail
    Left / Right / h / l Focus master / detail respectively
    q / Esc              Quit
"""

import curses
import sys

try:
    import yaml
except ImportError:
    sys.stderr.write("This program requires PyYAML. Install it with: pip install pyyaml\n")
    sys.exit(1)


# --------------------------------------------------------------------------
# Data loading & rendering helpers
# --------------------------------------------------------------------------

def load_items(path):
    with open(path, "r", encoding="utf-8") as f:
        data = yaml.safe_load(f)
    if data is None:
        return []
    if not isinstance(data, list):
        raise ValueError("Top-level YAML must be a list of items.")
    return data


def humanize_key(key):
    """case_notes -> 'Case Notes', email_addresses -> 'Email Addresses'."""
    return str(key).replace("_", " ").title()


def render_value(lines, value, indent):
    """Append rendered text lines for an arbitrary YAML value."""
    pad = "  " * indent
    if isinstance(value, dict):
        for k, v in value.items():
            label = humanize_key(k)
            if isinstance(v, (dict, list)):
                lines.append((f"{pad}{label}:", "key"))
                render_value(lines, v, indent + 1)
            else:
                lines.append((f"{pad}{label}: {v}", "key"))
    elif isinstance(value, list):
        for item in value:
            if isinstance(item, (dict, list)):
                render_value(lines, item, indent)
                lines.append(("", "normal"))  # spacer between records
            else:
                lines.append((f"{pad}- {item}", "normal"))
    else:
        for raw in str(value).splitlines() or [""]:
            lines.append((f"{pad}{raw}", "normal"))


def build_detail_lines(item):
    """Return a list of (text, style) tuples for an item's detail view."""
    lines = []
    if not isinstance(item, dict):
        render_value(lines, item, 0)
        return lines

    title = item.get("title", "(untitled)")
    lines.append((str(title), "title"))
    lines.append(("", "normal"))

    for key, value in item.items():
        if key == "title":
            continue
        label = humanize_key(key)
        if isinstance(value, (dict, list)):
            lines.append((f"{label}:", "section"))
            render_value(lines, value, 1)
            lines.append(("", "normal"))
        else:
            lines.append((f"{label}: {value}", "field"))
    return lines


def wrap_lines(lines, width):
    """Word-wrap (text, style) tuples to the given width, preserving indent."""
    if width < 1:
        width = 1
    wrapped = []
    for text, style in lines:
        if text == "":
            wrapped.append(("", style))
            continue
        indent = len(text) - len(text.lstrip(" "))
        prefix = " " * indent
        content = text[indent:]
        avail = max(1, width - indent)
        # Greedy word wrap.
        words = content.split(" ")
        cur = ""
        for w in words:
            if not cur:
                cur = w
            elif len(cur) + 1 + len(w) <= avail:
                cur += " " + w
            else:
                wrapped.append((prefix + cur, style))
                cur = w
            # Hard-break overly long single words.
            while len(cur) > avail:
                wrapped.append((prefix + cur[:avail], style))
                cur = cur[avail:]
        wrapped.append((prefix + cur, style))
    return wrapped


# --------------------------------------------------------------------------
# TUI
# --------------------------------------------------------------------------

MASTER = 0
DETAIL = 1


class App:
    def __init__(self, items):
        self.items = items
        self.selected = 0          # selected master index
        self.master_top = 0        # scroll offset of master list
        self.detail_top = 0        # scroll offset of detail view
        self.focus = MASTER

    # -- styling -----------------------------------------------------------
    def init_styles(self):
        curses.start_color()
        curses.use_default_colors()
        curses.init_pair(1, curses.COLOR_CYAN, -1)     # title
        curses.init_pair(2, curses.COLOR_YELLOW, -1)   # section / key
        curses.init_pair(3, curses.COLOR_GREEN, -1)    # field label area
        self.attr = {
            "title": curses.color_pair(1) | curses.A_BOLD,
            "section": curses.color_pair(2) | curses.A_BOLD,
            "key": curses.color_pair(2),
            "field": curses.color_pair(3),
            "normal": curses.A_NORMAL,
        }

    # -- main loop ---------------------------------------------------------
    def run(self, stdscr):
        curses.curs_set(0)
        self.init_styles()
        stdscr.keypad(True)
        while True:
            self.draw(stdscr)
            ch = stdscr.getch()
            if not self.handle_key(ch, stdscr):
                break

    # -- input -------------------------------------------------------------
    def handle_key(self, ch, stdscr):
        if ch in (ord("q"), 27):  # q or Esc
            return False
        if ch == ord("\t"):
            self.focus = DETAIL if self.focus == MASTER else MASTER
            return True
        if ch in (curses.KEY_LEFT, ord("h")):
            self.focus = MASTER
            return True
        if ch in (curses.KEY_RIGHT, ord("l")):
            self.focus = DETAIL
            return True

        h, w = stdscr.getmaxyx()
        body_h = h - 2  # minus header + footer
        page = max(1, body_h - 1)

        if self.focus == MASTER:
            if ch in (curses.KEY_DOWN, ord("j")):
                self.move_selection(1, body_h)
            elif ch in (curses.KEY_UP, ord("k")):
                self.move_selection(-1, body_h)
            elif ch == curses.KEY_NPAGE:
                self.move_selection(page, body_h)
            elif ch == curses.KEY_PPAGE:
                self.move_selection(-page, body_h)
            elif ch == curses.KEY_HOME:
                self.selected = 0
                self.detail_top = 0
            elif ch == curses.KEY_END:
                self.selected = max(0, len(self.items) - 1)
                self.detail_top = 0
        else:  # DETAIL
            if ch in (curses.KEY_DOWN, ord("j")):
                self.detail_top += 1
            elif ch in (curses.KEY_UP, ord("k")):
                self.detail_top = max(0, self.detail_top - 1)
            elif ch == curses.KEY_NPAGE:
                self.detail_top += page
            elif ch == curses.KEY_PPAGE:
                self.detail_top = max(0, self.detail_top - page)
            elif ch == curses.KEY_HOME:
                self.detail_top = 0
            elif ch == curses.KEY_END:
                self.detail_top = 10 ** 9  # clamped during draw
        return True

    def move_selection(self, delta, body_h):
        if not self.items:
            return
        self.selected = max(0, min(len(self.items) - 1, self.selected + delta))
        self.detail_top = 0
        # keep selection visible
        if self.selected < self.master_top:
            self.master_top = self.selected
        elif self.selected >= self.master_top + body_h:
            self.master_top = self.selected - body_h + 1

    # -- drawing -----------------------------------------------------------
    def draw(self, stdscr):
        stdscr.erase()
        h, w = stdscr.getmaxyx()
        if h < 3 or w < 20:
            stdscr.addstr(0, 0, "Terminal too small.")
            stdscr.refresh()
            return

        master_w = max(16, min(40, w // 3))
        detail_x = master_w + 1
        detail_w = w - detail_x
        body_h = h - 2

        self.draw_header(stdscr, w, master_w)
        self.draw_master(stdscr, master_w, body_h)
        # vertical separator
        for y in range(1, 1 + body_h):
            try:
                stdscr.addch(y, master_w, curses.ACS_VLINE)
            except curses.error:
                pass
        self.draw_detail(stdscr, detail_x, detail_w, body_h)
        self.draw_footer(stdscr, h, w)
        stdscr.refresh()

    def draw_header(self, stdscr, w, master_w):
        m_label = " MASTER "
        d_label = " DETAIL "
        m_attr = curses.A_REVERSE if self.focus == MASTER else curses.A_BOLD
        d_attr = curses.A_REVERSE if self.focus == DETAIL else curses.A_BOLD
        try:
            stdscr.addstr(0, 0, m_label.ljust(master_w)[:master_w], m_attr)
            stdscr.addstr(0, master_w + 1, d_label, d_attr)
            stdscr.addstr(0, master_w + 1 + len(d_label),
                          " " * max(0, w - master_w - 1 - len(d_label)))
        except curses.error:
            pass

    def draw_master(self, stdscr, master_w, body_h):
        if not self.items:
            try:
                stdscr.addstr(1, 0, "(no items)")
            except curses.error:
                pass
            return
        visible = self.items[self.master_top:self.master_top + body_h]
        for i, item in enumerate(visible):
            idx = self.master_top + i
            title = item.get("title", "(untitled)") if isinstance(item, dict) else str(item)
            text = f" {title}"
            text = text[:master_w].ljust(master_w)
            attr = curses.A_NORMAL
            if idx == self.selected:
                attr = curses.A_REVERSE if self.focus == MASTER else curses.A_BOLD
            try:
                stdscr.addstr(1 + i, 0, text, attr)
            except curses.error:
                pass

    def draw_detail(self, stdscr, x, width, body_h):
        if not self.items:
            return
        item = self.items[self.selected]
        lines = wrap_lines(build_detail_lines(item), width - 1)

        max_top = max(0, len(lines) - body_h)
        if self.detail_top > max_top:
            self.detail_top = max_top

        visible = lines[self.detail_top:self.detail_top + body_h]
        for i, (text, style) in enumerate(visible):
            try:
                stdscr.addstr(1 + i, x, text[:width - 1],
                              self.attr.get(style, curses.A_NORMAL))
            except curses.error:
                pass

        # scroll indicator
        if len(lines) > body_h:
            pct = int(100 * self.detail_top / max_top) if max_top else 100
            tag = f"[{pct}%]"
            try:
                stdscr.addstr(0 + body_h, x + width - 1 - len(tag), tag,
                              curses.A_DIM)
            except curses.error:
                pass

    def draw_footer(self, stdscr, h, w):
        hint = ("Tab/←→ focus  ↑↓/jk move  PgUp/PgDn  Home/End  q quit")
        try:
            stdscr.addstr(h - 1, 0, hint[:w - 1].ljust(w - 1), curses.A_DIM)
        except curses.error:
            pass


def main():
    if len(sys.argv) != 2:
        sys.stderr.write("Usage: masterdetail.py <file.yml>\n")
        sys.exit(2)
    try:
        items = load_items(sys.argv[1])
    except FileNotFoundError:
        sys.stderr.write(f"File not found: {sys.argv[1]}\n")
        sys.exit(1)
    except (yaml.YAMLError, ValueError) as e:
        sys.stderr.write(f"Failed to parse YAML: {e}\n")
        sys.exit(1)

    curses.wrapper(App(items).run)


if __name__ == "__main__":
    main()
