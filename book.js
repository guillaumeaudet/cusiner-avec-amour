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
     subsection (its recipes + a link to its divider page). */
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
      box.appendChild(
        menuLink("Voir la page de la section", section.href, "site-menu-divider")
      );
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
