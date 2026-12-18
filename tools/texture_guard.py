# -*- coding: utf-8 -*-
"""卡面材质质量闸门：只放行「干净的纸面」，不要把牌面图案带进平铺贴图。

背景：纸面贴图来自官方 PDF 牌面的小块裁剪，构建时每 84×96px 平铺一次。
只要裁剪块里混入一条卡边、一枚图标或一小块深色插画，平铺后就会变成
满卡片重复的黑斑/破折号，压在正文上导致完全无法阅读。

因此纸面材质必须同时满足：
  * 没有深色像素（亮度 < 185 的像素数为 0）；
  * 最暗像素也不低于阈值 185，平均亮度不低于 205；
  * 亮度标准差不超过 10（纸面纹理应当只是轻微颗粒，而不是图案）。

本模块只依赖整数/字节运算，不依赖 PyMuPDF：extract_card_texture.py
（抽取时）与 build.py（构建注入前）共用同一判据，避免旧脏素材继续上线。
"""
from __future__ import annotations

DARK_LUMA = 185.0
MIN_PAPER_LUMA = 185.0
MIN_PAPER_MEAN = 205.0
MAX_PAPER_STDDEV = 10.0


def luma_stats(samples, step: int = 3) -> dict:
    """对 RGB(A) 字节样本做亮度统计；step 为每像素字节数（RGB=3，RGBA=4）。"""
    if step < 3:
        raise ValueError("step must be >= 3 for RGB samples")
    n = len(samples) // step
    if n <= 0:
        return {"count": 0, "min": 0.0, "max": 0.0, "mean": 0.0, "stddev": 0.0, "dark": 0}
    total = 0.0
    sq = 0.0
    lo = 255.0
    hi = 0.0
    dark = 0
    end = n * step
    for i in range(0, end, step):
        y = 0.299 * samples[i] + 0.587 * samples[i + 1] + 0.114 * samples[i + 2]
        total += y
        sq += y * y
        if y < lo:
            lo = y
        if y > hi:
            hi = y
        if y < DARK_LUMA:
            dark += 1
    mean = total / n
    var = max(0.0, sq / n - mean * mean)
    return {"count": n, "min": lo, "max": hi, "mean": mean, "stddev": var ** 0.5, "dark": dark}


def paper_texture_ok(samples, step: int = 3) -> bool:
    """纸面材质是否足够干净：无深色杂点、足够亮、颗粒波动小。"""
    st = luma_stats(samples, step)
    if st["count"] == 0:
        return False
    if st["dark"] > 0:
        return False
    if st["min"] < MIN_PAPER_LUMA or st["mean"] < MIN_PAPER_MEAN:
        return False
    if st["stddev"] > MAX_PAPER_STDDEV:
        return False
    return True
