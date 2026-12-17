"""Publishing pipeline: GitHub Pages Storefront + Pinterest API v5 + Make.com Webhook + Telegram delivery."""

from __future__ import annotations

import json
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import requests
from PIL import Image

from config import (
    BRAND_NAME,
    MAKE_WEBHOOK_URL,
    PINTEREST_ACCESS_TOKEN,
    PINTEREST_API_BASE,
    PINTEREST_BOARD_ID,
    SITE_BASE_URL,
    STOREFRONT_JSON,
    TELEGRAM_BOT_TOKEN,
    TELEGRAM_CHAT_ID,
)


def update_storefront_catalog(product: dict[str, Any], script: dict[str, Any]) -> None:
    """Adds/updates the product card on docs/products.json (live GitHub Pages storefront)."""
    items: list[dict[str, Any]] = []
    if STOREFRONT_JSON.exists():
        try:
            loaded = json.loads(STOREFRONT_JSON.read_text(encoding="utf-8"))
            if isinstance(loaded, list):
                items = [x for x in loaded if not x.get("is_placeholder")]
        except Exception:
            items = []

    pid = str(product.get("id") or int(time.time()))
    aff_url = str(product.get("affiliate_url") or "").strip()
    if not aff_url or "PASTE_YOUR" in aff_url:
        return  # Don't publish placeholder links to the live storefront

    card = {
        "id": pid,
        "title": script.get("short_name") or product.get("title"),
        "category": product.get("category") or "Viral Finds",
        "price_display": script.get("price_badge") or "Check Price",
        "summary": script.get("summary") or "",
        "image_url": str(product.get("image_url") or "").strip(),
        "affiliate_url": aff_url,
        "added_at": datetime.now(timezone.utc).strftime("%Y-%m-%d"),
    }
    items = [x for x in items if str(x.get("id")) != pid]
    items.insert(0, card)
    STOREFRONT_JSON.write_text(json.dumps(items[:60], indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"[publisher] Storefront updated ({len(items[:60])} items live at {SITE_BASE_URL})")


def publish_video_pin_api_v5(
    video_path: Path,
    *,
    title: str,
    description: str,
    link: str,
    board_id: str = PINTEREST_BOARD_ID,
) -> dict[str, Any] | None:
    """
    Official 4-step Pinterest API v5 Video Pin upload:
      1) POST /v5/media (register upload)
      2) POST S3 upload_url (multipart/form-data)
      3) GET  /v5/media/{media_id} until status == succeeded
      4) POST /v5/pins (create live public Video Pin)
    Requires Standard Access token for public pins.
    """
    if not PINTEREST_ACCESS_TOKEN or not board_id:
        return None
    headers = {"Authorization": f"Bearer {PINTEREST_ACCESS_TOKEN}", "Content-Type": "application/json"}

    # Step 1: register
    reg = requests.post(f"{PINTEREST_API_BASE}/media", headers=headers, json={"media_type": "video"}, timeout=30)
    reg.raise_for_status()
    reg_data = reg.json()
    media_id = reg_data["media_id"]
    upload_url = reg_data["upload_url"]
    upload_params = reg_data.get("upload_parameters") or {}

    # Step 2: upload MP4 to S3
    with video_path.open("rb") as fh:
        up = requests.post(upload_url, data=upload_params, files={"file": (video_path.name, fh, "video/mp4")}, timeout=180)
        up.raise_for_status()

    # Step 3: poll status
    for _ in range(30):
        st = requests.get(f"{PINTEREST_API_BASE}/media/{media_id}", headers=headers, timeout=20)
        st.raise_for_status()
        status = st.json().get("status")
        if status == "succeeded":
            break
        if status == "failed":
            raise RuntimeError(f"Pinterest media processing failed: {st.text[:200]}")
        time.sleep(5)

    # Step 4: create Pin
    pin_payload = {
        "board_id": board_id,
        "title": title[:100],
        "description": description[:500],
        "link": link,
        "media_source": {
            "source_type": "video_id",
            "media_id": media_id,
            "cover_image_key_frame_time": 1,
        },
    }
    pin_r = requests.post(f"{PINTEREST_API_BASE}/pins", headers=headers, json=pin_payload, timeout=30)
    pin_r.raise_for_status()
    res = pin_r.json()
    print(f"[publisher] Pinterest API v5 Video Pin published! pin_id={res.get('id')}")
    return res


def trigger_make_webhook(product: dict[str, Any], script: dict[str, Any], link: str) -> bool:
    if not MAKE_WEBHOOK_URL:
        return False
    try:
        r = requests.post(
            MAKE_WEBHOOK_URL,
            json={
                "title": script["pin_title"],
                "description": script["pin_description"],
                "link": link,
                "board": product.get("board") or "Daily Smart Finds",
                "category": product.get("category") or "Viral Finds",
            },
            timeout=25,
        )
        r.raise_for_status()
        print("[publisher] Make.com webhook triggered successfully!")
        return True
    except Exception as exc:
        print(f"[publisher] Make.com webhook error: {exc}")
        return False


def send_english_pin_to_telegram(
    product: dict[str, Any],
    script: dict[str, Any],
    video_path: Path,
    *,
    published_via_api: bool = False,
) -> bool:
    if not TELEGRAM_BOT_TOKEN or not TELEGRAM_CHAT_ID or not video_path.exists():
        return False

    base_url = f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}"
    aff_url = str(product.get("affiliate_url") or "").strip()
    if not aff_url or "PASTE_YOUR" in aff_url:
        aff_url = SITE_BASE_URL

    src_label = product.get("_video_source_label") or "English 9:16 Video"
    board = product.get("board") or "Daily Smart Finds"
    status_line = "✅ Já publicado automaticamente no Pinterest API v5!" if published_via_api else "📌 Pronto para postar/agendar no Pinterest EUA:"

    summary_caption = (
        f"🇺🇸 {BRAND_NAME} (Amazon US + Pinterest)\n"
        f"📦 {product.get('title', '')[:110]}\n"
        f"💵 {script['price_badge']} | ★ {script['rating_text']} ({script['reviews_text']})\n"
        f"🎥 {src_label}\n"
        f"📂 Board sugerido: {board}\n"
        f"{status_line}"
    )

    # 1. Send MP4 with 3x retry
    last_exc: Exception | None = None
    for attempt in range(1, 4):
        try:
            with video_path.open("rb") as fh:
                r = requests.post(
                    f"{base_url}/sendVideo",
                    data={"chat_id": TELEGRAM_CHAT_ID, "caption": summary_caption[:1024], "supports_streaming": "true"},
                    files={"video": (video_path.name, fh, "video/mp4")},
                    timeout=150,
                )
                r.raise_for_status()
            last_exc = None
            break
        except Exception as exc:
            last_exc = exc
            if attempt < 3:
                time.sleep(4 * attempt)
    if last_exc:
        raise last_exc

    # 2. Copy-paste English Pinterest Title
    for msg in (
        f"TITLE (copiar):\n{script['pin_title']}",
        f"DESCRIPTION (copiar):\n{script['pin_description']}",
        aff_url,
    ):
        requests.post(
            f"{base_url}/sendMessage",
            json={"chat_id": TELEGRAM_CHAT_ID, "text": msg, "disable_web_page_preview": True},
            timeout=25,
        ).raise_for_status()

    print("[publisher] English Pin MP4 + Title + SEO Description + Link sent to Telegram!")
    return True


