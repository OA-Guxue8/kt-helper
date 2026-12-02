/* 蛇虫专属模块：隧道与地下
 * 契约：window.KT_MODULES[id] = { title, hint, html(team), bind(root, team) }
 */
window.KT_MODULES = window.KT_MODULES || {};

window.KT_MODULES["rav-tunnel"] = {
  title: "隧道与地下",
  hint: "蛇虫专属：摆隧道标识、记谁在地下",
  html: function (team) {
    var ops = (team.operatives || []);
    var marks = [0, 1, 2, 3, 4].map(function (n) {
      return '<button type="button" class="md-mark" data-mark="' + n + '" aria-pressed="false" aria-label="隧道标识 ' + n + '">' + n + "</button>";
    }).join("");
    var chips = ops.map(function (op) {
      return '<button type="button" class="md-chip" data-u="' + op.id + '" aria-pressed="false">' + op.name_zh + "</button>";
    }).join("");
    return '<div class="md-title"><h3>隧道标识</h3><span class="hint">0 号贴己方部署区边缘；之后每个战略计划可放下一号，须在上一个 5" 内</span></div>' +
      '<div class="md-row"><span class="md-label">已放置</span><div class="md-chips" data-marks>' + marks + "</div></div>" +
      '<div class="md-title" style="margin-top:.9rem"><h3>地下的特工</h3>' +
      '<span class="hint">在地下只能执行钻地；战斗结束仍在地下会被残废</span></div>' +
      '<div class="md-row"><div class="md-chips" data-underground>' + chips + "</div></div>" +
      '<p class="md-warn" data-warn hidden></p>' +
      '<p class="md-note">钻地（1AP）：从地下部署回隧道上（该次激活移动 −2"），或从隧道移出杀戮区变回地下。' +
      "反应中若未执行任务行动，可免费钻地 1 次。</p>";
  },
  bind: function (root) {
    var marks = Array.prototype.slice.call(root.querySelectorAll("[data-mark]"));
    var under = Array.prototype.slice.call(root.querySelectorAll("[data-u]"));
    var warn = root.querySelector("[data-warn]");
    var countEl = root.querySelector("[data-placed]");

    function refresh() {
      var placed = marks.filter(function (b) { return b.getAttribute("aria-pressed") === "true"; }).length;
      var underCount = under.filter(function (b) { return b.getAttribute("aria-pressed") === "true"; }).length;
      if (countEl) countEl.textContent = placed + "/5";
      if (!warn) return;
      if (underCount > 0) {
        warn.hidden = false;
        warn.textContent = underCount + " 名特工在地下：本激活只能执行钻地；战斗结束时仍在地下会被残废。";
      } else {
        warn.hidden = true;
        warn.textContent = "";
      }
    }

    marks.forEach(function (b) {
      b.addEventListener("click", function () {
        var n = parseInt(b.getAttribute("data-mark"), 10);
        var on = b.getAttribute("aria-pressed") === "true";
        if (on) {
          // 收回去：该号及之后全部清空（隧道必须按顺序存在）
          marks.forEach(function (m) {
            if (parseInt(m.getAttribute("data-mark"), 10) >= n) m.setAttribute("aria-pressed", "false");
          });
        } else {
          marks.forEach(function (m) {
            if (parseInt(m.getAttribute("data-mark"), 10) <= n) m.setAttribute("aria-pressed", "true");
          });
        }
        refresh();
      });
    });
    under.forEach(function (b) {
      b.addEventListener("click", function () {
        b.setAttribute("aria-pressed", b.getAttribute("aria-pressed") === "true" ? "false" : "true");
        refresh();
      });
    });
    refresh();
  }
};
