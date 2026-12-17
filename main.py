"""Orchestrator for Daily Smart Finds (Amazon US + Pinterest — 3 Compliant Static Pins + Auto Listicle Guides)."""

from __future__ import annotations

import argparse
import json
import shutil
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import requests
from PIL import Image

from config import DOCS_DIR, QUEUE_PATH, SITE_BASE_URL, TELEGRAM_BOT_TOKEN, TELEGRAM_CHAT_ID, VIDEOS_PER_RUN
from listicle_builder import build_all_listicle_guides
from media_en import generate_agnes_scene, generate_product_scenes
from pin_designer_en import create_listicle_pin, create_static_pins
from pinterest_publisher import (
    publish_image_pin_api_v5,
    publish_video_pin_api_v5,
    save_pin_assets_to_docs,
    send_english_pin_to_telegram,
    send_static_pins_to_telegram,
    trigger_make_webhook,
    update_storefront_catalog,
)
from scripter_en import create_english_script
from video_maker_en import create_english_video


def load_queue() -> list[dict[str, Any]]:
    if not QUEUE_PATH.exists():
        return []
    return json.loads(QUEUE_PATH.read_text(encoding="utf-8"))


def save_queue(items: list[dict[str, Any]]) -> None:
    QUEUE_PATH.write_text(json.dumps(items, indent=2, ensure_ascii=False), encoding="utf-8")


def _send_listicle_pin_to_telegram(guide: dict[str, Any], pin_path: Path) -> None:
    if not TELEGRAM_BOT_TOKEN or not TELEGRAM_CHAT_ID or not pin_path.exists():
        return
    base_url = f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}"
    cap = (
        f"🔥 PIN DE LISTA (ALTÍSSIMO CTR — aponta pro SEU site verificado!)\n"
        f"📂 Pasta (Board): {guide['board']}\n"
        f"📄 Guia com {guide['item_count']} produtos da Amazon (cookie 24h!)\n\n"
        f"TITLE:\n{guide['pin_title']}\n\n"
        f"DESCRIPTION:\n{guide['pin_description']}"
    )
    with pin_path.open("rb") as fh:
        requests.post(
            f"{base_url}/sendPhoto",
            data={"chat_id": TELEGRAM_CHAT_ID, "caption": cap[:1024]},
            files={"photo": (pin_path.name, fh, "image/jpeg")},
            timeout=90,
        ).raise_for_status()
    requests.post(
        f"{base_url}/sendMessage",
        json={"chat_id": TELEGRAM_CHAT_ID, "text": guide["url"], "disable_web_page_preview": True},
        timeout=25,
    ).raise_for_status()
    print(f"[main] Listicle Pin sent to Telegram -> {guide['url']}")


def generate_listicle_pin_for_guide(slug: str = "kitchen-upgrades") -> int:
    guides = build_all_listicle_guides()
    target = next((g for g in guides if g["slug"] == slug), guides[0] if guides else None)
    if not target:
        print("[main] No guide available to generate Listicle Pin.")
        return 0

    # Gather up to 4 clean editorial photos (reuse existing thumbs or generate sunlit collage hero via Agnes)
    hero_imgs: list[Image.Image] = []
    for item in target["items"][:4]:
        rel = str(item.get("image_url") or "")
        if rel.startswith("./"):
            local_p = DOCS_DIR / rel[2:]
            if local_p.exists():
                hero_imgs.append(Image.open(local_p).convert("RGB"))

    if len(hero_imgs) < 2:
        prompt = (
            f"Warm sunlit editorial overhead lifestyle photo of curated {target['category']} essentials neatly arranged "
            f"on a bright marble and natural wood surface in an aesthetic modern American home, morning window light, clean uncluttered composition"
        )
        im = generate_agnes_scene(prompt, ratio="2:3")
        if im:
            hero_imgs.insert(0, im)

    pin_path = create_listicle_pin(
        slug=target["slug"],
        eyebrow=f"{target['item_count']} Curated Amazon Picks",
        headline=target["headline"],
        subtitle=target["subtitle"],
        hero_images=hero_imgs,
    )
    pins_dir = DOCS_DIR / "pins"
    pins_dir.mkdir(parents=True, exist_ok=True)
    shutil.copy2(pin_path, pins_dir / pin_path.name)
    _send_listicle_pin_to_telegram(target, pin_path)
    return 0


