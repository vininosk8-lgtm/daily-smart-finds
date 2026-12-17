"""Builds rich, FTC-compliant Curated Guide ("Listicle") HTML pages on GitHub Pages for high-CTR Pinterest traffic."""

from __future__ import annotations

import html
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from config import BRAND_NAME, DOCS_DIR, QUEUE_PATH, SITE_BASE_URL, STOREFRONT_JSON

GUIDES_DIR = DOCS_DIR / "guides"
GUIDES_DIR.mkdir(parents=True, exist_ok=True)

GUIDE_DEFINITIONS = [
    {
        "slug": "kitchen-upgrades",
        "category": "Kitchen Gadgets",
        "board": "Smart Kitchen Gadgets",
        "eyebrow": "Smart Kitchen Guide",
        "headline": "Clever Amazon Kitchen Gadgets That Cut Prep Time in Half",
        "subtitle": "Practical, space-saving tools real home cooks swear by",
        "intro": "Tired of spending forever chopping, blending, or watching leftovers go stale? We curated the most practical, high-rated Amazon kitchen upgrades that make weeknight cooking noticeably faster and cleaner.",
        "pin_title": "5 Clever Amazon Kitchen Gadgets That Actually Save Prep Time",
        "pin_description": "#ad • Looking for practical small kitchen organization and cooking gadgets? See our curated guide to the top-rated Amazon kitchen upgrades worth checking out today! #amazonkitchenfinds #kitchenorganization #amazonfinds",
    },
    {
        "slug": "cozy-home-cleaning",
        "category": "Home & Cleaning",
        "board": "Viral Home & Cleaning Finds",
        "eyebrow": "Cozy Home & Cleaning Guide",
        "headline": "Viral Amazon Home & Cleaning Upgrades Worth Checking Out",
        "subtitle": "Cozy aesthetic touches and clever time-saving home essentials",
        "intro": "Small home upgrades make the biggest difference in how your space feels every day. From cozy candle warmers and motion-sensor cabinet lights to reusable pet hair rollers, here are our favorite Amazon home finds right now.",
        "pin_title": "5 Viral Amazon Home & Cleaning Finds for a Cozier, Tidier Home",
        "pin_description": "#ad • Upgrade your space with these aesthetic and practical Amazon home finds! Tap to read our full curated list of cozy home decor and clever cleaning essentials. #amazonhomefinds #cozyhomedecor #cleaninghacks",
    },
    {
        "slug": "beauty-skincare-finds",
        "category": "Beauty & Skincare",
        "board": "Beauty & Skincare Finds",
        "eyebrow": "Beauty & Skincare Guide",
        "headline": "Viral Amazon Beauty & Skincare Essentials Everyone Loves",
        "subtitle": "Travel-ready organizers and fan-favorite glow essentials",
        "intro": "Whether you are upgrading your daily skincare routine or packing smarter for your next trip, these viral Amazon beauty favorites combine aesthetic design with genuine everyday practicality.",
        "pin_title": "Viral Amazon Beauty & Skincare Essentials You'll Actually Use Every Day",
        "pin_description": "#ad • From flat-open travel makeup bags to viral K-beauty skincare and salon blowout brushes — explore our favorite Amazon beauty finds in one clean guide. #amazonbeautyfinds #skincareessentials #travelmakeupbag",
    },
    {
        "slug": "gift-ideas-for-him",
        "category": "Car & Tools",
        "board": "Car Gadgets & Useful Tools",
        "eyebrow": "Practical Gift Ideas for Him",
        "headline": "Clever Car Gadgets & Useful Gift Ideas for Him on Amazon",
        "subtitle": "Smart roadside essentials every driver actually appreciates",
        "intro": "Shopping for a husband, dad, or any driver who already seems to have everything? These practical car gadgets solve real roadside headaches and have tens of thousands of glowing reviews on Amazon.",
        "pin_title": "Practical Gift Ideas for Him: Useful Car Gadgets Every Driver Needs",
        "pin_description": "#ad • Need a genuinely useful gift idea for him, dad, or your husband? Check out our curated list of top-rated Amazon car gadgets and emergency tools. #giftideasforhim #cargadgets #amazonfinds",
    },
]


