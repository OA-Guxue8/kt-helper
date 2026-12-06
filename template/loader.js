/* ==========================================================================
   kt-helper · 首屏加载进度（真实里程碑，不是假动画）
   单文件页面：图片 base64 内联，首屏等待≈整页下载。构建时把每张 <img> 在
   gzip 传输流中的位置（千分比）写进 window.KT_BOOT.pct，这里按“已解析到
   第几张图”推进百分比；DOMContentLoaded（正文解析完）才到 100% 并淡出。
   依赖：window.KT_BOOT = {bytes, gz, imgs, pct[], kind}
   原则：只在有 JS 时显示（CSS 控制）；打印隐藏；出错一律放行（fail-open），
         绝不让遮罩把页面锁死。
   ========================================================================== */
(function () {
  "use strict";

  function init() {
    var doc = document;
    var win = window;
    var loader = doc.getElementById("page-loader");
    if (!loader) return;

    var bar = doc.getElementById("loader-bar");
    var fill = doc.getElementById("loader-bar-fill");
    var pctEl = doc.getElementById("loader-percent");
    var textEl = doc.getElementById("loader-text");
    var subEl = doc.getElementById("loader-subtext");
    var waitEl = doc.getElementById("loader-wait");
    var retryEl = doc.getElementById("loader-retry");

    var cfg = win.KT_BOOT || {};
    var pcts = (cfg.pct && cfg.pct.length) ? cfg.pct : [];
    var imgTotal = pcts.length;   // 里程碑数组长度即页面里的可见图片数（构建期写入）
    var rawBytes = Number(cfg.bytes) || 0;
    var gzBytes = Number(cfg.gz) || 0;
    var reduce = false;
    try {
      reduce = !!(win.matchMedia && win.matchMedia("(prefers-reduced-motion: reduce)").matches);
    } catch (e) {}

    function now() {
      return (win.performance && win.performance.now) ? win.performance.now() : Date.now();
    }
    function fmtMB(bytes) {
      if (!bytes) return "";
      var mb = bytes / 1048576;
      if (mb >= 0.95) return (Math.round(mb * 10) / 10) + " MB";
      return Math.round(bytes / 1024) + " KB";
    }

    var t0 = now();
    var timer = null;
    var hidden = false;
    var parsed = false;
    var target = 0;
    var shown = 0;
    var lastShownAt = t0;
    var seen = 0;
    var milestoneAt = t0;
    var lastProgressAt = t0;
    var lastInt = -1;
    var lastStage = "";
    var lastWait = "";
    var retryShown = false;
    var speedMarks = [];   // 最近几次里程碑 {t, bytes}，用来估算真实网速
    var etaSmooth = 0;

    function hide() {
      if (hidden) return;
      hidden = true;
      try { loader.classList.add("hidden"); } catch (e) {}
      setTimeout(function () {
        try { if (loader.parentNode) loader.parentNode.removeChild(loader); } catch (e) {}
      }, 460);
      if (timer) { clearInterval(timer); timer = null; }
    }

    function setStage(txt) {
      if (txt === lastStage) return;
      lastStage = txt;
      if (textEl) textEl.textContent = txt;
    }

    function paint(force) {
      var val = Math.max(0, Math.min(100, shown));
      if (fill) fill.style.width = (val < 0.5 ? 0 : val).toFixed(2) + "%";
      var intv = Math.round(val);
      if (intv !== lastInt || force) {
        lastInt = intv;
        if (pctEl) pctEl.textContent = String(intv);
        if (bar) bar.setAttribute("aria-valuenow", String(intv));
      }
    }

    var lastSub = "";
    function setSub(txt) {
      if (txt === lastSub) return;
      lastSub = txt;
      if (subEl) subEl.textContent = txt;
    }

    function speedPerSec() {
      if (speedMarks.length < 2 || !gzBytes) return 0;
      var last = speedMarks[speedMarks.length - 1];
      var ref = speedMarks[0];
      // 取最近约 6 秒的里程碑估速，避免累积平均把网速变化抹平
      for (var i = 0; i < speedMarks.length - 1; i++) {
        if (last.t - speedMarks[i].t <= 6000 && last.bytes > speedMarks[i].bytes) {
          ref = speedMarks[i];
          break;
        }
      }
      var dt = (last.t - ref.t) / 1000;
      if (dt < 0.5 || last.bytes <= ref.bytes) return 0;
      return (last.bytes - ref.bytes) / dt;
    }

    function etaText() {
      if (!gzBytes || parsed || speedMarks.length < 2) return "";
      var doneBytes = speedMarks[speedMarks.length - 1].bytes;
      if (doneBytes < gzBytes * 0.05) return "";
      var speed = speedPerSec();
      if (!(speed > 0)) return "";
      var left = (gzBytes - doneBytes) / speed;
      if (!isFinite(left) || left <= 0) return "";
      etaSmooth = etaSmooth ? etaSmooth * 0.45 + left * 0.55 : left;
      var s = Math.ceil(etaSmooth);
      if (s > 180) return "";
      return s >= 2 ? "预计还需约 " + s + " 秒" : "即将完成";
    }

    function tick() {
      if (hidden) return;
      var t = now();
      var elapsed = (t - t0) / 1000;

      // ① 真实里程碑：页面里已经解析出多少张 <img>
      if (imgTotal > 0) {
        var seenNow = 0;
        try { seenNow = Math.min(doc.images ? doc.images.length : 0, imgTotal); } catch (e) {}
        if (seenNow > seen) {
          seen = seenNow;
          milestoneAt = t;
          lastProgressAt = t;
          if (gzBytes) {
            speedMarks.push({ t: t, bytes: gzBytes * (pcts[seen - 1] / 1000) });
            while (speedMarks.length > 12) speedMarks.shift();
          }
        }
      }

      // ② 目标百分比
      if (parsed) {
        target = 100;
      } else if (imgTotal > 0) {
        var base = seen > 0 ? pcts[seen - 1] / 10 : 0;
        var next = seen < imgTotal ? pcts[seen] / 10 : Math.min(96, base + 6);
        var cap = Math.min(next - 0.6, 96);
        if (cap > base) {
          // 等下一张图时缓慢逼近，进度条不会完全停住
          var idle = (t - milestoneAt) / 1000;
          var eased = base + (cap - base) * (1 - Math.exp(-idle / 2.2));
          if (eased > target) target = eased;
        }
        if (target < base) target = base;
      } else {
        // 无图页面（总目录）：按时间平滑逼近 92%，解析完成再由 DCL 收尾
        var tgt = 92 * (1 - Math.exp(-elapsed / 1.1));
        if (tgt > target) target = tgt;
      }
      if (target > 99.2 && !parsed) target = 99.2;

      // ③ 显示值平滑追赶
      var dt = t - lastShownAt;
      lastShownAt = t;
      if (reduce) {
        shown = target;
      } else {
        shown += (target - shown) * (1 - Math.exp(-Math.max(0, dt) / 280));
      }
      if (shown > target) shown = target;

      // ④ 文案：加载到哪一步 / 已载入多少 / 已等待多久 / 是否停滞
      var sizeTxt = fmtMB(rawBytes);
      if (parsed) setStage("内容已就绪，正在进入…");
      else if (imgTotal > 0) {
        if (seen === 0) setStage("正在连接并下载页面…");
        else if (seen < imgTotal) setStage("正在接收页面内容…");
        else setStage("正在解析页面结构…");
      } else setStage("正在下载页面内容…");

      if (parsed) setSub("内容已就绪，正在进入页面…");
      else if (imgTotal > 0) {
        if (seen === 0) {
          setSub((sizeTxt ? "本页约 " + sizeTxt + " · " : "") + "共 " + imgTotal + " 张内联图片 · 首次打开需几秒");
        } else if (seen < imgTotal) {
          setSub("已载入 " + seen + "/" + imgTotal + " 张图片" + (sizeTxt ? " · 本页约 " + sizeTxt : ""));
        } else {
          setSub("图片已全部载入（" + imgTotal + " 张）· 正在整理页面");
        }
      } else if (sizeTxt) setSub("本页约 " + sizeTxt);

      var stall = (t - lastProgressAt) / 1000;
      var slow = elapsed >= 10 || stall >= 8;
      var waitTxt = "";
      if (stall >= 20 && !parsed) {
        waitTxt = "已等待 " + Math.floor(elapsed) + " 秒 · 加载似乎停滞，请检查网络";
      } else if (elapsed >= 2) {
        var eta = etaText();
        var bits = ["已等待 " + Math.floor(elapsed) + " 秒"];
        if (slow) bits.push("网络较慢");
        if (eta) bits.push(eta);
        waitTxt = bits.join(" · ");
      }
      if (waitTxt !== lastWait) {
        lastWait = waitTxt;
        if (waitEl) {
          waitEl.textContent = waitTxt;
          waitEl.hidden = !waitTxt;
          waitEl.className = "loader-wait" + ((slow || stall >= 20) ? " slow" : "");
        }
      }

      if (!parsed && !retryShown && stall >= 20) {
        retryShown = true;
        if (retryEl) retryEl.hidden = false;
      }

      paint(false);
    }

    function finish() {
      if (hidden || parsed) return;
      parsed = true;
      target = 100;
      shown = 100;
      setStage("内容已就绪，正在进入…");
      if (waitEl) { waitEl.hidden = true; waitEl.textContent = ""; lastWait = ""; }
      if (retryEl) retryEl.hidden = true;
      paint(true);
      var fast = (now() - t0) < 900;
      setTimeout(hide, reduce ? 0 : (fast ? 120 : 300));
    }

    function start() {
      paint(true);
      timer = setInterval(tick, 120);
      tick();
      if (doc.readyState === "interactive" || doc.readyState === "complete") finish();
      else doc.addEventListener("DOMContentLoaded", finish, { once: true });
      win.addEventListener("load", finish, { once: true });
      win.addEventListener("pageshow", function (e) {
        if (e && e.persisted) hide();
      });
      if (retryEl) {
        retryEl.addEventListener("click", function () {
          try { win.location.reload(); } catch (e) {}
        });
      }
      // 绝对兜底：任何情况下都不让遮罩超过 90 秒
      setTimeout(hide, 90000);
    }

    start();
  }

  try {
    init();
  } catch (err) {
    // fail-open：加载反馈自己出错时立刻放行，页面不能被遮罩锁死
    try {
      var l = document.getElementById("page-loader");
      if (l && l.parentNode) l.parentNode.removeChild(l);
    } catch (e2) {}
    if (window.console && console.warn) console.warn("[kt-loader]", err);
  }
})();
