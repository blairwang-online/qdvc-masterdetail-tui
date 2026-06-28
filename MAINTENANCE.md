# MAINTENANCE.md

Technical notes for anyone (human or AI) maintaining this codebase.

## Overview

Two independent Python scripts read the same YAML data model and present it as a
master–detail interface in two different renderers:

- `masterdetail.py` — a `curses`-based terminal UI.
- `masterdetail_html.py` — a generator that emits one self-contained HTML file.

There is no shared library module. The two scripts each contain their own copy of
the data-loading and rendering logic. This duplication is deliberate for now (each
script is small and standalone), but see [Known limitations](#known-limitations).

Both target **Python 3** and depend only on the standard library plus **PyYAML**.
No build step, package manifest, or test suite currently exists.

## The data model

The contract both renderers assume:

- The YAML root is a **list**. A non-list root raises `ValueError`; an empty/`null`
  file yields an empty list. (`load_items` enforces this in both scripts.)
- Each list entry is an **item**, normally a mapping (dict).
- The key **`title`** is special: it labels the item in the master list and is shown
  as the heading (not repeated as a field) in the detail view. Items without a
  `title` fall back to the literal string `(untitled)`.
- All other keys are rendered generically and recursively: scalars become
  `Label: value` rows; lists of scalars become bullet lists; lists of mappings
  become repeated "records"; nested mappings become indented sections.
- Key names are humanized for display: `case_notes` → "Case Notes"
  (underscores to spaces, title-cased). Source data is never mutated.

If you change the data model (e.g. introduce a second special key, or support a
non-list root), you must update **both** scripts to keep them consistent.

## `masterdetail.py` (TUI)

Structure:

- **Pure helpers** (renderer-agnostic, no curses): `load_items`, `humanize_key`,
  `render_value`, `build_detail_lines`, `wrap_lines`. These convert an item into a
  flat list of `(text, style)` tuples and word-wrap them to a width. `style` is one
  of `title`, `section`, `key`, `field`, `normal`.
- **`App` class** holds all UI state: `selected` (master index), `master_top` and
  `detail_top` (scroll offsets), and `focus` (`MASTER`/`DETAIL` constants).
  `run` is the main loop; `handle_key` maps keys to actions; `draw` (and its
  `draw_*` sub-methods) repaint the screen each frame.

Implementation notes / gotchas:

- The screen is redrawn in full every keypress; there is no partial-update logic.
- `curses.addstr` raises `curses.error` when writing to the last cell of the screen
  or off-screen. Every `addstr`/`addch` call is wrapped in `try/except curses.error`
  for this reason — do not remove these guards.
- `KEY_END` in the detail pane sets `detail_top` to a huge sentinel (`10**9`); the
  actual clamp to `max_top` happens in `draw_detail`. Scroll clamping for the detail
  pane lives in the draw step, not the input step.
- The master column width is `max(16, min(40, w // 3))`; the detail pane gets the
  rest. A vertical line separates them.
- Colors are initialized in `init_styles` with `use_default_colors()` so the
  terminal's own background shows through (the `-1` background).
- Minimum usable size is checked in `draw` (`h < 3 or w < 20`).

## `masterdetail_html.py` (HTML generator)

Structure:

- **Python side**: `load_items` (same contract), `to_jsonable` (converts
  YAML-parsed values — notably `datetime`/`date`/`time` — into JSON-safe types),
  and `generate` which serializes the items to JSON and substitutes them into
  `PAGE_TEMPLATE`. CLI is `argparse`-based (`input`, `-o/--output`, `--title`).
- **`PAGE_TEMPLATE`**: a single Python `str.format` template containing the entire
  HTML document — inline `<style>`, the body markup, the embedded data, and the
  inline `<script>` app.
- **Client-side JS** (vanilla, IIFE, no frameworks): reads the embedded JSON, then
  builds the list and detail DOM. Mirrors the TUI's rendering rules
  (`humanize`, `renderValue`, `renderField`, `titleOf`, `renderDetail`).

### CRITICAL: the template is a `str.format` string

Because `PAGE_TEMPLATE` is formatted with `.format()`, **every literal `{` and `}`
in the CSS and JS is doubled (`{{` / `}}`)**. The only single braces are the real
placeholders: `{title}`, `{master_label}`, and `{data_json}`. When editing the
template:

- Any new CSS rule or JS block you add must have its braces doubled, or `.format`
  will raise `KeyError`/`IndexError` or silently corrupt output.
- After editing, always regenerate and confirm it still runs (see [Verifying](#verifying-changes)).
- If brace-doubling becomes too error-prone, consider switching to `string.Template`
  (`$name` placeholders) or reading the template from a separate `.html` asset file.

### Data embedding and escaping

- Items are embedded inside `<script id="data" type="application/json">…</script>`.
- `generate` does `json.dumps(...).replace("</", "<\\/")` so that any `</script>`
  or other `</…>` sequence inside the data cannot prematurely close the script tag.
  The JS side reads `textContent` and `JSON.parse`s it (the `<\/` is valid in a JS
  string and parses back correctly). **Do not remove this replace.**
- All user-derived text rendered into the DOM is set via `textContent`, never
  `innerHTML`, so embedded markup in the data is shown literally, not executed.
  The page title and master label are additionally `html.escape`d on the Python side.

### Client-side state and ordering

- `selected` is an index into the original `ITEMS` array (source order).
- `order` is an array of `ITEMS` indices in the **current display order**. Sorting
  rebuilds `order` only; it never reorders `ITEMS`. This keeps `selected` stable
  across sort changes and preserves the original file order for "File order".
- Navigation (`moveBy`) steps through `order`, not raw indices, so arrow keys follow
  the visible order. The status bar position is `order.indexOf(selected) + 1`.
- Adding a new sort mode = add an `<option>` and a branch in `computeOrder`.

### Responsive / mobile behavior

- Desktop (>640px): master and detail side by side; the back button is hidden.
- Mobile (≤640px): single-pane. Both panes are full width; `.page.show-detail`
  toggles which one is visible. Tapping an item (or `Enter`) adds `show-detail`;
  the "← List" button or `Esc` removes it. The toolbar and status bar remain as
  thin fixed bars top and bottom.
- This is pure CSS + a class toggle; there is no viewport-width JS. Test by resizing
  the browser across the 640px breakpoint.

## Verifying changes

There is no automated test suite. After any change, at minimum:

```bash
# TUI: run it interactively against the sample.
python3 masterdetail.py example.yml

# HTML: regenerate and sanity-check the output.
python3 masterdetail_html.py example.yml -o /tmp/out.html
```

Useful non-interactive checks for the HTML generator:

- Extract the embedded JSON and confirm it `JSON.parse`s (undo the `<\/` escape
  first) and that titles/fields are present.
- Syntax-check the emitted JS with `node --check` if Node is available.
- Confirm `<script>`/`</script>` tags are balanced.

For the TUI's pure helpers you can import the module and call `build_detail_lines`
/ `wrap_lines` directly without a terminal, which is the easiest way to test
rendering logic headlessly.

## Known limitations

- **Duplicated logic.** The data model, key humanization, and rendering rules exist
  separately in Python (TUI) and JS (HTML). Changes must be applied in both places.
  If a third renderer is added (e.g. Android), factor the data contract into a
  documented spec rather than copying again.
- **Read-only.** Neither tool edits or writes back to the YAML.
- **Generated-at-build-time.** The HTML embeds a snapshot of the YAML; regenerate
  when the data changes.
- **No packaging.** No `pyproject.toml`/`setup.py`, no pinned dependency versions,
  no CI. PyYAML is assumed importable.
- **Sorting is title-only.** Alphabetical sort uses `title`; there is no per-field
  sort, which would need a convention for heterogeneous items.

## Likely future work

- Sort/group by an arbitrary field.
- Extract a shared, documented data-model spec ahead of the planned Android app.
- Optional packaging (entry points so `masterdetail` is on `PATH`) and a small
  test harness around the pure rendering helpers.
