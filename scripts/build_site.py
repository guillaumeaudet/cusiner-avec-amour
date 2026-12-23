"""Turn the latest HTML export into a static site with full chrome.

Layered AFTER the build pipeline (never inside it): the export in
.build/book is copied to site/ and every page gets the shared chrome —
a fixed top bar carrying the burger menu (drill-down layers: major
sections → subsections → recipes), a home link and a live recipe
search — plus the search index, the menu tree and their client-side
logic.

The home page is one long scroll: the cover fills the viewport, the
table of contents follows (anchors, not page links), and every recipe
folds in below as its own letter paper. Recipes the export split
across pages join into single pages first — a raw HTML join for now —
so the TOC, the search and the burger all lead to whole recipes,
standalone pages and scroll-home papers alike. The HTML ships whole
(it is ~1MB, a few hundred KB gzipped); the images stream instead:
loading="lazy" downloads a photo only as the reader approaches it, and
content-visibility keeps offscreen papers free of layout and paint.

Everything stays local and file://-compatible: the search index ships
as a plain ``<script>`` (``window.__searchIndex__``), not a fetch, and
accent folding mirrors the build's ``fold_accent`` so "Entrées"
matches "entrees".

Oversized print images (the 4x super-resolution upscales the book
needs for 300 DPI paper) are downsized to web derivatives in the site
copy — same filenames, so the pages are untouched. The 4x files also
re-encode at q82 even under the size cap (they land exactly at it,
carrying print-sized bytes for ~400px of real detail), and fully-opaque
PNGs become JPEGs; those rename, and a src rewrite follows across the
pages. The .pptx keeps the originals.

Usage: uv run python scripts/build_site.py [--export .build/book] [--out site]
"""

from __future__ import annotations

import argparse
import hashlib
import html
import json
import re
import shutil
import struct
import subprocess
import zlib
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

/* Menu items: links and drill-down buttons share one look. */
.site-menu .site-menu-item {
  display: block;
  width: 100%;
  padding: 0.45rem 0.8rem;
  color: #0645ad;
  text-decoration: none;
  white-space: nowrap;
  background: none;
  border: 0;
  font: inherit;
  text-align: left;
  cursor: pointer;
}

.site-menu .site-menu-item:hover {
  background: #f5f5f5;
}

.site-menu .site-menu-toc {
  font-weight: bold;
  border-bottom: 1px solid #eee;
}

/* Drill-down layers (book.js renders them into .site-menu-body). */
.site-menu ul.site-menu-list {
  list-style: none;
  margin: 0;
  padding: 0;
}

.site-menu .site-menu-back {
  color: #555;
  border-bottom: 1px solid #eee;
}

.site-menu .site-menu-title {
  padding: 0.5rem 0.8rem;
  font-weight: bold;
  color: #222;
  border-bottom: 1px solid #eee;
  white-space: nowrap;
}

/* Drill-down chevron: overlays the item's right padding on one line
   (the item is a full-width block button, so a floated span after it
   would wrap onto a second line). */
.site-menu ul.site-menu-list li {
  position: relative;
}

.site-menu .site-menu-has-more {
  padding-right: 2.2rem;
}

.site-menu .site-menu-more {
  position: absolute;
  top: 50%;
  right: 0.8rem;
  transform: translateY(-50%);
  color: #999;
  pointer-events: none;
}

/* Live search: grouped after the burger/home, not flung to the bar's
   far right. The chips (what the query matches) sit in the same row. */
