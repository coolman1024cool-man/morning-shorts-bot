# -*- coding: utf-8 -*-
"""
早安財經天氣短影音自動化產線 - 主程式
執行後會自動完成：
1. 抓取台北、新竹、台中、高雄今日天氣預報
2. 抓取美國與台灣股市最新數據
3. 依單/雙數日自動切換男/女台灣中文配音並生成 SRT 字幕
4. 合成柔和晨間純音樂（BGM）
5. 渲染 1080x1920 動態天氣背景與資訊看板
6. 混音並燒錄字幕，輸出至 E:/我的雲端硬碟/Gemini_Spark_產出檔案/
"""

import argparse
from datetime import datetime, timedelta, timezone
from pathlib import Path
import platform
import shutil
import subprocess

from config import (
    WORK_DIR,
    FINAL_OUTPUT_DIR,
    get_voice_by_date,
    build_final_filename,
    load_module_config,
)
from data_fetcher import (
    fetch_weather,
    fetch_markets,
    fetch_fx,
    get_lunar_info,
    determine_dominant_weather,
    build_morning_script,
)
from audio_gen import (
    generate_segments_audio_and_srt,
    get_or_create_morning_bgm,
    get_audio_duration,
)
from card_gen import generate_morning_card
from visual_gen import render_animated_video_stream


