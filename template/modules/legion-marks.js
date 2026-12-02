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
    hint: "军团专属：每名特工选一个印记；印记决定可用计谋",
    html: function (team) {
      var feat = (team.features || {}).marks || {};
      var marks = team.marks || [];
      if (!marks.length) return '<p class="md-note">这份数据里没有印记定义。</p>';
      var cards = marks.map(function (m) {
        var abil = (m.abilities || []).map(function (a) {
          return '<div class="ability"><h4>' + esc(a.name_zh) +
            (a.name_en ? ' <span class="en">' + esc(a.name_en) + "</span>" : "") +
            "</h4>" + rich(a.text) + "</div>";
        }).join("");
        var ploys = ploysForMark(team, m.id);
        var ployHTML = ploys.length
          ? '<div class="mk-ploys">可用计谋：' + ploys.map(function (p) {
              return '<a href="#ploy-' + esc(p.id) + '">' + esc(p.name_zh) + "</a>";
            }).join("、") + "</div>"
          : '<div class="mk-ploys">无专属计谋限制。</div>';
        var kws = (m.keywords || []).map(function (k) { return '<span class="chip">' + esc(k) + "</span>"; }).join("");
        return '<article class="mark-card" id="mark-' + esc(m.id) + '">' +
          "<h4>" + esc(m.name_zh) + (m.name_en ? '<span class="en">' + esc(m.name_en) + "</span>" : "") + "</h4>" +
          (m.short ? '<p class="mk-short">' + esc(m.short) + "</p>" : "") +
          abil + ployHTML +
          (kws ? '<div class="mk-kws">' + kws + "</div>" : "") +
          "</article>";
      }).join("");
      return '<p class="md-note">' + esc(feat.note || "在「编队」里给每名特工挑印记；挑完后计谋页上对应印记的计谋会高亮。") + "</p>" +
        '<div class="mark-grid">' + cards + "</div>";
    },
    bind: function () { /* 纯展示，无交互 */ }
  };
})();
