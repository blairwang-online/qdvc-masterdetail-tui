# MAINTENANCE.md

Technical notes for anyone (human or AI) maintaining this codebase.

## Overview

Three viewers present the same master–detail YAML data model in different ways:

- `masterdetail.py` — a `curses` terminal UI.
- `masterdetail_gtk.py` — a native GTK 3 desktop app (PyGObject).
- `masterdetail_html.py` — a generator that emits one self-contained HTML file.

The data model and the renderer-neutral transform are defined authoritatively in
**`SPEC.md`** and implemented in **`masterdetail_core.py`**. Read `SPEC.md` first;
this document covers how the code is organized and where the bodies are buried.

Everything targets **Python 3** and depends only on the standard library plus
**PyYAML**; the GTK app additionally needs **PyGObject + GTK 3**. There is no build
step, package manifest, or automated test suite.

## Architecture

```
                masterdetail_core.py   ← single source of truth (Python)
                  │ load_items
                  │ build_render_tree  ── render tree (SPEC §5), plain dicts
                  │ humanize_key, stringify_scalar, title_of
        ┌─────────┼───────────────────┐
        ▼         ▼                   ▼
  masterdetail  masterdetail_gtk   masterdetail_html
   .py (TUI)     .py (GTK)          .py (HTML generator)
   tree→lines    tree→widgets       (re-implements transform in JS)
```

- The two **Python** viewers (`masterdetail.py`, `masterdetail_gtk.py`) `import`
  `masterdetail_core`. They do **not** duplicate the transform; each only maps the
  render tree onto its surface.
