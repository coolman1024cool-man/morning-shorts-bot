# -*- coding: utf-8 -*-
"""
早安財經天氣短影音自動化產線 - 音訊模組
包含：
1. edge-tts 分段台灣中文配音與 SRT 字幕時間軸生成
2. 親民清新晨間純音樂（BGM）合成（支援自訂 assets/bgm/ 音樂覆蓋）
"""

import asyncio
from pathlib import Path
import re
import subprocess
import wave
import numpy as np
import edge_tts

from config import CUSTOM_BGM_DIR


def get_audio_duration(audio_path: Path) -> float:
    """使用 ffprobe 取得音訊實際秒數"""
    cmd = [
        "ffprobe",
        "-v",
        "error",
        "-show_entries",
        "format=duration",
        "-of",
        "default=noprint_wrappers=1:nokey=1",
        str(audio_path),
    ]
    out = subprocess.check_output(cmd, text=True).strip()
    return float(out)


async def _synthesize_edge_tts(text: str, voice: str, out_mp3: Path, rate: str = "+6%") -> str:
    """呼叫 edge-tts 合成語音，內建重試與同性別優先備援聲線切換機制，回傳實際使用的聲線名稱"""
    male_voices = ("zh-TW-YunJheNeural", "zh-CN-YunjianNeural", "zh-CN-YunxiNeural")
    female_voices = ("zh-TW-HsiaoChenNeural", "zh-TW-HsiaoYuNeural", "zh-CN-XiaoxiaoNeural")

    is_male = voice in male_voices or "Yun" in voice
    ordered_pool = (male_voices + female_voices) if is_male else (female_voices + male_voices)

    fallback_voices = [voice]
    for candidate in ordered_pool:
        if candidate not in fallback_voices:
            fallback_voices.append(candidate)

    last_err: Exception | None = None
    for idx, active_voice in enumerate(fallback_voices):
        for attempt in range(1, 4):
            try:
                communicate = edge_tts.Communicate(text=text, voice=active_voice, rate=rate)
                await communicate.save(str(out_mp3))
                if idx > 0:
                    print(f"    [提醒] 原聲線 {voice} 暫時無法連線，已自動改用備援聲線 {active_voice}")
                return active_voice
            except Exception as exc:
                last_err = exc
                if attempt < 3:
                    await asyncio.sleep(1.5 * attempt)
    raise RuntimeError(f"Edge TTS 所有台灣聲線皆合成失敗：{last_err}")


def _split_caption_phrases(text: str, max_chars: int = 16) -> list[str]:
    """依中文標點符號切分為適合直式短影音閱讀的短句"""
    raw_parts = [p.strip() for p in re.split(r"[，。！？；、]+", text) if p.strip()]
    phrases: list[str] = []
    for part in raw_parts:
        if len(part) <= max_chars:
            phrases.append(part)
        else:
            # 若單句過長，平均切半
            mid = len(part) // 2
            phrases.append(part[:mid])
            phrases.append(part[mid:])
    return phrases


def _format_srt_time(seconds: float) -> str:
    ms = int(round(seconds * 1000))
    hrs = ms // 3_600_000
    ms %= 3_600_000
    mins = ms // 60_000
    ms %= 60_000
    secs = ms // 1000
    ms %= 1000
    return f"{hrs:02d}:{mins:02d}:{secs:02d},{ms:03d}"


def generate_segments_audio_and_srt(
    segments: list[dict],
    voice: str,
    work_dir: Path,
) -> tuple[list[dict], Path]:
    """
    為每個腳本段落產生獨立配音 MP3 與精準對齊的 SRT 字幕檔
    全片鎖定同一聲線：若中途切換至備援聲線，會統一重配前面段落以確保聲音一致
    回傳：(更新後含 audio_path 與 duration 的 segments, srt_path)
    """
    work_dir.mkdir(parents=True, exist_ok=True)
    locked_voice = voice
    mp3_paths: list[Path] = [work_dir / f"seg_{i}_{seg['id']}.mp3" for i, seg in enumerate(segments)]

    for i, seg in enumerate(segments):
        used_voice = asyncio.run(_synthesize_edge_tts(seg["text"], locked_voice, mp3_paths[i]))
        if used_voice != locked_voice:
            locked_voice = used_voice
            # 若前面段落曾使用不同聲線，統一以新鎖定的聲線重新合成，確保全片聲音一致
            for prev_idx in range(i):
                asyncio.run(_synthesize_edge_tts(segments[prev_idx]["text"], locked_voice, mp3_paths[prev_idx]))

    enriched_segments: list[dict] = []
    srt_entries: list[str] = []
    current_offset = 0.0
    srt_idx = 1

    for i, seg in enumerate(segments):
        mp3_path = mp3_paths[i]
        dur = get_audio_duration(mp3_path)

        # 依字數比例分配該段內的字幕時間軸
        phrases = _split_caption_phrases(seg["text"])
        total_chars = max(sum(len(p) for p in phrases), 1)
        seg_cursor = current_offset

        for phrase in phrases:
            p_dur = dur * (len(phrase) / total_chars)
            start_str = _format_srt_time(seg_cursor)
            end_str = _format_srt_time(seg_cursor + p_dur)
            srt_entries.append(f"{srt_idx}\n{start_str} --> {end_str}\n{phrase}\n")
            srt_idx += 1
            seg_cursor += p_dur

        enriched_segments.append(
            {
                **seg,
                "audio_path": mp3_path,
                "duration": dur,
            }
        )
        current_offset += dur

    srt_path = work_dir / "subtitles.srt"
    srt_path.write_text("\n".join(srt_entries), encoding="utf-8")
    return enriched_segments, srt_path


