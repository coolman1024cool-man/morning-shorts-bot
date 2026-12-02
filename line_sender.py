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


def _build_flex_card(page_url: str, preview_url: str, date_label: str) -> dict:
    """建置極簡純視覺 Flex Message 卡片（無長文字，點擊圖片播影片，底部提供一鍵轉發）"""
    share_text = f"☀️ 早安財經天氣日報（{date_label}）\n{page_url}"
    share_url = f"https://line.me/R/share?text={quote(share_text, safe='')}"

    return {
        "type": "flex",
        "altText": f"☀️ 早安財經天氣日報（{date_label}）",
        "contents": {
            "type": "bubble",
            "size": "mega",
            "hero": {
                "type": "image",
                "url": preview_url,
                "size": "full",
                "aspectRatio": "9:16",
                "aspectMode": "cover",
                "action": {
                    "type": "uri",
                    "label": "播放早安影片",
                    "uri": page_url,
                },
            },
            "footer": {
                "type": "box",
                "layout": "horizontal",
                "spacing": "sm",
                "paddingAll": "10px",
                "contents": [
                    {
                        "type": "button",
                        "style": "primary",
                        "color": "#0284C7",
                        "height": "sm",
                        "flex": 1,
                        "action": {
                            "type": "uri",
                            "label": "▶ 播放影片",
                            "uri": page_url,
                        },
                    },
                    {
                        "type": "button",
                        "style": "primary",
                        "color": "#06C755",
                        "height": "sm",
                        "flex": 1,
                        "action": {
                            "type": "uri",
                            "label": "📤 轉發親友",
                            "uri": share_url,
                        },
                    },
                ],
            },
        },
    }


def push_flex_to_users(
    token: str,
    user_ids: list[str],
    page_url: str,
    preview_url: str,
) -> None:
    """將 Flex 卡片推播給單一或多位 LINE 使用者（多人時自動使用 multicast）"""
    if not token or not user_ids:
        raise RuntimeError("缺少 LINE token 或推播對象清單")
    if not page_url.startswith("https://") or not preview_url.startswith("https://"):
        raise RuntimeError("PAGE_HTTPS_URL 與 PREVIEW_HTTPS_URL 必須為公開的 https:// 網址")

    tw_now = datetime.now(timezone(timedelta(hours=8)))
    date_label = f"{tw_now.month}月{tw_now.day}日"
    cache_ver = tw_now.strftime("%Y%m%d%H%M")
    sep_page = "&" if "?" in page_url else "?"
    sep_prev = "&" if "?" in preview_url else "?"
    versioned_page_url = f"{page_url}{sep_page}v={cache_ver}"
    versioned_preview_url = f"{preview_url}{sep_prev}v={cache_ver}"

    flex_card = _build_flex_card(
        page_url=versioned_page_url,
        preview_url=versioned_preview_url,
        date_label=date_label,
    )
    headers = {
        "Content-Type": "application/json",
        "Authorization": f"Bearer {token}",
    }

    if len(user_ids) == 1:
        resp = requests.post(
            "https://api.line.me/v2/bot/message/push",
            headers=headers,
            json={"to": user_ids[0], "messages": [flex_card]},
            timeout=20,
        )
        if resp.status_code != 200:
            raise RuntimeError(f"LINE 推播失敗 ({resp.status_code})：{resp.text}")
        print(f"LINE 早安影片 Flex 卡片推播成功（對象：{user_ids[0][:6]}...）！")
        return

    # LINE multicast 單次上限 500 人
    for idx in range(0, len(user_ids), 500):
        batch = user_ids[idx : idx + 500]
        resp = requests.post(
            "https://api.line.me/v2/bot/message/multicast",
            headers=headers,
            json={"to": batch, "messages": [flex_card]},
            timeout=20,
        )
        if resp.status_code != 200:
            raise RuntimeError(f"LINE 群發失敗 ({resp.status_code})：{resp.text}")
    print(f"LINE 早安影片 Flex 卡片群發成功（共 {len(user_ids)} 位訂閱者）！")


def push_morning_video_to_line() -> None:
    token = os.environ.get("LINE_CHANNEL_ACCESS_TOKEN", "").strip()
    user_id = os.environ.get("LINE_USER_ID", "").strip()
    page_url = os.environ.get("PAGE_HTTPS_URL", "").strip()
    preview_url = os.environ.get("PREVIEW_HTTPS_URL", "").strip()

    if not token or not user_id:
        raise RuntimeError("缺少環境變數 LINE_CHANNEL_ACCESS_TOKEN 或 LINE_USER_ID")
    push_flex_to_users(token, [user_id], page_url, preview_url)


if __name__ == "__main__":
    push_morning_video_to_line()
