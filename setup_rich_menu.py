# -*- coding: utf-8 -*-
"""
早安財經天氣短影音自動化產線 - 高質感半高圖文選單（Rich Menu）產生與自動部署工具
1. 使用 Pillow 繪製 2500 x 843 px 的精巧半高晨間橫幅圖（assets/rich_menu_banner.png）
2. 透過 LINE Messaging API 建立圖文選單、上傳圖片並設為官方帳號預設選單
"""

import argparse
import os
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont
import requests

from config import ASSETS_DIR

BANNER_WIDTH = 2500
BANNER_HEIGHT = 843
BANNER_PATH = ASSETS_DIR / "rich_menu_banner.png"
LIFF_URL = "https://liff.line.me/2012919841-pJ950j6d"


def _load_cjk_font(size: int, bold: bool = True) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    """載入系統繁體中文字體（支援 Windows 與 Linux）"""
    candidates = (
        [
            r"C:\Windows\Fonts\msjhbd.ttc",
            r"C:\Windows\Fonts\msjh.ttc",
            "/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc",
            "/usr/share/fonts/truetype/noto/NotoSansCJK-Bold.ttc",
        ]
        if bold
        else [
            r"C:\Windows\Fonts\msjh.ttc",
            r"C:\Windows\Fonts\msjhbd.ttc",
            "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
            "/usr/share/fonts/truetype/noto/NotoSansCJK-Regular.ttc",
        ]
    )
    for path in candidates:
        if Path(path).exists():
            return ImageFont.truetype(path, size=size)
    return ImageFont.load_default()


def generate_rich_menu_banner(out_path: Path = BANNER_PATH) -> Path:
    """繪製高質感精巧半高圖文選單橫幅圖片（2500 x 843）"""
    out_path.parent.mkdir(parents=True, exist_ok=True)
    img = Image.new("RGBA", (BANNER_WIDTH, BANNER_HEIGHT), (240, 249, 255, 255))
    draw = ImageDraw.Draw(img)

    # 柔和晨間天際藍漸層底色
    top_rgb = (224, 242, 254)
    bot_rgb = (241, 245, 249)
    for y in range(BANNER_HEIGHT):
        t = y / (BANNER_HEIGHT - 1)
        r = int(top_rgb[0] * (1 - t) + bot_rgb[0] * t)
        g = int(top_rgb[1] * (1 - t) + bot_rgb[1] * t)
        b = int(top_rgb[2] * (1 - t) + bot_rgb[2] * t)
        draw.line([(0, y), (BANNER_WIDTH, y)], fill=(r, g, b, 255))

    # 裝飾性柔和光暈圓形
    glow = Image.new("RGBA", (BANNER_WIDTH, BANNER_HEIGHT), (0, 0, 0, 0))
    glow_draw = ImageDraw.Draw(glow)
    glow_draw.ellipse([1820, -240, 2680, 620], fill=(14, 165, 233, 38))
    glow_draw.ellipse([-180, 320, 560, 1060], fill=(6, 199, 85, 28))
    img = Image.alpha_composite(img, glow)
    draw = ImageDraw.Draw(img)

    # 中央圓角白卡片柔和陰影與主體
    shadow = Image.new("RGBA", (BANNER_WIDTH, BANNER_HEIGHT), (0, 0, 0, 0))
    shadow_draw = ImageDraw.Draw(shadow)
    card_rect = [76, 76, BANNER_WIDTH - 76, BANNER_HEIGHT - 76]
    shadow_draw.rounded_rectangle(
        [card_rect[0], card_rect[1] + 12, card_rect[2], card_rect[3] + 12],
        radius=56,
        fill=(15, 23, 42, 24),
    )
    img = Image.alpha_composite(img, shadow)
    draw = ImageDraw.Draw(img)
    draw.rounded_rectangle(
        card_rect,
        radius=56,
        fill=(255, 255, 255, 248),
        outline=(203, 213, 225, 255),
        width=4,
    )

    # 左側暖陽徽章圖示（含太陽放射光芒）
    badge_cx, badge_cy, badge_r = 250, BANNER_HEIGHT // 2, 108
    draw.ellipse(
        [badge_cx - badge_r, badge_cy - badge_r, badge_cx + badge_r, badge_cy + badge_r],
        fill=(254, 243, 199, 255),
        outline=(251, 191, 36, 255),
        width=6,
    )
    sun_r = 46
    draw.ellipse(
        [badge_cx - sun_r, badge_cy - sun_r, badge_cx + sun_r, badge_cy + sun_r],
        fill=(245, 158, 11, 255),
    )
    import math
    for deg in range(0, 360, 45):
        rad = math.radians(deg)
        x1 = badge_cx + int(math.cos(rad) * 62)
        y1 = badge_cy + int(math.sin(rad) * 62)
        x2 = badge_cx + int(math.cos(rad) * 78)
        y2 = badge_cy + int(math.sin(rad) * 78)
        draw.line([(x1, y1), (x2, y2)], fill=(245, 158, 11, 255), width=8)

    # 文字區塊
    font_title = _load_cjk_font(104, bold=True)
    font_sub = _load_cjk_font(54, bold=False)
    font_btn = _load_cjk_font(66, bold=True)

    text_x = 420
    draw.text((text_x, 220), "客製我的早安快報", font=font_title, fill=(15, 23, 42, 255))
    draw.text(
        (text_x, 388),
        "自選美台股 ・ 匯率 ・ 天氣 AQI ・ 金句 ・ 語音聲線",
        font=font_sub,
        fill=(71, 85, 105, 255),
    )

    # 底部小標籤
    pill_rect = [text_x, 515, text_x + 710, 615]
    draw.rounded_rectangle(pill_rect, radius=50, fill=(224, 242, 254, 255))
    font_tag = _load_cjk_font(44, bold=True)
    draw.text((text_x + 42, 535), "每日 05:00 準時推播專屬短影音", font=font_tag, fill=(2, 132, 199, 255))

    # 右側 LINE 綠色行動按鈕（以幾何三角形替代符號避免缺字）
    btn_rect = [1810, 295, 2345, 548]
    draw.rounded_rectangle(btn_rect, radius=126, fill=(6, 199, 85, 255))
    draw.text((1895, 374), "立即設定", font=font_btn, fill=(255, 255, 255, 255))
    tri = [(2220, 396), (2220, 448), (2266, 422)]
    draw.polygon(tri, fill=(255, 255, 255, 255))

    img.convert("RGB").save(out_path, format="PNG", optimize=True)
    print(f"圖文選單圖片已生成：{out_path}")
    return out_path


