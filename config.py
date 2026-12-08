# -*- coding: utf-8 -*-
"""
早安財經天氣短影音自動化產線 - 全域設定檔
"""

from datetime import datetime
import json
import os
from pathlib import Path

# 專案路徑設定
BASE_DIR = Path(__file__).resolve().parent
WORK_DIR = BASE_DIR / "output_work"
ASSETS_DIR = BASE_DIR / "assets"
CUSTOM_BGM_DIR = ASSETS_DIR / "bgm"
DEFAULT_PROFILE_PATH = BASE_DIR / "user_profile.json"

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

# Phase 1 模組化內容開關（預留給 Phase 2 LIFF 個人化設定頁）
DEFAULT_MODULES = {
    "weather": True,      # 北中南竹天氣預報（含降雨機率、穿衣/帶傘建議）
    "aqi": True,          # 空氣品質（AQI）
    "us_market": True,    # 美國股市焦點
    "tw_market": True,    # 台灣股市焦點
    "fx": True,           # 熱門匯率（美元/台幣、日圓/台幣）
    "lunar_quote": True,  # 農曆日期、節氣與暖心早安金句
}

# 面板藝術風格設定（依天氣與日期自動輪換，亦可透過環境變數或設定檔指定）
PANEL_STYLES = {
    "ghibli": {
        "label": "吉卜力手繪風",
        "card_bg": (255, 251, 240, 224),
        "card_border": (245, 232, 205, 245),
        "subcard_bg": (255, 247, 226, 240),
        "text_dark": (54, 48, 42),
        "text_muted": (110, 102, 92),
        "accent": (72, 148, 98),       # 治癒森林綠
        "badge_bg": (232, 246, 236, 240),
        "divider": (235, 225, 206, 255),
    },
    "realistic": {
        "label": "晨光寫實攝影風",
        "card_bg": (255, 255, 255, 212),
        "card_border": (255, 255, 255, 242),
        "subcard_bg": (241, 245, 249, 238),
        "text_dark": (30, 41, 59),
        "text_muted": (82, 98, 117),
        "accent": (14, 116, 184),      # 清爽晴空藍
        "badge_bg": (224, 242, 254, 240),
        "divider": (226, 232, 240, 255),
    },
    "ink_wash": {
        "label": "東方水墨山水風",
        "card_bg": (250, 248, 242, 224),
        "card_border": (228, 222, 208, 240),
        "subcard_bg": (244, 240, 230, 240),
        "text_dark": (38, 42, 46),
        "text_muted": (102, 106, 110),
        "accent": (168, 62, 54),       # 朱紅印章點綴
        "badge_bg": (247, 234, 232, 240),
        "divider": (224, 218, 205, 255),
    },
    "watercolor_floral": {
        "label": "優雅水彩花鳥風",
        "card_bg": (255, 250, 246, 224),
        "card_border": (244, 214, 210, 245),
        "subcard_bg": (255, 244, 240, 240),
        "text_dark": (54, 40, 44),
        "text_muted": (118, 92, 98),
        "accent": (190, 78, 98),       # 溫潤櫻粉紅
        "badge_bg": (253, 236, 238, 242),
        "divider": (240, 218, 216, 255),
    },
    "taiwan_landmark": {
        "label": "台灣名勝手繪風",
        "card_bg": (255, 251, 244, 222),
        "card_border": (248, 224, 192, 242),
        "subcard_bg": (254, 246, 234, 240),
        "text_dark": (44, 42, 50),
        "text_muted": (106, 96, 102),
        "accent": (205, 108, 12),      # 晨曦琥珀金
        "badge_bg": (254, 243, 199, 242),
        "divider": (238, 220, 198, 255),
    },
    "festive_gold": {
        "label": "節慶限定喜氣風",
        "card_bg": (255, 248, 240, 226),
        "card_border": (217, 168, 78, 245),
        "subcard_bg": (253, 236, 224, 240),
        "text_dark": (72, 26, 26),
        "text_muted": (126, 72, 68),
        "accent": (185, 28, 28),       # 典雅朱砂紅
        "badge_bg": (254, 226, 226, 242),
        "divider": (235, 200, 175, 255),
    },
    "dark_fintech": {
        "label": "極簡深色財經風",
        "card_bg": (15, 23, 42, 222),
        "card_border": (56, 189, 248, 145),
        "subcard_bg": (30, 42, 66, 232),
        "text_dark": (241, 245, 249),
        "text_muted": (156, 172, 194),
        "accent": (56, 189, 248),      # 科技天青藍
        "badge_bg": (14, 116, 144, 130),
        "divider": (51, 65, 85, 255),
        "up_color": (248, 113, 113),
        "down_color": (74, 222, 128),
    },
}

# 每日暖心早安金句庫
MORNING_QUOTES = [
    ("把心放晴，世界就會溫柔回應你", "願您今天腳步從容，事事順心愉快"),
    ("清晨的第一道光，是給努力生活的你", "祝您今日工作順遂，投資與健康皆滿載"),
    ("慢慢走也沒關係，方向對了就會到達", "願今天的好心情，伴隨您一整天"),
    ("每一次早起，都是重新出發的禮物", "祝福您與家人平安順心，好運相隨"),
    ("留一點餘裕給自己，生活會更有溫度", "記得深呼吸，祝您有個美好充實的一天"),
    ("保持微笑與好奇，好運總在不遠處", "願您今日收穫滿滿，荷包與心情都豐盛"),
    ("風起時添衣，雨落時撐傘，心安即是晴天", "祝福您今天平平安安，順風順水"),
]

