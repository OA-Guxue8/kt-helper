<!DOCTYPE html>
<html lang="zh-Hans" data-theme="auto" data-font="md">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
<meta name="color-scheme" content="light dark">
<meta name="description" content="{{DESC}}">
<meta name="generator" content="kt-helper v2（非官方阅读版）">
<title>{{TITLE}}</title>
<script>document.documentElement.className+=" kt-js";try{var t=localStorage.getItem("kt2:theme");if(t==="light"||t==="dark")document.documentElement.setAttribute("data-theme",t);var fs=parseFloat(localStorage.getItem("kt2:font-size"));if(fs>=12&&fs<=22)document.documentElement.style.setProperty("--ts",fs+"px");}catch(e){}</script>
<style>
{{CSS}}
</style>
</head>
<body data-page="team">
<!-- 首屏加载进度：真实字节里程碑（构建时写入 window.KT_BOOT）；无 JS 时 CSS 直接隐藏 -->
<div id="page-loader" class="page-loader">
  <div class="loader-inner">
    <p class="loader-kicker">人工汉化规则 · 美化阅读版</p>
    <p class="loader-percent"><span id="loader-percent">0</span><span class="loader-percent-sign">%</span></p>
    <div class="loader-bar" id="loader-bar" role="progressbar" aria-label="页面加载进度" aria-valuemin="0" aria-valuemax="100" aria-valuenow="0"><span class="loader-bar-fill" id="loader-bar-fill"></span></div>
    <p class="loader-text" id="loader-text" aria-live="polite">正在连接并下载页面…</p>
    <p class="loader-subtext" id="loader-subtext">正在准备页面…</p>
    <p class="loader-wait" id="loader-wait" hidden></p>
    <button class="loader-retry" id="loader-retry" type="button" hidden>重新加载</button>
  </div>
</div>
<script>window.KT_BOOT = {{BOOT_JSON}};</script>
<script>
{{LOADER_JS}}
</script>
<a class="skip" href="#main">跳到正文</a>
{{HEADER}}
{{PRINT_HEAD}}
<main id="main" class="wrap">
{{MAIN}}
</main>
{{FOOTER}}
{{OVERLAYS}}
<script>window.PAGE = {{PAGE_JSON}};
window.KT_GLOSSARY = {{GLOSSARY_JSON}};</script>
<script>
{{JS}}
</script>
</body>
</html>
