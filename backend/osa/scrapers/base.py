from __future__ import annotations

import html as _html
import json
import re
import time
import unicodedata
import urllib.parse
from dataclasses import dataclass, field, asdict
from typing import Any, Iterable

import httpx

from .. import net

UA = ("Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36 "
      "OsaScout/0.1 (personal land research; contact via site owner)")

# Region bounds: Osa, Golfito, Puerto Jiménez, Corredores coast and Costa Ballena
LAT = (8.15, 9.35)
LON = (-84.0, -82.7)

OSA_WORDS = re.compile(
    r"\b(osa|puerto[\s-]?jim[eé]nez|jim[eé]nez|matapalo|carate|drake|agujitas|sierpe|golfito|pavones|zancudo|pil[oó]n|golfo[\s-]?dulce|"
    r"dos[\s-]?brazos|la[\s-]?palma|rinc[oó]n|sándalo|sandalo|ca[ñn]aza|platanares|puerto[\s-]?escondido|conte|r[ií]o[\s-]?claro|"
    r"uvita|ojochal|dominical|bah[ií]a[\s-]?ballena|ballena|palmar|cort[eé]s|chacarita|piedras[\s-]?blancas|tres[\s-]?r[ií]os|"
    r"rancho[\s-]?quemado|los[\s-]?planes|san[\s-]?josecito|punta[\s-]?mala|playa[\s-]?hermosa|cabo[\s-]?matapalo|corcovado|"
    r"playa[\s-]?blanca|bajo[\s-]?bonito|la[\s-]?gamba|guaycar[aá]|coto|puntarenas)\b", re.I)

CANTON_HINTS = [
    ("Puerto Jiménez", re.compile(r"puerto[\s-]?jim[eé]nez|matapalo|carate|dos[\s-]?brazos|la[\s-]?palma|rinc[oó]n de osa|sándalo|sandalo|ca[ñn]aza|platanares|puerto[\s-]?escondido|corcovado|cabo", re.I)),
    ("Golfito", re.compile(r"golfito|pavones|zancudo|pil[oó]n|conte|r[ií]o[\s-]?claro|la[\s-]?gamba|guaycar[aá]|playa[\s-]?blanca|golfo[\s-]?dulce", re.I)),
    ("Osa", re.compile(r"\bosa\b|drake|agujitas|sierpe|uvita|ojochal|dominical|ballena|palmar|cort[eé]s|chacarita|piedras[\s-]?blancas|tres[\s-]?r[ií]os|rancho[\s-]?quemado|los[\s-]?planes|san[\s-]?josecito|playa[\s-]?hermosa|punta[\s-]?mala", re.I)),
]

PRICE_RE = re.compile(r"(?:US\$|USD|\$)\s?([\d]{1,3}(?:[,.\s]\d{3})+|\d{4,9})(?:\s?(?:USD|US\$))?", re.I)
AREA_RES = [
    (re.compile(r"(\d[\d,.]*)\s?(?:ha\b|hect[aá]reas?|hectares?)", re.I), 10_000.0),
    (re.compile(r"(\d[\d,.]*)\s?(?:acres?)", re.I), 4046.86),
    (re.compile(r"(\d[\d,.]*)\s?(?:m2|m²|sq\.?\s?m(?:eters)?|metros\s+cuadrados)", re.I), 1.0),
    (re.compile(r"(\d[\d,.]*)\s?(?:sq\.?\s?ft|square\s+feet)", re.I), 0.0929),
]

