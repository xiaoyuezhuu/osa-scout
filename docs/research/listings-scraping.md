# Feasibility: aggregating Osa land listings into Osa Scout

Date: 2026-12-15. Every site on the Resources › Where to find land tab was probed live from New York
with a browser user-agent: robots.txt, bot protection, platform, listing API, sitemap, and three real
listing pages each for coordinates, price and area. Probe scripts and raw JSON are in the job scratch dir.

## 1. Verdict

Feasible for about 20 of 31 sites, and worth doing, but only around 10 sites publish a coordinate
per listing. The rest give a locality name at best. So the aggregator has two tiers of listing:
**located** (a pin the engine can score) and **placed** (a locality; shown on the map as an area,
not scored at parcel level until a location is confirmed). Guessing a parcel position from a locality
name and then scoring slope, flood distance and river proximity on it would violate the project's
ground-truth rule, so that is not the design.

## 2. Site-by-site results

Coords column: ✔ = a coordinate per listing was found on real listing pages; ~ = coordinates present but
they are the office or a locality centroid (same value on every listing); ✘ = none in the HTML.

| Site | Platform | Listing access | Osa listings in sitemap | Coords | Price / area in page | Notes |
|---|---|---|---|---|---|---|
| International Surf Properties | custom | HTML, JSON-LD `RealEstateListing` + `GeoCoordinates` | 231 | ✔ parcel-level | area ✔, price in JSON-LD | Best structured source for Matapalo and Pavones |
| Pura Vida Paradise | national IDX ("drawmap") | HTML, `data-lat`/`data-lng` per listing | 539 | ✔ | area ✔, price rendered by JS | Shares listing IDs and coordinates with Coldwell Banker CR and Dominical Real Estate (same feed) |
| Coldwell Banker Costa Rica | same IDX | HTML, Google-maps `q=lat,lng` per listing | 46 | ✔ | area ✔ | robots.txt blocks AI crawlers by name, allows `*` |
| Dominical Real Estate | same IDX | HTML, `data-lat`/`data-lng` per listing | 748 | ✔ | area ✔ | Costa Ballena mostly |
| Costa Ballena Property (RE/MAX We Sell Paradise) | WordPress Houzez | HTML, JSON-LD geo per listing (REST disabled by robots) | 430 | ✔ | area ✔ | Costa Ballena, Sierpe, Palmar |
| Blue Zone Realty | custom (lp-cdn) | HTML, JSON-LD `RealEstateListing` + second `GeoCoordinates` per listing (first one is the office) | 1,088 | ✔ | area ✔ | Uvita-centred, some Osa Peninsula |
| Cari Casas | aggregator | HTML, JSON-LD geo per listing | n/a (crawl by town) | ✔ (origin unknown, may be approximate) | area ✔ | Aggregates agency feeds; dedupe against sources |
| JamesEdition | aggregator | HTML, per-card `data-lat` on index pages | n/a | ✔ approximate | area ✔ | Luxury only; bot-sensitive (403 to plain curl) |
| 7th Heaven Properties | WordPress (custom theme) | HTML, one coordinate pair per detail page | 135 | ✔ probable | area ✔ | 10k-URL sitemap, filter by `/costa-rica/` |
| Osa Pen Realty | classic ASP | HTML, Google-maps link on some listings | n/a (no sitemap) | ✔ on some, ✘ on others | area ✔ | Old site, small inventory, crawl `/property/<id>/…` |
| Osa Land Office | WordPress WpResidence | REST `wp/v2/estate_property` (44 listings: title, link, area) + HTML JSON-LD with price and `PostalAddress` | 45 | ~ office pin on every page | price ✔ (JSON-LD Offer), area ✔ | The most relevant Puerto Jiménez inventory, but no parcel coordinates |
| RE/MAX Jungle Properties | WordPress WpResidence | REST `wp/v2/estate_property` (180 listings) | 96 | ✘ | price ✔, area ✔ | robots allows all |
| Across Borders Realty | WordPress Houzez | REST `wp/v2/properties` (17 listings) with price and size fields | 7 | ✘ (geolocation field holds a placeholder 25.686) | price ✔ | |
| CostaRicaRealEstate.net | WordPress | REST `wp/v2/properties` (1,577 listings, `locations` taxonomy) | 167 | ✘ | area ✔ | Costa Ballena |
| Uvita Luxury | WordPress HomeID | HTML | 483 | ✘ | area ✔ | |
| Osa Tropical Properties | Odoo | HTML (`/property/<slug>-<id>`) | 1,140 | ✘ | price ✔, area ✔ | Largest northern-canton inventory |
| Propiedades.cr | custom | HTML; URL path encodes province/canton/district/locality | 37,108 (all Puntarenas) | ✘ in HTML (map drawn by JS) | price ✔, area ✔ | Spanish; robots blocks AI crawlers by name; mild bot heuristics |
| Encuentra24 | custom | HTML; detail pages intermittently 403 | n/a | ~ locality centroid on some (La Palma pin = La Palma village centroid) | price ✔, area ✔ | Cloudflare; needs slow, cached crawling and may still block |
| re.cr (MLS) | Plone | HTML quick-search pages | n/a | ~ district-level pair | area ✔ | Two different listings carried the identical pair |
| Properties in Costa Rica | custom | HTML | 199 | ✘ | price ✔ | |
| Pavones Realty Pros | WordPress Divi | HTML (`/project/…`) | 110 | ✘ | area ✔ | |
| KC Properties | Wix | HTML (rendered warm-up JSON) | 13 | ~ office pin | area ✔ | |
| Green Homes For Sale | custom | HTML, JSON-LD `RealEstateListing` + `Offer` | 8 Osa | ✘ | ✔ | Tiny Osa inventory |
| The Osa Peninsula Properties | static HTML | one price-list page | n/a | ✘ | area ✔ | Manual: a single page to parse |
| Rain Forest Properties | static HTML | HTML | n/a | ✘ | some | Old site, blocks some clients (406) |
| Costa Rica Pacific Real Estate | Wix | no listing pages found | 0 | ✘ | ✘ | Inventory not on the site |
| MLS Costa Rica | Wix | listings in an embedded IDX, not in HTML | 0 | ✘ | ✘ | Not scrapeable as-is |
| Exclusive Homes Costa Rica | custom | listing links not resolvable from area pages | 0 found | ✘ | — | Needs a manual look |
| BienesOnline | classifieds | paths changed (404s) | n/a | ✘ | — | Low value |
| Eco Realtors CR | WordPress | server drops connections | n/a | — | — | Unreliable host |
| 2 Costa Rica Real Estate | custom | 403 to every non-browser request | — | — | — | Blocked |