def run_pipeline(count: int = 1, demo_mode: bool = False, mode: str = "static") -> int:
    queue = load_queue()
    if demo_mode:
        targets = [queue[0]] if queue else []
    else:
        targets = [
            item for item in queue
            if item.get("status") == "pending"
            and str(item.get("affiliate_url") or "").startswith("http")
            and "PASTE_YOUR" not in str(item.get("affiliate_url") or "")
        ][:count]

    if not targets:
        print("[main] No pending products in queue; refreshing listicle guides only.")
        build_all_listicle_guides()
        return 0

    for prod in targets:
        print(f"\n[main] Processing US Find ({mode} mode): {prod['title']}")
        script = create_english_script(prod)
        dest_link = str(prod.get("affiliate_url") or SITE_BASE_URL).strip()
        if "PASTE_YOUR" in dest_link:
            dest_link = SITE_BASE_URL

        api_published = False

        if mode in ("static", "both"):
            scenes = generate_product_scenes(prod, script.get("scene_prompts") or [], ratio="2:3")
            pin_paths = create_static_pins(prod, script, scenes)
            public_urls = save_pin_assets_to_docs(prod, pin_paths, hero_scene=scenes[0] if scenes else None)

            if not demo_mode:
                update_storefront_catalog(prod, script)
                variants = script.get("pin_variants") or []
                for idx, pub_url in enumerate(public_urls):
                    v = variants[idx] if idx < len(variants) else {"pin_title": script["pin_title"], "pin_description": script["pin_description"]}
                    try:
                        res = publish_image_pin_api_v5(
                            pub_url,
                            title=v["pin_title"],
                            description=v["pin_description"],
                            link=dest_link,
                        )
                        if res:
                            api_published = True
                    except Exception as exc:
                        print(f"[main] Pinterest API v5 static pin #{idx+1} skipped: {exc}")

            send_static_pins_to_telegram(prod, script, pin_paths, published_via_api=api_published)

        if mode in ("video", "both"):
            video_path = create_english_video(prod, script)
            if not demo_mode and mode == "video":
                update_storefront_catalog(prod, script)
            vid_api = None
            if not demo_mode:
                try:
                    vid_api = publish_video_pin_api_v5(
                        video_path,
                        title=script["pin_title"],
                        description=script["pin_description"],
                        link=dest_link,
                    )
                    if vid_api:
                        api_published = True
                except Exception as exc:
                    print(f"[main] Pinterest API v5 video pin skipped: {exc}")
                if not vid_api:
                    trigger_make_webhook(prod, script, dest_link)
            send_english_pin_to_telegram(prod, script, video_path, published_via_api=bool(vid_api))

        if not demo_mode:
            prod["status"] = "published" if api_published else "delivered"
            prod["processed_at"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
            save_queue(queue)

    # Always refresh all 4 curated Listicle Guide HTML pages after adding new product thumbnails!
    build_all_listicle_guides()
    return 0


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", line_buffering=True)
    parser = argparse.ArgumentParser(description="Daily Smart Finds — Amazon US + Pinterest Bot")
    parser.add_argument("--count", type=int, default=VIDEOS_PER_RUN)
    parser.add_argument("--mode", choices=["static", "video", "both"], default="static")
    parser.add_argument("--demo", action="store_true")
    parser.add_argument("--listicle-slug", type=str, default="", help="Generate & deliver a Listicle Guide Pin for the given slug")
    args = parser.parse_args()
    if args.listicle_slug:
        return generate_listicle_pin_for_guide(args.listicle_slug)
    return run_pipeline(count=args.count, demo_mode=args.demo, mode=args.mode)


if __name__ == "__main__":
    sys.exit(main())
