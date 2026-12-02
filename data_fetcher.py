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
from lunar_python import Solar
import requests
import yfinance as yf

from config import (
    CITIES,
    US_STOCKS,
    TW_STOCKS,
    DEFAULT_MODULES,
    SOLAR_TERM_TIPS,
    get_morning_quote,
)


@dataclass
class CityWeather:
    name: str
    condition_type: str  # "sunny" | "cloudy" | "rainy"
    condition_text: str
    temp_min: int
    temp_max: int
    rain_prob: int
    aqi: int = 50
    aqi_label: str = "良好"


@dataclass
class StockQuote:
    name: str
    price: float
    change_pct: float
    available: bool = True


@dataclass
class FxQuote:
    name: str
    rate: float
    change_pct: float
    decimals: int = 2
    available: bool = True


@dataclass
class LunarInfo:
    ganzhi_year: str
    lunar_date: str       # 例如 "十月廿四"
    current_jieqi: str    # 若當日為節氣則有值，否則空字串
    next_jieqi: str       # 下一節氣名稱
    days_to_next: int     # 距離下一節氣天數
    health_tip: str       # 節氣養生提醒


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


def _classify_aqi(aqi: int) -> str:
    """依 AQI 數值轉換為台灣常用空氣品質等級"""
    if aqi <= 50:
        return "良好"
    if aqi <= 100:
        return "普通"
    if aqi <= 150:
        return "對敏感族群不健康"
    return "不佳"


def _fetch_city_aqi(lat: float, lon: float) -> tuple[int, str]:
    """抓取指定經緯度的即時美國 AQI"""
    try:
        resp = requests.get(
            "https://air-quality-api.open-meteo.com/v1/air-quality",
            params={
                "latitude": lat,
                "longitude": lon,
                "current": "us_aqi",
                "timezone": "Asia/Taipei",
            },
            timeout=8,
        )
        resp.raise_for_status()
        raw_aqi = resp.json().get("current", {}).get("us_aqi")
        aqi_val = int(round(float(raw_aqi))) if raw_aqi is not None else 50
        return aqi_val, _classify_aqi(aqi_val)
    except Exception:
        return 50, "良好"


def fetch_weather() -> list[CityWeather]:
    """抓取各城市今日天氣預報與空氣品質 (AQI)"""
    results: list[CityWeather] = []
    for city in CITIES:
        aqi_val, aqi_label = _fetch_city_aqi(city["lat"], city["lon"])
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
                    aqi=aqi_val,
                    aqi_label=aqi_label,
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
                    aqi=aqi_val,
                    aqi_label=aqi_label,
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


def fetch_fx() -> list[FxQuote]:
    """抓取熱門匯率（美元/台幣、日圓/台幣）"""
    quotes: list[FxQuote] = []
    try:
        twd_closes = yf.Ticker("TWD=X").history(period="5d")["Close"].dropna()
        if len(twd_closes) >= 2:
            prev_usd, last_usd = float(twd_closes.iloc[-2]), float(twd_closes.iloc[-1])
            usd_pct = ((last_usd - prev_usd) / prev_usd) * 100.0
            quotes.append(FxQuote(name="美元 / 台幣", rate=last_usd, change_pct=usd_pct, decimals=2))
        elif len(twd_closes) == 1:
            last_usd = float(twd_closes.iloc[-1])
            quotes.append(FxQuote(name="美元 / 台幣", rate=last_usd, change_pct=0.0, decimals=2))
        else:
            quotes.append(FxQuote(name="美元 / 台幣", rate=0.0, change_pct=0.0, decimals=2, available=False))
            last_usd = None
    except Exception:
        quotes.append(FxQuote(name="美元 / 台幣", rate=0.0, change_pct=0.0, decimals=2, available=False))
        last_usd = None
        twd_closes = None

    try:
        jpy_closes = yf.Ticker("JPY=X").history(period="5d")["Close"].dropna()
        if last_usd and twd_closes is not None and len(twd_closes) >= 2 and len(jpy_closes) >= 2:
            prev_jpy_twd = float(twd_closes.iloc[-2]) / float(jpy_closes.iloc[-2])
            last_jpy_twd = float(twd_closes.iloc[-1]) / float(jpy_closes.iloc[-1])
            jpy_pct = ((last_jpy_twd - prev_jpy_twd) / prev_jpy_twd) * 100.0
            quotes.append(FxQuote(name="日圓 / 台幣", rate=last_jpy_twd, change_pct=jpy_pct, decimals=4))
        elif last_usd and len(jpy_closes) >= 1:
            last_jpy_twd = last_usd / float(jpy_closes.iloc[-1])
            quotes.append(FxQuote(name="日圓 / 台幣", rate=last_jpy_twd, change_pct=0.0, decimals=4))
        else:
            quotes.append(FxQuote(name="日圓 / 台幣", rate=0.0, change_pct=0.0, decimals=4, available=False))
    except Exception:
        quotes.append(FxQuote(name="日圓 / 台幣", rate=0.0, change_pct=0.0, decimals=4, available=False))

    return quotes


