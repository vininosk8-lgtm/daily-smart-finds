"""Centralized configuration for Daily Smart Finds (Amazon US + Pinterest English Bot)."""

from __future__ import annotations

import os
from pathlib import Path
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / ".env")

DATA_DIR = BASE_DIR / "data"
DOCS_DIR = BASE_DIR / "docs"
OUTPUT_DIR = BASE_DIR / "output"
QUEUE_PATH = DATA_DIR / "products_queue.json"
STOREFRONT_JSON = DOCS_DIR / "products.json"

for _d in (DATA_DIR, DOCS_DIR, OUTPUT_DIR):
    _d.mkdir(parents=True, exist_ok=True)

BRAND_NAME = os.getenv("BRAND_NAME", "Daily Smart Finds").strip()
SITE_BASE_URL = os.getenv("SITE_BASE_URL", "https://vininosk8-lgtm.github.io/daily-smart-finds").strip().rstrip("/")

# Google AI Studio (Gemini Vision + US English Studio TTS — Free Tier)
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "").strip()
GEMINI_FALLBACK_MODELS = [
    os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite").strip(),
    "gemini-3.5-flash-lite",
    "gemini-3.1-flash-lite",
    "gemini-flash-lite-latest",
]
GEMINI_TTS_ENABLED = os.getenv("GEMINI_TTS_ENABLED", "true").lower() == "true"
GEMINI_TTS_MODEL = os.getenv("GEMINI_TTS_MODEL", "gemini-3.8-flash-tts").strip()
GEMINI_TTS_VOICE = os.getenv("GEMINI_TTS_VOICE", "Aoede").strip()
EDGE_TTS_VOICE = os.getenv("EDGE_TTS_VOICE", "en-US-AvaMultilingualNeural").strip()

# Agnes AI (Free $0 Image 2.5 Flash 9:16)
AGNES_API_KEY = os.getenv("AGNES_API_KEY", "").strip()
AGNES_BASE_URL = os.getenv("AGNES_BASE_URL", "https://apihub.agnes-ai.com/v1").strip()
AGNES_IMAGE_MODEL = os.getenv("AGNES_IMAGE_MODEL", "agnes-image-2.5-flash").strip()

# Cloudflare Workers AI (Free fallback FLUX.2)
CLOUDFLARE_ACCOUNT_ID = os.getenv("CLOUDFLARE_ACCOUNT_ID", "").strip()
CLOUDFLARE_API_TOKEN = os.getenv("CLOUDFLARE_API_TOKEN", "").strip()
CLOUDFLARE_IMAGE_MODEL = os.getenv("CLOUDFLARE_IMAGE_MODEL", "@cf/black-forest-labs/flux-2-klein-9b").strip()

# Free Hugging Face ZeroGPU Wan 2.2 14B Image-to-Video
HF_WAN_I2V_ENABLED = os.getenv("HF_WAN_I2V_ENABLED", "true").lower() == "true"
HF_TOKEN = os.getenv("HF_TOKEN", "").strip()

# Pinterest API v5 (Free — set once Standard Access is approved)
PINTEREST_ACCESS_TOKEN = os.getenv("PINTEREST_ACCESS_TOKEN", "").strip()
PINTEREST_BOARD_ID = os.getenv("PINTEREST_BOARD_ID", "").strip()
PINTEREST_API_BASE = os.getenv("PINTEREST_API_BASE", "https://api.pinterest.com/v5").strip().rstrip("/")

# Optional Free Make.com Webhook for auto-publishing to Pinterest without waiting for API approval
MAKE_WEBHOOK_URL = os.getenv("MAKE_WEBHOOK_URL", "").strip()

# Telegram Delivery
TELEGRAM_BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN", "").strip()
TELEGRAM_CHAT_ID = os.getenv("TELEGRAM_CHAT_ID", "").strip()

VIDEOS_PER_RUN = int(os.getenv("VIDEOS_PER_RUN", "1"))
