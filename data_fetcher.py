# -*- coding: utf-8 -*-
"""
早安財經天氣短影音自動化產線 - 資料抓取模組
負責抓取：
1. 台北、新竹、台中、高雄今日天氣預報（Open-Meteo）
2. 美國股市前一日收盤數據（yfinance）
3. 台灣股市最新收盤數據（yfinance）
4. 自動組裝 20~30 秒親民風格早安播報腳本
"""

from dataclasses import dataclass
from datetime import datetime
import requests
import yfinance as yf

from config import CITIES, US_STOCKS, TW_STOCKS


@dataclass
class CityWeather:
    name: str
    condition_type: str  # "sunny" | "cloudy" | "rainy"
    condition_text: str
    temp_min: int
    temp_max: int
    rain_prob: int


@dataclass
class StockQuote:
    name: str
    price: float
    change_pct: float
    available: bool = True


def _map_wmo_code(code: int, rain_prob: int) -> tuple[str, str]:
    """將 WMO 天氣代碼轉換為視覺類型與親民中文描述"""
    if code >= 51 or rain_prob >= 55:
        if code >= 95:
            return "rainy", "雷陣雨"
        if code >= 80:
            return "rainy", "短暫陣雨"
        return "rainy", "有雨"
    if code in (0, 1) and rain_prob < 35:
        return "sunny", "晴朗"
    if code in (2,):
        return "cloudy", "多雲時晴"
    return "cloudy", "多雲陰天"


def fetch_weather() -> list[CityWeather]:
    """抓取各城市今日天氣預報"""
    results: list[CityWeather] = []
    for city in CITIES:
        try:
            resp = requests.get(
                "https://api.open-meteo.com/v1/forecast",
                params={
                    "latitude": city["lat"],
                    "longitude": city["lon"],
                    "daily": "weather_code,temperature_2m_max,temperature_2m_min,precipitation_probability_max",
                    "timezone": "Asia/Taipei",
                    "forecast_days": 1,
                },
                timeout=10,
            )
            resp.raise_for_status()
            daily = resp.json()["daily"]
            wmo = int(daily["weather_code"][0])
            tmax = round(float(daily["temperature_2m_max"][0]))
            tmin = round(float(daily["temperature_2m_min"][0]))
            rain_prob = int(daily["precipitation_probability_max"][0] or 0)
            ctype, ctext = _map_wmo_code(wmo, rain_prob)
            results.append(
                CityWeather(
                    name=city["name"],
                    condition_type=ctype,
                    condition_text=ctext,
                    temp_min=tmin,
                    temp_max=tmax,
                    rain_prob=rain_prob,
                )
            )
        except Exception:
            results.append(
                CityWeather(
                    name=city["name"],
                    condition_type="cloudy",
                    condition_text="多雲",
                    temp_min=20,
                    temp_max=26,
                    rain_prob=20,
                )
            )
    return results


def _fetch_stock_list(items: list[dict]) -> list[StockQuote]:
    """透過 yfinance 抓取近期收盤點數與漲跌幅"""
    quotes: list[StockQuote] = []
    for item in items:
        try:
            hist = yf.Ticker(item["symbol"]).history(period="5d")
            closes = hist["Close"].dropna()
            if len(closes) >= 2:
                prev_close = float(closes.iloc[-2])
                last_close = float(closes.iloc[-1])
                pct = ((last_close - prev_close) / prev_close) * 100.0
                quotes.append(StockQuote(name=item["name"], price=last_close, change_pct=pct))
            elif len(closes) == 1:
                quotes.append(StockQuote(name=item["name"], price=float(closes.iloc[-1]), change_pct=0.0))
            else:
                quotes.append(StockQuote(name=item["name"], price=0.0, change_pct=0.0, available=False))
        except Exception:
            quotes.append(StockQuote(name=item["name"], price=0.0, change_pct=0.0, available=False))
    return quotes


def fetch_markets() -> tuple[list[StockQuote], list[StockQuote]]:
    """分別抓取美股與台股指標"""
    return _fetch_stock_list(US_STOCKS), _fetch_stock_list(TW_STOCKS)


def _format_pct_speech(pct: float) -> str:
    if pct > 0.05:
        return f"上漲百分之{abs(pct):.1f}"
    if pct < -0.05:
        return f"小跌百分之{abs(pct):.1f}"
    return "平盤作收"


def determine_dominant_weather(weathers: list[CityWeather]) -> str:
    """決定主背景的天氣視覺類型（優先呈現下雨或晴天，其次多雲）"""
    counts = {"rainy": 0, "sunny": 0, "cloudy": 0}
    for w in weathers:
        counts[w.condition_type] = counts.get(w.condition_type, 0) + 1
    if counts["rainy"] >= 2:
        return "rainy"
    if counts["sunny"] >= 2:
        return "sunny"
    # 若各有差異，取台北與新竹的主要天氣
    return weathers[0].condition_type if weathers else "sunny"


def build_morning_script(
    weathers: list[CityWeather],
    us_stocks: list[StockQuote],
    tw_stocks: list[StockQuote],
    dt: datetime | None = None,
) -> dict:
    """
    產生分段播報腳本，總長度控制在 20~30 秒（約 95~115 字）
    回傳 dict 包含各段台詞與完整台詞
    """
    now = dt or datetime.now()
    weekdays = ["一", "二", "三", "四", "五", "六", "日"]
    wd = weekdays[now.weekday()]

    # 天氣摘要（親民口語）
    rainy_cities = [w.name for w in weathers if w.condition_type == "rainy"]
    min_t = min(w.temp_min for w in weathers)
    max_t = max(w.temp_max for w in weathers)
    if rainy_cities:
        weather_tip = f"{'、'.join(rainy_cities)}有雨，出門記得帶把傘。"
    else:
        weather_tip = "各地大多舒適好天氣，早晚微涼記得添件薄外套。"

    seg1_weather = (
        f"早安，今天是{now.month}月{now.day}日星期{wd}。"
        f"北中南與新竹氣溫約{min_t}到{max_t}度，{weather_tip}"
    )

    # 美股摘要（挑道瓊與那斯達克）
    dji = next((q for q in us_stocks if "道瓊" in q.name and q.available), None)
    ixic = next((q for q in us_stocks if "那斯達克" in q.name and q.available), None)
    if dji and ixic:
        seg2_us = f"美股最新收盤，道瓊{_format_pct_speech(dji.change_pct)}，那斯達克{_format_pct_speech(ixic.change_pct)}。"
    else:
        seg2_us = "美股最新收盤表現平穩，持續留意科技股動向。"

    # 台股摘要 + 暖心結尾
    twii = next((q for q in tw_stocks if "加權" in q.name and q.available), None)
    tsmc = next((q for q in tw_stocks if "台積電" in q.name and q.available), None)
    if twii and tsmc:
        seg3_tw = (
            f"台股加權指數前一日收在{round(twii.price):,}點，"
            f"台積電收在{round(tsmc.price):,}元。祝您今天順心愉快！"
        )
    else:
        seg3_tw = "台股今日開盤前，祝您投資順利、今天有個美好的一天！"

    full_text = f"{seg1_weather} {seg2_us} {seg3_tw}"
    return {
        "segments": [
            {"id": "weather", "text": seg1_weather},
            {"id": "us_market", "text": seg2_us},
            {"id": "tw_market", "text": seg3_tw},
        ],
        "full_text": full_text,
    }