def get_lunar_info(dt: datetime | None = None) -> LunarInfo:
    """計算當日農曆日期、節氣與對應養生提醒"""
    now = dt or datetime.now()
    solar = Solar.fromYmd(now.year, now.month, now.day)
    lunar = solar.getLunar()
    ganzhi_year = f"{lunar.getYearInGanZhi()}年"
    lunar_date = f"{lunar.getMonthInChinese()}月{lunar.getDayInChinese()}"
    current_jieqi = lunar.getJieQi() or ""
    next_jq = lunar.getNextJieQi()
    next_name = next_jq.getName() if next_jq else ""
    days_to_next = 0
    if next_jq:
        ns = next_jq.getSolar()
        next_dt = datetime(ns.getYear(), ns.getMonth(), ns.getDay())
        today_dt = datetime(now.year, now.month, now.day)
        days_to_next = max(0, (next_dt - today_dt).days)

    tip_key = current_jieqi or next_name
    health_tip = SOLAR_TERM_TIPS.get(tip_key, "早晚溫差較大，記得適時添衣與多喝溫水")
    return LunarInfo(
        ganzhi_year=ganzhi_year,
        lunar_date=lunar_date,
        current_jieqi=current_jieqi,
        next_jieqi=next_name,
        days_to_next=days_to_next,
        health_tip=health_tip,
    )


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
    fx_quotes: list[FxQuote] | None = None,
    lunar_info: LunarInfo | None = None,
    modules: dict[str, bool] | None = None,
    dt: datetime | None = None,
) -> dict:
    """
    依啟用模組產生分段播報腳本，控制在 35~50 秒（約 150~200 字）
    回傳 dict 包含各段台詞與完整台詞
    """
    now = dt or datetime.now()
    mods = modules or dict(DEFAULT_MODULES)
    weekdays = ["一", "二", "三", "四", "五", "六", "日"]
    wd = weekdays[now.weekday()]
    segments: list[dict] = []

    # 1. 天氣 + AQI 段落
    if mods.get("weather", True):
        rainy_cities = [w.name for w in weathers if w.condition_type == "rainy"]
        min_t = min(w.temp_min for w in weathers)
        max_t = max(w.temp_max for w in weathers)
        if rainy_cities:
            weather_tip = f"{'、'.join(rainy_cities)}有雨，出門記得帶把傘。"
        elif max_t - min_t >= 9:
            weather_tip = "早晚溫差較大，出門建議採洋蔥式穿搭。"
        else:
            weather_tip = "各地大多舒適好天氣，早晚微涼記得添件薄外套。"

        aqi_text = ""
        if mods.get("aqi", True) and weathers:
            avg_aqi = round(sum(w.aqi for w in weathers) / len(weathers))
            if avg_aqi <= 50:
                aqi_text = "全台空氣品質良好，適合戶外活動。"
            elif avg_aqi <= 100:
                aqi_text = "各地空氣品質普通，敏感族群稍微留意。"
            else:
                aqi_text = "部分地區空氣品質偏橘，外出建議配戴口罩。"

        lunar_prefix = f"農曆{lunar_info.lunar_date}。" if (mods.get("lunar_quote", True) and lunar_info) else ""
        seg1_weather = (
            f"早安，今天是{now.month}月{now.day}日星期{wd}，{lunar_prefix}"
            f"北中南與新竹氣溫約{min_t}到{max_t}度，{weather_tip}{aqi_text}"
        )
        segments.append({"id": "weather", "text": seg1_weather})

    # 2. 美台股市 + 匯率段落
    has_us = mods.get("us_market", True)
    has_tw = mods.get("tw_market", True)
    has_fx = mods.get("fx", True)
    if has_us or has_tw or has_fx:
        parts: list[str] = []
        if has_us:
            dji = next((q for q in us_stocks if "道瓊" in q.name and q.available), None)
            ixic = next((q for q in us_stocks if "那斯達克" in q.name and q.available), None)
            if dji and ixic:
                parts.append(f"美股最新收盤，道瓊{_format_pct_speech(dji.change_pct)}，那斯達克{_format_pct_speech(ixic.change_pct)}。")
        if has_tw:
            twii = next((q for q in tw_stocks if "加權" in q.name and q.available), None)
            tsmc = next((q for q in tw_stocks if "台積電" in q.name and q.available), None)
            if twii and tsmc:
                parts.append(f"台股加權指數前一日收在{round(twii.price):,}點，台積電{round(tsmc.price):,}元。")
        if has_fx and fx_quotes:
            usd = next((f for f in fx_quotes if "美元" in f.name and f.available), None)
            jpy = next((f for f in fx_quotes if "日圓" in f.name and f.available), None)
            if usd and jpy:
                parts.append(f"匯率方面，美元約{usd.rate:.2f}元，日圓約{jpy.rate:.3f}元。")
        seg2_markets = "".join(parts) or "財經市場表現平穩，祝您今日投資順利。"
        segments.append({"id": "markets_fx", "text": seg2_markets})

    # 3. 節氣養生 + 暖心早安金句段落
    if mods.get("lunar_quote", True):
        quote_main, _ = get_morning_quote(now)
        if lunar_info and lunar_info.current_jieqi:
            jq_text = f"今天正好是二十四節氣的{lunar_info.current_jieqi}，{lunar_info.health_tip}。"
        elif lunar_info and lunar_info.next_jieqi:
            jq_text = f"再過{lunar_info.days_to_next}天就是{lunar_info.next_jieqi}，{lunar_info.health_tip}。"
        else:
            jq_text = "早晚溫差變化大，記得多補充溫水。"
        seg3_lunar = f"{jq_text}{quote_main}，祝您今天順心愉快！"
        segments.append({"id": "lunar_quote", "text": seg3_lunar})

    full_text = " ".join(s["text"] for s in segments)
    return {
        "segments": segments,
        "full_text": full_text,
    }
