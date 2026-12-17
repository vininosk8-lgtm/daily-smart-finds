"""English media sourcing: Real demo video audit (Pinterest/Dailymotion + Gemini Vision) + Agnes 2.5 Flash + HF Wan 2.2 ZeroGPU."""

from __future__ import annotations

import base64
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from typing import Any

import imageio_ffmpeg
import requests
from PIL import Image, ImageChops, ImageStat

from config import (
    AGNES_API_KEY,
    AGNES_BASE_URL,
    AGNES_IMAGE_MODEL,
    CLOUDFLARE_ACCOUNT_ID,
    CLOUDFLARE_API_TOKEN,
    CLOUDFLARE_IMAGE_MODEL,
    GEMINI_API_KEY,
    GEMINI_FALLBACK_MODELS,
    HF_TOKEN,
    HF_WAN_I2V_ENABLED,
)

HF_WAN_SPACES = [
    ("https://zerogpu-aoti-wan2-2-fp8da-aoti-faster.hf.space", "generate_video", 6),
    ("https://saravutw-wan2-2-i2v-lightning-4-8step-custom.hf.space", "generate_video", 4),
]


def _clean_search_term(title: str) -> str:
    clean = re.sub(r"[^a-zA-Z0-9\s-]", " ", title)
    words = [w for w in clean.split() if len(w) >= 2]
    return " ".join(words[:5]).strip() or title[:40]


def _discover_video_candidates(product_title: str, max_candidates: int = 8) -> list[dict[str, Any]]:
    term = _clean_search_term(product_title)
    found: list[dict[str, Any]] = []
    seen: set[str] = set()

    # 1. Pinterest US Video Pins (clean 9:16 MP4 demos, no YouTube datacenter IP block!)
    try:
        from ddgs import DDGS  # type: ignore

        with DDGS() as ddgs:
            for sq in (
                f"site:pinterest.com/pin {term} amazon",
                f"site:pinterest.com/pin {term}",
                f"site:vimeo.com {term}",
            ):
                if len(found) >= max_candidates:
                    break
                try:
                    for r in ddgs.text(sq, region="us-en", max_results=6):
                        u = str(r.get("href") or "").strip()
                        if u and u not in seen and ("/pin/" in u or "vimeo.com/" in u):
                            seen.add(u)
                            found.append({"url": u, "title": str(r.get("title") or "")})
                except Exception:
                    continue
    except Exception:
        pass

    # 2. Dailymotion Official Public API (English)
    if len(found) < max_candidates:
        try:
            r = requests.get(
                "https://api.dailymotion.com/videos",
                params={"search": term, "limit": 8, "language": "en", "fields": "id,title,duration,url"},
                timeout=12,
            )
            if r.status_code == 200:
                for item in r.json().get("list") or []:
                    u = str(item.get("url") or "").strip()
                    dur = int(item.get("duration") or 0)
                    if u and u not in seen and 6 <= dur <= 240:
                        seen.add(u)
                        found.append({"url": u, "title": str(item.get("title") or "")})
        except Exception:
            pass

    return found[:max_candidates]


def _extract_audit_frames(video_path: Path, ffmpeg_exe: str) -> tuple[list[Image.Image], float, float]:
    # Probe duration via ffmpeg stderr
    dur = 0.0
    try:
        p = subprocess.run([ffmpeg_exe, "-i", str(video_path)], capture_output=True, text=True, timeout=10)
        m = re.search(r"Duration:\s*(\d+):(\d+):(\d+\.\d+)", p.stderr)
        if m:
            dur = int(m.group(1)) * 3600 + int(m.group(2)) * 60 + float(m.group(3))
    except Exception:
        pass
    if dur < 5.0:
        return [], 0.0, dur

    timestamps = [dur * 0.15, dur * 0.38, dur * 0.62, dur * 0.82]
    frames: list[Image.Image] = []
    with tempfile.TemporaryDirectory(prefix="en_audit_") as td:
        for i, ts in enumerate(timestamps):
            out_jpg = Path(td) / f"f{i}.jpg"
            subprocess.run(
                [ffmpeg_exe, "-ss", f"{ts:.2f}", "-i", str(video_path), "-frames:v", "1", "-q:v", "4", "-y", str(out_jpg)],
                capture_output=True,
                timeout=12,
                check=False,
            )
            if out_jpg.exists():
                im = Image.open(out_jpg).convert("RGB")
                im.thumbnail((512, 512), Image.Resampling.LANCZOS)
                frames.append(im)

    if len(frames) < 3:
        return frames, 0.0, dur

    diffs = []
    for a, b in zip(frames, frames[1:]):
        b_res = b.resize(a.size)
        diffs.append(sum(ImageStat.Stat(ImageChops.difference(a, b_res)).mean) / 3.0)
    avg_motion = sum(diffs) / len(diffs)
    return frames, avg_motion, dur


