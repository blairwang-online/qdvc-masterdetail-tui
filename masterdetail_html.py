#!/usr/bin/env python3
"""masterdetail_html.py - Generate a self-contained master-detail webpage from YAML.

Usage:
    masterdetail_html.py example.yml [-o output.html]

Produces a single .html file (inline CSS + JS, data embedded as JSON) that
renders a master list on the left and an item's details on the right. No
network access or external assets required to view it.
"""

import argparse
import html
import json
import sys

try:
    import yaml
except ImportError:
    sys.stderr.write("This program requires PyYAML. Install it with: pip install pyyaml\n")
    sys.exit(1)


def load_items(path):
    with open(path, "r", encoding="utf-8") as f:
        data = yaml.safe_load(f)
    if data is None:
        return []
    if not isinstance(data, list):
        raise ValueError("Top-level YAML must be a list of items.")
    return data


def to_jsonable(value):
    """Convert YAML-parsed values (incl. dates/datetimes) into JSON-safe data."""
    import datetime
    if isinstance(value, dict):
        return {str(k): to_jsonable(v) for k, v in value.items()}
    if isinstance(value, list):
        return [to_jsonable(v) for v in value]
    if isinstance(value, (datetime.datetime, datetime.date, datetime.time)):
        return value.isoformat(sep=" ") if isinstance(value, datetime.datetime) else value.isoformat()
    if isinstance(value, (str, int, float, bool)) or value is None:
        return value
    return str(value)


PAGE_TEMPLATE = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{title}</title>
<style>
:root {{
  --bg: #f6f7f9;
  --panel: #ffffff;
  --border: #d9dde3;
  --text: #1f2328;
  --muted: #6a737d;
  --accent: #2563eb;
  --accent-soft: #e8f0fe;
  --label: #b25000;
  --section: #0a7d4a;
}}
* {{ box-sizing: border-box; }}
html, body {{ height: 100%; margin: 0; }}
body {{
  font: 15px/1.5 -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Helvetica, Arial, sans-serif;
  color: var(--text);
  background: var(--bg);
}}
.page {{ display: flex; flex-direction: column; height: 100vh; overflow: hidden; }}
.app {{ display: flex; flex: 1; overflow: hidden; }}

/* Toolbar */
.toolbar {{
  display: flex;
  align-items: center;
  gap: 12px;
  padding: 8px 16px;
  background: var(--panel);
  border-bottom: 1px solid var(--border);
  flex: 0 0 auto;
}}
.toolbar .group {{ display: flex; align-items: center; gap: 6px; }}
.toolbar label {{ color: var(--muted); font-size: 13px; }}
.toolbar select {{
  font: inherit;
  padding: 4px 8px;
  border: 1px solid var(--border);
  border-radius: 6px;
  background: var(--bg);
  color: var(--text);
}}

/* Status bar */
.statusbar {{
  display: flex;
  justify-content: space-between;
  gap: 12px;
  padding: 6px 16px;
  background: var(--panel);
  border-top: 1px solid var(--border);
  color: var(--muted);
  font-size: 13px;
  flex: 0 0 auto;
}}
.statusbar .current {{ overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }}

/* Master */
.master {{
  width: 300px;
  min-width: 200px;
  max-width: 45%;
  border-right: 1px solid var(--border);
  background: var(--panel);
  display: flex;
  flex-direction: column;
}}
.master h1 {{
  font-size: 13px;
  text-transform: uppercase;
  letter-spacing: .06em;
  color: var(--muted);
  margin: 0;
  padding: 14px 16px;
  border-bottom: 1px solid var(--border);
}}
.search {{
  border: none;
  border-bottom: 1px solid var(--border);
  padding: 10px 16px;
  font: inherit;
  outline: none;
  width: 100%;
}}
.list {{ overflow-y: auto; flex: 1; }}
.item {{
  padding: 11px 16px;
  border-bottom: 1px solid var(--border);
  cursor: pointer;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}}
