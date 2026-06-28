# SPEC.md — Master-Detail Data Model & Rendering Specification

Version: 1.0 (draft)

This is the **authoritative** definition of the master-detail data format and how
it must be rendered. Every renderer (the `curses` TUI, the generated HTML page, a
future Android app, or any other) MUST conform to this document. Where an existing
implementation disagrees with this spec, the implementation is considered wrong and
should be corrected; known disagreements are listed in
[§9 Known implementation deviations](#9-known-implementation-deviations).

The key words MUST, MUST NOT, SHOULD, SHOULD NOT, and MAY are used in the sense of
RFC 2119.

---

## 1. Scope

This spec covers two things:

1. **The data model** — the structure of the input YAML (§3).
2. **The render model** — the renderer-neutral logical structure that input is
   transformed into, and the rules for that transformation (§5–§7).

It does **not** specify visual styling (colors, fonts, spacing), input/navigation,
sorting, or filtering. Those are renderer concerns. The render model is the
contract; how a renderer paints it is up to the renderer.

---

## 2. Terminology

- **Document** — the entire parsed YAML input.
- **Item** — one entry in the document's top-level list; corresponds to one entry
  in the master list and one detail view.
- **Field** — a key/value pair within an item or a nested mapping.
- **Master** — the list of items (shown by title).
- **Detail** — the full rendered view of one selected item.
- **Render tree** — the renderer-neutral tree an item is transformed into (§5).
- **Scalar** — a YAML value that is not a mapping and not a sequence: string,
  number, boolean, null, date, time, or datetime.

---

## 3. Data model

### 3.1 Document

- The document MUST be a YAML mapping-free top-level **sequence** (list) of items.
- A document that parses to `null` (empty file) or an empty list MUST be treated as
  **zero items** (a valid, empty dataset).
- A document whose top level is not a sequence MUST be rejected as an error.
  Renderers MUST NOT attempt to coerce a single mapping into a one-item list.

### 3.2 Item

- An item SHOULD be a YAML **mapping** (dict). This is the normal, fully-supported
  case.
- An item MAY be a non-mapping (scalar or sequence). Renderers MUST handle this
  without crashing: such an item has no title (see §4) and its detail view is the
  rendering of the bare value per §6.

### 3.3 Field values

A field value MAY be any YAML value: scalar, sequence, or mapping, nested to any
depth. Renderers MUST render arbitrary nesting (§6) and MUST NOT assume a fixed or
shallow schema. There are no required fields other than the title convention (§4).

### 3.4 Source order

The order of items in the document is the **source order** (a.k.a. "file order").
Renderers MUST preserve it as a stable, recoverable ordering even when offering
alternative orderings (e.g. alphabetical). Sorting MUST NOT mutate or lose the
source order. Within a mapping, field order MUST follow YAML insertion order.

---

## 4. The `title` convention

The key `title` is the single reserved key.

- An item's **title** is the string value of its `title` field.
- If an item is a mapping with no `title` key, or is not a mapping, its title MUST
  be the literal string `(untitled)`.
- A non-string `title` value MUST be coerced to its string form for display.
- In the master list, each item MUST be shown by its title.
- In the detail view, the title MUST be shown once as the item's heading, and the
  `title` field MUST NOT be repeated among the item's other fields.

No other key has special meaning. (Future reserved keys, if any, MUST be added to
this section and to all renderers together.)

---

## 5. The render model (renderer-neutral tree)

To keep renderers in agreement, an item is first transformed into a **render tree**:
an ordered tree of typed nodes, independent of any display technology. Conformance
is defined against this tree (§8). Each renderer then maps node types to its own
surface (curses lines, DOM elements, Android views).

### 5.1 Node types

| Type      | Meaning                                              | Carries            |
|-----------|------------------------------------------------------|--------------------|
| `title`   | The item heading                                     | `text`             |
| `field`   | A scalar key/value pair                              | `label`, `text`    |
| `section` | A key whose value is a mapping or sequence           | `label`, `children`|
| `record`  | One element of a sequence-of-non-scalars            | `children`         |
| `list`    | A sequence of scalars                                | `items[]` (text)   |
| `value`   | A bare scalar rendered on its own (no key)           | `text`             |

`label` is the humanized key (§7.2). `text` is the stringified scalar (§7.1).
`children` is an ordered list of nodes. Nodes carry no styling; the type is the
only signal a renderer uses to choose presentation.

### 5.2 Canonical JSON encoding (for fixtures/tests)

For language-neutral conformance fixtures, a render tree is encoded as JSON:

```json
{ "type": "field", "label": "Username", "text": "johnsmith" }
{ "type": "section", "label": "Case Notes", "children": [ ... ] }
{ "type": "list", "items": ["alicebob@example.com", "a_bob@work.example.com"] }
```

A renderer conforms if, for a given input item, the tree it builds is **equal** to
the canonical tree (deep equality over type/label/text/items/children, in order).
This is the recommended unit of testing because it is independent of curses/DOM.

---

## 6. Transformation rules (item → render tree)

Given an item, produce an ordered list of top-level nodes as follows.

### 6.1 Item that is a mapping

1. Emit one `title` node whose `text` is the item's title (§4).
2. For each remaining field in YAML order, excluding `title`:
   - If the value is a **scalar**, emit a `field` node with the humanized key as
     `label` and the stringified value as `text`.
   - If the value is a **mapping or sequence**, emit a `section` node with the
     humanized key as `label` and `children` = the rendering of that value (§6.3).

### 6.2 Item that is not a mapping

Emit a `title` node with text `(untitled)`, followed by the rendering of the bare
value per §6.3.

> Note: §6.2 differs from current code, which omits the title for non-mapping items.
> See §9.

### 6.3 Rendering a value (recursive)

To render a value into a list of nodes:

- **Scalar** → a single `value` node with the stringified scalar as `text`.
- **Sequence, all elements scalar** → a single `list` node whose `items` are the
  stringified elements, in order.
- **Sequence with any non-scalar element** → one `record` node per element, in
  order; each `record`'s `children` are the rendering of that element. (A scalar
  element inside such a mixed sequence renders as a `value` node child of its
  `record`.)
