"""Cari Casas (aggregator): town index pages -> detail pages with JSON-LD geo. Coordinates may be approximate."""
import re
from .base import Client, Listing, jsonld_blocks, find_geo, meta, title_of, text_of, main_text, price_from_meta, first_image, is_gone, parse_price, parse_area_m2

SOURCE = {"id": "cari", "name": "Cari Casas", "base": "https://casas.cari.co.cr"}
TOWNS = ["puerto-jimenez", "golfito", "pavones", "zancudo", "bahia-drake", "sierpe", "uvita", "ojochal", "dominical", "palmar-norte", "ciudad-cortes"]


def iter_listings(c: Client, limit: int | None = None):
    seen = set()
    n = 0
    for town in TOWNS:
        for page in (1, 2):
            idx = c.text(f"{SOURCE['base']}/casas/{town}" + (f"?page={page}" if page > 1 else ""))
            links = re.findall(r'href="(https://casas\.cari\.co\.cr/casas/view/\d+/[^"]+)"', idx)
            if not links:
                break
            for u in dict.fromkeys(links):
                lid = re.search(r"/view/(\d+)/", u).group(1)
                if lid in seen:
                    continue
                seen.add(lid)
                html = c.text(u)
                if not html:
                    continue
                geo = find_geo(jsonld_blocks(html))
                body = main_text(html)
                yield Listing(source=SOURCE["id"], source_id=lid, url=u, title=title_of(html),
                              price_usd=price_from_meta(html, jsonld_blocks(html) if 'jsonld_blocks' in globals() else None) or parse_price(body), area_m2=parse_area_m2(body),
                              lat=geo[0] if geo else None, lon=geo[1] if geo else None,
                              location_grade="parcel" if geo else "none", locality=town.replace("-", " ").title(),
                              description=(body[:600] if is_gone(body) else (meta(html, "og:description") or body[:1500])), image=first_image(html),
                              raw={"note": "aggregator; coordinates may be the agency's approximate marker"}).finalize()
                n += 1
                if limit and n >= limit:
                    return
