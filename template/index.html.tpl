<!DOCTYPE html>
<html lang="zh-Hans">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
<meta name="color-scheme" content="light dark">
<meta name="theme-color" content="#f2f2f7">
<meta name="description" content="{{DESCRIPTION}}">
<meta name="generator" content="kt-helper（自建工具，非官方）">
<title>{{TITLE}}</title>
<style>
{{CSS}}
</style>
</head>
<body>

<header class="mast">
  <div class="wrap">
    <div class="mast-head">
      <a class="back-home" href="../" id="home-link" aria-label="返回队伍总览" title="返回队伍总览">
        <span class="back-chevron" aria-hidden="true">‹</span><span class="back-copy"><small>KT FIELD GUIDE</small><b>队伍总览</b></span>
      </a>
      <img class="emblem" src="{{EMBLEM}}" alt="" width="40" height="40">
      <div class="mast-title">
        <h1>{{NAME_ZH}}<span class="en">{{NAME_EN}}</span></h1>
        <span class="sub">{{SUBTITLE}}</span>
      </div>
      <div class="mast-meta">
        <span class="ver-chip">{{VERSION_ZH}}</span>
        <button class="icon-btn" id="theme-toggle" type="button" aria-label="切换深浅色" title="切换深浅色">{{THEME_ICON}}</button>
        <button class="icon-btn" id="font-toggle" type="button" aria-label="调整字号" title="调整字号">{{FONT_ICON}}</button>
        <button class="icon-btn" id="print-deck" type="button" aria-label="打印卡组" title="打印卡组">{{PRINT_ICON}}</button>
        <button class="icon-btn" id="search-open" type="button" aria-label="搜索">{{SEARCH_ICON}}</button>
      </div>
    </div>
    <nav class="tabs" id="tabs" aria-label="板块导航"></nav>
  </div>
</header>

<main class="wrap" id="main"></main>

<footer class="foot" id="foot"></footer>

<div class="kw-tip" id="kw-tip" hidden role="dialog" aria-label="关键词说明"></div>

<div class="overlay" id="search" hidden>
  <div class="overlay-box">
    <input class="search-input" id="search-input" type="search" placeholder="搜索特工 / 武器 / 计谋 / 关键词…" autocomplete="off" aria-label="搜索">
    <div class="search-results" id="search-results"></div>
  </div>
</div>

<div class="overlay lightbox" id="lightbox" hidden>
  <div class="overlay-box">
    <img alt="官方原卡">
    <p></p>
  </div>
</div>

<button class="to-top" id="to-top" type="button" aria-label="回到顶部">{{UP_ICON}}</button>

<script>
window.TEAM = {{TEAM_JSON}};
window.GLOSSARY = {{GLOSSARY_JSON}};
window.ASSETS = {{ASSETS_JSON}};
window.NO_ART = {{NO_ART}};
window.MISSIONS = {{MISSIONS_JSON}};
</script>
<script>
{{JS}}
</script>
</body>
</html>
