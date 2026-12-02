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
        (p.rules || []).forEach(function (r) {
          var term = r.term || r.text;
          if (r.glossary_id && TERMS[r.glossary_id] && evidenceVerified(r.rule_evidence) && evidenceVerified(TERMS[r.glossary_id].rule_evidence)) {
            ruleBits.push(kwButton(r.glossary_id, term));
          } else {
            ruleBits.push('<span class="kw-pending" title="GW官方英文核心规则全文尚未逐条核证；仅显示卡面标签">' + esc(term) + " ⓘ</span>");
          }
        });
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
      var ev = a.rule_evidence;
      var ok = ev && ev.status === "verified" && ev.document && ev.version && ev.page && ev.checked_at && ev.quote_en;
      var body = ok ? rich(a.text) : '<p class="md-warn">本能力未记录可回查的 GW 英文依据；忠实保留来源文本，不另作中译中。</p>' +
        '<details class="pending-text"><summary>查看中文来源原文（参考）</summary>' + rich(a.text) + "</details>";
      return '<div class="ability"><h4>' + esc(a.name_zh) +
        (a.name_en ? ' <span class="en">' + esc(a.name_en) + "</span>" : "") + badge +
        "</h4>" + body + "</div>";
    }).join("");
  }

  var WPN_NAME = {};
  (TEAM.operatives || []).forEach(function (op) {
    (op.weapons || []).forEach(function (w) { WPN_NAME[w.id] = w.name_zh; });
  });
  function choiceLabel(c) {
    return (c || []).map(function (x) { return WPN_NAME[x] || x; }).join(" + ");
  }

  /* ── 多形态（混沌印记）─────────────────────────────────────────────── */
  function marksList() { return TEAM.marks || []; }
  function marksFeature() { return (TEAM.features && TEAM.features.marks) || null; }
  function markById(id) {
    var hit = null;
    marksList().forEach(function (m) { if (m.id === id) hit = m; });
    return hit;
  }
  function markName(id) { var m = markById(id); return m ? m.name_zh : id; }
  function rosterHasMark(id) {
    return (roster.slots || []).some(function (s) { return s.mark === id; });
  }
  function markChoicesFor(op) {
    var f = marksFeature();
    if (!op || !op.mark || op.mark.mode === "none" || !f) return [];
    var ids = (op.mark.choices && op.mark.choices.length) ? op.mark.choices : (f.choices || marksList().map(function (m) { return m.id; }));
    return ids.map(markById).filter(Boolean);
  }
  function markSelectHTML(index) {
    var op = opById(roster.slots[index].id);
    var choices = markChoicesFor(op);
    if (!choices.length) return "";
    var cur = roster.slots[index].mark || "";
    var opts = '<option value="">（未选）</option>' + choices.map(function (m) {
      return '<option value="' + esc(m.id) + '"' + (m.id === cur ? " selected" : "") + ">" + esc(m.name_zh) + "</option>";
    }).join("");
    return '<label class="slot-group slot-mark"><span>印记</span><select data-slot-mark="' + index + '">' + opts + "</select></label>";
  }

  function shortLabel(g, gi) {
    var raw = g.label || ("选项" + (gi + 1));
    var parts = raw.split("·");
    var tail = parts[parts.length - 1].trim();
    return tail || raw;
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
    var ruleVerified = evidenceVerified(r.rule_evidence);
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
      '<div class="rtext">' + (ruleVerified ? rich(r.text) : '<p class="md-warn">没有可回查的 GW 英文依据；下方为来源中文原文，仅作阅读参考，不另行改写。</p>' + rich(r.text)) + "</div>" + diagramHTML + "</div>";
  }

  function ployCard(p) {
    var ployVerified = evidenceVerified(p.rule_evidence);
    var mk = (p.marks || []).map(function (id) {
      return '<span class="mk-badge" title="印记适用标注；规则正文证据待复核">限制标签：' + esc(markName(id)) + "</span>";
    }).join("");
    return '<article class="ploy" id="ploy-' + esc(p.id) + '">' +
      "<h3>" + esc(p.name_zh) + (p.name_en ? '<span class="en">' + esc(p.name_en) + "</span>" : "") +
      mk + '<span class="cp">' + esc(p.cp) + "</span></h3>" +
      '<div class="ptext">' + (ployVerified ? rich(p.text) : '<p class="md-warn">没有可回查的 GW 英文依据；以下忠实保留来源中文规则文本。</p>' + rich(p.text)) + "</div>" +
      (p.plain && p.plain_evidence && p.plain_evidence.status === "verified"
        ? '<details class="plain"><summary>新手看懂 ▸</summary>' + rich(p.plain) + "</details>"
        : p.plain_status === "pending_gw_source_review" ? '<p class="plain-pending">新手说明待按GW英文规则、FAQ/更新与核心规则逐条复核，暂不展示。</p>' : "") + "</article>";
  }

  function evidenceVerified(ev) {
    return !!(ev && ev.status === "verified" && ev.document && ev.version && ev.page && ev.checked_at && ev.quote_en);
  }

  function equipmentCard(e) {
    var ok = evidenceVerified(e.rule_evidence);
    return '<article class="eq" id="eq-' + esc(e.id) + '"><h3>' + esc(e.name_zh) +
      (e.name_en ? '<span class="en">' + esc(e.name_en) + "</span>" : "") +
      (e.limit ? '<span class="lim">' + esc(e.limit) + "</span>" : "") + "</h3>" +
      (e.text ? '<div class="ptext">' + (ok ? rich(e.text) : '<p class="md-warn">没有可回查的 GW 英文依据；以下忠实保留来源中文装备文本。</p>' + rich(e.text)) + "</div>" : "") + "</article>";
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
    { id: "missions", zh: "次要任务", en: "Missions" },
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
          '<span class="chip">GW存档 ' + esc(m.version_en ? m.version_en.updated : "") + "</span>" +
        "</div>" +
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

  /* ── 主题 / 字号 / 打印 ─────────────────────────────────────────────── */
  var THEME_KEY = "kt-theme", FONT_KEY = "kt-font", FS_ORDER = ["s", "m", "l"];
  function applyTheme(t) {
    var light = t === "light";
    document.documentElement.setAttribute("data-theme", light ? "light" : "dark");
    var b = $("#theme-toggle");
    if (b) { b.setAttribute("aria-label", light ? "切换到深色" : "切换到浅色"); b.title = b.getAttribute("aria-label"); }
  }
  function applyFont(f) {
    var i = FS_ORDER.indexOf(f);
    if (i < 0) i = 1;
    document.documentElement.setAttribute("data-fs", FS_ORDER[i]);
    var b = $("#font-toggle");
    if (b) { b.title = "字号：" + { s: "小", m: "标准", l: "大" }[FS_ORDER[i]] + "（点击切换）"; }
  }
  function initChromePrefs() {
    var t = null, f = null;
    try { t = localStorage.getItem(THEME_KEY); f = localStorage.getItem(FONT_KEY); } catch (e) {}
    if (!t) t = (window.matchMedia && window.matchMedia("(prefers-color-scheme: light)").matches) ? "light" : "dark";
    applyTheme(t);
    applyFont(f || "m");
    var tb = $("#theme-toggle");
    if (tb) tb.addEventListener("click", function () {
      var next = document.documentElement.getAttribute("data-theme") === "light" ? "dark" : "light";
      applyTheme(next);
      try { localStorage.setItem(THEME_KEY, next); } catch (e) {}
    });
    var fb = $("#font-toggle");
    if (fb) fb.addEventListener("click", function () {
      var cur = document.documentElement.getAttribute("data-fs") || "m";
      var next = FS_ORDER[(FS_ORDER.indexOf(cur) + 1) % FS_ORDER.length];
      applyFont(next);
      try { localStorage.setItem(FONT_KEY, next); } catch (e) {}
    });
    var pb = $("#print-deck");
    if (pb) pb.addEventListener("click", function () { window.print(); });
  }

  /* ── 队伍特色模块 ───────────────────────────────────────────────────── */
  function moduleIds() { return (TEAM.features && TEAM.features.modules) || []; }
  function mountModules() {
    var ids = moduleIds();
    if (!ids.length) return;
    var root = $("#module-root");
    if (!root) return;
    var REG = window.KT_MODULES || {};
    root.innerHTML = ids.map(function (id) {
      var mod = REG[id];
      if (!mod) return '<p class="md-note">缺少模块：' + esc(id) + "</p>";
      return '<div class="md-panel" data-module="' + esc(id) + '" style="margin-bottom:.9rem">' +
        '<div class="md-title"><h3>' + esc(mod.title || id) + "</h3>" +
        (mod.hint ? '<span class="hint">' + esc(mod.hint) + "</span>" : "") + "</div>" +
        (mod.html ? mod.html(TEAM) : "") + "</div>";
    }).join("");
    ids.forEach(function (id) {
      var mod = REG[id];
      var el = root.querySelector('[data-module="' + id + '"]');
      if (mod && mod.bind && el) mod.bind(el, TEAM);
    });
  }

  /* ── 编队（槽位式：领袖槽 + 队员槽 + 装备 + 战术）──────────────────── */
  var FEATURES = TEAM.features || {};
  var RKEY = "kt-roster-" + ((TEAM.meta && TEAM.meta.slug) || "team");
  var roster = { slots: [], equipment: ["", "", "", ""], missions: { crit: "", tac: "" }, tactics: { primary: "", secondary: "", extra: "" } };

  function leadersList() { return (TEAM.operatives || []).filter(function (o) { return o.role === "leader"; }); }
  function troopersList() { return (TEAM.operatives || []).filter(function (o) { return o.role === "trooper"; }); }
  function comp() { return TEAM.selection.composition || {}; }
  function slotCount() { return (comp().leaders || 1) + (comp().troopers || 0); }
  function opById(id) { var r = null; (TEAM.operatives || []).forEach(function (o) { if (o.id === id) r = o; }); return r; }
  function eqPool() {
    var keys = (FEATURES.equipment && FEATURES.equipment.pool) || ["faction", "common"], out = [];
    keys.forEach(function (k) { (TEAM.equipment[k] || []).forEach(function (x) { out.push(x); }); });
    return out;
  }
  function eqSlots() { return (FEATURES.equipment && FEATURES.equipment.slots) || 4; }

  function resetRoster() {
    roster.slots = [];
    var defMark = (marksFeature() && marksFeature().default) || "";
    for (var i = 0; i < slotCount(); i++) roster.slots.push({ id: "", choices: {}, mark: defMark });
    roster.equipment = ["", "", "", ""];
    roster.missions = { crit: "", tac: "" };
    roster.tactics = { primary: "", secondary: "", extra: "" };
  }
  function saveRoster() { try { localStorage.setItem(RKEY, JSON.stringify(roster)); } catch (e) {} }
  function loadRoster() {
    resetRoster();
    try {
      var raw = localStorage.getItem(RKEY);
      if (!raw) return;
      var r = JSON.parse(raw);
      if (!r || !Array.isArray(r.slots) || r.slots.length !== slotCount()) return;
      roster.slots = r.slots.map(function (s) { return { id: s.id || "", choices: s.choices || {}, mark: s.mark || "" }; });
      var pool = eqPool().map(function (e) { return e.id; });
      var saved = (r.equipment || []);
      roster.equipment = [];
      for (var k = 0; k < eqSlots(); k++) {
        var v = Array.isArray(saved) ? saved[k] : null;
        roster.equipment.push(v && pool.indexOf(v) !== -1 ? v : "");
      }
      roster.tactics = { primary: (r.tactics || {}).primary || "", secondary: (r.tactics || {}).secondary || "", extra: (r.tactics || {}).extra || "" };
      roster.missions = { crit: (r.missions || {}).crit || "", tac: (r.missions || {}).tac || "" };
    } catch (e) {}
  }
  function usedBy(id, exceptIndex) {
    return roster.slots.some(function (s, i) { return i !== exceptIndex && s.id === id; });
  }

  function slotSelectHTML(index) {
    var isLeader = index < (comp().leaders || 1);
    var pool = isLeader ? leadersList() : troopersList();
    var cur = roster.slots[index].id;
    var opts = '<option value="">（空）</option>' + pool.map(function (o) {
      var taken = !o.repeatable && usedBy(o.id, index);
      return '<option value="' + esc(o.id) + '"' + (o.id === cur ? " selected" : "") + (taken ? " disabled" : "") + ">" +
        esc(o.name_zh) + (o.repeatable ? "（可重复）" : "") + "</option>";
    }).join("");
    return '<select data-slot="' + index + '">' + opts + "</select>";
  }

  function slotGroupsHTML(index) {
    var op = opById(roster.slots[index].id);
    if (!op) return "";
    var groups = optionGroupsFor(op.id);
    if (!groups.length) return '<div class="slot-note">固定武器，无换装选项</div>';
    var ch = roster.slots[index].choices || {};
    return groups.map(function (g, gi) {
      if (g.mode === "fixed_combo") {
        return '<div class="slot-fixed">' + esc(shortLabel(g, gi)) + "：固定 " +
          esc(choiceLabel((g.choices || [])[0] || [])) + "</div>";
      }
      var cur = ch[gi];
      var opts = (g.choices || []).map(function (c, ci) {
        return '<option value="' + ci + '"' + (String(cur) === String(ci) ? " selected" : "") + ">" + esc(choiceLabel(c)) + "</option>";
      }).join("");
      return '<label class="slot-group"><span>' + esc(shortLabel(g, gi)) + "</span>" +
        '<select data-slot-group="' + index + ":" + gi + '"><option value="">（未选）</option>' + opts + "</select></label>";
    }).join("");
  }

  function slotHTML(index) {
    var isLeader = index < (comp().leaders || 1);
    var op = opById(roster.slots[index].id);
    var fb = op ? (asset(op.fullbody) || asset(op.art)) : "";
    var tag = isLeader ? "领袖" : "队员 " + (index - (comp().leaders || 1) + 1);
    return '<div class="slot' + (isLeader ? " slot--leader" : "") + '">' +
      '<div class="slot-head"><span class="slot-tag">' + tag + "</span>" + slotSelectHTML(index) +
      (op && fb ? '<img class="slot-thumb" src="' + fb + '" alt="" loading="lazy">' : "") + "</div>" +
      '<div class="slot-body">' + slotGroupsHTML(index) + markSelectHTML(index) + "</div></div>";
  }

  function eqChosen() { return roster.equipment.filter(function (x) { return !!x; }); }

  function equipmentHTML() {
    var faction = (TEAM.equipment.faction || []), common = (TEAM.equipment.common || []);
    function options(currentId, slotIndex) {
      function opt(e) {
        var used = roster.equipment.some(function (x, i) { return i !== slotIndex && x === e.id; });
        return '<option value="' + esc(e.id) + '"' + (e.id === currentId ? " selected" : "") + (used ? " disabled" : "") + ">" +
          esc(e.name_zh) + "</option>";
      }
      return '<option value="">（空）</option>' +
        '<optgroup label="专属装备">' + faction.map(opt).join("") + "</optgroup>" +
        '<optgroup label="通用装备">' + common.map(opt).join("") + "</optgroup>";
    }
    var rows = "";
    for (var i = 0; i < eqSlots(); i++) {
      rows += '<label class="slot-group"><span>装备 ' + (i + 1) + "</span>" +
        '<select data-eq-slot="' + i + '">' + options(roster.equipment[i] || "", i) + "</select></label>";
    }
    return '<div class="eq-selects">' + rows + "</div>";
  }

  function tacticsHTML() {
    var t = FEATURES.tactics;
    if (!t) return "";
    var list = TEAM.tactics || [];
    function sel(key, label) {
      var cur = roster.tactics[key] || "";
      var opts = '<option value="">（未选）</option>' + list.map(function (x) {
        return '<option value="' + esc(x.name_zh) + '"' + (x.name_zh === cur ? " selected" : "") + ">" + esc(x.name_zh) + "</option>";
      }).join("");
      return '<label class="tactic-row"><span>' + esc(label) + "</span><select data-tactic=\"" + key + "\">" + opts + "</select></label>";
    }
    var html = '<div class="tactic-box">' + sel("primary", t.primary_label || "首要") + sel("secondary", t.secondary_label || "次要");
    var leader = roster.slots[0] && opById(roster.slots[0].id);
    if (t.extra && leader && (t.extra.operatives || []).indexOf(leader.id) !== -1) html += sel("extra", t.extra.label || "额外战术");
    html += "</div>";
    if (t.note) html += '<p class="meta">' + esc(t.note) + "</p>";
    return html;
  }

  function slotChoiceText(index) {
    var op = opById(roster.slots[index].id);
    if (!op) return "";
    var groups = optionGroupsFor(op.id), ch = roster.slots[index].choices || {}, parts = [];
    groups.forEach(function (g, gi) {
      if (g.mode === "fixed_combo") { parts.push("固定 " + choiceLabel((g.choices || [])[0] || [])); return; }
      var v = ch[gi];
      parts.push(v !== undefined && v !== "" ? choiceLabel(g.choices[v]) : shortLabel(g, gi) + "：未选");
    });
    var mk = roster.slots[index] && roster.slots[index].mark ? "印记 " + markName(roster.slots[index].mark) : "";
    if (mk) parts.unshift(mk);
    return op.name_zh + (parts.length ? "（" + parts.join("；") + "）" : "");
  }

  function rosterSummary() {
    var lines = [TEAM.meta.name_zh + " · 汉化 " + TEAM.meta.version_zh.label];
    lines.push("领袖：" + (roster.slots[0] && roster.slots[0].id ? slotChoiceText(0) : "（未选）"));
    var troopers = [];
    for (var i = (comp().leaders || 1); i < roster.slots.length; i++) if (roster.slots[i].id) troopers.push(slotChoiceText(i));
    lines.push("队员：" + (troopers.length ? troopers.join("、") : "（未选）"));
    lines.push("装备（" + eqChosen().length + "/" + eqSlots() + "）：" + (eqChosen().length ? eqChosen().map(function (id) {
      var hit = eqPool().filter(function (e) { return e.id === id; })[0];
      return hit ? hit.name_zh : id;
    }).join("、") : "（未选）"));
    var t = FEATURES.tactics;
    if (t) {
      var tp = [];
      if (roster.tactics.primary) tp.push((t.primary_label || "首要") + " " + roster.tactics.primary);
      if (roster.tactics.secondary) tp.push((t.secondary_label || "次要") + " " + roster.tactics.secondary);
      if (roster.tactics.extra) tp.push(((t.extra && t.extra.label) || "额外") + " " + roster.tactics.extra);
      lines.push("战团战术：" + (tp.length ? tp.join(" / ") : "（未选）"));
    }
    if (window.MISSIONS) {
      var nm = [];
      if (roster.missions.crit) nm.push("关键 " + missionName(roster.missions.crit));
      if (roster.missions.tac) nm.push("战术 " + missionName(roster.missions.tac));
      lines.push("任务 op：" + (nm.length ? nm.join("／") : "（未选；Crit Op 双方共用，Tac Op 各选 1）"));
    }
    lines.push("版本：汉化 " + TEAM.meta.version_zh.label + " / GW " + (TEAM.meta.version_en ? TEAM.meta.version_en.updated : ""));
    return lines.join("\n");
  }

  function rosterMessages() {
    var msgs = [], filled = roster.slots.filter(function (s) { return s.id; }).length;
    if (!roster.slots[0].id) msgs.push({ k: "warn", t: "还没有选领袖。" });
    if (filled < slotCount()) msgs.push({ k: "warn", t: "还有 " + (slotCount() - filled) + " 个位置空着。" });
    else msgs.push({ k: "ok", t: "编成完整：" + (comp().leaders || 1) + " 领袖 + " + (comp().troopers || 0) + " 队员。" });
    var missing = 0;
    roster.slots.forEach(function (s) {
      var op = opById(s.id);
      if (!op) return;
      optionGroupsFor(op.id).forEach(function (g, gi) {
        if (g.mode === "fixed_combo") return;
        var v = (s.choices || {})[gi];
        if (v === undefined || v === "") missing++;
      });
    });
    if (missing) msgs.push({ k: "warn", t: missing + " 个武器选项还没选。" });
    msgs.push(eqChosen().length >= eqSlots()
      ? { k: "ok", t: "装备已选满 " + eqSlots() + " 项。" }
      : { k: "", t: "装备已选 " + eqChosen().length + "/" + eqSlots() + "（专属与通用可自由混合）。" });
    var t = FEATURES.tactics;
    if (t) {
      if (!roster.tactics.primary || !roster.tactics.secondary) msgs.push({ k: "warn", t: "战团战术还没选齐（首要 + 次要）。" });
      else if (roster.tactics.primary === roster.tactics.secondary) msgs.push({ k: "warn", t: "首要与次要选了同一项，同名效果只生效一次。" });
    }
    return msgs;
  }

  function renderRoster() {
    var eq = FEATURES.equipment || {};
    return '<h3 class="roster-title">编队工具 · ' + (comp().leaders || 1) + " 领袖 + " + (comp().troopers || 0) + " 队员</h3>" +
      '<div class="roster">' +
        '<div class="panel"><h3>编成 <span class="hint">先选领袖，再填队员</span></h3><div id="slot-box"></div></div>' +
        '<div class="panel"><h3>' + esc(eq.title || "战前装备") + ' <span class="hint" id="eq-count"></span></h3>' +
          '<p class="meta">' + esc(eq.note || "同一选项每局限选一次。") + "</p><div id=\"eq-box\"></div>" +
          (FEATURES.tactics ? '<h3 style="margin-top:.9rem">' + esc(FEATURES.tactics.label || "战团战术") + '</h3><div id="tactic-box"></div>' : "") +
          (window.MISSIONS ? '<h3 style="margin-top:.9rem">次要任务 <span class="hint">2 选，按任务包规则</span></h3><div id="mission-picks"></div>' : "") +
          '<h3 style="margin-top:.9rem">编队摘要</h3><div class="summary" id="roster-summary"></div>' +
          '<div class="msgs" id="roster-msgs"></div>' +
          '<div class="btn-row"><button type="button" class="btn" id="copy-roster">复制摘要</button>' +
          '<button type="button" class="btn ghost" id="clear-roster">清空</button></div></div>' +
      "</div>";
  }

  function touchRoster() {
    var cnt = $("#eq-count");
    var mp = $("#mission-picks"); if (mp && window.MISSIONS) refreshMissionPicks();
    if (cnt) cnt.textContent = eqChosen().length + "/" + eqSlots();
    var sum = $("#roster-summary");
    if (sum) sum.textContent = rosterSummary();
    var msg = $("#roster-msgs");
    if (msg) msg.innerHTML = rosterMessages().map(function (m) { return '<div class="msg ' + m.k + '">' + esc(m.t) + "</div>"; }).join("");
    saveRoster();
  }

  function refreshSlots() {
    var box = $("#slot-box");
    if (box) box.innerHTML = roster.slots.map(function (_, i) { return slotHTML(i); }).join("");
  }
  function refreshTactics() {
    var tc = $("#tactic-box");
    if (tc) tc.innerHTML = tacticsHTML();
  }
  function refreshRoster() {
    refreshSlots();
    var eq = $("#eq-box");
    if (eq) eq.innerHTML = equipmentHTML();
    refreshTactics();
    refreshMissionPicks();
    touchRoster();
  }

  function bindRoster() {
    document.addEventListener("change", function (ev) {
      var t = ev.target;
      if (!t.getAttribute) return;
      var slotAttr = t.getAttribute("data-slot");
      if (slotAttr !== null && slotAttr !== undefined && slotAttr !== "") {
        var i = parseInt(slotAttr, 10);
        roster.slots[i] = { id: t.value, choices: {}, mark: (marksFeature() && marksFeature().default) || "" };
        if (i === 0) roster.tactics.extra = "";
        refreshSlots();
        if (i === 0) refreshTactics();
        touchRoster();
        return;
      }
      var grp = t.getAttribute("data-slot-group");
      if (grp) {
        var parts = grp.split(":");
        var idx = parseInt(parts[0], 10), gi = parseInt(parts[1], 10);
        var ch = roster.slots[idx].choices || (roster.slots[idx].choices = {});
        if (t.value === "") delete ch[gi]; else ch[gi] = parseInt(t.value, 10);
        refreshSlots();
        touchRoster();
        return;
      }
      var mSlot = t.getAttribute("data-roster-mission");
      if (mSlot !== null && mSlot !== "") { roster.missions[mSlot] = t.value; refreshMissionPicks(); touchRoster(); return; }
      var mkSlot = t.getAttribute("data-slot-mark");
      if (mkSlot !== null && mkSlot !== "") {
        roster.slots[parseInt(mkSlot, 10)].mark = t.value;
        touchRoster();
        return;
      }
      var tac = t.getAttribute("data-tactic");
      if (tac) { roster.tactics[tac] = t.value; touchRoster(); return; }
      var eqs = t.getAttribute("data-eq-slot");
      if (eqs !== null && eqs !== "") {
        roster.equipment[parseInt(eqs, 10)] = t.value;
        var eb = $("#eq-box"); if (eb) eb.innerHTML = equipmentHTML();
        touchRoster();
      }
    });
    document.addEventListener("click", function (ev) {
      var eq = ev.target.closest(".eq-pick");
      if (eq) {
        var id = eq.getAttribute("data-eq"), i = roster.equipment.indexOf(id);
        if (i >= 0) roster.equipment.splice(i, 1);
        else if (roster.equipment.length < eqSlots()) roster.equipment.push(id);
        refreshRoster();
        return;
      }
      if (ev.target.id === "copy-roster") copyRoster();
      if (ev.target.id === "clear-roster") { resetRoster(); refreshRoster(); }
    });
  }

  function copyRoster() {
    var el = $("#roster-summary");
    var text = el ? el.textContent : "";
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
    if (!t || !t.rule_evidence || t.rule_evidence.status !== "verified") return;
    if (tipFor === btn) { closeTip(); return; }
    closeTip();
    tipFor = btn;
    btn.setAttribute("aria-expanded", "true");
    if (!evidenceVerified(t.rule_evidence)) {
      btn.setAttribute("aria-expanded", "true");
      tip.innerHTML = '<div class="tip-head"><b>' + esc(t.term_zh) + "</b></div>" +
        '<p class="tip-short">GW官方英文核心规则全文尚未逐条核验；此词条不可用于裁决。</p>' +
        '<p class="tip-src"><span class="chip">内部引用 ' + esc(t.id) + "（不是GW来源定位）</span></p>";
      tip.hidden = false;
      positionTip(btn);
      return;
    }
    var related = (t.related || []).filter(function (r) { return TERMS[r]; })
      .map(function (r) { return '<button type="button" class="kw" data-kw="' + esc(r) + '">' + esc(TERMS[r].term_zh) + "</button>"; }).join("、");
    tip.innerHTML =
      '<div class="tip-head"><b>' + esc(t.term_zh) + "</b>" + (t.term_en ? '<span class="en">' + esc(t.term_en) + "</span>" : "") +
      '<span class="chip" style="margin-left:auto">' + esc(CAT_LABEL[t.category] || t.category || "") + "</span></div>" +
      '<p class="tip-short">' + esc(t.evidence_status === "pending_official_core_text" ? "该规则释义待GW英文核心规则全文核验；请勿用此词条裁决。" : (t.short || "")) + "</p>" +
      '<details class="tip-full"><summary>' + (t.evidence_status === "pending_official_core_text" ? "查看草案文本（未核，不作裁决）" : "完整条文与来源") + "</summary>" +
        (t.evidence_status === "pending_official_core_text" ? '<p>以下为旧中文精校稿摘要，仅作查找线索，未取得当前GW英文核心规则原文逐条核对。\n' + esc(t.full || "") + "</p>" : "<p>" + esc(t.full || "") + "</p>") +
        '<div class="tip-src"><span class="chip">证据 ' + esc((t.source && t.source.ref) || "待补GW文件定位") + "</span>" +
        (t.evidence_status ? '<span class="chip">' + esc(t.evidence_status) + "</span>" : "") +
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
    if (window.MISSIONS) {
      (window.MISSIONS.groups || []).forEach(function (g) {
        (g.items || []).forEach(function (it) {
          INDEX.push({ kind: "次要任务·" + g.name_zh, title: it.name_zh, id: "mission-" + it.id, text: it.text || "" });
        });
      });
    }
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
    tabs.innerHTML = allSections().map(function (s, i) {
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
    allSections().forEach(function (s) { var el = document.getElementById(s.id); if (el) spy.observe(el); });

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

  }

  /* ── 次要任务（共享任务包，与队伍无关）──────────────────────────── */
  /* ── 任务系统（认证行动 2025 正确结构）────────────────────────────
     双方共用 1 张 Crit Op；击杀产生 Kill Op 分数（固定计分表）；
     各自秘密选 1 张 Tac Op，且必须来自本队允许的原型。          */
  var ARCH_LABEL = { "搜索与摧毁": "seek", "侦察": "recon", "安全保护": "security", "安全防护": "security", "渗透": "infil" };
  function tacArch(id) {
    var n = parseInt(String(id).replace(/\D/g, ""), 10);
    if (n >= 201 && n <= 203) return "seek";
    if (n >= 204 && n <= 206) return "recon";
    if (n >= 207 && n <= 209) return "security";
    if (n >= 210 && n <= 212) return "infil";
    return "";
  }
  function teamArchs() {
    var out = [];
    (TEAM.meta.prototype || []).forEach(function (p) { var a = ARCH_LABEL[p]; if (a) out.push(a); });
    return out;
  }
  function missionGroups() {
    var M = window.MISSIONS;
    if (!M) return null;
    var g = {};
    (M.groups || []).forEach(function (x) { g[x.id] = x; });
    return g;
  }
  function tacAllowed(it) {
    var archs = teamArchs();
    if (!archs.length) return false;
    var a = tacArch(it.id);
    return !!a && archs.indexOf(a) !== -1;
  }
  function missionName(id) {
    var hit = null;
    (window.MISSIONS.groups || []).forEach(function (g) { (g.items || []).forEach(function (it) { if (it.id === id) hit = it; }); });
    return hit ? hit.name_zh : id;
  }

  function renderMissions() {
    var M = window.MISSIONS;
    if (!M) return '<p class="md-note">缺少任务包数据。</p>';
    var g = missionGroups() || {};
    var crit = (g.crit && g.crit.items) || [], tac = (g.tac && g.tac.items) || [];
    var roles = (TEAM.meta.prototype || []).map(function (p) { return '<span class="chip accent">' + esc(p) + "</span>"; }).join("");
    function missionCard(it, extra) {
      var pending = it.render_status === "pending_official_full_text" || it.confidence === "low";
    return '<article class="mission" id="mission-' + esc(it.id) + '">' +
        '<div class="m-head"><b>' + esc(it.name_zh) + "</b>" + (extra || "") +
        (it.vp ? '<span class="m-vp">' + esc(it.vp) + " VP</span>" : "") + "</div>" +
        (pending ? '<p class="md-warn">GW当前英文任务卡全文未完成核对；以下是中文整理稿参考，不作为已核定判例/计分依据。</p>' : "") +
        '<div class="m-text">' + rich(it.text || "") + "</div>" + "</article>";
    }
    var tacCards = tac.map(function (it) { return missionCard(it, tacAllowed(it) ? "" : '<span class="m-bad">本队原型不可选</span>'); }).join("");
    return '<p class="meta">' + esc(M.note || "") + "　来源：" + esc(M.version || M.pack || "") + "</p>" +
      '<p class="md-warn">GW 2026-12-01 官方公告已把「主宰」额外计分门槛从 12 Wounds 改为 13 Wounds。因当前缺少更新后的完整GW任务卡，任务正文仅作参考；标为待核的正文/分数不得用于正式裁决。</p>' +
      '<div class="chips" style="margin:.2rem 0 .7rem"><span class="chip">本队原型</span>' + (roles || '<span class="chip">—</span>') +
        '<span class="chip">Crit Op 共用 · Tac Op 各选 1</span></div>' +
      '<details class="mgroup" open><summary><b>关键行动 op</b><span class="en">Crit Op</span>' +
        '<span class="sub-count">' + crit.length + ' 张 · 双方共用</span><span class="mgroup-hint">每局双方共用 1 张</span></summary>' +
        '<div class="mission-grid">' + crit.map(function (it) { return missionCard(it); }).join("") + "</div></details>" +
      '<details class="mgroup"><summary><b>战术行动 op</b><span class="en">Tac Op</span>' +
        '<span class="sub-count">' + tac.length + ' 张 · 各选 1</span><span class="mgroup-hint">点击展开</span></summary>' +
        '<div class="mission-grid">' + tacCards + "</div></details>" +
      '<details class="mgroup"><summary><b>击杀行动 op</b><span class="en">Kill Op</span>' +
        '<span class="sub-count">固定计分表</span><span class="mgroup-hint">点击展开</span></summary>' +
        '<div class="mission-grid"><article class="mission"><div class="m-head"><b>击杀行动 op（Kill Op）</b></div>' +
        '<div class="m-text"><p>击杀行动 op 不是卡：它是双方共用的固定计分表，按你残废敌方特工的等级累计 VP（每升一级 1VP，最高 5 级；结束时等级较高的一方再 +1VP）。</p>' +
        '<p>与 Crit Op / Tac Op 分开计分；具体等级数值见总规第四章「击杀行动 op」条（KT-OP-010）。</p></div></article></div></details>';
  }

  /* 编队：Crit Op（共用，记录用）+ Tac Op（本人秘密选 1，受原型限制）*/
  function missionOptionsHTML(kind, current) {
    var g = missionGroups() || {};
    var items = kind === "crit" ? ((g.crit && g.crit.items) || []) : ((g.tac && g.tac.items) || []);
    return '<option value="">（未选）</option>' + items.map(function (it) {
      var dis = kind === "tac" && !tacAllowed(it);
      return '<option value="' + esc(it.id) + '"' + (it.id === current ? " selected" : "") + (dis ? " disabled" : "") + ">" +
        esc(it.name_zh) + (dis ? "（本队原型不可选）" : "") + "</option>";
    }).join("");
  }
  function refreshMissionPicks() {
    var box = $("#mission-picks");
    if (!box) return;
    if (!window.MISSIONS) { box.innerHTML = '<p class="meta">缺少任务包数据。</p>'; return; }
    box.innerHTML =
      '<label class="slot-group"><span>共用 Crit Op</span><select data-roster-mission="crit">' + missionOptionsHTML("crit", roster.missions.crit) + "</select></label>" +
      '<p class="meta">Crit Op 由对局双方共同使用同一张；这里仅记录对局已确定的任务，不是双方各选一张。</p>' +
      '<label class="slot-group"><span>战术行动</span><select data-roster-mission="tac">' + missionOptionsHTML("tac", roster.missions.tac) + "</select></label>";
  }

  /* ── 启动 ───────────────────────────────────────────────────────────── */
  function allSections() {
    var list = SECTIONS.slice();
    if (!window.MISSIONS) list = list.filter(function (x) { return x.id !== "missions"; });
    if (moduleIds().length) list.splice(list.length - 2, 0, { id: "team-modules", zh: "队伍特色", en: "Team" });
    return list;
  }

  function boot() {
    var homeLink = $("#home-link");
    if (homeLink) {
      var path = window.location.pathname;
      var dir = path.slice(0, path.lastIndexOf("/") + 1);
      var fallback = "#overview";
      homeLink.href = fallback; // 离线单文件打开：稳妥回到本页总览，不依赖旁边有 index.html
      if (window.location.hostname.endsWith("github.io")) {
        var parts = path.split("/").filter(Boolean);
        var repoRoot = parts.length >= 1 ? "/" + parts[0] + "/" : "/";
        homeLink.href = repoRoot;
      } else if (path.indexOf("/site/") >= 0) {
        var basePath = dir + "index.html";
        fetch(basePath, { method: "HEAD", cache: "no-store" }).then(function (r) {
          if (r && r.ok) homeLink.href = basePath;
        }).catch(function () {});
      }
    }
    var main = $("#main");
    var html = "";
    allSections().forEach(function (s) {
      var body = "";
      if (s.id === "overview") body = renderOverview();
      if (s.id === "operatives") body = (TEAM.operatives || []).map(operativeCard).join("");
      if (s.id === "rules") body = '<div class="rule-grid">' + renderRules() + "</div>";
      if (s.id === "ploys") body = renderPloys();
      if (s.id === "equipment") body = renderEquipment();
      if (s.id === "errata") body = renderErrata();
      if (s.id === "roster") body = renderRoster();
      if (s.id === "missions") body = renderMissions();
      if (s.id === "team-modules") body = '<div id="module-root"></div>';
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
        "<li>汉化 " + esc(m.version_zh.label) + " / GW本地快照 " + esc(m.version_en ? m.version_en.updated : "") + "</li>" +
        "<li>GW当前版本核验：" + esc((m.rule_review && m.rule_review.status === "verified_snapshot") ? "已核对快照（不保证未有更新）" : "待核当前在线版本；本页不是官方最新版证明") + "</li>" +
        (NO_ART ? "<li>公开版：不含官方美术，立绘位置以排版占位。</li>" : "<li>官方美术版权归 Games Workshop，仅供个人对局使用。</li>") +
      "</ul></div></div>" +
      '<p class="warn">本页是规则整理辅助，<b>不替代官方规则书与官方 FAQ</b>。遇到中英差异或版本冲突，以官方最新英文/任务包为准；正式比赛请与裁判确认。</p></div>';

    initChromePrefs();
    bindChrome();
    bindRoster();
    bindTips();
    buildIndex();
    loadRoster();
    refreshRoster();
    mountModules();
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", boot);
  else boot();
})();
