# -*- coding: utf-8 -*-
"""
早安財經天氣短影音自動化產線 - 視覺與動態背景渲染模組
特色：
1. 親民、簡約、清新色系（1080x1920 直式 9:16）
2. 依天氣自動切換動態背景（晴天太陽、陰天多雲、雨天打傘＋細雨飄落）
3. 台北、新竹、台中、高雄天氣卡片 ＋ 美股／台股紅漲綠跌清晰看板
4. 直接透過管線輸出 Raw Video 給 FFmpeg 編碼，零大量暫存圖片
"""

import base64
from datetime import datetime
from io import BytesIO
import math
import os
from pathlib import Path
import random
import subprocess
from PIL import Image, ImageDraw, ImageFont
import requests

from config import (
    VIDEO_WIDTH,
    VIDEO_HEIGHT,
    VIDEO_FPS,
    ASSETS_DIR,
    DEFAULT_MODULES,
    select_panel_style,
    get_morning_quote,
)
from data_fetcher import CityWeather, StockQuote, FxQuote, LunarInfo


# 色彩系統（親民、簡約、清新，不刺眼）
COLOR_TEXT_DARK = (44, 53, 64)
COLOR_TEXT_MUTED = (95, 108, 122)
COLOR_CARD_BG = (255, 255, 255, 216)
COLOR_CARD_BORDER = (255, 255, 255, 240)
COLOR_UP_RED = (214, 69, 65)      # 台股紅漲
COLOR_DOWN_GREEN = (46, 139, 87)  # 台股綠跌
COLOR_FLAT = (110, 120, 130)
COLOR_ACCENT_BLUE = (74, 144, 226)
COLOR_ACCENT_GOLD = (245, 176, 65)


def _get_font(size: int, bold: bool = False) -> ImageFont.FreeTypeFont:
    """自動尋找繁體中文清晰字體（支援 Windows 與雲端 Linux Ubuntu）"""
    candidates = (
        [
            r"C:\Windows\Fonts\msjhbd.ttc",
            r"C:\Windows\Fonts\msjh.ttc",
            r"C:\Windows\Fonts\kaiu.ttf",
            "/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc",
            "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
            "/usr/share/fonts/truetype/noto/NotoSansCJK-Bold.ttc",
        ]
        if bold
        else [
            r"C:\Windows\Fonts\msjh.ttc",
            r"C:\Windows\Fonts\msjhbd.ttc",
            r"C:\Windows\Fonts\kaiu.ttf",
            "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
            "/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc",
            "/usr/share/fonts/truetype/noto/NotoSansCJK-Regular.ttc",
        ]
    )
    for path in candidates:
        if Path(path).exists():
            return ImageFont.truetype(path, size)
    return ImageFont.load_default()


def _create_vertical_gradient(top_rgb: tuple, bottom_rgb: tuple) -> Image.Image:
    """建立柔和垂直漸層背景"""
    base = Image.new("RGB", (VIDEO_WIDTH, VIDEO_HEIGHT))
    draw = ImageDraw.Draw(base)
    for y in range(VIDEO_HEIGHT):
        ratio = y / (VIDEO_HEIGHT - 1)
        r = int(top_rgb[0] * (1 - ratio) + bottom_rgb[0] * ratio)
        g = int(top_rgb[1] * (1 - ratio) + bottom_rgb[1] * ratio)
        b = int(top_rgb[2] * (1 - ratio) + bottom_rgb[2] * ratio)
        draw.line([(0, y), (VIDEO_WIDTH, y)], fill=(r, g, b))
    return base


def _get_sky_palette(weather_type: str) -> tuple[tuple, tuple]:
    """依天氣類型回傳柔和漸層色"""
    if weather_type == "sunny":
        return (255, 249, 235), (217, 237, 249)  # 暖陽奶霜 -> 清新晴空藍
    if weather_type == "rainy":
        return (226, 236, 243), (201, 217, 228)  # 柔和雨霧藍
    return (239, 244, 248), (218, 229, 240)      # 清新多雲灰藍


def _draw_cloud(draw: ImageDraw.ImageDraw, cx: int, cy: int, scale: float, color: tuple) -> None:
    """繪製簡約蓬鬆雲朵"""
    s = scale
    draw.ellipse([cx - 70 * s, cy - 30 * s, cx + 10 * s, cy + 35 * s], fill=color)
    draw.ellipse([cx - 35 * s, cy - 55 * s, cx + 45 * s, cy + 25 * s], fill=color)
    draw.ellipse([cx + 5 * s, cy - 32 * s, cx + 80 * s, cy + 35 * s], fill=color)
    draw.rounded_rectangle([cx - 60 * s, cy - 5 * s, cx + 70 * s, cy + 35 * s], radius=int(20 * s), fill=color)


