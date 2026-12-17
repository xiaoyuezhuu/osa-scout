"""WordPress sites exposing their property post type through the core REST API."""
import html as htmllib
import re
from .base import Client, Listing, OSA_WORDS, jsonld_blocks, find_geo, meta, text_of, main_text, price_from_meta, first_image, parse_price, parse_area_m2

SITES = [
    {"id": "osalandoffice", "name": "Osa Land Office", "base": "https://osalandoffice.com", "type": "estate_property", "filter": False},
    {"id": "remaxjungle", "name": "RE/MAX Jungle Properties", "base": "https://remaxjungle.com", "type": "estate_property", "filter": False},
    {"id": "acrossborders", "name": "Across Borders Realty", "base": "https://www.acrossbordersrealty.com", "type": "properties", "filter": False},
    {"id": "crre_net", "name": "CostaRicaRealEstate.net", "base": "https://costaricarealestate.net", "type": "properties", "filter": True},
]


def _items(c: Client, site):
    page = 1
    while True:
        r = c.get(f"{site['base']}/wp-json/wp/v2/{site['type']}", params={"per_page": 100, "page": page})
        if r is None or r.status_code != 200:
            return
        try:
            items = r.json()
        except ValueError:
            return
        if not items:
            return
        yield from items
        if len(items) < 100:
            return
        page += 1


def make_source(site):
    SOURCE = {"id": site["id"], "name": site["name"], "base": site["base"]}

    def iter_listings(c: Client, limit: int | None = None):
        n = 0
        for it in _items(c, site):
            title = htmllib.unescape(re.sub(r"<[^>]+>", "", it.get("title", {}).get("rendered", "")))
            link = it.get("link", "")
            if site["filter"] and not OSA_WORDS.search(f"{title} {link}"):
                continue
            content = text_of((it.get("content") or {}).get("rendered", "") + " " + (it.get("excerpt") or {}).get("rendered", ""))
            price = None
            fp = it.get("fave_property_price")
            if isinstance(fp, list) and fp:
                price = parse_price(str(fp[0]))
            size = None
            fs = it.get("fave_property_size")
            if isinstance(fs, list) and fs:
                size = parse_area_m2(f"{fs[0]} {(it.get('fave_property_size_prefix') or [''])[0]}")
            html = c.text(link)
            body = main_text(html) if html else content
            ld = jsonld_blocks(html) if html else []
            geo = None
            for d in ld:
                if d.get("@type") in ("RealEstateListing", "Accommodation", "Place") and isinstance(d.get("geo"), dict):
                    geo = find_geo(d)
            if price is None:
                for d in ld:
                    off = d.get("offers") or {}
                    if isinstance(off, dict) and off.get("price"):
                        try:
                            price = float(str(off["price"]).replace(",", ""))
                        except ValueError:
                            pass
            if price is None:
                price = parse_price(body)
            loc = next((d.get("address", {}).get("addressLocality") for d in ld if isinstance(d.get("address"), dict) and d.get("address", {}).get("addressLocality")), None)
            # Office pins: WpResidence prints the agency map on every page. Only trust geo that differs between listings; handled by the run-level de-dup.
            yield Listing(source=site["id"], source_id=str(it.get("id")), url=link, title=title, price_usd=price,
                          area_m2=size or parse_area_m2(body), lat=geo[0] if geo else None, lon=geo[1] if geo else None,
                          location_grade="parcel" if geo else "none", locality=loc,
                          description=(meta(html, "og:description") if html else None) or content[:1500] or body[:1500],
                          image=first_image(html) if html else None).finalize()
            n += 1
            if limit and n >= limit:
                return

    return SOURCE, iter_listings


ADAPTERS = [make_source(s) for s in SITES]
