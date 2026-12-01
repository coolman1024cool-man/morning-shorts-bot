# -*- coding: utf-8 -*-
"""
早安財經天氣短影音自動化產線 - 視覺與動態背景渲染模組
特色：
1. 親民、簡約、清新色系（1080x1920 直式 9:16）
2. 依天氣自動切換動態背景（晴天太陽、陰天多雲、雨天打傘＋細雨飄落）
3. 台北、新竹、台中、高雄天氣卡片 ＋ 美股／台股紅漲綠跌清晰看板
4. 直接透過管線輸出 Raw Video 給 FFmpeg 編碼，零大量暫存圖片
"""

from datetime import datetime
import math
from pathlib import Path
import random
import subprocess
from PIL import Image, ImageDraw, ImageFont

from config import VIDEO_WIDTH, VIDEO_HEIGHT, VIDEO_FPS, ASSETS_DIR
from data_fetcher import CityWeather, StockQuote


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


def _build_header_overlay(dt: datetime, weather_type: str, voice_label: str) -> Image.Image:
    """建立頂部早安標題區透明圖層"""
    layer = Image.new("RGBA", (VIDEO_WIDTH, VIDEO_HEIGHT), (0, 0, 0, 0))
    draw = ImageDraw.Draw(layer)

    roc_year = dt.year - 1911
    weekdays = ["一", "二", "三", "四", "五", "六", "日"]
    date_str = f"民國 {roc_year} 年 {dt.month:02d} 月 {dt.day:02d} 日  星期{weekdays[dt.weekday()]}"

    f_title = _get_font(72, bold=True)
    f_date = _get_font(40, bold=True)
    f_badge = _get_font(30, bold=False)

    # 左上角簡約膠囊日期標籤（動態計算寬度確保文字完整包覆）
    date_bbox = draw.textbbox((0, 0), date_str, font=f_date)
    date_w = date_bbox[2] - date_bbox[0]
    date_h = date_bbox[3] - date_bbox[1]
    pill_x0, pill_y0 = 60, 108
    pill_x1 = pill_x0 + date_w + 64
    pill_y1 = pill_y0 + max(78, date_h + 30)
    draw.rounded_rectangle(
        [pill_x0, pill_y0, pill_x1, pill_y1],
        radius=(pill_y1 - pill_y0) // 2,
        fill=(255, 255, 255, 225),
        outline=(255, 255, 255, 255),
        width=2,
    )
    draw.text((pill_x0 + 32, pill_y0 + (pill_y1 - pill_y0 - date_h) // 2 - 4), date_str, font=f_date, fill=COLOR_TEXT_DARK)

    # 主標題
    draw.text((64, 206), "早安・晨間快報", font=f_title, fill=COLOR_TEXT_DARK)

    # 副標提示今日天候與聲線
    w_label = {"sunny": "今日晴朗", "cloudy": "今日多雲", "rainy": "今日有雨・記得帶傘"}[weather_type]
    draw.text((68, 298), f"{w_label}  |  {voice_label}", font=f_badge, fill=COLOR_TEXT_MUTED)

    return layer


def _build_weather_card_overlay(weathers: list[CityWeather], dt: datetime, weather_type: str, voice_label: str) -> Image.Image:
    """建立第 1 幕：北中南＋新竹天氣看板圖層"""
    layer = _build_header_overlay(dt, weather_type, voice_label)
    draw = ImageDraw.Draw(layer)

    # 主卡片容器
    draw.rounded_rectangle([56, 368, 1024, 1380], radius=38, fill=COLOR_CARD_BG, outline=COLOR_CARD_BORDER, width=2)

    f_sec = _get_font(48, bold=True)
    f_city = _get_font(50, bold=True)
    f_temp = _get_font(52, bold=True)
    f_desc = _get_font(32, bold=False)

    draw.text((100, 405), "台灣今日天氣預報", font=f_sec, fill=COLOR_TEXT_DARK)
    draw.line([(100, 476), (980, 476)], fill=(230, 236, 242, 255), width=2)

    # 4 個城市橫條卡片
    y_start = 505
    row_h = 192
    for idx, w in enumerate(weathers[:4]):
        y0 = y_start + idx * (row_h + 16)
        y1 = y0 + row_h
        draw.rounded_rectangle([96, y0, 984, y1], radius=26, fill=(247, 250, 253, 245))

        # 放大版迷你天氣圖示
        _draw_mini_weather_icon(draw, 175, y0 + row_h // 2, w.condition_type, scale=1.35)

        # 城市名稱與天候描述
        draw.text((258, y0 + 34), w.name, font=f_city, fill=COLOR_TEXT_DARK)
        draw.text((258, y0 + 112), f"{w.condition_text}・降雨機率 {w.rain_prob}%", font=f_desc, fill=COLOR_TEXT_MUTED)

        # 右側溫度區間
        temp_str = f"{w.temp_min}° - {w.temp_max}°C"
        bbox = draw.textbbox((0, 0), temp_str, font=f_temp)
        tw = bbox[2] - bbox[0]
        draw.text((954 - tw, y0 + 62), temp_str, font=f_temp, fill=COLOR_ACCENT_BLUE)

    return layer


def _draw_stock_rows(
    draw: ImageDraw.ImageDraw,
    quotes: list[StockQuote],
    y_start: int,
    row_h: int,
) -> None:
    """繪製股市數據列表（紅漲綠跌）"""
    f_name = _get_font(48, bold=True)
    f_price = _get_font(48, bold=True)
    f_pct = _get_font(40, bold=True)

    for idx, q in enumerate(quotes):
        y0 = y_start + idx * (row_h + 18)
        y1 = y0 + row_h
        draw.rounded_rectangle([96, y0, 984, y1], radius=26, fill=(247, 250, 253, 245))

        draw.text((136, y0 + (row_h - 56) // 2), q.name, font=f_name, fill=COLOR_TEXT_DARK)

        if not q.available:
            na_txt = "暫無報價"
            b_na = draw.textbbox((0, 0), na_txt, font=f_pct)
            w_na = b_na[2] - b_na[0]
            draw.text((954 - w_na, y0 + (row_h - 46) // 2), na_txt, font=f_pct, fill=COLOR_FLAT)
            continue

        if q.change_pct > 0.05:
            color = COLOR_UP_RED
            arrow = "▲"
        elif q.change_pct < -0.05:
            color = COLOR_DOWN_GREEN
            arrow = "▼"
        else:
            color = COLOR_FLAT
            arrow = "—"

        price_str = f"{q.price:,.2f}" if q.price < 1000 else f"{q.price:,.0f}"
        pct_str = f"{arrow} {abs(q.change_pct):.2f}%"

        b_pct = draw.textbbox((0, 0), pct_str, font=f_pct)
        w_pct = b_pct[2] - b_pct[0]
        draw.text((954 - w_pct, y0 + row_h // 2 + 8), pct_str, font=f_pct, fill=color)

        b_pr = draw.textbbox((0, 0), price_str, font=f_price)
        w_pr = b_pr[2] - b_pr[0]
        draw.text((954 - w_pr, y0 + row_h // 2 - 54), price_str, font=f_price, fill=COLOR_TEXT_DARK)


def _build_us_market_overlay(us_stocks: list[StockQuote], dt: datetime, weather_type: str, voice_label: str) -> Image.Image:
    """建立第 2 幕：美國股市收盤看板圖層"""
    layer = _build_header_overlay(dt, weather_type, voice_label)
    draw = ImageDraw.Draw(layer)

    draw.rounded_rectangle([56, 368, 1024, 1380], radius=38, fill=COLOR_CARD_BG, outline=COLOR_CARD_BORDER, width=2)

    f_sec = _get_font(48, bold=True)
    f_sub = _get_font(30, bold=False)
    draw.text((100, 405), "美國股市・最新收盤", font=f_sec, fill=COLOR_TEXT_DARK)
    sub_txt = "紅漲 ‧ 綠跌"
    b_sub = draw.textbbox((0, 0), sub_txt, font=f_sub)
    draw.text((980 - (b_sub[2] - b_sub[0]), 420), sub_txt, font=f_sub, fill=COLOR_TEXT_MUTED)
    draw.line([(100, 476), (980, 476)], fill=(230, 236, 242, 255), width=2)

    _draw_stock_rows(draw, us_stocks[:4], y_start=505, row_h=190)
    return layer


def _build_tw_market_overlay(tw_stocks: list[StockQuote], dt: datetime, weather_type: str, voice_label: str) -> Image.Image:
    """建立第 3 幕：台灣股市焦點＋早安祝福圖層"""
    layer = _build_header_overlay(dt, weather_type, voice_label)
    draw = ImageDraw.Draw(layer)

    draw.rounded_rectangle([56, 368, 1024, 1380], radius=38, fill=COLOR_CARD_BG, outline=COLOR_CARD_BORDER, width=2)

    f_sec = _get_font(48, bold=True)
    f_sub = _get_font(30, bold=False)
    draw.text((100, 405), "台灣股市・盤前參考", font=f_sec, fill=COLOR_TEXT_DARK)
    sub_txt = "前一交易日收盤"
    b_sub = draw.textbbox((0, 0), sub_txt, font=f_sub)
    draw.text((980 - (b_sub[2] - b_sub[0]), 420), sub_txt, font=f_sub, fill=COLOR_TEXT_MUTED)
    draw.line([(100, 476), (980, 476)], fill=(230, 236, 242, 255), width=2)

    _draw_stock_rows(draw, tw_stocks[:2], y_start=520, row_h=210)

    # 底部暖心早安小語卡片
    draw.rounded_rectangle([96, 1010, 984, 1280], radius=28, fill=(255, 248, 235, 245))
    f_wish = _get_font(48, bold=True)
    f_wish_sub = _get_font(34, bold=False)
    wish1 = "新的一天，保持好心情"
    wish2 = "祝您今天工作與投資都順心愉快"
    b1 = draw.textbbox((0, 0), wish1, font=f_wish)
    b2 = draw.textbbox((0, 0), wish2, font=f_wish_sub)
    draw.text(((VIDEO_WIDTH - (b1[2] - b1[0])) // 2, 1075), wish1, font=f_wish, fill=COLOR_TEXT_DARK)
    draw.text(((VIDEO_WIDTH - (b2[2] - b2[0])) // 2, 1158), wish2, font=f_wish_sub, fill=COLOR_TEXT_MUTED)

    return layer


def _load_ai_background(weather_type: str) -> Image.Image | None:
    """
    載入對應天候的 AI 風景圖（支援 assets/backgrounds/{weather_type}.jpg|.png
    或 assets/backgrounds/{weather_type}/ 資料夾內隨機挑選）
    """
    bg_root = ASSETS_DIR / "backgrounds"
    if not bg_root.exists():
        return None

    candidates: list[Path] = []
    sub_dir = bg_root / weather_type
    if sub_dir.is_dir():
        for ext in ("*.jpg", "*.jpeg", "*.png", "*.webp"):
            candidates.extend(sub_dir.glob(ext))

    if not candidates:
        for ext in (".jpg", ".jpeg", ".png", ".webp"):
            p = bg_root / f"{weather_type}{ext}"
            if p.exists():
                candidates.append(p)

    if not candidates:
        return None

    chosen = random.choice(candidates)
    img = Image.open(chosen).convert("RGB")
    # 預先放大至 1.08 倍，供 Ken Burns 緩慢推鏡運鏡使用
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


def _crop_ken_burns_frame(oversized_bg: Image.Image, progress: float) -> Image.Image:
    """依時間進度 (0.0 -> 1.0) 裁切出緩慢推鏡 (Zoom-in) 的 1080x1920 畫面"""
    ow, oh = oversized_bg.size
    # 從 1.06x 緩慢推近至 1.00x
    scale = 1.06 - 0.06 * progress
    crop_w = int(VIDEO_WIDTH * scale)
    crop_h = int(VIDEO_HEIGHT * scale)
    # 帶有一點點柔和的水平微幅移動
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
) -> Path:
    """
    依各段配音時長，連續渲染 AI 風景運鏡 + 動態天氣元素 + 對應資訊看板，
    直接透過管線送入 FFmpeg 產出無聲影片軌
    """
    now = dt or datetime.now()
    ai_bg = _load_ai_background(dominant_weather)
    sky_base = None
    if ai_bg is None:
        top_rgb, bottom_rgb = _get_sky_palette(dominant_weather)
        sky_base = _create_vertical_gradient(top_rgb, bottom_rgb)

    overlays = {
        "weather": _build_weather_card_overlay(weathers, now, dominant_weather, voice_label),
        "us_market": _build_us_market_overlay(us_stocks, now, dominant_weather, voice_label),
        "tw_market": _build_tw_market_overlay(tw_stocks, now, dominant_weather, voice_label),
    }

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