def _draw_umbrella(draw: ImageDraw.ImageDraw, cx: int, cy: int, scale: float = 1.0) -> None:
    """繪製簡約清新雨傘插畫（雨天打傘意象）"""
    s = scale
    # 傘面（柔和莫蘭迪藍）
    draw.pieslice(
        [cx - 85 * s, cy - 75 * s, cx + 85 * s, cy + 45 * s],
        start=180,
        end=360,
        fill=(92, 148, 196, 235),
    )
    # 傘面下方波浪切邊裝飾
    draw.rectangle([cx - 85 * s, cy - 15 * s, cx + 85 * s, cy - 12 * s], fill=(72, 126, 174, 235))
    # 傘頂尖
    draw.line([(cx, cy - 88 * s), (cx, cy - 72 * s)], fill=(70, 85, 100, 235), width=max(3, int(4 * s)))
    # 傘柄與彎勾
    draw.line([(cx, cy - 15 * s), (cx, cy + 68 * s)], fill=(70, 85, 100, 235), width=max(3, int(5 * s)))
    draw.arc([cx, cy + 52 * s, cx + 26 * s, cy + 78 * s], start=0, end=180, fill=(70, 85, 100, 235), width=max(3, int(5 * s)))


def _draw_mini_weather_icon(draw: ImageDraw.ImageDraw, cx: int, cy: int, wtype: str, scale: float = 1.35) -> None:
    """城市卡片內的小型天氣圖示"""
    s = scale
    if wtype == "sunny":
        r = 20 * s
        draw.ellipse([cx - r, cy - r, cx + r, cy + r], fill=(248, 196, 70))
        for deg in range(0, 360, 45):
            rad = math.radians(deg)
            x1, y1 = cx + math.cos(rad) * (26 * s), cy + math.sin(rad) * (26 * s)
            x2, y2 = cx + math.cos(rad) * (34 * s), cy + math.sin(rad) * (34 * s)
            draw.line([(x1, y1), (x2, y2)], fill=(248, 196, 70), width=max(4, int(4 * s)))
    elif wtype == "rainy":
        _draw_cloud(draw, cx, int(cy - 8 * s), 0.42 * s, (150, 175, 198))
        for dx in (-16, 0, 16):
            draw.line(
                [(cx + dx * s, cy + 16 * s), (cx + (dx - 5) * s, cy + 30 * s)],
                fill=(92, 148, 196),
                width=max(4, int(4 * s)),
            )
    else:
        _draw_cloud(draw, cx, cy, 0.48 * s, (182, 196, 210))


