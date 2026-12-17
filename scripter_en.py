"""US English Pinterest SEO & conversion copywriter (100% Amazon Associates compliant: #ad first, no static prices, long-tail SEO)."""

from __future__ import annotations

import json
import random
import re
from typing import Any

import requests

from config import GEMINI_API_KEY, GEMINI_FALLBACK_MODELS

HOOK_FRAMEWORKS = [
    ("pain_interrupt", "Pain Interrupt: call out a daily frustration this product solves instantly"),
    ("smart_upgrade", "Smart Upgrade: position as an effortless everyday home/lifestyle upgrade"),
    ("social_proof", "Viral Curiosity: highlight why thousands of Amazon shoppers swear by this find"),
    ("gift_angle", "Gift & Aesthetic Angle: frame as a clever practical gift or aesthetic upgrade"),
]


def _format_reviews_short(reviews: int) -> str:
    if reviews >= 1000:
        return f"{reviews // 1000}K+ reviews"
    if reviews > 0:
        return f"{reviews}+ reviews"
    return "Amazon Bestseller"


def _format_reviews_spoken(reviews: int, rating: float) -> str:
    if reviews >= 1000:
        return f"over {reviews // 1000} thousand reviews and a {rating:.1f} star rating"
    return f"a {rating:.1f} star rating on Amazon"


def _ensure_ad_prefix(desc: str) -> str:
    """Amazon Associates + FTC compliance: #ad MUST appear at the very start BEFORE the 'more' fold!"""
    clean = desc.strip()
    clean = re.sub(r"(?i)(?:^|\s)#ad\b[\s•|-]*", " ", clean).strip()
    clean = re.sub(r"\s{2,}", " ", clean)
    return f"#ad • {clean}"[:460]


def _strip_static_prices(text: str) -> str:
    """Removes hardcoded dollar prices from Pin copy/headlines to stay 100% compliant with Amazon Operating Agreement."""
    cleaned = re.sub(r"(?i)\b(?:under|around|only|just|for)?\s*\$\s*\d+(?:\.\d{1,2})?\b", "on Amazon", text)
    cleaned = re.sub(r"(?i)\b(?:under|around|only|just)\s+\d+\s*(?:bucks|dollars)\b", "on Amazon", cleaned)
    cleaned = re.sub(r"\s{2,}", " ", cleaned).strip()
    return cleaned


def _sanitize_narration(text: str) -> str:
    cleaned = re.sub(
        r"\b(?:about\s+|around\s+)?\d+(?:\.\d+)?\s*(?:cm|mm|inches?|in\.|centimeters?)\b",
        "",
        text,
        flags=re.IGNORECASE,
    )
    cleaned = _strip_static_prices(cleaned)
    cleaned = re.sub(r"\s+([,.;!?])", r"\1", cleaned)
    cleaned = re.sub(r"\s{2,}", " ", cleaned).strip()
    return cleaned


