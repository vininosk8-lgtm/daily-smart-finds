"""Orchestrator for Daily Smart Finds (Amazon US + Pinterest English Video Pipeline)."""

from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from config import QUEUE_PATH, SITE_BASE_URL, VIDEOS_PER_RUN
from pinterest_publisher import (
    publish_video_pin_api_v5,
    send_english_pin_to_telegram,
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


def run_pipeline(count: int = 1, demo_mode: bool = False) -> int:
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
        print("[main] Paste your amzn.to links and set status='pending' to start daily delivery!")
        return 0

    for prod in targets:
        print(f"\n[main] Processing US Find: {prod['title']} (${prod.get('price_usd', 0):.2f})")
        script = create_english_script(prod)
        print(f"[main] Hook: {script['hook_banner']} | Title: {script['pin_title']}")
        print(f"[main] Narration: {script['narration']}")

        video_path = create_english_video(prod, script)
        print(f"[main] Ready 9:16 Video Pin: {video_path}")

        dest_link = str(prod.get("affiliate_url") or SITE_BASE_URL).strip()
        if "PASTE_YOUR" in dest_link:
            dest_link = SITE_BASE_URL

        if not demo_mode:
            update_storefront_catalog(prod, script)

        api_res = None
        if not demo_mode:
            try:
                api_res = publish_video_pin_api_v5(
                    video_path,
                    title=script["pin_title"],
                    description=script["pin_description"],
                    link=dest_link,
                )
            except Exception as exc:
                print(f"[main] Pinterest API v5 publish skipped/failed: {exc}")

            if not api_res:
                trigger_make_webhook(prod, script, dest_link)

        send_english_pin_to_telegram(prod, script, video_path, published_via_api=bool(api_res))

        if not demo_mode:
            prod["status"] = "published" if api_res else "delivered"
            prod["processed_at"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
            save_queue(queue)

    return 0


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", line_buffering=True)
    parser = argparse.ArgumentParser(description="Daily Smart Finds — Amazon US + Pinterest Bot")
    parser.add_argument("--count", type=int, default=VIDEOS_PER_RUN)
    parser.add_argument("--demo", action="store_true", help="Generates and sends 1 live English demo video to Telegram")
    args = parser.parse_args()
    return run_pipeline(count=args.count, demo_mode=args.demo)


if __name__ == "__main__":
    sys.exit(main())