LAND_TYPE_RULES = [
    ("beachfront", re.compile(r"beach[\s-]?front|ocean[\s-]?front|frente\s+al\s+mar|titled\s+beach|on\s+the\s+beach|playa\s+frente", re.I)),
    ("beach", re.compile(r"\bbeach|\bplaya|walk\s+to\s+the\s+beach|steps\s+from\s+the\s+(?:beach|sand)", re.I)),
    ("ocean view", re.compile(r"ocean[\s-]?view|sea[\s-]?view|vista\s+al\s+mar|views?\s+of\s+the\s+(?:ocean|gulf|golfo|pacific)|whale'?s?\s+tail", re.I)),
    ("rainforest", re.compile(r"rain[\s-]?forest|jungle|primary\s+forest|secondary\s+forest|bosque|selva|forested|old[\s-]?growth|canopy", re.I)),
    ("river", re.compile(r"\briver|\brio\b|\brío|creek|quebrada|waterfall|cascada|spring\s+water|natural\s+spring|nacimiento", re.I)),
    ("mountain", re.compile(r"mountain|ridge|hilltop|montaña|monta[ñn]a|hillside|high\s+elevation|cloud", re.I)),
    ("farm", re.compile(r"\bfinca|\bfarm|pasture|cattle|ganader|plantation|teak|cacao|fruit\s+trees|agricultur", re.I)),
    ("town lot", re.compile(r"in\s+town|town\s+lot|residential\s+lot|urban|downtown|centro|lote\s+urbano|walking\s+distance\s+to\s+town", re.I)),
]
BUILDING_RE = re.compile(r"\b(house|home|homes|casa|villa|cabin|cabina|cabaña|bungalow|lodge|hotel|hostel|b&b|bed\s*&\s*breakfast|apartment|condo|"
                         r"bedroom|bdrm|\bbr\b|bath|rancho\s+with|estate\s+home|residence|retreat\s+centre|retreat\s+center|restaurant|duplex|turnkey)\b", re.I)
LAND_RE = re.compile(r"\b(lot|lots|land|terreno|lote|finca|farm|acres?|hect[aá]reas?|parcel|acreage|building\s+site|raw\s+land)\b", re.I)
TITLED_RE = re.compile(r"\btitled\b|\btitle\b|fee[\s-]?simple|escritura|t[ií]tulo|registered\s+(?:property|land|title)|folio\s+real|plano\s+catastrado|catastrado", re.I)
CONCESSION_RE = re.compile(r"concession|concesi[oó]n|maritime[\s-]?zone|zona\s+mar[ií]timo|\bZMT\b|lease(?:hold)?\b|untitled|possession\s+rights|derecho\s+de\s+posesi[oó]n|posesi[oó]n", re.I)


def strip_accents(s: str) -> str:
    return "".join(ch for ch in unicodedata.normalize("NFD", s or "") if unicodedata.category(ch) != "Mn")


def parse_price(text: str) -> float | None:
    for m in PRICE_RE.finditer(text or ""):
        raw = re.sub(r"[^\d]", "", m.group(1))
        if not raw:
            continue
        v = float(raw)
        if 5_000 <= v <= 60_000_000:
            return v  # first plausible figure in the listing's own text (sidebars are stripped by main_text)
    return None


def parse_area_m2(text: str) -> float | None:
    cands = []
    for rx, factor in AREA_RES:
        for m in rx.finditer(text or ""):
            raw = m.group(1).replace(",", "").replace(" ", "")
            try:
                v = float(raw)
            except ValueError:
                continue
            m2 = v * factor
            if 100 <= m2 <= 50_000_000:
                cands.append(m2)
    return max(cands[:4]) if cands else None  # among the first few figures, the lot is the largest (house floor areas are smaller)


def in_region(lat: float | None, lon: float | None) -> bool:
    return lat is not None and lon is not None and LAT[0] <= lat <= LAT[1] and LON[0] <= lon <= LON[1]


def guess_canton(text: str) -> str | None:
    for canton, rx in CANTON_HINTS:
        if rx.search(text or ""):
            return canton
    return None


