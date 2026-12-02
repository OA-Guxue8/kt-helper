/* ==========================================================================
   KT 队伍辅助页 · 模板脚本
   数据：window.TEAM / window.GLOSSARY / window.ASSETS（构建时注入）
   ========================================================================== */
(function () {
  "use strict";

  var TEAM = window.TEAM || {};
  var GLOSSARY = (window.GLOSSARY || []).slice();
  var ASSETS = window.ASSETS || {};
  var NO_ART = !!window.NO_ART;

  var $ = function (sel, root) { return (root || document).querySelector(sel); };
  var $$ = function (sel, root) { return Array.prototype.slice.call((root || document).querySelectorAll(sel)); };

  function esc(s) {
    return String(s == null ? "" : s)
      .replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;").replace(/'/g, "&#39;");
  }
  function asset(name) { return ASSETS[name] || ""; }
  function cssId(s) { return String(s).replace(/[^a-zA-Z0-9_-]/g, "-"); }

  /* ── 关键词词典 ─────────────────────────────────────────────────────── */
  var TERMS = {};
  GLOSSARY.forEach(function (t) { TERMS[t.id] = t; });

  // 保护词：武器名等不该被自动标注的词
  var PAIRS = [];
  var protect = ["撕裂爪", "镰爪与撕裂爪", "镰爪与粉碎爪"];
  (TEAM.operatives || []).forEach(function (op) {
    (op.weapons || []).forEach(function (w) { protect.push(w.name_zh); });
  });
  var PROTECT = Array.from(new Set(protect)).sort(function (a, b) { return b.length - a.length; });

  // 术语（含别名），按长度降序，最长匹配优先
  GLOSSARY.forEach(function (t) {
    [t.term_zh].concat(t.aliases || []).forEach(function (w) {
      if (w && w.length >= 2) PAIRS.push({ word: w, id: t.id });
    });
  });
  PAIRS.sort(function (a, b) { return b.word.length - a.word.length; });

  function linkify(htmlEscaped) {
    var out = htmlEscaped;
    var store = [];
    PROTECT.forEach(function (w, i) {
      var e = esc(w);
      var token = "\u0000P" + i + "\u0000";
      if (e && out.indexOf(e) !== -1) { out = out.split(e).join(token); store.push([token, esc(w)]); }
    });
    PAIRS.forEach(function (p) {
      var e = esc(p.word);
      if (!e || out.indexOf(e) === -1) return;
      out = out.split(e).join('<button type="button" class="kw" data-kw="' + esc(p.id) + '">' + e + "</button>");
    });
    store.forEach(function (s) { out = out.split(s[0]).join(s[1]); });
    return out;
  }

  // 富文本：换行分段，"• " 转列表，"《》" 原样
  function rich(text) {
    var lines = String(text || "").split("\n");
    var buf = [];
    var list = null;
    lines.forEach(function (raw) {
      var line = raw.trim();
      if (!line) { if (list) { buf.push("</ul>"); list = null; } return; }
      var isLi = line.indexOf("•") === 0 || line.indexOf("- ") === 0;
      if (isLi) {
        if (!list) { buf.push("<ul>"); list = true; }
        buf.push("<li>" + linkify(esc(line.replace(/^[•-]\s*/, ""))) + "</li>");
      } else {
        if (list) { buf.push("</ul>"); list = null; }
        buf.push("<p>" + linkify(esc(line)) + "</p>");
      }
    });
    if (list) buf.push("</ul>");
    return buf.join("");
  }
  function kwButton(id, label, extraClass) {
    if (!TERMS[id]) return esc(label);
    return '<button type="button" class="kw ' + (extraClass || "") + '" data-kw="' + esc(id) + '">' + esc(label) + "</button>";
  }

  /* ── 图标 ───────────────────────────────────────────────────────────── */
  var ICON = {
    apl: '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 3.2 22.4 21H1.6z"/></svg>',
    move: '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M2.4 9.2h9.2V5.4L21.6 12l-10 6.6v-3.8H2.4z"/></svg>',
    save: '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 1.8 21 5.2v7.1c0 5.2-3.6 8.9-9 10.4-5.4-1.5-9-5.2-9-10.4V5.2z"/></svg>',
    wounds: '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 1.6c4.2 5.2 7.2 8.4 7.2 12.2A7.2 7.2 0 0 1 4.8 13.8c0-3.8 3-7 7.2-12.2z"/></svg>',
    ranged: '<svg viewBox="0 0 24 24" aria-hidden="true"><circle cx="4" cy="12" r="2.6"/><circle cx="11" cy="12" r="2.6"/><circle cx="18" cy="12" r="2.6"/></svg>',
    melee: '<svg viewBox="0 0 24 24" aria-hidden="true"><rect x="1.6" y="10.4" width="11" height="3.2" rx="1"/><path d="M12 6.4 22.4 12 12 17.6z"/></svg>',
    search: '<svg viewBox="0 0 24 24" aria-hidden="true"><circle cx="10.5" cy="10.5" r="6.5"/><path d="m15.4 15.4 5.1 5.1"/></svg>',
    up: '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 19V5"/><path d="m5 12 7-7 7 7"/></svg>'
  };

  /* ── 特工卡 ─────────────────────────────────────────────────────────── */
  function statsHTML(s) {
    var cells = [
      ["APL", ICON.apl, s.apl, ""],
      ["移动", ICON.move, s.move.replace(/"/g, ""), '"'],
      ["豁免", ICON.save, s.save, ""],
      ["耐伤", ICON.wounds, s.wounds, ""]
    ];
    return cells.map(function (c) {
      return '<div class="stat"><small>' + c[0] + "</small><span class=\"row\">" + c[1] +
        '<b>' + esc(c[2]) + "</b>" + (c[3] ? '<span class="unit">' + c[3] + "</span>" : "") + "</span></div>";
    }).join("");
  }

  function weaponRows(op) {
    var rows = [];
    (op.weapons || []).forEach(function (w) {
      (w.profiles || []).forEach(function (p, i) {
        var mode = p.label ? '<span class="mode">' + esc(p.label) + "</span>" : "";
        var ruleBits = [];
        if (p.range) ruleBits.push(kwButton("KT-WE-014", "范围 " + p.range));
        (p.rules || []).forEach(function (r) { ruleBits.push(kwButton(r.glossary_id, r.text)); });
        rows.push(
          "<tr>" +
          '<td><span class="wx">' + (w.kind === "ranged" ? ICON.ranged : ICON.melee) + esc(w.name_zh) + mode + "</span></td>" +
          '<td class="num">' + esc(p.atk) + "</td>" +
          '<td class="num">' + esc(p.hit) + "</td>" +
          '<td class="num">' + esc(p.dmg) + "</td>" +
          '<td class="rules">' + (ruleBits.length ? ruleBits.join("、") : "—") + "</td>" +
          "</tr>"
        );
      });
    });
    return rows.join("");
  }

  function abilitiesHTML(op) {
    return (op.abilities || []).map(function (a) {
      var badge = a.timing ? '<span class="badge">' + esc(a.timing) + "</span>" : "";
      return '<div class="ability"><h4>' + esc(a.name_zh) +
        (a.name_en ? ' <span class="en">' + esc(a.name_en) + "</span>" : "") + badge +
        "</h4>" + rich(a.text) + "</div>";
    }).join("");
  }

  var WPN_NAME = {};
  (TEAM.operatives || []).forEach(function (op) {
    (op.weapons || []).forEach(function (w) { WPN_NAME[w.id] = w.name_zh; });
  });
  function choiceLabel(c) {
    return (c || []).map(function (x) { return WPN_NAME[x] || x; }).join(" + ");
  }

  function optionGroupsFor(opId) {
    var sel = TEAM.selection || {};
    return (sel.option_groups || []).filter(function (g) {
      return (g.targets || []).some(function (t) { return t === opId || t === "all"; });
    });
  }

  function optionGroupsHTML(op) {
    var groups = optionGroupsFor(op.id);
    if (!groups.length) return "";
    return '<div class="og-wrap"><h5>配装选项</h5>' + groups.map(function (g, gi) {
      var label = g.label || ("选项组 " + (gi + 1));
      var mode = g.mode === "fixed_combo" ? "固定组合" : "每组选一";
      var choices = (g.choices || []).map(choiceLabel);
      return '<div class="og"><span class="og-label">' + esc(label) + "<em>" + esc(mode) +
        '</em></span><span class="og-choices">' + choices.map(esc).join(" / ") + "</span></div>";
    }).join("") + "</div>";
  }

  function operativeCard(op, idx) {
    var card = asset(op.official_card_image);
    var fb = asset(op.fullbody) || asset(op.art);
    var figure = fb
      ? '<figure class="op-portrait"><img src="' + fb + '" alt="' + esc(op.name_zh) + ' 全身模型图" loading="lazy">' +
        "<figcaption>" + (asset(op.fullbody) ? "官方选人页全身模型图" : "官方卡头立绘") + "</figcaption></figure>"
      : "";
    return '<article class="op-card" id="oper-' + esc(op.id) + '" data-op="' + esc(op.id) + '">' +
      '<header class="op-head">' +
        '<div class="op-id">' +
          '<span class="op-role">' + (op.role === "leader" ? "领袖 · LEADER" : "队员 · TROOPER") +
            (op.repeatable ? " · 可重复" : "") + "</span>" +
          "<h3>" + esc(op.name_zh) + "</h3>" +
          (op.name_en ? '<span class="en">' + esc(op.name_en) + "</span>" : "") +
        "</div>" +
        '<div class="op-stats">' + statsHTML(op.stats) + "</div>" +
      "</header>" +
      '<div class="op-main">' + figure +
        '<div class="op-content">' +
          '<table class="wpn"><thead><tr><th>名称</th><th class="num">攻击</th><th class="num">命中</th>' +
          '<th class="num">伤害</th><th>武器规则</th></tr></thead><tbody>' + weaponRows(op) + "</tbody></table>" +
          '<div class="op-abilities">' + abilitiesHTML(op) + "</div>" +
          optionGroupsHTML(op) +
        "</div>" +
      "</div>" +
      '<footer class="op-foot">' +
        '<ul class="op-kws">' + (op.keywords || []).map(function (k) { return "<li>" + esc(k) + "</li>"; }).join("") + "</ul>" +
        '<div class="op-tools">' +
          (card ? '<button type="button" class="link-btn" data-card="' + esc(op.official_card_image) + '">官方原卡</button>' : "") +
          '<span class="base-badge">' + esc(op.base_mm) + "<small>MM</small></span>" +
        "</div>" +
      "</footer>" +
    "</article>";
  }

  /* ── 其它板块 ───────────────────────────────────────────────────────── */
  function sectionHead(zh, en, note) {
    return '<div class="section-head"><h2>' + esc(zh) + '</h2><span class="en">' + esc(en) + "</span>" +
      (note ? '<span class="note">' + esc(note) + "</span>" : "") + "</div>";
  }

  function ruleCard(r, diagrams) {
    var diagramHTML = "";
    if (r.id === "aod-burrow" && diagrams.tunnel && asset(diagrams.tunnel)) {
      diagramHTML = '<figure class="diagram"><img src="' + asset(diagrams.tunnel) + '" alt="隧道标识示例" loading="lazy">' +
        "<figcaption>汉化版 p2 原图：特工 A、B 在隧道上，C 不在（标识顺序不对）。</figcaption></figure>";
    }
    if (r.id === "aod-predatory-instinct" && diagrams.tokens && asset(diagrams.tokens)) {
      diagramHTML = '<figure class="diagram"><img src="' + asset(diagrams.tokens) + '" alt="标识与指示物" loading="lazy">' +
        "<figcaption>汉化版 p3 原图：标识 / 指示物说明。</figcaption></figure>";
    }
    return '<div class="rule-card" id="rule-' + esc(r.id) + '">' +
      "<h3>" + esc(r.name_zh) + (r.name_en ? '<span class="en">' + esc(r.name_en) + "</span>" : "") +
      (r.timing ? '<span class="badge">' + esc(r.timing) + "</span>" : "") + "</h3>" +
      '<div class="rtext">' + rich(r.text) + "</div>" + diagramHTML + "</div>";
  }

  function ployCard(p) {
    return '<article class="ploy" id="ploy-' + esc(p.id) + '">' +
      "<h3>" + esc(p.name_zh) + (p.name_en ? '<span class="en">' + esc(p.name_en) + "</span>" : "") +
      '<span class="cp">' + esc(p.cp) + "</span></h3>" +
      '<div class="ptext">' + rich(p.text) + "</div></article>";
  }

  function equipmentCard(e) {
    return '<article class="eq" id="eq-' + esc(e.id) + '"><h3>' + esc(e.name_zh) +
      (e.name_en ? '<span class="en">' + esc(e.name_en) + "</span>" : "") +
      (e.limit ? '<span class="lim">' + esc(e.limit) + "</span>" : "") + "</h3>" +
      (e.text ? '<div class="ptext">' + rich(e.text) + "</div>" : "") + "</article>";
  }

  var KIND_LABEL = { update: "版本更新", official_faq: "官方FAQ/勘误", translator_note: "校注", en_diff: "中英差异" };
  function errataItem(x, affectedLabel) {
    var aff = (x.affected || []).map(affectedLabel).filter(Boolean);
    return '<div class="log" data-kind="' + esc(x.kind) + '">' +
      '<div class="log-head"><span class="kind">' + esc(KIND_LABEL[x.kind] || x.kind) + "</span>" +
      '<span class="tag">' + esc(x.version) + "</span>" +
      (aff.length ? '<span class="tag">影响：' + esc(aff.join(" / ")) + "</span>" : "") + "</div>" +
      '<div class="txt">' + linkify(esc(x.text)) + "</div></div>";
  }

  /* ── 渲染整页 ───────────────────────────────────────────────────────── */
  var SECTIONS = [
    { id: "overview", zh: "概览", en: "Overview" },
    { id: "operatives", zh: "特工", en: "Operatives" },
    { id: "rules", zh: "阵营规则", en: "Rules" },
    { id: "ploys", zh: "计谋", en: "Ploys" },
    { id: "equipment", zh: "装备", en: "Equipment" },
    { id: "errata", zh: "更新日志", en: "Update log" },
    { id: "roster", zh: "编队", en: "Roster" }
  ];

  function affectedLabel(id) {
    var found = null;
    (TEAM.operatives || []).forEach(function (op) { if (op.id === id) found = op.name_zh; });
    if (found) return found;
    (TEAM.ploys.strategic || []).concat(TEAM.ploys.firefight || []).forEach(function (p) { if (p.id === id) found = p.name_zh; });
    if (found) return found;
    (TEAM.equipment.faction || []).concat(TEAM.equipment.common || []).forEach(function (e) { if (e.id === id) found = e.name_zh; });
    if (found) return found;
    (TEAM.faction_rules || []).forEach(function (r) { if (r.id === id) found = r.name_zh; });
    if (found) return found;
    if (TERMS[id]) return TERMS[id].term_zh;
    return null;
  }

  function renderOverview() {
    var m = TEAM.meta, sel = TEAM.selection;
    var leader = (TEAM.operatives || []).filter(function (o) { return o.role === "leader"; });
    var troopers = (TEAM.operatives || []).filter(function (o) { return o.role === "trooper"; });
    var restrict = (sel.restrictions || []).map(function (r) { return "<li><span>" + esc(r.text) + "</span></li>"; }).join("");
    return heroHTML() +
      '<div class="hero-grid">' +
        '<div class="mini-panel"><h3>怎么组队</h3><ul>' +
          "<li><b>" + sel.composition.leaders + " 名领袖</b><span>" + leader.map(function (o) { return esc(o.name_zh); }).join(" / ") + "</span></li>" +
          "<li><b>" + sel.composition.troopers + " 名队员</b><span>" + troopers.map(function (o) { return esc(o.name_zh); }).join(" / ") + "</span></li>" +
          restrict +
        "</ul></div>" +
        '<div class="mini-panel"><h3>这个版本要注意</h3><ul>' +
          (TEAM.errata || []).slice(0, 4).map(function (x) {
            return "<li><b>" + esc(x.version) + "</b><span>" + esc(x.text) + "</span></li>";
          }).join("") +
        "</ul></div>" +
      "</div>";

    function heroHTML() {
      return '<div class="hero">' +
        "<h2>" + esc(m.name_zh) + '<span class="en">' + esc(m.name_en) + "</span></h2>" +
        '<p class="lead">' + esc(m.subtitle_zh || "") + "</p>" +
        '<div class="chips">' +
          (m.prototype || []).map(function (p) { return '<span class="chip accent">' + esc(p) + "</span>"; }).join("") +
          (m.base_keywords || []).map(function (k) { return '<span class="chip">' + esc(k) + "</span>"; }).join("") +
          '<span class="chip">汉化 ' + esc(m.version_zh.label) + "</span>" +
          '<span class="chip">GW ' + esc(m.version_en ? m.version_en.updated : "") + "</span>" +
        "</div>" +
        '<p class="lead" style="margin-top:.8rem">' + esc(m.notes || "") + "</p>" +
      "</div>";
    }
  }

  function renderRules() {
    var diagrams = {};
    (TEAM.faction_rules || []).forEach(function (r) {
      if (r.id === "aod-burrow") diagrams.tunnel = "diagram-tunnel.jpeg";
      if (r.id === "aod-predatory-instinct") diagrams.tokens = "diagram-tokens.jpeg";
    });
    var tunnel = (TEAM.faction_rules || []).length > 0;
    var extra = "";
    if (TEAM.faction_rules && TEAM.faction_rules.some(function (r) { return r.id === "aod-predatory-instinct"; })) {
      extra = '<div class="rule-card" id="rule-tunnel"><h3>隧道<span class="en">Tunnel</span></h3>' +
        '<div class="rtext">' + rich(TERMS["RAV-TUNNEL"] ? TERMS["RAV-TUNNEL"].full : "") + "</div></div>";
    }
    return (TEAM.faction_rules || []).map(function (r) { return ruleCard(r, diagrams); }).join("") + extra;
  }

  function renderPloys() {
    var p = TEAM.ploys || { strategic: [], firefight: [] };
    return '<div class="rule-grid">' +
      '<div><h3 style="font-size:.78rem;letter-spacing:.12em;color:var(--accent-2);margin-bottom:.5rem">战略计谋 · STRATEGY PLOYS</h3>' +
      '<div class="ploy-grid" style="grid-template-columns:1fr">' + (p.strategic || []).map(ployCard).join("") + "</div></div>" +
      '<div><h3 style="font-size:.78rem;letter-spacing:.12em;color:var(--accent-2);margin-bottom:.5rem">交战计谋 · FIREFIGHT PLOYS</h3>' +
      '<div class="ploy-grid" style="grid-template-columns:1fr">' + (p.firefight || []).map(ployCard).join("") + "</div></div>" +
      "</div>";
  }

  function renderEquipment() {
    var eq = TEAM.equipment || { faction: [], common: [] };
    var common = (eq.common || []).map(function (c) {
      return "<li><span>" + esc(c.name_zh) + '</span><span class="chip" style="margin-left:auto;font-size:.62rem">' + esc(c.limit || "") + "</span></li>";
    }).join("");
    return '<h3 style="font-size:.78rem;letter-spacing:.12em;color:var(--accent-2);margin:.2rem 0 .5rem">阵营装备 · FACTION</h3>' +
      '<div class="eq-grid">' + (eq.faction || []).map(equipmentCard).join("") + "</div>" +
      '<h3 style="font-size:.78rem;letter-spacing:.12em;color:var(--accent-2);margin:1.1rem 0 .2rem">通用装备 · UNIVERSAL</h3>' +
      '<p style="font-size:.74rem;color:var(--text-dim)">每场战斗同一选项至多选择一次；含“2×”“2 枚”的选项仍只算一次选择。额度按任务包。</p>' +
      '<ul class="common-list">' + common + "</ul>";
  }

  function renderErrata() {
    return '<div class="legend">' +
      '<span><i style="background:var(--purple)"></i>版本更新</span>' +
      '<span><i style="background:var(--red)"></i>官方FAQ/勘误</span>' +
      '<span><i style="background:var(--green)"></i>校注</span>' +
      "</div>" +
      '<div class="log-list">' + (TEAM.errata || []).map(function (x) { return errataItem(x, affectedLabel); }).join("") + "</div>";
  }

  function renderRoster() {
    var sel = TEAM.selection, ops = TEAM.operatives || [];
    var leaderOps = ops.filter(function (o) { return o.role === "leader"; });
    var leaderHTML = leaderOps.map(function (o) {
      return '<label class="pick leader-pick"><input type="radio" name="leader" value="' + esc(o.id) + '">' +
        '<span class="pname">' + esc(o.name_zh) + "<small>" + (leaderOps.length > 1 ? "领袖 · " + leaderOps.length + " 选 1" : "领袖 · 必选") + "</small></span></label>";
    }).join("");
    var trooperRows = ops.filter(function (o) { return o.role === "trooper"; }).map(function (o) {
      var max = o.repeatable ? sel.composition.troopers : 1;
      return '<div class="pick" data-op="' + esc(o.id) + '" data-max="' + max + '">' +
        '<div class="pname">' + esc(o.name_zh) + "<small>" + (o.repeatable ? "可重复 · 最多 " + max : "唯一") + "</small></div>" +
        '<div class="stepper"><button type="button" data-act="dec" aria-label="减少">−</button>' +
        '<span class="count" data-count="' + esc(o.id) + '">0</span>' +
        '<button type="button" data-act="inc" aria-label="增加">+</button></div></div>';
    }).join("");
    var eq = (TEAM.equipment.faction || []).map(function (e) {
      return '<button type="button" class="eq-pick" data-eq="' + esc(e.id) + '" aria-pressed="false">' + esc(e.name_zh) + "</button>";
    }).join("");
    return '<h3 style="font-size:.78rem;letter-spacing:.12em;color:var(--accent-2);margin:0 0 .5rem">编队工具 · ' +
        sel.composition.leaders + " 领袖 + " + sel.composition.troopers + " 队员</h3>" +
      '<div class="roster">' +
        '<div class="panel"><h3>领袖 <span class="hint">' + (leaderOps.length > 1 ? "从 " + leaderOps.length + " 个中选 1" : "固定") + '</span></h3>' +
          '<div class="pick-list">' + leaderHTML + "</div>" +
          '<h3 style="margin-top:.9rem">队员 <span class="hint">点 + / − 选择，共 ' + sel.composition.troopers + ' 名</span></h3>' +
          '<div class="pick-list">' + trooperRows + "</div>" +
          '<h3 style="margin-top:.9rem">装备 <span class="hint">最多 4 项（每项一次）</span></h3>' +
          '<div class="eq-picks">' + eq + "</div>" +
          '<div class="msgs" id="roster-msgs"></div>' +
        "</div>" +
        '<div class="panel"><h3>配装 <span class="hint">按特工选择武器组合</span></h3><div id="loadout-box"></div>' +
          '<h3 style="margin-top:.9rem">编队摘要</h3><div class="summary" id="roster-summary"></div>' +
          '<div class="btn-row"><button type="button" class="btn" id="copy-roster">复制摘要</button>' +
          '<button type="button" class="btn ghost" id="clear-roster">清空</button></div></div>' +
      "</div>";
  }

  /* ── 编队逻辑 ───────────────────────────────────────────────────────── */
  var roster = { leader: null, counts: {}, equipment: [], options: {} };

  function opById(id) { var out = null; (TEAM.operatives || []).forEach(function (o) { if (o.id === id) out = o; }); return out; }
  function rosterTotal() { return Object.keys(roster.counts).reduce(function (n, k) { return n + (roster.counts[k] || 0); }, 0); }

  function selectedOperatives() {
    var out = [];
    if (roster.leader) { var l = opById(roster.leader); if (l) out.push({ op: l, index: 0 }); }
    Object.keys(roster.counts).forEach(function (id) {
      var n = roster.counts[id] || 0, op = opById(id);
      if (!op) return;
      for (var i = 0; i < n; i++) out.push({ op: op, index: i });
    });
    return out;
  }

  function keyFor(item) { return item.op.id + "#" + item.index; }

  function shortLabel(g, gi) {
    var raw = g.label || ("选项" + (gi + 1));
    var parts = raw.split("·");
    var tail = parts[parts.length - 1].trim();
    return tail || raw;
  }

  function choiceText(item) {
    var groups = optionGroupsFor(item.op.id);
    if (!groups.length) return "";
    var st = roster.options[keyFor(item)] || {}, parts = [];
    groups.forEach(function (g, gi) {
      if (g.mode === "fixed_combo") {
        if ((g.choices || [])[0]) parts.push("固定 " + choiceLabel(g.choices[0]));
        return;
      }
      var v = st[gi];
      if (v === undefined || v === "" || v === null) parts.push(shortLabel(g, gi) + "：未选");
      else parts.push(choiceLabel(g.choices[v]));
    });
    return parts.join("；");
  }
  function choiceComplete(item) {
    var groups = optionGroupsFor(item.op.id);
    if (!groups.length) return true;
    var st = roster.options[keyFor(item)] || {};
    return groups.every(function (g, gi) {
      if (g.mode === "fixed_combo") return true;
      return st[gi] !== undefined && st[gi] !== "" && st[gi] !== null;
    });
  }

  function renderLoadout() {
    var box = $("#loadout-box");
    if (!box) return;
    var items = selectedOperatives();
    if (!items.length) { box.innerHTML = '<p class="msg">先选好领袖和队员，这里会出现武器/装备选项。</p>'; return; }
    var html = "";
    items.forEach(function (item) {
      var groups = optionGroupsFor(item.op.id);
      if (!groups.length) return;
      var k = keyFor(item), st = roster.options[k] || {};
      html += '<div class="loadout-row"><div class="lo-name">' + esc(item.op.name_zh) +
        (item.index > 0 ? " #" + (item.index + 1) : "") + "</div>";
      groups.forEach(function (g, gi) {
        if (g.mode === "fixed_combo") {
          html += '<div class="lo-fixed"><span>' + esc(shortLabel(g, gi)) + "</span><b>固定：" +
            esc(choiceLabel((g.choices || [])[0] || [])) + "</b></div>";
          return;
        }
        var opts = (g.choices || []).map(function (c, ci) {
          return '<option value="' + ci + '"' + (String(st[gi]) === String(ci) ? " selected" : "") + ">" + esc(choiceLabel(c)) + "</option>";
        }).join("");
        html += '<label class="lo-group"><span>' + esc(shortLabel(g, gi)) + "</span>" +
          '<select data-key="' + esc(k) + '" data-group="' + gi + '"><option value="">（未选）</option>' + opts + "</select></label>";
      });
      html += "</div>";
    });
    box.innerHTML = html || '<p class="msg">这支队没有可选武器组。</p>';
  }

  function updateRoster() {
    var sel = TEAM.selection, total = rosterTotal(), troopers = sel.composition.troopers;
    var leaders = (TEAM.operatives || []).filter(function (o) { return o.role === "leader"; });
    if (!roster.leader && leaders.length === 1) roster.leader = leaders[0].id;

    var lines = [TEAM.meta.name_zh + " · 汉化 " + TEAM.meta.version_zh.label];
    var lOp = roster.leader ? opById(roster.leader) : null;
    var lChoice = lOp ? choiceText({ op: lOp, index: 0 }) : "";
    lines.push("领袖：" + (lOp ? lOp.name_zh + (lChoice ? "（" + lChoice + "）" : "") : "（未选）"));
    var items = selectedOperatives().filter(function (it) { return it.op.role !== "leader"; });
    lines.push("队员：" + (items.length ? items.map(function (it) {
      var c = choiceText(it);
      return it.op.name_zh + (c ? "（" + c + "）" : "");
    }).join("、") : "（未选）"));
    lines.push("装备：" + (roster.equipment.length ? roster.equipment.map(function (id) {
      var all = (TEAM.equipment.faction || []).concat(TEAM.equipment.common || []);
      var hit = all.filter(function (e) { return e.id === id; })[0];
      return hit ? hit.name_zh : id;
    }).join("、") : "（未选）"));
    lines.push("版本：汉化 " + TEAM.meta.version_zh.label + " / GW " + (TEAM.meta.version_en ? TEAM.meta.version_en.updated : ""));
    var sum = $("#roster-summary");
    if (sum) sum.textContent = lines.join("\n");

    var msgs = [];
    if (!roster.leader) msgs.push({ k: "warn", t: "还没有选领袖。" });
    else msgs.push({ k: "ok", t: "领袖：" + (lOp ? lOp.name_zh : "") });
    if (total === troopers) msgs.push({ k: "ok", t: "队员已选满 " + troopers + " 名。" });
    else msgs.push({ k: "warn", t: "还需要选 " + (troopers - total) + " 名队员。" });
    var incomplete = selectedOperatives().filter(function (it) { return !choiceComplete(it); });
    if (incomplete.length) msgs.push({ k: "warn", t: incomplete.length + " 名特工还有武器选项没选（右侧「配装」）。" });
    if (roster.equipment.length > 4) msgs.push({ k: "warn", t: "装备超过 4 项，请减少。" });
    if (!roster.equipment.length) msgs.push({ k: "", t: "未选择装备；额度按任务包（Approved Ops 2025 为 4 项）。" });
    var box = $("#roster-msgs");
    if (box) box.innerHTML = msgs.map(function (m) { return '<div class="msg ' + m.k + '">' + esc(m.t) + "</div>"; }).join("");

    $$(".pick[data-op]").forEach(function (row) {
      var id = row.getAttribute("data-op"), n = roster.counts[id] || 0, max = parseInt(row.getAttribute("data-max"), 10);
      var count = $('[data-count="' + id + '"]', row);
      if (count) count.textContent = n;
      var inc = $('[data-act="inc"]', row);
      if (inc) inc.disabled = n >= max || total >= troopers;
      var dec = $('[data-act="dec"]', row);
      if (dec) dec.disabled = n <= 0;
    });
    $$(".leader-pick input").forEach(function (r) { r.checked = (r.value === roster.leader); });
    $$(".eq-pick").forEach(function (b) {
      var id = b.getAttribute("data-eq"), on = roster.equipment.indexOf(id) !== -1;
      b.setAttribute("aria-pressed", on ? "true" : "false");
      b.disabled = !on && roster.equipment.length >= 4;
    });
    renderLoadout();
  }

  function bindRoster() {
    var troopers = TEAM.selection.composition.troopers;
    document.addEventListener("click", function (ev) {
      var inc = ev.target.closest('[data-act="inc"]');
      var dec = ev.target.closest('[data-act="dec"]');
      if (inc || dec) {
        var row = (inc || dec).closest(".pick[data-op]");
        var id = row.getAttribute("data-op"), max = parseInt(row.getAttribute("data-max"), 10);
        var n = roster.counts[id] || 0;
        if (inc && rosterTotal() < troopers && n < max) roster.counts[id] = n + 1;
        if (dec && n > 0) roster.counts[id] = n - 1;
        updateRoster();
        return;
      }
      var eqBtn = ev.target.closest(".eq-pick");
      if (eqBtn) {
        var eid = eqBtn.getAttribute("data-eq"), i = roster.equipment.indexOf(eid);
        if (i >= 0) roster.equipment.splice(i, 1);
        else if (roster.equipment.length < 4) roster.equipment.push(eid);
        updateRoster();
      }
    });
    document.addEventListener("change", function (ev) {
      var t = ev.target;
      if (t.name === "leader") { roster.leader = t.value; updateRoster(); return; }
      if (t.tagName === "SELECT" && t.getAttribute("data-key")) {
        var key = t.getAttribute("data-key"), gi = t.getAttribute("data-group");
        var st = roster.options[key] || (roster.options[key] = {});
        if (t.value === "") delete st[gi]; else st[gi] = parseInt(t.value, 10);
        updateRoster();
      }
    });
  }

  function copyRoster() {
    var text = ($("#roster-summary") || {}).textContent || "";
    var done = function () {
      var b = $("#copy-roster");
      if (!b) return;
      b.textContent = "已复制";
      setTimeout(function () { b.textContent = "复制摘要"; }, 1400);
    };
    if (navigator.clipboard && navigator.clipboard.writeText) navigator.clipboard.writeText(text).then(done, done);
    else { var ta = document.createElement("textarea"); ta.value = text; document.body.appendChild(ta); ta.select(); try { document.execCommand("copy"); } catch (e) {} ta.remove(); done(); }
  }

  /* ── 关键词浮层 ─────────────────────────────────────────────────────── */
  var tip = null, tipFor = null;

  function closeTip() {
    if (!tip) return;
    tip.hidden = true;
    if (tipFor) tipFor.setAttribute("aria-expanded", "false");
    tipFor = null;
  }

  var CAT_LABEL = {
    weapon_rule: "武器规则", concept: "概念", action: "行动",
    faction_action: "阵营行动", faction_concept: "阵营概念",
    faction_weapon_rule: "阵营武器规则", faction_rule: "阵营规则"
  };

  function showTip(btn) {
    var id = btn.getAttribute("data-kw"), t = TERMS[id];
    if (!t) return;
    if (tipFor === btn) { closeTip(); return; }
    closeTip();
    tipFor = btn;
    btn.setAttribute("aria-expanded", "true");
    var related = (t.related || []).filter(function (r) { return TERMS[r]; })
      .map(function (r) { return '<button type="button" class="kw" data-kw="' + esc(r) + '">' + esc(TERMS[r].term_zh) + "</button>"; }).join("、");
    tip.innerHTML =
      '<div class="tip-head"><b>' + esc(t.term_zh) + "</b>" + (t.term_en ? '<span class="en">' + esc(t.term_en) + "</span>" : "") +
      '<span class="chip" style="margin-left:auto">' + esc(CAT_LABEL[t.category] || t.category || "") + "</span></div>" +
      '<p class="tip-short">' + esc(t.short || "") + "</p>" +
      '<details class="tip-full"><summary>完整条文与来源</summary>' +
        "<p>" + esc(t.full || "") + "</p>" +
        '<div class="tip-src"><span class="chip">来源 ' + esc((t.source && t.source.ref) || "") + "</span>" +
        (t.version ? '<span class="chip">' + esc(t.version) + "</span>" : "") +
        '<span class="chip">作战术语词典</span></div>' +
        (related ? '<p style="margin-top:.4rem">相关：' + related + "</p>" : "") +
      "</details>";
    tip.hidden = false;
    positionTip(btn);
  }

  function positionTip(btn) {
    if (window.innerWidth <= 640) return; // 手机：底部浮层，CSS 定位
    var r = btn.getBoundingClientRect();
    var tw = tip.offsetWidth, th = tip.offsetHeight;
    var left = Math.min(Math.max(8, r.left + r.width / 2 - tw / 2), window.innerWidth - tw - 8);
    var top = r.bottom + 8;
    if (top + th > window.innerHeight - 8) top = Math.max(8, r.top - th - 8);
    tip.style.left = left + "px";
    tip.style.top = top + "px";
  }

  function bindTips() {
    document.addEventListener("mouseover", function (ev) {
      var btn = ev.target.closest(".kw");
      if (btn && window.matchMedia("(hover: hover)").matches) showTip(btn);
    });
    document.addEventListener("mouseout", function (ev) {
      var btn = ev.target.closest(".kw");
      if (btn && window.matchMedia("(hover: hover)").matches) closeTip();
    });
    document.addEventListener("click", function (ev) {
      var btn = ev.target.closest(".kw");
      if (btn) { ev.preventDefault(); showTip(btn); return; }
      if (tip && !tip.hidden && !ev.target.closest(".kw-tip")) closeTip();
    });
    document.addEventListener("keydown", function (ev) {
      if (ev.key === "Escape") { closeTip(); closeOverlay(); }
    });
    window.addEventListener("scroll", function () { if (tip && !tip.hidden && tipFor) positionTip(tipFor); }, { passive: true });
  }

  /* ── 原卡灯箱 / 搜索 ────────────────────────────────────────────────── */
  function openLightbox(name) {
    var box = $("#lightbox");
    if (!box) return;
    $("img", box).src = asset(name);
    $("p", box).textContent = "官方中文原卡（汉化版内嵌图，仅作对照，不替代规则文本）";
    box.hidden = false;
  }
  function closeOverlay() {
    ["#lightbox", "#search"].forEach(function (s) { var el = $(s); if (el) el.hidden = true; });
  }

  var INDEX = [];
  function buildIndex() {
    (TEAM.operatives || []).forEach(function (op) {
      INDEX.push({ kind: "特工", title: op.name_zh + (op.name_en ? " · " + op.name_en : ""), id: "oper-" + op.id, text: (op.abilities || []).map(function (a) { return a.text; }).join(" ") });
      (op.weapons || []).forEach(function (w) {
        INDEX.push({ kind: "武器", title: w.name_zh + " · " + (op.name_zh), id: "oper-" + op.id, text: (w.profiles || []).map(function (p) { return (p.rules || []).map(function (r) { return r.text; }).join(" "); }).join(" ") });
      });
    });
    (TEAM.faction_rules || []).forEach(function (r) { INDEX.push({ kind: "规则", title: r.name_zh, id: "rule-" + r.id, text: r.text }); });
    (TEAM.ploys.strategic || []).forEach(function (p) { INDEX.push({ kind: "战略计谋", title: p.name_zh, id: "ploy-" + p.id, text: p.text }); });
    (TEAM.ploys.firefight || []).forEach(function (p) { INDEX.push({ kind: "交战计谋", title: p.name_zh, id: "ploy-" + p.id, text: p.text }); });
    (TEAM.equipment.faction || []).forEach(function (e) { INDEX.push({ kind: "阵营装备", title: e.name_zh, id: "eq-" + e.id, text: e.text || "" }); });
    (TEAM.equipment.common || []).forEach(function (e) { INDEX.push({ kind: "通用装备", title: e.name_zh, id: "equipment", text: e.limit || "" }); });
    GLOSSARY.forEach(function (t) { INDEX.push({ kind: "关键词", title: t.term_zh + (t.term_en ? " · " + t.term_en : ""), id: "", text: (t.short || "") + " " + (t.full || ""), kw: t.id }); });
  }

  function runSearch(q) {
    var box = $("#search-results");
    if (!box) return;
    q = q.trim().toLowerCase();
    if (!q) { box.innerHTML = ""; return; }
    var hits = INDEX.filter(function (it) {
      return (it.title + " " + (it.text || "")).toLowerCase().indexOf(q) !== -1;
    }).slice(0, 18);
    box.innerHTML = hits.map(function (it, i) {
      return '<button type="button" class="sr" data-idx="' + i + '"><span class="k">' + esc(it.kind) + "</span>" +
        '<span class="t">' + esc(it.title) + "</span></button>";
    }).join("") || '<div class="msg">没有匹配项。</div>';
    $$(".sr", box).forEach(function (b, i) {
      b.addEventListener("click", function () {
        var it = hits[i];
        closeOverlay();
        if (it.kw) {
          var target = $('.kw[data-kw="' + it.kw + '"]');
          if (target) { target.scrollIntoView({ block: "center" }); showTip(target); }
          return;
        }
        var el = document.getElementById(it.id);
        if (el) {
          el.scrollIntoView({ block: "start" });
          el.classList.remove("hl");
          void el.offsetWidth;
          el.classList.add("hl");
        }
      });
    });
  }

  function bindChrome() {
    var tabs = $("#tabs");
    tabs.innerHTML = SECTIONS.map(function (s, i) {
      return '<button type="button" data-target="' + s.id + '"' + (i === 0 ? ' aria-current="true"' : "") + ">" + esc(s.zh) + "</button>";
    }).join("");
    tabs.addEventListener("click", function (ev) {
      var b = ev.target.closest("button[data-target]");
      if (!b) return;
      var el = document.getElementById(b.getAttribute("data-target"));
      if (el) el.scrollIntoView({ block: "start" });
    });

    var spy = new IntersectionObserver(function (entries) {
      entries.forEach(function (en) {
        if (!en.isIntersecting) return;
        $$("#tabs button").forEach(function (b) {
          b.setAttribute("aria-current", b.getAttribute("data-target") === en.target.id ? "true" : "false");
        });
      });
    }, { rootMargin: "-40% 0px -55% 0px" });
    SECTIONS.forEach(function (s) { var el = document.getElementById(s.id); if (el) spy.observe(el); });

    $("#search-open").addEventListener("click", function () {
      var box = $("#search");
      box.hidden = false;
      var input = $("#search-input");
      input.value = "";
      runSearch("");
      setTimeout(function () { input.focus(); }, 30);
    });
    $("#search-input").addEventListener("input", function (ev) { runSearch(ev.target.value); });
    $("#search").addEventListener("click", function (ev) { if (ev.target.id === "search") closeOverlay(); });
    $("#lightbox").addEventListener("click", function (ev) { if (ev.target.id === "lightbox") closeOverlay(); });

    document.addEventListener("click", function (ev) {
      var cardBtn = ev.target.closest("[data-card]");
      if (cardBtn) openLightbox(cardBtn.getAttribute("data-card"));
    });

    var toTop = $("#to-top");
    window.addEventListener("scroll", function () {
      toTop.classList.toggle("show", window.scrollY > 600);
    }, { passive: true });
    toTop.addEventListener("click", function () { window.scrollTo({ top: 0, behavior: "smooth" }); });

    document.addEventListener("click", function (ev) {
      if (ev.target.id === "copy-roster") copyRoster();
      if (ev.target.id === "clear-roster") {
        roster.leader = null; roster.counts = {}; roster.equipment = []; roster.options = {}; updateRoster();
      }
    });
  }

  /* ── 启动 ───────────────────────────────────────────────────────────── */
  function boot() {
    var main = $("#main");
    var html = "";
    SECTIONS.forEach(function (s) {
      var body = "";
      if (s.id === "overview") body = renderOverview();
      if (s.id === "operatives") body = (TEAM.operatives || []).map(operativeCard).join("");
      if (s.id === "rules") body = '<div class="rule-grid">' + renderRules() + "</div>";
      if (s.id === "ploys") body = renderPloys();
      if (s.id === "equipment") body = renderEquipment();
      if (s.id === "errata") body = renderErrata();
      if (s.id === "roster") body = renderRoster();
      html += '<section class="section" id="' + s.id + '">' + sectionHead(s.zh, s.en, s.id === "operatives" ? "共 " + (TEAM.operatives || []).length + " 张" : "") + body + "</section>";
    });
    main.innerHTML = html;

    var tipEl = $("#kw-tip");
    tip = tipEl;

    var m = TEAM.meta;
    $("#foot").innerHTML = '<div class="wrap"><div class="cols">' +
      "<div><h4>数据来源</h4><ul>" +
        "<li>中文：<code>" + esc(TEAM.sources.zh.file) + "</code>（" + esc(TEAM.sources.zh.version) + "）</li>" +
        "<li>英文：<code>" + esc(TEAM.sources.en.file) + "</code>（" + esc(TEAM.sources.en.version) + "）</li>" +
        "<li>核心：<code>" + esc(TEAM.sources.core_rules.file) + "</code>（" + esc(TEAM.sources.core_rules.version) + "）</li>" +
        "<li>抽取：<code>" + esc(TEAM.sources.extracted_at) + "</code></li>" +
      "</ul></div>" +
      "<div><h4>这页做什么</h4><ul>" +
        "<li>帮新手选人、看装备、查关键词、拼编队。</li>" +
        "<li>不算骰、不计分、不自动裁决规则。</li>" +
        "<li>点任意虚线词看解释；点「官方原卡」对原图。</li>" +
      "</ul></div>" +
      "<div><h4>版本与免责</h4><ul>" +
        "<li>汉化 " + esc(m.version_zh.label) + " / GW " + esc(m.version_en ? m.version_en.updated : "") + "</li>" +
        (NO_ART ? "<li>公开版：不含官方美术，立绘位置以排版占位。</li>" : "<li>官方美术版权归 Games Workshop，仅供个人对局使用。</li>") +
      "</ul></div></div>" +
      '<p class="warn">本页是规则整理辅助，<b>不替代官方规则书与官方 FAQ</b>。遇到中英差异或版本冲突，以官方最新英文/任务包为准；正式比赛请与裁判确认。</p></div>';

    bindChrome();
    bindRoster();
    bindTips();
    buildIndex();
    updateRoster();
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", boot);
  else boot();
})();
