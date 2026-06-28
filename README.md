# masterdetail

Define a **master–detail** dataset in a YAML file, then view it three ways: as a terminal UI, as a native desktop application, or as a single self-contained webpage. The data is a flat list of items; each item shows in a left-hand list (the *master*) by its `title`, and selecting one displays all of its fields in the main pane (the *detail*).

All three viewers render the same data identically, because they share one documented data model (see `SPEC.md`) and the Python viewers share a common core module.

## The data format

A YAML file with a top-level list of items. Each item is rendered generically — any fields, nesting, lists, and multi-line text are supported. `title` is the only special key (it labels the item in the list).

```yaml
- title: John Smith
  username: johnsmith
  birthday: 15 Jul 1989
  case_notes:
  - casenote_timestamp: 2026-01-03 12:34:56
    text: Bumped into John on the bus. He is moving to Melbourne in a few months.
- title: Alice Bob
  username: alicebob
  email_addresses:
  - alicebob@example.com
  - a_bob@work.example.com
```

## The viewers

All require Python 3 and PyYAML (`pip install pyyaml`).

### Terminal UI

Read-only, keyboard-driven, runs anywhere there's a terminal.

```
python3 masterdetail.py example.yml
```

Tab or ←/→ switches focus between the two panes; ↑/↓ (or j/k) moves the selection or scrolls; `q` quits.

### Desktop application (GTK)

A native GTK 3 desktop app with the traditional menubar / toolbar / statusbar look and feel — designed to sit naturally alongside MATE apps like Pluma and Atril, and to pick up your active desktop theme.

```
python3 masterdetail_gtk.py [example.yml]
```

If no file is given, use **File ▸ Open** to choose one at runtime. Offers file-order vs. alphabetical sorting and a draggable master/detail split. Requires PyGObject and GTK 3 (Debian/Ubuntu: `python3-gi gir1.2-gtk-3.0`; Fedora: `python3-gobject gtk3`), which are normally already present on a GTK-based desktop.

### Self-contained webpage

Generates one `.html` file with everything inline — no server, no internet, no external assets.

```
python3 masterdetail_html.py example.yml -o example.html
```

Open the result in any browser. Includes a sort toggle (file order vs. alphabetical), a filter box, a status bar, and a mobile-friendly single-pane layout.

## Project files

| File | Purpose |
|------|---------|
| `masterdetail_core.py` | Shared data model & render-tree logic (imported by the Python viewers) |
| `masterdetail.py` | Terminal UI viewer (curses) |
| `masterdetail_gtk.py` | Native GTK 3 desktop app |
| `masterdetail_html.py` | Generates the standalone HTML page |
| `SPEC.md` | Authoritative data-model & rendering specification |
| `MAINTENANCE.md` | Technical notes for maintainers |
| `example.yml` | Sample dataset |
| `example.html` | Sample generated webpage |

## Status

Read-only viewers. A native Android app is a possible future direction; it would be a fourth renderer of the model defined in `SPEC.md`.