AREA_RULES = [
    ("Outside region", re.compile(r"\b(quepos|manuel[\s-]?antonio|savegre|jac[oó]|herradura|esterillos|parrita|san[\s-]?isidro|p[eé]rez[\s-]?zeled[oó]n|puriscal|guanacaste|tamarindo|nosara|s[aá]mara|nicoya|arenal|la[\s-]?fortuna|escaz[uú]|santa[\s-]?ana|heredia|alajuela|cartago|lim[oó]n|puerto[\s-]?viejo|monteverde|atenas|grecia|orotina|san[\s-]?vito|coto[\s-]?brus|sabalito|ciudad[\s-]?neily|neily|paso[\s-]?canoas|la[\s-]?cuesta|laurel|playa[\s-]?matapalo|matapalo[,\s]+dominical|matapalo[,\s]+quepos)\b", re.I)),
    ("Costa Ballena", re.compile(r"\b(uvita|ojochal|dominical|dominicalito|ballena|palmar(?:[\s-]?(?:norte|sur))?|ciudad[\s-]?cort[eé]s|puerto[\s-]?cort[eé]s|chacarita|piedras[\s-]?blancas|tres[\s-]?r[ií]os|playa[\s-]?hermosa|punta[\s-]?mala|pi[ñn]uelas?|tortuga|lagunas|escaleras|hatillo|platanillo|san[\s-]?josecito|coronado|cinco[\s-]?ventanas|costa[\s-]?ballena|bah[ií]a[\s-]?ballena)\b", re.I)),
    ("Golfito & Pavones", re.compile(r"\b(golfito|pavones|pav[oó]n|zancudo|pil[oó]n|conte|r[ií]o[\s-]?claro|la[\s-]?gamba|guaycar[aá]|playa[\s-]?blanca|cuervito|burica|punta[\s-]?banco|puerto[\s-]?pil[oó]n|coto[\s-]?colorado|la[\s-]?uni[oó]n|comte)\b", re.I)),
    ("Osa Peninsula", re.compile(r"\b(puerto[\s-]?jim[eé]nez|jim[eé]nez|cabo[\s-]?matapalo|matapalo|carate|dos[\s-]?brazos|la[\s-]?palma|rinc[oó]n|s[aá]ndalo|ca[ñn]aza|platanares|puerto[\s-]?escondido|corcovado|drake|agujitas|sierpe|rancho[\s-]?quemado|los[\s-]?planes|pen[ií]nsula[\s-]?de[\s-]?osa|osa[\s-]?peninsula|golfo[\s-]?dulce|piro|agujas|cabo)\b", re.I)),
]
# Bounding boxes used to keep village placement inside the listing's own area
AREA_BBOX = {
    "Osa Peninsula": (8.30, 8.98, -83.80, -83.22),
    "Golfito & Pavones": (8.18, 8.78, -83.26, -82.85),
    "Costa Ballena": (8.85, 9.45, -84.05, -83.35),
}


def guess_area(text: str, primary: str | None = None) -> str | None:
    """Coarse area for filtering. An out-of-region place name always wins. Otherwise the title/locality/url
    (`primary`) is read first and the earliest-matching rule wins there, because titles are precise
    ("Guadalupe La Palma Lot" is the peninsula even if the body still says "Golfito", its canton until 2022);
    the full text is only a fallback, in rule order."""
    t = text or ""
    if AREA_RULES[0][1].search(t) or (primary and AREA_RULES[0][1].search(primary)):
        return "Outside region"
    if primary:
        hits = [(m.start(), name) for name, rx in AREA_RULES[1:] for m in [rx.search(primary)] if m]
        if hits:
            return min(hits)[1]
    hits = [(m.start(), name) for name, rx in AREA_RULES[1:] for m in [rx.search(t)] if m]
    return min(hits)[1] if hits else None


def classify(title: str, description: str) -> dict[str, Any]:
    t = f"{title}\n{description}"
    tags = [name for name, rx in LAND_TYPE_RULES if rx.search(t)]
    has_building = bool(BUILDING_RE.search(t))
    has_land_words = bool(LAND_RE.search(t))
    if has_building and not re.search(r"\b(lot|land|terreno|lote|finca|acres?|hect)", title, re.I):
        kind = "land+building"
    elif has_building:
        kind = "land+building"
    elif has_land_words:
        kind = "land"
    else:
        kind = "unknown"
    if CONCESSION_RE.search(t) and not re.search(r"not\s+(?:a\s+)?concession|no\s+concession", t, re.I):
        tenure = "concession" if not TITLED_RE.search(t) else "mixed"
    elif TITLED_RE.search(t):
        tenure = "titled"
    else:
        tenure = "unknown"
    return {"land_types": tags, "kind": kind, "tenure": tenure}


@dataclass
class Listing:
    source: str
    source_id: str
    url: str
    title: str
    price_usd: float | None = None
    area_m2: float | None = None
    lat: float | None = None
    lon: float | None = None
    area: str | None = None
    location_grade: str = "none"   # parcel | locality | none  (manual is set by the user later)
    locality: str | None = None
    canton: str | None = None
    description: str = ""
    image: str | None = None
    land_types: list[str] = field(default_factory=list)
    kind: str = "unknown"
    tenure: str = "unknown"
    raw: dict[str, Any] = field(default_factory=dict)

    def finalize(self) -> "Listing":
        c = classify(self.title, self.description)
        self.land_types, self.kind, self.tenure = c["land_types"], c["kind"], c["tenure"]
        if not in_region(self.lat, self.lon):
            self.lat = self.lon = None
            if self.location_grade == "parcel":
                self.location_grade = "none"
        if self.canton is None:
            self.canton = guess_canton(f"{self.title} {self.locality or ''} {self.url} {self.description[:600]}")
        self.area = guess_area(f"{self.locality or ''} | {self.title} | {self.url} | {self.description[:400]}", primary=f"{self.locality or ''} | {self.title} | {self.url}")
        if self.area is None and self.canton:
            self.area = {"Puerto Jiménez": "Osa Peninsula", "Golfito": "Golfito & Pavones", "Osa": None}.get(self.canton)
        return self

    def as_row(self) -> dict[str, Any]:
        d = asdict(self)
        d["land_types"] = json.dumps(self.land_types)
        d["raw"] = json.dumps(self.raw)[:20000]
        return d


