"""International Surf Properties: JSON-LD RealEstateListing with GeoCoordinates on every listing."""
import re
from .base import Client, Listing, OSA_WORDS, jsonld_blocks, find_geo, meta, title_of, text_of, main_text, price_from_meta, first_image, is_gone, parse_price, parse_area_m2

SOURCE = {"id": "isp", "name": "International Surf Properties", "base": "https://internationalsurfproperties.com"}


def iter_listings(c: Client, limit: int | None = None):
    urls = [u for u in c.sitemap_urls(SOURCE["base"]) if "/listing/" in u and OSA_WORDS.search(u)]
    for u in urls[:limit]:
        html = c.text(u)
        if not html:
            continue
        ld = jsonld_blocks(html)
        geo = find_geo(ld)
        name = next((d.get("name") for d in ld if d.get("@type") == "RealEstateListing" and d.get("name")), None) or title_of(html)
        price = None
        for d in ld:
            off = d.get("offers") or {}
            if isinstance(off, dict) and off.get("price"):
                try:
                    price = float(str(off["price"]).replace(",", ""))
                except ValueError:
                    pass
        body = main_text(html)
        desc = meta(html, "og:description") or body[:1500]
        yield Listing(source=SOURCE["id"], source_id=u.rstrip("/").split("/")[-1], url=u, title=name,
                      price_usd=price or price_from_meta(html, ld) or parse_price(body), area_m2=parse_area_m2(body),
                      lat=geo[0] if geo else None, lon=geo[1] if geo else None, location_grade="parcel" if geo else "none",
                      locality=next((d.get("address", {}).get("addressLocality") for d in ld if isinstance(d.get("address"), dict)), None),
                      description=desc, image=first_image(html)).finalize()
