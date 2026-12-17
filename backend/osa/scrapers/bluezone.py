"""Blue Zone Realty: JSON-LD RealEstateListing; the first GeoCoordinates is the office, the second the listing."""
from .base import Client, Listing, OSA_WORDS, jsonld_blocks, find_geo, meta, title_of, text_of, main_text, price_from_meta, first_image, is_gone, parse_price, parse_area_m2

SOURCE = {"id": "bluezone", "name": "Blue Zone Realty", "base": "https://bluezonerealty.com"}


def iter_listings(c: Client, limit: int | None = None):
    urls = [u for u in c.sitemap_urls(SOURCE["base"]) if "/properties/" in u and OSA_WORDS.search(u)]
    for u in urls[:limit]:
        html = c.text(u)
        if not html:
            continue
        ld = jsonld_blocks(html)
        geo = find_geo(ld, prefer_second=True)
        body = main_text(html)
        yield Listing(source=SOURCE["id"], source_id=u.rstrip("/").split("/")[-1], url=u, title=title_of(html),
                      price_usd=price_from_meta(html, jsonld_blocks(html) if 'jsonld_blocks' in globals() else None) or parse_price(body), area_m2=parse_area_m2(body),
                      lat=geo[0] if geo else None, lon=geo[1] if geo else None, location_grade="parcel" if geo else "none",
                      description=(body[:600] if is_gone(body) else (meta(html, "og:description") or body[:1500])), image=first_image(html)).finalize()