def _concat_voiceovers(segments: list[dict], out_wav: Path) -> Path:
    """將各段配音無縫合併為單一音軌"""
    concat_list = out_wav.parent / "voice_list.txt"
    lines = [f"file '{seg['audio_path'].name}'" for seg in segments]
    concat_list.write_text("\n".join(lines), encoding="utf-8")

    cmd = [
        "ffmpeg",
        "-y",
        "-f",
        "concat",
        "-safe",
        "0",
        "-i",
        concat_list.name,
        "-ar",
        "44100",
        "-ac",
        "2",
        out_wav.name,
    ]
    subprocess.run(cmd, cwd=out_wav.parent, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
    return out_wav


def _compose_final_video(
    raw_video: Path,
    voice_wav: Path,
    bgm_audio: Path,
    srt_file: Path,
    total_duration: float,
    final_local_mp4: Path,
) -> Path:
    """
    合成最終短影音：
    - 人聲保持清晰，BGM 音量壓低至 16% 並於結尾淡出
    - 在安全區燒錄親民簡約白底細黑邊字幕
    """
    fade_out_start = max(0.5, total_duration - 1.5)
    sub_font = "Microsoft JhengHei" if platform.system() == "Windows" else "Noto Sans CJK TC"
    subtitle_style = (
        f"FontName={sub_font},"
        "FontSize=15,"
        "Bold=1,"
        "PrimaryColour=&H00FFFFFF,"
        "OutlineColour=&H00383028,"
        "BackColour=&H64000000,"
        "BorderStyle=1,"
        "Outline=1.8,"
        "Shadow=0.6,"
        "Alignment=2,"
        "MarginV=68"
    )

    filter_complex = (
        f"[0:v]subtitles={srt_file.name}:force_style='{subtitle_style}'[vout];"
        f"[1:a]volume=1.05[vo];"
        f"[2:a]aloop=loop=-1:size=2e+09,atrim=0:{total_duration:.3f},"
        f"afade=t=in:st=0:d=0.6,afade=t=out:st={fade_out_start:.3f}:d=1.5,volume=0.16[bgm];"
        f"[vo][bgm]amix=inputs=2:duration=first:dropout_transition=2[aout]"
    )

    cmd = [
        "ffmpeg",
        "-y",
        "-i",
        raw_video.name,
        "-i",
        voice_wav.name,
        "-i",
        str(bgm_audio.resolve()),
        "-filter_complex",
        filter_complex,
        "-map",
        "[vout]",
        "-map",
        "[aout]",
        "-c:v",
        "libx264",
        "-pix_fmt",
        "yuv420p",
        "-preset",
        "medium",
        "-crf",
        "20",
        "-c:a",
        "aac",
        "-b:a",
        "192k",
        "-shortest",
        final_local_mp4.name,
    ]
    res = subprocess.run(cmd, cwd=WORK_DIR, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if res.returncode != 0:
        raise RuntimeError(f"最終合成失敗：\n{res.stderr}")
    return final_local_mp4


def _extract_cover_image(video_path: Path, cover_path: Path) -> Path:
    """擷取第 0.2 秒純淨畫面作為 LINE 卡片封面預覽圖（無字幕遮擋）"""
    cmd = [
        "ffmpeg",
        "-y",
        "-ss",
        "0.2",
        "-i",
        str(video_path),
        "-frames:v",
        "1",
        "-q:v",
        "3",
        str(cover_path),
    ]
    subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
    return cover_path


def run_pipeline(
    dt: datetime | None = None,
    cloud_mode: bool = False,
    style_override: str | None = None,
    voice_override: str | None = None,
) -> Path:
    tz_tw = timezone(timedelta(hours=8))
    now = dt or datetime.now(tz_tw)
    modules = load_module_config()
    WORK_DIR.mkdir(parents=True, exist_ok=True)
    if not cloud_mode:
        FINAL_OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    print("1/5 抓取台灣北中南與新竹天氣預報及 AQI...")
    weathers = fetch_weather()
    dominant_weather = determine_dominant_weather(weathers)

    print("2/5 抓取美台股市、熱門匯率與農曆節氣...")
    us_stocks, tw_stocks = fetch_markets()
    fx_quotes = fetch_fx() if modules.get("fx", True) else []
    lunar_info = get_lunar_info(now)

    voice_id, voice_label = get_voice_by_date(now, voice_override=voice_override)
    script = build_morning_script(
        weathers=weathers,
        us_stocks=us_stocks,
        tw_stocks=tw_stocks,
        fx_quotes=fx_quotes,
        lunar_info=lunar_info,
        modules=modules,
        dt=now,
    )
    print(f"    啟用模組：{[k for k, v in modules.items() if v]}")
    print(f"    今日聲線：{voice_label} ({voice_id})")
    print(f"    播報文稿：{script['full_text']}")

    (WORK_DIR / "morning_script.txt").write_text(script["full_text"], encoding="utf-8")

    print("3/5 生成 AI 配音、時間軸字幕與清新晨間音樂...")
    enriched_segments, srt_path = generate_segments_audio_and_srt(script["segments"], voice_id, WORK_DIR)
    total_dur = sum(seg["duration"] for seg in enriched_segments)
    voice_wav = _concat_voiceovers(enriched_segments, WORK_DIR / "voiceover_full.wav")
    bgm_path = get_or_create_morning_bgm(WORK_DIR, duration_sec=max(32.0, total_dur + 4.0))

    print(f"4/5 渲染 9:16 動態背景與多風格看板（預計片長 {total_dur:.1f} 秒）...")
    raw_video = render_animated_video_stream(
        segments=enriched_segments,
        weathers=weathers,
        us_stocks=us_stocks,
        tw_stocks=tw_stocks,
        dominant_weather=dominant_weather,
        voice_label=voice_label,
        out_video_path=WORK_DIR / "raw_visual.mp4",
        dt=now,
        fx_quotes=fx_quotes,
        lunar_info=lunar_info,
        modules=modules,
        style_override=style_override,
    )

    print("5/5 混音、燒錄字幕並輸出正式檔案...")
    final_filename = "morning.mp4" if cloud_mode else build_final_filename("早安財經天氣", dt=now)
    local_final = _compose_final_video(
        raw_video=raw_video,
        voice_wav=voice_wav,
        bgm_audio=bgm_path,
        srt_file=srt_path,
        total_duration=total_dur,
        final_local_mp4=WORK_DIR / final_filename,
    )
    _extract_cover_image(local_final, WORK_DIR / "cover.jpg")
    card_local = generate_morning_card(
        out_path=WORK_DIR / "morning_card.png",
        weathers=weathers,
        us_stocks=us_stocks,
        tw_stocks=tw_stocks,
        fx_quotes=fx_quotes,
        lunar_info=lunar_info,
        dominant_weather=dominant_weather,
        dt=now,
        modules=modules,
        style_override=style_override,
    )

    if cloud_mode:
        actual_dur = get_audio_duration(local_final)
        print(f"雲端模式完成！輸出檔案：{local_final}（實際片長：{actual_dur:.2f} 秒）")
        return local_final

    dest_path = FINAL_OUTPUT_DIR / final_filename
    shutil.copy2(local_final, dest_path)

    card_filename = build_final_filename("早安財經天氣圖卡", dt=now, ext="png")
    shutil.copy2(card_local, FINAL_OUTPUT_DIR / card_filename)

    actual_dur = get_audio_duration(dest_path)
    print(f"完成！輸出檔案：{dest_path} 與靜態圖卡：{FINAL_OUTPUT_DIR / card_filename}（實際片長：{actual_dur:.2f} 秒）")
    return dest_path


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="早安財經天氣短影音自動化產線")
    parser.add_argument("--cloud", action="store_true", help="雲端執行模式（輸出 morning.mp4 與 cover.jpg）")
    parser.add_argument(
        "--style",
        type=str,
        default=None,
        help="指定面板藝術風格 (ghibli / realistic / ink_wash / watercolor_floral / taiwan_landmark / festive_gold / dark_fintech)",
    )
    parser.add_argument("--voice", type=str, default=None, help="指定語音聲線 (auto / male / female)")
    args = parser.parse_args()
    run_pipeline(cloud_mode=args.cloud, style_override=args.style, voice_override=args.voice)
