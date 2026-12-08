# -*- coding: utf-8 -*-
"""
早安財經天氣短影音自動化產線 - 手機一屏早安靜態圖生成模組 (1080 x 1620)
特色：
1. 專為手機 LINE 圖片瀏覽設計（2:3 黃金比例，點開一頁完整入目，無需上下捲動）。
2. 上半部為藝術畫框（1024 x 888），依構圖留白處題上標楷體問候、日期與暖心金句，不遮擋主視覺。
3. 下半部為高可讀性純淨資訊卡片，字級放大加粗，確保手機免縮放即可輕鬆閱讀天氣與台美股。
"""

from datetime import datetime, timedelta, timezone
from pathlib import Path
import random

from PIL import Image, ImageDraw, ImageFont

from config import ASSETS_DIR, DEFAULT_MODULES, PANEL_STYLES, get_morning_quote, select_panel_style
from data_fetcher import CityWeather, FxQuote, LunarInfo, StockQuote

CARD_W = 1080
CARD_H = 1540
ART_PAD = 28
ART_W = CARD_W - 2 * ART_PAD  # 1024
ART_H = 888

# 各風格對應的靜態圖版面配置（底色、題字位置與顏色）
CARD_LAYOUT_THEMES = {
    "watercolor_floral": {
        "canvas_bg": (252, 249, 244),
        "card_bg": (255, 255, 255),
        "chip_bg": (253, 244, 242),
        "border": (236, 222, 218),
        "art_align": "right",
        "art_anchor": (960, 125),
        "art_title_color": (68, 42, 46),
        "art_date_color": (168, 66, 86),
        "art_quote_color": (88, 62, 66),
        "art_shadow": (255, 252, 248, 200),
        "v_bias": 0.55,
    },
    "taiwan_landmark": {
        "canvas_bg": (250, 247, 240),
        "card_bg": (255, 255, 255),
        "chip_bg": (253, 245, 232),
        "border": (235, 220, 200),
        "art_align": "left",
        "art_anchor": (58, 72),
        "art_title_color": (52, 42, 38),
        "art_date_color": (184, 88, 12),
        "art_quote_color": (72, 60, 54),
        "art_shadow": (255, 250, 242, 215),
        "v_bias": 0.48,
    },
    "festive_gold": {
        "canvas_bg": (92, 18, 22),
        "card_bg": (255, 248, 240),
        "chip_bg": (253, 236, 224),
        "border": (217, 168, 78),
        "art_align": "center",
        "art_anchor": (512, 275),
        "art_title_color": (132, 22, 24),
        "art_date_color": (158, 92, 24),
        "art_quote_color": (88, 36, 36),
        "art_shadow": (255, 248, 232, 215),
        "v_bias": 0.50,
    },
    "dark_fintech": {
        "canvas_bg": (10, 16, 30),
        "card_bg": (20, 30, 50),
        "chip_bg": (30, 42, 66),
        "border": (56, 189, 248),
        "art_align": "center",
        "art_anchor": (512, 130),
        "art_title_color": (248, 250, 252),
        "art_date_color": (56, 189, 248),
        "art_quote_color": (203, 213, 225),
        "art_shadow": (2, 6, 23, 210),
        "v_bias": 0.50,
    },
    "ghibli": {
        "canvas_bg": (249, 246, 236),
        "card_bg": (255, 253, 247),
        "chip_bg": (244, 248, 238),
        "border": (220, 228, 206),
        "art_align": "left",
        "art_anchor": (56, 72),
        "art_title_color": (44, 54, 42),
        "art_date_color": (64, 132, 86),
        "art_quote_color": (66, 72, 60),
        "art_shadow": (255, 252, 244, 215),
        "v_bias": 0.45,
    },
    "realistic": {
        "canvas_bg": (241, 245, 249),
        "card_bg": (255, 255, 255),
        "chip_bg": (239, 246, 255),
        "border": (214, 226, 240),
        "art_align": "left",
        "art_anchor": (56, 72),
        "art_title_color": (255, 255, 255),
        "art_date_color": (224, 242, 254),
        "art_quote_color": (248, 250, 252),
        "art_shadow": (15, 23, 42, 185),
        "v_bias": 0.45,
    },
    "ink_wash": {
        "canvas_bg": (248, 245, 238),
        "card_bg": (253, 251, 246),
        "chip_bg": (245, 241, 232),
        "border": (224, 216, 202),
        "art_align": "right",
        "art_anchor": (960, 82),
        "art_title_color": (38, 42, 46),
        "art_date_color": (168, 62, 54),
        "art_quote_color": (72, 74, 78),
        "art_shadow": (252, 250, 244, 215),
        "v_bias": 0.45,
    },
}


