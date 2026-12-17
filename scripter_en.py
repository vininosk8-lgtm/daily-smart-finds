"""US English viral script & Pinterest SEO generator (11-14s high-retention copy + FTC compliance)."""

from __future__ import annotations

import json
import random
import re
from typing import Any

import requests

from config import GEMINI_API_KEY, GEMINI_FALLBACK_MODELS

HOOK_FRAMEWORKS = [
    ("pain_interrupt", "Pain Interrupt: open by calling out a frustrating daily chore this product fixes instantly (e.g. 'Stop scrubbing on your hands and knees...')"),
    ("price_shock", "Value Shock: contrast how expensive this looks with its affordable Amazon price (e.g. 'I thought this was eighty bucks, turns out...')"),
    ("social_proof", "Viral Curiosity: open with why thousands of Amazon shoppers are obsessed with this find"),
    ("skeptic_flip", "Skeptic Flip: admit you thought it was just hype until you saw how fast it actually works"),
    ("secret_hack", "Smart Upgrade: frame it as the tiny everyday upgrade that saves time every single week"),
]


def _format_price_spoken(price: float) -> str:
    if price <= 0:
        return "an affordable Amazon find"
    dollars = int(price)
    cents = int(round((price - dollars) * 100))
    if cents >= 80:
        return f"under {dollars + 1} bucks"
    return f"around {dollars} bucks"


def _format_price_badge(price: float) -> str:
    if price <= 0:
        return "On Amazon"
    return f"${price:,.2f}"


def _format_reviews_short(reviews: int) -> str:
    if reviews >= 1000:
        return f"{reviews // 1000}K+ reviews"
    if reviews > 0:
        return f"{reviews}+ reviews"
    return "Top Rated"


def _format_reviews_spoken(reviews: int, rating: float) -> str:
    if reviews >= 1000:
        return f"over {reviews // 1000} thousand reviews and a {rating:.1f} star rating"
    return f"a {rating:.1f} star rating on Amazon"


def _sanitize_narration(text: str) -> str:
    cleaned = re.sub(
        r"\b(?:about\s+|around\s+)?\d+(?:\.\d+)?\s*(?:cm|mm|inches?|in\.|centimeters?)\b",
        "",
        text,
        flags=re.IGNORECASE,
    )
    cleaned = re.sub(r"\s+([,.;!?])", r"\1", cleaned)
    cleaned = re.sub(r"\s{2,}", " ", cleaned).strip()
    return cleaned


