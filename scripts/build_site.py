"""Turn the latest HTML export into a static site with full chrome.

Layered AFTER the build pipeline (never inside it): the export in
.build/book is copied to site/ and every page gets the shared chrome —
a fixed top bar carrying the burger menu (Table des matières link +
flat top-level section list), a home link and a live recipe search —
plus the search index and its client-side logic.

Everything stays local and file://-compatible: the search index ships
as a plain ``<script>`` (``window.__searchIndex__``), not a fetch, and
accent folding mirrors the build's ``fold_accent`` so "Entrées"
matches "entrees".

Usage: uv run python scripts/build_site.py [--export .build/book] [--out site]
"""

from __future__ import annotations

import argparse
import html
import json
import re
import shutil
import sys
from pathlib import Path

# Same folding as the build (scripts stay offline; docbuilder is installed
# in the uv environment that runs this script).
from docbuilder.ir.section_role import fold_accent

# ---------------------------------------------------------------------------
# Site chrome assets (written once per site build, linked from every page)
# ---------------------------------------------------------------------------

SITE_CSS = """\
/* site.css — static-site chrome layered over the pipeline's book.css.
   The bar is chrome: the printed book still comes from the PPTX, so
   print hides it entirely. */
.site-topbar {
  position: fixed;
  top: 0;
  left: 0;
  right: 0;
  z-index: 100;
  display: flex;
  align-items: center;
  gap: 0.4rem;
  height: 2.6rem;
  padding: 0 0.6rem;
  background: #fff;
  border-bottom: 1px solid #ddd;
  box-shadow: 0 1px 4px rgba(0, 0, 0, 0.12);
  font-family: Arial, sans-serif;
}

/* Clear the fixed bar on paper pages; the cover home page overrides
   body margin to 0 in its own inline styles (loaded after this link),
   so the bar overlays the cover there. */
body {
  margin: 4rem auto 2rem;
}

.site-home {
  color: #333;
  text-decoration: none;
  font-size: 1.2rem;
  padding: 0 0.3rem;
}

.site-home:hover {
  color: #000;
}

/* Burger menu */
.site-menu-wrap {
  position: relative;
  height: 100%;
  display: flex;
  align-items: center;
}

.site-burger {
  font-size: 1.3rem;
  line-height: 1;
  background: none;
  border: 0;
  cursor: pointer;
  padding: 0.3rem 0.5rem;
  color: #333;
}

.site-burger:hover {
  color: #000;
}

.site-menu {
  display: none;
  position: absolute;
  top: 100%;
  left: 0;
  min-width: 16rem;
  max-height: calc(100vh - 3.4rem);
  overflow: auto;
  background: #fff;
  border: 1px solid #ddd;
  box-shadow: 0 4px 12px rgba(0, 0, 0, 0.15);
  z-index: 101;
}

.site-menu-wrap.open .site-menu {
  display: block;
}

.site-menu a {
  display: block;
  padding: 0.45rem 0.8rem;
  color: #0645ad;
  text-decoration: none;
  white-space: nowrap;
}

.site-menu a:hover {
  background: #f5f5f5;
}

.site-menu .site-menu-toc {
  font-weight: bold;
  border-bottom: 1px solid #eee;
}

/* Live search */
.site-search {
  margin-left: auto;
  position: relative;
}

.site-search input {
  width: 15rem;
  max-width: 40vw;
  padding: 0.3rem 0.6rem;
  border: 1px solid #ccc;
  border-radius: 4px;
  font-family: inherit;
  font-size: 0.9rem;
}

.site-search-results {
  display: none;
  position: absolute;
  top: 100%;
  right: 0;
  width: 20rem;
  max-width: 80vw;
  max-height: 60vh;
  overflow: auto;
  background: #fff;
  border: 1px solid #ddd;
  box-shadow: 0 4px 12px rgba(0, 0, 0, 0.15);
  z-index: 101;
}

.site-search-results.open {
  display: block;
}

.site-search-results a {
  display: block;
  padding: 0.4rem 0.7rem;
  color: #0645ad;
  text-decoration: none;
  cursor: pointer;
}

.site-search-results a:hover,
.site-search-results a.selected {
  background: #eef3fb;
}

.site-search-results .site-search-section {
  display: block;
  color: #888;
  font-size: 0.72rem;
  text-transform: uppercase;
  letter-spacing: 0.03em;
}

.site-search-empty {
  padding: 0.5rem 0.7rem;
  color: #777;
  font-size: 0.9rem;
}

@media print {
  .site-topbar,
  .site-search-results {
    display: none !important;
  }

  body {
    margin: 0;
  }
}
"""