def _render_guide_html(guide: dict[str, Any], products: list[dict[str, Any]], all_guides: list[dict[str, Any]]) -> str:
    updated = datetime.now(timezone.utc).strftime("%B %d, %Y")
    title = html.escape(guide["headline"])
    intro = html.escape(guide["intro"])
    eyebrow = html.escape(guide["eyebrow"])

    cards_html = []
    for idx, p in enumerate(products, start=1):
        pname = html.escape(str(p.get("short_name") or p.get("title") or "Curated Find"))
        full_name = html.escape(str(p.get("title") or pname))
        rating = float(p.get("rating") or 4.6)
        rev = int(p.get("reviews_count") or 0)
        rev_str = f" • {rev:,}+ Amazon Reviews" if rev >= 1000 else " • Highly Rated on Amazon"
        aff_url = html.escape(str(p.get("affiliate_url") or SITE_BASE_URL))
        img_rel = str(p.get("image_url") or "").strip()
        if img_rel.startswith("./"):
            img_src = "../" + img_rel[2:]
        else:
            img_src = img_rel

        img_block = (
            f'<div class="item-img"><img src="{html.escape(img_src)}" alt="{pname}" loading="lazy" /></div>'
            if img_src
            else ""
        )

        cards_html.append(f"""
        <section class="pick-card">
          <div class="pick-num">#{idx}</div>
          {img_block}
          <div class="pick-body">
            <h2>{pname}</h2>
            <p class="full-name">{full_name}</p>
            <div class="rating-pill">★★★★★ {rating:.1f}{rev_str}</div>
            <p class="why">Hand-selected for everyday usefulness, strong customer feedback, and effortless convenience at home or on the go.</p>
            <a class="btn" href="{aff_url}" target="_blank" rel="sponsored noopener noreferrer">Check Today's Price on Amazon →</a>
          </div>
        </section>""")

    other_links = "".join(
        f'<a class="guide-chip" href="./{g["slug"]}.html">{html.escape(g["eyebrow"])} →</a>'
        for g in all_guides
        if g["slug"] != guide["slug"]
    )

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <meta name="p:domain_verify" content="70720c83f8ea392c0526901de181b127"/>
  <title>{title} — {BRAND_NAME}</title>
  <meta name="description" content="{html.escape(guide['subtitle'])}" />
  <style>
    :root {{ --bg:#faf6f0; --card:#ffffff; --ink:#1c1917; --muted:#665e59; --accent:#e05a2b; --accent-d:#bf451b; --border:#ebe3d8; }}
    * {{ box-sizing:border-box; margin:0; padding:0; }}
    body {{ font-family:-apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,Helvetica,Arial,sans-serif; background:var(--bg); color:var(--ink); line-height:1.6; }}
    .disclosure {{ background:#23201e; color:#f4efe9; text-align:center; font-size:0.82rem; padding:9px 16px; }}
    nav {{ max-width:860px; margin:0 auto; padding:18px 20px 0; display:flex; justify-content:space-between; align-items:center; font-size:0.9rem; }}
    nav a {{ color:var(--ink); text-decoration:none; font-weight:700; }}
    nav a:hover {{ color:var(--accent); }}
    header {{ max-width:860px; margin:0 auto; padding:26px 20px 24px; text-align:center; }}
    .eyebrow {{ display:inline-block; background:#fff0e9; color:var(--accent); font-weight:700; font-size:0.78rem; letter-spacing:0.06em; text-transform:uppercase; padding:6px 14px; border-radius:999px; margin-bottom:14px; }}
    h1 {{ font-family:Georgia,"Times New Roman",serif; font-size:clamp(1.85rem,4vw,2.6rem); line-height:1.2; margin-bottom:14px; }}
    .intro {{ color:var(--muted); max-width:660px; margin:0 auto 10px; font-size:1.03rem; }}
    .meta {{ font-size:0.82rem; color:#8b817a; }}
    main {{ max-width:860px; margin:16px auto 54px; padding:0 20px; display:flex; flex-direction:column; gap:22px; }}
    .pick-card {{ position:relative; background:var(--card); border:1px solid var(--border); border-radius:20px; overflow:hidden; display:grid; grid-template-columns:1fr; box-shadow:0 8px 24px rgba(28,25,23,0.04); }}
    @media (min-width:680px) {{ .pick-card:has(.item-img) {{ grid-template-columns:280px 1fr; }} }}
    .pick-num {{ position:absolute; top:14px; left:14px; background:var(--ink); color:#fff; font-weight:800; font-size:0.84rem; padding:5px 11px; border-radius:999px; z-index:2; }}
    .item-img {{ background:#f3ede4; min-height:240px; }}
    .item-img img {{ width:100%; height:100%; object-fit:cover; display:block; }}
    .pick-body {{ padding:24px 26px; display:flex; flex-direction:column; gap:10px; justify-content:center; }}
    .pick-body h2 {{ font-family:Georgia,"Times New Roman",serif; font-size:1.35rem; padding-left:42px; }}
    .pick-card:has(.item-img) .pick-body h2 {{ padding-left:0; }}
    .full-name {{ font-size:0.85rem; color:var(--muted); }}
    .rating-pill {{ display:inline-block; align-self:flex-start; background:#fff7e6; color:#8f5e00; font-weight:700; font-size:0.84rem; padding:4px 12px; border-radius:999px; }}
    .why {{ font-size:0.95rem; color:#3d3835; }}
    .btn {{ display:inline-block; align-self:flex-start; margin-top:6px; background:var(--accent); color:#fff; text-decoration:none; font-weight:700; font-size:0.95rem; padding:12px 22px; border-radius:12px; transition:background 0.15s; }}
    .btn:hover {{ background:var(--accent-d); }}
    .more-guides {{ max-width:860px; margin:0 auto 48px; padding:0 20px; text-align:center; }}
    .more-guides h3 {{ font-size:1rem; margin-bottom:14px; color:var(--muted); }}
    .chips {{ display:flex; flex-wrap:wrap; justify-content:center; gap:10px; }}
    .guide-chip {{ background:#fff; border:1px solid var(--border); color:var(--ink); text-decoration:none; padding:10px 16px; border-radius:999px; font-weight:600; font-size:0.88rem; }}
    .guide-chip:hover {{ border-color:var(--accent); color:var(--accent); }}
    footer {{ border-top:1px solid var(--border); padding:28px 20px 44px; text-align:center; font-size:0.82rem; color:var(--muted); max-width:860px; margin:0 auto; }}
    footer a {{ color:var(--ink); font-weight:600; text-decoration:none; margin:0 10px; }}
  </style>
</head>
<body>
  <div class="disclosure">
    #ad • Affiliate Disclosure: As an Amazon Associate, {BRAND_NAME} earns from qualifying purchases at no extra cost to you.
  </div>
  <nav>
    <a href="../index.html">← {BRAND_NAME}</a>
    <a href="../privacy.html">Privacy &amp; Disclosure</a>
  </nav>
  <header>
    <div class="eyebrow">{eyebrow}</div>
    <h1>{title}</h1>
    <p class="intro">{intro}</p>
    <p class="meta">Updated {updated} • {len(products)} Curated Amazon US Picks</p>
  </header>
  <main>
    {"".join(cards_html)}
  </main>
  <section class="more-guides">
    <h3>Explore More Curated Amazon Guides</h3>
    <div class="chips">{other_links}</div>
  </section>
  <footer>
    <div><a href="../index.html">All Curated Finds</a><a href="../privacy.html">Privacy Policy &amp; FTC Disclosure</a></div>
    <p style="margin-top:12px;">Prices and availability on Amazon.com are subject to change. Always check the product page on Amazon for the latest details.</p>
  </footer>
</body>
</html>
"""


def build_all_listicle_guides() -> list[dict[str, Any]]:
    """Generates/refreshes all category Listicle Guide HTML pages in docs/guides/ and updates docs/products.json prices."""
    queue: list[dict[str, Any]] = json.loads(QUEUE_PATH.read_text(encoding="utf-8")) if QUEUE_PATH.exists() else []
    sf: list[dict[str, Any]] = json.loads(STOREFRONT_JSON.read_text(encoding="utf-8")) if STOREFRONT_JSON.exists() else []
    sf_by_id = {str(x.get("id")): x for x in sf}

    # Ensure zero hardcoded prices remain on docs/products.json (Amazon Associates compliance!)
    for card in sf:
        card["price_display"] = "Check on Amazon"
    if sf:
        STOREFRONT_JSON.write_text(json.dumps(sf, indent=2, ensure_ascii=False), encoding="utf-8")

    # Merge storefront thumbnails into queue items
    enriched: list[dict[str, Any]] = []
    for item in queue:
        aff = str(item.get("affiliate_url") or "")
        if not aff.startswith("http") or "PASTE_YOUR" in aff:
            continue
        copy_item = dict(item)
        sf_match = sf_by_id.get(str(item.get("id")))
        if sf_match and sf_match.get("image_url"):
            copy_item["image_url"] = sf_match["image_url"]
        enriched.append(copy_item)

    built: list[dict[str, Any]] = []
    for g in GUIDE_DEFINITIONS:
        cat_items = [p for p in enriched if str(p.get("category") or "").lower() == g["category"].lower()]
        if not cat_items:
            continue
        out_html = GUIDES_DIR / f"{g['slug']}.html"
        out_html.write_text(_render_guide_html(g, cat_items, GUIDE_DEFINITIONS), encoding="utf-8")
        guide_url = f"{SITE_BASE_URL}/guides/{g['slug']}.html"
        built.append({**g, "url": guide_url, "item_count": len(cat_items), "items": cat_items})
        print(f"[listicle_builder] Built guide: {out_html.name} ({len(cat_items)} items) -> {guide_url}")

    return built


if __name__ == "__main__":
    build_all_listicle_guides()
