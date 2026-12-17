"""US English Pinterest SEO & conversion copywriter (3 unique Pin variants per product + video script)."""

from __future__ import annotations

import json
import random
import re
from typing import Any

import requests

from config import GEMINI_API_KEY, GEMINI_FALLBACK_MODELS

HOOK_FRAMEWORKS = [
    ("pain_interrupt", "Pain Interrupt: call out a daily frustration this product fixes immediately"),
    ("price_shock", "Value Shock: contrast high perceived value with the affordable Amazon price"),
    ("social_proof", "Viral Curiosity: highlight why thousands of Amazon shoppers love this find"),
    ("skeptic_flip", "Skeptic Flip: admit you thought it was hype until seeing how well it works"),
    ("secret_hack", "Smart Upgrade: frame it as the clever everyday upgrade worth owning"),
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
        prompt = f"""You are a senior US Pinterest affiliate strategist & editorial designer creating clean, high-converting Pinterest Pins for Amazon US finds (brand: Daily Smart Finds).

PRODUCT DATA:
- Official Name: {title}
- Short Name: {short_name}
- Category: {category}
- Price: {price_badge} (natural speech: "{price_spoken}")
- Social Proof: {reviews_spoken} ({reviews_badge})
- Hook Angle: {chosen_style} — {chosen_desc}

CREATE:
1. "pin_variants": EXACTLY 3 DISTINCT Pinterest Pin copy angles for this SAME product (so we can post 3 fresh, non-duplicate Pins!):
   - Variant 1 (Benefit / Problem-Solver angle)
   - Variant 2 (Social Proof / Why Shoppers Love It angle)
   - Variant 3 (Aesthetic / Smart Budget Upgrade angle)
   Each variant MUST have:
   - "image_headline": crisp, clean editorial headline for the image itself (5 to 9 words MAX, NO emojis, NO hashtags, high curiosity/clarity — e.g. "The Kitchen Tool That Cuts Prep Time In Half")
   - "pin_title": searchable US Pinterest SEO title (45–90 chars)
   - "pin_description": 2 natural sentences with US search keywords ending with "#ad #amazonfinds" + 2 niche hashtags (<= 380 chars)
2. "scene_prompts": EXACTLY 3 DISTINCT vertical (2:3) lifestyle photography prompts in a bright, aspirational yet real American home/kitchen/bathroom/garage matching the product:
   - Scene 1: Wide sunlit hero shot of {title} actively placed in a clean, gorgeous American home setting (magazine-worthy natural window light, realistic physical scale).
   - Scene 2: Tactile close-up action shot showing the key feature/detail of {short_name} in real use with crisp natural lighting.
   - Scene 3: Aesthetic organized "after" scene featuring {short_name} neatly styled on a counter/table/shelf in warm morning light.
   - NEVER use buzzwords ("4K", "8K", "photorealistic", "CGI", "studio") or negative phrases ("no text", "no watermark"). Keep backgrounds clean, uncluttered, and Pinterest-aesthetic!
3. Also provide short video fields ("hook_banner", "hook_overlay_lines", "narration" 28-38 words, "summary" <= 110 chars).

RETURN VALID JSON ONLY (no markdown fences):
{{
  "hook_style": "{chosen_style}",
  "hook_banner": "AMAZON VIRAL FIND",
  "hook_overlay_lines": ["Short line 1", "Short line 2"],
  "narration": "Natural spoken US English script (28-38 words).",
  "summary": "Clean 1-sentence storefront summary.",
  "pin_variants": [
    {{"image_headline": "...", "pin_title": "...", "pin_description": "... #ad #amazonfinds #tag"}},
    {{"image_headline": "...", "pin_title": "...", "pin_description": "... #ad #amazonfinds #tag"}},
    {{"image_headline": "...", "pin_title": "...", "pin_description": "... #ad #amazonfinds #tag"}}
  ],
  "scene_prompts": ["Scene 1...", "Scene 2...", "Scene 3..."]
}}"""

        for model in dict.fromkeys(GEMINI_FALLBACK_MODELS):
            try:
                resp = requests.post(
                    f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={GEMINI_API_KEY}",
                    json={
                        "contents": [{"parts": [{"text": prompt}]}],
                        "generationConfig": {"temperature": 0.78, "responseMimeType": "application/json"},
                    },
                    timeout=35,
                )
                if resp.status_code != 200:
                    continue
                txt = resp.json()["candidates"][0]["content"]["parts"][0]["text"]
                txt = re.sub(r"^```(?:json)?|```$", "", txt.strip(), flags=re.MULTILINE).strip()
                parsed = json.loads(txt)
                if parsed.get("pin_variants") and len(parsed["pin_variants"]) >= 3:
                    result = parsed
                    break
            except Exception as exc:
                print(f"[scripter_en] Gemini warning ({model}): {exc}")

    if not result:
        price_str = f"Under ${int(price)+1}" if price > 0 else "Worth Checking Out"
        result = {
            "hook_style": chosen_style,
            "hook_banner": "AMAZON VIRAL FIND",
            "hook_overlay_lines": ["Smart Amazon Find", price_str],
            "narration": (
                f"Stop doing this the hard way when this {short_name} makes it effortless. "
                f"It already has {reviews_spoken}, and it is {price_spoken} on Amazon. "
                f"Tap the link on this Pin to check it out."
            ),
            "summary": f"High-rated {short_name} ({reviews_badge}) on Amazon US.",
            "pin_variants": [
                {
                    "image_headline": f"The {short_name} That Saves Time Every Day",
                    "pin_title": f"{short_name} — Clever Amazon Find for Everyday Convenience",
                    "pin_description": f"Upgrade your daily routine with this practical {short_name}. Rated {rating:.1f} stars with {reviews_badge} on Amazon. #ad #amazonfinds #homehacks",
                },
                {
                    "image_headline": f"Why {reviews_badge} Love This {short_name}",
                    "pin_title": f"Viral {short_name} Review — {reviews_badge} on Amazon",
                    "pin_description": f"Curious why everyone is talking about this {short_name}? Tap to check today's price and real buyer reviews on Amazon. #ad #amazonfinds #viralfinds",
                },
                {
                    "image_headline": f"Clever Amazon Upgrade {price_str}",
                    "pin_title": f"Smart {category} Upgrade: {short_name} ({price_str})",
                    "pin_description": f"Simple, practical, and budget-friendly — this {short_name} is one of our favorite Amazon picks right now. #ad #amazonfinds #smartfinds",
                },
            ],
            "scene_prompts": [
                f"Bright sunlit candid vertical photo of {title} placed neatly in a clean modern American home, warm morning window light, realistic physical scale, uncluttered lifestyle magazine aesthetic",
                f"Crisp close-up vertical lifestyle photo showing {short_name} in real practical use on a clean countertop, soft natural daylight, authentic home details",
                f"Minimalist aesthetic vertical photo of an organized American room featuring {short_name} styled cleanly on a wood surface, warm cozy daylight",
            ],
        }

    clean_variants: list[dict[str, str]] = []
    for v in (result.get("pin_variants") or [])[:3]:
        desc = str(v.get("pin_description") or "").strip()
        if "#ad" not in desc.lower():
            desc = f"{desc} #ad #amazonfinds".strip()
        clean_variants.append({
            "image_headline": str(v.get("image_headline") or short_name).strip()[:64],
            "pin_title": str(v.get("pin_title") or short_name).strip()[:98],
            "pin_description": desc[:460],
        })

    first_v = clean_variants[0]
    raw_lines = result.get("hook_overlay_lines") or [result.get("hook_banner", "AMAZON FIND")]
    overlay_lines = [str(x).strip()[:22] for x in raw_lines[:2] if str(x).strip()]

    return {
        "hook_style": str(result.get("hook_style") or chosen_style),
        "hook_banner": str(result.get("hook_banner") or "AMAZON FIND").strip()[:22],
        "hook_overlay_lines": overlay_lines,
        "narration": _sanitize_narration(str(result.get("narration") or "").strip()),
        "pin_title": first_v["pin_title"],
        "pin_description": first_v["pin_description"],
        "pin_variants": clean_variants,
        "summary": str(result.get("summary") or f"Popular {short_name} on Amazon US.").strip()[:140],
        "short_name": short_name,
        "price_badge": price_badge,
        "rating_text": f"{rating:.1f}",
        "reviews_text": reviews_badge,
        "scene_prompts": [str(s).strip() for s in (result.get("scene_prompts") or [])[:3] if str(s).strip()],
    }
