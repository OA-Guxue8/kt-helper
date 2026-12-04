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

  /* ---------------- 字号（滑条，12–22px） ---------------- */
  var FONT_SIZE_KEY = "kt2:font-size";
  var FONT_MIN = 12, FONT_MAX = 22, FONT_DEFAULT = 16;

  function clampFont(v) { return Math.min(FONT_MAX, Math.max(FONT_MIN, parseFloat(v) || FONT_DEFAULT)); }

  function applyFont(px) {
    px = clampFont(px);
    root.style.setProperty("--ts", px + "px");
    var slider = byId("font-slider");
    if (slider) {
      slider.value = String(px);
      var pct = ((px - FONT_MIN) / (FONT_MAX - FONT_MIN) * 100).toFixed(1) + "%";
      slider.style.setProperty("--pct", pct);
    }
    var label = byId("font-sz-label");
    if (label) label.textContent = px + "px";
  }

  safe(function () {
    applyTheme(lsGet("kt2:theme", "auto"));
    applyFont(parseFloat(lsGet(FONT_SIZE_KEY, String(FONT_DEFAULT))) || FONT_DEFAULT);
    on(byId("theme-btn"), "click", function () {
      var cur = root.getAttribute("data-theme") || "auto";
      var next = THEMES[(THEMES.indexOf(cur) + 1) % THEMES.length];
      applyTheme(next);
      lsSet("kt2:theme", next);
    });
    var slider = byId("font-slider");
    function commit(v) {
      v = clampFont(v);
      applyFont(v);
      lsSet(FONT_SIZE_KEY, String(v));
    }
    if (slider) {
      on(slider, "input", function () { commit(parseFloat(slider.value)); });
    }
    function stepButton(id, delta) {
      on(byId(id), "click", function () { commit(Number(slider.value) + delta); });
    }
    stepButton("font-minus", -0.5);
    stepButton("font-plus", 0.5);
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
      // 编队板块：没有勾选任何内容时不打印摘要页（避免只印出一行"尚未选择"的稀疏页）
      var builderSec = byId("sec-builder");
      if (builderSec) {
        var picked = doc.querySelectorAll("#builder .b-op-check:checked, #builder .b-eq:checked").length;
        if (!picked) builderSec.classList.add("print-skip");
      }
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

  /* ---------------- 关键词悬浮查询（glossary） ----------------
     仅标注词条库里真实存在的词（最长匹配，宁少勿错）；桌面悬停 / 手机点按浮层显示
     词条 + 完整条文逐字 + 来源；浮层内词条可继续点（层层套）。打印时退化为普通文本。 */
  safe(function () {
    var terms = window.KT_GLOSSARY;
    if (!Array.isArray(terms) || !terms.length) return;
    var main = byId("main");
    var host = byId("kw-windows");
    var template = byId("kw-pop-template");
    if (!main || !host || !template) return;

    var byIdMap = {};
    var entries = [];
    terms.forEach(function (t) {
      if (!t || !t.term || !t.full) return;
      byIdMap[t.id || t.term] = t;
      var labels = [t.term].concat(t.aliases || []);
      labels.forEach(function (label) {
        label = String(label || "").trim();
        if (!label) return;
        entries.push({ label: label, term: t });
      });
    });
    if (!entries.length) return;
    entries.sort(function (a, b) { return b.label.length - a.label.length; });
    var firstChar = {};
    entries.forEach(function (e) {
      var c = e.label.charAt(0);
      (firstChar[c] = firstChar[c] || []).push(e);
    });

    var SKIP_SEL = "#sec-builder,.overlay,.mast,.nav,.foot,#print-head,#print-foot,script,style,textarea,input,button,select,option,a,.kw,.op-idx,.item-idx,.sec-num,.item-page,.sec-page,.builder,.sr-item";

    function buildSegments(text, usedPriority) {
      var segs = [], last = 0, i = 0, n = text.length;
      while (i < n) {
        var found = null;
        var cand = firstChar[text.charAt(i)];
        if (cand) {
          for (var k = 0; k < cand.length; k++) {
            var label = cand[k].label;
            if (i + label.length <= n && text.substr(i, label.length) === label) {
              var term = cand[k].term;
              // priority=1 的通用词条：每个板块只标第一次出现
              if (term.priority === 1 && usedPriority && usedPriority[term.id || term.term]) continue;
              found = cand[k];
              break;
            }
          }
        }
        if (found) {
          if (i > last) segs.push({ text: text.slice(last, i) });
          segs.push({ kw: found, text: found.label });
          last = i + found.label.length;
          i = last;
        } else {
          i++;
        }
      }
      if (last < n) segs.push({ text: text.slice(last) });
      return segs;
    }

    function markRoot(rootEl, extraSkip, usedPriority) {
      var walker = doc.createTreeWalker(rootEl, NodeFilter.SHOW_TEXT, {
        acceptNode: function (node) {
          var parent = node.parentElement;
          if (!parent) return NodeFilter.FILTER_REJECT;
          if (extraSkip && parent.closest(extraSkip)) return NodeFilter.FILTER_REJECT;
          if (parent.closest(SKIP_SEL)) return NodeFilter.FILTER_REJECT;
          return node.nodeValue && node.nodeValue.trim() ? NodeFilter.FILTER_ACCEPT : NodeFilter.FILTER_REJECT;
        }
      });
      var nodes = [];
      while (walker.nextNode()) nodes.push(walker.currentNode);
      nodes.forEach(function (node) {
        var segs = buildSegments(node.nodeValue, usedPriority);
        var has = false;
        for (var i = 0; i < segs.length; i++) if (segs[i].kw) { has = true; break; }
        if (!has) return;
        var frag = doc.createDocumentFragment();
        segs.forEach(function (seg) {
          if (!seg.kw) { frag.appendChild(doc.createTextNode(seg.text)); return; }
          var term = seg.kw.term;
          if (term.priority === 1 && usedPriority) usedPriority[term.id || term.term] = true;
          var span = doc.createElement(rootEl.classList.contains("kw-pop-full") ? "button" : "span");
          if (span.tagName === "BUTTON") span.type = "button";
          span.className = "kw";
          span.setAttribute("data-kw", term.id || term.term);
          span.setAttribute("data-term", term.term);
          span.setAttribute("role", "button");
          span.setAttribute("tabindex", "0");
          span.setAttribute("aria-label", "关键词：" + term.term);
          span.textContent = seg.text;
          frag.appendChild(span);
        });
        node.parentNode.replaceChild(frag, node);
      });
    }

    slice(main.querySelectorAll("section[data-sec]")).forEach(function (section) {
      // 服务端已按"每节第一次"标好 priority=1 的词；这里继承其已用集合，避免重复标记
      var used = {};
      slice(section.querySelectorAll(".kw[data-kw]")).forEach(function (el) {
        var t = byIdMap[el.getAttribute("data-kw")];
        if (t && t.priority === 1) used[t.id || t.term] = true;
      });
      markRoot(section, null, used);
      // 保底：某个板块一个词都没标出来时（词条都命中了 priority 已用集合），放开限制再标一次
      if (!section.querySelector(".kw")) markRoot(section, null, {});
    });

    var preview = null, hoverTimer, hideTimer, layer = 0;
    var windows = new Map(); // term id -> {pop, anchor}

    function place(pop, x, y) {
      pop.style.left = Math.max(8, Math.min(x, root.clientWidth - pop.offsetWidth - 8)) + "px";
      pop.style.top = Math.max(8, Math.min(y, window.innerHeight - pop.offsetHeight - 8)) + "px";
    }
    function close(pop, restoreFocus) {
      var anchor = windows.get(pop.dataset.kwId).anchor;
      if (preview === pop) preview = null;
      windows.delete(pop.dataset.kwId);
      pop.remove();
      if (restoreFocus && anchor.isConnected) anchor.focus({preventScroll:true});
    }
    function keep(pop) {
      if (preview === pop) preview = null;
      pop.setAttribute("data-pinned", "");
      pop.querySelector(".kw-pop-pin").hidden = true;
    }
    function scheduleHide() {
      clearTimeout(hideTimer);
      hideTimer = setTimeout(function () {
        if (preview && !preview.contains(doc.activeElement)) close(preview);
      }, 260);
    }
    function makeWindow(term, kw, parent) {
      var pop = template.content.firstElementChild.cloneNode(true);
      pop.dataset.kwId = kw.dataset.kw;
      pop.setAttribute("aria-label", term.term);
      pop.querySelector(".kw-pop-term").textContent = term.term;
      var full = pop.querySelector(".kw-pop-full");
      full.textContent = term.full;
      markRoot(full, null, null);
      var source = pop.querySelector(".kw-pop-source"), src = term.source || {};
      var parts = [];
      if (src.file) parts.push("《" + src.file + "》");
      if (src.page != null) parts.push("p." + src.page);
      if (parts.length) { source.hidden = false; source.textContent = "来源：" + parts.join(" "); }
      host.appendChild(pop);
      windows.set(kw.dataset.kw, {pop:pop, anchor:kw});
      var r = (parent || kw).getBoundingClientRect();
      var x = r.left, y = r.bottom + 8;
      if (parent) {
        x = r.left + 24;
        if (r.right + pop.offsetWidth + 16 <= root.clientWidth) x = r.right + 8;
        else if (r.left >= pop.offsetWidth + 16) x = r.left - pop.offsetWidth - 8;
        y = r.top + 40;
        if (y + pop.offsetHeight > window.innerHeight - 8) y = r.top - 40;
      } else if (y + pop.offsetHeight > window.innerHeight - 8) y = r.top - pop.offsetHeight - 8;
      place(pop, x, y);
      preview = pop;
      return pop;
    }
    function open(kw, persistent) {
      var id = kw.dataset.kw, term = byIdMap[id];
      if (!term) return;
      clearTimeout(hoverTimer);
      clearTimeout(hideTimer);
      var parent = kw.closest(".kw-pop");
      if (parent) keep(parent);
      if (preview && preview.dataset.kwId !== id) close(preview);
      var entry = windows.get(id);
      var pop = entry ? entry.pop : makeWindow(term, kw, parent);
      if (persistent) { keep(pop); pop.focus({preventScroll:true}); }
      pop.style.zIndex = ++layer;
    }
    function activate(e) {
      var kw = e.target.closest(".kw");
      if (!kw || !(main.contains(kw) || host.contains(kw))) return;
      e.preventDefault();
      open(kw, true);
    }
    on(doc, "click", activate);
    on(doc, "keydown", function (e) {
      if (e.key === "Enter" || e.key === " ") activate(e);
      if (e.key !== "Escape" || doc.querySelector(".overlay:not([hidden])")) return;
      clearTimeout(hoverTimer);
      var top = null;
      windows.forEach(function (entry) {
        if (!top || +entry.pop.style.zIndex > +top.style.zIndex) top = entry.pop;
      });
      if (top) close(top, top.contains(doc.activeElement));
    });
    // 仅正文的鼠标进入触发预览，释义内只响应明确激活。
    on(main, "pointerover", function (e) {
      var kw = e.target.closest(".kw");
      if (e.pointerType !== "mouse" || !kw || kw.contains(e.relatedTarget)) return;
      clearTimeout(hideTimer);
      clearTimeout(hoverTimer);
      hoverTimer = setTimeout(function () { open(kw, false); }, 140);
    });
    on(main, "pointerout", function (e) {
      if (!e.target.closest(".kw")) return;
      clearTimeout(hoverTimer);
      scheduleHide();
    });
    on(host, "pointerover", function (e) { if (preview && preview.contains(e.target)) clearTimeout(hideTimer); });
    on(host, "pointerout", function (e) { if (preview && !preview.contains(e.relatedTarget)) scheduleHide(); });
    on(host, "click", function (e) {
      var pop = e.target.closest(".kw-pop");
      if (e.target.closest(".kw-pop-close")) close(pop, true);
      if (e.target.closest(".kw-pop-pin")) { keep(pop); pop.focus({preventScroll:true}); }
    });
    on(host, "focusin", function (e) { e.target.closest(".kw-pop").style.zIndex = ++layer; });
    // 可滚动的固定窗在部分触屏浏览器上会吞掉合成 click。
    // 只在同一个按钮上短距离点按时激活；滑动和多指操作仍归浏览器。
    var tap = null;
    on(host, "touchstart", function (e) {
      var button = e.target.closest("button"), t = e.changedTouches[0];
      tap = button && e.touches.length === 1 ? {button:button, x:t.clientX, y:t.clientY} : null;
    }, {passive:true});
    on(host, "touchmove", function (e) {
      var t = e.changedTouches[0];
      if (tap && Math.hypot(t.clientX - tap.x, t.clientY - tap.y) > 8) tap = null;
    }, {passive:true});
    on(host, "touchcancel", function () { tap = null; });
    on(host, "touchend", function (e) {
      var candidate = tap;
      tap = null;
      if (!candidate || e.touches.length || !e.cancelable) return;
      var t = e.changedTouches[0];
      if (!candidate.button.contains(doc.elementFromPoint(t.clientX, t.clientY))) return;
      e.preventDefault();
      candidate.button.click();
    }, {passive:false});
    var drag = null;
    on(host, "pointerdown", function (e) {
      var pop = e.target.closest(".kw-pop");
      if (!pop || e.button !== 0 || !e.isPrimary) return;
      if (+pop.style.zIndex !== layer) pop.style.zIndex = ++layer;
      var head = e.target.closest(".kw-pop-head");
      if (!head || e.target.closest("button")) return;
      keep(pop);
      var r = pop.getBoundingClientRect();
      drag = {pop:pop, id:e.pointerId, dx:e.clientX-r.left, dy:e.clientY-r.top};
      head.setPointerCapture(e.pointerId);
    });
    on(host, "pointermove", function (e) {
      if (drag && drag.id === e.pointerId) place(drag.pop, e.clientX-drag.dx, e.clientY-drag.dy);
    });
    on(host, "lostpointercapture", function (e) { if (drag && drag.id === e.pointerId) drag = null; });
    on(window, "resize", function () {
      windows.forEach(function (entry) {
        var r = entry.pop.getBoundingClientRect();
        place(entry.pop, r.left, r.top);
      });
    });
  });

  /* ---------------- 编队（builder） ----------------
     全部名字/选项来自 builder.json；状态存 localStorage；支持满编提示、复制摘要、清空。
     打印时只输出摘要（#builder-print），不打印勾选控件。 */
  safe(function () {
    var root = byId("builder");
    if (!root) return;
    var slug = root.getAttribute("data-slug") || PAGE.slug || "team";
    var key = "kt2:builder:" + slug;
    var leadersNeed = parseInt(root.getAttribute("data-leaders") || "0", 10);
    var troopersNeed = parseInt(root.getAttribute("data-troopers") || "0", 10);
    if (isNaN(leadersNeed)) leadersNeed = 0;
    if (isNaN(troopersNeed)) troopersNeed = 0;
    var checks = slice(root.querySelectorAll(".b-op-check"));
    var eqChips = slice(root.querySelectorAll(".b-eq"));
    var countL = byId("b-count-leaders");
    var countT = byId("b-count-troopers");
    var fullBadge = byId("b-full");
    var summaryEl = byId("builder-summary");
    var printEl = byId("builder-print");
    var toastEl = byId("builder-toast");
    var toastTimer = null;

    function toast(msg) {
      if (!toastEl) return;
      toastEl.textContent = msg;
      clearTimeout(toastTimer);
      toastTimer = setTimeout(function () { if (toastEl) toastEl.textContent = ""; }, 2200);
    }
    function teamName() {
      var h = doc.querySelector(".team-name");
      return h ? norm(h.textContent) : "编队";
    }
    function roles() {
      var leaders = [], troopers = [];
      checks.forEach(function (cb) {
        if (!cb.checked) return;
        if (cb.getAttribute("data-role") === "leader") leaders.push(cb.getAttribute("data-op-name"));
        else troopers.push(cb.getAttribute("data-op-name"));
      });
      return { leaders: leaders, troopers: troopers };
    }
    function opTile(name) {
      var list = root.querySelectorAll(".b-op");
      for (var i = 0; i < list.length; i++) {
        if (list[i].getAttribute("data-op-name") === name) return list[i];
      }
      return null;
    }
    function tileOptions(name) {
      var tile = opTile(name);
      if (!tile) return [];
      var out = [];
      slice(tile.querySelectorAll(".b-group")).forEach(function (g) {
        var legend = g.querySelector("legend");
        var checked = g.querySelector("input:checked");
        if (checked) out.push({ label: legend ? legend.textContent.trim() : "", value: checked.parentNode.textContent.trim() });
      });
      slice(tile.querySelectorAll(".b-fixed")).forEach(function (f) {
        var labelEl = f.querySelector(".b-group-label");
        var itemsEl = f.querySelector(".b-fixed-items");
        out.push({ label: labelEl ? labelEl.textContent.trim() : "", value: itemsEl ? itemsEl.textContent.trim() : "" });
      });
      return out;
    }
    function equipment(kind) {
      return eqChips.filter(function (cb) {
        return cb.checked && cb.getAttribute("data-kind") === kind;
      }).map(function (cb) { return cb.value; });
    }
    function save() {
      var r = roles();
      var picks = {};
      checks.forEach(function (cb) {
        if (!cb.checked) return;
        var name = cb.getAttribute("data-op-name");
        var tile = opTile(name);
        if (!tile) return;
        slice(tile.querySelectorAll(".b-group")).forEach(function (g) {
          var checked = g.querySelector("input:checked");
          if (checked) picks[name + ":" + g.getAttribute("data-group")] = checked.value;
        });
      });
      var state = { leaders: r.leaders, troopers: r.troopers, picks: picks,
        equipment: { faction: equipment("faction"), common: equipment("common") } };
      try { localStorage.setItem(key, JSON.stringify(state)); } catch (e) {}
    }
    function load() {
      try {
        var state = JSON.parse(localStorage.getItem(key) || "null");
        if (!state || typeof state !== "object") return;
        (state.leaders || []).concat(state.troopers || []).forEach(function (name) {
          checks.forEach(function (cb) {
            if (cb.getAttribute("data-op-name") === name) cb.checked = true;
          });
        });
        checks.forEach(function (cb) {
          var name = cb.getAttribute("data-op-name");
          if (!cb.checked) return;
          var tile = opTile(name);
          if (!tile) return;
          slice(tile.querySelectorAll(".b-group")).forEach(function (g) {
            var idx = g.getAttribute("data-group");
            var val = (state.picks || {})[name + ":" + idx];
            if (val == null) return;
            var radio = g.querySelector('input[value="' + String(val).replace(/"/g, '\\"') + '"]');
            if (radio) radio.checked = true;
          });
        });
        eqChips.forEach(function (cb) {
          var arr = (state.equipment || {})[cb.getAttribute("data-kind")] || [];
          cb.checked = arr.indexOf(cb.value) >= 0;
        });
      } catch (e) {}
    }

    function renderSummary() {
      var r = roles();
      var leaderNames = r.leaders, trooperNames = r.troopers;
      var countsText = "领袖 " + leaderNames.length + "/" + leadersNeed + " · 队员 " + trooperNames.length + "/" + troopersNeed;
      var full = (leaderNames.length >= leadersNeed && trooperNames.length >= troopersNeed);
      if (countL) countL.textContent = String(leaderNames.length);
      if (countT) countT.textContent = String(trooperNames.length);
      if (fullBadge) fullBadge.hidden = !full;

      // 屏幕摘要
      if (summaryEl) {
        var html = "";
        if (!leaderNames.length && !trooperNames.length) {
          html = '<div class="bs-empty">尚未选择特工。左侧勾选领袖与队员后，这里会列出编队。</div>';
        } else {
          html += '<div class="bs-sec">领袖 ' + leaderNames.length + "/" + leadersNeed + "</div>";
          leaderNames.forEach(function (name) { html += summaryLine(name); });
          html += '<div class="bs-sec">队员 ' + trooperNames.length + "/" + troopersNeed + "</div>";
          trooperNames.forEach(function (name) { html += summaryLine(name); });
        }
        var fac = equipment("faction"), com = equipment("common");
        if (fac.length) {
          html += '<div class="bs-sec">阵营装备</div>';
          html += '<div class="bs-line">' + esc(fac.join("、")) + "</div>";
        }
        if (com.length) {
          html += '<div class="bs-sec">通用装备</div>';
          html += '<div class="bs-line">' + esc(com.join("、")) + "</div>";
        }
        summaryEl.innerHTML = html;
      }
      // 打印摘要（只在打印时显示）
      if (printEl) {
        var ph = '<div class="bp-title">' + esc(teamName()) + " · 编队</div>";
        if (!leaderNames.length && !trooperNames.length) {
          ph += '<div class="bp-empty">（尚未选择；在页面上勾选后打印）</div>';
        } else {
          ph += '<div class="bp-sec">领袖 ' + leaderNames.length + "/" + leadersNeed + "</div>";
          leaderNames.forEach(function (name) { ph += printLines(name); });
          ph += '<div class="bp-sec">队员 ' + trooperNames.length + "/" + troopersNeed + "</div>";
          trooperNames.forEach(function (name) { ph += printLines(name); });
          var fac2 = equipment("faction"), com2 = equipment("common");
          if (fac2.length) ph += '<div class="bp-sec">阵营装备</div><div class="bp-line">' + esc(fac2.join("、")) + "</div>";
          if (com2.length) ph += '<div class="bp-sec">通用装备</div><div class="bp-line">' + esc(com2.join("、")) + "</div>";
        }
        printEl.innerHTML = ph;
      }
      var r2 = roles();
      checks.forEach(function (cb) {
        var role = cb.getAttribute("data-role");
        var need = role === "leader" ? leadersNeed : troopersNeed;
        var count = role === "leader" ? r2.leaders.length : r2.troopers.length;
        if (!cb.checked && count >= need) cb.disabled = true;
        else cb.disabled = false;
        var tile = opTile(cb.getAttribute("data-op-name"));
        if (tile) tile.classList.toggle("is-selected", cb.checked);
      });
      save();
    }
    function summaryLine(name) {
      var opts = tileOptions(name);
      var line = '<div class="bs-line"><b>' + esc(name) + "</b>";
      opts.forEach(function (o) {
        line += '<span class="bs-opt">' + esc((o.label ? o.label + "：" : "") + o.value) + "</span>";
      });
      return line + "</div>";
    }
    function printLines(name) {
      var opts = tileOptions(name);
      var line = '<div class="bp-line">' + esc(name) + "</div>";
      opts.forEach(function (o) {
        line += '<div class="bp-line" style="padding-left:4mm">· ' + esc((o.label ? o.label + "：" : "") + o.value) + "</div>";
      });
      return line;
    }

    checks.forEach(function (cb) {
      on(cb, "change", function () {
        var role = cb.getAttribute("data-role");
        var r = roles();
        if (cb.checked) {
          var need = role === "leader" ? leadersNeed : troopersNeed;
          var count = role === "leader" ? r.leaders.length : r.troopers.length;
          if (count > need) {
            cb.checked = false;
            toast(role === "leader" ? "领袖名额已满（" + need + " 名）" : "队员名额已满（" + need + " 名）");
          } else if (role === "leader" && need === 1) {
            // 一个领袖名额：选中即替换其它领袖
            checks.forEach(function (other) {
              if (other !== cb && other.getAttribute("data-role") === "leader") other.checked = false;
            });
          }
        }
        renderSummary();
      });
    });
    var optionRadios = slice(root.querySelectorAll(".b-pick"));
    optionRadios.forEach(function (radio) { on(radio, "change", renderSummary); });
    eqChips.forEach(function (cb) { on(cb, "change", renderSummary); });

    on(byId("builder-clear"), "click", function () {
      checks.forEach(function (cb) { cb.checked = false; });
      optionRadios.forEach(function (radio) { radio.checked = false; });
      eqChips.forEach(function (cb) { cb.checked = false; });
      lsDel(key);
      renderSummary();
      toast("已清空编队");
    });
    on(byId("builder-copy"), "click", function () {
      var r = roles();
      var lines = ["【" + teamName() + " · 编队】"];
      lines.push("领袖 " + r.leaders.length + "/" + leadersNeed + "：" + (r.leaders.length ? "" : "（未选）"));
      r.leaders.forEach(function (name) {
        lines.push("  " + name);
        tileOptions(name).forEach(function (o) { lines.push("    · " + (o.label ? o.label + "：" : "") + o.value); });
      });
      lines.push("队员 " + r.troopers.length + "/" + troopersNeed + "：" + (r.troopers.length ? "" : "（未选）"));
      r.troopers.forEach(function (name) {
        lines.push("  " + name);
        tileOptions(name).forEach(function (o) { lines.push("    · " + (o.label ? o.label + "：" : "") + o.value); });
      });
      var fac = equipment("faction"), com = equipment("common");
      if (fac.length) lines.push("阵营装备：" + fac.join("、"));
      if (com.length) lines.push("通用装备：" + com.join("、"));
      var text = lines.join("\n");
      try {
        if (navigator.clipboard && navigator.clipboard.writeText) {
          navigator.clipboard.writeText(text).then(function () { toast("已复制编队摘要"); }, function () { fallbackCopy(text); });
        } else {
          fallbackCopy(text);
        }
      } catch (e) { fallbackCopy(text); }
    });
    function fallbackCopy(text) {
      var ok = false;
      try {
        var ta = doc.createElement("textarea");
        ta.value = text;
        ta.style.position = "fixed";
        ta.style.opacity = "0";
        doc.body.appendChild(ta);
        ta.select();
        ok = doc.execCommand("copy");
        doc.body.removeChild(ta);
      } catch (e) { ok = false; }
      if (ok) { toast("已复制编队摘要"); return; }
      // 剪贴板被浏览器拒绝时的兜底：弹出已选中的摘要文本框，用户 Ctrl+C 即可
      try {
        var box = doc.createElement("textarea");
        box.className = "copy-fallback-text";
        box.value = text;
        box.setAttribute("aria-label", "编队摘要（已选中，可复制）");
        doc.body.appendChild(box);
        box.focus();
        box.select();
        var tip = doc.createElement("div");
        tip.className = "copy-fallback-tip";
        tip.textContent = "浏览器未授权剪贴板：摘要已选中，请按 Ctrl+C 复制（Esc 关闭）";
        doc.body.appendChild(tip);
        var close = function () {
          try { box.remove(); tip.remove(); } catch (e) {}
          doc.removeEventListener("keydown", onKey);
        };
        var onKey = function (e) { if (e.key === "Escape") close(); };
        doc.addEventListener("keydown", onKey);
        toast("已选中摘要，请按 Ctrl+C 复制");
      } catch (e) {
        toast("复制失败，请手动选择文本");
      }
    }
    load();
    renderSummary();
    on(window, "beforeprint", renderSummary);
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