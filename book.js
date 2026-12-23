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
      .replace(/[\u0300-\u036f]/g, "")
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
    button.title = "Copier la liste d’ingrédients";
    button.setAttribute("aria-label", "Copier la liste d’ingrédients");
    button.innerHTML = COPY_ICON;
    var timer = null;
    button.addEventListener("click", function () {
      var lines = [];
      block.querySelectorAll("li").forEach(function (li) {
        var t = li.textContent.replace(/\s+/g, " ").trim();
        if (t) lines.push("• " + t);
      });
      if (!lines.length) return;
      copyText(lines.join("\n")).then(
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
