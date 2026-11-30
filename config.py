# -*- coding: utf-8 -*-
"""
早安財經天氣短影音自動化產線 - 全域設定檔
"""

from datetime import datetime
from pathlib import Path

# 專案路徑設定
BASE_DIR = Path(__file__).resolve().parent
WORK_DIR = BASE_DIR / "output_work"
ASSETS_DIR = BASE_DIR / "assets"
CUSTOM_BGM_DIR = ASSETS_DIR / "bgm"

# 正式輸出目錄（依全域規範存於雲端硬碟 Gemini_Spark_產出檔案\19_早安圖）
FINAL_OUTPUT_DIR = Path(r"E:\我的雲端硬碟\Gemini_Spark_產出檔案\19_早安圖")

# 影片規格（9:16 直式短影音）
VIDEO_WIDTH = 1080
VIDEO_HEIGHT = 1920
VIDEO_FPS = 30

# 天氣預報城市（北中南重點城市 + 新竹）
CITIES = [
    {"name": "台北", "lat": 25.0330, "lon": 121.5654},
    {"name": "新竹", "lat": 24.8138, "lon": 120.9675},
    {"name": "台中", "lat": 24.1477, "lon": 120.6736},
    {"name": "高雄", "lat": 22.6273, "lon": 120.3014},
]

# 股市指標設定
US_STOCKS = [
    {"symbol": "^DJI", "name": "道瓊指數"},
    {"symbol": "^IXIC", "name": "那斯達克"},
    {"symbol": "^SOX", "name": "費城半導體"},
    {"symbol": "TSM", "name": "台積電ADR"},
]

TW_STOCKS = [
    {"symbol": "^TWII", "name": "加權指數"},
    {"symbol": "2330.TW", "name": "台積電"},
]

# 語音設定：單數日男聲、雙數日女聲
VOICE_MALE = "zh-TW-YunJheNeural"
VOICE_FEMALE = "zh-TW-HsiaoChenNeural"


def get_voice_by_date(dt: datetime | None = None) -> tuple[str, str]:
    """依日期單雙數決定語音模型，回傳 (voice_id, 性別標籤)"""
    now = dt or datetime.now()
    if now.day % 2 == 1:
        return VOICE_MALE, "單數日・男聲"
    return VOICE_FEMALE, "雙數日・女聲"


def build_final_filename(prefix: str = "早安財經天氣", dt: datetime | None = None) -> str:
    """依全域命名規範產生檔名：名稱-[民國年3碼][月2碼][日2碼][時2碼][分2碼]-anti.mp4"""
    now = dt or datetime.now()
    roc_year = now.year - 1911
    timestamp = f"{roc_year:03d}{now.month:02d}{now.day:02d}{now.hour:02d}{now.minute:02d}"
    return f"{prefix}-{timestamp}-anti.mp4"