- **Mapping** → for each field in YAML order, apply §6.1 step 2's rule (scalar →
  `field`, mapping/sequence → `section`).

Recursion depth is unbounded; renderers MUST handle arbitrary nesting.

---

## 7. Value and key formatting

### 7.1 Scalar stringification

- Strings render as-is, including embedded newlines (renderers MAY wrap or preserve
  line breaks as suits their surface, but MUST NOT discard content).
- `null` MUST render as an empty string (`""`), never the literal `null` or `None`.
- Booleans render as `true` / `false` (lowercase).
- Numbers render in their natural decimal form.
- **Dates, times, and datetimes** MUST render in ISO 8601 form. A datetime uses a
  space separator between date and time (`2026-01-03 12:34:56`); dates and times use
  their plain ISO forms (`2026-01-03`, `12:34:56`). This rule exists because YAML
  parsers produce native temporal objects whose default language-specific string
  form would otherwise leak (e.g. a Python `datetime.__str__`). Producers that
  serialize the data (e.g. the HTML generator's JSON embedding) MUST perform this
  conversion at serialization time.

### 7.2 Key humanization

A key is humanized for display by:

1. Replacing every underscore (`_`) with a space.
2. Capitalizing the **first letter of each word**, where a word boundary is
   whitespace. The first alphabetic character of each whitespace-separated token is
   uppercased; the remaining characters of that token are left **unchanged**.

Examples (canonical):

| Key                | Humanized           |
|--------------------|---------------------|
| `username`         | `Username`          |
| `email_addresses`  | `Email Addresses`   |
| `case_notes`       | `Case Notes`        |
| `casenote_timestamp` | `Casenote Timestamp` |
| `item2name`        | `Item2name`         |

> The `item2name` case is deliberately specified: only whitespace begins a new word,
> so a digit does **not** introduce a capital. Python's `str.title()` does the wrong
> thing here (`Item2Name`); see §9. Treat this row as the conformance oracle.

Humanization affects display only. It MUST NOT alter the underlying data, lookups,
sorting keys, or filtering.

---

## 8. Conformance

An implementation conforms to this spec if:

1. It accepts every valid document (§3) and rejects invalid top-level structures.
2. For every item, the render tree it constructs is deep-equal to the canonical
   render tree defined by §5–§7.
3. Its scalar stringification and key humanization match §7 exactly, including the
   null, datetime, and `item2name` edge cases.

Conformance is defined at the **render-tree** level, not the pixel/character level,
so a TUI and an HTML page can both conform while looking completely different.

### 8.1 Recommended test setup

- Maintain a `fixtures/` directory of `input.yml` + `expected.json` pairs, where
  `expected.json` is the canonical render tree (§5.2) for each item.
- Each renderer exposes (at least for testing) its item→tree transform and asserts
  equality against the fixtures, independent of its display layer. The TUI's pure
  helpers and the JS render functions are already close to this shape.
- Cover at minimum: a mapping item with scalar fields; missing `title`; `null`
  value; multi-line string; list of scalars; list of mappings; mixed-type list;
  deeply nested mapping; datetime field; the `item2name` humanization case; empty
  document; non-list document (expect rejection).

---

## 9. Known implementation deviations

These are places where the current code does not yet match this spec. They are
recorded so maintainers can reconcile them; until then, treat **this spec** as
correct.

1. **Key humanization of digit boundaries.** The TUI (`humanize_key`) uses Python's
   `str.title()`, which capitalizes after digits (`item2name` → `Item2Name`),
   violating §7.2. The HTML/JS (`humanize`) uses a `\b\w` regex which also treats
   the digit boundary differently from the canonical rule in some locales. Both
   SHOULD be changed to: split on whitespace, uppercase only the first alphabetic
   character of each token. (For keys containing only letters and underscores — the
   common case — all three agree today; the divergence only surfaces with digits or
   other non-letter characters.)

2. **Title for non-mapping items.** §6.2 requires an `(untitled)` title node before a
   non-mapping item's value. The current TUI `build_detail_lines` renders the bare
   value with no title node in that case. This is an edge case (items are normally
   mappings) but should be aligned.

3. **Single source of truth.** The transform rules are currently reimplemented in
   Python and JavaScript. This spec is the intended single source; the long-term
   goal is for each renderer to be checkable against shared fixtures (§8.1) rather
   than against each other.

---

## 10. Versioning

This document is versioned (see top). Backward-incompatible changes to the data
model or transform rules MUST bump the major version and be reflected in all
renderers and fixtures together. Adding a reserved key, a node type, or a formatting
rule is a change to this document first, code second.