# 24 節氣養生小提醒
SOLAR_TERM_TIPS = {
    "立冬": "早晚偏涼，注意頸肩保暖與溫補",
    "小雪": "氣候漸寒乾燥，多喝溫水潤燥",
    "大雪": "寒氣漸盛，早出晚歸記得穿暖護足",
    "冬至": "陽氣初生，適度伸展與早睡養精氣",
    "小寒": "歲末最冷時節，留意心血管與溫差",
    "大寒": "防寒保暖為主，多吃溫熱好消化食物",
}

# 語音設定：單數日男聲、雙數日女聲
VOICE_MALE = "zh-TW-YunJheNeural"
VOICE_FEMALE = "zh-TW-HsiaoChenNeural"


def load_module_config(profile_path: Path | None = None) -> dict[str, bool]:
    """載入模組啟用設定（支援 user_profile.json 與 MORNING_MODULES 環境變數）"""
    modules = dict(DEFAULT_MODULES)
    target = profile_path or DEFAULT_PROFILE_PATH
    if target.exists():
        try:
            data = json.loads(target.read_text(encoding="utf-8"))
            if isinstance(data.get("modules"), dict):
                for k, v in data["modules"].items():
                    if k in modules:
                        modules[k] = bool(v)
        except Exception:
            pass

    env_raw = os.environ.get("MORNING_MODULES", "").strip()
    if env_raw:
        try:
            # 支援 JSON 或逗號分隔清單（例如 "weather,aqi,fx"）
            if env_raw.startswith("{"):
                parsed = json.loads(env_raw)
                for k, v in parsed.items():
                    if k in modules:
                        modules[k] = bool(v)
            else:
                enabled = {item.strip() for item in env_raw.split(",") if item.strip()}
                for k in modules:
                    modules[k] = k in enabled
        except Exception:
            pass
    return modules


def select_panel_style(
    weather_type: str,
    dt: datetime | None = None,
    style_override: str | None = None,
) -> tuple[str, dict]:
    """依天氣狀況與日期自動選擇每日面板風格，回傳 (style_key, style_dict)"""
    override = (style_override or os.environ.get("MORNING_STYLE", "")).strip().lower()
    if override in PANEL_STYLES:
        return override, PANEL_STYLES[override]

    now = dt or datetime.now()
    day_seed = now.timetuple().tm_yday
    # 依天氣自然搭配：晴天偏吉卜力/寫實、雨天偏水墨/吉卜力、多雲三風格輪替
    weather_rotations = {
        "sunny": ["ghibli", "realistic", "ink_wash"],
        "cloudy": ["ghibli", "realistic", "ink_wash"],
        "rainy": ["ink_wash", "ghibli", "realistic"],
    }
    pool = weather_rotations.get(weather_type, ["ghibli", "realistic", "ink_wash"])
    chosen_key = pool[day_seed % len(pool)]
    return chosen_key, PANEL_STYLES[chosen_key]


def get_morning_quote(dt: datetime | None = None) -> tuple[str, str]:
    """依日期取得當日早安金句"""
    now = dt or datetime.now()
    idx = now.timetuple().tm_yday % len(MORNING_QUOTES)
    return MORNING_QUOTES[idx]


def get_voice_by_date(
    dt: datetime | None = None,
    voice_override: str | None = None,
) -> tuple[str, str]:
    """依語音偏好或日期單雙數決定語音模型，回傳 (voice_id, 性別標籤)"""
    pref = (voice_override or os.environ.get("MORNING_VOICE", "")).strip().lower()
    if not pref and DEFAULT_PROFILE_PATH.exists():
        try:
            data = json.loads(DEFAULT_PROFILE_PATH.read_text(encoding="utf-8"))
            pref = str(data.get("voice", "")).strip().lower()
        except Exception:
            pref = ""

    if pref == "male":
        return VOICE_MALE, "自選・男聲"
    if pref == "female":
        return VOICE_FEMALE, "自選・女聲"

    now = dt or datetime.now()
    if now.day % 2 == 1:
        return VOICE_MALE, "單數日・男聲"
    return VOICE_FEMALE, "雙數日・女聲"


def build_final_filename(
    prefix: str = "早安財經天氣",
    dt: datetime | None = None,
    ext: str = "mp4",
) -> str:
    """依全域命名規範產生檔名：名稱-[民國年3碼][月2碼][日2碼][時2碼][分2碼]-anti.<ext>"""
    now = dt or datetime.now()
    roc_year = now.year - 1911
    timestamp = f"{roc_year:03d}{now.month:02d}{now.day:02d}{now.hour:02d}{now.minute:02d}"
    clean_ext = ext.lstrip(".")
    return f"{prefix}-{timestamp}-anti.{clean_ext}"
