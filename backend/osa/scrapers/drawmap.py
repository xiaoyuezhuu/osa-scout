"""Pura Vida Paradise, Coldwell Banker Costa Rica and Dominical Real Estate share one IDX feed
(/property/<slug>/<numeric id>) with per-listing coordinates. One listing id is kept once."""
import re
from .base import Client, Listing, OSA_WORDS, meta, title_of, text_of, main_text, price_from_meta, first_image, is_gone, parse_price, parse_area_m2, in_region

SOURCE = {"id": "drawmap", "name": "Pura Vida Paradise · Coldwell Banker CR · Dominical Real Estate (shared feed)", "base": "https://www.puravidaparadise.com"}
SITES = [("puravidaparadise", "https://www.puravidaparadise.com"), ("coldwellbankercostarica", "https://www.coldwellbankercostarica.com"),
         ("dominicalrealty", "https://www.dominicalrealty.com")]
ID_RE = re.compile(r"/property/[^/]+/(\d+)/?$")


def iter_listings(c: Client, limit: int | None = None):
    seen = set()
    n = 0
    for site, base in SITES:
        urls = [u for u in c.sitemap_urls(base) if ID_RE.search(u) and OSA_WORDS.search(u)]
        for u in urls:
            lid = ID_RE.search(u).group(1)
            if lid in seen:
                continue
            seen.add(lid)
            html = c.text(u)
            if not html:
                continue
            m = re.search(r'data-lat=["\'](-?\d+\.\d+)["\'][^>]*data-lng=["\'](-?\d+\.\d+)', html) or \
                re.search(r'[?&](?:q|ll|center)=(-?\d+\.\d+)\s*,\s*(-?\d+\.\d+)', html)
            lat, lon = (float(m.group(1)), float(m.group(2))) if m else (None, None)
            body = main_text(html)
            loc = meta(html, "og:locality") or None
            yield Listing(source=SOURCE["id"], source_id=lid, url=u, title=title_of(html),
                          price_usd=price_from_meta(html, jsonld_blocks(html) if 'jsonld_blocks' in globals() else None) or parse_price(body), area_m2=parse_area_m2(body),
                          lat=lat, lon=lon, location_grade="parcel" if in_region(lat, lon) else "none", locality=loc,
                          description=(body[:600] if is_gone(body) else (meta(html, "og:description") or body[:1500])), image=first_image(html),
                          raw={"site": site}).finalize()
            n += 1
            if limit and n >= limit:
                return