.item:hover {{ background: var(--bg); }}
.item.active {{ background: var(--accent-soft); box-shadow: inset 3px 0 0 var(--accent); }}

/* Detail */
.detail {{ flex: 1; overflow-y: auto; padding: 28px 36px; }}
.detail .title {{ font-size: 26px; font-weight: 700; margin: 0 0 20px; }}
.field {{ margin: 0 0 10px; }}
.field .k {{ color: var(--label); font-weight: 600; }}
.section > .k {{
  color: var(--section); font-weight: 700; display: block;
  margin: 20px 0 8px; font-size: 15px;
}}
.nested {{ margin-left: 18px; border-left: 2px solid var(--border); padding-left: 14px; }}
.record {{ margin-bottom: 14px; padding-bottom: 4px; }}
.record + .record {{ border-top: 1px dashed var(--border); padding-top: 12px; }}
ul.scalars {{ margin: 4px 0; padding-left: 20px; }}
ul.scalars li {{ margin: 2px 0; }}
.value {{ white-space: pre-wrap; word-break: break-word; }}
.empty {{ color: var(--muted); padding: 40px; text-align: center; }}

/* Mobile back button — hidden on desktop */
.backbtn {{ display: none; }}

@media (max-width: 640px) {{
  /* Single-pane: master and detail each take the full width; we slide
     between them. .show-detail (set on .page) reveals the detail pane. */
  .master {{ width: 100%; max-width: none; border-right: none; }}
  .detail {{ display: none; padding: 18px; }}
  .page.show-detail .master {{ display: none; }}
  .page.show-detail .detail {{ display: block; }}

  .backbtn {{
    display: inline-flex;
    align-items: center;
    gap: 4px;
    font: inherit;
    border: 1px solid var(--border);
    border-radius: 6px;
    background: var(--bg);
    color: var(--accent);
    padding: 4px 10px;
    cursor: pointer;
  }}
  /* On mobile the status "current" item is most useful; total can shrink. */
  .statusbar .total {{ flex: 0 0 auto; }}
}}
</style>
</head>
<body>
<div class="page" id="page">
  <div class="toolbar">
    <div class="group">
      <label for="sort">Sort</label>
      <select id="sort" aria-label="Sort order">
        <option value="default">File order</option>
        <option value="alpha">Alphabetical (A\u2013Z)</option>
      </select>
    </div>
  </div>
  <div class="app">
    <nav class="master">
      <h1>{master_label}</h1>
      <input class="search" type="search" placeholder="Filter\u2026" aria-label="Filter items">
      <div class="list" id="list"></div>
    </nav>
    <main class="detail" id="detail">
      <button class="backbtn" id="back" type="button">\u2190 List</button>
      <div id="detail-body"></div>
    </main>
  </div>
  <div class="statusbar">
    <span class="total" id="status-total"></span>
    <span class="current" id="status-current"></span>
  </div>
</div>

