"""Orchestrator for Daily Smart Finds (Amazon US + Pinterest — 3 Clean Static Pins + Optional Video)."""

from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone
from typing import Any

from config import QUEUE_PATH, SITE_BASE_URL, VIDEOS_PER_RUN
from media_en import generate_product_scenes
from pin_designer_en import create_static_pins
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


def run_pipeline(count: int = 1, demo_mode: bool = False, mode: str = "static") -> int:
    queue = load_queue()
    if demo_mode:
        targets = [queue[0]] if queue else [{
            "id": "demo-us-001",
            "title": "Electric Spin Scrubber Cordless Cleaning Brush 7 Replaceable Heads",
            "short_name": "Cordless Spin Scrubber",
            "category": "Home & Cleaning",
            "price_usd": 35.99,
            "rating": 4.7,
            "reviews_count": 12400,
            "affiliate_url": SITE_BASE_URL,
            "board": "Viral Home & Cleaning Finds",
            "status": "demo",
        }]
    else:
        targets = [
            item for item in queue
            if item.get("status") == "pending"
            and str(item.get("affiliate_url") or "").startswith("http")
            and "PASTE_YOUR" not in str(item.get("affiliate_url") or "")
        ][:count]

    if not targets:
        print("[main] No pending products with real Amazon affiliate links in data/products_queue.json yet.")
        return 0

    for prod in targets:
        print(f"\n[main] Processing US Find ({mode} mode): {prod['title']} (${prod.get('price_usd', 0):.2f})")
        script = create_english_script(prod)
        dest_link = str(prod.get("affiliate_url") or SITE_BASE_URL).strip()
        if "PASTE_YOUR" in dest_link:
            dest_link = SITE_BASE_URL

        api_published = False

        # A. 3 Clean High-CTR Static Pins (1000x1500, 2:3)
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

        # B. Optional 9:16 Video Pin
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

    return 0


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", line_buffering=True)
    parser = argparse.ArgumentParser(description="Daily Smart Finds — Amazon US + Pinterest Bot")
    parser.add_argument("--count", type=int, default=VIDEOS_PER_RUN)
    parser.add_argument("--mode", choices=["static", "video", "both"], default="static")
    parser.add_argument("--demo", action="store_true")
    args = parser.parse_args()
    return run_pipeline(count=args.count, demo_mode=args.demo, mode=args.mode)


if __name__ == "__main__":
    sys.exit(main())
