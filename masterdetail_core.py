#!/usr/bin/env python3
"""masterdetail_core.py - Shared data model and render-tree logic.

This module is the single Python source of truth for the master-detail data
model and the renderer-neutral *render tree*, as defined in SPEC.md. Both the
terminal UI (masterdetail.py) and the GTK desktop app (masterdetail_gtk.py)
import from here so they stay in agreement.

The render tree is an ordered list of typed Node objects (SPEC §5). A renderer
maps node types to its own surface (curses lines, GTK widgets, DOM, ...).
"""

import datetime

try:
    import yaml
except ImportError as exc:  # pragma: no cover
    raise SystemExit(
        "This program requires PyYAML. Install it with: pip install pyyaml"
    ) from exc


# --------------------------------------------------------------------------
# Node types (SPEC §5.1)
# --------------------------------------------------------------------------

# A Node is a dict with a "type" and type-specific keys. We use plain dicts so
# the tree is trivially serializable to the canonical JSON form (SPEC §5.2) for
# conformance fixtures, with no custom encoder needed.
#
#   {"type": "title",   "text": str}
#   {"type": "field",   "label": str, "text": str}
#   {"type": "section", "label": str, "children": [Node, ...]}
#   {"type": "record",  "children": [Node, ...]}
#   {"type": "list",    "items": [str, ...]}
#   {"type": "value",   "text": str}

def _title_node(text):
    return {"type": "title", "text": text}

def _field_node(label, text):
    return {"type": "field", "label": label, "text": text}

def _section_node(label, children):
    return {"type": "section", "label": label, "children": children}

def _record_node(children):
    return {"type": "record", "children": children}

def _list_node(items):
    return {"type": "list", "items": items}

def _value_node(text):
    return {"type": "value", "text": text}


# --------------------------------------------------------------------------
# Loading (SPEC §3)
# --------------------------------------------------------------------------

def load_items(path):
    """Load and validate a master-detail YAML document.

    Returns a list of items. Raises ValueError if the top-level structure is
    not a sequence (SPEC §3.1). An empty/null document yields an empty list.
    """
    with open(path, "r", encoding="utf-8") as f:
        data = yaml.safe_load(f)
    if data is None:
        return []
    if not isinstance(data, list):
        raise ValueError("Top-level YAML must be a list of items.")
    return data


# --------------------------------------------------------------------------
# Formatting (SPEC §7)
# --------------------------------------------------------------------------

def humanize_key(key):
    """Humanize a key for display (SPEC §7.2).

    Replace underscores with spaces, then uppercase only the first *alphabetic*
    character of each whitespace-separated token, leaving the rest unchanged.
    A digit does not start a new word, so 'item2name' -> 'Item2name' (unlike
    str.title(), which would give 'Item2Name').
    """
    text = str(key).replace("_", " ")
    out = []
    for token in text.split(" "):
        capped = token
        for i, ch in enumerate(token):
            if ch.isalpha():
                capped = token[:i] + ch.upper() + token[i + 1:]
                break
        out.append(capped)
    return " ".join(out)


def stringify_scalar(value):
    """Render a scalar to its display string (SPEC §7.1).

    - None -> "" (never "None"/"null")
    - bool -> "true"/"false"
    - datetime -> ISO 8601 with a space separator; date/time -> plain ISO
    - everything else -> str(value)
    """
    if value is None:
        return ""
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, datetime.datetime):
        return value.isoformat(sep=" ")
    if isinstance(value, (datetime.date, datetime.time)):
        return value.isoformat()
    return str(value)


def is_scalar(value):
    """A value is scalar if it is neither a mapping nor a sequence (SPEC §2)."""
    return not isinstance(value, (dict, list))


# --------------------------------------------------------------------------
# Title convention (SPEC §4)
# --------------------------------------------------------------------------

def title_of(item):
    """Return the display title of an item (SPEC §4)."""
    if isinstance(item, dict) and "title" in item:
        return stringify_scalar(item["title"])
    return "(untitled)"


# --------------------------------------------------------------------------
# Transformation: value/item -> render tree (SPEC §6)
# --------------------------------------------------------------------------

def _render_value(value):
    """Render an arbitrary value to a list of nodes (SPEC §6.3)."""
    if isinstance(value, dict):
        nodes = []
        for k, v in value.items():
            label = humanize_key(k)
            if is_scalar(v):
                nodes.append(_field_node(label, stringify_scalar(v)))
            else:
                nodes.append(_section_node(label, _render_value(v)))
        return nodes

    if isinstance(value, list):
        if all(is_scalar(v) for v in value):
            return [_list_node([stringify_scalar(v) for v in value])]
        nodes = []
        for element in value:
            if is_scalar(element):
                children = [_value_node(stringify_scalar(element))]
            else:
                children = _render_value(element)
            nodes.append(_record_node(children))
        return nodes

    # Bare scalar.
    return [_value_node(stringify_scalar(value))]


def build_render_tree(item):
    """Transform an item into its render tree (SPEC §6.1 / §6.2).

    Always begins with a 'title' node (using '(untitled)' when absent), per
    SPEC §6.2 — including for non-mapping items.
    """
    nodes = [_title_node(title_of(item))]

    if isinstance(item, dict):
        for key, value in item.items():
            if key == "title":
                continue
            label = humanize_key(key)
            if is_scalar(value):
                nodes.append(_field_node(label, stringify_scalar(value)))
            else:
                nodes.append(_section_node(label, _render_value(value)))
    else:
        nodes.extend(_render_value(item))

    return nodes
