/* ==========================================================================
   kt-helper v2 · 页面交互（主题 / 字号 / 导航 / 搜索 / 打印 / 记录表 / 放大）
   无外部依赖；所有 localStorage 访问都包了 try/catch（file:// 下也可能被禁用）
   ========================================================================== */
(function () {
  "use strict";

  var doc = document;
  var root = doc.documentElement;

  function byId(id) { return doc.getElementById(id); }
  function slice(list) { return Array.prototype.slice.call(list || []); }
  function esc(s) {
    return String(s == null ? "" : s).replace(/[&<>"']/g, function (c) {
      return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c];
    });
  }
  function lsGet(k, d) { try { var v = localStorage.getItem(k); return v == null ? d : v; } catch (e) { return d; } }
  function lsSet(k, v) { try { localStorage.setItem(k, v); } catch (e) {} }
  function lsDel(k) { try { localStorage.removeItem(k); } catch (e) {} }
  function safe(fn) { try { fn(); } catch (e) { if (window.console && console.warn) console.warn("[kt-helper]", e); } }
  function on(el, ev, fn, opts) { if (el) el.addEventListener(ev, fn, opts || false); }
  function norm(s) { return String(s == null ? "" : s).replace(/\s+/g, " ").trim(); }
  function lower(s) { return norm(s).toLowerCase(); }

  var PAGE = window.PAGE || { kind: "site", slug: "site", printUnits: [] };

  /* ---------------- 打印纸张方向（A4 纵向 / 横向） ----------------
     @page 的 size 无法用普通 CSS 选择器切换，这里在 <head> 注入打印样式；
     选择结果存 localStorage，打印前（beforeprint）与页面初始化时都会套用。 */
  var ORIENT_KEY = "kt2:print-orient";
  var currentOrient = lsGet(ORIENT_KEY, "portrait") === "landscape" ? "landscape" : "portrait";
  var orientStyle = doc.createElement("style");
  orientStyle.id = "kt2-print-orient";
  doc.head.appendChild(orientStyle);

  function applyPrintOrientation(o) {
    currentOrient = o === "landscape" ? "landscape" : "portrait";
    root.setAttribute("data-print-orient", currentOrient);
    orientStyle.textContent = "@media print{@page{size:A4 " + currentOrient + ";margin:"
      + (currentOrient === "landscape" ? "10mm" : "12mm") + "}}";
    var p = byId("orient-portrait");
    var l = byId("orient-landscape");
    if (p) p.checked = currentOrient === "portrait";
    if (l) l.checked = currentOrient === "landscape";
    var pl = byId("orient-portrait-label");
    var ll = byId("orient-landscape-label");
    if (pl) pl.classList.toggle("on", currentOrient === "portrait");
    if (ll) ll.classList.toggle("on", currentOrient === "landscape");
    var hint = byId("ph-orient");
    if (hint) hint.textContent = currentOrient === "landscape" ? "A4 横向" : "A4 纵向";
  }
  applyPrintOrientation(currentOrient);

  /* ---------------- 主题 ---------------- */
  var THEMES = ["auto", "light", "dark"];
  var THEME_LABEL = { auto: "跟随系统", light: "浅色", dark: "深色" };

  function applyTheme(t) {
    if (THEMES.indexOf(t) < 0) t = "auto";
    root.setAttribute("data-theme", t);
    var b = byId("theme-btn");
    if (b) {
      b.setAttribute("title", "深浅色：" + THEME_LABEL[t] + "（点击切换）");
      b.setAttribute("aria-label", "切换深浅色，当前" + THEME_LABEL[t]);
      var l = b.querySelector(".tb-label");
      if (l) l.textContent = THEME_LABEL[t];
    }
  }

  /* ---------------- 字号 ---------------- */
  var FONTS = ["sm", "md", "lg"];
  var FONT_LABEL = { sm: "小", md: "标准", lg: "大" };

  function applyFont(f) {
    if (FONTS.indexOf(f) < 0) f = "md";
    root.setAttribute("data-font", f);
    var b = byId("font-btn");
    if (b) {
      b.setAttribute("title", "字号：" + FONT_LABEL[f] + "（点击切换）");
      b.setAttribute("aria-label", "切换字号，当前" + FONT_LABEL[f]);
      var l = b.querySelector(".tb-label");
      if (l) l.textContent = FONT_LABEL[f];
    }
  }

  safe(function () {
    applyTheme(lsGet("kt2:theme", "auto"));
    applyFont(lsGet("kt2:font", "md"));
    on(byId("theme-btn"), "click", function () {
      var cur = root.getAttribute("data-theme") || "auto";
      var next = THEMES[(THEMES.indexOf(cur) + 1) % THEMES.length];
      applyTheme(next);
      lsSet("kt2:theme", next);
    });
    on(byId("font-btn"), "click", function () {
      var cur = root.getAttribute("data-font") || "md";
      var next = FONTS[(FONTS.indexOf(cur) + 1) % FONTS.length];
      applyFont(next);
      lsSet("kt2:font", next);
    });
  });

  /* ---------------- 导航 / 目录高亮 ---------------- */
  safe(function () {
    var secs = slice(doc.querySelectorAll("main section[data-sec]"));
    if (!secs.length) return;
    var map = {};
    slice(doc.querySelectorAll("a[data-target]")).forEach(function (a) {
      var t = a.getAttribute("data-target");
      (map[t] = map[t] || []).push(a);
    });
    var currentId = null;
    function update() {
      var best = secs[0];
      for (var i = 0; i < secs.length; i++) {
        if (secs[i].getBoundingClientRect().top <= 150) best = secs[i];
      }
      var y = window.pageYOffset || window.scrollY || 0;
      if (y + window.innerHeight >= (doc.documentElement.scrollHeight || 0) - 30) {
        best = secs[secs.length - 1];
      }
      if (best.id === currentId) return;
      currentId = best.id;
      for (var k in map) {
        if (!Object.prototype.hasOwnProperty.call(map, k)) continue;
        var onNow = k === currentId;
        for (var j = 0; j < map[k].length; j++) map[k][j].classList.toggle("on", onNow);
      }
    }
    var ticking = false;
    function schedule() {
      if (ticking) return;
      ticking = true;
      requestAnimationFrame(function () { ticking = false; update(); });
    }
    on(window, "scroll", schedule, { passive: true });
    on(window, "resize", schedule);
    update();
  });

  /* ---------------- 回到顶部 ---------------- */
  safe(function () {
    var btn = byId("to-top");
    if (!btn) return;
    var ticking = false;
    function schedule() {
      if (ticking) return;
      ticking = true;
      requestAnimationFrame(function () {
        ticking = false;
        btn.classList.toggle("show", (window.pageYOffset || window.scrollY || 0) > 700);
      });
    }
    on(window, "scroll", schedule, { passive: true });
    on(btn, "click", function () {
      try { window.scrollTo({ top: 0, behavior: "smooth" }); } catch (e) { window.scrollTo(0, 0); }
    });
    schedule();
  });

  /* ---------------- 搜索（基于 DOM 建索引，不额外注入大 JSON） ---------------- */
  safe(function () {
    var overlay = byId("search");
    if (!overlay) return;
    var input = byId("search-input");
    var list = byId("search-results");
    var index = null;
    var hits = [];
    var active = -1;

    function buildIndex() {
      if (index) return index;
      index = [];
      var nodes = doc.querySelectorAll("[data-search]");
      for (var i = 0; i < nodes.length; i++) {
        var el = nodes[i];
        if (!el.id) continue;
        var text = norm(el.textContent);
        if (!text) continue;
        var section = null;
        try { section = el.closest("section[data-title]"); } catch (e) { section = null; }
        index.push({
          el: el,
          id: el.id,
          text: text,
          tl: text.toLowerCase(),
          kind: el.getAttribute("data-kind") || "正文",
          sec: section ? section.getAttribute("data-title") || "" : ""
        });
      }
      return index;
    }

    function snippet(text, at, len) {
      var start = Math.max(0, at - 30);
      var end = Math.min(text.length, at + len + 46);
      var out = (start > 0 ? "…" : "") + esc(text.slice(start, at)) +
        "<mark>" + esc(text.slice(at, at + len)) + "</mark>" +
        esc(text.slice(at + len, end)) + (end < text.length ? "…" : "");
      return out;
    }

    function render(q) {
      active = -1;
      hits = [];
      list.innerHTML = "";
      if (!q) {
        list.innerHTML = '<div class="sr-empty">输入关键词，搜索板块标题、特工名与正文。</div>';
        return;
      }
      var ql = q.toLowerCase();
      var all = buildIndex();
      for (var i = 0; i < all.length; i++) {
        var at = all[i].tl.indexOf(ql);
        if (at < 0) continue;
        all[i].at = at;
        hits.push(all[i]);
        if (hits.length >= 80) break;
      }
      if (!hits.length) {
        list.innerHTML = '<div class="sr-empty">没有找到与「' + esc(q) + '」相关的正文。</div>';
        return;
      }
      var frag = doc.createDocumentFragment();
      hits.forEach(function (hit, idx) {
        var btn = doc.createElement("button");
        btn.type = "button";
        btn.className = "sr-item";
        btn.setAttribute("data-idx", String(idx));
        var kind = hit.kind;
        var title = "";
        var body = "";
        if (kind === "正文") {
          title = (hit.sec ? esc(hit.sec) + " · " : "") + "正文";
          body = snippet(hit.text, hit.at, q.length);
        } else {
          title = esc(hit.text.length > 64 ? hit.text.slice(0, 64) + "…" : hit.text);
          body = hit.sec && hit.sec !== kind ? esc(hit.sec) : "";
        }
        btn.innerHTML = '<span class="sr-meta"><span class="sr-kind">' + esc(kind) + "</span><span>" +
          (hit.sec && kind !== "正文" ? "" : "") + "</span></span>" +
          '<span class="sr-title">' + title + "</span>" +
          '<span class="sr-text">' + body + "</span>";
        frag.appendChild(btn);
      });
      list.appendChild(frag);
    }

    function jump(el) {
      overlay.hidden = true;
      if (!el) return;
      try { el.scrollIntoView({ behavior: "smooth", block: "center" }); } catch (e) { el.scrollIntoView(); }
      el.classList.remove("flash");
      void el.offsetWidth;
      el.classList.add("flash");
      setTimeout(function () { el.classList.remove("flash"); }, 1700);
    }

    function open() {
      overlay.hidden = false;
      buildIndex();
      input.value = "";
      render("");
      setTimeout(function () { try { input.focus(); } catch (e) {} }, 20);
    }
    function close() {
      overlay.hidden = true;
      input.blur();
    }
    function setActive(n) {
      var items = list.querySelectorAll(".sr-item");
      if (!items.length) return;
      if (n < 0) n = items.length - 1;
      if (n >= items.length) n = 0;
      active = n;
      for (var i = 0; i < items.length; i++) items[i].classList.toggle("active", i === n);
      items[n].scrollIntoView({ block: "nearest" });
    }

    on(byId("search-btn"), "click", open);
    on(byId("search-close"), "click", close);
    on(overlay, "click", function (e) { if (e.target === overlay) close(); });
    on(input, "input", function () { render(norm(input.value)); });
    on(input, "keydown", function (e) {
      if (e.key === "ArrowDown") { e.preventDefault(); setActive(active + 1); }
      else if (e.key === "ArrowUp") { e.preventDefault(); setActive(active - 1); }
      else if (e.key === "Enter") {
        e.preventDefault();
        var target = active >= 0 ? hits[active] : hits[0];
        if (target) jump(target.el);
      } else if (e.key === "Escape") { close(); }
    });
    on(list, "click", function (e) {
      var item = e.target;
      while (item && item !== list && !item.getAttribute("data-idx")) item = item.parentNode;
      if (!item || item === list) return;
      var idx = parseInt(item.getAttribute("data-idx"), 10);
      if (!isNaN(idx) && hits[idx]) jump(hits[idx].el);
    });
    on(doc, "keydown", function (e) {
      if (e.key === "Escape" && !overlay.hidden) close();
      if (e.key === "/" && overlay.hidden && !/^(INPUT|TEXTAREA|SELECT)$/.test((e.target && e.target.tagName) || "")) {
        e.preventDefault();
        open();
      }
    });
  });

  /* ---------------- 打印：板块自选 ---------------- */
  safe(function () {
    var menu = byId("print-menu");
    if (!menu) return;
    var units = PAGE.printUnits || [];
    var key = "kt2:print:" + (PAGE.kind || "site") + ":" + (PAGE.slug || "site");
    var boxes = byId("print-opts");
    var all = byId("print-all");
    var none = byId("print-none");
    var go = byId("print-go");
    var openBtn = byId("print-btn");
    var closeBtn = byId("print-close");
    var sel = null;

    function defaults() {
      return units.filter(function (u) { return !u.empty; }).map(function (u) { return u.id; });
    }
    function load() {
      try {
        var raw = localStorage.getItem(key);
        if (raw == null) return defaults();
        var arr = JSON.parse(raw);
        if (!Array.isArray(arr)) return defaults();
        var ok = {};
        arr.forEach(function (id) { ok[id] = true; });
        return units.filter(function (u) { return ok[u.id] && !u.empty; }).map(function (u) { return u.id; });
      } catch (e) { return defaults(); }
    }
    function save() { try { localStorage.setItem(key, JSON.stringify(sel)); } catch (e) {} }

    function apply() {
      var byIdMap = {};
      units.forEach(function (u) {
        var show = sel.indexOf(u.id) >= 0 && !u.empty;
        byIdMap[u.id] = show;
        u.ids.forEach(function (secId) {
          var el = byId(secId);
          if (el) el.classList.toggle("print-skip", !show);
        });
      });
      var secs = slice(doc.querySelectorAll("main section[data-sec]"));
      var first = null;
      for (var i = 0; i < secs.length; i++) {
        secs[i].classList.remove("print-first");
        if (!first && !secs[i].classList.contains("print-skip")) first = secs[i];
      }
      if (first) first.classList.add("print-first");
      var scope = byId("ph-scope");
      if (scope) {
        var labels = units.filter(function (u) { return !u.empty && sel.indexOf(u.id) >= 0; }).map(function (u) { return u.label; });
        scope.textContent = labels.length ? labels.join("、") : "无（请在打印菜单中选择板块）";
      }
    }

    function renderMenu() {
      if (!boxes) return;
      var html = "";
      units.forEach(function (u, i) {
        var checked = !u.empty && sel.indexOf(u.id) >= 0;
        html += '<label class="print-opt' + (u.empty ? " disabled" : "") + '">' +
          '<input type="checkbox" data-print="' + esc(u.id) + '"' + (checked ? " checked" : "") + (u.empty ? " disabled" : "") + ">" +
          '<span class="po-label"><span class="po-num">' + esc(u.num || ("0" + (i + 1))) + "</span>" + esc(u.label) + "</span>" +
          (u.empty ? '<span class="po-empty">（本页无内容）</span>' : "") +
          "</label>";
      });
      boxes.innerHTML = html;
      slice(boxes.querySelectorAll("input[data-print]")).forEach(function (cb) {
        on(cb, "change", function () {
          var id = cb.getAttribute("data-print");
          if (cb.checked) { if (sel.indexOf(id) < 0) sel.push(id); }
          else { sel = sel.filter(function (x) { return x !== id; }); }
          save();
        });
      });
    }

    function open() { sel = load(); renderMenu(); applyPrintOrientation(currentOrient); menu.hidden = false; }
    function close() { menu.hidden = true; }
    sel = load();
    renderMenu();
    on(byId("orient-portrait"), "change", function () {
      if (this.checked) { applyPrintOrientation("portrait"); lsSet(ORIENT_KEY, "portrait"); }
    });
    on(byId("orient-landscape"), "change", function () {
      if (this.checked) { applyPrintOrientation("landscape"); lsSet(ORIENT_KEY, "landscape"); }
    });

    on(openBtn, "click", open);
    on(closeBtn, "click", close);
    on(menu, "click", function (e) { if (e.target === menu) close(); });
    on(all, "click", function () { sel = defaults(); save(); renderMenu(); });
    on(none, "click", function () { sel = []; save(); renderMenu(); });
    on(go, "click", function () {
      applyPrintOrientation(currentOrient);
      apply();
      close();
      setTimeout(function () { try { window.print(); } catch (e) {} }, 60);
    });
    on(window, "beforeprint", function () {
      applyPrintOrientation(currentOrient);
      apply();
    });
    on(doc, "keydown", function (e) { if (e.key === "Escape" && !menu.hidden) close(); });
  });

  /* ---------------- 比赛记录表：localStorage 持久化 ---------------- */
  safe(function () {
    var sec = byId("sec-record");
    if (!sec) return;
    var key = "kt2:record:" + (PAGE.slug || "team");
    var inputs = slice(sec.querySelectorAll("input[data-rec]"));
    if (!inputs.length) return;
    var state = {};
    try { state = JSON.parse(localStorage.getItem(key) || "{}") || {}; } catch (e) { state = {}; }
    inputs.forEach(function (el) {
      var k = el.getAttribute("data-rec");
      if (!(k in state)) return;
      if (el.type === "checkbox") el.checked = !!state[k];
      else el.value = state[k];
    });
    var timer = null;
    function save() {
      var out = {};
      inputs.forEach(function (el) {
        var k = el.getAttribute("data-rec");
        if (el.type === "checkbox") { if (el.checked) out[k] = 1; }
        else if (el.value !== "") { out[k] = el.value; }
      });
      try { localStorage.setItem(key, JSON.stringify(out)); } catch (e) {}
    }
    function changed() {
      if (timer) clearTimeout(timer);
      timer = setTimeout(save, 180);
    }
    sec.addEventListener("input", changed);
    sec.addEventListener("change", changed);
    var clear = byId("record-clear");
    on(clear, "click", function () {
      var ok = true;
      try { if (window.confirm) ok = window.confirm("确定清空本页的比赛记录吗？此操作不可撤销。"); } catch (e) { ok = true; }
      if (!ok) return;
      inputs.forEach(function (el) {
        if (el.type === "checkbox") el.checked = false;
        else el.value = "";
      });
      lsDel(key);
    });
  });

  /* ---------------- 图片放大 ---------------- */
  safe(function () {
    var lb = byId("lightbox");
    if (!lb) return;
    var img = lb.querySelector("img");
    var box = lb.querySelector(".lb-box");
    function close() { lb.hidden = true; if (img) img.removeAttribute("src"); }
    on(doc, "click", function (e) {
      var t = e.target;
      if (t && t.tagName === "IMG" && t.getAttribute("data-zoom") !== null && img) {
        img.src = t.currentSrc || t.src;
        img.alt = t.alt || "";
        lb.hidden = false;
      }
    });
    on(lb, "click", function (e) {
      if (e.target === lb || (e.target.classList && e.target.classList.contains("lb-close")) || e.target === box) close();
    });
    on(doc, "keydown", function (e) { if (e.key === "Escape" && !lb.hidden) close(); });
  });

  /* ---------------- 总目录筛选 ---------------- */
  safe(function () {
    var input = byId("idx-filter");
    if (!input) return;
    var cards = slice(doc.querySelectorAll("[data-team]"));
    var count = byId("idx-count");
    var empty = byId("idx-empty");
    function apply() {
      var q = lower(input.value);
      var n = 0;
      cards.forEach(function (card) {
        var ok = !q || lower(card.getAttribute("data-text") || "").indexOf(q) >= 0;
        card.classList.toggle("hide", !ok);
        if (ok) n++;
      });
      if (count) count.textContent = n + " 支";
      if (empty) empty.style.display = n ? "none" : "";
    }
    on(input, "input", apply);
    apply();
  });

})();