def save_pin_assets_to_docs(product: dict[str, Any], pin_paths: list[Path], hero_scene: Image.Image | None = None) -> list[str]:
    """Saves generated static pins (and clean storefront thumbnail) into docs/pins/ so GitHub Pages serves them via HTTPS."""
    import re, shutil
    from config import DOCS_DIR

    pins_dir = DOCS_DIR / "pins"
    pins_dir.mkdir(parents=True, exist_ok=True)
    pid = re.sub(r"[^a-zA-Z0-9_-]", "", str(product.get("id") or "find"))

    if hero_scene is not None:
        thumb_path = pins_dir / f"thumb_{pid}.jpg"
        im = hero_scene.convert("RGB")
        im.thumbnail((800, 800), Image.Resampling.LANCZOS)
        im.save(thumb_path, format="JPEG", quality=88, optimize=True)
        product["image_url"] = f"./pins/thumb_{pid}.jpg"

    public_urls: list[str] = []
    for p in pin_paths:
        dst = pins_dir / p.name
        shutil.copy2(p, dst)
        public_urls.append(f"{SITE_BASE_URL}/pins/{p.name}")
    return public_urls


def publish_image_pin_api_v5(
    image_url: str,
    *,
    title: str,
    description: str,
    link: str,
    board_id: str = PINTEREST_BOARD_ID,
) -> dict[str, Any] | None:
    """Single-step Pinterest API v5 Static Image Pin creation (requires Standard Access for public pins)."""
    if not PINTEREST_ACCESS_TOKEN or not board_id:
        return None
    headers = {"Authorization": f"Bearer {PINTEREST_ACCESS_TOKEN}", "Content-Type": "application/json"}
    payload = {
        "board_id": board_id,
        "title": title[:100],
        "description": description[:500],
        "link": link,
        "media_source": {"source_type": "image_url", "url": image_url},
    }
    r = requests.post(f"{PINTEREST_API_BASE}/pins", headers=headers, json=payload, timeout=30)
    r.raise_for_status()
    res = r.json()
    print(f"[publisher] Pinterest API v5 Static Pin published! pin_id={res.get('id')}")
    return res