class Client:
    """Polite HTTP: one request per `delay` seconds per host, retries, and a simple on-disk cache for the run."""

    def __init__(self, delay: float = 2.0, timeout: float = 40):
        self.delay = delay
        self.last: dict[str, float] = {}
        self.http = net.client(headers={"User-Agent": UA, "Accept-Language": "en,es;q=0.8"}, follow_redirects=True, timeout=timeout)
        self.fetched = 0
        self.errors = 0

    def get(self, url: str, **kw) -> httpx.Response | None:
        host = urllib.parse.urlsplit(url).netloc
        wait = self.delay - (time.time() - self.last.get(host, 0))
        if wait > 0:
            time.sleep(wait)
        for attempt in range(2):
            try:
                r = self.http.get(url, **kw)
                self.last[host] = time.time()
                self.fetched += 1
                if r.status_code in (429, 503) and attempt == 0:
                    time.sleep(8)
                    continue
                return r
            except Exception:  # noqa: BLE001
                self.last[host] = time.time()
                self.errors += 1
                time.sleep(2)
        return None

    def text(self, url: str) -> str:
        r = self.get(url)
        return r.text if r is not None and r.status_code == 200 else ""

    def sitemap_urls(self, base: str, extra: Iterable[str] = ()) -> list[str]:
        urls: list[str] = []
        for sm in [*extra, base + "/sitemap.xml", base + "/sitemap_index.xml", base + "/wp-sitemap.xml", base + "/sitemap-index.xml"]:
            t = self.text(sm)
            if "<loc>" not in t:
                continue
            locs = re.findall(r"<loc>\s*([^<\s]+)\s*</loc>", t)
            subs = [l for l in locs if ".xml" in l]  # sub-sitemaps may carry ?page=N
            for l in subs[:40]:
                t2 = self.text(l)
                locs += re.findall(r"<loc>\s*([^<\s]+)\s*</loc>", t2)
            urls = [l for l in locs if ".xml" not in l]
            if urls:
                break
        return list(dict.fromkeys(urls))


# ---------------------------------------------------------------- HTML helpers
def jsonld_blocks(html: str) -> list[dict]:
    out = []
    for m in re.finditer(r'<script[^>]+type=["\']application/ld\+json["\'][^>]*>(.*?)</script>', html, re.S | re.I):
        try:
            d = json.loads(m.group(1).strip())
        except Exception:  # noqa: BLE001
            continue
        if isinstance(d, dict) and "@graph" in d:
            out.extend(x for x in d["@graph"] if isinstance(x, dict))
        elif isinstance(d, list):
            out.extend(x for x in d if isinstance(x, dict))
        elif isinstance(d, dict):
            out.append(d)
    return out


def find_geo(obj: Any, prefer_second: bool = False) -> tuple[float, float] | None:
    """All GeoCoordinates in a JSON-LD tree; agencies often put the office first and the listing second."""
    found: list[tuple[float, float]] = []

    def walk(o):
        if isinstance(o, dict):
            if "latitude" in o and "longitude" in o:
                try:
                    found.append((float(o["latitude"]), float(o["longitude"])))
                except (TypeError, ValueError):
                    pass
            for v in o.values():
                walk(v)
        elif isinstance(o, list):
            for v in o:
                walk(v)

    walk(obj)
    found = [f for f in found if in_region(*f)]
    if not found:
        return None
    if prefer_second and len(found) >= 2:
        return found[1]
    return found[-1] if prefer_second else found[0]


def meta(html: str, prop: str) -> str | None:
    m = re.search(r'<meta[^>]+(?:property|name)=["\']' + re.escape(prop) + r'["\'][^>]+content=["\']([^"\']*)["\']', html, re.I)
    if not m:
        m = re.search(r'<meta[^>]+content=["\']([^"\']*)["\'][^>]+(?:property|name)=["\']' + re.escape(prop) + r'["\']', html, re.I)
    return m.group(1).strip() if m else None