## 3. What a scraper would look like

Per site a small adapter (Python, in `backend/osa/scrapers/`) implementing `discover() -> listing URLs`
and `parse(url) -> Listing`. Three adapter families cover almost everything:

1. **WordPress REST** (Osa Land Office, RE/MAX Jungle, Across Borders, CRRE.net): one JSON call per
   page of 100 listings; title, link, area, price (Houzez) come straight out. No HTML parsing.
2. **JSON-LD / data-attribute pages** (ISP, Blue Zone, Costa Ballena, the drawmap IDX trio, Cari,
   7th Heaven): fetch the sitemap, keep URLs matching Osa place names, parse one `<script type=ld+json>`
   or two `data-*` attributes per page.
3. **Plain HTML** (Osa Tropical, Propiedades.cr, Pavones, Uvita Luxury, Properties in CR, Osa Pen,
   Osa Peninsula Properties): CSS selectors per site; the most maintenance.

Common `Listing` record: source, source_id, url, title, price_usd, area_m2, locality text, canton,
lat/lon + `location_quality` (`parcel` | `locality` | `none`), first image, first seen, last seen,
raw description. Stored in SQLite next to parcels; a nightly `uv run python -m osa.scrape` refresh with
one request per 2 seconds per site, ETag/If-Modified-Since where offered, and a 24 h cache.
Dedupe by normalised title + area + price across sites, since the IDX trio and Cari republish the
same lots.

Expected yield: roughly 300 to 600 live land listings in the Osa, Golfito and Costa Ballena cantons,
of which perhaps 150 to 250 carry a parcel-level coordinate.

## 4. The location problem, and the answer to "do we just guess?"

No. The listing feed carries three location grades and the UI treats them differently:

- **Parcel-level coordinate** from the page (ISP, the IDX trio, Costa Ballena, Blue Zone, some Osa Pen,
  7th Heaven, Cari). Clicking the listing drops the pin there and runs the normal reading. Even here
  the pin is the broker's map marker, not a surveyed boundary, so the report says
  "position from the listing's map marker; confirm before relying on slope or river distance".
- **Locality only** (Osa Land Office, RE/MAX Jungle, Osa Tropical, Propiedades.cr, Encuentra24 and
  most others). The listing is placed at the locality from its address or URL path, matched to the
  OSM place nodes already in the data pack (865 settlements) with Nominatim as fallback. On the map it
  shows as a soft circle around the village, sized to the typical radius of that settlement, not as a
  pin. Clicking it runs only the landscape-scale categories that are honest at that scale: seismic
  setting, nearest main road to the village, CNE named-zone flags, climate and rainfall, and nearest
  protected area. Slope, flood distance, height above channel, soil and the maritime zone show as
  "needs the exact location" rather than a colour. Priced-per-m² and area still work.
- **No location** (a handful). Listed with the canton only; no map presence until located.

Upgrading a listing from locality to parcel is a one-click action: open the listing, use the
existing Type corners box with what the broker sends, or drop the pin yourself from the listing photos
and the satellite imagery; the listing then keeps its own coordinates and full reading. The broker's
plano catastrado number is the other route; it resolves to a surveyed polygon through the Registro
Nacional and SNIT, which is still unreachable from this network, so that stays manual for now.

## 5. Terms and manners

- robots.txt: no site disallows `*` outright. Coldwell Banker, Propiedades.cr, Osa Land Office and
  7th Heaven disallow named AI crawlers; Costa Ballena disallows its REST API (use HTML there);
  Pura Vida asks for a 2 s crawl delay. The scraper identifies itself with a real contact UA, honours
  those rules, and never fetches faster than one page every two seconds per host.
- Encuentra24, JamesEdition and 2 Costa Rica Real Estate use Cloudflare challenges and will block or
  throttle. Treat them as best-effort or skip.
- This is a personal, non-commercial index that links back to every source and republishes nothing
  but title, price, area, place and link. That is the use these sites tolerate from search engines;
  it is not a licence to redistribute photos or descriptions.
- Listings go stale. Keep `last_seen`; hide anything not seen for 14 days rather than deleting it.

## 6. Recommended order if this is built

1. ISP, Blue Zone, Costa Ballena, Pura Vida / Coldwell / Dominical (located listings, structured): a day.
2. Osa Land Office, RE/MAX Jungle, Across Borders, CRRE.net via WordPress REST (locality tier): half a day.
3. Osa Tropical Properties and Propiedades.cr HTML adapters (largest inventories, locality tier): a day.
4. The listings page in the app: filters by canton, price, area, location grade; click to map; the
   locality-tier behaviour above; "locate this listing" flow.
5. Cari, 7th Heaven, Osa Pen, Pavones, Uvita Luxury, Properties in CR as time allows.