BOOK_JS = """\
/* book.js — static-site chrome behavior: burger menu + live search.
   Fully client-side and file://-safe: the index arrives via
   window.__searchIndex__ (search_index.js), never a fetch. Hrefs in
   the index are site-root-relative and are resolved against the
   page's data-base attribute. */
(function () {
  "use strict";

  var base = document.body.getAttribute("data-base") || "";

  /* ---- Burger menu -------------------------------------------------- */
  var wrap = document.querySelector(".site-menu-wrap");
  if (wrap) {
    var burger = wrap.querySelector(".site-burger");
    burger.addEventListener("click", function (e) {
      e.stopPropagation();
      wrap.classList.toggle("open");
    });
    document.addEventListener("click", function (e) {
      if (!wrap.contains(e.target)) wrap.classList.remove("open");
    });
  }

  /* ---- Live search --------------------------------------------------- */
  /* Mirrors the build's fold_accent: NFKD, strip combining, casefold. */
  function fold(s) {
    return s
      .normalize("NFKD")
      .replace(/[\\u0300-\\u036f]/g, "")
      .toLowerCase();
  }

  var input = document.getElementById("site-search");
  var box = document.getElementById("site-search-results");
  if (!input || !box || !Array.isArray(window.__searchIndex__)) return;

  var entries = window.__searchIndex__;
  var sel = -1; // keyboard-selected row in the current result list
  var current = [];

  function close() {
    box.classList.remove("open");
    box.innerHTML = "";
    sel = -1;
    current = [];
  }

  function go(entry) {
    window.location.href = encodeURI(base + entry.h);
  }

  function render(results) {
    current = results;
    if (!results.length) {
      box.innerHTML =
        '<div class="site-search-empty">Aucune recette trouvée</div>';
    } else {
      box.innerHTML = results
        .map(function (e, i) {
          return (
            '<a data-i="' + i + '">' + e._t +
            '<span class="site-search-section">' + e.s + "</span></a>"
          );
        })
        .join("");
      sel = -1;
    }
    box.classList.add("open");
  }

  input.addEventListener("input", function () {
    var q = fold(input.value.trim());
    if (!q) {
      close();
      return;
    }
    var results = entries
      .filter(function (e) {
        return e.f.indexOf(q) !== -1;
      })
      .slice(0, 10)
      .map(function (e) {
        /* Pre-escape titles for innerHTML insertion. */
        var div = document.createElement("div");
        div.textContent = e.t;
        e._t = div.innerHTML;
        return e;
      });
    render(results);
  });

  box.addEventListener("mousedown", function (e) {
    /* mousedown beats any blur/outside-click handler; navigate now. */
    var a = e.target.closest("a");
    if (a) {
      e.preventDefault();
      go(current[Number(a.getAttribute("data-i"))]);
    }
  });

  input.addEventListener("keydown", function (e) {
    if (!box.classList.contains("open")) return;
    if (e.key === "ArrowDown" || e.key === "ArrowUp") {
      e.preventDefault();
      if (!current.length) return;
      sel =
        e.key === "ArrowDown"
          ? (sel + 1) % current.length
          : (sel - 1 + current.length) % current.length;
      var rows = box.querySelectorAll("a");
      rows.forEach(function (r, i) {
        r.classList.toggle("selected", i === sel);
      });
    } else if (e.key === "Enter") {
      e.preventDefault();
      if (sel >= 0 && current[sel]) go(current[sel]);
      else if (current.length === 1) go(current[0]);
    } else if (e.key === "Escape") {
      close();
    }
  });

  /* Outside click closes the dropdown (mousedown on results wins first). */
  document.addEventListener("click", function (e) {
    if (!box.contains(e.target) && e.target !== input) close();
  });
})();
"""


def topbar_html(base: str, toc_href: str, sections: list[tuple[str, str]]) -> str:
    """The fixed top bar: burger menu, home link, search box."""
    menu_links = "\n".join(
        f'      <a href="{base}pages/{slug}/index.html">{html.escape(name)}</a>'
        for name, slug in sections
    )
    return f"""\
<header class="site-topbar">
  <div class="site-menu-wrap">
    <button class="site-burger" aria-label="Menu" title="Menu">☰</button>
    <nav class="site-menu">
      <a class="site-menu-toc" href="{base}{toc_href}">Table des matières</a>
{menu_links}
    </nav>
  </div>
  <a class="site-home" href="{base}index.html" aria-label="Accueil" title="Accueil">⌂</a>
  <div class="site-search">
    <input id="site-search" type="search" placeholder="Rechercher une recette…" autocomplete="off">
    <div class="site-search-results" id="site-search-results"></div>
  </div>
</header>
"""


