# -*- coding: utf-8 -*-
"""
早安財經天氣短影音自動化產線 - LINE Messaging API 推播模組
透過環境變數讀取 LINE 金鑰與 GitHub Pages 公開網址，
發送支援「免下載直接觀看」與「一鍵轉發給好友」的 Flex Message 卡片。
"""

from datetime import datetime, timedelta, timezone
import os
from urllib.parse import quote
import requests

from config import WORK_DIR


def _build_flex_card(summary_text: str, page_url: str, preview_url: str, date_label: str) -> dict:
    """建置支援免下載觀看與一鍵轉發的 LINE Flex Message 卡片"""
    share_text = f"☀️ {summary_text}\n\n🎬 點我看今日早安影片（免下載）：\n{page_url}"
    share_uri = f"https://line.me/R/share?text={quote(share_text)}"

    return {
        "type": "flex",
        "altText": f"☀️ 早安財經天氣日報（{date_label}）",
        "contents": {
            "type": "bubble",
            "hero": {
                "type": "image",
                "url": preview_url,
                "size": "full",
                "aspectRatio": "3:4",
                "aspectMode": "cover",
                "action": {
                    "type": "uri",
                    "uri": page_url,
                },
            },
            "body": {
                "type": "box",
                "layout": "vertical",
                "spacing": "sm",
                "contents": [
                    {
                        "type": "text",
                        "text": f"☀️ 早安財經天氣日報・{date_label}",
                        "weight": "bold",
                        "size": "md",
                        "color": "#0F172A",
                        "wrap": True,
                    },
                    {
                        "type": "text",
                        "text": summary_text,
                        "size": "sm",
                        "color": "#475569",
                        "wrap": True,
                        "lineSpacing": "4px",
                    },
                ],
            },
            "footer": {
                "type": "box",
                "layout": "vertical",
                "spacing": "sm",
                "contents": [
                    {
                        "type": "button",
                        "style": "primary",
                        "color": "#0284C7",
                        "height": "sm",
                        "action": {
                            "type": "uri",
                            "label": "▶ 立即觀看早安影片",
                            "uri": page_url,
                        },
                    },
                    {
                        "type": "button",
                        "style": "primary",
                        "color": "#06C755",
                        "height": "sm",
                        "action": {
                            "type": "uri",
                            "label": "📤 一鍵轉發給好友",
                            "uri": share_uri,
                        },
                    },
                ],
            },
        },
    }


def push_morning_video_to_line() -> None:
    token = os.environ.get("LINE_CHANNEL_ACCESS_TOKEN", "").strip()
    user_id = os.environ.get("LINE_USER_ID", "").strip()
    page_url = os.environ.get("PAGE_HTTPS_URL", "").strip()
    preview_url = os.environ.get("PREVIEW_HTTPS_URL", "").strip()

    if not token or not user_id:
        raise RuntimeError("缺少環境變數 LINE_CHANNEL_ACCESS_TOKEN 或 LINE_USER_ID")
    if not page_url.startswith("https://") or not preview_url.startswith("https://"):
        raise RuntimeError("PAGE_HTTPS_URL 與 PREVIEW_HTTPS_URL 必須為公開的 https:// 網址")

    tw_now = datetime.now(timezone(timedelta(hours=8)))
    date_label = f"{tw_now.month}月{tw_now.day}日"
    cache_ver = tw_now.strftime("%Y%m%d%H%M")
    sep_page = "&" if "?" in page_url else "?"
    sep_prev = "&" if "?" in preview_url else "?"
    versioned_page_url = f"{page_url}{sep_page}v={cache_ver}"
    versioned_preview_url = f"{preview_url}{sep_prev}v={cache_ver}"

    script_file = WORK_DIR / "morning_script.txt"
    summary_text = (
        script_file.read_text(encoding="utf-8").strip()
        if script_file.exists()
        else "早安！今日天氣與美台股市快報已送達。"
    )

    flex_msg = _build_flex_card(summary_text, versioned_page_url, versioned_preview_url, date_label)

    headers = {
        "Content-Type": "application/json",
        "Authorization": f"Bearer {token}",
    }
    payload = {
        "to": user_id,
        "messages": [flex_msg],
    }

    resp = requests.post(
        "https://api.line.me/v2/bot/message/push",
        headers=headers,
        json=payload,
        timeout=20,
    )
    if resp.status_code != 200:
        raise RuntimeError(f"LINE 推播失敗 ({resp.status_code})：{resp.text}")

    print("LINE 早安影片 Flex 卡片推播成功！")


if __name__ == "__main__":
    push_morning_video_to_line()
