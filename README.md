# qdvc-masterdetail-tui

Define a **master–detail** dataset in a YAML file, then view it as a terminal UI or as a single self-contained webpage. The data is a flat list of items; each item shows in a left-hand list (the *master*) by its `title`, and selecting one displays all of its fields in the main pane (the *detail*).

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

## Usage

Requires Python 3 and PyYAML (`pip install pyyaml`).

**Terminal UI** (read-only, keyboard-driven):

```
python3 masterdetail.py example.yml
```

Tab or ←/→ switches focus between the two panes; ↑/↓ (or j/k) moves the selection or scrolls; `q` quits.

**Self-contained webpage** (one `.html` file, no server or internet needed):

```
python3 masterdetail_html.py example.yml -o example.html
```

Open the resulting file in any browser. It includes a sort toggle (file order vs. alphabetical), a filter box, a status bar, and a mobile-friendly single-pane layout.

## Project files

| File | Purpose |
|------|---------|
| `masterdetail.py` | Terminal UI viewer (curses) |
| `masterdetail_html.py` | Generates the standalone HTML page |
| `example.yml` | Sample dataset |
| `example.html` | Sample generated output |
| `MAINTENANCE.md` | Technical notes for maintainers |

## Status

Read-only viewers. A native Android app is a possible future direction.
