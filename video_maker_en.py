"""9:16 fullscreen US English Pinterest Video Pin renderer (Gemini 3.8 TTS + Sliding Pill + -14 LUFS)."""

from __future__ import annotations

import asyncio
import base64
import math
import re
import shutil
import struct
import subprocess
import tempfile
import wave
from pathlib import Path
from typing import Any

import edge_tts
import imageio_ffmpeg
import requests
from PIL import Image, ImageDraw, ImageFilter, ImageFont

from config import (
    EDGE_TTS_VOICE,
    GEMINI_API_KEY,
    GEMINI_TTS_ENABLED,
    GEMINI_TTS_MODEL,
    GEMINI_TTS_VOICE,
    OUTPUT_DIR,
)
from media_en import find_verified_product_video, generate_product_scenes, try_generate_hf_wan_video

WIDTH, HEIGHT, FPS = 1080, 1920, 30
WHITE = (255, 255, 255)
INK_DARK = (26, 23, 28)
ACCENT_ORANGE = (232, 93, 38)
STAR_GOLD = (245, 186, 46)
SOFT_GOLD = (255, 226, 130)
CREAM_BG = (246, 241, 235)


def _load_font(size: int, bold: bool = True) -> Any:
    candidates = [
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf" if bold else "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf" if bold else "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
        "C:/Windows/Fonts/segoeuib.ttf" if bold else "C:/Windows/Fonts/segoeui.ttf",
        "C:/Windows/Fonts/arialbd.ttf" if bold else "C:/Windows/Fonts/arial.ttf",
    ]
    for p in candidates:
        if Path(p).exists():
            return ImageFont.truetype(p, size)
    return ImageFont.load_default()


