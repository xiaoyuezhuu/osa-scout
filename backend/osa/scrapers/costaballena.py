"""Costa Ballena Property (RE/MAX We Sell Paradise): Houzez theme, JSON-LD geo per listing; REST is disallowed by robots."""
from .base import Client, Listing, jsonld_blocks, find_geo, meta, title_of, text_of, main_text, price_from_meta, first_image, is_gone, parse_price, parse_area_m2

SOURCE = {"id": "costaballena", "name": "Costa Ballena Property (RE/MAX)", "base": "https://www.costaballenaproperty.com"}


def iter_listings(c: Client, limit: int | None = None):
    urls = [u for u in c.sitemap_urls(SOURCE["base"]) if "/property/" in u]
    for u in urls[:limit]:
        html = c.text(u)
        if not html:
            continue
        geo = find_geo(jsonld_blocks(html))
        body = main_text(html)
        yield Listing(source=SOURCE["id"], source_id=u.rstrip("/").split("/")[-1], url=u, title=title_of(html),
                      price_usd=price_from_meta(html, jsonld_blocks(html) if 'jsonld_blocks' in globals() else None) or parse_price(body), area_m2=parse_area_m2(body),
                      lat=geo[0] if geo else None, lon=geo[1] if geo else None, location_grade="parcel" if geo else "none",
                      description=(body[:600] if is_gone(body) else (meta(html, "og:description") or body[:1500])), image=first_image(html)).finalize()
