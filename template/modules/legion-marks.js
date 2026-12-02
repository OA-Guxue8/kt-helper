/* 军团专属模块：混沌印记速查
 * 契约：window.KT_MODULES[id] = { title, hint, html(team), bind(root, team) }
 */
window.KT_MODULES = window.KT_MODULES || {};

(function () {
  var TERMS = {};

  function esc(s) {
    return String(s == null ? "" : s)
      .replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;").replace(/'/g, "&#39;");
  }

  function rich(text) {
    var lines = String(text || "").split("\n"), buf = [], inList = false;
    lines.forEach(function (raw) {
      var line = raw.trim();
      if (!line) { if (inList) { buf.push("</ul>"); inList = false; } return; }
      if (line.charAt(0) === "•" || line.indexOf("- ") === 0) {
        if (!inList) { buf.push("<ul>"); inList = true; }
        buf.push("<li>" + esc(line.replace(/^[•-]\s*/, "")) + "</li>");
      } else {
        if (inList) { buf.push("</ul>"); inList = false; }
        buf.push("<p>" + esc(line) + "</p>");
      }
    });
    if (inList) buf.push("</ul>");
    return buf.join("");
  }

  function ploysForMark(team, markId) {
    var out = [];
    ["strategic", "firefight"].forEach(function (k) {
      ((team.ploys || {})[k] || []).forEach(function (p) {
        if ((p.marks || []).indexOf(markId) !== -1) out.push(p);
      });
    });
    return out;
  }

  window.KT_MODULES["legion-marks"] = {
    title: "混沌印记",
    hint: "军团专属：印记能力速查；计谋是否可用以其完整规则及本局状态为准",
    html: function (team) {
      var feat = (team.features || {}).marks || {};
      var marks = team.marks || [];
      if (!marks.length) return '<p class="md-note">这份数据里没有印记定义。</p>';
      var cards = marks.map(function (m) {
        var mev = m.rule_evidence || {};
        var mverified = mev.status === "verified" && mev.document && mev.version && mev.page && mev.checked_at && mev.quote_en;
        var abil = (m.abilities || []).map(function (a) {
          var ev = a.rule_evidence || m.rule_evidence;
          var verified = ev && ev.status === "verified" && ev.document && ev.version && ev.page && ev.checked_at && ev.quote_en;
          var body = verified ? rich(a.text) : '<p class="md-warn">印记能力来源尚未记录GW英文引文和页码；正文以卡面/中文文件参考，不另作解释。</p>' +
            '<details class="pending-text"><summary>查看来源文本参考</summary>' + rich(a.text) + "</details>";
          return '<div class="ability"><h4>' + esc(a.name_zh) +
            (a.name_en ? ' <span class="en">' + esc(a.name_en) + "</span>" : "") +
            "</h4>" + body + "</div>";
        }).join("");
        var ploys = ploysForMark(team, m.id);
        var ployHTML = ploys.length
          ? '<div class="mk-ploys">印记限制相关计谋（本队数据标签；具体适用条件以计谋规则原文为准）：' + ploys.map(function (p) {
              return '<a href="#ploy-' + esc(p.id) + '">' + esc(p.name_zh) + "</a>";
            }).join("、") + "</div>"
          : '<div class="mk-ploys">此印记未列为任何计谋的显式限制；使用前仍须读完整计谋规则。</div>';
        var kws = (m.keywords || []).map(function (k) { return '<span class="chip">' + esc(k) + "</span>"; }).join("");
        return '<article class="mark-card" id="mark-' + esc(m.id) + '">' +
          "<h4>" + esc(m.name_zh) + (m.name_en ? '<span class="en">' + esc(m.name_en) + "</span>" : "") + "</h4>" +
          (m.short_status === "verified" && m.short ? '<p class="mk-short">' + esc(m.short) + "</p>" : "") +
          abil + ployHTML +
          (kws ? '<div class="mk-kws">' + kws + "</div>" : "") +
          "</article>";
      }).join("");
      return '<p class="md-note">' + esc(feat.note || "混沌印记为队伍特有选择。以下内容按本队数据整理；未标明GW英文页码/引文者仅供查看，不能独立作为裁决依据。") + "</p>" +
        '<div class="mark-grid">' + cards + "</div>";
    },
    bind: function () { /* 纯展示，无交互 */ }
  };
})();