def _align_words_to_wav(wav_path: Path, text: str) -> tuple[float, list[dict[str, Any]]]:
    with wave.open(str(wav_path), "rb") as wf:
        sr = wf.getframerate()
        nch = wf.getnchannels()
        sw = wf.getsampwidth()
        raw = wf.readframes(wf.getnframes())
    total_samples = len(raw) // (sw * nch)
    duration = total_samples / float(sr) if sr else 12.0

    # Envelope energy detection to find speech start/end accurately
    step = max(sr // 25, 1)
    energies: list[float] = []
    fmt = "<h" if sw == 2 else "<b"
    stride = sw * nch
    for i in range(0, total_samples, step):
        chunk_end = min(i + step, total_samples)
        acc = 0.0
        cnt = 0
        for s_idx in range(i, chunk_end, 4):
            val = struct.unpack_from(fmt, raw, s_idx * stride)[0]
            acc += val * val
            cnt += 1
        energies.append(math.sqrt(acc / max(cnt, 1)))

    peak = max(energies) if energies else 1.0
    thresh = peak * 0.08
    active = [idx for idx, e in enumerate(energies) if e >= thresh]
    speech_start = (active[0] * step / sr) if active else 0.1
    speech_end = min(duration, ((active[-1] + 1) * step / sr)) if active else max(duration - 0.1, 0.5)
    speech_span = max(speech_end - speech_start, 0.5)

    tokens = [t for t in text.split() if t.strip()]
    if not tokens:
        return duration, []

    weights = [max(len(re.sub(r"[^a-zA-Z0-9]", "", t)), 2) + (2.5 if t[-1] in ".!?" else (1.2 if t[-1] in ",;:" else 0.0)) for t in tokens]
    total_w = sum(weights)
    cursor = speech_start
    words: list[dict[str, Any]] = []
    for tok, w in zip(tokens, weights):
        seg = speech_span * (w / total_w)
        words.append({"text": tok, "start": cursor, "end": cursor + seg})
        cursor += seg
    return duration, words


def _synthesize_english_tts(text: str, tmp_dir: Path) -> tuple[Path, float, list[dict[str, Any]]]:
    wav_out = tmp_dir / "voice.wav"

    # 1. Studio US English via Gemini 3.8 TTS (Free Tier)
    if GEMINI_TTS_ENABLED and GEMINI_API_KEY:
        for model in dict.fromkeys([GEMINI_TTS_MODEL, "gemini-3.8-flash-tts", "gemini-2.5-flash-preview-tts"]):
            try:
                r = requests.post(
                    f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={GEMINI_API_KEY}",
                    json={
                        "contents": [{"parts": [{"text": text}]}],
                        "generationConfig": {
                            "responseModalities": ["AUDIO"],
                            "speechConfig": {
                                "voiceConfig": {"prebuiltVoiceConfig": {"voiceName": GEMINI_TTS_VOICE}}
                            },
                        },
                    },
                    timeout=60,
                )
                if r.status_code != 200:
                    continue
                parts = r.json()["candidates"][0]["content"]["parts"]
                audio_part = next((p.get("inlineData") for p in parts if p.get("inlineData")), None)
                if audio_part and audio_part.get("data"):
                    pcm = base64.b64decode(audio_part["data"])
                    with wave.open(str(wav_out), "wb") as wf:
                        wf.setnchannels(1)
                        wf.setsampwidth(2)
                        wf.setframerate(24000)
                        wf.writeframes(pcm)
                    dur, words = _align_words_to_wav(wav_out, text)
                    print(f"[video_maker_en] Gemini US TTS ready ({model} / {GEMINI_TTS_VOICE}, {dur:.2f}s)!")
                    return wav_out, dur, words
            except Exception as exc:
                print(f"[video_maker_en] Gemini TTS fallback ({model}): {exc}")

    # 2. Fallback: edge-tts US English neural voice
    mp3_out = tmp_dir / "voice.mp3"
    words_out: list[dict[str, Any]] = []

    async def _run_edge() -> None:
        comm = edge_tts.Communicate(text, voice=EDGE_TTS_VOICE, rate="+4%")
        with mp3_out.open("wb") as fh:
            async for chunk in comm.stream():
                if chunk["type"] == "audio":
                    fh.write(chunk["data"])
                elif chunk["type"] == "WordBoundary":
                    st = chunk["offset"] / 10_000_000.0
                    en = st + chunk["duration"] / 10_000_000.0
                    words_out.append({"text": chunk["text"], "start": st, "end": en})

    asyncio.run(_run_edge())
    ffmpeg_exe = shutil.which("ffmpeg") or imageio_ffmpeg.get_ffmpeg_exe()
    subprocess.run([ffmpeg_exe, "-y", "-i", str(mp3_out), "-ar", "24000", "-ac", "1", str(wav_out)], capture_output=True, check=True)
    dur, aligned = _align_words_to_wav(wav_out, text)
    print(f"[video_maker_en] Edge-TTS US voice ready ({EDGE_TTS_VOICE}, {dur:.2f}s)!")
    return wav_out, dur, words_out or aligned


def _build_caption_groups(words: list[dict[str, Any]], max_words: int = 3) -> list[dict[str, Any]]:
    groups: list[dict[str, Any]] = []
    for i in range(0, len(words), max_words):
        chunk = words[i : i + max_words]
        if chunk:
            groups.append({"start": chunk[0]["start"], "end": chunk[-1]["end"] + 0.12, "words": chunk})
    return groups


def _decode_video_9x16(video_path: Path, max_seconds: float, skip_start: float = 0.0, speed_up: bool = True) -> list[Image.Image]:
    ffmpeg_exe = shutil.which("ffmpeg") or imageio_ffmpeg.get_ffmpeg_exe()
    vf = (
        f"setpts=PTS/1.05,scale={WIDTH}:{HEIGHT}:force_original_aspect_ratio=increase,"
        f"crop={WIDTH}:{HEIGHT},fps={FPS}"
        if speed_up
        else f"scale={WIDTH}:{HEIGHT}:force_original_aspect_ratio=increase,crop={WIDTH}:{HEIGHT},fps={FPS}"
    )
    cmd = [
        ffmpeg_exe,
        "-ss", f"{max(skip_start, 0.0):.2f}",
        "-i", str(video_path),
        "-t", f"{max_seconds:.2f}",
        "-an", "-vf", vf,
        "-f", "rawvideo", "-pix_fmt", "rgb24", "-",
    ]
    proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    frame_bytes = WIDTH * HEIGHT * 3
    frames: list[Image.Image] = []
    assert proc.stdout is not None
    while True:
        buf = proc.stdout.read(frame_bytes)
        if len(buf) < frame_bytes:
            break
        frames.append(Image.frombytes("RGB", (WIDTH, HEIGHT), buf))
    proc.wait()
    return frames


def _prepare_photo_canvas(img: Image.Image) -> Image.Image:
    im = img.convert("RGB")
    target_ratio = WIDTH / HEIGHT
    w, h = im.size
    if w / h > target_ratio:
        new_h = int(HEIGHT * 1.24)
        new_w = int(new_h * (w / h))
    else:
        new_w = int(WIDTH * 1.24)
        new_h = int(new_w * (h / w))
    return im.resize((max(new_w, WIDTH + 20), max(new_h, HEIGHT + 20)), Image.Resampling.LANCZOS)


def _render_motion_photo(canvas: Image.Image, p: float, style: int, vignette: Image.Image) -> Image.Image:
    fw, fh = canvas.size
    ep = 0.5 - 0.5 * math.cos(math.pi * min(max(p, 0.0), 1.0))
    zoom = 1.0 + 0.14 * ep if style % 2 == 0 else 1.14 - 0.12 * ep
    cw = int(WIDTH / zoom * (fw / WIDTH) * 0.85)
    cw = max(WIDTH // 2, min(cw, fw))
    ch = min(int(cw * (HEIGHT / WIDTH)), fh)
    cw = int(ch * (WIDTH / HEIGHT))
    x0 = max(0, min(fw - cw, (fw - cw) // 2 + int((fw - cw) * 0.12 * (ep - 0.5) * (1 if style % 2 == 0 else -1))))
    y0 = max(0, min(fh - ch, (fh - ch) // 2))
    frame = canvas.crop((x0, y0, x0 + cw, y0 + ch)).resize((WIDTH, HEIGHT), Image.Resampling.BILINEAR)
    return Image.alpha_composite(frame.convert("RGBA"), vignette)


def _build_vignette() -> Image.Image:
    v = Image.new("RGBA", (WIDTH, HEIGHT), (0, 0, 0, 0))
    d = ImageDraw.Draw(v)
    for y in range(0, 340):
        a = int(155 * (1.0 - y / 340.0) ** 1.7)
        d.line([(0, y), (WIDTH, y)], fill=(12, 10, 14, a))
    for y in range(HEIGHT - 680, HEIGHT):
        a = int(195 * ((y - (HEIGHT - 680)) / 680.0) ** 1.6)
        d.line([(0, y), (WIDTH, y)], fill=(12, 10, 14, a))
    return v


def _draw_pill(base: Image.Image, cx: int, cy: int, text: str, font: Any, bg: tuple[int, int, int, int], fg: tuple[int, int, int]) -> None:
    bbox = ImageDraw.Draw(base).textbbox((0, 0), text, font=font)
    tw, th = bbox[2] - bbox[0], bbox[3] - bbox[1]
    x0, y0, x1, y1 = cx - tw // 2 - 30, cy - th // 2 - 14, cx + tw // 2 + 30, cy + th // 2 + 14
    layer = Image.new("RGBA", base.size, (0, 0, 0, 0))
    ImageDraw.Draw(layer).rounded_rectangle((x0, y0, x1, y1), radius=(y1 - y0) // 2, fill=bg)
    base.alpha_composite(layer)
    ImageDraw.Draw(base).text((cx, cy), text, font=font, fill=fg, anchor="mm")


def _draw_hook_overlay(base: Image.Image, lines: list[str], font: Any) -> None:
    if not lines:
        return
    tmp_d = ImageDraw.Draw(base)
    max_w = max(int(tmp_d.textlength(ln, font=font)) for ln in lines)
    lh = 64
    cx, cy = WIDTH // 2, 410
    x0, y0 = cx - max_w // 2 - 36, cy - (lh * len(lines)) // 2 - 22
    x1, y1 = cx + max_w // 2 + 36, cy + (lh * len(lines)) // 2 + 22
    layer = Image.new("RGBA", base.size, (0, 0, 0, 0))
    ImageDraw.Draw(layer).rounded_rectangle((x0, y0, x1, y1), radius=24, fill=(18, 16, 22, 208))
    base.alpha_composite(layer)
    d = ImageDraw.Draw(base)
    for i, ln in enumerate(lines):
        d.text((cx, y0 + 22 + lh // 2 + i * lh), ln, font=font, fill=WHITE if i == 0 else SOFT_GOLD, anchor="mm")


def _draw_sliding_captions(base: Image.Image, grp: dict[str, Any], t: float, font: Any, cy: int = 1230) -> None:
    words = grp["words"]
    tokens = [w["text"] for w in words]
    tmp_d = ImageDraw.Draw(base)
    space_w = int(tmp_d.textlength(" ", font=font))
    widths = [int(tmp_d.textlength(tok, font=font)) for tok in tokens]
    total_w = sum(widths) + space_w * max(len(tokens) - 1, 0)
    lead_t = t + 0.065

    x = WIDTH // 2 - total_w // 2
    pill = Image.new("RGBA", base.size, (0, 0, 0, 0))
    pd = ImageDraw.Draw(pill)
    for w, ww in zip(words, widths):
        if w["start"] <= lead_t <= w["end"] + 0.05:
            pd.rounded_rectangle((x - 16, cy - 42, x + ww + 16, cy + 42), radius=22, fill=(232, 93, 38, 238))
            break
        x += ww + space_w
    base.alpha_composite(pill)

    x = WIDTH // 2 - total_w // 2
    d = ImageDraw.Draw(base)
    for tok, ww in zip(tokens, widths):
        d.text((x + 3, cy + 3), tok, font=font, fill=(0, 0, 0, 210), anchor="lm")
        d.text((x, cy), tok, font=font, fill=WHITE, anchor="lm")
        x += ww + space_w


def _draw_footer_card(base: Image.Image, rating_text: str, reviews_text: str, price_badge: str, font_main: Any, font_sub: Any) -> None:
    w, h = 840, 108
    x0, y0 = (WIDTH - w) // 2, 1380 - h // 2
    layer = Image.new("RGBA", base.size, (0, 0, 0, 0))
    ImageDraw.Draw(layer).rounded_rectangle((x0, y0, x0 + w, y0 + h), radius=26, fill=(255, 255, 255, 238))
    base.alpha_composite(layer)
    d = ImageDraw.Draw(base)
    d.text((x0 + 36, y0 + 34), f"★★★★★  {rating_text}  •  {reviews_text}", font=font_sub, fill=INK_DARK, anchor="lm")
    d.text((x0 + 36, y0 + 74), f"Amazon US  •  {price_badge}", font=font_main, fill=ACCENT_ORANGE, anchor="lm")


def create_english_video(product: dict[str, Any], script: dict[str, Any], output_filename: str | None = None) -> Path:
    pid = re.sub(r"[^a-zA-Z0-9_-]", "", str(product.get("id") or "find"))
    output_path = OUTPUT_DIR / (output_filename or f"pin_{pid}.mp4")

    with tempfile.TemporaryDirectory(prefix="amz_pin_") as tmp:
        tmp_dir = Path(tmp)
        audio_path, duration, words = _synthesize_english_tts(script["narration"], tmp_dir)
        caption_groups = _build_caption_groups(words)

        # 1. Try real demo video audited by Gemini Vision
        verified_vid, start_s = find_verified_product_video(product, tmp_dir / "real_demo.mp4", max_attempts=5)
        real_frames = _decode_video_9x16(verified_vid, duration + 1.0, skip_start=start_s, speed_up=True) if verified_vid else []

        scene_video_frames: dict[int, list[Image.Image]] = {}
        prepared_scenes: list[Image.Image] = []

        if real_frames:
            product["_video_source_label"] = "Real demo video (10/10 Gemini Vision audited)"
            print(f"[video_maker_en] Using AUDITED REAL VIDEO ({len(real_frames)} frames @ {FPS}fps, start={start_s:.1f}s)!")
        else:
            raw_scenes = generate_product_scenes(product, script.get("scene_prompts") or [])
            if not raw_scenes:
                raw_scenes = [Image.new("RGB", (1080, 1920), CREAM_BG)]
            prepared_scenes = [_prepare_photo_canvas(im) for im in raw_scenes]

            # Animate Scene #1 and #2 in real 9:16 motion via Free HF ZeroGPU Wan 2.2
            for sc_i in range(min(2, len(raw_scenes))):
                wan_mp4 = try_generate_hf_wan_video(
                    raw_scenes[sc_i],
                    str(product.get("title") or "product"),
                    tmp_dir / f"wan_{sc_i}.mp4",
                    duration_s=4.0 if sc_i == 0 else 3.5,
                )
                if wan_mp4:
                    dec = _decode_video_9x16(wan_mp4, max_seconds=5.0, skip_start=0.0, speed_up=False)
                    if dec:
                        scene_video_frames[sc_i] = dec
                        product["_video_source_label"] = "Agnes 9:16 scenes + Wan 2.2 ZeroGPU real motion"
            if not product.get("_video_source_label"):
                product["_video_source_label"] = "Agnes 9:16 photo scenes (Ken Burns motion)"

        # Render video via FFmpeg with broadcast -14 LUFS loudness normalization
        vignette = _build_vignette()
        tag_font = _load_font(34, bold=True)
        hook_font = _load_font(52, bold=True)
        cap_font = _load_font(56, bold=True)
        rev_main = _load_font(34, bold=True)
        rev_sub = _load_font(28, bold=True)

        total_frames = max(int(math.ceil((duration + 0.5) * FPS)), FPS * 6)
        num_scenes = max(len(prepared_scenes), 1)
        scene_dur = (duration + 0.5) / num_scenes

        ffmpeg_exe = shutil.which("ffmpeg") or imageio_ffmpeg.get_ffmpeg_exe()
        cmd = [
            ffmpeg_exe, "-y",
            "-f", "rawvideo", "-vcodec", "rawvideo",
            "-s", f"{WIDTH}x{HEIGHT}", "-pix_fmt", "rgb24", "-r", str(FPS),
            "-i", "-",
            "-i", str(audio_path),
            "-af", "loudnorm=I=-14:TP=-1.5:LRA=11",
            "-c:v", "libx264", "-preset", "veryfast", "-crf", "21", "-pix_fmt", "yuv420p",
            "-c:a", "aac", "-b:a", "128k",
            "-movflags", "+faststart", "-shortest",
            str(output_path),
        ]

        err_log = tmp_dir / "ffmpeg.log"
        with err_log.open("wb") as ef:
            proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=ef)
            assert proc.stdin is not None
            for fi in range(total_frames):
                t = fi / FPS
                progress = min(t / max(duration, 0.1), 1.0)

                if real_frames:
                    frame = Image.alpha_composite(real_frames[fi % len(real_frames)].convert("RGBA"), vignette)
                else:
                    s_idx = min(int(t / max(scene_dur, 0.1)), num_scenes - 1)
                    local_t = t - s_idx * scene_dur
                    local_p = min(max(local_t / max(scene_dur, 0.1), 0.0), 1.0)
                    if s_idx in scene_video_frames:
                        sv = scene_video_frames[s_idx]
                        frame = Image.alpha_composite(sv[min(int(local_t * FPS), len(sv) - 1)].convert("RGBA"), vignette)
                    else:
                        frame = _render_motion_photo(prepared_scenes[s_idx], local_p, s_idx, vignette)

                # Progress bar
                d = ImageDraw.Draw(frame)
                d.rounded_rectangle((70, 128, WIDTH - 70, 134), radius=3, fill=(255, 255, 255, 70))
                bw = int((WIDTH - 140) * progress)
                if bw > 6:
                    d.rounded_rectangle((70, 128, 70 + bw, 134), radius=3, fill=(255, 255, 255, 230))

                # Top badge / CTA pill
                if t >= max(duration - 3.0, duration * 0.78):
                    _draw_pill(frame, WIDTH // 2, 212, "Tap the Pin link for Amazon ↓", tag_font, (232, 93, 38, 240), WHITE)
                else:
                    _draw_pill(frame, WIDTH // 2, 212, f"{script['hook_banner']}  •  {script['price_badge']}", tag_font, (255, 255, 255, 232), INK_DARK)

                # 3s visual hook
                if t <= 2.6:
                    _draw_hook_overlay(frame, script.get("hook_overlay_lines") or [], hook_font)

                # Sliding Pill Captions
                for grp in caption_groups:
                    if grp["start"] <= t <= grp["end"]:
                        _draw_sliding_captions(frame, grp, t, cap_font)
                        break

                # Bottom trust/price strip
                _draw_footer_card(frame, script["rating_text"], script["reviews_text"], script["price_badge"], rev_main, rev_sub)

                proc.stdin.write(frame.convert("RGB").tobytes())

            proc.stdin.close()
            ret = proc.wait()
        if ret != 0:
            raise RuntimeError(f"FFmpeg failed ({ret}): {err_log.read_text(errors='ignore')[-500:]}")
    return output_path