def _load_font(size: int, bold: bool = False, serif: bool = False) -> ImageFont.FreeTypeFont:
    """跨平台載入繁體中文字體（Windows 標楷體/微軟正黑體 ↔ Linux Noto CJK）"""
    if serif:
        candidates = [
            r"C:\Windows\Fonts\kaiu.ttf",
            "/usr/share/fonts/opentype/noto/NotoSerifCJK-Bold.ttc",
            "/usr/share/fonts/truetype/noto/NotoSerifCJK-Bold.ttc",
            r"C:\Windows\Fonts\msjhbd.ttc",
            "/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc",
        ]
    elif bold:
        candidates = [
            r"C:\Windows\Fonts\msjhbd.ttc",
            r"C:\Windows\Fonts\msjh.ttc",
            "/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc",
            "/usr/share/fonts/truetype/noto/NotoSansCJK-Bold.ttc",
        ]
    else:
        candidates = [
            r"C:\Windows\Fonts\msjh.ttc",
            r"C:\Windows\Fonts\msjhbd.ttc",
            "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
            "/usr/share/fonts/truetype/noto/NotoSansCJK-Regular.ttc",
        ]
    for path in candidates:
        if Path(path).exists():
            return ImageFont.truetype(path, size=size)
    return ImageFont.load_default()


