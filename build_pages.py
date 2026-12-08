# -*- coding: utf-8 -*-
"""
早安財經天氣短影音自動化產線 - GitHub Pages 線上播放頁產生器
將當日產出的影片、封面圖與摘要文字打包至 pages_dist/，
讓使用者在 LINE 內免下載即可直接線上觀看與一鍵分享。
"""

from datetime import datetime, timedelta, timezone
import html
import os
from pathlib import Path
import shutil

from config import BASE_DIR, WORK_DIR


def build_github_pages_bundle(
    output_dir: Path | None = None,
    include_liff: bool = True,
    clean: bool = True,
) -> Path:
    """建立 GitHub Pages 靜態播放頁檔案組合，回傳輸出目錄路徑"""
    dist_dir = output_dir or (BASE_DIR / "pages_dist")
    if clean and dist_dir.exists():
        shutil.rmtree(dist_dir)
    dist_dir.mkdir(parents=True, exist_ok=True)

    video_src = WORK_DIR / "morning.mp4"
    cover_src = WORK_DIR / "cover.jpg"
    card_src = WORK_DIR / "morning_card.png"
    script_src = WORK_DIR / "morning_script.txt"

    if not video_src.exists() or not cover_src.exists():
        raise FileNotFoundError("找不到 output_work/morning.mp4 或 output_work/cover.jpg")

    shutil.copy2(video_src, dist_dir / "morning.mp4")
    shutil.copy2(cover_src, dist_dir / "cover.jpg")
    has_card = card_src.exists()
    if has_card:
        shutil.copy2(card_src, dist_dir / "morning_card.png")

    summary_text = (
        script_src.read_text(encoding="utf-8").strip()
        if script_src.exists()
        else "早安！今日天氣與美台股市快報已送達。"
    )

    tw_now = datetime.now(timezone(timedelta(hours=8)))
    date_label = f"{tw_now.year}年{tw_now.month}月{tw_now.day}日"
    cache_ver = tw_now.strftime("%Y%m%d%H%M")
    page_url = os.environ.get("PAGE_HTTPS_URL", "").strip()

    escaped_summary = html.escape(summary_text)
    escaped_date = html.escape(date_label)
    og_image_tag = (
        f'<meta property="og:image" content="{html.escape(page_url)}cover.jpg?v={cache_ver}">'
        if page_url
        else '<meta property="og:image" content="cover.jpg">'
    )

    html_content = f"""<!DOCTYPE html>
<html lang="zh-Hant">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0, maximum-scale=1.0">
  <title>☀️ 早安財經天氣日報（{escaped_date}）</title>
  <meta property="og:title" content="☀️ 早安財經天氣日報（{escaped_date}）">
  <meta property="og:description" content="{escaped_summary}">
  {og_image_tag}
  <style>
    :root {{
      color-scheme: dark;
    }}
    * {{
      box-sizing: border-box;
    }}
    body {{
      margin: 0;
      min-height: 100vh;
      font-family: -apple-system, BlinkMacSystemFont, "Noto Sans TC", "Microsoft JhengHei", sans-serif;
      background: linear-gradient(160deg, #0f172a 0%, #1e293b 55%, #0f172a 100%);
      color: #f8fafc;
      display: flex;
      justify-content: center;
      padding: 16px;
    }}
    .card {{
      width: 100%;
      max-width: 440px;
      background: rgba(30, 41, 59, 0.86);
      border: 1px solid rgba(148, 163, 184, 0.22);
      border-radius: 20px;
      padding: 16px;
      box-shadow: 0 20px 45px rgba(0, 0, 0, 0.45);
      display: flex;
      flex-direction: column;
      gap: 14px;
      height: fit-content;
    }}
    .header {{
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 8px;
    }}
    .title {{
      font-size: 1.1rem;
      font-weight: 700;
      margin: 0;
      color: #fde68a;
    }}
    .badge {{
      font-size: 0.78rem;
      padding: 4px 10px;
      border-radius: 999px;
      background: rgba(56, 189, 248, 0.16);
      color: #7dd3fc;
      white-space: nowrap;
    }}
    .video-wrap {{
      width: 100%;
      aspect-ratio: 9 / 16;
      border-radius: 14px;
      overflow: hidden;
      background: #020617;
    }}
    video {{
      width: 100%;
      height: 100%;
      display: block;
      object-fit: cover;
    }}
    .summary {{
      margin: 0;
      font-size: 0.94rem;
      line-height: 1.6;
      color: #e2e8f0;
      background: rgba(15, 23, 42, 0.55);
      border-radius: 12px;
      padding: 12px 14px;
    }}
    .share-btn {{
      display: block;
      width: 100%;
      text-align: center;
      text-decoration: none;
      background: #06c755;
      color: #ffffff;
      font-weight: 700;
      font-size: 1rem;
      padding: 12px 16px;
      border-radius: 12px;
      transition: opacity 0.2s ease;
    }}
    .share-btn:active {{
      opacity: 0.85;
    }}
    .morning-card-section {{
      margin-top: 4px;
      padding-top: 14px;
      border-top: 1px solid rgba(148, 163, 184, 0.22);
      display: flex;
      flex-direction: column;
      gap: 10px;
    }}
    .section-label {{
      font-size: 0.92rem;
      font-weight: 700;
      color: #cbd5e1;
      margin: 0;
    }}
    .morning-card-img {{
      width: 100%;
      border-radius: 14px;
      display: block;
      border: 1px solid rgba(148, 163, 184, 0.25);
    }}
    .download-btn {{
      display: block;
      width: 100%;
      text-align: center;
      text-decoration: none;
      background: #0284c7;
      color: #ffffff;
      font-weight: 700;
      font-size: 0.96rem;
      padding: 11px 16px;
      border-radius: 12px;
      transition: opacity 0.2s ease;
    }}
    .download-btn:active {{
      opacity: 0.85;
    }}
  </style>
</head>
<body>
  <main class="card">
    <div class="header">
      <h1 class="title">☀️ 早安財經天氣日報</h1>
      <span class="badge">{escaped_date}</span>
    </div>
    <div class="video-wrap">
      <video controls playsinline preload="metadata" poster="cover.jpg?v={cache_ver}">
        <source src="morning.mp4?v={cache_ver}" type="video/mp4">
        您的瀏覽器不支援影片播放。
      </video>
    </div>
    <a class="share-btn" id="lineShareBtn" href="#">📤 轉發給 LINE 好友</a>
    {"" if not has_card else f'''<section class="morning-card-section">
      <p class="section-label">🖼️ 今日早安靜態圖（可長按圖片或點擊下載轉發）</p>
      <img class="morning-card-img" src="morning_card.png?v={cache_ver}" alt="今日早安財經天氣圖卡" loading="lazy">
      <a class="download-btn" href="morning_card.png?v={cache_ver}" download="早安財經天氣日報-{cache_ver}.png">⬇️ 儲存今日早安圖</a>
    </section>'''}
  </main>
  <script>
    (function () {{
      var pageUrl = window.location.href.split("#")[0];
      var shareText = "☀️ 早安財經天氣日報（{escaped_date}）\\n" + pageUrl;
      var btn = document.getElementById("lineShareBtn");
      btn.href = "https://line.me/R/share?text=" + encodeURIComponent(shareText);
    }})();
  </script>
</body>
</html>
"""
    (dist_dir / "index.html").write_text(html_content, encoding="utf-8")
    # 一併打包手機版 LINE LIFF 訂閱設定頁
    if include_liff:
        liff_src = BASE_DIR / "liff"
        if liff_src.exists():
            shutil.copytree(liff_src, dist_dir / "liff", dirs_exist_ok=True)
    # 停用 Jekyll 以確保靜態檔案直接提供服務
    (dist_dir / ".nojekyll").write_text("", encoding="utf-8")
    print(f"GitHub Pages 播放頁建置完成：{dist_dir}")
    return dist_dir


if __name__ == "__main__":
    build_github_pages_bundle()