- The **HTML** generator is the exception: its transform runs in the browser and
  therefore cannot import the Python core. It carries its own JavaScript
  reimplementation. Its agreement with the core is a matter of conformance to
  `SPEC.md`, not shared code — keep the two in sync by hand and by the conformance
  fixtures (see [Conformance](#conformance-and-testing)).

## `masterdetail_core.py` (shared core)

The single Python source of truth. Public surface:

- `load_items(path)` — parse + validate the document (SPEC §3). Returns a list;
  raises `ValueError` for a non-list top level; empty/`null` file → `[]`.
- `humanize_key(key)` — SPEC §7.2 humanization (see note below).
- `stringify_scalar(value)` — SPEC §7.1 scalar formatting (`None`→`""`,
  bool→`true`/`false`, datetimes→ISO with space separator, etc.).
- `is_scalar(value)` — not a dict and not a list.
- `title_of(item)` — SPEC §4 title, with `(untitled)` fallback.
- `build_render_tree(item)` — SPEC §6 transform → ordered list of node dicts.

Render-tree nodes are **plain dicts** (`{"type": ..., ...}`), deliberately, so the
tree serializes directly to the canonical JSON in SPEC §5.2 for fixtures — no custom
encoder needed. Node constructors (`_title_node`, etc.) are private helpers.

`yaml` is imported here; other modules that need to catch YAML parse errors do so via
`masterdetail_core.yaml.YAMLError` rather than importing PyYAML themselves.

> **Humanization detail (SPEC §7.2).** `humanize_key` uppercases only the first
> *alphabetic* character of each whitespace-separated token, leaving the rest
> unchanged. It deliberately does **not** use `str.title()`, which capitalizes after
> digits (`item2name` → `Item2Name`, wrong). Correct results include
> `item2name`→`Item2name` and `2start`→`2Start`. The JS generator mirrors this exactly
> (verified against the core across digit and Unicode cases).

## `masterdetail.py` (TUI)

- Imports `load_items`, `build_render_tree`, `title_of` from the core.
- `_tree_to_lines` / `build_detail_lines` flatten the render tree into the
  `(text, style)` line form the TUI draws; `style` is one of `title`, `section`,
  `field`, `normal`. This adapter is the only rendering logic left in the TUI.
- `wrap_lines` word-wraps those lines to a width (TUI-specific presentation).
- The **`App`** class holds UI state: `selected` (master index), `master_top` /
  `detail_top` (scroll offsets), `focus` (`MASTER`/`DETAIL`). `run` is the loop,
  `handle_key` maps keys, `draw` + `draw_*` repaint each frame.

Gotchas (unchanged):

- Full redraw every keypress; no partial updates.
- Every `addstr`/`addch` is wrapped in `try/except curses.error` because writing the
  last screen cell raises. **Do not remove these guards.**
- Detail `KEY_END` sets `detail_top` to a large sentinel; the clamp to `max_top`
  happens in `draw_detail`, not in input handling.

## `masterdetail_gtk.py` (GTK desktop app)

- GTK 3 via PyGObject (`gi.require_version("Gtk", "3.0")`). Deliberately GTK **3**,
  not 4: the GNOME2/MATE-style traditional chrome (`GtkMenuBar`, `GtkToolbar`,
  `GtkStatusbar`) is first-class in GTK3 and de-emphasized in GTK4.
- One `Gtk.Window` subclass, `MasterDetailWindow`. Chrome is built in `_build_menubar`,
  `_build_toolbar`, `_build_body` (a `GtkPaned` with a `GtkTreeView` master and a
  scrolled detail `Box`), and `_build_statusbar`.
- **Detail rendering** (`_render_detail` / `_render_node`) maps render-tree node types
  to widgets: `title`→large bold label, `field`→aligned bold-label/value row
  (`_kv_row`), `section`→bold heading + indented box, `record`→framed box,
  `list`→bulleted rows, `value`→wrapped selectable label. All user text is set via
  label text / `GLib.markup_escape_text` (for the markup labels) — never unescaped
  markup.
- **Sorting / selection model:** `self.items` is source order; `self.order` is a list
  of item indices in display order (rebuilt by `_compute_order`; alphabetical sorts by
  `title_of(...).lower()`). The `GtkListStore` carries `(title, source_index)`, so the
  selected source item is preserved across re-sorts (`_rebuild_list(keep_index=...)`,
  `_select_source_index`). This mirrors the HTML viewer's `order`-array approach and
  keeps source order recoverable per SPEC §3.4.
- **Sort UI sync:** the toolbar `ComboBoxText` and the View-menu `RadioMenuItem`s are
  kept in lockstep. Each handler guards `if mode == self.sort_mode: return` before
  acting, which prevents the combo↔radio updates from forming an infinite toggle loop.
  Keep that guard when editing either handler.
- Can **open files at runtime** via `Gtk.FileChooserDialog` (the other two viewers are
  fixed to their CLI argument). Accelerators: Ctrl+O open, Ctrl+Q quit.

## `masterdetail_html.py` (HTML generator)

- **Python side:** `load_items` (re-implemented here, same contract — this module does
  not import the core), `to_jsonable` (YAML values → JSON-safe, incl. datetimes →
  ISO with space separator), and `generate`, which serializes items to JSON and fills
  `PAGE_TEMPLATE`. CLI is `argparse` (`input`, `-o/--output`, `--title`).
- **`PAGE_TEMPLATE`:** one `str.format` string holding the whole HTML document —
  inline CSS, body markup, embedded data, and the inline JS app.
- **Client JS** (vanilla IIFE): reads the embedded JSON, reimplements the SPEC
  transform (`humanize`, `isAlpha`, `renderValue`, `renderField`, `titleOf`,
  `renderDetail`), and provides sort/filter/status/mobile behavior.

### CRITICAL: the template is a `str.format` string

Because `PAGE_TEMPLATE` is filled with `.format()`, **every literal `{`/`}` in the CSS
and JS is doubled (`{{`/`}}`)**. The only single braces are the real placeholders:
`{title}`, `{master_label}`, `{data_json}`. When editing the template:

- Double the braces in any new CSS rule or JS block, or `.format` will raise or corrupt
  output.
- Regenerate and check it still parses/runs afterward (see below).
- If this becomes too error-prone, switch to `string.Template` (`$name`) or load the
  template from a separate `.html` asset.

### Data embedding and escaping

- Items live in `<script id="data" type="application/json">…</script>`.
- `generate` does `json.dumps(...).replace("</", "<\\/")` so no `</script>` (or other
  `</…>`) in the data can close the tag early. The JS reads `textContent` and
  `JSON.parse`s it; `<\/` is valid in JS strings and round-trips. **Do not remove this.**
- All data-derived text is rendered with `textContent`, never `innerHTML`. Page title
  and master label are additionally `html.escape`d on the Python side.

### Client-side state and ordering

- `selected` indexes the original `ITEMS` array (source order); `order` is the array of
  `ITEMS` indices in current display order. Sorting rebuilds `order` only, never
  `ITEMS`, so selection is stable and source order is preserved.
- Navigation (`moveBy`) steps through `order`; the status position is
  `order.indexOf(selected) + 1`. Add a sort mode = add an `<option>` + a branch in
  `computeOrder`.

### Responsive / mobile behavior

- Desktop (>640px): master and detail side by side; back button hidden.
- Mobile (≤640px): single-pane; `.page.show-detail` toggles which pane shows. Tapping an
  item (or Enter) adds the class; the "← List" button or Esc removes it. Toolbar/status
  stay as thin bars. Pure CSS + a class toggle — no viewport JS. Test by resizing across
  640px.

## Conformance and testing

There is no automated suite yet. Conformance is defined at the **render-tree** level
(SPEC §8): a renderer conforms if the tree it builds for an item deep-equals the
canonical tree. A TUI and an HTML page can look completely different and both conform.

Manual / scriptable checks:

```bash
# TUI: run interactively, or test the pure path headlessly:
python3 -c "import masterdetail as m; \
print(*m.wrap_lines(m.build_detail_lines(m.load_items('example.yml')[0]), 60), sep='\n')"

# Core: exercise transform + formatting directly (no UI needed):
python3 -c "import masterdetail_core as c, json; \
print(json.dumps(c.build_render_tree(c.load_items('example.yml')[0]), indent=1))"

# GTK: headless smoke test needs a virtual display + GTK3 typelib:
#   apt-get install gir1.2-gtk-3.0     # if missing
#   xvfb-run -a python3 your_smoke_test.py
# Build a MasterDetailWindow('example.yml'), drive it from GLib.idle_add(...).

# HTML: regenerate and validate the output:
python3 masterdetail_html.py example.yml -o /tmp/out.html
#   - extract the embedded JSON (undo the <\/ escape) and JSON.parse it
#   - node --check the inline <script>
#   - confirm <script>/</script> tags balance
```

**Cross-renderer humanize check.** Because the JS `humanize` duplicates the core rule,
verify they agree after touching either: extract the `isAlpha`+`humanize` block from a
generated page and run it under Node against `masterdetail_core.humanize_key` over keys
with digits and Unicode letters (`item2name`, `2start`, `x__y`, `café_count`, `123`).

**Recommended next step:** a `fixtures/` directory of `input.yml` + `expected.json`
(canonical render trees, SPEC §5.2) that every renderer asserts against. This is the
mechanical guard that keeps the JS reimplementation honest and de-risks a future
Android renderer. Build it when starting the Android app, if not before.

## Status of former deviations

The two deviations recorded in SPEC §9 (as of spec v1.0 draft) are now **resolved in
code**:

1. **Digit-boundary humanization** — both the core (`humanize_key`) and the JS
   (`humanize`) implement the SPEC §7.2 rule; `str.title()` is no longer used. Verified
   to agree across digit and Unicode cases.
2. **Title node for non-mapping items** — `build_render_tree` always emits a `title`
   node first (`(untitled)` when absent), including for non-mapping items, and the TUI
   renders it via the shared tree. The HTML viewer already emitted the heading
   unconditionally.

`SPEC.md` §9 still describes these as deviations from the spec's point of view; if you
want the spec to read as fully satisfied, update SPEC §9 to mark them resolved and
consider promoting the spec from "1.0 (draft)" to "1.0". Item 3 of §9 (single source of
truth) is partially addressed: the Python viewers now share the core, but the JS
remains a separate implementation by necessity.

## Known limitations

- **JS transform is still duplicated** from the core (unavoidable: it runs in the
  browser). Guarded by SPEC + the planned fixtures, not by shared code.
- **Read-only.** No viewer edits or writes back to the YAML.
- **HTML is a build-time snapshot.** Regenerate when the data changes.
- **GTK app can't be tested in a headless CI without a virtual display** (Xvfb) and the
  GTK3 typelib installed.
- **No packaging / pinned deps / CI.** PyYAML (and, for the GTK app, PyGObject+GTK3) are
  assumed importable.
- **Sorting is title-only.** Alphabetical uses `title`; per-field sort would need a
  convention for heterogeneous items.

## Likely future work

- Sort/group by an arbitrary field.
- Build the `fixtures/` conformance suite (SPEC §8.1).
- A native Android app — a fourth renderer of the SPEC model; build it against
  `SPEC.md` + fixtures, not by reading the existing code.
- Optional packaging (console-script entry points) and a small test harness around the
  core's pure functions.