def send_static_pins_to_telegram(
    product: dict[str, Any],
    script: dict[str, Any],
    pin_paths: list[Path],
    *,
    published_via_api: bool = False,
) -> bool:
    """Sends all 3 clean 1000x1500 Static Pins + unique Title/Description per Pin + affiliate link to Telegram."""
    if not TELEGRAM_BOT_TOKEN or not TELEGRAM_CHAT_ID or not pin_paths:
        return False

    base_url = f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}"
    aff_url = str(product.get("affiliate_url") or "").strip()
    if not aff_url or "PASTE_YOUR" in aff_url:
        aff_url = SITE_BASE_URL

    board = product.get("board") or "Daily Smart Finds"
    variants = script.get("pin_variants") or []
    status_line = "✅ Publicados via Pinterest API v5!" if published_via_api else "📌 3 Pins Estáticos (1000×1500) prontos — poste/agende 1 a cada 2 dias!"

    header_msg = (
        f"🇺🇸 {BRAND_NAME} — Kit 3 Pins Estáticos (Alto CTR)\n"
        f"📦 {product.get('title', '')[:110]}\n"
        f"💵 {script['price_badge']} | ★ {script['rating_text']} ({script['reviews_text']})\n"
        f"📂 Pasta (Board): {board}\n"
        f"🔗 Link: {aff_url}\n"
        f"{status_line}"
    )
    requests.post(
        f"{base_url}/sendMessage",
        json={"chat_id": TELEGRAM_CHAT_ID, "text": header_msg, "disable_web_page_preview": True},
        timeout=25,
    ).raise_for_status()

    for idx, p_path in enumerate(pin_paths, start=1):
        v = variants[idx - 1] if idx - 1 < len(variants) else {"pin_title": script["pin_title"], "pin_description": script["pin_description"]}
        cap = (
            f"🖼️ Pin #{idx}/3 — Pasta: {board}\n\n"
            f"TITLE:\n{v['pin_title']}\n\n"
            f"DESCRIPTION:\n{v['pin_description']}"
        )
        last_exc: Exception | None = None
        for attempt in range(1, 4):
            try:
                with p_path.open("rb") as fh:
                    r = requests.post(
                        f"{base_url}/sendPhoto",
                        data={"chat_id": TELEGRAM_CHAT_ID, "caption": cap[:1024]},
                        files={"photo": (p_path.name, fh, "image/jpeg")},
                        timeout=90,
                    )
                    r.raise_for_status()
                last_exc = None
                break
            except Exception as exc:
                last_exc = exc
                if attempt < 3:
                    time.sleep(3 * attempt)
        if last_exc:
            raise last_exc

    # Isolated link for 1-tap copy on mobile
    requests.post(
        f"{base_url}/sendMessage",
        json={"chat_id": TELEGRAM_CHAT_ID, "text": aff_url, "disable_web_page_preview": True},
        timeout=25,
    ).raise_for_status()
    print(f"[publisher] Sent {len(pin_paths)} clean Static Pins + unique SEO copies + affiliate link to Telegram!")
    return True