def get_or_create_morning_bgm(work_dir: Path, duration_sec: float = 35.0) -> Path:
    """
    優先使用 assets/bgm/ 中的自訂音樂；
    若無自訂音樂，則以程式合成一段柔和、清新、不擾民的晨間純音樂（Acoustic Chime & Warm Pad）
    """
    if CUSTOM_BGM_DIR.exists():
        for ext in ("*.mp3", "*.wav", "*.m4a"):
            files = list(CUSTOM_BGM_DIR.glob(ext))
            if files:
                return files[0]

    bgm_path = work_dir / "fresh_morning_bgm.wav"
    sample_rate = 44100
    n_samples = int(sample_rate * duration_sec)
    t = np.linspace(0.0, duration_sec, n_samples, endpoint=False)

    # 清新晨間和弦進行（Fmaj7 -> G6 -> Em7 -> Am7，每 2 秒換和弦，溫暖平緩）
    chords = [
        [174.61, 220.00, 261.63, 329.63],  # Fmaj7
        [196.00, 246.94, 293.66, 329.63],  # G6
        [164.81, 196.00, 246.94, 293.66],  # Em7
        [220.00, 261.63, 329.63, 392.00],  # Am7
    ]
    # 輕柔的高音點綴（鋼片琴/木琴般的溫暖泛音）
    arp_notes = [
        [523.25, 659.25, 587.33, 659.25],
        [587.33, 659.25, 783.99, 659.25],
        [493.88, 587.33, 659.25, 587.33],
        [523.25, 659.25, 783.99, 659.25],
    ]

    signal = np.zeros(n_samples, dtype=np.float64)
    chord_len = 2.0  # 秒
    beat_len = 0.5   # 秒

    # 1. 溫暖底層 Pad（純淨正弦波 + 極柔和包絡）
    for idx in range(int(duration_sec / chord_len) + 1):
        start_s = idx * chord_len
        end_s = min((idx + 1) * chord_len, duration_sec)
        if start_s >= duration_sec:
            break
        i0 = int(start_s * sample_rate)
        i1 = int(end_s * sample_rate)
        local_t = t[i0:i1] - start_s
        env = np.sin(np.pi * np.clip(local_t / (end_s - start_s), 0, 1)) ** 0.6
        chord = chords[idx % len(chords)]
        pad = np.zeros_like(local_t)
        for freq in chord:
            pad += 0.14 * np.sin(2 * np.pi * freq * local_t)
        signal[i0:i1] += pad * env

    # 2. 清新撥弦/風鈴點綴（柔和指數衰減）
    for b_idx in range(int(duration_sec / beat_len)):
        start_s = b_idx * beat_len
        i0 = int(start_s * sample_rate)
        i1 = min(int((start_s + 1.2) * sample_rate), n_samples)
        local_t = t[i0:i1] - start_s
        chord_idx = (b_idx // 4) % len(arp_notes)
        note_freq = arp_notes[chord_idx][b_idx % 4]
        attack = np.clip(local_t / 0.015, 0.0, 1.0)
        decay = np.exp(-local_t * 3.8)
        chime = 0.16 * np.sin(2 * np.pi * note_freq * local_t) + 0.03 * np.sin(2 * np.pi * note_freq * 2 * local_t)
        signal[i0:i1] += chime * attack * decay

    # 整體淡入淡出，確保完全不突兀
    fade_in = int(1.0 * sample_rate)
    fade_out = int(2.0 * sample_rate)
    signal[:fade_in] *= np.linspace(0.0, 1.0, fade_in)
    signal[-fade_out:] *= np.linspace(1.0, 0.0, fade_out)

    # 正規化至舒適柔和音量
    peak = np.max(np.abs(signal)) or 1.0
    signal = (signal / peak) * 0.45
    pcm = (signal * 32767).astype(np.int16)

    with wave.open(str(bgm_path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        wf.writeframes(pcm.tobytes())

    return bgm_path