def _fit_cover_focused(img: Image.Image, target_w: int, target_h: int, v_bias: float = 0.5) -> Image.Image:
    """等比例滿版裁切，並支援垂直重心微調以完整保留主題"""
    src_w, src_h = img.size
    scale = max(target_w / src_w, target_h / src_h)
    new_w = int(round(src_w * scale))
    new_h = int(round(src_h * scale))
    resized = img.resize((new_w, new_h), Image.Resampling.LANCZOS)
    left = max(0, (new_w - target_w) // 2)
    top = max(0, min(new_h - target_h, int((new_h - target_h) * v_bias)))
    return resized.crop((left, top, left + target_w, top + target_h))


def _round_corners(img: Image.Image, radius: int) -> Image.Image:
    mask = Image.new("L", img.size, 0)
    ImageDraw.Draw(mask).rounded_rectangle([0, 0, img.width, img.height], radius=radius, fill=255)
    out = img.convert("RGBA")
    out.putalpha(mask)
    return out


def _draw_aligned_text(
    draw: ImageDraw.ImageDraw,
    anchor_x: int,
    y: int,
    text: str,
    font: ImageFont.FreeTypeFont,
    fill: tuple,
    shadow_fill: tuple,
    align: str = "left",
    offset: int = 2,
) -> None:
    bbox = draw.textbbox((0, 0), text, font=font)
    tw = bbox[2] - bbox[0]
    if align == "center":
        x = anchor_x - tw // 2
    elif align == "right":
        x = anchor_x - tw
    else:
        x = anchor_x

    for dx, dy in [(offset, offset), (-1, -1), (offset, 0), (0, offset)]:
        draw.text((x + dx, y + dy), text, font=font, fill=shadow_fill)
    draw.text((x, y), text, font=font, fill=fill)


def _pick_card_background(weather_type: str, style_key: str) -> Path | None:
    """尋找靜態圖對應底圖：優先專屬 cards 圖庫 -> 分天候風格圖庫 -> 通用天候圖"""
    bg_root = ASSETS_DIR / "backgrounds"
    cards_dir = bg_root / "cards"
    if cards_dir.is_dir():
        for ext in (".jpg", ".jpeg", ".png", ".webp"):
            p = cards_dir / f"{style_key}{ext}"
            if p.exists():
                return p

    sub_dir = bg_root / weather_type / style_key
    if sub_dir.is_dir():
        pool = [p for ext in ("*.jpg", "*.jpeg", "*.png", "*.webp") for p in sub_dir.glob(ext)]
        if pool:
            return random.choice(pool)

    for ext in (".jpg", ".jpeg", ".png", ".webp"):
        p = bg_root / f"{weather_type}{ext}"
        if p.exists():
            return p
    return None


def generate_morning_card(
    out_path: Path,
    weathers: list[CityWeather],
    us_stocks: list[StockQuote],
    tw_stocks: list[StockQuote],
    fx_quotes: list[FxQuote],
    lunar_info: LunarInfo,
    dominant_weather: str,
    dt: datetime | None = None,
    modules: dict[str, bool] | None = None,
    style_override: str | None = None,
) -> Path:
    """產出手機一屏完整入目的 1080 x 1620 詩意題字早安靜態圖"""
    tz_tw = timezone(timedelta(hours=8))
    now = dt or datetime.now(tz_tw)
    mods = modules or dict(DEFAULT_MODULES)

    style_key, style_cfg = select_panel_style(dominant_weather, dt=now, style_override=style_override)
    layout = CARD_LAYOUT_THEMES.get(style_key, CARD_LAYOUT_THEMES["ghibli"])

    canvas = Image.new("RGBA", (CARD_W, CARD_H), layout["canvas_bg"] + (255,))
    bg_path = _pick_card_background(dominant_weather, style_key)

    # 1. 上半部藝術畫框 (1024 x 888)
    if bg_path and bg_path.exists():
        raw_art = Image.open(bg_path).convert("RGBA")
        art = _fit_cover_focused(raw_art, ART_W, ART_H, v_bias=layout["v_bias"])
    else:
        art = Image.new("RGBA", (ART_W, ART_H), layout["chip_bg"] + (255,))

    art_draw = ImageDraw.Draw(art)
    weekdays = ["週一", "週二", "週三", "週四", "週五", "週六", "週日"]
    date_str = f"{now.year}/{now.month:02d}/{now.day:02d} ({weekdays[now.weekday()]}) ・ 農曆{lunar_info.lunar_date}"
    quote_main, quote_sub = get_morning_quote(now)

    f_art_title = _load_font(82, bold=True, serif=(style_key != "dark_fintech"))
    f_art_date = _load_font(28, bold=True)
    f_art_quote = _load_font(34, bold=True, serif=(style_key != "dark_fintech"))
    f_art_sub = _load_font(24, bold=False)

    ax, ay = layout["art_anchor"]
    align = layout["art_align"]

    _draw_aligned_text(
        art_draw, ax, ay, "早安！平安順心",
        f_art_title, layout["art_title_color"], layout["art_shadow"], align=align, offset=3,
    )
    _draw_aligned_text(
        art_draw, ax, ay + 98, date_str,
        f_art_date, layout["art_date_color"], layout["art_shadow"], align=align, offset=2,
    )
    if mods.get("lunar_quote", True):
        _draw_aligned_text(
            art_draw, ax, ay + 150, f"「{quote_main}」",
            f_art_quote, layout["art_quote_color"], layout["art_shadow"], align=align, offset=2,
        )
        _draw_aligned_text(
            art_draw, ax, ay + 196, quote_sub,
            f_art_sub, layout["art_quote_color"], layout["art_shadow"], align=align, offset=2,
        )

    art_rounded = _round_corners(art, radius=30)
    canvas.alpha_composite(art_rounded, dest=(ART_PAD, ART_PAD))

    draw = ImageDraw.Draw(canvas)
    draw.rounded_rectangle(
        [ART_PAD, ART_PAD, ART_PAD + ART_W, ART_PAD + ART_H],
        radius=30,
        outline=layout["border"],
        width=3,
    )

    # 2. 下半部高可讀性純淨資訊卡片 (y = 936..1592)
    card_top = ART_PAD + ART_H + 20
    card_box = [ART_PAD, card_top, CARD_W - ART_PAD, CARD_H - ART_PAD]
    draw.rounded_rectangle(card_box, radius=28, fill=layout["card_bg"], outline=layout["border"], width=2)

    f_city = _load_font(27, bold=True)
    f_sub = _load_font(22, bold=False)
    f_fin_name = _load_font(23, bold=False)
    f_num = _load_font(26, bold=True)
    f_tip = _load_font(21, bold=False)

    px = ART_PAD + 22
    cur_y = card_top + 20

    # 天氣與 AQI（4 城市 2x2 放大字級膠囊）
    if mods.get("weather", True) and weathers:
        gap = 14
        cw = (CARD_W - 2 * ART_PAD - 44 - gap) // 2
        ch = 84
        for idx, w in enumerate(weathers[:4]):
            r, c = divmod(idx, 2)
            bx = px + c * (cw + gap)
            by = cur_y + r * (ch + 12)
            draw.rounded_rectangle([bx, by, bx + cw, by + ch], radius=16, fill=layout["chip_bg"])
            draw.text(
                (bx + 18, by + 11),
                f"{w.name} {w.condition_text}  {w.temp_min}°~{w.temp_max}°",
                font=f_city,
                fill=style_cfg["text_dark"],
            )
            if mods.get("aqi", True):
                aqi_short = "敏感警戒" if len(w.aqi_label) > 3 else w.aqi_label
                sub_line = f"降雨 {w.rain_prob}% ・ AQI {w.aqi} ({aqi_short})"
            else:
                sub_line = f"今日降雨機率 {w.rain_prob}%"
            draw.text((bx + 18, by + 46), sub_line, font=f_sub, fill=style_cfg["text_muted"])
        cur_y += 2 * ch + 28

    # 財經與匯率焦點
    show_us = mods.get("us_market", True)
    show_tw = mods.get("tw_market", True)
    show_fx = mods.get("fx", True)

    if show_us or show_tw or show_fx:
        fin_h = max(180, (CARD_H - ART_PAD - 20) - cur_y)
        draw.rounded_rectangle([px, cur_y, CARD_W - ART_PAD - 22, cur_y + fin_h], radius=18, fill=layout["chip_bg"])

        picks: list[StockQuote] = []
        if show_us and us_stocks:
            picks.extend([us_stocks[0], us_stocks[2]] if len(us_stocks) >= 3 else us_stocks[:2])
        if show_tw and tw_stocks:
            picks.extend(tw_stocks[:2])

        up_col = style_cfg.get("up_color", (214, 69, 65))
        down_col = style_cfg.get("down_color", (38, 138, 86))

        ry = cur_y + 22
        row_step = 52 if len(picks) <= 4 else 42
        for item in picks[:4]:
            draw.text((px + 20, ry + 2), item.name, font=f_fin_name, fill=style_cfg["text_dark"])
            if item.available:
                p_str = f"{item.price:,.0f}" if item.price >= 100 else f"{item.price:,.2f}"
                if item.change_pct > 0.01:
                    c_str, c_col = f"▲ +{item.change_pct:.2f}%", up_col
                elif item.change_pct < -0.01:
                    c_str, c_col = f"▼ {item.change_pct:.2f}%", down_col
                else:
                    c_str, c_col = "— 0.00%", style_cfg["text_muted"]
                draw.text((px + 172, ry), p_str, font=f_num, fill=style_cfg["text_dark"])
                draw.text((px + 308, ry), c_str, font=f_num, fill=c_col)
            else:
                draw.text((px + 172, ry + 2), "休市 / 暫無資料", font=f_fin_name, fill=style_cfg["text_muted"])
            ry += row_step

        # 右欄：匯率 + 節氣養生
        mx = px + 492
        draw.line([(mx, cur_y + 20), (mx, cur_y + fin_h - 20)], fill=layout["border"], width=2)
        rx = mx + 22
        fy = cur_y + 22
        if show_fx and fx_quotes:
            for fx in fx_quotes[:2]:
                val = f"{fx.rate:.{fx.decimals}f}" if fx.available else "--"
                draw.text((rx, fy + 2), fx.name, font=f_fin_name, fill=style_cfg["text_dark"])
                draw.text((rx + 185, fy), val, font=f_num, fill=style_cfg["text_dark"])
                fy += 46

        tip = lunar_info.health_tip or f"距離「{lunar_info.next_jieqi}」還有 {lunar_info.days_to_next} 天"
        draw.text((rx, fy + 16), tip[:15], font=f_tip, fill=style_cfg["text_muted"])
        if len(tip) > 15:
            draw.text((rx, fy + 48), tip[15:30], font=f_tip, fill=style_cfg["text_muted"])

    out_path.parent.mkdir(parents=True, exist_ok=True)
    canvas.convert("RGB").save(out_path, format="PNG", optimize=True)
    print(f"手機一屏早安靜態圖已生成：{out_path}（風格：{style_cfg['label']}）")
    return out_path
