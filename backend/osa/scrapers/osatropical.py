"""Osa Tropical Properties (Odoo): HTML listing pages, price and area in text, locality in the title/breadcrumb."""
import re
from .base import Client, Listing, meta, title_of, text_of, main_text, price_from_meta, first_image, is_gone, parse_price, parse_area_m2

SOURCE = {"id": "osatropical", "name": "Osa Tropical Properties", "base": "https://osatropicalproperties.com"}


def iter_listings(c: Client, limit: int | None = None):
    urls = [u for u in c.sitemap_urls(SOURCE["base"]) if re.search(r"/property/[^/]+-\d+/?$", u)]
    for u in urls[:limit]:
        html = c.text(u)
        if not html:
            continue
        body = main_text(html)
        crumbs = re.findall(r'<li[^>]*class="[^"]*breadcrumb-item[^"]*"[^>]*>\s*(?:<a[^>]*>)?\s*([^<]+?)\s*(?:</a>)?\s*</li>', html, re.I)
        loc = next((x for x in crumbs if x.strip().lower() not in ("home", "properties", "property")), None)
        yield Listing(source=SOURCE["id"], source_id=u.rstrip("/").split("-")[-1], url=u, title=title_of(html),
                      price_usd=price_from_meta(html, jsonld_blocks(html) if 'jsonld_blocks' in globals() else None) or parse_price(body), area_m2=parse_area_m2(body), locality=loc,
                      description=(body[:600] if is_gone(body) else (meta(html, "og:description") or body[:1500])), image=first_image(html)).finalize()