<script id="data" type="application/json">{data_json}</script>
<script>
(function () {{
  "use strict";
  var ITEMS = JSON.parse(document.getElementById("data").textContent);
  var pageEl = document.getElementById("page");
  var listEl = document.getElementById("list");
  var detailBodyEl = document.getElementById("detail-body");
  var detailEl = document.getElementById("detail");
  var searchEl = document.querySelector(".search");
  var sortEl = document.getElementById("sort");
  var backEl = document.getElementById("back");
  var statusTotalEl = document.getElementById("status-total");
  var statusCurrentEl = document.getElementById("status-current");
  var selected = 0;          // index into ITEMS (the original/source order)
  var order = [];            // array of ITEMS indices in current display order

  function isAlpha(ch) {{
    // Match Python str.isalpha() reasonably: any Unicode letter.
    return ch.toLowerCase() !== ch.toUpperCase() || /\\p{{L}}/u.test(ch);
  }}
  function humanize(key) {{
    // SPEC §7.2: replace underscores with spaces, then uppercase only the
    // first ALPHABETIC character of each whitespace-separated token, leaving
    // the rest unchanged. A leading digit does not block the capital, e.g.
    // "2start" -> "2Start"; "item2name" -> "Item2name".
    return String(key).replace(/_/g, " ").split(" ").map(function (tok) {{
      for (var i = 0; i < tok.length; i++) {{
        if (isAlpha(tok[i])) {{
          return tok.slice(0, i) + tok[i].toUpperCase() + tok.slice(i + 1);
        }}
      }}
      return tok;
    }}).join(" ");
  }}
  function isScalar(v) {{ return v === null || typeof v !== "object"; }}

  function renderValue(value) {{
    if (Array.isArray(value)) {{
      var allScalar = value.every(isScalar);
      if (allScalar) {{
        var ul = document.createElement("ul");
        ul.className = "scalars";
        value.forEach(function (v) {{
          var li = document.createElement("li");
          li.textContent = v === null ? "" : String(v);
          ul.appendChild(li);
        }});
        return ul;
      }}
      var wrap = document.createElement("div");
      value.forEach(function (v) {{
        var rec = document.createElement("div");
        rec.className = "record";
        rec.appendChild(renderValue(v));
        wrap.appendChild(rec);
      }});
      return wrap;
    }}
    if (value && typeof value === "object") {{
      var box = document.createElement("div");
      Object.keys(value).forEach(function (k) {{
        box.appendChild(renderField(k, value[k]));
      }});
      return box;
    }}
    var span = document.createElement("span");
    span.className = "value";
    span.textContent = value === null ? "" : String(value);
    return span;
  }}

  function renderField(key, value) {{
    var label = humanize(key);
    if (value && typeof value === "object") {{
      var sec = document.createElement("div");
      sec.className = "section";
      var k = document.createElement("span");
      k.className = "k";
      k.textContent = label;
      sec.appendChild(k);
      var nested = document.createElement("div");
      nested.className = "nested";
      nested.appendChild(renderValue(value));
      sec.appendChild(nested);
      return sec;
    }}
    var p = document.createElement("p");
    p.className = "field";
    var ks = document.createElement("span");
    ks.className = "k";
    ks.textContent = label + ": ";
    var vs = document.createElement("span");
    vs.className = "value";
    vs.textContent = value === null ? "" : String(value);
    p.appendChild(ks);
    p.appendChild(vs);
    return p;
  }}

  function titleOf(item) {{
    if (item && typeof item === "object" && !Array.isArray(item) && "title" in item) {{
      return String(item.title);
    }}
    return "(untitled)";
  }}

  function renderDetail(item) {{
    detailBodyEl.innerHTML = "";
    if (item == null) {{
      var e = document.createElement("div");
      e.className = "empty";
      e.textContent = "No item selected.";
      detailBodyEl.appendChild(e);
      return;
    }}
    var h = document.createElement("div");
    h.className = "title";
    h.textContent = titleOf(item);
    detailBodyEl.appendChild(h);

    if (item && typeof item === "object" && !Array.isArray(item)) {{
      Object.keys(item).forEach(function (k) {{
        if (k === "title") return;
        detailBodyEl.appendChild(renderField(k, item[k]));
      }});
    }} else {{
      detailBodyEl.appendChild(renderValue(item));
    }}
    detailEl.scrollTop = 0;
  }}

  function computeOrder() {{
    var idx = ITEMS.map(function (_, i) {{ return i; }});
    if (sortEl.value === "alpha") {{
      idx.sort(function (a, b) {{
        return titleOf(ITEMS[a]).toLowerCase()
          .localeCompare(titleOf(ITEMS[b]).toLowerCase());
      }});
    }}
    order = idx;
  }}

  function buildList(filter) {{
    listEl.innerHTML = "";
    var f = (filter || "").toLowerCase();
    order.forEach(function (idx) {{
      var item = ITEMS[idx];
      var t = titleOf(item);
      if (f && t.toLowerCase().indexOf(f) === -1) return;
      var div = document.createElement("div");
      div.className = "item" + (idx === selected ? " active" : "");
      div.textContent = t;
      div.setAttribute("data-idx", idx);
      div.addEventListener("click", function () {{ select(idx, true); }});
      listEl.appendChild(div);
    }});
  }}

  function updateStatus() {{
    var n = ITEMS.length;
    statusTotalEl.textContent = n + (n === 1 ? " item" : " items");
    if (n === 0) {{ statusCurrentEl.textContent = ""; return; }}
    var pos = order.indexOf(selected) + 1;  // 1-based position in display order
    statusCurrentEl.textContent = pos + " of " + n + "  \u00b7  " + titleOf(ITEMS[selected]);
  }}

  // navigate: true => on mobile, reveal the detail pane (used for taps/Enter)
  function select(idx, navigate) {{
    selected = idx;
    buildList(searchEl.value);
    renderDetail(ITEMS[idx]);
    updateStatus();
    if (navigate) pageEl.classList.add("show-detail");
  }}

  // Move selection by an offset within the current display order.
  function moveBy(delta) {{
    var cur = order.indexOf(selected);
    if (cur === -1) {{ if (order.length) select(order[0]); return; }}
    var next = cur + delta;
    if (next < 0 || next >= order.length) return;
    select(order[next]);
  }}

  sortEl.addEventListener("change", function () {{
    computeOrder();
    buildList(searchEl.value);
    updateStatus();
  }});

  backEl.addEventListener("click", function () {{
    pageEl.classList.remove("show-detail");
  }});

  searchEl.addEventListener("input", function () {{ buildList(searchEl.value); }});

  document.addEventListener("keydown", function (ev) {{
    if (document.activeElement === searchEl) return;
    if (ev.key === "ArrowDown" || ev.key === "j") {{
      moveBy(1); ev.preventDefault();
    }} else if (ev.key === "ArrowUp" || ev.key === "k") {{
      moveBy(-1); ev.preventDefault();
    }} else if (ev.key === "Enter") {{
      pageEl.classList.add("show-detail"); ev.preventDefault();
    }} else if (ev.key === "Escape") {{
      pageEl.classList.remove("show-detail");
    }}
  }});

  computeOrder();
  if (ITEMS.length === 0) {{
    detailBodyEl.innerHTML = '<div class="empty">No items.</div>';
    updateStatus();
  }} else {{
    buildList("");
    renderDetail(ITEMS[0]);
    updateStatus();
  }}
}})();
</script>
</body>
</html>
"""


def generate(items, page_title="Master-Detail", master_label="Items"):
    safe = [to_jsonable(it) for it in items]
    # </script> inside the JSON would break the embedding; escape it.
    data_json = json.dumps(safe, ensure_ascii=False).replace("</", "<\\/")
    return PAGE_TEMPLATE.format(
        title=html.escape(page_title),
        master_label=html.escape(master_label),
        data_json=data_json,
    )


def main():
    ap = argparse.ArgumentParser(description="Generate a self-contained master-detail webpage from YAML.")
    ap.add_argument("input", help="YAML file")
    ap.add_argument("-o", "--output", help="Output .html (default: <input>.html)")
    ap.add_argument("--title", default="Master-Detail", help="Page title")
    args = ap.parse_args()

    try:
        items = load_items(args.input)
    except FileNotFoundError:
        sys.stderr.write(f"File not found: {args.input}\n")
        sys.exit(1)
    except (yaml.YAMLError, ValueError) as e:
        sys.stderr.write(f"Failed to parse YAML: {e}\n")
        sys.exit(1)

    out = args.output
    if not out:
        out = args.input.rsplit(".", 1)[0] + ".html"

    html_text = generate(items, page_title=args.title)
    with open(out, "w", encoding="utf-8") as f:
        f.write(html_text)
    sys.stderr.write(f"Wrote {out} ({len(items)} item(s)).\n")


if __name__ == "__main__":
    main()
