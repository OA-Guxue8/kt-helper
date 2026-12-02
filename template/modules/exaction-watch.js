/* 强征小队专属模块：标记审判 / R-VR 攻击模式 / 天鹰使节标识
 * 契约：window.KT_MODULES[id] = { title, hint, html(team), bind(root, team) }
 * 只读 team 数据，不改全局状态；自己的临时状态存 localStorage（刷新不丢）。
 * 来源：zh:p2（标记审判）、zh:p8（攻击模式 / R-VR 指令 / 训犬师）、zh:p6（天鹰使节与部署天鹰使节）、
 *       en:p2 / en:p11（26.1 勘误：攻击模式 3 选 2、R-VR 指令改其中之一）、en:p12（官方问答）。
 */
window.KT_MODULES = window.KT_MODULES || {};

window.KT_MODULES["exaction-watch"] = {
  title: "标记 · 攻击模式 · 天鹰使节",
  hint: "强征小队专属：本转折点标记谁、獒犬选了哪两种攻击模式、天鹰使节在哪",

  /* 状态：{ mark: "标记的敌人", patterns: ["aggressive","swift"], nuncio: "in"|"out" } */
  _key: "kt-exaction-watch",
  _load: function () {
    var def = { mark: "", patterns: ["aggressive", "swift"], nuncio: "in" };
    try {
      var raw = localStorage.getItem(this._key);
      if (!raw) return def;
      var v = JSON.parse(raw);
      if (!v || typeof v !== "object") return def;
      var pats = (v.patterns || []).filter(function (p) {
        return p === "aggressive" || p === "swift" || p === "defensive";
      });
      return {
        mark: typeof v.mark === "string" ? v.mark : "",
        patterns: pats.slice(0, 2),
        nuncio: v.nuncio === "out" ? "out" : "in"
      };
    } catch (e) {
      return def;
    }
  },
  _save: function (st) {
    try { localStorage.setItem(this._key, JSON.stringify(st)); } catch (e) {}
  },
  _esc: function (s) {
    return String(s == null ? "" : s).replace(/[&<>"']/g, function (c) {
      return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c];
    });
  },

  html: function (team) {
    var self = window.KT_MODULES["exaction-watch"];
    var st = self._load();
    var esc = self._esc;

    function opName(id, fallback) {
      var hit = fallback;
      ((team && team.operatives) || []).forEach(function (o) { if (o.id === id) hit = o.name_zh; });
      return hit;
    }
    var mastiff = opName("cyber-mastiff", "R-VR 赛博獒犬");
    var leashmaster = opName("leashmaster", "束犬大师");

    var PATTERNS = [
      { id: "aggressive", label: "激进", desc: "近战武器拥有「毫不留情」（可重掷任意攻击骰）" },
      { id: "swift", label: "迅捷", desc: "移动属性 +2\"（6\" → 8\"）" },
      { id: "defensive", label: "防御", desc: "豁免属性 +1（4+ → 3+）" }
    ];
    var chips = PATTERNS.map(function (p) {
      var on = st.patterns.indexOf(p.id) !== -1;
      return '<button type="button" class="md-chip" data-pattern="' + p.id + '" aria-pressed="' + (on ? "true" : "false") + '">' +
        esc(p.label) + "</button>";
    }).join("");
    var legend = PATTERNS.map(function (p) {
      return '<li><strong>' + esc(p.label) + "</strong>：" + esc(p.desc) + "</li>";
    }).join("");

    return '<div class="md-title"><h3>标记审判</h3><span class="hint">zh:p2 · 战略计划，每转折点选 1 名敌方特工</span></div>' +
      '<div class="md-row"><span class="md-label">本转折点的标记</span>' +
        '<input type="text" data-mark-name style="flex:1;min-width:9rem;padding:.35rem .5rem;border:1px solid var(--line);background:var(--bg);color:var(--text);" ' +
        'placeholder="写对手哪名特工（例如：敌队长 / 编号 A）" value="' + esc(st.mark) + '"></div>' +
      '<p class="md-note">己方强征小队打这个标记时，武器获得「重击」；标记被残废后可在同一转折点改选（官方问答 en:p12：若一次射击打多个目标，换标记要等该行动结束、残废模型移出后）。</p>' +

      '<div class="md-title" style="margin-top:.9rem"><h3>' + esc(mastiff) + " · 攻击模式（3 选 2）</h3>" +
        '<span class="hint">zh:p8 · 第一转折点战略计划，战斗全程生效</span></div>' +
      '<div class="md-row"><span class="md-label">已选</span><div class="md-chips" data-patterns>' + chips + "</div></div>" +
      '<ul class="md-note" style="padding-left:1.1rem">' + legend + "</ul>" +
      '<p class="md-note" data-derived></p>' +
      '<p class="md-warn" data-pattern-warn hidden></p>' +
      '<p class="md-note">26.1 勘误：由「选一种」改为「选两种」。' + esc(leashmaster) +
        "的 <strong>R-VR 指令</strong>（0AP）可在激活中更改<strong>其中一个</strong>攻击模式，另一个保持。</p>" +

      '<div class="md-title" style="margin-top:.9rem"><h3>天鹰使节标识</h3>' +
        '<span class="hint">zh:p6 · 督法者 0AP 部署/移动，最多 6\"</span></div>' +
      '<div class="md-row"><span class="md-label">标识位置</span><div class="md-chips">' +
        '<button type="button" class="md-chip" data-nuncio="in" aria-pressed="' + (st.nuncio === "in" ? "true" : "false") + '">在杀戮区内</button>' +
        '<button type="button" class="md-chip" data-nuncio="out" aria-pressed="' + (st.nuncio === "out" ? "true" : "false") + '">不在杀戮区（以督法者为中心）</button>' +
      "</div></div>" +
      '<p class="md-note" data-nuncio-note></p>' +
      '<p class="md-note">训犬师：' + esc(leashmaster) + "被激活时可同时激活一名就绪的" + esc(mastiff) +
        "，两人的行动一个一个交错完成；官方问答 en:p12：不能再用「残暴支援」让本激活已近战过的特工再打一次。</p>";
  },

  bind: function (root, team) {
    var self = window.KT_MODULES["exaction-watch"];
    try {
      var st = self._load();
      var patternBtns = Array.prototype.slice.call(root.querySelectorAll("[data-pattern]"));
      var nuncioBtns = Array.prototype.slice.call(root.querySelectorAll("[data-nuncio]"));
      var markInput = root.querySelector("[data-mark-name]");
      var derived = root.querySelector("[data-derived]");
      var warn = root.querySelector("[data-pattern-warn]");
      var nuncioNote = root.querySelector("[data-nuncio-note]");

      function refresh() {
        // 攻击模式：恰好 2 种，超出时挤掉最早选的
        if (st.patterns.length > 2) st.patterns = st.patterns.slice(st.patterns.length - 2);
        patternBtns.forEach(function (b) {
          var id = b.getAttribute("data-pattern");
          b.setAttribute("aria-pressed", st.patterns.indexOf(id) !== -1 ? "true" : "false");
        });
        if (derived) {
          var move = st.patterns.indexOf("swift") !== -1 ? '8"' : '6"';
          var save = st.patterns.indexOf("defensive") !== -1 ? "3+" : "4+";
          var melee = st.patterns.indexOf("aggressive") !== -1 ? "拥有「毫不留情」" : "无附加武器规则";
          derived.textContent = "当前獒犬：APL 2 · 移动 " + move + " · 豁免 " + save +
            " · 近战 " + melee + "（基础 APL 2 / 移动 6\" / 豁免 4+）。";
        }
        if (warn) {
          if (st.patterns.length === 2) {
            warn.hidden = true;
            warn.textContent = "";
          } else {
            warn.hidden = false;
            warn.textContent = "攻击模式必须恰好选 2 种（现在 " + st.patterns.length + " 种）。";
          }
        }
        if (nuncioNote) {
          nuncioNote.textContent = st.nuncio === "in"
            ? "标识在杀戮区内：以标识为中心——3\" 内的敌方做拾取标识/任务行动多花 1AP；争夺目标标识时，至少一名敌方在其 3\" 内就把争夺的敌方 APL 总和视为 -1。"
            : "标识不在杀戮区内（或督法者被移出杀戮区）：效果改为以督法者本人为中心 3\" 生效，规则完全一样。";
        }
        if (markInput && markInput.value !== st.mark) markInput.value = st.mark;
        self._save(st);
      }

      patternBtns.forEach(function (b) {
        b.addEventListener("click", function () {
          var id = b.getAttribute("data-pattern");
          var i = st.patterns.indexOf(id);
          if (i === -1) st.patterns.push(id);
          else st.patterns.splice(i, 1);
          refresh();
        });
      });
      nuncioBtns.forEach(function (b) {
        b.addEventListener("click", function () {
          st.nuncio = b.getAttribute("data-nuncio");
          refresh();
        });
      });
      if (markInput) {
        markInput.addEventListener("input", function () {
          st.mark = markInput.value;
          self._save(st);
        });
      }
      refresh();
    } catch (e) {
      // 模块失败不影响主页面（契约要求）
      if (window.console && console.warn) console.warn("exaction-watch:", e);
    }
  }
};
