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

  /* 首屏加载进度由 template/loader.js 在 body 开头接管（要尽早跑，不能等本文件到齐）。 */

  /** 由折叠模块实现：展开任意折叠容器（搜索跳转/深链/规则链接共用）。 */
  var revealTarget = function () { return true; };
  function dispatchOpenOp(opId, scroll) {
    try {
      doc.dispatchEvent(new CustomEvent("kt:open-op", { detail: { id: opId, scroll: scroll !== false } }));
    } catch (e) {}
  }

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

  /* ---------------- 折叠：板块 / 规则组 / 条目 / 特工卡 ----------------
     每次进入小队页，所有顶层板块（包括概览）一律收起，不记忆、不恢复上次展开状态。
     只有用户当次主动点板块头、导航、搜索或深链时才展开对应板块。
     没有 JS 时内容全部可见；.kt-js 由 <head> 提前加在 html 上。 */
  safe(function () {
    var sections = slice(doc.querySelectorAll("main section.sec[data-sec]"));
    if (!sections.length) return;
    var foldRoot = byId("nav-fold");
    function isOpen(sec) { return !sec.classList.contains("is-folded"); }

    function setToggle(sec, open) {
      sec.classList.toggle("is-folded", !open);
      var btn = sec.querySelector(".sec-toggle");
      if (!btn) return;
      btn.setAttribute("aria-expanded", open ? "true" : "false");
      var label = btn.querySelector(".sec-toggle-label");
      if (label) label.textContent = open ? "收起" : "展开";
    }
    /* 进入页面一律全收：不读取旧折叠缓存，也不写回。 */
    sections.forEach(function (sec) { setToggle(sec, false); });

    function updateFoldButton() {
      if (!foldRoot) return;
      var anyOpen = sections.some(isOpen);
      foldRoot.setAttribute("aria-label", anyOpen ? "收起全部板块" : "展开全部板块");
      foldRoot.setAttribute("title", anyOpen ? "收起全部板块" : "展开全部板块");
      foldRoot.setAttribute("aria-expanded", anyOpen ? "true" : "false");
      var label = foldRoot.querySelector(".nav-fold-label");
      if (label) label.textContent = anyOpen ? "收起" : "展开";
      foldRoot.classList.toggle("is-open", anyOpen);
    }
    function updateNavHeight() {
      var nav = byId("nav");
      if (nav) doc.documentElement.style.setProperty("--nav-h", Math.round(nav.offsetHeight) + "px");
    }

    function toggleSection(sec) {
      setToggle(sec, !isOpen(sec));
      updateFoldButton();
    }
    function openSection(sec, scroll) {
      setToggle(sec, true);
      updateFoldButton();
      if (scroll) {
        try { sec.scrollIntoView({ behavior: "smooth", block: "start" }); } catch (e) { sec.scrollIntoView(); }
      }
    }

    sections.forEach(function (sec) {
      var head = sec.querySelector(".sec-head");
      if (head) {
        on(head, "click", function (e) {
          if (e.target.closest("a,button,.kw")) return;
          toggleSection(sec);
        });
      }
      var btn = sec.querySelector(".sec-toggle");
      on(btn, "click", function (e) {
        e.preventDefault();
        e.stopPropagation();
        toggleSection(sec);
      });
    });
    on(foldRoot, "click", function () {
      var anyOpen = sections.some(isOpen);
      sections.forEach(function (sec) { setToggle(sec, !anyOpen); });
      updateFoldButton();
    });

    /* 规则组 / 条目折叠（.is-folded 由 JS 切换，默认展开） */
    function updateFoldBtn(box) {
      var btn = box.querySelector(".fold-btn");
      if (!btn) return;
      var folded = box.classList.contains("is-folded");
      btn.setAttribute("aria-expanded", folded ? "false" : "true");
      var label = btn.getAttribute("aria-label") || "";
      if (folded) label = label.replace(/^收起/, "展开");
      else label = label.replace(/^展开/, "收起");
      btn.setAttribute("aria-label", label);
    }
    function toggleBox(box) {
      box.classList.toggle("is-folded");
      updateFoldBtn(box);
    }
    slice(doc.querySelectorAll(".rule-group, .item")).forEach(function (box) {
      var btn = box.querySelector(".fold-btn");
      var head = box.querySelector(".rule-group-head, .item-head");
      if (!btn || !head) return;
      on(head, "click", function (e) {
        if (e.target.closest("a,button,.kw")) return;
        toggleBox(box);
      });
      on(btn, "click", function (e) {
        e.preventDefault();
        e.stopPropagation();
        toggleBox(box);
      });
    });

    /* 卡册板块：一键收起/展开本板块所有卡片（阵营规则/装备/计谋） */
    slice(doc.querySelectorAll(".codex-fold-all")).forEach(function (btn) {
      var sec = btn.closest(".sec");
      if (!sec) return;
      on(btn, "click", function (e) {
        e.preventDefault();
        e.stopPropagation();
        var boxes = slice(sec.querySelectorAll(".rule-group, .item"));
        if (!boxes.length) return;
        var anyOpen = boxes.some(function (b) { return !b.classList.contains("is-folded"); });
        boxes.forEach(function (b) { b.classList.toggle("is-folded", anyOpen); updateFoldBtn(b); });
        btn.textContent = anyOpen ? "展开卡片" : "收起卡片";
        btn.setAttribute("aria-expanded", anyOpen ? "false" : "true");
      });
    });

    /* 展开任意目标的所有祖先折叠容器（搜索/深链/规则链接） */
    revealTarget = function (el) {
      if (!el) return false;
      var opBox = null;
      try { opBox = el.closest(".op"); } catch (e) { opBox = null; }
      // 原生 details（PDF 编成原文/封面说明）也要展开，否则搜索跳转会落到隐藏内容
      try {
        var det = el.closest("details");
        var guardDet = 0;
        while (det && guardDet < 8) {
          guardDet++;
          det.open = true;
          det = det.parentElement ? det.parentElement.closest("details") : null;
        }
      } catch (e) {}
      var box = el;
      try { box = el.closest(".sec, .rule-group, .item, .op"); } catch (e) { box = null; }
      var guard = 0;
      while (box && guard < 12) {
        guard++;
        if (box.classList.contains("sec")) {
          if (!isOpen(box)) { setToggle(box, true); updateFoldButton(); }
        } else if (box.classList.contains("rule-group") || box.classList.contains("item")) {
          if (box.classList.contains("is-folded")) toggleBox(box);
        }
        box = box.parentElement ? box.parentElement.closest(".sec, .rule-group, .item, .op") : null;
      }
      if (opBox) dispatchOpenOp(opBox.id, false);
      return true;
    };

    /* 导航：先展开目标板块再滚（折叠内容不可见时锚点滚动会失效） */
    slice(doc.querySelectorAll("a[data-target]")).forEach(function (a) {
      on(a, "click", function (e) {
        var sec = byId(a.getAttribute("data-target") || "");
        if (!sec) return;
        e.preventDefault();
        openSection(sec, true);
        try { history.replaceState(null, "", "#" + sec.id); } catch (err) {}
      });
    });

    function openHash() {
      var id = (location.hash || "").replace(/^#/, "");
      if (!id) return;
      var el = byId(id);
      if (!el) return;
      revealTarget(el);
      requestAnimationFrame(function () {
        try { el.scrollIntoView({ behavior: "smooth", block: "start" }); } catch (e) { el.scrollIntoView(); }
      });
    }
    on(window, "hashchange", openHash);

    /* 打印时展开封面说明等原生 details（打印后恢复） */
    var printDetails = [];
    on(window, "beforeprint", function () {
      printDetails = slice(doc.querySelectorAll("details.cover-fold, details.roster-fold")).map(function (d) {
        return { el: d, open: d.open };
      });
      printDetails.forEach(function (item) { item.el.open = true; });
    });
    on(window, "afterprint", function () {
      printDetails.forEach(function (item) { item.el.open = item.open; });
      printDetails = [];
    });

    on(window, "resize", updateNavHeight);
    updateNavHeight();
    updateFoldButton();
    if (location.hash && location.hash.length > 1) setTimeout(openHash, 60);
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
      revealTarget(el);
      requestAnimationFrame(function () {
        try { el.scrollIntoView({ behavior: "smooth", block: "center" }); } catch (e) { el.scrollIntoView(); }
        el.classList.remove("flash");
        void el.offsetWidth;
        el.classList.add("flash");
        setTimeout(function () { el.classList.remove("flash"); }, 1700);
      });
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

  /* ---------------- 打印：板块自选 + 输出目标（纸 / PDF 自适应） ----------------
     浏览器无法得知用户最终打到纸还是存 PDF，所以给两个输出目标：
       pdf   = 保留彩色标注，适合「另存为 PDF」或彩色打印；
       paper = 去掉大色块、缩小插图，适合普通纸张打印（省墨、文字保持深色）。 */
  safe(function () {
    var menu = byId("print-menu");
    if (!menu) return;
    /* 原生 details（PDF 编成原文 / 封面说明）在 HTML 里默认 open：保证无 JS 时打印/阅读内容完整；
       有 JS 时恢复成折叠，打印前 beforeprint 再自动展开。 */
    slice(doc.querySelectorAll("details.cover-fold, details.roster-fold")).forEach(function (d) {
      if (d.open) d.open = false;
    });
    var units = PAGE.printUnits || [];
    var key = "kt2:print:" + (PAGE.kind || "site") + ":" + (PAGE.slug || "site");
    var TARGET_KEY = "kt2:print-target";
    var boxes = byId("print-opts");
    var all = byId("print-all");
    var none = byId("print-none");
    var go = byId("print-go");
    var openBtn = byId("print-btn");
    var closeBtn = byId("print-close");
    var warnEl = byId("print-warn");
    var summaryEl = byId("print-summary");
    var targetHint = byId("print-target-hint");
    var sel = null;
    var currentTarget = lsGet(TARGET_KEY, "pdf") === "paper" ? "paper" : "pdf";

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

    function targetHintText() {
      return currentTarget === "paper"
        ? "打印到纸：在打印对话框里选择打印机；自动去掉大色块、缩小插图以省墨，文字保持深色可读。"
        : "保存为 PDF：在打印对话框把「目标」改为「另存为 PDF」；保留彩色标注，关键词链接在 PDF 里仍可点击。";
    }

    function updateSummary() {
      if (!summaryEl) return;
      var count = units.filter(function (u) { return !u.empty && sel.indexOf(u.id) >= 0; }).length;
      var orientTxt = currentOrient === "landscape" ? "A4 横向" : "A4 纵向";
      var targetTxt = currentTarget === "paper" ? "打印到纸（省墨）" : "保存为 PDF（彩色）";
      summaryEl.textContent = "将输出：" + orientTxt + " · " + count + " 个板块 · " + targetTxt;
      if (warnEl && count > 0) warnEl.hidden = true;
    }

    function applyPrintTarget(t) {
      currentTarget = t === "paper" ? "paper" : "pdf";
      root.setAttribute("data-print-target", currentTarget);
      var pdf = byId("target-pdf");
      var paper = byId("target-paper");
      if (pdf) pdf.checked = currentTarget === "pdf";
      if (paper) paper.checked = currentTarget === "paper";
      var pdfLabel = byId("target-pdf-label");
      var paperLabel = byId("target-paper-label");
      if (pdfLabel) pdfLabel.classList.toggle("on", currentTarget === "pdf");
      if (paperLabel) paperLabel.classList.toggle("on", currentTarget === "paper");
      if (targetHint) targetHint.textContent = targetHintText();
      updateSummary();
    }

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
      updateSummary();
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
          updateSummary();
        });
      });
      updateSummary();
    }

    function open() {
      sel = load();
      renderMenu();
      applyPrintOrientation(currentOrient);
      applyPrintTarget(currentTarget);
      if (warnEl) warnEl.hidden = true;
      updateSummary();
      menu.hidden = false;
    }
    function close() { menu.hidden = true; }
    sel = load();
    renderMenu();
    applyPrintTarget(currentTarget);
    on(byId("orient-portrait"), "change", function () {
      if (this.checked) { applyPrintOrientation("portrait"); lsSet(ORIENT_KEY, "portrait"); updateSummary(); }
    });
    on(byId("orient-landscape"), "change", function () {
      if (this.checked) { applyPrintOrientation("landscape"); lsSet(ORIENT_KEY, "landscape"); updateSummary(); }
    });
    on(byId("target-pdf"), "change", function () {
      if (this.checked) { applyPrintTarget("pdf"); lsSet(TARGET_KEY, "pdf"); }
    });
    on(byId("target-paper"), "change", function () {
      if (this.checked) { applyPrintTarget("paper"); lsSet(TARGET_KEY, "paper"); }
    });

    on(openBtn, "click", open);
    on(closeBtn, "click", close);
    on(menu, "click", function (e) { if (e.target === menu) close(); });
    on(all, "click", function () { sel = defaults(); save(); renderMenu(); });
    on(none, "click", function () { sel = []; save(); renderMenu(); });
    on(go, "click", function () {
      if (!sel.length) {
        if (warnEl) warnEl.hidden = false;
        return;
      }
      applyPrintOrientation(currentOrient);
      applyPrintTarget(currentTarget);
      apply();
      close();
      setTimeout(function () { try { window.print(); } catch (e) {} }, 60);
    });
    on(window, "beforeprint", function () {
      applyPrintOrientation(currentOrient);
      applyPrintTarget(currentTarget);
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

    var SKIP_SEL = "#sec-builder,.overlay,.mast,.nav,.foot,#print-head,#print-foot,script,style,textarea,input,button,select,option,a,.kw,.op-idx,.item-idx,.sec-num,.item-page,.sec-page,.builder,.sr-item,.op-switch,.sec-toggle,.fold-btn,.nav-fold,.builder-faction,.builder-bar";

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

  /* ---------------- 特工快速切换（手风琴 + 吸顶切换条） ----------------
     默认全部收起；点卡头/芯片展开一张，其余自动收起。切换条在特工板块内吸顶。 */
  safe(function () {
    var list = doc.querySelector(".op-list");
    if (!list) return;
    var ops = slice(list.querySelectorAll(".op"));
    if (!ops.length) return;
    var bar = byId("op-switch");
    var chipsWrap = byId("op-chips");
    var chips = slice(doc.querySelectorAll(".op-chip"));
    var prev = byId("op-prev");
    var next = byId("op-next");
    var current = -1;
    var indexById = {};
    ops.forEach(function (op, i) { indexById[op.id] = i; });

    function setHeadState(op, open) {
      var head = op.querySelector(".op-head-main");
      if (head) head.setAttribute("aria-expanded", open ? "true" : "false");
    }
    function highlight(i) {
      chips.forEach(function (chip, j) {
        var now = j === i;
        chip.setAttribute("aria-current", now ? "true" : "false");
        chip.classList.toggle("is-current", now);
      });
      if (prev) prev.disabled = i <= 0;
      if (next) next.disabled = i < 0 || i >= ops.length - 1;
      if (i >= 0 && chipsWrap && chips[i]) {
        var left = chips[i].offsetLeft - (chipsWrap.clientWidth - chips[i].offsetWidth) / 2;
        try { chipsWrap.scrollTo({ left: Math.max(0, left), behavior: "smooth" }); }
        catch (e) { chipsWrap.scrollLeft = Math.max(0, left); }
      }
    }
    function openOp(i, scroll) {
      if (i < 0 || i >= ops.length) return;
      current = i;
      ops.forEach(function (op, j) {
        var open = j === i;
        op.classList.toggle("is-folded", !open);
        setHeadState(op, open);
      });
      highlight(i);
      measureBar();
      if (scroll) {
        try { ops[i].scrollIntoView({ behavior: "smooth", block: "start" }); }
        catch (e) { ops[i].scrollIntoView(); }
      }
    }
    function closeOp(i) {
      ops[i].classList.add("is-folded");
      setHeadState(ops[i], false);
      current = -1;
      chips.forEach(function (chip) {
        chip.setAttribute("aria-current", "false");
        chip.classList.remove("is-current");
      });
      if (prev) prev.disabled = true;
      if (next) next.disabled = ops.length <= 1;
    }
    function toggleOp(i) {
      if (ops[i].classList.contains("is-folded")) openOp(i, false);
      else closeOp(i);
    }
    function measureBar() {
      if (bar) doc.documentElement.style.setProperty("--op-switch-h", Math.round(bar.offsetHeight) + "px");
    }

    ops.forEach(function (op, i) {
      var head = op.querySelector(".op-head-main");
      if (!head) return;
      on(head, "click", function (e) {
        if (e.target.closest("a,button,.kw")) return;
        toggleOp(i);
      });
      on(head, "keydown", function (e) {
        if (e.key === "Enter" || e.key === " ") {
          e.preventDefault();
          toggleOp(i);
        }
      });
    });
    chips.forEach(function (chip, i) {
      on(chip, "click", function () { openOp(i, true); });
    });
    on(prev, "click", function () {
      if (current > 0) openOp(current - 1, true);
      else if (current < 0) openOp(0, true);
    });
    on(next, "click", function () {
      if (current < 0) openOp(0, true);
      else if (current < ops.length - 1) openOp(current + 1, true);
    });
    doc.addEventListener("kt:open-op", function (e) {
      var id = e.detail && e.detail.id;
      if (id && Object.prototype.hasOwnProperty.call(indexById, id)) openOp(indexById[id], false);
    });

    /* 滚动时高亮当前特工 */
    var opSection = null;
    try { opSection = list.closest("section.sec"); } catch (e) { opSection = null; }
    var ticking = false;
    function sectionVisible() {
      return !opSection || !opSection.classList.contains("is-folded");
    }
    function spy() {
      if (ticking || !sectionVisible()) return;
      ticking = true;
      requestAnimationFrame(function () {
        ticking = false;
        if (!sectionVisible()) return;
        var navH = parseFloat(getComputedStyle(doc.documentElement).getPropertyValue("--nav-h")) || 0;
        var barH = parseFloat(getComputedStyle(doc.documentElement).getPropertyValue("--op-switch-h")) || 0;
        var line = navH + barH + 16;
        var best = -1;
        for (var i = 0; i < ops.length; i++) {
          var rect = ops[i].getBoundingClientRect();
          if (rect.height > 0 && rect.top <= line) best = i;
        }
        if (best < 0) best = 0;   // 板块顶部：默认高亮第一张
        if (best !== current) {
          current = best;
          highlight(best);
        }
      });
    }
    on(window, "scroll", spy, { passive: true });
    on(window, "resize", function () { measureBar(); spy(); });
    if (opSection && window.MutationObserver) {
      // 板块展开/收起会改变布局，重新量一次切换条并刷新高亮
      new MutationObserver(function () {
        setTimeout(function () { measureBar(); spy(); }, 0);
      }).observe(opSection, { attributes: true, attributeFilter: ["class"] });
    }
    if (prev) prev.disabled = true;
    if (next) next.disabled = ops.length <= 1;
    measureBar();
    spy();
  });

  /* ---------------- 编队（builder v2） ----------------
     数量上限/可重复、特工实例、替代配置互斥、装备选项必须不同、阵营规则选择、
     每名特工选择（混沌印记）、装备勾选、复制摘要、localStorage 保存。
     全部名字/选项来自构建输出的 DOM（源数据为 PDF 记录表/规则标题），本脚本不改写规则文字。 */
  safe(function () {
    var root = byId("builder");
    if (!root) return;
    var slug = root.getAttribute("data-slug") || PAGE.slug || "team";
    var key = "kt2:builder:2:" + slug;
    var leadersNeed = parseInt(root.getAttribute("data-leaders") || "0", 10);
    var troopersNeed = parseInt(root.getAttribute("data-troopers") || "0", 10);
    if (isNaN(leadersNeed)) leadersNeed = 0;
    if (isNaN(troopersNeed)) troopersNeed = 0;
    var toastEl = byId("builder-toast");
    var toastTimer = null;
    var countL = byId("b-count-leaders");
    var countT = byId("b-count-troopers");
    var fullBadge = byId("b-full");
    var summaryEl = byId("builder-summary");
    var printEl = byId("builder-print");
    var sumCard = byId("builder-summary-card");
    var sumToggle = byId("b-sum-toggle");
    var sumCount = byId("b-sum-count");
    var tiles = slice(root.querySelectorAll(".b-op"));
    var tilesByName = {};
    tiles.forEach(function (tile) { tilesByName[tile.getAttribute("data-op-name")] = tile; });
    var eqChips = slice(root.querySelectorAll(".b-eq"));
    var factionSelects = slice(root.querySelectorAll(".b-faction-select"));
    var limits = [];
    try { limits = JSON.parse(root.getAttribute("data-limits") || "[]") || []; } catch (e) { limits = []; }
    var restoring = false;
    var instSeq = 0;

    function toast(msg) {
      if (!toastEl) return;
      toastEl.textContent = msg;
      clearTimeout(toastTimer);
      toastTimer = setTimeout(function () { if (toastEl) toastEl.textContent = ""; }, 2400);
    }
    function teamName() {
      var h = doc.querySelector(".team-name");
      return h ? norm(h.textContent) : "编队";
    }
    function opMax(tile) {
      var n = parseInt((tile && tile.getAttribute("data-max")) || "1", 10);
      return isNaN(n) || n < 1 ? 1 : n;
    }
    function opCount(name) {
      return slice(root.querySelectorAll(".b-inst")).filter(function (inst) {
        return inst.getAttribute("data-op-name") === name;
      }).length;
    }
    function instancesOfRole(role) {
      return slice(root.querySelectorAll(".b-inst")).filter(function (inst) {
        return inst.getAttribute("data-role") === role;
      });
    }
    function tileFor(inst) { return tilesByName[inst.getAttribute("data-op-name")]; }

    function pickedLimitCounts() {
      var counts = {};
      limits.forEach(function (lim) { counts[lim.id] = 0; });
      slice(root.querySelectorAll(".b-pick:checked")).forEach(function (input) {
        var label = input.closest ? input.closest(".b-choice") : (input.parentNode || null);
        var raw = label ? label.getAttribute("data-limit-counts") : "";
        if (!raw) return;
        var parts = null;
        try { parts = JSON.parse(raw); } catch (e) { parts = null; }
        if (!parts) return;
        Object.keys(parts).forEach(function (id) {
          counts[id] = (counts[id] || 0) + Number(parts[id] || 0);
        });
      });
      return counts;
    }
    function overLimits() {
      var counts = pickedLimitCounts();
      return limits.filter(function (lim) { return (counts[lim.id] || 0) > Number(lim.max || 0); });
    }
    function updateLimitStatus() {
      var counts = pickedLimitCounts();
      slice(root.querySelectorAll(".b-limit[data-limit]")).forEach(function (el) {
        var id = el.getAttribute("data-limit");
        var used = counts[id] || 0;
        var lim = limits.filter(function (x) { return x.id === id; })[0];
        var b = el.querySelector("[data-limit-used]");
        if (b) b.textContent = String(used);
        el.classList.toggle("is-over", !!(lim && used > Number(lim.max || 0)));
      });
    }
    function pruneExcessLimits() {
      if (!limits.length) return 0;
      var counts = {};
      limits.forEach(function (lim) { counts[lim.id] = 0; });
      var dropped = 0;
      slice(root.querySelectorAll(".b-pick:checked")).forEach(function (input) {
        var label = input.closest ? input.closest(".b-choice") : (input.parentNode || null);
        var raw = label ? label.getAttribute("data-limit-counts") : "";
        var parts = null;
        try { parts = raw ? JSON.parse(raw) : null; } catch (e) { parts = null; }
        var bad = false;
        if (parts) {
          Object.keys(parts).forEach(function (id) {
            var lim = limits.filter(function (x) { return x.id === id; })[0];
            if (lim && (counts[id] || 0) + Number(parts[id] || 0) > Number(lim.max || 0)) bad = true;
          });
        }
        if (bad) { input.checked = false; dropped++; return; }
        if (parts) Object.keys(parts).forEach(function (id) { counts[id] = (counts[id] || 0) + Number(parts[id] || 0); });
      });
      return dropped;
    }

    function clearGroup(fs) {
      if (!fs) return;
      slice(fs.querySelectorAll("input")).forEach(function (input) { input.checked = false; });
    }
    function radioText(input) {
      var label = input.parentNode;
      var span = label ? label.querySelector("span") : null;
      return norm((span ? span.textContent : (label ? label.textContent : "")) || "");
    }
    function defaultRuleRef(link) {
      if (link && !link.getAttribute("data-default-ref")) {
        link.setAttribute("data-default-ref", link.getAttribute("data-rule-ref") || "");
      }
      return link ? link.getAttribute("data-default-ref") || "" : "";
    }
    function updateRuleLink(link, value, option) {
      if (!link) return;
      var base = defaultRuleRef(link);
      if (!value) {
        link.hidden = true;
        if (base) link.setAttribute("data-rule-ref", base);
        return;
      }
      link.hidden = false;
      var ref = option ? option.getAttribute("data-rule-ref") : "";
      link.setAttribute("data-rule-ref", ref || base || value);
    }
    function updateChoiceLink(sel) {
      var box = sel.closest ? sel.closest(".b-op-choice") : null;
      var link = box ? box.querySelector(".b-rule-link") : null;
      updateRuleLink(link, sel.value, sel.options[sel.selectedIndex]);
    }
    function updateFactionLink(sel) {
      var row = sel.closest ? sel.closest(".b-faction-row") : null;
      var link = row ? row.querySelector(".b-rule-link") : null;
      updateRuleLink(link, sel.value, sel.options[sel.selectedIndex]);
    }
    function hasDuplicateOption(inst, group, value) {
      var gi = group ? group.getAttribute("data-group") : "";
      var dup = false;
      slice(root.querySelectorAll(".b-inst")).forEach(function (other) {
        if (other === inst || other.getAttribute("data-op-name") !== inst.getAttribute("data-op-name")) return;
        var checked = other.querySelector('.b-group[data-group="' + gi + '"] input:checked');
        if (checked && checked.value === value) dup = true;
      });
      return dup;
    }

    function bindInstance(inst) {
      var remove = inst.querySelector(".b-inst-remove");
      on(remove, "click", function () { removeInstance(inst); });
      slice(inst.querySelectorAll(".b-pick")).forEach(function (radio) {
        on(radio, "change", function () {
          var group = radio.closest(".b-group");
          if (group && group.getAttribute("data-exclusive") === "1") {
            slice(inst.querySelectorAll(".b-group")).forEach(function (other) {
              if (other !== group) clearGroup(other);
            });
          } else {
            slice(inst.querySelectorAll('.b-group[data-exclusive="1"]')).forEach(clearGroup);
          }
          var tile = tileFor(inst);
          if (tile && tile.getAttribute("data-option-distinct") === "1"
              && hasDuplicateOption(inst, group, radio.value)) {
            radio.checked = false;
            toast("装备选项必须不同");
          }
          var over = overLimits();
          if (over.length) {
            var lim = over[0];
            var usedNow = pickedLimitCounts()[lim.id] || 0;
            radio.checked = false;
            toast(lim.label + "最多只能计入 " + lim.max + " 件（当前 " + usedNow + " 件）");
          }
          renderSummary();
        });
      });
      slice(inst.querySelectorAll(".b-choice-select")).forEach(function (sel) {
        on(sel, "change", function () { updateChoiceLink(sel); renderSummary(); });
      });
    }

    function addInstance(tile, silent, force) {
      if (!tile) return null;
      var name = tile.getAttribute("data-op-name");
      var role = tile.getAttribute("data-role");
      var max = opMax(tile);
      if (!force) {
        if (opCount(name) >= max) {
          toast("该特工最多编入 " + max + " 次");
          return null;
        }
        if (role === "leader") {
          if (instancesOfRole("leader").length >= leadersNeed) {
            slice(instancesOfRole("leader")).forEach(function (old) { old.remove(); });
            toast("已替换领袖");
          }
        } else if (instancesOfRole("trooper").length >= troopersNeed) {
          toast("队员名额已满（" + troopersNeed + " 名）");
          return null;
        }
      }
      var tpl = tile.querySelector(".b-inst-tpl");
      if (!tpl || !tpl.content || !tpl.content.firstElementChild) return null;
      var inst = tpl.content.firstElementChild.cloneNode(true);
      inst.dataset.instId = "i" + (++instSeq);
      inst.dataset.opName = name;
      inst.dataset.role = role;
      slice(inst.querySelectorAll(".b-pick")).forEach(function (radio) {
        var group = radio.closest(".b-group");
        radio.name = "b-" + slug + "-" + inst.dataset.instId + "-"
          + (group ? group.getAttribute("data-group") : "0");
      });
      bindInstance(inst);
      var host = tile.querySelector(".b-insts");
      (host || tile).appendChild(inst);
      updateConditionalChoices();
      if (!silent) toast("已加入：" + name);
      refreshTiles();
      return inst;
    }

    function removeInstance(inst) {
      if (!inst) return;
      var role = inst.getAttribute("data-role");
      inst.remove();
      updateConditionalChoices();
      refreshTiles();
      renderSummary();
    }

    function leaderAbilities() {
      var found = {};
      instancesOfRole("leader").forEach(function (inst) {
        var tile = tileFor(inst);
        var raw = (tile && tile.getAttribute("data-abilities")) || "";
        raw.split("|").forEach(function (name) { if (name) found[name] = true; });
      });
      return found;
    }
    function updateConditionalChoices() {
      var abilities = leaderAbilities();
      slice(root.querySelectorAll(".b-faction-row[data-show-if-leader-ability]")).forEach(function (row) {
        var need = row.getAttribute("data-show-if-leader-ability");
        var show = !!abilities[need];
        row.hidden = !show;
        if (!show) {
          var sel = row.querySelector("select");
          if (sel) {
            sel.value = "";
            updateFactionLink(sel);
          }
        }
      });
      slice(root.querySelectorAll(".b-faction-row[data-show-if-operative]")).forEach(function (row) {
        var need = row.getAttribute("data-show-if-operative");
        var show = opCount(need) > 0;
        row.hidden = !show;
        if (!show) {
          var sel = row.querySelector("select");
          if (sel) {
            sel.value = "";
            updateFactionLink(sel);
          }
        }
      });
      var choiceWrap = byId("builder-faction");
      if (choiceWrap) {
        choiceWrap.hidden = !slice(choiceWrap.querySelectorAll(".b-faction-row")).some(function (row) { return !row.hidden; });
      }
    }

    function missingRequiredFaction() {
      var out = [];
      factionSelects.forEach(function (sel) {
        var row = sel.closest ? sel.closest(".b-faction-row") : null;
        if (row && row.hidden) return;
        var required = (row && row.getAttribute("data-required") === "1") || sel.getAttribute("data-required") === "1";
        if (required && !sel.value) out.push(sel.getAttribute("data-label") || "");
      });
      return out;
    }

    function refreshTiles() {
      var leaderCount = instancesOfRole("leader").length;
      var trooperCount = instancesOfRole("trooper").length;
      if (countL) countL.textContent = String(leaderCount);
      if (countT) countT.textContent = String(trooperCount);
      var full = leaderCount >= leadersNeed && trooperCount >= troopersNeed
        && missingRequiredFaction().length === 0 && overLimits().length === 0;
      if (fullBadge) fullBadge.hidden = !full;
      tiles.forEach(function (tile) {
        var role = tile.getAttribute("data-role");
        var max = opMax(tile);
        var used = opCount(tile.getAttribute("data-op-name"));
        var add = tile.querySelector(".b-add");
        var blocked = role === "leader"
          ? used >= max
          : (used >= max || trooperCount >= troopersNeed);
        if (add) add.disabled = blocked;
        tile.classList.toggle("is-selected", used > 0);
        tile.setAttribute("data-count", String(used));
      });
    }

    function instanceParts(inst) {
      var parts = [];
      slice(inst.querySelectorAll(".b-fixed")).forEach(function (fixed) {
        var label = fixed.querySelector(".b-fixed-label");
        var items = fixed.querySelector(".b-fixed-items");
        var value = norm((items ? items.textContent : "") || "");
        if (value) parts.push({ label: norm((label ? label.textContent : "") || ""), value: value });
      });
      slice(inst.querySelectorAll(".b-group")).forEach(function (group) {
        var checked = group.querySelector("input:checked");
        if (!checked) return;
        var legend = group.querySelector("legend");
        parts.push({ label: norm((legend ? legend.textContent : "") || ""), value: radioText(checked) });
      });
      slice(inst.querySelectorAll(".b-op-choice")).forEach(function (box) {
        var sel = box.querySelector("select");
        if (!sel || !sel.value) return;
        var label = sel.getAttribute("data-label") || "";
        parts.push({ label: label, value: sel.value });
      });
      return parts;
    }
    function missingChoice(inst) {
      var missing = null;
      slice(inst.querySelectorAll(".b-op-choice")).forEach(function (box) {
        var sel = box.querySelector("select");
        if (!missing && sel && sel.getAttribute("data-required") === "1" && !sel.value) {
          missing = sel.getAttribute("data-label") || "待选";
        }
      });
      return missing;
    }
    function factionLines() {
      var out = [];
      factionSelects.forEach(function (sel) {
        var row = sel.closest(".b-faction-row");
        if (row && row.hidden) return;
        if (sel.value) out.push({ label: sel.getAttribute("data-label") || "", value: sel.value });
      });
      return out;
    }
    function equipmentValues(kind) {
      return eqChips.filter(function (cb) {
        return cb.checked && cb.getAttribute("data-kind") === kind;
      }).map(function (cb) { return cb.value; });
    }

    function renderSummary() {
      var leaders = instancesOfRole("leader");
      var troopers = instancesOfRole("trooper");
      var faction = factionLines();
      var missingFaction = [];
      factionSelects.forEach(function (sel) {
        var row = sel.closest(".b-faction-row");
        if (row && !row.hidden && !sel.value) missingFaction.push(sel.getAttribute("data-label") || "");
      });
      var eqFaction = equipmentValues("faction");
      var eqCommon = equipmentValues("common");
      var over = overLimits();
      var limitCounts = pickedLimitCounts();
      if (sumCount) sumCount.textContent = String(leaders.length + troopers.length) + "/" + String(leadersNeed + troopersNeed);
      updateLimitStatus();
      if (fullBadge) {
        var validFull = leaders.length >= leadersNeed && troopers.length >= troopersNeed
          && missingRequiredFaction().length === 0 && over.length === 0;
        fullBadge.hidden = !validFull;
      }
      var html = "";
      if (faction.length) {
        html += '<div class="bs-sec">规则选择</div>';
        faction.forEach(function (item) {
          html += '<div class="bs-line"><b>' + esc(item.label) + "</b><span class=\"bs-opt\">" + esc(item.value) + "</span></div>";
        });
      }
      if (missingFaction.length) {
        html += '<div class="bs-warn">待选：' + esc(missingFaction.join("、")) + "</div>";
      }
      if (over.length) {
        html += '<div class="bs-warn">超出上限：' + esc(over.map(function (lim) {
          return lim.label + " " + (limitCounts[lim.id] || 0) + "/" + lim.max;
        }).join("、")) + "</div>";
      }
      if (!leaders.length && !troopers.length) {
        html += '<div class="bs-empty">尚未选择特工。点特工卡片右侧「＋」加入，再选择装备选项。</div>';
      } else {
        html += '<div class="bs-sec">领袖 ' + leaders.length + "/" + leadersNeed
          + (leaders.length < leadersNeed ? '<span class="bs-missing">还差 ' + (leadersNeed - leaders.length) + " 名</span>" : "")
          + "</div>";
        leaders.forEach(function (inst) { html += summaryLine(inst); });
        html += '<div class="bs-sec">队员 ' + troopers.length + "/" + troopersNeed
          + (troopers.length < troopersNeed ? '<span class="bs-missing">还差 ' + (troopersNeed - troopers.length) + " 名</span>" : "")
          + "</div>";
        troopers.forEach(function (inst) { html += summaryLine(inst); });
      }
      if (eqFaction.length) {
        html += '<div class="bs-sec">阵营装备</div><div class="bs-line">' + esc(eqFaction.join("、")) + "</div>";
      }
      if (eqCommon.length) {
        html += '<div class="bs-sec">通用装备</div><div class="bs-line">' + esc(eqCommon.join("、")) + "</div>";
      }
      if (summaryEl) summaryEl.innerHTML = html;

      if (printEl) {
        var emptyPrint = !leaders.length && !troopers.length && !faction.length && !eqFaction.length && !eqCommon.length;
        if (emptyPrint) printEl.setAttribute("data-empty", "1");
        else printEl.removeAttribute("data-empty");
        var ph = '<div class="bp-title">' + esc(teamName()) + " · 编队</div>";
        if (faction.length) {
          ph += '<div class="bp-sec">规则选择</div>';
          faction.forEach(function (item) {
            ph += '<div class="bp-line">' + esc(item.label + "：" + item.value) + "</div>";
          });
        }
        if (missingFaction.length) {
          ph += '<div class="bp-line">· 待选：' + esc(missingFaction.join("、")) + "</div>";
        }
        if (over.length) {
          ph += '<div class="bp-line">· 超出上限：' + esc(over.map(function (lim) {
            return lim.label + " " + (limitCounts[lim.id] || 0) + "/" + lim.max;
          }).join("、")) + "</div>";
        }
        if (!leaders.length && !troopers.length) {
          ph += '<div class="bp-empty">（尚未选择；在页面上选择后打印）</div>';
        } else {
          ph += '<div class="bp-sec">领袖 ' + leaders.length + "/" + leadersNeed + "</div>";
          leaders.forEach(function (inst) { ph += printLines(inst); });
          ph += '<div class="bp-sec">队员 ' + troopers.length + "/" + troopersNeed + "</div>";
          troopers.forEach(function (inst) { ph += printLines(inst); });
        }
        if (eqFaction.length) ph += '<div class="bp-sec">阵营装备</div><div class="bp-line">' + esc(eqFaction.join("、")) + "</div>";
        if (eqCommon.length) ph += '<div class="bp-sec">通用装备</div><div class="bp-line">' + esc(eqCommon.join("、")) + "</div>";
        printEl.innerHTML = ph;
      }
      if (!restoring) save();
    }

    function summaryLine(inst) {
      var name = inst.getAttribute("data-op-name");
      var html = '<div class="bs-line"><b>' + esc(name) + "</b>";
      instanceParts(inst).forEach(function (part) {
        html += '<span class="bs-opt">' + esc((part.label ? part.label + "：" : "") + part.value) + "</span>";
      });
      var missing = missingChoice(inst);
      if (missing) html += '<span class="bs-warn">待选 ' + esc(missing) + "</span>";
      return html + "</div>";
    }
    function printLines(inst) {
      var name = inst.getAttribute("data-op-name");
      var html = '<div class="bp-line">' + esc(name) + "</div>";
      instanceParts(inst).forEach(function (part) {
        html += '<div class="bp-line" style="padding-left:4mm">· '
          + esc((part.label ? part.label + "：" : "") + part.value) + "</div>";
      });
      var missing = missingChoice(inst);
      if (missing) html += '<div class="bp-line" style="padding-left:4mm">· 待选 ' + esc(missing) + "</div>";
      return html;
    }

    function collectState() {
      var state = { v: 2, faction: {}, leaders: [], troopers: [], equipment: { faction: [], common: [] } };
      factionSelects.forEach(function (sel) {
        var row = sel.closest(".b-faction-row");
        if (!row || row.hidden) return;
        var cid = sel.getAttribute("data-choice");
        if (cid && sel.value) state.faction[cid] = sel.value;
      });
      ["leader", "trooper"].forEach(function (role) {
        var bucket = role === "leader" ? state.leaders : state.troopers;
        instancesOfRole(role).forEach(function (inst) {
          var opts = {};
          slice(inst.querySelectorAll(".b-group")).forEach(function (group) {
            var checked = group.querySelector("input:checked");
            if (checked) opts[group.getAttribute("data-group")] = checked.value;
          });
          var choices = {};
          slice(inst.querySelectorAll(".b-op-choice select")).forEach(function (sel) {
            var cid = sel.getAttribute("data-choice");
            if (cid && sel.value) choices[cid] = sel.value;
          });
          bucket.push({ op: inst.getAttribute("data-op-name"), opts: opts, choices: choices });
        });
      });
      eqChips.forEach(function (cb) {
        if (!cb.checked) return;
        var kind = cb.getAttribute("data-kind");
        if (state.equipment[kind]) state.equipment[kind].push(cb.value);
      });
      return state;
    }
    function save() {
      try { localStorage.setItem(key, JSON.stringify(collectState())); } catch (e) {}
    }

    function restore(state) {
      if (!state || state.v !== 2) return false;
      restoring = true;
      // 条件规则要等特工实例全部恢复后再套用，避免酏剂师尚未回填时把药剂选择清掉。
      var eq = state.equipment || {};
      eqChips.forEach(function (cb) {
        var arr = eq[cb.getAttribute("data-kind")] || [];
        cb.checked = arr.indexOf(cb.value) >= 0;
      });
      ["leaders", "troopers"].forEach(function (bucket) {
        (state[bucket] || []).forEach(function (spec) {
          if (!spec || !spec.op) return;
          var tile = tilesByName[spec.op];
          if (!tile) return;
          var inst = addInstance(tile, true, true);
          if (!inst) return;
          var opts = spec.opts || {};
          Object.keys(opts).forEach(function (gi) {
            var group = inst.querySelector('.b-group[data-group="' + gi + '"]');
            if (!group) return;
            var radios = slice(group.querySelectorAll("input"));
            radios.forEach(function (radio) {
              if (radio.value === String(opts[gi])) radio.checked = true;
            });
          });
          var choices = spec.choices || {};
          Object.keys(choices).forEach(function (cid) {
            var sel = inst.querySelector('.b-op-choice[data-choice-id="' + cid + '"] select');
            if (!sel) return;
            sel.value = String(choices[cid]);
            updateChoiceLink(sel);
          });
        });
      });
      updateConditionalChoices();
      factionSelects.forEach(function (sel) {
        var row = sel.closest ? sel.closest(".b-faction-row") : null;
        if (row && row.hidden) return;
        var cid = sel.getAttribute("data-choice") || "";
        var value = (state.faction || {})[cid];
        if (value) { sel.value = value; updateFactionLink(sel); }
      });
      var dropped = pruneExcessLimits();
      restoring = false;
      refreshTiles();
      renderSummary();
      if (dropped) toast("已清除超出上限的旧编队选项");
      return true;
    }

    function jumpRule(ref) {
      if (!ref) return;
      var target = null;
      slice(doc.querySelectorAll(".rule-group[data-rule-names]")).forEach(function (group) {
        if (target) return;
        var names = (group.getAttribute("data-rule-names") || "").split("|");
        if (names.indexOf(ref) >= 0) target = group;
      });
      if (!target) {
        // 条件选择也可能来自特工能力正文（如酏剂师的“战斗药剂”）。
        slice(doc.querySelectorAll("#sec-operatives [data-search]")).forEach(function (el) {
          if (target) return;
          var t = norm(el.textContent || "");
          if (t.indexOf(ref + "：") === 0 || t.indexOf(ref + ":") === 0) target = el;
        });
      }
      if (!target) target = byId("sec-rules");
      if (!target) return;
      revealTarget(target);
      requestAnimationFrame(function () {
        try { target.scrollIntoView({ behavior: "smooth", block: "start" }); } catch (e) { target.scrollIntoView(); }
        target.classList.remove("flash");
        void target.offsetWidth;
        target.classList.add("flash");
        setTimeout(function () { target.classList.remove("flash"); }, 1700);
      });
    }

    /* 事件绑定 */
    slice(root.querySelectorAll(".b-add")).forEach(function (btn) {
      on(btn, "click", function (e) {
        e.preventDefault();
        addInstance(btn.closest(".b-op"), false, false);
        renderSummary();
      });
    });
    factionSelects.forEach(function (sel) {
      on(sel, "change", function () { updateFactionLink(sel); renderSummary(); });
    });
    eqChips.forEach(function (cb) { on(cb, "change", renderSummary); });
    root.addEventListener("click", function (e) {
      var link = e.target.closest ? e.target.closest(".b-rule-link") : null;
      if (!link) return;
      e.preventDefault();
      jumpRule(link.getAttribute("data-rule-ref"));
    });
    if (sumToggle) {
      on(sumToggle, "click", function () {
        var folded = sumCard ? sumCard.classList.toggle("is-folded") : false;
        sumToggle.setAttribute("aria-expanded", folded ? "false" : "true");
        sumToggle.textContent = folded ? "展开" : "收起";
      });
    }

    on(byId("builder-clear"), "click", function () {
      slice(root.querySelectorAll(".b-inst")).forEach(function (inst) { inst.remove(); });
      eqChips.forEach(function (cb) { cb.checked = false; });
      factionSelects.forEach(function (sel) { sel.value = ""; updateFactionLink(sel); });
      updateConditionalChoices();
      refreshTiles();
      renderSummary();
      toast("已清空编队");
    });
    on(byId("builder-copy"), "click", function () {
      var leaders = instancesOfRole("leader");
      var troopers = instancesOfRole("trooper");
      var lines = ["【" + teamName() + " · 编队】"];
      factionLines().forEach(function (item) { lines.push(item.label + "：" + item.value); });
      var pendingTop = [];
      factionSelects.forEach(function (sel) {
        var row = sel.closest(".b-faction-row");
        if (row && !row.hidden && !sel.value) pendingTop.push(sel.getAttribute("data-label") || "");
      });
      if (pendingTop.length) lines.push("待选：" + pendingTop.join("、"));
      var overNow = overLimits();
      var countsNow = pickedLimitCounts();
      if (overNow.length) lines.push("超出上限：" + overNow.map(function (lim) {
        return lim.label + " " + (countsNow[lim.id] || 0) + "/" + lim.max;
      }).join("、"));
      lines.push("领袖 " + leaders.length + "/" + leadersNeed);
      leaders.forEach(function (inst) {
        lines.push("  " + inst.getAttribute("data-op-name"));
        instanceParts(inst).forEach(function (part) {
          lines.push("    · " + (part.label ? part.label + "：" : "") + part.value);
        });
        var missing = missingChoice(inst);
        if (missing) lines.push("    · 待选 " + missing);
      });
      lines.push("队员 " + troopers.length + "/" + troopersNeed);
      troopers.forEach(function (inst) {
        lines.push("  " + inst.getAttribute("data-op-name"));
        instanceParts(inst).forEach(function (part) {
          lines.push("    · " + (part.label ? part.label + "：" : "") + part.value);
        });
        var missing = missingChoice(inst);
        if (missing) lines.push("    · 待选 " + missing);
      });
      var eqFaction = equipmentValues("faction");
      var eqCommon = equipmentValues("common");
      if (eqFaction.length) lines.push("阵营装备：" + eqFaction.join("、"));
      if (eqCommon.length) lines.push("通用装备：" + eqCommon.join("、"));
      copyText(lines.join("\n"));
    });
    function copyText(text) {
      try {
        if (navigator.clipboard && navigator.clipboard.writeText) {
          navigator.clipboard.writeText(text).then(function () { toast("已复制编队摘要"); }, function () { fallbackCopy(text); });
        } else {
          fallbackCopy(text);
        }
      } catch (e) { fallbackCopy(text); }
    }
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

    /* 初始化：恢复本机状态 */
    var saved = null;
    try { saved = JSON.parse(localStorage.getItem(key) || "null"); } catch (e) { saved = null; }
    if (!(saved && restore(saved))) {
      updateConditionalChoices();
      refreshTiles();
      renderSummary();
    }
    factionSelects.forEach(updateFactionLink);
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