def deploy_rich_menu(image_path: Path = BANNER_PATH, liff_url: str = LIFF_URL) -> str:
    """透過 LINE Messaging API 建立、上傳圖片並設為預設圖文選單"""
    token = os.environ.get("LINE_CHANNEL_ACCESS_TOKEN", "").strip()
    if not token:
        raise RuntimeError("缺少環境變數 LINE_CHANNEL_ACCESS_TOKEN")
    if not image_path.exists():
        generate_rich_menu_banner(image_path)

    headers_json = {
        "Authorization": f"Bearer {token}",
        "Content-Type": "application/json",
    }

    # 1. 建立 Rich Menu 定義
    menu_payload = {
        "size": {"width": BANNER_WIDTH, "height": BANNER_HEIGHT},
        "selected": True,
        "name": "早安財經天氣訂閱選單 (精巧版)",
        "chatBarText": "⚙️ 客製我的早安快報",
        "areas": [
            {
                "bounds": {"x": 0, "y": 0, "width": BANNER_WIDTH, "height": BANNER_HEIGHT},
                "action": {
                    "type": "uri",
                    "label": "客製我的早安快報",
                    "uri": liff_url,
                },
            }
        ],
    }
    resp = requests.post(
        "https://api.line.me/v2/bot/richmenu",
        headers=headers_json,
        json=menu_payload,
        timeout=20,
    )
    if resp.status_code != 200:
        raise RuntimeError(f"建立 Rich Menu 失敗 ({resp.status_code})：{resp.text}")
    rich_menu_id = resp.json()["richMenuId"]
    print(f"已建立 Rich Menu：{rich_menu_id}")

    # 2. 上傳圖片至該 Rich Menu
    with image_path.open("rb") as f:
        img_resp = requests.post(
            f"https://api-data.line.me/v2/bot/richmenu/{rich_menu_id}/content",
            headers={
                "Authorization": f"Bearer {token}",
                "Content-Type": "image/png",
            },
            data=f.read(),
            timeout=30,
        )
    if img_resp.status_code != 200:
        raise RuntimeError(f"上傳 Rich Menu 圖片失敗 ({img_resp.status_code})：{img_resp.text}")
    print("圖文選單圖片上傳成功！")

    # 3. 設為所有使用者的預設圖文選單
    default_resp = requests.post(
        f"https://api.line.me/v2/bot/user/all/richmenu/{rich_menu_id}",
        headers={"Authorization": f"Bearer {token}"},
        timeout=20,
    )
    if default_resp.status_code != 200:
        raise RuntimeError(f"設為預設 Rich Menu 失敗 ({default_resp.status_code})：{default_resp.text}")

    print(f"已成功將 {rich_menu_id} 設為官方帳號預設圖文選單！")
    return rich_menu_id


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="生成並部署 LINE 圖文選單")
    parser.add_argument("--generate-only", action="store_true", help="僅在本機生成圖片，不上傳")
    parser.add_argument("--deploy", action="store_true", help="上傳圖片並設為預設圖文選單")
    args = parser.parse_args()

    if not args.deploy or not BANNER_PATH.exists():
        generate_rich_menu_banner()
    if args.deploy and not args.generate_only:
        deploy_rich_menu()