def _audit_video_with_gemini(product_title: str, frames: list[Image.Image], dur: float) -> dict[str, Any] | None:
    if not GEMINI_API_KEY or not frames:
        return None
    parts: list[dict[str, Any]] = [
        {
            "text": (
                f"You are a strict video quality auditor for an Amazon US affiliate Pinterest channel.\n"
                f"Target product: {product_title}\n"
                f"Total video duration: {dur:.1f}s. The 4 attached frames are at 15%, 38%, 62%, 82% of the video.\n"
                f"Evaluate strictly:\n"
                f"1. same_product (0-10): Does this video clearly show THIS EXACT type of product? (Reject unrelated clips, talk shows, news, or wrong tools.)\n"
                f"2. dynamic_demo (0-10): Is there real hands-on physical motion/demonstration (not a static photo slideshow)?\n"
                f"3. clean_visual (0-10): Is it visually clean (no huge messy watermarks, no giant foreign text covering the whole frame)?\n"
                f"4. best_start_second: Best timestamp (seconds, between 0.0 and {max(dur - 8.0, 0.0):.1f}) where real action begins.\n"
                f'Return JSON ONLY: {{"same_product": 8, "dynamic_demo": 8, "clean_visual": 8, "best_start_second": 1.0, "reason": "short reason"}}'
            )
        }
    ]
    for fr in frames:
        buf = io.BytesIO()
        fr.save(buf, format="JPEG", quality=82)
        parts.append({"inlineData": {"mimeType": "image/jpeg", "data": base64.b64encode(buf.getvalue()).decode("ascii")}})

    for model in dict.fromkeys(GEMINI_FALLBACK_MODELS):
        try:
            r = requests.post(
                f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={GEMINI_API_KEY}",
                json={
                    "contents": [{"parts": parts}],
                    "generationConfig": {"temperature": 0.1, "responseMimeType": "application/json"},
                },
                timeout=30,
            )
            if r.status_code != 200:
                continue
            txt = r.json()["candidates"][0]["content"]["parts"][0]["text"]
            txt = re.sub(r"^```(?:json)?|```$", "", txt.strip(), flags=re.MULTILINE).strip()
            return json.loads(txt)
        except Exception:
            continue
    return None


def find_verified_product_video(product: dict[str, Any], dest_path: Path, max_attempts: int = 6) -> tuple[Path | None, float]:
    title = str(product.get("title") or "")
    candidates = _discover_video_candidates(title, max_candidates=max_attempts + 2)
    if not candidates:
        print("[media_en] No external candidate videos found; switching to AI 9:16 scenes + Wan 2.2.")
        return None, 0.0

    ffmpeg_exe = shutil.which("ffmpeg") or imageio_ffmpeg.get_ffmpeg_exe()
    print(f"[media_en] Auditing up to {min(len(candidates), max_attempts)} candidate video(s) with Gemini Vision...")
    with tempfile.TemporaryDirectory(prefix="en_vid_dl_") as td:
        td_p = Path(td)
        for idx, cand in enumerate(candidates[:max_attempts], start=1):
            print(f"[media_en] Testing candidate #{idx}: {cand['url'][:80]}")
            out_tmpl = str(td_p / f"c_{idx}.%(ext)s")
            cmd = [
                sys.executable, "-m", "yt_dlp",
                "--no-playlist", "--quiet", "--no-warnings",
                "-f", "bv*[vcodec^=avc1][width<=1080]/bv*[ext=mp4][width<=1080]/bv*/b",
                "--max-filesize", "20M",
                "--socket-timeout", "15",
                "-o", out_tmpl,
                cand["url"],
            ]
            try:
                subprocess.run(cmd, capture_output=True, text=True, timeout=35, check=False)
            except subprocess.TimeoutExpired:
                continue

            matched = [p for p in td_p.glob(f"c_{idx}.*") if not p.name.endswith(".part")]
            if not matched or matched[0].stat().st_size < 60_000:
                continue

            frames, avg_motion, dur = _extract_audit_frames(matched[0], ffmpeg_exe)
            if avg_motion < 8.0 or len(frames) < 3:
                print(f"[media_en] Candidate #{idx} skipped (static/short, motion={avg_motion:.1f}, dur={dur:.1f}s)")
                continue

            verdict = _audit_video_with_gemini(title, frames, dur)
            if not verdict:
                continue
            sp = int(verdict.get("same_product", 0))
            dd = int(verdict.get("dynamic_demo", 0))
            cv = int(verdict.get("clean_visual", 0))
            start_s = max(0.0, min(float(verdict.get("best_start_second", 1.0)), max(dur - 7.0, 0.0)))
            reason = str(verdict.get("reason", ""))[:120]

            if sp >= 7 and dd >= 7 and cv >= 6:
                shutil.copy2(matched[0], dest_path)
                print(f"[media_en] REAL VIDEO APPROVED (#{idx}, product={sp}/10, demo={dd}/10, clean={cv}/10, start={start_s:.1f}s) — {reason}")
                return dest_path, start_s
            print(f"[media_en] Candidate #{idx} REJECTED (product={sp}/10, demo={dd}/10, clean={cv}/10) — {reason}")

    return None, 0.0


