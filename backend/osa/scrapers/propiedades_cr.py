"""Propiedades.cr (Spanish classifieds). URL path encodes province/canton/district/locality.
No coordinates in the HTML; locality-grade only."""
import re
from .base import Client, Listing, meta, title_of, text_of, main_text, price_from_meta, first_image, is_gone, parse_price, parse_area_m2

SOURCE = {"id": "propiedades_cr", "name": "Propiedades.cr", "base": "https://propiedades.cr"}
PATH = re.compile(r"/es/venta/puntarenas/(golfito|osa|puerto-jimenez|corredores)/([^/]+)/([^/]+)/(terreno|finca|lote|terrenos|fincas|lotes)[^/]*/", re.I)
CRC_RE = re.compile(r"₡\s?([\d.,]{6,})")


def iter_listings(c: Client, limit: int | None = None):
    urls = [u for u in c.sitemap_urls(SOURCE["base"]) if PATH.search(u)]
    urls = urls[: (limit or 400)]  # 37k Puntarenas URLs in the sitemap; one run takes the first 400 (newest sitemaps first)
    for u in urls:
        m = PATH.search(u)
        canton = {"golfito": "Golfito", "osa": "Osa", "puerto-jimenez": "Puerto Jiménez", "corredores": "Corredores"}[m.group(1).lower()]
        locality = m.group(3).replace("-", " ").title()
        html = c.text(u)
        if not html:
            continue
        body = main_text(html)
        price = parse_price(body)
        if price is None:
            crc = CRC_RE.search(body)
            if crc:
                try:
                    price = round(float(re.sub(r"[^\d]", "", crc.group(1))) / 510)  # approx CRC→USD; flagged in raw
                except ValueError:
                    price = None
        yield Listing(source=SOURCE["id"], source_id=u.rstrip("/").split("/")[-1][:80], url=u, title=title_of(html),
                      price_usd=price, area_m2=parse_area_m2(body), locality=f"{locality}, {m.group(2).replace('-', ' ').title()}",
                      canton=canton, description=(body[:600] if is_gone(body) else (meta(html, "og:description") or body[:1500])), image=first_image(html),
                      raw={"price_from_crc": price is not None and not re.search(r"\$", body)}).finalize()