def create_english_script(product: dict[str, Any]) -> dict[str, Any]:
    title = str(product.get("title") or "Viral Amazon Find").strip()
    short_name = str(product.get("short_name") or " ".join(title.split()[:4])).strip()
    category = str(product.get("category") or "Home Finds").strip()
    price = float(product.get("price_usd") or 0.0)
    rating = float(product.get("rating") or 4.7)
    reviews = int(product.get("reviews_count") or 0)

    price_spoken = _format_price_spoken(price)
    price_badge = _format_price_badge(price)
    reviews_spoken = _format_reviews_spoken(reviews, rating)
    reviews_badge = _format_reviews_short(reviews)
    chosen_style, chosen_desc = random.choice(HOOK_FRAMEWORKS)

    result: dict[str, Any] | None = None
    if GEMINI_API_KEY:
        prompt = f"""You are a top US short-form video creator making authentic, conversational Pinterest Video Pins for Amazon US finds (brand: Daily Smart Finds).
Create a punchy, natural American English script (target duration: 11–14 seconds, 28–38 words MAX) that sounds like a real friend recommending a clever find — NOT a cheesy TV commercial.

PRODUCT DATA:
- Official Name: {title}
- Short Name: {short_name}
- Category: {category}
- Price: {price_badge} (spoken naturally: "{price_spoken}")
- Social Proof: {reviews_spoken}
- Hook Angle: {chosen_style} — {chosen_desc}

STRICT RULES:
1. FIDELITY: Only describe what this product genuinely does. Never invent features.
2. NATURAL US SPEECH (28–38 words MAX):
   - NO dimensions/inches/cm in narration.
   - NO exact cents ("thirty-five dollars and ninety-nine cents"); use "{price_spoken}".
   - End with a natural CTA pointing to the Pin link (e.g. "It's {price_spoken} on Amazon — tap the link on this Pin to check it out!").
3. THREE-LAYER HOOK ALIGNMENT: "hook_overlay_lines" (2 crisp lines, max 20 chars each) must match the opening line so muted viewers stop scrolling.
4. PINTEREST SEO METADATA:
   - "pin_title": searchable US Pinterest title (45–85 chars, strong buyer keywords).
   - "pin_description": 2–3 natural sentences with US search keywords + MUST end with "#ad #amazonfinds" and 2 niche hashtags (total <= 380 chars).
   - "summary": 1-sentence clean card summary (<= 110 chars) for our storefront page.
5. "scene_prompts": 3 candid iPhone-style vertical photo prompts set in a real American home/garage/bathroom matching the product category (Scene 1: product actively solving the problem; Scene 2: close-up tactile detail; Scene 3: clean organized result). Natural daylight, candid UGC look. Never use words like "studio", "4K", "photorealistic", "cinematic", or negative phrases.

RETURN VALID JSON ONLY (no markdown fences):
{{
  "hook_style": "{chosen_style}",
  "hook_banner": "SHORT TOP TAG (<=20 chars)",
  "hook_overlay_lines": ["Line 1 (<=20 chars)", "Line 2 (<=20 chars)"],
  "narration": "Natural spoken English script (28-38 words).",
  "pin_title": "Searchable Pinterest title",
  "pin_description": "SEO description ending with #ad #amazonfinds #nichetag",
  "summary": "Clean 1-sentence summary for storefront card.",
  "scene_prompts": ["Scene 1 prompt", "Scene 2 prompt", "Scene 3 prompt"]
}}"""

        for model in dict.fromkeys(GEMINI_FALLBACK_MODELS):
            try:
                resp = requests.post(
                    f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={GEMINI_API_KEY}",
                    json={
                        "contents": [{"parts": [{"text": prompt}]}],
                        "generationConfig": {
                            "temperature": 0.75,
                            "responseMimeType": "application/json",
                        },
                    },
                    timeout=35,
                )
                if resp.status_code != 200:
                    continue
                txt = resp.json()["candidates"][0]["content"]["parts"][0]["text"]
                txt = re.sub(r"^```(?:json)?|```$", "", txt.strip(), flags=re.MULTILINE).strip()
                parsed = json.loads(txt)
                if parsed.get("narration") and parsed.get("pin_title"):
                    result = parsed
                    break
            except Exception as exc:
                print(f"[scripter_en] Gemini warning ({model}): {exc}")

    if not result:
        result = {
            "hook_style": chosen_style,
            "hook_banner": "AMAZON VIRAL FIND",
            "hook_overlay_lines": ["Still doing this", "the hard way?"],
            "narration": (
                f"Stop wasting time when this {short_name} gets it done in seconds. "
                f"It already has {reviews_spoken}, and it is {price_spoken} on Amazon. "
                f"Tap the link on this Pin to check it out."
            ),
            "pin_title": f"{short_name} — Practical Amazon Find Worth Checking Out",
            "pin_description": (
                f"Looking for a clever everyday upgrade? This {short_name} is one of our favorite practical picks "
                f"with {reviews_spoken}. Tap to see current pricing and reviews on Amazon. #ad #amazonfinds #smartfinds"
            ),
            "summary": f"High-rated {short_name} with {reviews_badge} on Amazon US.",
            "scene_prompts": [
                f"Candid vertical iPhone photo of {title} being used in a real sunlit American home, realistic scale, natural window light",
                f"Close-up vertical iPhone photo of hands demonstrating {short_name} in real use, crisp everyday details, natural indoor daylight",
                f"Clean tidy American room after using {short_name}, the product resting neatly on the counter, warm morning light",
            ],
        }

    pin_desc = str(result.get("pin_description") or "").strip()
    if "#ad" not in pin_desc.lower():
        pin_desc = f"{pin_desc} #ad #amazonfinds".strip()

    raw_lines = result.get("hook_overlay_lines") or [result.get("hook_banner", "AMAZON FIND")]
    overlay_lines = [str(x).strip()[:22] for x in raw_lines[:2] if str(x).strip()]

    return {
        "hook_style": str(result.get("hook_style") or chosen_style),
        "hook_banner": str(result.get("hook_banner") or "AMAZON FIND").strip()[:22],
        "hook_overlay_lines": overlay_lines,
        "narration": _sanitize_narration(str(result["narration"]).strip()),
        "pin_title": str(result.get("pin_title") or short_name).strip()[:98],
        "pin_description": pin_desc[:460],
        "summary": str(result.get("summary") or f"Popular {short_name} on Amazon US.").strip()[:140],
        "short_name": short_name,
        "price_badge": price_badge,
        "rating_text": f"{rating:.1f}",
        "reviews_text": reviews_badge,
        "scene_prompts": [str(s).strip() for s in (result.get("scene_prompts") or [])[:3] if str(s).strip()],
    }