.site-search {
  position: relative;
  display: flex;
  align-items: center;
  gap: 0.35rem;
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

/* The mode switch, right of the input: label + iOS-style toggle.
   Knob left on a gray track = recipe titles; knob right on the iOS
   green track = ingredient lines. Track and knob are sized in em so
   the mobile font bump scales the whole switch. Adding a searchable
   field later is a MODES entry in book.js plus this switch. */
.site-search-mode {
  flex: none;
  display: inline-flex;
  align-items: center;
  gap: 0.35rem;
  border: none;
  background: none;
  padding: 0;
  color: #0645ad;
  font-family: inherit;
  font-size: 0.68rem;
  line-height: 1.5;
  cursor: pointer;
}

/* Both mode labels stack in ONE grid cell: the cell keeps the wider
   label's width whichever is visible, so the toggle never shifts the
   input or the switch — the inactive label is merely invisible, still
   holding its space. */
.site-search-mode-label {
  flex: none;
  display: inline-grid;
}

.site-search-mode-label > span {
  grid-area: 1 / 1;
  white-space: nowrap;
  text-align: right; /* text hugs the switch, gap sits by the input */
}

.site-search-mode-label > span.off {
  visibility: hidden;
}

.site-search-track {
  flex: none;
  position: relative;
  width: 2.6em;
  height: 1.4em;
  border-radius: 999px;
  background: #d8d8d8;
  transition: background 0.15s ease;
}

.site-search-knob {
  position: absolute;
  top: 0.2em;
  left: 0.2em;
  width: 1em;
  height: 1em;
  border-radius: 50%;
  background: #fff;
  box-shadow: 0 1px 2px rgba(0, 0, 0, 0.3);
  transition: left 0.15s ease;
}

.site-search-mode.on .site-search-track {
  background: #34c759;
}

.site-search-mode.on .site-search-knob {
  left: calc(100% - 1.2em);
}

/* Copy icon on every ingredient block's title (book.js injects it INSIDE
   the title paragraph, right after the text — in the text flow, so it
   rides the title's own line; no absolute positioning to drift out of
   alignment with the varying title sizes). Icon-only, with a native
   tooltip; recipes carry 1-3 blocks (gâteau, glaçage…) and each icon
   copies only its own list. */
.site-copy {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 1.8rem;
  height: 1.8rem;
  margin-left: 0.65rem;
  padding: 0;
  /* vertical-align: middle centers on half the x-height, ~3.4px below
     the 16pt Playfair title's optical center (same style on every
     ingredient title, so one nudge fits all) — the relative shift
     re-centers it on the title line. */
  vertical-align: middle;
  position: relative;
  top: -0.21rem;
  background: none;
  border: 0;
  border-radius: 999px;
  /* The same red as the title's inline export style (#ff0000) — a
     slightly darker red reads as "not quite the same" next to it. */
  color: #ff0000;
  cursor: pointer;
}

.site-copy:hover {
  background: #f5e8e8;
  color: #cc0000;
}

.site-copy svg {
  display: block;
  width: 1.2rem;
  height: 1.2rem;
}

.site-copy.copied {
  background: #eaf6ee;
  color: #1a7a2e;
}

/* ---- Small screens: the letter paper yields to the screen -----------
   book.css makes the page body an 8.5in "paper"; on a phone that is
   pinch-zoom or sideways scrolling. Here the paper fills the viewport
   instead and the letter-geometry layouts (side-by-side recipe header,
   two-column ingredients) stack into one readable column. These rules
   live in site.css because the chrome layer never edits the pipeline's
   book.css or the per-template inline styles — higher specificity and
   the cascade order do the overriding. The cover home page gets its
   own rule pair below (edge-to-edge below the bar, whole cover in
   the viewport). */
@media (max-width: 820px) {
  /* The body IS the paper: full width, no shadow, no dead 11in bottom. */
  html body:not(:has(.cover-home)) {
    width: 100%;
    min-height: 0;
    margin: 4rem 0 2rem;
    box-shadow: none;
    padding: 1rem 0.6rem;
  }

  /* Top bar: the search gets the leftover width instead of a capped
     fraction (typing on a phone in a 9rem field is misery), and the
     input keeps a 16px effective size — smaller makes iOS Safari zoom
     the page on focus. */
  .site-search {
    flex: 1 1 auto;
  }

  .site-search input {
    width: 100%;
    max-width: none;
    min-width: 0;
    font-size: 1rem;
  }

  /* The switch label scales up; the em-sized track and knob follow. */
  .site-search-mode {
    font-size: 0.72rem;
  }

  /* Menu panel: as wide as the screen allows; taller rows are easier
     to hit with a thumb. */
  .site-menu {
    max-width: calc(100vw - 1.5rem);
  }

  /* Burger button: a bigger glyph and hit area for a thumb. */
  .site-burger {
    font-size: 1.7rem;
    padding: 0.4rem 0.6rem;
  }

  .site-menu .site-menu-item {
    padding: 0.65rem 0.8rem;
  }

  /* Letter-geometry side-by-side layouts stack on the narrow screen.
     Block flow, not column flex: the desktop rule sizes the Word-crop
     wrapper by flex-basis 45% — a WIDTH in the row header. Column
     direction turns that basis into an indefinite HEIGHT, and the
     wrapper's only content is the abs-positioned img, so it collapses
     to 0x0 and overflow:hidden eats the hero entirely (measured 0x0
     in headless Chrome; 85 of 137 recipe pages, invisible on phones
     since the mobile layout shipped). On a plain block the wrapper's
     inline aspect-ratio is the canonical aspect-box — no flex
     main-size derivation involved — and the bare-img and figure
     variants stack the same either way. */
  .recipe-header {
    display: block;
  }

  .recipe-title-block {
    margin-bottom: 1rem;
  }

  .recipe-header .cropped-image {
    flex: none;
    width: 100%;
  }

  .recipe-header img.hero-image,
  .recipe-header .cropped-image,
  .recipe-figure {
    max-width: 100%;
  }

  .recipe-ingredients {
    column-count: 1;
  }

  .recipe-ingredient-pair {
    flex-direction: column;
  }

  .recipe-ingredient-pair .recipe-ingredient-group + .recipe-ingredient-group {
    margin-top: 1rem;
  }

  .two-column {
    grid-template-columns: 1fr;
  }

  /* The cover page scales with the screen: html specificity beats the
     page's inline <style>, which would otherwise win the cascade.
     book.css keeps the page body 8.5in wide (the cover is paper on
     screen) — on a phone that is a ~1050px-tall page to pinch and
     scroll, so here the cover body yields like the paper pages do,
     edge-to-edge below the bar. aspect-ratio replaces the fixed 11in
     height, and the width cap keeps the whole cover inside the
     viewport when it is shorter than the cover (landscape, short
     screens) — 100dvh tracks the mobile browser's collapsing chrome;
     the 100vh line above is the fallback for engines without it.
     The cover image is absolutely positioned with container-relative
     crop percentages (it crops the print cut-marks ring to the letter
     TrimBox), so it needs a real container height to resolve against.
     Never force height: auto on that img: it would break the crop. */
  html body:has(.cover-home) {
    width: 100%;
    min-height: 0;
    margin: 2.6rem 0 0;
  }

  html .cover-home {
    width: min(100%, calc((100vh - 3.4rem) * 17 / 22));
    width: min(100%, calc((100dvh - 3.4rem) * 17 / 22));
    height: auto;
    aspect-ratio: 17 / 22;
    margin: 0 auto;
  }
}

.site-search-results {
  display: none;
  position: absolute;
  top: 100%;
  left: 0;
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

/* Ingredient mode: the line that matched, shown under the title. */
.site-search-results .site-search-context {
  display: block;
  color: #444;
  font-size: 0.78rem;
}

.site-search-empty {
  padding: 0.5rem 0.7rem;
  color: #777;
  font-size: 0.9rem;
}

/* The TOC's section names kept their group-header role when their
   divider links went (drop_section_pages wraps them): bold and
   breathing, not blue — nothing there is clickable. */
.toc .toc-group {
  display: inline-block;
  margin: 0.3em 0 0.15em;
  font-weight: 600;
}

/* Screen-reader-only live region for the copy confirmation. */
.site-sr {
  position: absolute;
  width: 1px;
  height: 1px;
  overflow: hidden;
  clip-path: inset(50%);
  white-space: nowrap;
}

@media print {
  .site-topbar,
  .site-search-results,
  .site-copy {
    display: none !important;
  }

  body {
    margin: 0;
  }
}
"""

BOOK_JS = """\
/* book.js — static-site chrome behavior: burger menu + live search.
   Fully client-side and file://-safe: the data arrives via
   window.__searchIndex__ (search_index.js) and window.__menuTree__
   (menu_tree.js), plain script tags — never a fetch. Hrefs are
   site-root-relative and are resolved against the page's data-base
   attribute. */
(function () {
  "use strict";

  var base = document.body.getAttribute("data-base") || "";
  var tocHref = document.body.getAttribute("data-toc") || "toc.html";

  /* ---- Burger menu: drill-down layers --------------------------------
     window.__menuTree__ = major sections; each carries its subsections
     and their recipes. One layer renders at a time into
     .site-menu-body: home (major sections) → a major section (its
     subsections, or straight to its recipes when it has none) → a
     subsection (its recipes — the section title is the panel's own
     header, no separate page to visit). */
  var tree = window.__menuTree__ || [];
  var wrap = document.querySelector(".site-menu-wrap");
  var menuBody = document.querySelector(".site-menu-body");
  var menuStack = []; // { type: "group" | "section", gi, si }

  function el(tag, cls, text) {
    var e = document.createElement(tag);
    if (cls) e.className = cls;
    if (text != null) e.textContent = text;
    return e;
  }

  function menuItem(label, onclick, cls) {
    var b = el("button", "site-menu-item" + (cls ? " " + cls : ""), label);
    b.type = "button";
    b.addEventListener("click", onclick);
    return b;
  }

  function menuLink(label, href, cls) {
    var a = el("a", "site-menu-item" + (cls ? " " + cls : ""), label);
    a.href = encodeURI(base + href);
    return a;
  }

  function renderMenu() {
    if (!menuBody) return;
    menuBody.innerHTML = "";
    var view = menuStack[menuStack.length - 1] || { type: "home" };
    var box = el("div", "site-menu-view");

    if (view.type === "home") {
      box.appendChild(menuLink("Table des matières", tocHref, "site-menu-toc"));
      var majors = el("ul", "site-menu-list");
      tree.forEach(function (group, gi) {
        var li = el("li");
        var item = menuItem(group.name, function () {
          /* A major section without subsections IS its only
             subsection: land directly on its recipes. */
          if (group.sections.length === 1)
            menuStack.push({ type: "section", gi: gi, si: 0 });
          else menuStack.push({ type: "group", gi: gi });
          renderMenu();
        });
        if (group.sections.length > 1) {
          item.classList.add("site-menu-has-more");
          li.appendChild(el("span", "site-menu-more", "›"));
        }
        li.appendChild(item);
        majors.appendChild(li);
      });
      box.appendChild(majors);
    } else if (view.type === "group") {
      var group = tree[view.gi];
      box.appendChild(
        menuItem("← Menu", function () {
          menuStack.pop();
          renderMenu();
        }, "site-menu-back")
      );
      box.appendChild(el("div", "site-menu-title", group.name));
      var subs = el("ul", "site-menu-list");
      group.sections.forEach(function (section, si) {
        var li = el("li");
        li.appendChild(
          menuItem(section.name, function () {
            menuStack.push({ type: "section", gi: view.gi, si: si });
            renderMenu();
          })
        );
        subs.appendChild(li);
      });
      box.appendChild(subs);
    } else {
      var owner = tree[view.gi];
      var section = owner.sections[view.si];
      var backLabel = owner.sections.length > 1 ? owner.name : "Menu";
      box.appendChild(
        menuItem("← " + backLabel, function () {
          menuStack.pop();
          renderMenu();
        }, "site-menu-back")
      );
      box.appendChild(el("div", "site-menu-title", section.name));
      var recipes = el("ul", "site-menu-list");
      section.recipes.forEach(function (recipe) {
        var li = el("li");
        li.appendChild(menuLink(recipe.t, recipe.h));
        recipes.appendChild(li);
      });
      box.appendChild(recipes);
    }
    menuBody.appendChild(box);
  }

  if (wrap) {
    var burger = wrap.querySelector(".site-burger");
    burger.addEventListener("click", function (e) {
      e.stopPropagation();
      wrap.classList.toggle("open");
      renderMenu();
    });
    document.addEventListener("click", function (e) {
      /* Outside click closes the panel. A menu click that re-renders
         the panel detaches its own target before this handler sees it,
         so also treat clicks from the (possibly detached) panel
         content as inside — otherwise every drill-down closes the
         menu instead of swapping in the submenu. */
      if (wrap.contains(e.target)) return;
      if (e.target.closest && e.target.closest(".site-menu-view")) return;
      wrap.classList.remove("open");
    });
    /* Escape drills back a layer first, then closes the panel. */
    document.addEventListener("keydown", function (e) {
      if (e.key !== "Escape" || !wrap.classList.contains("open")) return;
      if (menuStack.length) {
        menuStack.pop();
        renderMenu();
      } else {
        wrap.classList.remove("open");
      }
    });
    renderMenu();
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
  var toggle = document.getElementById("site-search-mode");
  if (!input || !box || !Array.isArray(window.__searchIndex__)) return;

  var entries = window.__searchIndex__;
  var sel = -1; // keyboard-selected row in the current result list
  var current = [];

  /* Ingredient lines and section names arrive raw ("g", "s"); fold
     them once at load — the same treatment the build gives titles up
     front as "f". */
  entries.forEach(function (e) {
    e._g = (e.g || []).map(fold);
    e._s = fold(e.s || "");
  });

  /* Search modes — the search's options. A mode owns how the folded
     query matches an entry and what a hit shows under its title; the
     switch labels live in the top bar's markup (both stacked in one
     fixed-width cell). "title" is the classic substring match on the
     recipe title OR its section name — with the divider pages gone,
     the section names live only here; "ing" requires every word of
     the query on the SAME ingredient line and shows that line as
     context. */
  var MODES = {
    title: {
      empty: "Aucune recette trouvée",
      placeholder: "Rechercher une recette…",
      match: function (e, q) {
        return e.f.indexOf(q) !== -1 || e._s.indexOf(q) !== -1;
      },
      context: null,
    },
    ing: {
      empty: "Aucun ingrédient trouvé",
      placeholder: "Rechercher un ingrédient…",
      match: function (e, q) {
        var words = q.split(" ").filter(Boolean);
        for (var i = 0; i < e._g.length; i++) {
          var hit = true;
          for (var w = 0; w < words.length; w++) {
            if (e._g[i].indexOf(words[w]) === -1) {
              hit = false;
              break;
            }
          }
          if (hit) {
            e._m = i; // the line the result will show as context
            return true;
          }
        }
        return false;
      },
      context: function (e) {
        return e.g[e._m];
      },
    },
  };
  var mode = "title";

  function escapeHtml(s) {
    var div = document.createElement("div");
    div.textContent = s;
    return div.innerHTML;
  }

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
    var m = MODES[mode];
    if (!results.length) {
      box.innerHTML =
        '<div class="site-search-empty">' + m.empty + "</div>";
    } else {
      box.innerHTML = results
        .map(function (e, i) {
          var ctx = m.context && m.context(e);
          return (
            '<a data-i="' + i + '">' + escapeHtml(e.t) +
            '<span class="site-search-section">' + escapeHtml(e.s) + "</span>" +
            (ctx
              ? '<span class="site-search-context">' + escapeHtml(ctx) + "</span>"
              : "") +
            "</a>"
          );
        })
        .join("");
      sel = -1;
    }
    box.classList.add("open");
  }

  function run() {
    var q = fold(input.value.trim());
    if (!q) {
      close();
      return;
    }
    var m = MODES[mode];
    render(
      entries
        .filter(function (e) {
          return m.match(e, q);
        })
        .slice(0, 10)
    );
  }

  input.addEventListener("input", run);

  /* The mode toggle: an iOS-style switch whose label names the current
     mode — click flips Recette ↔ Ingrédient and re-runs the query in
     place (the labels swap visibility inside a fixed-width cell, so
     nothing in the bar moves). The stopPropagation keeps the document-
     level outside-click closer from clearing the dropdown this
     re-render just refreshed. */
  if (toggle) {
    var labels = toggle.querySelectorAll("[data-mode-label]");
    toggle.addEventListener("click", function (e) {
      mode = mode === "title" ? "ing" : "title";
      var on = mode === "ing";
      toggle.classList.toggle("on", on);
      toggle.setAttribute("aria-checked", on ? "true" : "false");
      labels.forEach(function (x) {
        x.classList.toggle("off", x.getAttribute("data-mode-label") !== mode);
      });
      input.placeholder = MODES[mode].placeholder;
      e.stopPropagation();
      input.focus();
      run();
    });
  }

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

  /* "/" anywhere jumps into the search box, query pre-selected so
     typing replaces it. The burger gives way if it's open. */
  document.addEventListener("keydown", function (e) {
    if (e.key !== "/" || e.ctrlKey || e.metaKey || e.altKey) return;
    var t = e.target;
    if (
      t &&
      (t.tagName === "INPUT" || t.tagName === "TEXTAREA" || t.isContentEditable)
    )
      return;
    e.preventDefault();
    if (wrap) wrap.classList.remove("open");
    input.focus();
    input.select();
  });

  /* ---- Ingredient copy icons ------------------------------------------
     Every .recipe-ingredients block's title paragraph gets a copy icon
     right after its text — inline in the title's own line, so it is
     always aligned. Click copies that block's own <li> lines as a bare
     bullet list — no headers, so it drops straight into a grocery list.
     Block-scoped on purpose: joined recipes carry 2-3 blocks (gâteau,
     glaçage…), and each icon copies only its own list. */
  var COPY_ICON =
    '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor"' +
    ' stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round"' +
    ' aria-hidden="true"><path d="M17.5 14H19C20.1046 14 21 13.1046 21' +
    " 12V5C21 3.89543 20.1046 3 19 3H12C10.8954 3 10 3.89543 10 5V6.5M5" +
    " 10H12C13.1046 10 14 10.8954 14 12V19C14 20.1046 13.1046 21 12 21H5C" +
    '3.89543 21 3 20.1046 3 19V12C3 10.8954 3.89543 10 5' +
    ' 10Z"></path></svg>';
  var CHECK_ICON =
    '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor"' +
    ' stroke-width="2" stroke-linecap="round" stroke-linejoin="round"' +
    ' aria-hidden="true"><path d="M5 12.5l5 5L19 7"></path></svg>';
  var live = el("div", "site-sr");
  live.setAttribute("aria-live", "polite");
  document.body.appendChild(live);

  /* GitHub Pages is HTTPS so the clipboard API works; file:// preview
     and old Safari may lack it — the textarea fallback still rides
     inside the user gesture. */
  function copyText(text) {
    if (navigator.clipboard && navigator.clipboard.writeText)
      return navigator.clipboard.writeText(text);
    return new Promise(function (resolve, reject) {
      var ta = document.createElement("textarea");
      ta.value = text;
      ta.setAttribute("readonly", "");
      ta.style.cssText = "position:fixed;top:-100px";
      document.body.appendChild(ta);
      ta.select();
      try {
        document.execCommand("copy") ? resolve() : reject(new Error("copy"));
      } finally {
        ta.remove();
      }
    });
  }

  document.querySelectorAll(".recipe-ingredients").forEach(function (block) {
    /* The title paragraph sits right before the block; the icon joins
       its text inline. Without one (never happens in the export), the
       icon falls back to the block's top and simply flows there. */
    var title = block.previousElementSibling;
    var host = title && title.tagName === "P" ? title : block;
    var button = el("button", "site-copy");
    button.type = "button";
    button.title = "Copier la liste d\u2019ingrédients";
    button.setAttribute("aria-label", "Copier la liste d\u2019ingrédients");
    button.innerHTML = COPY_ICON;
    var timer = null;
    button.addEventListener("click", function () {
      var lines = [];
      block.querySelectorAll("li").forEach(function (li) {
        var t = li.textContent.replace(/\s+/g, " ").trim();
        if (t) lines.push("\u2022 " + t);
      });
      if (!lines.length) return;
      copyText(lines.join("\\n")).then(
        function () {
          clearTimeout(timer);
          button.classList.add("copied");
          button.innerHTML = CHECK_ICON;
          live.textContent = "Liste copiée";
          timer = setTimeout(function () {
            button.classList.remove("copied");
            button.innerHTML = COPY_ICON;
          }, 1600);
        },
        function () {
          /* Copy failed — leave the icon as it was. */
        }
      );
    });
    /* Glue the icon to the title's last word in a no-break span: when a
       long title fills its line at phone width, the last word moves to
       the next line WITH the icon — never an icon sitting alone on a
       wrapped line. Short titles are unaffected. */
    var walker = document.createTreeWalker(host, NodeFilter.SHOW_TEXT);
    var last = null;
    for (var n; (n = walker.nextNode()); )
      if (n.nodeValue.trim()) last = n;
    var m = last && last.nodeValue.match(/\S+$/);
    if (last && m) {
      var word = m[0];
      var glue = el("span");
      glue.style.whiteSpace = "nowrap";
      last.nodeValue = last.nodeValue.slice(0, last.nodeValue.length - word.length);
      glue.appendChild(document.createTextNode(word));
      glue.appendChild(button);
      last.parentNode.insertBefore(glue, last.nextSibling);
    } else {
      host.appendChild(button);
    }
  });
})();
"""


def topbar_html(base: str) -> str:
    """The fixed top bar: burger menu, home link, search box.

    The menu body is empty here: book.js fills it one layer at a time
    from the drill-down tree in menu_tree.js (major sections →
    subsections → recipes).
    """
    return f"""\
<header class="site-topbar">
  <div class="site-menu-wrap">
    <button class="site-burger" aria-label="Menu" title="Menu">☰</button>
    <nav class="site-menu"><div class="site-menu-body"></div></nav>
  </div>
  <a class="site-home" href="{base}index.html" aria-label="Accueil" title="Accueil">⌂</a>
  <div class="site-search">
    <input id="site-search" type="search" placeholder="Rechercher une recette…" autocomplete="off">
    <button type="button" class="site-search-mode" id="site-search-mode" role="switch" aria-checked="false" aria-label="Rechercher par ingrédient"><span class="site-search-mode-label"><span data-mode-label="title">Recette</span><span data-mode-label="ing" class="off">Ingrédient</span></span><span class="site-search-track"><span class="site-search-knob"></span></span></button>
    <div class="site-search-results" id="site-search-results"></div>
  </div>
</header>
"""


# ---------------------------------------------------------------------------
# TOC parsing
# ---------------------------------------------------------------------------

_TOC_LINK = re.compile(r'<a href="(pages/[^"]+\.html)"[^>]*>([^<]+)</a>')


def parse_toc(toc_path: Path) -> list[dict]:
    """Parse the generated TOC list into ordered sections with recipes.

    Each section is ``{name, href, recipes}`` — the ``pages/<slug>/index.html``
    link in order, followed by every other link attributed to the section
    that precedes it. Titles are entity-unescaped; folded search keys reuse
    the build's ``fold_accent``.
    """
    text = toc_path.read_text(encoding="utf-8")
    sections: list[dict] = []
    for match in _TOC_LINK.finditer(text):
        href, label = match.group(1), html.unescape(match.group(2))
        if href.endswith("/index.html"):
            sections.append({"name": label, "href": href, "recipes": []})
            continue
        if not sections:  # recipe link before any section link: nowhere to file it
            continue
        sections[-1]["recipes"].append({"t": label, "h": href, "f": fold_accent(label)})
    return sections


# ---------------------------------------------------------------------------
# Burger tree: major sections → subsections → recipes
# ---------------------------------------------------------------------------

# The chapter line ("PLATS PRINCIPAUX") shown above the section name on its
# divider page — the only place the export carries the section→chapter
# grouping, so the site layer reads it from there instead of the pipeline.
_DIVIDER_CHAPTER = re.compile(r'divider-chapter"[^>]*>([^<]+)<')


def divider_chapter(divider: Path) -> str:
    """The chapter grouping shown on a section's divider page, or ``""``
    when the section answers to no chapter (standalone major section)."""
    if not divider.exists():
        return ""
    m = _DIVIDER_CHAPTER.search(divider.read_text(encoding="utf-8"))
    return html.unescape(m.group(1)).strip() if m else ""


def build_menu(sections: list[dict], root: Path) -> list[dict]:
    """Group sections by their divider chapter into the burger's tree.

    Major sections are the chapters ("PLATS PRINCIPAUX", "DESSERTS"…);
    sections without a chapter stand alone as their own major section.
    Same-named groups merge even when not contiguous in the book (a
    standalone section can sit between two members of a chapter); group
    order follows first appearance, section order stays book order.
    """
    groups: list[dict] = []
    for section in sections:
        name = divider_chapter(root / section["href"]) or section["name"]
        group = next((g for g in groups if g["name"] == name), None)
        if group is None:
            group = {"name": name, "sections": []}
            groups.append(group)
        group["sections"].append(
            {
                "name": section["name"],
                # No href: the divider page is dropped from the site (the
                # burger shows the section title as its own header); the
                # page is only read at build time for the chapter grouping.
                "recipes": [{"t": r["t"], "h": r["h"]} for r in section["recipes"]],
            }
        )
    return groups


def drop_section_pages(toc_source: Path, sections: list[dict]) -> int:
    """Drop the section divider pages and every link to them.

    A divider page is book chrome — one title line on an otherwise empty
    page. The burger already shows the section title as the panel's own
    header, so the page and its links are dead weight. The TOC keeps the
    section names as plain group headers (``span.toc-group`` — styled,
    not clickable) instead of links.

    Must run after ``parse_toc`` (which needs the links to spot section
    starts) and after ``build_menu`` (which reads the pages for the
    chapter grouping). Returns the number of pages deleted.
    """
    text = toc_source.read_text(encoding="utf-8")
    root = toc_source.parent
    removed = 0
    for section in sections:
        anchor = f'<a href="{section["href"]}">'
        i = text.find(anchor)
        if i != -1:
            end = text.find("</a>", i)
            # The label slice is already HTML-escaped — wrap it as-is.
            text = (
                text[:i]
                + '<span class="toc-group">'
                + text[i + len(anchor) : end]
                + "</span>"
                + text[end + 4 :]
            )
        page = root / section["href"]
        if page.exists():
            page.unlink()
            removed += 1
    toc_source.write_text(text, encoding="utf-8")
    return removed


# ---------------------------------------------------------------------------
# Split recipes: continuations join into their first page
# ---------------------------------------------------------------------------


def join_continuations(out: Path, sections: list[dict]) -> int:
    """Merge each split recipe's continuation pages into its first page.

    The export splits long recipes into ``<name>-pageN.html`` files no
    link ever led to — a TOC or search hit landed on a recipe that
    stopped mid-sentence. On the site each recipe reads whole instead:
    every continuation's ``<main>`` content is appended to the first
    page's ``<main>`` and the continuation files are deleted. The
    continuation's "(suite)" header is stripped on the way in — the
    page reads as one long single recipe, not a recipe plus a labeled
    addendum. For now this is a raw join — the page simply runs longer
    than one printed sheet. Must run before ``merge_scroll_home`` (each
    folded paper is then a whole recipe) and after the ingredient
    index is built (per-page extraction is exact while the pages are
    still split). Returns the number of recipes joined.
    """
    joined = 0
    for section in sections:
        for r in section["recipes"]:
            first = out / r["h"]
            if not first.exists():
                continue
            pages = recipe_pages(first)
            if len(pages) == 1:
                continue
            text = first.read_text(encoding="utf-8")
            m = _PAGE_MAIN.search(text)
            if m is None:
                print(f"warning: no <main> in {first} — continuations left alone")
                continue
            extra = []
            for cont in pages[1:]:
                c = _PAGE_MAIN.search(cont.read_text(encoding="utf-8"))
                if c is not None:
                    # The back-nav and the "(suite)" header go; the flow
                    # wrapper and its urls stay — the continuation sits
                    # at the same directory depth, so its ../../ links
                    # keep resolving on the joined page.
                    extra.append(_SUITE_HEADER.sub("", _BOOK_NAV_BLOCK.sub("", c.group(1))).strip())
                cont.unlink()
            insert = m.end(1)
            text = text[:insert] + "\n" + "\n".join(extra) + "\n" + text[insert:]
            first.write_text(text, encoding="utf-8")
            joined += 1
    return joined


# ---------------------------------------------------------------------------
# Scroll home: cover → TOC → every recipe, one page
# ---------------------------------------------------------------------------

# The scroll home folds the whole book into the home page: the cover
# (viewport-sized), the table of contents (anchors, not page links) and
# every recipe paper in book order. The HTML is tiny — every recipe
# page together is ~1MB, gzipping to a few hundred KB — so the page
# ships whole; the weight is the images, and those stream: each <img>
# gets loading="lazy", downloading only as the reader approaches it.
# Offscreen papers cost nothing either: content-visibility skips their
# layout and paint until they scroll near. Still no fetch, no JS for
# content — file:// keeps working.

_PAGE_STYLE = re.compile(r"<style>.*?</style>", re.DOTALL)
_PAGE_BODY = re.compile(r"<body>\s*(.*?)\s*</body>", re.DOTALL)
_PAGE_MAIN = re.compile(r"<main>(.*?)</main>", re.DOTALL)
# The per-file back link makes no sense in the feed — the TOC is a
# screen away, and the paper it pointed at is gone.
_BOOK_NAV_BLOCK = re.compile(r'\s*<nav class="book-nav">.*?</nav>', re.DOTALL)
# The "(suite)" header a continuation opens with — on the joined page
# the recipe reads as one long page, so the repeated title and its
# border rule go. The .recipe-suite-flow wrapper stays: book.css
# scopes the continuation's list styling to it.
_SUITE_HEADER = re.compile(r'\s*<header class="recipe-suite-header">.*?</header>', re.DOTALL)
# The first top-level body rule of a page's style block: the per-template
# margin declaration the layout injects (padding only, in practice).
_BODY_RULE = re.compile(r"body\s*\{([^}]*)\}")
_EAGER_IMG = re.compile(r"<img(?![^>]*\bloading\b)")
# Pages live two levels down; the feed lives at the root.
_ROOTED_URL = re.compile(r'(src|href)="\.\./\.\./')
_TOC_ANCHOR = re.compile(r'(<a href=")(pages/[^"]+\.html)(")')


def _slug(text: str) -> str:
    """An anchor-safe id from a recipe title: folded, kebab-cased."""
    return re.sub(r"[^a-z0-9]+", "-", fold_accent(text)).strip("-") or "recette"


def has_cover_home(home: Path) -> bool:
    """Whether the export's home page is a cover the scroll home folds into."""
    return home.exists() and "cover-home" in home.read_text(encoding="utf-8")


def recipe_pages(first: Path) -> list[Path]:
    """A recipe's export pages: the first, then its continuations.

    Long recipes split at export time into ``<name>-pageN.html`` files
    that no TOC link ever pointed at — so anything walking a recipe
    (the scroll home, the ingredient index) must follow the trail
    itself instead of trusting the links.
    """
    pages = [first]
    for n in range(2, 10):
        cont = first.with_name(f"{first.stem}-page{n}.html")
        if not cont.exists():
            break
        pages.append(cont)
    return pages


def paper_anchors(sections: list[dict]) -> dict[str, str]:
    """One scroll-home anchor id per recipe href, collision-safe.

    Every navigation into the folded home page — its own TOC, the
    search index, the burger tree, the standalone TOC's links —
    resolves through this one map, so they all land on the same
    papers.
    """
    anchors: dict[str, str] = {}
    used: set[str] = set()
    for section in sections:
        for r in section["recipes"]:
            base = _slug(Path(r["h"]).stem)
            slug, n = base, 2
            while slug in used:
                slug = f"{base}-{n}"
                n += 1
            used.add(slug)
            anchors[r["h"]] = slug
    return anchors


def _paper(page: Path) -> tuple[str, str | None]:
    """One exported page as feed HTML: ``(markup, style block)``.

    Strips the chrome that only makes sense per-file (the book-nav back
    link), unwraps ``<main>`` (one ``<main>`` per document — the feed
    has hundreds), re-roots asset urls at the site root and marks every
    image lazy so the feed streams as it scrolls. The head's
    per-template style block comes back raw: the caller re-scopes its
    body rule onto the paper (a ``body`` selector would fight all 174
    pages at once).
    """
    text = page.read_text(encoding="utf-8")
    style = _PAGE_STYLE.search(text)
    body = _PAGE_BODY.search(text)
    if body is None:
        raise SystemExit(f"no <body> in {page}")
    main = _PAGE_MAIN.search(body.group(1))
    content = main.group(1) if main else body.group(1)
    content = _BOOK_NAV_BLOCK.sub("", content)
    content = _ROOTED_URL.sub(r'\1="', content)
    content = _EAGER_IMG.sub('<img loading="lazy" decoding="async"', content)
    return content, (style.group(0) if style else None)


def merge_scroll_home(out: Path, toc_source: Path, sections: list[dict]) -> int | None:
    """Fold the cover, the TOC and every recipe into the home page.

    Runs after ``join_continuations``, so every page is already a
    whole recipe — one paper per recipe, nothing reads truncated. The
    TOC itself comes from ``toc_source`` (already rewritten: section
    names are plain ``span.toc-group`` headers), with every recipe
    link retargeted at the matching paper's anchor
    (``paper_anchors``).

    Returns the number of papers folded, or ``None`` when the export
    has no cover home page to fold into (the plain TOC home stays as
    it was).
    """
    home = out / "index.html"
    if not has_cover_home(home):
        return None
    text = home.read_text(encoding="utf-8")

    # One anchor per recipe href, collision-safe.
    anchors = paper_anchors(sections)

    # Papers in book order.
    styles: dict[str, str] = {}  # template key -> re-scoped body declarations
    key_order: list[str] = []
    papers: list[str] = []
    for section in sections:
        for r in section["recipes"]:
            first = out / r["h"]
            if not first.exists():
                print(f"warning: no page for TOC link {r['h']} — skipped")
                continue
            content, style = _paper(first)
            key = ""
            if style is not None:
                key = hashlib.sha256(style.encode()).hexdigest()[:8]
                if key not in styles:
                    m = _BODY_RULE.search(style)
                    styles[key] = re.sub(r"\s+", " ", m.group(1)).strip() if m else ""
                    key_order.append(key)
            cls = f"paper tpl-{key}" if key else "paper"
            papers.append(f'<section class="{cls}" id="r-{anchors[r["h"]]}">{content}</section>')

    if not papers:
        return 0

    # The TOC as the feed's first paper: same markup as toc.html, links
    # pointing at the papers below instead of the per-recipe pages.
    toc_main = _PAGE_MAIN.search(toc_source.read_text(encoding="utf-8"))

    def retarget(m: re.Match) -> str:
        href = m.group(2)
        return f"{m.group(1)}#r-{anchors[href]}{m.group(3)}" if href in anchors else m.group(0)

    toc_html = _TOC_ANCHOR.sub(retarget, toc_main.group(1)) if toc_main else ""
    feed = ['<section class="paper toc-paper" id="toc">', toc_html.strip(), "</section>"] + papers

    # Per-template body margins, re-scoped onto their papers — one rule
    # per distinct style block, in first-appearance order.
    tpl_rules = "\n".join(
        f"  html body.scroll-home .paper.tpl-{k} {{ {styles[k]} }}" for k in key_order
    )
    tpl_mobile = "\n".join(
        f"    html body.scroll-home .paper.tpl-{k} {{ padding: 1rem 0.6rem; }}" for k in key_order
    )
    scroll_style = f"""\
<style>
  /* scroll home — generated: the home page folds the cover, the TOC and
     every recipe into one scroll. Body stops being the 8.5in paper (each
     recipe is a .paper); the cover fills the viewport below the bar; the
     per-template body margins from the recipe pages are re-scoped onto
     their papers; offscreen papers skip layout and paint
     (content-visibility) and their images stream in only when the
     reader approaches them (loading="lazy"). */
  html body.scroll-home {{
    width: 100%;
    min-height: 0;
    margin: 2.6rem 0 0;
    padding: 0;
    background: #f3f1ec;
    box-shadow: none;
  }}

  /* Cover: fills the viewport instead of a letter sheet — the img keeps
     its abs-positioned crop percentages, which resolve against this box
     (same geometry the mobile rules already use). */
  html body.scroll-home .cover-home {{
    width: min(100%, calc((100vh - 3.4rem) * 17 / 22));
    width: min(100%, calc((100dvh - 3.4rem) * 17 / 22));
    height: auto;
    aspect-ratio: 17 / 22;
    margin: 0 auto 2rem;
  }}

  /* Papers: the letter geometry book.css puts on body, moved onto each
     recipe. contain-intrinsic-size estimates one sheet (11in = 1056px)
     so the scrollbar and anchor jumps stay honest before a paper first
     renders; scroll-margin-top clears the fixed bar on anchor jumps. */
  html body.scroll-home .paper {{
    width: 8.5in;
    max-width: 100%;
    min-height: 11in;
    margin: 2rem auto;
    background: #fff;
    box-shadow: 0 0 10px rgba(0, 0, 0, 0.15);
    box-sizing: border-box;
    content-visibility: auto;
    contain-intrinsic-size: auto 1056px;
    scroll-margin-top: 3.2rem;
  }}

  /* The TOC rides a paper too — one look down the whole feed. */
  html body.scroll-home .paper.toc-paper {{
    min-height: 0;
    padding: 0.75in;
  }}

  /* Per-template margins, re-scoped from the recipe pages' body rules. */
{tpl_rules}

  @media (max-width: 820px) {{
    /* Phones: papers fill the screen (mirroring the per-page mobile
       rules) and template margins give way to the compact padding. */
    html body.scroll-home .paper {{
      width: 100%;
      min-height: 0;
      margin: 1rem 0;
      box-shadow: none;
    }}

    html body.scroll-home .paper.toc-paper {{
      padding: 1rem 0.6rem;
    }}

{tpl_mobile}
  }}
</style>
"""

    # The generated block follows the cover's own <style>, so it wins the
    # cascade at equal specificity; the papers land after the cover.
    text = text.replace("</style>", "</style>\n" + scroll_style, 1)
    text = text.replace("<body>", '<body class="scroll-home">', 1)
    text = text.replace("</body>", "\n" + "\n".join(feed) + "\n</body>", 1)
    home.write_text(text, encoding="utf-8")
    return len(papers)


# ---------------------------------------------------------------------------
# Search index: ingredient lines per recipe
# ---------------------------------------------------------------------------

_INGREDIENTS_DIV = re.compile(r'<div class="recipe-ingredients">')
_NEXT_BLOCK = re.compile(r'<div class="recipe-steps">|</body>')
_LI = re.compile(r"<li[^>]*>(.*?)</li>", re.DOTALL)
_TAG = re.compile(r"<[^>]+>")


def recipe_ingredients(page: Path) -> list[str]:
    """The ingredient lines of a recipe page, as plain text.

    The export wraps them in one ``recipe-ingredients`` list; everything
    after that block (steps, notes) is cut away before the ``<li>``
    extraction so a step can never leak into the ingredient index.
    Pages without the block (dividers, section covers) return ``[]`` —
    the ingredient search just skips them.
    """
    if not page.exists():
        return []
    text = page.read_text(encoding="utf-8")
    m = _INGREDIENTS_DIV.search(text)
    if m is None:
        return []
    end = _NEXT_BLOCK.search(text, m.end())
    block = text[m.start() : end.start() if end else len(text)]
    lines = []
    for li in _LI.findall(block):
        line = re.sub(r"\s+", " ", html.unescape(_TAG.sub(" ", li))).strip()
        if line:
            lines.append(line)
    return lines


# ---------------------------------------------------------------------------
# Page injection
# ---------------------------------------------------------------------------

_BOOK_CSS_LINK = re.compile(r'<link rel="stylesheet" href="[^"]*book\.css">')


def inject_page(page: Path, root: Path, toc_href: str, versions: dict[str, str]) -> None:
    """Add the site chrome to one exported page, in place.

    ``versions`` maps a chrome asset filename to its content hash: the
    asset URLs carry it as ``?v=<hash>``, so a changed asset is a NEW
    url and every browser — mobile Safari above all, which clings to
    its cache past the server's max-age — fetches it fresh on the next
    page load. Same content, same hash, cached url stays valid.
    """
    text = page.read_text(encoding="utf-8")
    if "site.css" in text:  # already processed — never double-inject
        return

    # Path prefix from this page back to the site root ("", "../", ...).
    rel = Path(__import__("os").path.relpath(root, start=page.parent))
    base = "" if rel == Path(".") else rel.as_posix() + "/"

    # Site stylesheet right after book.css so the page's own inline
    # <style> blocks still win the cascade (the cover home page relies on
    # that to keep body margin 0 under the overlaying bar).
    css = f"{base}site.css?v={versions['site.css']}"
    if _BOOK_CSS_LINK.search(text):
        text = _BOOK_CSS_LINK.sub(
            lambda m: m.group(0) + f'\n  <link rel="stylesheet" href="{css}">',
            text,
            count=1,
        )
    else:
        text = text.replace("</head>", f'  <link rel="stylesheet" href="{css}">\n</head>', 1)

    # Keep robots and LLM crawlers out: noindex drops the page from
    # search results, nofollow stops link-graph flow, noimageindex
    # keeps the photos out of image search, and noarchive/nosnippet
    # forbid cached copies and snippets. Scrapers that only read og:
    # tags (WhatsApp, iMessage previews) ignore all of this, so link
    # previews keep working.
    text = text.replace(
        "</head>",
        '  <meta name="robots" content="noindex, nofollow, noarchive,'
        ' noimageindex, nosnippet">\n</head>',
        1,
    )

    # Favicon links. The regular icon is hashed and cache-busted like
    # the chrome (browsers cling to cached favicons); apple-touch-icon
    # ships without a query string — iOS historically ignores icon
    # urls that carry one.
    icons = ""
    if "favicon.png" in versions:
        icons += (
            '  <link rel="icon" type="image/png" '
            f'href="{base}images/favicon.png?v={versions["favicon.png"]}">\n'
        )
    if "apple-touch-icon.png" in versions:
        icons += f'  <link rel="apple-touch-icon" href="{base}images/apple-touch-icon.png">\n'
    if icons:
        text = text.replace("</head>", icons + "</head>", 1)

    # data-base: JS resolves the site-root-relative hrefs at any depth;
    # data-toc: where the full TOC page lives (JS links to it).
    text, n = re.subn(
        r"<body(?=[\s>])",
        lambda m: f'<body data-base="{base}" data-toc="{toc_href}"',
        text,
        count=1,
    )
    if n != 1:
        raise SystemExit(f"no <body> tag in {page}")

    body_open = re.search(r"<body[^>]*>", text)
    text = text[: body_open.end()] + "\n" + topbar_html(base) + text[body_open.end() :]

    scripts = (
        f'<script src="{base}search_index.js?v={versions["search_index.js"]}"></script>\n'
        f'<script src="{base}menu_tree.js?v={versions["menu_tree.js"]}"></script>\n'
        f'<script src="{base}book.js?v={versions["book.js"]}"></script>\n'
    )
    text = text.replace("</body>", scripts + "</body>", 1)

    page.write_text(text, encoding="utf-8")


# ---------------------------------------------------------------------------
# Web image derivatives
# ---------------------------------------------------------------------------

# The export ships the print deliverable: the 4x super-resolution
# upscales the book needs for 300 DPI paper (avg 1.4MB, up to 10MB per
# image). Three rules turn it into web weight, all in the site copy:
# - anything taller/wider than _WEB_MAX_EDGE resamples down (the web
#   renders heroes ~4in wide) — same filename, so page srcs stay
#   untouched, and the print .pptx keeps the originals;
# - ".4x." files re-encode at q82 even under the cap: they land at
#   exactly the cap, dodging the resample, yet carry print-sized bytes
#   for ~400px of real detail;
# - fully-opaque PNGs >= _PNG_JPEG_MIN become JPEGs (photos exported as
#   PNG often carry a decorative, fully-opaque alpha channel —
#   _png_has_alpha proves it unused). A rename: <stem>.jpg plus a src
#   rewrite across the pages, never an extension lying about its bytes.
# sips output is byte-deterministic for a given input + flags, so
# rebuilds reproduce identical files and incremental publishes
# re-upload nothing. PNGs that really use their alpha stay PNG;
# originals at or under the cap are copied through untouched.
_WEB_MAX_EDGE = 1600
_WEB_JPEG_QUALITY = 82
_WEB_SUFFIXES = {".jpg", ".jpeg", ".png"}
# A PNG under this is doing its job (line art, small photos) — not
# worth a JPEG conversion and the src rewrite it forces.
_PNG_JPEG_MIN = 300_000


def _sips_dimensions(path: Path) -> tuple[int, int] | None:
    """(width, height) of ``path`` via sips, or None when unparseable."""
    probe = subprocess.run(
        ["sips", "-g", "pixelWidth", "-g", "pixelHeight", str(path)],
        capture_output=True,
        text=True,
        check=True,
    )
    w = re.search(r"pixelWidth: (\d+)", probe.stdout)
    h = re.search(r"pixelHeight: (\d+)", probe.stdout)
    return (int(w.group(1)), int(h.group(1))) if w and h else None


def _png_has_alpha(path: Path) -> bool:
    """True when the PNG actually uses its alpha channel.

    Photos exported as PNG often carry a fully-opaque alpha channel —
    sips only reports that the channel EXISTS. This walks the IDAT
    stream (zlib is stdlib) and unfilters just the alpha bytes, hunting
    any pixel with alpha < 255 — no Pillow, no color decode. PNG filter
    predictors only ever reference the same channel (bpp bytes back)
    and the same position in the row above, so the alpha bytes
    unfilter as their own one-channel image. Anything unusual —
    interlacing, a palette with tRNS, other bit depths — returns True:
    when unsure, keep the PNG.
    """
    data = path.read_bytes()
    if data[:8] != b"\x89PNG\r\n\x1a\n":
        return True  # not a PNG: assume the worst
    pos, width, height, depth, ctype, interlace = 8, 0, 0, 0, 0, 0
    idat, trns = bytearray(), False
    while pos + 12 <= len(data):
        ln = int.from_bytes(data[pos : pos + 4], "big")
        typ = data[pos + 4 : pos + 8]
        chunk = data[pos + 8 : pos + 8 + ln]
        pos += 12 + ln
        if typ == b"IHDR":
            width, height, depth, ctype, _c, _f, interlace = struct.unpack(">IIBBBBB", chunk)
        elif typ == b"IDAT":
            idat += chunk
        elif typ == b"tRNS":
            trns = True
        elif typ == b"IEND":
            break
    if interlace:
        return True  # Adam7: not worth the walk
    if ctype == 3:
        return trns  # palette: transparency only lives in tRNS
    if depth != 8 or ctype not in (4, 6):
        # unusual, or no alpha plane at all (gray / truecolor)
        return ctype not in (0, 2)
    channels, alpha_off = (2, 1) if ctype == 4 else (4, 3)
    raw = zlib.decompress(bytes(idat))
    stride = width * channels
    prev = bytearray(width)
    for y in range(height):
        start = y * (stride + 1)
        f = raw[start]
        sub = bytearray(raw[start + 1 + alpha_off : start + 1 + stride : channels])
        if f == 1:
            for j in range(1, width):
                sub[j] = (sub[j] + sub[j - 1]) & 255
        elif f == 2:
            for j in range(width):
                sub[j] = (sub[j] + prev[j]) & 255
        elif f == 3:
            for j in range(width):
                left = sub[j - 1] if j else 0
                sub[j] = (sub[j] + ((left + prev[j]) >> 1)) & 255
        elif f == 4:
            for j in range(width):
                a = sub[j - 1] if j else 0
                b = prev[j]
                c = prev[j - 1] if j else 0
                p = a + b - c
                pa, pb, pc = abs(p - a), abs(p - b), abs(p - c)
                pred = a if pa <= pb and pa <= pc else (b if pb <= pc else c)
                sub[j] = (sub[j] + pred) & 255
        if min(sub) < 255:
            return True
        prev = sub
    return False


def _web_images(images: Path) -> dict[str, str]:
    """Downsize and re-encode site images in place; report renames.

    See the rules above the constants. Returns ``{old name: new name}``
    for the PNG -> JPEG format conversions so the caller can rewrite
    the pages' srcs.
    """
    renames: dict[str, str] = {}
    if not images.is_dir() or shutil.which("sips") is None:
        # No sips (non-mac): the print originals serve as-is.
        return renames
    before = after = 0
    downsized = reencoded = converted = 0
    for img in sorted(images.iterdir()):
        if img.suffix.lower() not in _WEB_SUFFIXES:
            continue
        size = img.stat().st_size
        before += size
        is_png = img.suffix.lower() == ".png"
        try:
            dims = _sips_dimensions(img)
        except subprocess.CalledProcessError:
            after += size
            continue
        oversized = dims is not None and max(dims) > _WEB_MAX_EDGE
        convert = False
        out = img
        if is_png and size >= _PNG_JPEG_MIN:
            # A JPEG twin of the same stem would collide with the
            # renamed file — leave the PNG alone in that case.
            cand = img.with_suffix(".jpg")
            if not cand.exists() and not _png_has_alpha(img):
                out, convert = cand, True
        reencode = ".4x." in img.name and not is_png
        if not oversized and not convert and not reencode:
            after += size
            continue
        fmt = "jpeg" if (convert or not is_png) else "png"
        tmp = images / (".__web__." + out.name)
        cmd = ["sips"]
        if oversized:
            cmd += ["--resampleHeightWidthMax", str(_WEB_MAX_EDGE)]
        cmd += ["-s", "format", fmt]
        if fmt == "jpeg":
            cmd += ["-s", "formatOptions", str(_WEB_JPEG_QUALITY)]
        cmd += [str(img), "--out", str(tmp)]
        try:
            subprocess.run(cmd, check=True, capture_output=True)
            if tmp.stat().st_size < size:
                tmp.replace(out)
                if convert:
                    img.unlink()
                    renames[img.name] = out.name
                    converted += 1
                elif oversized:
                    downsized += 1
                else:
                    reencoded += 1
            else:
                tmp.unlink()
                out = img
        except (subprocess.CalledProcessError, FileNotFoundError):
            tmp.unlink(missing_ok=True)
            out = img
        after += out.stat().st_size
    print(
        f"web images: {downsized} downsized to <= {_WEB_MAX_EDGE}px, "
        f"{reencoded} 4x re-encoded, {converted} opaque png -> jpeg, "
        f"{before / 1048576:.0f}MB -> {after / 1048576:.0f}MB"
    )
    return renames


def _rewrite_srcs(out: Path, renames: dict[str, str]) -> int:
    """Point the pages at renamed images (PNG -> JPEG conversions)."""
    n = 0
    for page in out.rglob("*.html"):
        text = page.read_text(encoding="utf-8")
        rewritten = text
        for old, new in renames.items():
            rewritten = rewritten.replace(f"images/{old}", f"images/{new}")
        if rewritten != text:
            page.write_text(rewritten, encoding="utf-8")
            n += 1
    return n


# ---------------------------------------------------------------------------
# Sharing metadata (link previews)
# ---------------------------------------------------------------------------

SITE_TITLE = "Cuisiner avec amour"
SITE_URL = "https://guillaumeaudet.github.io/cusiner-avec-amour/"

# Robots.txt: blanket no-crawl for every standard and AI crawler
# (GPTBot, ClaudeBot, CCBot… all fall under "*"). It ships from the
# site root, but crawlers only read robots.txt from the DOMAIN root —
# and on the shared github.io subpath we don't control that. So the
# per-page noindex meta is the operative guard today; this file starts
# working verbatim the day the site moves to its own domain (CNAME +
# DNS, the planned upgrade path).
ROBOTS_TXT = """\
User-agent: *
Disallow: /
"""

# The cover source is the full MediaBox render of the print cover, with
# the bleed and printer cut-marks ring around the letter trim — the home
# page crops it with CSS, but scrapers read og:image raw. Geometry is
# the print PDF's: MediaBox 646.02 x 826.02 pt, trim = letter (612 x 792
# pt) inset 17.0079 pt per side, so the pixel crop is derived from the
# file's own dimensions. WhatsApp skips og: images over ~300KB, hence
# the small JPEG. Two single-op sips calls: one combined call applies
# resample before crop and clamps the offset. The inset is uniform, so
# the crop is safe against sips' ambiguous offset origin corner.
_COVER_MEDIA_W_PT = 646.02
_COVER_TRIM_W_PT = 612.0
_COVER_TRIM_H_PT = 792.0
_COVER_INSET_PT = 17.0079
_SOCIAL_MAX_EDGE = 800
_SOCIAL_JPEG_QUALITY = 80


def _social_cover(images: Path) -> bool:
    """Write ``images/cover-social.jpg`` (cropped cover trim); True when made."""
    cover = images / "cover.png"
    if not cover.exists() or shutil.which("sips") is None:
        return False
    try:
        dims = _sips_dimensions(cover)
    except subprocess.CalledProcessError:
        return False
    if dims is None:
        return False
    scale = dims[0] / _COVER_MEDIA_W_PT  # the render's pt -> px scale
    inset = round(_COVER_INSET_PT * scale)
    trim_w, trim_h = round(_COVER_TRIM_W_PT * scale), round(_COVER_TRIM_H_PT * scale)
    cropped = images / ".__social_crop__.png"
    tmp = images / ".__social__.jpg"
    try:
        subprocess.run(
            [
                "sips",
                "--cropToHeightWidth",
                str(trim_h),
                str(trim_w),
                "--cropOffset",
                str(inset),
                str(inset),
                "-s",
                "format",
                "png",
                str(cover),
                "--out",
                str(cropped),
            ],
            check=True,
            capture_output=True,
        )
        subprocess.run(
            [
                "sips",
                "--resampleHeightWidthMax",
                str(_SOCIAL_MAX_EDGE),
                "-s",
                "format",
                "jpeg",
                "-s",
                "formatOptions",
                str(_SOCIAL_JPEG_QUALITY),
                str(cropped),
                "--out",
                str(tmp),
            ],
            check=True,
            capture_output=True,
        )
        tmp.replace(images / "cover-social.jpg")
        return True
    except (subprocess.CalledProcessError, FileNotFoundError):
        return False
    finally:
        cropped.unlink(missing_ok=True)
        tmp.unlink(missing_ok=True)


def _favicons(images: Path) -> list[str]:
    """favicon.png + apple-touch-icon.png from the social cover crop.

    The social cover is the trim without the bleed/cut-marks ring —
    the right source for an icon — and sips' crop is a CENTER crop by
    default (verified empirically), which is exactly the square we
    want. Resample is its own single-op call, and ``-s format png`` is
    required: sips keeps the INPUT format no matter what the output
    name says. Returns the names actually written.
    """
    social = images / "cover-social.jpg"
    if not social.exists() or shutil.which("sips") is None:
        return []
    try:
        dims = _sips_dimensions(social)
    except subprocess.CalledProcessError:
        return []
    if dims is None or not dims[0] or not dims[1]:
        return []
    made: list[str] = []
    side = min(dims)
    crop = images / ".__favicon_crop__.jpg"
    try:
        subprocess.run(
            ["sips", "--cropToHeightWidth", str(side), str(side), str(social), "--out", str(crop)],
            check=True,
            capture_output=True,
        )
        for name, px in (("favicon.png", 64), ("apple-touch-icon.png", 180)):
            tmp = images / (".__favicon__." + name)
            subprocess.run(
                [
                    "sips",
                    "--resampleHeightWidth",
                    str(px),
                    str(px),
                    "-s",
                    "format",
                    "png",
                    str(crop),
                    "--out",
                    str(tmp),
                ],
                check=True,
                capture_output=True,
            )
            tmp.replace(images / name)
            made.append(name)
    except (subprocess.CalledProcessError, FileNotFoundError):
        pass
    finally:
        crop.unlink(missing_ok=True)
        for name in ("favicon.png", "apple-touch-icon.png"):
            (images / (".__favicon__." + name)).unlink(missing_ok=True)
    return made


def _share_head(description: str, has_cover: bool) -> str:
    """og:/twitter meta for the home page, so shared links preview properly."""
    tags = [
        f'  <meta name="description" content="{description}">\n',
        f'  <meta property="og:site_name" content="{SITE_TITLE}">\n',
        f'  <meta property="og:title" content="{SITE_TITLE}">\n',
        f'  <meta property="og:description" content="{description}">\n',
        '  <meta property="og:type" content="website">\n',
        f'  <meta property="og:url" content="{SITE_URL}">\n',
    ]
    if has_cover:
        tags.append(f'  <meta property="og:image" content="{SITE_URL}images/cover-social.jpg">\n')
        tags.append('  <meta name="twitter:card" content="summary_large_image">\n')
    return "".join(tags)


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
    # The PPTX is the print artifact, not web content — and at hundreds of
    # MB it would break GitHub's 100MB-per-file hard limit on publish.
    shutil.copytree(export, out, ignore=shutil.ignore_patterns("book.pptx"))

    # Sharing metadata first: the social cover crops from the pristine
    # cover.png, before the web-image pass may turn it into cover.jpg.
    social = _social_cover(out / "images")

    # The site copy swaps print images for web derivatives; the PNG ->
    # JPEG conversions rename, so the pages' srcs follow.
    renames = _web_images(out / "images")
    src_rewrites = _rewrite_srcs(out, renames) if renames else 0

    # Tab and home-screen icons, from the social cover's trim crop.
    icons = _favicons(out / "images")

    # The TOC list relocates to toc.html when the cover home is configured;
    # fall back to index.html for exports built without a cover.
    toc_href = "toc.html" if (out / "toc.html").exists() else "index.html"
    toc_source = out / toc_href

    sections = parse_toc(toc_source)
    menu = build_menu(sections, out)
    # The divider pages are book chrome, not web content — the burger
    # shows the section title as its own header, so the pages and their
    # links go; the TOC's section names stay as plain group headers.
    dividers = drop_section_pages(toc_source, sections)
    # Ingredient lines read the split pages while they still exist:
    # per-page extraction stays exact, and a continuation can carry
    # the tail of the list. The client folds the raw lines once at
    # load, same treatment the titles' "f" gets here.
    recipes = []
    for section in sections:
        for r in section["recipes"]:
            recipes.append(
                {
                    "t": r["t"],
                    "s": section["name"],
                    "h": r["h"],
                    "f": r["f"],
                    "g": [
                        line for p in recipe_pages(out / r["h"]) for line in recipe_ingredients(p)
                    ],
                }
            )
    # Split recipes join into single pages before anything else reads
    # them: the TOC, the search and the burger lead to per-recipe
    # pages, and each carries the whole recipe — the scroll home folds
    # the same whole pages below its cover.
    joined = join_continuations(out, sections)
    # The scroll home reads the pristine page copies, so it must run
    # before inject_page stamps the chrome on everything.
    papers = merge_scroll_home(out, toc_source, sections)

    (out / "search_index.js").write_text(
        "window.__searchIndex__ = " + json.dumps(recipes, ensure_ascii=False) + ";\n",
        encoding="utf-8",
    )
    (out / "menu_tree.js").write_text(
        "window.__menuTree__ = " + json.dumps(menu, ensure_ascii=False) + ";\n",
        encoding="utf-8",
    )
    (out / "site.css").write_text(SITE_CSS, encoding="utf-8")
    (out / "book.js").write_text(BOOK_JS, encoding="utf-8")
    (out / "robots.txt").write_text(ROBOTS_TXT, encoding="utf-8")

    # Content-hash the chrome assets: their urls carry ?v=<hash> so any
    # chrome change ships as a fresh, never-cached url. The favicons
    # live in images/ but are chrome too.
    versions = {
        name: hashlib.sha256((out / name).read_bytes()).hexdigest()[:10]
        for name in ("site.css", "book.js", "search_index.js", "menu_tree.js")
    }
    for name in ("favicon.png", "apple-touch-icon.png"):
        icon = out / "images" / name
        if icon.exists():
            versions[name] = hashlib.sha256(icon.read_bytes()).hexdigest()[:10]

    count = 0
    for page in sorted(out.rglob("*.html")):
        inject_page(page, out, toc_href, versions)
        count += 1

    # Sharing metadata: messaging apps and social scrapers read the home
    # page's og: tags — link previews show the title and cover thumbnail.
    home = out / "index.html"
    if home.exists():
        description = (
            f"{len(recipes)} recettes de famille, "
            "en mémoire de celles et ceux qui les partageaient."
        )
        text = home.read_text(encoding="utf-8")
        text = text.replace("</head>", _share_head(description, social) + "</head>", 1)
        home.write_text(text, encoding="utf-8")

    print(
        f"site ready: {out} — {count} pages, {len(recipes)} searchable recipes, "
        f"{sum(len(r['g']) for r in recipes)} ingredient lines, "
        f"{len(menu)} major sections, {len(sections)} sections"
        + (f", {dividers} divider pages dropped" if dividers else "")
        + (f", {src_rewrites} image src rewrites" if src_rewrites else "")
        + (f", {len(icons)} icons" if icons else "")
        + (f", {joined} split recipes joined into single pages" if joined else "")
        + (
            f", {papers} recipe papers folded into the scroll home"
            if papers
            else " (no cover home: scroll home skipped)"
        )
    )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--export", type=Path, default=Path(".build/book"))
    parser.add_argument("--out", type=Path, default=Path("site"))
    args = parser.parse_args()
    build_site(args.export, args.out)


if __name__ == "__main__":
    main()