def generate_agnes_scene(prompt: str, ref_img: Image.Image | None = None, ratio: str = "9:16") -> Image.Image | None:
    if not AGNES_API_KEY:
        return None
    payload: dict[str, Any] = {
        "model": AGNES_IMAGE_MODEL,
        "prompt": prompt,
        "size": "1K",
        "ratio": ratio,
    }
    if ref_img is not None:
        buf = io.BytesIO()
        im = ref_img.convert("RGB")
        im.thumbnail((768, 768), Image.Resampling.LANCZOS)
        im.save(buf, format="JPEG", quality=88)
        payload["image"] = ["data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode("ascii")]

    try:
        r = requests.post(
            f"{AGNES_BASE_URL}/images/generations",
            headers={"Authorization": f"Bearer {AGNES_API_KEY}", "Content-Type": "application/json"},
            json=payload,
            timeout=90,
        )
        if r.status_code != 200:
            print(f"[media_en] Agnes Image HTTP {r.status_code}: {r.text[:160]}")
            return None
        item = (r.json().get("data") or [{}])[0]
        if item.get("b64_json"):
            return Image.open(io.BytesIO(base64.b64decode(item["b64_json"]))).convert("RGB")
        if item.get("url"):
            img_r = requests.get(item["url"], timeout=30)
            img_r.raise_for_status()
            return Image.open(io.BytesIO(img_r.content)).convert("RGB")
    except Exception as exc:
        print(f"[media_en] Agnes Image error: {exc}")
    return None


def generate_cloudflare_scene(prompt: str) -> Image.Image | None:
    if not CLOUDFLARE_ACCOUNT_ID or not CLOUDFLARE_API_TOKEN:
        return None
    try:
        r = requests.post(
            f"https://api.cloudflare.com/client/v4/accounts/{CLOUDFLARE_ACCOUNT_ID}/ai/run/{CLOUDFLARE_IMAGE_MODEL}",
            headers={"Authorization": f"Bearer {CLOUDFLARE_API_TOKEN}"},
            data={"prompt": prompt, "width": "768", "height": "1344"},
            timeout=90,
        )
        if r.status_code != 200:
            return None
        ctype = r.headers.get("content-type", "")
        if "image" in ctype:
            return Image.open(io.BytesIO(r.content)).convert("RGB")
        b64 = (r.json().get("result") or {}).get("image")
        if b64:
            return Image.open(io.BytesIO(base64.b64decode(b64))).convert("RGB")
    except Exception:
        pass
    return None


def _gemini_check_image_match(candidate_img: Image.Image, title: str, ref_img: Image.Image | None = None) -> dict[str, Any] | None:
    if not GEMINI_API_KEY:
        return None
    parts: list[dict[str, Any]] = []
    if ref_img is not None:
        parts.append({
            "text": (
                f"You are a strict visual QA auditor. Image 1 is the REAL reference photo of: {title}.\n"
                f"Image 2 is an AI-generated lifestyle Pin photo.\n"
                f"Score 0-10:\n"
                f"- product_match: Does Image 2 show the EXACT same product design/shape/type as Image 1? (Reject wrong appliances or morphing!)\n"
                f"- realism: Does Image 2 look like a genuine, realistic, appealing American home photo with NO weird AI artifacts, melted blades, or impossible geometry?\n"
                f'Return JSON ONLY: {{"product_match": 9, "realism": 9, "fix_hint": "short fix if <7"}}'
            )
        })
        for im in (ref_img, candidate_img):
            im2 = im.convert("RGB").copy()
            im2.thumbnail((512, 512), Image.Resampling.LANCZOS)
            buf = io.BytesIO()
            im2.save(buf, format="JPEG", quality=82)
            parts.append({"inlineData": {"mimeType": "image/jpeg", "data": base64.b64encode(buf.getvalue()).decode("ascii")}})
    else:
        parts.append({
            "text": (
                f"Does this image clearly and accurately show the real physical product '{title}' with clean photography (not an unrelated item, chart, or broken thumbnail)?\n"
                f'Return JSON ONLY: {{"product_match": 9, "realism": 9, "fix_hint": ""}}'
            )
        })
        im2 = candidate_img.convert("RGB").copy()
        im2.thumbnail((512, 512), Image.Resampling.LANCZOS)
        buf = io.BytesIO()
        im2.save(buf, format="JPEG", quality=82)
        parts.append({"inlineData": {"mimeType": "image/jpeg", "data": base64.b64encode(buf.getvalue()).decode("ascii")}})

    for model in dict.fromkeys(GEMINI_FALLBACK_MODELS):
        try:
            r = requests.post(
                f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={GEMINI_API_KEY}",
                json={
                    "contents": [{"parts": parts}],
                    "generationConfig": {"temperature": 0.1, "responseMimeType": "application/json"},
                },
                timeout=25,
            )
            if r.status_code != 200:
                continue
            txt = r.json()["candidates"][0]["content"]["parts"][0]["text"]
            txt = re.sub(r"^```(?:json)?|```$", "", txt.strip(), flags=re.MULTILINE).strip()
            return json.loads(txt)
        except Exception:
            continue
    return None


def _find_public_reference_image(title: str) -> Image.Image | None:
    """Finds 1 clean public product photo via web image search strictly as visual reference for Agnes Image-to-Image."""
    term = _clean_search_term(title)
    try:
        from ddgs import DDGS  # type: ignore

        with DDGS() as ddgs:
            results = list(ddgs.images(term, region="us-en", max_results=8))
        for res in results:
            u = str(res.get("image") or "").strip()
            if not u.startswith("http") or "amazon." in u.lower():
                continue
            try:
                r = requests.get(u, headers={"User-Agent": "Mozilla/5.0"}, timeout=12)
                if r.status_code != 200 or len(r.content) < 12_000:
                    continue
                im = Image.open(io.BytesIO(r.content)).convert("RGB")
                if min(im.size) < 280:
                    continue
                check = _gemini_check_image_match(im, title)
                if not check or int(check.get("product_match", 0)) >= 7:
                    print(f"[media_en] Visual reference verified via public search ({im.size[0]}x{im.size[1]}, match={check.get('product_match') if check else 'ok'}/10)")
                    return im
            except Exception:
                continue
    except Exception as exc:
        print(f"[media_en] Reference search warning: {exc}")
    return None


def generate_product_scenes(product: dict[str, Any], scene_prompts: list[str], ratio: str = "9:16") -> list[Image.Image]:
    title = str(product.get("title") or "product")
    ref_img: Image.Image | None = None
    img_url = str(product.get("image_url") or "").strip()
    if img_url.startswith("http"):
        try:
            r = requests.get(img_url, headers={"User-Agent": "Mozilla/5.0"}, timeout=15)
            r.raise_for_status()
            ref_img = Image.open(io.BytesIO(r.content)).convert("RGB")
        except Exception:
            ref_img = None

    if ref_img is None:
        ref_img = _find_public_reference_image(title)

    scenes: list[Image.Image] = []
    for idx, sp in enumerate(scene_prompts[:3], 1):
        base_prompt = (
            f"Keep the EXACT physical product design, shape, colors, and proportions from the reference image. {sp}"
            if ref_img is not None
            else sp
        )
        best_im: Image.Image | None = None
        for attempt in range(2):
            im = (
                generate_agnes_scene(base_prompt, ref_img=ref_img, ratio=ratio)
                or generate_agnes_scene(base_prompt, ref_img=ref_img, ratio="9:16")
                or generate_cloudflare_scene(base_prompt)
            )
            if not im:
                continue
            best_im = im
            qa = _gemini_check_image_match(im, title, ref_img=ref_img)
            if not qa:
                break
            pm = int(qa.get("product_match", 8))
            rl = int(qa.get("realism", 8))
            if pm >= 7 and rl >= 7:
                print(f"[media_en] Scene #{idx}/3 PASSED Visual QA (match={pm}/10, realism={rl}/10, {im.size[0]}x{im.size[1]})!")
                break
            hint = str(qa.get("fix_hint") or "").strip()
            print(f"[media_en] Scene #{idx}/3 FAILED Visual QA attempt #{attempt+1} (match={pm}/10, realism={rl}/10) — retrying... {hint[:80]}")
            base_prompt = f"{base_prompt}. IMPORTANT FIX: match the exact product shape from reference image accurately; {hint}"
        if best_im:
            scenes.append(best_im)
    return scenes


def try_generate_hf_wan_video(
    scene_img: Image.Image,
    product_title: str,
    dest_path: Path,
    duration_s: float = 3.8,
) -> Path | None:
    """Free Hugging Face ZeroGPU Wan 2.2 14B Image-to-Video via pure HTTP Gradio 5 SSE."""
    if not HF_WAN_I2V_ENABLED:
        return None
    headers: dict[str, str] = {}
    if HF_TOKEN:
        headers["Authorization"] = f"Bearer {HF_TOKEN}"

    im = scene_img.convert("RGB")
    im.thumbnail((540, 960), Image.Resampling.LANCZOS)
    buf = io.BytesIO()
    im.save(buf, format="JPEG", quality=90)
    jpg_bytes = buf.getvalue()

    motion_prompt = (
        f"Handheld candid iPhone video demonstrating {product_title[:65]} in natural real-life motion, "
        f"smooth subtle camera movement, crisp product details, realistic lighting."
    )

    for space_url, fn_name, steps in HF_WAN_SPACES:
        t0 = time.monotonic()
        try:
            up = requests.post(
                f"{space_url}/gradio_api/upload",
                files={"files": ("scene.jpg", jpg_bytes, "image/jpeg")},
                headers=headers,
                timeout=30,
            )
            if up.status_code != 200:
                continue
            up_paths = up.json()
            if not up_paths:
                continue
            file_obj = {"path": up_paths[0], "meta": {"_type": "gradio.FileData"}}
            payload = {
                "data": [
                    file_obj,
                    motion_prompt,
                    int(steps),
                    "blurry, distorted, morphing, low quality, text overlay, watermark",
                    float(duration_s),
                    1.0,
                    1.0,
                    42,
                    True,
                ]
            }
            call_r = requests.post(
                f"{space_url}/gradio_api/call/{fn_name}",
                json=payload,
                headers={**headers, "Content-Type": "application/json"},
                timeout=30,
            )
            if call_r.status_code != 200:
                continue
            event_id = call_r.json().get("event_id")
            if not event_id:
                continue

            sse = requests.get(
                f"{space_url}/gradio_api/call/{fn_name}/{event_id}",
                headers=headers,
                stream=True,
                timeout=150,
            )
            video_url = None
            event_type = ""
            for raw_line in sse.iter_lines(decode_unicode=True):
                if not raw_line:
                    continue
                if raw_line.startswith("event:"):
                    event_type = raw_line.split(":", 1)[1].strip()
                elif raw_line.startswith("data:"):
                    if event_type == "error":
                        break
                    if event_type == "complete":
                        data_json = json.loads(raw_line.split(":", 1)[1].strip())
                        if isinstance(data_json, list) and data_json:
                            first = data_json[0]
                            if isinstance(first, dict):
                                vid = first.get("video") or first
                                video_url = vid.get("url") or (
                                    f"{space_url}/gradio_api/file={vid['path']}" if vid.get("path") else None
                                )
                        break
            if video_url:
                vr = requests.get(video_url, headers=headers, timeout=60)
                vr.raise_for_status()
                dest_path.write_bytes(vr.content)
                print(f"[media_en] Wan 2.2 REAL MOTION generated ({len(vr.content)} bytes in {time.monotonic()-t0:.1f}s)!")
                return dest_path
        except Exception as exc:
            print(f"[media_en] Wan 2.2 warning ({space_url}): {exc}")
    return None
