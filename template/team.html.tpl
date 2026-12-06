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
<!-- 页面加载进度反馈 -->
<div id="page-loader" class="page-loader">
  <div class="loader-spinner"></div>
  <div class="loader-text">加载中...</div>
  <div class="loader-subtext">正在准备您的阅读体验</div>
</div>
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