# ---------------------------------------------------------------------------
# TOC parsing
# ---------------------------------------------------------------------------

_TOC_LINK = re.compile(r'<a href="(pages/[^"]+\.html)"[^>]*>([^<]+)</a>')


def parse_toc(toc_path: Path) -> tuple[list[tuple[str, str]], list[dict[str, str]]]:
    """Parse the generated TOC list into sections and recipes.

    Sections are the ``pages/<slug>/index.html`` links, in order; recipes
    are every other link, attributed to the section that precedes them.
    Titles are entity-unescaped; folded search keys reuse the build's
    ``fold_accent``.
    """
    text = toc_path.read_text(encoding="utf-8")
    sections: list[tuple[str, str]] = []
    recipes: list[dict[str, str]] = []
    section_name = ""
    for match in _TOC_LINK.finditer(text):
        href, label = match.group(1), html.unescape(match.group(2))
        slug = href.split("/")[1]
        if href.endswith("/index.html"):
            sections.append((label, slug))
            section_name = label
            continue
        recipes.append(
            {
                "t": label,
                "s": section_name,
                "h": href,
                "f": fold_accent(label),
            }
        )
    return sections, recipes


# ---------------------------------------------------------------------------
# Page injection
# ---------------------------------------------------------------------------

_BOOK_CSS_LINK = re.compile(r'<link rel="stylesheet" href="[^"]*book\.css">')


def inject_page(
    page: Path, root: Path, toc_href: str, sections: list[tuple[str, str]]
) -> None:
    """Add the site chrome to one exported page, in place."""
    text = page.read_text(encoding="utf-8")
    if "site.css" in text:  # already processed — never double-inject
        return

    # Path prefix from this page back to the site root ("", "../", ...).
    rel = Path(__import__("os").path.relpath(root, start=page.parent))
    base = "" if rel == Path(".") else rel.as_posix() + "/"

    # Site stylesheet right after book.css so the page's own inline
    # <style> blocks still win the cascade (the cover home page relies on
    # that to keep body margin 0 under the overlaying bar).
    if _BOOK_CSS_LINK.search(text):
        text = _BOOK_CSS_LINK.sub(
            lambda m: m.group(0) + f'\n  <link rel="stylesheet" href="{base}site.css">',
            text,
            count=1,
        )
    else:
        text = text.replace(
            "</head>", f'  <link rel="stylesheet" href="{base}site.css">\n</head>', 1
        )

    # data-base: JS resolves the site-root-relative search hrefs at any depth.
    text, n = re.subn(r"<body(?=[\s>])", f'<body data-base="{base}"', text, count=1)
    if n != 1:
        raise SystemExit(f"no <body> tag in {page}")

    body_open = re.search(r"<body[^>]*>", text)
    text = (
        text[: body_open.end()]
        + "\n"
        + topbar_html(base, toc_href, sections)
        + text[body_open.end() :]
    )

    scripts = (
        f'<script src="{base}search_index.js"></script>\n'
        f'<script src="{base}book.js"></script>\n'
    )
    text = text.replace("</body>", scripts + "</body>", 1)

    page.write_text(text, encoding="utf-8")


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------


def build_site(export: Path, out: Path) -> None:
    if not (export / "toc.html").exists() and not (export / "index.html").exists():
        raise SystemExit(f"no HTML export found at {export} — run `make build` first")
    if out.resolve() == export.resolve() or out.resolve() == Path.cwd():
        raise SystemExit(f"refusing to build the site into {out}")

    if out.exists():
        shutil.rmtree(out)
    shutil.copytree(export, out)

    # The TOC list relocates to toc.html when the cover home is configured;
    # fall back to index.html for exports built without a cover.
    toc_href = "toc.html" if (out / "toc.html").exists() else "index.html"
    toc_source = out / toc_href

    sections, recipes = parse_toc(toc_source)

    (out / "search_index.js").write_text(
        "window.__searchIndex__ = "
        + json.dumps(recipes, ensure_ascii=False)
        + ";\n",
        encoding="utf-8",
    )
    (out / "site.css").write_text(SITE_CSS, encoding="utf-8")
    (out / "book.js").write_text(BOOK_JS, encoding="utf-8")

    count = 0
    for page in sorted(out.rglob("*.html")):
        inject_page(page, out, toc_href, sections)
        count += 1

    print(f"site ready: {out} — {count} pages, {len(recipes)} searchable recipes, "
          f"{len(sections)} sections")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--export", type=Path, default=Path(".build/book"))
    parser.add_argument("--out", type=Path, default=Path("site"))
    args = parser.parse_args()
    build_site(args.export, args.out)


if __name__ == "__main__":
    main()