def title_of(html: str) -> str:
    t = meta(html, "og:title") or ""
    if not t:
        m = re.search(r"<title[^>]*>(.*?)</title>", html, re.S | re.I)
        t = m.group(1) if m else ""
    t = _html.unescape(re.sub(r"\s+", " ", t)).strip()
    return re.split(r"\s[|\-–]\s", t)[0][:200] if t else ""


def text_of(html: str, max_len: int = 6000) -> str:
    h = re.sub(r"<script.*?</script>|<style.*?</style>", " ", html, flags=re.S | re.I)
    h = re.sub(r"<[^>]+>", " ", h)
    h = re.sub(r"&nbsp;|&#160;", " ", h)
    h = _html.unescape(h)
    return re.sub(r"\s+", " ", h).strip()[:max_len]


NOISE_CLASS = re.compile(r"<(div|section|aside|ul|nav|footer|header)[^>]+(?:class|id)=[\"'][^\"']*(related|similar|featured|recent|sidebar|side-bar|widget|footer|carousel|slider|swiper|nav|menu|recommend|other-propert|more-propert|you-may|listing-grid|property-grid|search-form|filters?)[^\"']*[\"']", re.I)


def main_text(html: str, max_len: int = 12000) -> str:
    """Text of the listing's own content: the <main>/<article> region when present, with related-listing
    blocks, sidebars, headers and footers removed, so prices and areas are not read from other lots."""
    h = html
    m = re.search(r"<(main|article)[^>]*>(.*?)</\1>", h, re.S | re.I)
    if m and len(m.group(2)) > 1500:
        h = m.group(2)
    h = re.sub(r"<(header|nav|footer|aside)[^>]*>.*?</\1>", " ", h, flags=re.S | re.I)
    # drop noisy containers: cut from the opening tag to the next closing tag of the same kind at a shallow depth
    for _ in range(40):
        n = NOISE_CLASS.search(h)
        if not n:
            break
        tag = n.group(1)
        start = n.start()
        depth, i = 0, start
        end = None
        for mm in re.finditer(rf"<(/?){tag}\b", h[start:], re.I):
            depth += -1 if mm.group(1) else 1
            if depth == 0:
                end = start + mm.end()
                break
        if end is None:
            end = min(len(h), start + 4000)
        h = h[:start] + " " + h[end:]
    return text_of(h, max_len)


def price_from_meta(html: str, ld: list[dict] | None = None) -> float | None:
    for prop in ("product:price:amount", "og:price:amount", "price"):
        v = meta(html, prop)
        if v:
            try:
                f = float(re.sub(r"[^\d.]", "", v))
                if 5_000 <= f <= 60_000_000:
                    return f
            except ValueError:
                pass
    for d in ld or []:
        off = d.get("offers")
        offs = off if isinstance(off, list) else [off] if isinstance(off, dict) else []
        for o in offs:
            if isinstance(o, dict) and o.get("price"):
                try:
                    f = float(str(o["price"]).replace(",", ""))
                    if 5_000 <= f <= 60_000_000:
                        return f
                except ValueError:
                    pass
    return None


GONE_RE = re.compile(r"no longer (?:on the market|available|at this address|listed)|permanently removed|page not found|error 404|has been (?:sold|taken down|removed)|"
                     r"\bsold\b(?![\s-]+(?:separately|by))|\bvendid[oa]\b|off the market|this listing (?:has|was) (?:expired|removed)|propiedad vendida|"
                     r"under contract|bajo contrato|sale pending|\bpending\b|\breserved\b|reservad[oa]|\bwithdrawn\b|not available", re.I)
ARCHIVE_RE = re.compile(r"/(property|properties|listings?|propiedades)/?$", re.I)


def is_gone(main_body: str, title: str = "", url: str = "") -> bool:
    """Active means: not sold, not under contract or pending, not a soft 404, and not an index page.
    Many sites keep sold pages in their sitemaps and return them with HTTP 200."""
    head = (main_body or "")[:600]
    if ARCHIVE_RE.search(url or "") or re.search(r"archive|search results|listings? (?:page|index)", title or "", re.I):
        return True
    return bool(GONE_RE.search(head) or re.search(r"\b(sold|vendid[oa]|under contract|pending|reserved)\b", title or "", re.I))


def first_image(html: str) -> str | None:
    return meta(html, "og:image")
