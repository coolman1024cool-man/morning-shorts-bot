# -*- coding: utf-8 -*-
"""
早安財經天氣短影音自動化產線 - LINE Messaging API 推播模組
透過環境變數讀取 LINE 金鑰與影片公開 HTTPS 網址，將每日早安影片推播至個人 LINE。
"""

import os
from pathlib import Path
import requests

from config import WORK_DIR


def push_morning_video_to_line() -> None:
    token = os.environ.get("LINE_CHANNEL_ACCESS_TOKEN", "").strip()
    user_id = os.environ.get("LINE_USER_ID", "").strip()
    video_url = os.environ.get("VIDEO_HTTPS_URL", "").strip()
    preview_url = os.environ.get("PREVIEW_HTTPS_URL", "").strip()

    if not token or not user_id:
        raise RuntimeError("缺少環境變數 LINE_CHANNEL_ACCESS_TOKEN 或 LINE_USER_ID")
    if not video_url.startswith("https://") or not preview_url.startswith("https://"):
        raise RuntimeError("VIDEO_HTTPS_URL 與 PREVIEW_HTTPS_URL 必須為公開的 https:// 網址")

    script_file = WORK_DIR / "morning_script.txt"
    summary_text = (
        script_file.read_text(encoding="utf-8").strip()
        if script_file.exists()
        else "早安！今日天氣與美台股市快報已送達。"
    )

    text_message = (
        f"☀️ {summary_text}\n\n"
        f"🎬 今日早安影片線上看（可直接長按轉傳）：\n{video_url}"
    )

    headers = {
        "Content-Type": "application/json",
        "Authorization": f"Bearer {token}",
    }
    payload = {
        "to": user_id,
        "messages": [
            {
                "type": "text",
                "text": text_message,
            },
            {
                "type": "video",
                "originalContentUrl": video_url,
                "previewImageUrl": preview_url,
            },
        ],
    }

    resp = requests.post(
        "https://api.line.me/v2/bot/message/push",
        headers=headers,
        json=payload,
        timeout=20,
    )
    if resp.status_code != 200:
        raise RuntimeError(f"LINE 推播失敗 ({resp.status_code})：{resp.text}")

    print("LINE 早安影片推播成功！")


if __name__ == "__main__":
    push_morning_video_to_line()