def _draw_animated_weather_layer(
    frame_img: Image.Image,
    weather_type: str,
    t_sec: float,
) -> Image.Image:
    """在漸層底圖上繪製動態天氣背景元素"""
    overlay = Image.new("RGBA", (VIDEO_WIDTH, VIDEO_HEIGHT), (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay)

    if weather_type == "sunny":
        # 柔和太陽在右上角緩慢呼吸發光與旋轉光芒
        sx, sy = 875, 225
        pulse = 1.0 + 0.05 * math.sin(t_sec * 1.8)
        draw.ellipse(
            [sx - 175 * pulse, sy - 175 * pulse, sx + 175 * pulse, sy + 175 * pulse],
            fill=(255, 224, 130, 85),
        )
        draw.ellipse([sx - 105, sy - 105, sx + 105, sy + 105], fill=(252, 204, 88, 210))
        for i in range(12):
            ang = math.radians(i * 30 + t_sec * 10)
            x1, y1 = sx + math.cos(ang) * 125, sy + math.sin(ang) * 125
            x2, y2 = sx + math.cos(ang) * 158, sy + math.sin(ang) * 158
            draw.line([(x1, y1), (x2, y2)], fill=(250, 196, 75, 170), width=7)
        # 緩慢飄動的小白雲
        cx1 = int((180 + t_sec * 16) % (VIDEO_WIDTH + 260) - 130)
        _draw_cloud(draw, cx1, 295, 1.35, (255, 255, 255, 190))

    elif weather_type == "cloudy":
        # 多層柔和白雲緩慢橫向飄動
        c1 = int((200 + t_sec * 18) % (VIDEO_WIDTH + 320) - 160)
        c2 = int((760 + t_sec * 12) % (VIDEO_WIDTH + 320) - 160)
        c3 = int((450 - t_sec * 10) % (VIDEO_WIDTH + 320) - 160)
        _draw_cloud(draw, c1, 220, 1.7, (255, 255, 255, 185))
        _draw_cloud(draw, c2, 310, 1.45, (245, 249, 252, 165))
        _draw_cloud(draw, c3, 1540, 1.85, (255, 255, 255, 130))

    else:  # rainy
        # 上方柔和雨雲 + 右上角雨天打傘插畫 + 柔和細雨飄落
        _draw_cloud(draw, 220, 210, 1.65, (255, 255, 255, 170))
        _draw_cloud(draw, 840, 180, 1.55, (235, 242, 248, 170))
        _draw_umbrella(draw, 860, 255, scale=1.25)

        # 溫柔斜向細雨（固定種子軌跡，隨時間平滑下落）
        for i in range(42):
            base_x = (i * 97) % VIDEO_WIDTH
            speed = 260 + (i % 5) * 45
            y = ((i * 173) + t_sec * speed) % (VIDEO_HEIGHT + 80) - 40
            x = (base_x - (y * 0.12)) % VIDEO_WIDTH
            draw.line([(x, y), (x - 6, y + 26)], fill=(120, 160, 195, 115), width=3)

    return Image.alpha_composite(frame_img.convert("RGBA"), overlay)


def _build_header_overlay(
    dt: datetime,
    weather_type: str,
    voice_label: str,
    theme: dict,
    lunar_info: LunarInfo | None = None,
) -> Image.Image:
    """建立頂部早安標題區透明圖層（依風格套用對應色彩）"""
    layer = Image.new("RGBA", (VIDEO_WIDTH, VIDEO_HEIGHT), (0, 0, 0, 0))
    draw = ImageDraw.Draw(layer)

    roc_year = dt.year - 1911
    weekdays = ["一", "二", "三", "四", "五", "六", "日"]
    date_str = f"民國 {roc_year} 年 {dt.month:02d} 月 {dt.day:02d} 日  星期{weekdays[dt.weekday()]}"

    f_title = _get_font(72, bold=True)
    f_date = _get_font(40, bold=True)
    f_badge = _get_font(28, bold=False)

    # 左上角簡約膠囊日期標籤
    date_bbox = draw.textbbox((0, 0), date_str, font=f_date)
    date_w = date_bbox[2] - date_bbox[0]
    date_h = date_bbox[3] - date_bbox[1]
    pill_x0, pill_y0 = 60, 108
    pill_x1 = pill_x0 + date_w + 64
    pill_y1 = pill_y0 + max(78, date_h + 30)
    draw.rounded_rectangle(
        [pill_x0, pill_y0, pill_x1, pill_y1],
        radius=(pill_y1 - pill_y0) // 2,
        fill=theme["card_bg"],
        outline=theme["card_border"],
        width=2,
    )
    draw.text(
        (pill_x0 + 32, pill_y0 + (pill_y1 - pill_y0 - date_h) // 2 - 4),
        date_str,
        font=f_date,
        fill=theme["text_dark"],
    )

    # 主標題
    draw.text((64, 206), "早安・晨間快報", font=f_title, fill=theme["text_dark"])

    # 副標提示今日天候、農曆與面板風格
    w_label = {"sunny": "今日晴朗", "cloudy": "今日多雲", "rainy": "今日有雨・記得帶傘"}[weather_type]
    lunar_part = f"  |  農曆{lunar_info.lunar_date}" if lunar_info else ""
    draw.text((68, 298), f"{w_label}{lunar_part}  |  {theme['label']}", font=f_badge, fill=theme["text_muted"])

    return layer


def _aqi_badge_color(aqi: int) -> tuple[tuple, tuple]:
    """依 AQI 數值回傳 (背景RGBA, 文字RGB)"""
    if aqi <= 50:
        return (220, 245, 230, 245), (34, 120, 68)
    if aqi <= 100:
        return (254, 243, 199, 245), (161, 98, 7)
    return (254, 226, 226, 245), (185, 28, 28)


def _build_weather_card_overlay(
    weathers: list[CityWeather],
    dt: datetime,
    weather_type: str,
    voice_label: str,
    theme: dict,
    show_aqi: bool = True,
    lunar_info: LunarInfo | None = None,
) -> Image.Image:
    """建立第 1 幕：北中南竹天氣預報 ＋ AQI 空氣品質看板"""
    layer = _build_header_overlay(dt, weather_type, voice_label, theme, lunar_info)
    draw = ImageDraw.Draw(layer)

    draw.rounded_rectangle([56, 368, 1024, 1380], radius=38, fill=theme["card_bg"], outline=theme["card_border"], width=2)

    f_sec = _get_font(46, bold=True)
    f_sub = _get_font(28, bold=False)
    f_city = _get_font(48, bold=True)
    f_temp = _get_font(50, bold=True)
    f_desc = _get_font(30, bold=False)
    f_aqi = _get_font(26, bold=True)

    draw.text((100, 405), "台灣今日天氣預報", font=f_sec, fill=theme["text_dark"])
    if show_aqi:
        sub_txt = "含降雨機率與 AQI"
        b_sub = draw.textbbox((0, 0), sub_txt, font=f_sub)
        draw.text((980 - (b_sub[2] - b_sub[0]), 418), sub_txt, font=f_sub, fill=theme["text_muted"])
    draw.line([(100, 476), (980, 476)], fill=theme["divider"], width=2)

    y_start = 505
    row_h = 192
    for idx, w in enumerate(weathers[:4]):
        y0 = y_start + idx * (row_h + 16)
        y1 = y0 + row_h
        draw.rounded_rectangle([96, y0, 984, y1], radius=26, fill=theme["subcard_bg"])

        _draw_mini_weather_icon(draw, 175, y0 + row_h // 2, w.condition_type, scale=1.35)

        draw.text((258, y0 + 34), w.name, font=f_city, fill=theme["text_dark"])
        draw.text((258, y0 + 112), f"{w.condition_text}・降雨 {w.rain_prob}%", font=f_desc, fill=theme["text_muted"])

        # 右側溫度區間
        temp_str = f"{w.temp_min}° - {w.temp_max}°C"
        bbox = draw.textbbox((0, 0), temp_str, font=f_temp)
        tw = bbox[2] - bbox[0]
        draw.text((954 - tw, y0 + (42 if show_aqi else 62)), temp_str, font=f_temp, fill=theme["accent"])

        # 右下角 AQI 膠囊標籤
        if show_aqi:
            aqi_txt = f"AQI {w.aqi}・{w.aqi_label[:2]}"
            ab = draw.textbbox((0, 0), aqi_txt, font=f_aqi)
            aw, ah = ab[2] - ab[0], ab[3] - ab[1]
            bg_c, fg_c = _aqi_badge_color(w.aqi)
            px1 = 954
            px0 = px1 - (aw + 28)
            py0 = y0 + 114
            py1 = py0 + ah + 18
            draw.rounded_rectangle([px0, py0, px1, py1], radius=(py1 - py0) // 2, fill=bg_c)
            draw.text((px0 + 14, py0 + 6), aqi_txt, font=f_aqi, fill=fg_c)

    return layer


def _draw_stock_rows(
    draw: ImageDraw.ImageDraw,
    quotes: list[StockQuote],
    y_start: int,
    row_h: int,
    theme: dict,
) -> None:
    """繪製股市數據列表（紅漲綠跌）"""
    f_name = _get_font(42, bold=True)
    f_price = _get_font(42, bold=True)
    f_pct = _get_font(34, bold=True)

    for idx, q in enumerate(quotes):
        y0 = y_start + idx * (row_h + 10)
        y1 = y0 + row_h
        draw.rounded_rectangle([96, y0, 984, y1], radius=24, fill=theme["subcard_bg"])

        draw.text((132, y0 + (row_h - 48) // 2), q.name, font=f_name, fill=theme["text_dark"])

        if not q.available:
            na_txt = "暫無報價"
            b_na = draw.textbbox((0, 0), na_txt, font=f_pct)
            draw.text((954 - (b_na[2] - b_na[0]), y0 + (row_h - 40) // 2), na_txt, font=f_pct, fill=COLOR_FLAT)
            continue

        if q.change_pct > 0.05:
            color, arrow = COLOR_UP_RED, "▲"
        elif q.change_pct < -0.05:
            color, arrow = COLOR_DOWN_GREEN, "▼"
        else:
            color, arrow = COLOR_FLAT, "—"

        price_str = f"{q.price:,.2f}" if q.price < 1000 else f"{q.price:,.0f}"
        pct_str = f"{arrow} {abs(q.change_pct):.2f}%"

        b_pr = draw.textbbox((0, 0), price_str, font=f_price)
        b_pct = draw.textbbox((0, 0), pct_str, font=f_pct)
        draw.text((954 - (b_pr[2] - b_pr[0]), y0 + 18), price_str, font=f_price, fill=theme["text_dark"])
        draw.text((954 - (b_pct[2] - b_pct[0]), y0 + 70), pct_str, font=f_pct, fill=color)


def _build_markets_fx_overlay(
    us_stocks: list[StockQuote],
    tw_stocks: list[StockQuote],
    fx_quotes: list[FxQuote],
    dt: datetime,
    weather_type: str,
    voice_label: str,
    theme: dict,
    modules: dict[str, bool],
    lunar_info: LunarInfo | None = None,
) -> Image.Image:
    """建立第 2 幕：美台股市焦點 ＋ 熱門匯率看板"""
    layer = _build_header_overlay(dt, weather_type, voice_label, theme, lunar_info)
    draw = ImageDraw.Draw(layer)

    draw.rounded_rectangle([56, 368, 1024, 1380], radius=38, fill=theme["card_bg"], outline=theme["card_border"], width=2)

    f_sec = _get_font(44, bold=True)
    f_sub = _get_font(28, bold=False)
    draw.text((100, 402), "財經速覽・股市與匯率", font=f_sec, fill=theme["text_dark"])
    sub_txt = "紅漲 ‧ 綠跌"
    b_sub = draw.textbbox((0, 0), sub_txt, font=f_sub)
    draw.text((980 - (b_sub[2] - b_sub[0]), 416), sub_txt, font=f_sub, fill=theme["text_muted"])
    draw.line([(100, 468), (980, 468)], fill=theme["divider"], width=2)

    # 挑選焦點股市（美股 2 檔 + 台股 2 檔，共 4 列）
    picked: list[StockQuote] = []
    if modules.get("us_market", True):
        picked.extend(us_stocks[:2])
    if modules.get("tw_market", True):
        picked.extend(tw_stocks[:2])
    if picked:
        _draw_stock_rows(draw, picked[:4], y_start=488, row_h=116, theme=theme)

    # 下方熱門匯率雙卡片
    if modules.get("fx", True) and fx_quotes:
        fx_y0 = 1070 if picked else 520
        fx_y1 = fx_y0 + 258
        f_fx_title = _get_font(34, bold=True)
        f_fx_rate = _get_font(52, bold=True)
        f_fx_pct = _get_font(30, bold=True)

        draw.text((100, fx_y0 - 46), "今日熱門參考匯率", font=_get_font(34, bold=True), fill=theme["text_muted"])

        card_w = 432
        for idx, fx in enumerate(fx_quotes[:2]):
            x0 = 96 + idx * (card_w + 24)
            x1 = x0 + card_w
            draw.rounded_rectangle([x0, fx_y0, x1, fx_y1], radius=26, fill=theme["subcard_bg"])
            draw.text((x0 + 28, fx_y0 + 26), fx.name, font=f_fx_title, fill=theme["text_dark"])
            if fx.available:
                rate_str = f"{fx.rate:.{fx.decimals}f} 元"
                draw.text((x0 + 28, fx_y0 + 96), rate_str, font=f_fx_rate, fill=theme["accent"])
                if fx.change_pct > 0.05:
                    c, arr = COLOR_UP_RED, "▲"
                elif fx.change_pct < -0.05:
                    c, arr = COLOR_DOWN_GREEN, "▼"
                else:
                    c, arr = COLOR_FLAT, "—"
                draw.text((x0 + 28, fx_y0 + 184), f"較前日 {arr} {abs(fx.change_pct):.2f}%", font=f_fx_pct, fill=c)
            else:
                draw.text((x0 + 28, fx_y0 + 110), "暫無報價", font=f_fx_title, fill=COLOR_FLAT)

    return layer


def _build_lunar_quote_overlay(
    lunar_info: LunarInfo,
    dt: datetime,
    weather_type: str,
    voice_label: str,
    theme: dict,
) -> Image.Image:
    """建立第 3 幕：農曆節氣養生 ＋ 暖心早安金句"""
    layer = _build_header_overlay(dt, weather_type, voice_label, theme, lunar_info)
    draw = ImageDraw.Draw(layer)

    draw.rounded_rectangle([56, 368, 1024, 1380], radius=38, fill=theme["card_bg"], outline=theme["card_border"], width=2)

    f_sec = _get_font(46, bold=True)
    draw.text((100, 405), "節氣養生・暖心早安", font=f_sec, fill=theme["text_dark"])
    draw.line([(100, 476), (980, 476)], fill=theme["divider"], width=2)

    # 上半部：農曆與節氣卡片
    draw.rounded_rectangle([96, 512, 984, 880], radius=28, fill=theme["subcard_bg"])
    f_lunar = _get_font(52, bold=True)
    f_jq = _get_font(38, bold=True)
    f_tip = _get_font(34, bold=False)

    lunar_full = f"農曆 {lunar_info.ganzhi_year} {lunar_info.lunar_date}"
    draw.text((136, 548), lunar_full, font=f_lunar, fill=theme["text_dark"])

    if lunar_info.current_jieqi:
        jq_badge = f"今日節氣・{lunar_info.current_jieqi}"
    else:
        jq_badge = f"距離「{lunar_info.next_jieqi}」還有 {lunar_info.days_to_next} 天"

    jb = draw.textbbox((0, 0), jq_badge, font=f_jq)
    jw, jh = jb[2] - jb[0], jb[3] - jb[1]
    draw.rounded_rectangle([136, 636, 136 + jw + 48, 636 + jh + 24], radius=24, fill=theme["badge_bg"])
    draw.text((160, 646), jq_badge, font=f_jq, fill=theme["accent"])

    # 養生小叮嚀支援自動換行，確保不超出卡片寬度
    tip_text = f"養生小叮嚀：{lunar_info.health_tip}"
    max_chars_per_line = 22
    tip_lines = [tip_text[i:i + max_chars_per_line] for i in range(0, len(tip_text), max_chars_per_line)][:2]
    for idx, line in enumerate(tip_lines):
        draw.text((136, 742 + idx * 46), line, font=f_tip, fill=theme["text_muted"])

    # 下半部：暖心早安金句卡片
    draw.rounded_rectangle([96, 924, 984, 1320], radius=28, fill=theme["subcard_bg"])
    wish1, wish2 = get_morning_quote(dt)
    f_wish = _get_font(44, bold=True)
    f_wish_sub = _get_font(34, bold=False)

    b1 = draw.textbbox((0, 0), wish1, font=f_wish)
    b2 = draw.textbbox((0, 0), wish2, font=f_wish_sub)
    draw.text(((VIDEO_WIDTH - (b1[2] - b1[0])) // 2, 1020), wish1, font=f_wish, fill=theme["text_dark"])
    draw.text(((VIDEO_WIDTH - (b2[2] - b2[0])) // 2, 1125), wish2, font=f_wish_sub, fill=theme["text_muted"])

    return layer


def _prepare_ken_burns_bg(img: Image.Image) -> Image.Image:
    """將背景圖統一縮放裁切為 1.08 倍 9:16，供 Ken Burns 緩慢推鏡使用"""
    img = img.convert("RGB")
    target_w = int(VIDEO_WIDTH * 1.08)
    target_h = int(VIDEO_HEIGHT * 1.08)
    img_ratio = img.width / img.height
    target_ratio = target_w / target_h
    if img_ratio > target_ratio:
        new_h = target_h
        new_w = int(new_h * img_ratio)
    else:
        new_w = target_w
        new_h = int(new_w / img_ratio)
    resized = img.resize((new_w, new_h), Image.Resampling.LANCZOS)
    left = (new_w - target_w) // 2
    top = (new_h - target_h) // 2
    return resized.crop((left, top, left + target_w, top + target_h))


def _generate_daily_ai_background(weather_type: str, style_key: str, dt: datetime) -> Image.Image | None:
    """若設定了 GEMINI_API_KEY，依當日天氣、季節與藝術風格現場即時生成全新 9:16 晨景圖"""
    api_key = os.environ.get("GEMINI_API_KEY", "").strip()
    if not api_key:
        return None

    style_prompts = {
        "ghibli": "Studio Ghibli anime hand-painted aesthetic, vibrant lush colors, warm healing atmosphere",
        "realistic": "Photorealistic DSLR morning landscape photography, crisp natural lighting, serene depth",
        "ink_wash": "Traditional East Asian ink wash and watercolor painting, soft misty gradients, poetic elegance",
        "watercolor_floral": "Delicate Taiwanese watercolor floral and songbird morning painting, soft pastel washes",
        "taiwan_landmark": "Storybook gouache and ink-line illustration of Taiwanese morning city and mountain mist",
        "festive_gold": "Refined modern red and champagne gold festive Taiwanese morning illustration, warm lanterns",
        "dark_fintech": "Minimalist dark obsidian fintech wallpaper with glowing cyan and amber abstract trend lines",
    }
    weather_prompts = {
        "sunny": "bright golden sunrise, clear blue sky with soft white clouds",
        "cloudy": "gentle overcast morning sky, soft diffused dawn light and drifting clouds",
        "rainy": "peaceful morning rain, misty atmosphere and glistening wet scenery",
    }
    taiwan_scenes = [
        "Taiwanese mountain tea plantation and cozy village rooftops",
        "tranquil Taiwanese eastern coastline and coastal hills",
        "misty Taipei basin and distant green mountain ridges",
        "quiet Taiwanese countryside valley with winding river and trees",
        "scenic Taiwanese lakeside pavilion surrounded by morning trees",
    ]
    scene = random.choice(taiwan_scenes)
    prompt = (
        f"Vertical 9:16 portrait morning landscape illustration, NO text, NO letters, NO watermarks, "
        f"clean soft upper sky area for UI overlay. Scene: {scene} in month {dt.month}. "
        f"Weather: {weather_prompts.get(weather_type, weather_prompts['cloudy'])}. "
        f"Art style: {style_prompts.get(style_key, style_prompts['ghibli'])}."
    )

    try:
        resp = requests.post(
            "https://generativelanguage.googleapis.com/v1beta/interactions",
            headers={
                "x-goog-api-key": api_key,
                "Content-Type": "application/json",
                "Api-Revision": "2026-05-20",
            },
            json={
                "model": "gemini-nano-banana-2.1",
                "input": prompt,
                "response_format": [{"type": "image"}],
            },
            timeout=45,
        )
        resp.raise_for_status()
        outputs = resp.json().get("outputs", [])
        for out in outputs:
            if out.get("type") == "image" and out.get("data"):
                img_bytes = base64.b64decode(out["data"])
                print("   → 已透過 Gemini API 即時生成今日專屬 AI 背景圖！")
                return _prepare_ken_burns_bg(Image.open(BytesIO(img_bytes)))
    except Exception as exc:
        print(f"   → 即時 AI 生圖略過（將改用內建圖庫）：{exc}")
    return None


def _load_ai_background(weather_type: str, style_key: str, dt: datetime) -> Image.Image | None:
    """
    載入每日背景圖（支援每日即時 AI 生圖 -> 多圖庫隨機抽選 -> 單圖保底）：
    1. 若設定 GEMINI_API_KEY，現場生成全新背景圖
    2. 優先尋找 assets/backgrounds/{weather_type}/{style_key}/ 內多張隨機抽選
    3. 其次尋找 assets/backgrounds/{weather_type}/{style_key}.{jpg|png|webp}
    4. 最後 fallback 至 assets/backgrounds/{weather_type}/ 或 {weather_type}.jpg
    """
    live_bg = _generate_daily_ai_background(weather_type, style_key, dt)
    if live_bg is not None:
        return live_bg

    bg_root = ASSETS_DIR / "backgrounds"
    if not bg_root.exists():
        return None

    chosen: Path | None = None
    cards_dir = bg_root / "cards"
    if cards_dir.is_dir():
        for ext in (".jpg", ".jpeg", ".png", ".webp"):
            p = cards_dir / f"{style_key}{ext}"
            if p.exists():
                chosen = p
                break

    sub_dir = bg_root / weather_type
    if chosen is None and sub_dir.is_dir():
        style_dir = sub_dir / style_key
        if style_dir.is_dir():
            pool = [p for ext in ("*.jpg", "*.jpeg", "*.png", "*.webp") for p in style_dir.glob(ext)]
            if pool:
                chosen = random.choice(pool)
        if chosen is None:
            for ext in (".jpg", ".jpeg", ".png", ".webp"):
                p = sub_dir / f"{style_key}{ext}"
                if p.exists():
                    chosen = p
                    break
        if chosen is None:
            candidates = [p for ext in ("*.jpg", "*.jpeg", "*.png", "*.webp") for p in sub_dir.glob(ext)]
            if candidates:
                chosen = random.choice(candidates)

    if chosen is None:
        for ext in (".jpg", ".jpeg", ".png", ".webp"):
            p = bg_root / f"{weather_type}{ext}"
            if p.exists():
                chosen = p
                break

    if chosen is None:
        return None

    return _prepare_ken_burns_bg(Image.open(chosen))


def _crop_ken_burns_frame(oversized_bg: Image.Image, progress: float) -> Image.Image:
    """依時間進度 (0.0 -> 1.0) 裁切出緩慢推鏡 (Zoom-in) 的 1080x1920 畫面"""
    ow, oh = oversized_bg.size
    scale = 1.06 - 0.06 * progress
    crop_w = int(VIDEO_WIDTH * scale)
    crop_h = int(VIDEO_HEIGHT * scale)
    max_dx = max(0, ow - crop_w)
    max_dy = max(0, oh - crop_h)
    x0 = int(max_dx * (0.35 + 0.30 * progress))
    y0 = int(max_dy * 0.5)
    cropped = oversized_bg.crop((x0, y0, x0 + crop_w, y0 + crop_h))
    return cropped.resize((VIDEO_WIDTH, VIDEO_HEIGHT), Image.Resampling.BILINEAR)


def render_animated_video_stream(
    segments: list[dict],
    weathers: list[CityWeather],
    us_stocks: list[StockQuote],
    tw_stocks: list[StockQuote],
    dominant_weather: str,
    voice_label: str,
    out_video_path: Path,
    dt: datetime | None = None,
    fx_quotes: list[FxQuote] | None = None,
    lunar_info: LunarInfo | None = None,
    modules: dict[str, bool] | None = None,
    style_override: str | None = None,
) -> Path:
    """
    依各段配音時長與今日面板藝術風格，連續渲染 AI 風景運鏡 + 動態天氣元素 + 對應資訊看板，
    直接透過管線送入 FFmpeg 產出無聲影片軌
    """
    now = dt or datetime.now()
    mods = modules or dict(DEFAULT_MODULES)
    style_key, theme = select_panel_style(dominant_weather, now, style_override)
    print(f"   → 本次面板藝術風格：{theme['label']} ({style_key})")

    ai_bg = _load_ai_background(dominant_weather, style_key, now)
    sky_base = None
    if ai_bg is None:
        top_rgb, bottom_rgb = _get_sky_palette(dominant_weather)
        sky_base = _create_vertical_gradient(top_rgb, bottom_rgb)

    overlays: dict[str, Image.Image] = {}
    if mods.get("weather", True):
        overlays["weather"] = _build_weather_card_overlay(
            weathers,
            now,
            dominant_weather,
            voice_label,
            theme,
            show_aqi=mods.get("aqi", True),
            lunar_info=lunar_info if mods.get("lunar_quote", True) else None,
        )
    if mods.get("us_market", True) or mods.get("tw_market", True) or mods.get("fx", True):
        overlays["markets_fx"] = _build_markets_fx_overlay(
            us_stocks,
            tw_stocks,
            fx_quotes or [],
            now,
            dominant_weather,
            voice_label,
            theme,
            mods,
            lunar_info=lunar_info if mods.get("lunar_quote", True) else None,
        )
    if mods.get("lunar_quote", True) and lunar_info is not None:
        overlays["lunar_quote"] = _build_lunar_quote_overlay(
            lunar_info,
            now,
            dominant_weather,
            voice_label,
            theme,
        )

    total_frames = sum(max(1, int(round(seg["duration"] * VIDEO_FPS))) for seg in segments)

    cmd = [
        "ffmpeg",
        "-y",
        "-f",
        "rawvideo",
        "-vcodec",
        "rawvideo",
        "-pix_fmt",
        "rgb24",
        "-s",
        f"{VIDEO_WIDTH}x{VIDEO_HEIGHT}",
        "-r",
        str(VIDEO_FPS),
        "-i",
        "-",
        "-c:v",
        "libx264",
        "-pix_fmt",
        "yuv420p",
        "-preset",
        "medium",
        "-crf",
        "20",
        str(out_video_path),
    ]

    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
    global_frame = 0

    try:
        for seg in segments:
            seg_frames = max(1, int(round(seg["duration"] * VIDEO_FPS)))
            card_overlay = overlays[seg["id"]]
            for _ in range(seg_frames):
                t_sec = global_frame / VIDEO_FPS
                progress = global_frame / max(total_frames - 1, 1)
                frame_base = _crop_ken_burns_frame(ai_bg, progress) if ai_bg is not None else sky_base
                bg_with_weather = _draw_animated_weather_layer(frame_base, dominant_weather, t_sec)
                final_frame = Image.alpha_composite(bg_with_weather, card_overlay).convert("RGB")
                proc.stdin.write(final_frame.tobytes())
                global_frame += 1
        proc.stdin.close()
        stderr = proc.stderr.read().decode("utf-8", errors="replace")
        ret = proc.wait()
        if ret != 0:
            raise RuntimeError(f"FFmpeg 視訊編碼失敗：\n{stderr}")
    except Exception:
        proc.kill()
        raise

    return out_video_path