def create_english_script(product: dict[str, Any]) -> dict[str, Any]:
    title = str(product.get("title") or "Viral Amazon Find").strip()
    short_name = str(product.get("short_name") or " ".join(title.split()[:4])).strip()
    category = str(product.get("category") or "Home Finds").strip()
    rating = float(product.get("rating") or 4.6)
    reviews = int(product.get("reviews_count") or 0)

    reviews_spoken = _format_reviews_spoken(reviews, rating)
    reviews_badge = _format_reviews_short(reviews)
    chosen_style, chosen_desc = random.choice(HOOK_FRAMEWORKS)

    # Car/Tools perform 3x better on US Pinterest when positioned as "Practical Gift Ideas for Him / Dad / Husband"
    audience_hint = (
        "Remember: ~70% of US Pinterest shoppers are women. Position Car & Tools items strongly as practical 'gift ideas for him / husband / dad' AND smart car emergency must-haves!"
        if "car" in category.lower() or "tool" in category.lower()
        else "Use real long-tail US Pinterest search phrases women type (e.g., 'small kitchen organization must haves', 'cozy home aesthetic finds', 'travel beauty essentials', 'amazon home upgrades')."
    )

    result: dict[str, Any] | None = None
    if GEMINI_API_KEY:
        prompt = f"""You are a senior US Pinterest SEO & Amazon Associates strategist creating 100% compliant, high-CTR editorial Pins (brand: Daily Smart Finds).

PRODUCT DATA:
- Official Name: {title}
- Short Name: {short_name}
- Category: {category}
- Social Proof: {reviews_spoken} ({reviews_badge})
- Audience SEO Guidance: {audience_hint}

CRITICAL AMAZON & PINTEREST COMPLIANCE RULES:
1. NEVER mention any specific dollar price (NO "$24.99", NO "under 25 bucks") — Amazon Associates forbids static prices! Use curiosity phrasing like "Check today's price on Amazon" or "Budget-friendly Amazon find".
2. EVERY "pin_description" MUST start with "#ad • " right at the very beginning (before any fold!), use natural long-tail US Pinterest search keywords, and end with 2-3 niche hashtags.
3. "pin_variants": Create EXACTLY 3 DISTINCT angles for this product (so we can space them days apart as Fresh Pins):
   - Variant 1: Practical problem-solver / time-saver angle
   - Variant 2: Social proof / viral favorite angle
   - Variant 3: Aesthetic upgrade / gift idea angle
   Each variant has:
   - "image_headline": crisp editorial image headline (5 to 9 words MAX, NO dollar amounts, NO emojis, NO hashtags)
   - "pin_title": long-tail searchable US Pinterest title (50–92 chars)
   - "pin_description": starts with "#ad • ", 2 natural SEO sentences + 3 hashtags (<= 380 chars)
4. "scene_prompts": EXACTLY 3 DISTINCT vertical (2:3) authentic sunlit American home/lifestyle photos (warm editorial aesthetic, natural window daylight, realistic scale, clean uncluttered background). NEVER use buzzwords ("4K", "photorealistic", "CGI", "studio") or negative phrases.
5. Also return "why_we_picked_it" (2 short practical bullet strings for our storefront guide article), "summary" (<= 115 chars), and short video fields ("hook_banner", "hook_overlay_lines", "narration" 26-36 words with NO dollar prices).

RETURN VALID JSON ONLY (no markdown fences):
{{
  "hook_style": "{chosen_style}",
  "hook_banner": "AMAZON BESTSELLER",
  "hook_overlay_lines": ["Short line 1", "Short line 2"],
  "narration": "Natural spoken US English script (26-36 words, NO dollar amounts).",
  "summary": "Clean 1-sentence editorial summary.",
  "why_we_picked_it": ["Practical benefit 1", "Practical benefit 2"],
  "pin_variants": [
    {{"image_headline": "...", "pin_title": "...", "pin_description": "#ad • ... #amazonfinds #niche"}},
    {{"image_headline": "...", "pin_title": "...", "pin_description": "#ad • ... #amazonfinds #niche"}},
    {{"image_headline": "...", "pin_title": "...", "pin_description": "#ad • ... #amazonfinds #niche"}}
  ],
  "scene_prompts": ["Scene 1...", "Scene 2...", "Scene 3..."]
}}"""

        for model in dict.fromkeys(GEMINI_FALLBACK_MODELS):
            try:
                resp = requests.post(
                    f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={GEMINI_API_KEY}",
                    json={
                        "contents": [{"parts": [{"text": prompt}]}],
                        "generationConfig": {"temperature": 0.76, "responseMimeType": "application/json"},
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
        result = {
            "hook_style": chosen_style,
            "hook_banner": "AMAZON BESTSELLER",
            "hook_overlay_lines": ["Smart Amazon Find", "Worth Checking Out"],
            "narration": (
                f"Stop doing this the hard way when this {short_name} makes everyday life so much easier. "
                f"It has {reviews_spoken}. Tap the link on this Pin to check today's price on Amazon."
            ),
            "summary": f"Highly rated {short_name} loved by shoppers on Amazon US.",
            "why_we_picked_it": [
                f"Practical everyday upgrade with {reviews_spoken}",
                "Compact, easy to use, and consistently popular with Amazon buyers",
            ],
            "pin_variants": [
                {
                    "image_headline": f"The {short_name} That Simplifies Your Routine",
                    "pin_title": f"{short_name} — Clever Amazon Must-Have for Everyday Organization",
                    "pin_description": f"#ad • Looking for practical Amazon finds that actually save time? This {short_name} has {reviews_spoken}. Tap to check current details on Amazon. #amazonfinds #homehacks #smartfinds",
                },
                {
                    "image_headline": f"Why Shoppers Swear By This {short_name}",
                    "pin_title": f"Viral {short_name} on Amazon — Honest Curated Pick",
                    "pin_description": f"#ad • Curious why this {short_name} keeps trending on Amazon? Tap to read verified reviews and check today's availability. #amazonfinds #viralfinds #amazonmusthaves",
                },
                {
                    "image_headline": f"A Clever {category} Upgrade Worth Owning",
                    "pin_title": f"Best {category} Finds: {short_name} Gift & Home Idea",
                    "pin_description": f"#ad • Save this clever {short_name} to your wish list or gift board! A thoughtful, practical Amazon find for everyday use. #amazonfinds #giftideas #aestheticfinds",
                },
            ],
            "scene_prompts": [
                f"Bright sunlit candid vertical photo of {title} placed neatly in a clean modern American home, warm morning window light, realistic physical scale, uncluttered lifestyle magazine aesthetic",
                f"Crisp close-up vertical lifestyle photo showing {short_name} in real practical use on a clean surface, soft natural daylight, authentic home details",
                f"Minimalist aesthetic vertical photo of an organized American space featuring {short_name} styled cleanly on a wood countertop, warm cozy daylight",
            ],
        }

    clean_variants: list[dict[str, str]] = []
    for v in (result.get("pin_variants") or [])[:3]:
        clean_variants.append({
            "image_headline": _strip_static_prices(str(v.get("image_headline") or short_name).strip())[:64],
            "pin_title": _strip_static_prices(str(v.get("pin_title") or short_name).strip())[:98],
            "pin_description": _ensure_ad_prefix(_strip_static_prices(str(v.get("pin_description") or ""))),
        })

    first_v = clean_variants[0]
    raw_lines = result.get("hook_overlay_lines") or [result.get("hook_banner", "AMAZON FIND")]
    overlay_lines = [_strip_static_prices(str(x).strip())[:22] for x in raw_lines[:2] if str(x).strip()]

    return {
        "hook_style": str(result.get("hook_style") or chosen_style),
        "hook_banner": str(result.get("hook_banner") or "AMAZON FIND").strip()[:22],
        "hook_overlay_lines": overlay_lines,
        "narration": _sanitize_narration(str(result.get("narration") or "").strip()),
        "pin_title": first_v["pin_title"],
        "pin_description": first_v["pin_description"],
        "pin_variants": clean_variants,
        "summary": _strip_static_prices(str(result.get("summary") or f"Popular {short_name} on Amazon US.").strip())[:140],
        "why_we_picked_it": [str(b).strip()[:120] for b in (result.get("why_we_picked_it") or [])[:3] if str(b).strip()],
        "short_name": short_name,
        "price_badge": "Check on Amazon",  # Always compliant: never hardcode static Amazon prices!
        "rating_text": f"{rating:.1f}",
        "reviews_text": reviews_badge,
        "scene_prompts": [str(s).strip() for s in (result.get("scene_prompts") or [])[:3] if str(s).strip()],
    }
