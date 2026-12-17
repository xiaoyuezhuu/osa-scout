"use client";

import { useEffect, useState } from "react";
import { api } from "@/lib/api";

type Item = { name: string; url: string; what: string; res?: string };
type Group = { group: string; items: Item[]; note?: string };

const SOURCES: Group[] = [
  { group: "Terrain", items: [
    { name: "Copernicus GLO-30 DEM (AWS Open Data)", url: "https://registry.opendata.aws/copernicus-dem/", what: "Elevation, slope, aspect, ridge/bowl landform, height above channel, outline elevation range", res: "30 m" },
    { name: "AWS Terrain Tiles (Mapzen)", url: "https://registry.opendata.aws/terrain-tiles/", what: "Hillshade relief on the map", res: "tiles" },
  ]},
  { group: "Official hazard mapping", items: [
    { name: "CNE ArcGIS feature services", url: "https://cnecr.maps.arcgis.com/apps/webappviewer/index.html?id=dc10ab2dd8144689b9447865514ac775", what: "Flood-potential areas, coastal floodable areas, 25/50/100-year flood zones, landslides, landslide crowns, faults, cyclone bands", res: "vector" },
    { name: "CNE canton hazard documents (Osa, Golfito)", url: "https://www.cne.go.cr/", what: "Named flood, landslide and liquefaction localities, matched against the reverse-geocoded place name", res: "list" },
  ]},
  { group: "Models and global datasets", items: [
    { name: "JRC GloFAS v2.1.2 flood hazard", url: "https://data.jrc.ec.europa.eu/dataset/da4d7f64-a5c3-403f-bd2b-11a97176031e", what: "10- and 100-year riverine flood class and depth for large rivers (Térraba, Sierpe, Coto)", res: "90 m" },
    { name: "NASA LHASA landslide susceptibility", url: "https://gpm.nasa.gov/landslides/projects.html", what: "Susceptibility class 0–5", res: "~1 km" },
    { name: "GEM Global Active Faults", url: "https://github.com/GEMScienceTools/gem-global-active-faults", what: "Distance to the nearest active fault and its slip type", res: "vector" },
    { name: "USGS ComCat", url: "https://earthquake.usgs.gov/earthquakes/search/", what: "M5+ count within 100 km since 2000; largest events since 1900", res: "catalogue" },
    { name: "ISRIC SoilGrids v2.0", url: "https://soilgrids.org/", what: "Clay, sand, silt, bulk density 0–30 cm; WRB class", res: "250 m" },
    { name: "Hansen Global Forest Change 2024", url: "https://storage.googleapis.com/earthenginepartners-hansen/GFC-2024-v1.12/download.html", what: "Canopy loss 2001–2024 within 500 m (shown, not scored)", res: "30 m" },
  ]},
  { group: "Water, roads, boundaries, places", items: [
    { name: "OpenStreetMap (Geofabrik extract)", url: "https://download.geofabrik.de/central-america/costa-rica.html", what: "Rivers and streams, coastline (200 m maritime zone reference), protected-area boundaries, roads with surface tags, settlements", res: "vector" },
    { name: "Nominatim", url: "https://nominatim.openstreetmap.org/", what: "Search and reverse geocoding", res: "–" },
  ]},
  { group: "Climate", items: [
    { name: "Open-Meteo archive (ERA5-Land)", url: "https://open-meteo.com/en/docs/historical-weather-api", what: "Annual rainfall 2015–2024 and wettest day", res: "~9 km" },
    { name: "Open-Meteo climate (CMIP6 HighResMIP)", url: "https://open-meteo.com/en/docs/climate-api", what: "Six-model spread of 2040s rainfall, heavy-rain days and Tmax vs the 1990s", res: "downscaled" },
    { name: "World Bank Climate Change Knowledge Portal", url: "https://climateknowledgeportal.worldbank.org/country/costa-rica", what: "National CMIP6 projections: rainfall, heavy-rain days, temperature", res: "country" },
    { name: "NASA / IPCC AR6 Sea Level Projection Tool", url: "https://sealevel.nasa.gov/ipcc-ar6-sea-level-projection-tool", what: "Regional sea-level projections to 2150 for any ocean point", res: "regional" },
    { name: "NOAA IBTrACS", url: "https://www.ncei.noaa.gov/products/international-best-track-archive", what: "Historical tropical-cyclone tracks (East Pacific and Atlantic basins)", res: "tracks" },
  ]},
];

const GUIDES: Group[] = [
  { group: "Buying land in Costa Rica: the law and the process", items: [
    { name: "Titled vs. concession land, explained (Expat Properties CR)", url: "https://www.expatpropertiescr.com/guides/can-foreigners-buy-property-in-costa-rica/", what: "The single most important distinction: fee-simple title anyone can own, versus the 200 m maritime zone where foreigners with under five years' residency cannot hold a concession" },
    { name: "Maritime Zone & concession property (Real Estate Grupo)", url: "https://realestategrupo.com/maritime-zone-concession-costa-rica-explained/", what: "How the 50 m public zone and 150 m restricted zone work, canon payments, municipal plans" },
    { name: "Costa Rica Maritime Zone guide (Coldwell Banker)", url: "https://www.coldwellbankercostarica.com/article/costa-rica-maritime-zone-guide", what: "Plain-English walkthrough of Ley 6043 with examples" },
    { name: "Buying property in Costa Rica as a foreigner, 2026 (Costa Rica Real Estate CR)", url: "https://costaricarealestatecr.com/blog/buying-property-in-costa-rica/", what: "Offer, due diligence, escrow, transfer taxes, closing costs, holding through an S.A. or S.R.L." },
    { name: "Buying property in Costa Rica: a foreigner's guide (Drink Tea & Travel)", url: "https://drinkteatravel.com/buying-property-in-costa-rica/", what: "Independent, non-broker perspective on the steps and the traps" },
    { name: "Registro Nacional (official)", url: "https://www.rnpdigital.com/", what: "Title search by folio real, plano catastrado lookup, liens and annotations. Do this before paying a deposit" },
    { name: "SETENA (official)", url: "https://www.setena.go.cr/", what: "Environmental viability permits; required for most construction outside towns and anywhere near forest or water" },
    { name: "SINAC (official)", url: "https://www.sinac.go.cr/", what: "Protected-area categories, forest-cutting permits, confirmation of whether a lot touches a reserve or refuge" },
    { name: "Municipalidad de Osa (official)", url: "https://www.gobiernolocalosa.go.cr/", what: "Uso de suelo certificates, municipal plan regulador, property tax for the canton of Osa (Sierpe, Drake, Palmar, Cortés, Uvita)" },
  ], note: "Puerto Jiménez became its own canton in 2022 and Golfito remains separate; ask the respective municipality for uso de suelo. Always use your own lawyer, not the seller's, and an escrow company licensed by SUGEF." },
  { group: "Residency", items: [
    { name: "Dirección General de Migración y Extranjería (official)", url: "https://www.migracion.go.cr/", what: "The authority; forms and current requirements" },
    { name: "Investor vs. rentista vs. pensionado compared (Golden Harbors, 2026)", url: "https://goldenharbors.com/articles/costa-rica-residency-comparison", what: "Pensionado US$1,000/month pension; rentista US$2,500/month for two years; inversionista US$150,000 in real estate, business or securities. Temporary residency converts to permanent after three years" },
    { name: "ARCR, Association of Residents of Costa Rica", url: "https://www.arcr.cr/", what: "Member association that walks expats through residency, CAJA enrolment, driving licences and banking" },
  ]},
  { group: "Living in Costa Rica", items: [
    { name: "Costa Rica Handbook: best places to live for expats", url: "https://thecostaricahandbook.com/", what: "Region-by-region comparison with honest notes on the Osa's limited services" },
    { name: "Costa Rica regional guide for expats (Costa Rica Expat Properties)", url: "https://www.costaricaexpatproperties.com/where-to-live-in-costa-rica", what: "Where each kind of expat ends up, and why" },
    { name: "The Tico Times", url: "https://ticotimes.net/", what: "English-language national news; real estate, residency and weather emergencies" },
  ]},
  { group: "The Osa specifically", items: [
    { name: "Is the Osa Peninsula still off the grid in 2026? (Tico Guide)", url: "https://ticoguide.com/blog/destinations/osa-peninsula-still-grid-2026", what: "Current state of power, internet, roads and the growing families-with-kids community in Puerto Jiménez" },
    { name: "Lonely Planet guide to Península de Osa", url: "https://www.lonelyplanet.com/articles/guide-to-osa-peninsula-costa-rica", what: "The lay of the land: Puerto Jiménez, Drake, Matapalo, Carate, Corcovado access" },
    { name: "Osa Conservation", url: "https://osaconservation.org/", what: "The region's main conservation NGO; its reports describe the rivers, forests and restoration areas you will be living among" },
    { name: "Osa Tourism (Cámara de Turismo)", url: "https://www.osatourism.com/", what: "Community directory, seasons, how to get there" },
  ]},
];

const LISTINGS: Group[] = [
  { group: "Osa Peninsula · Puerto Jiménez, Cabo Matapalo, Carate", items: [
    { name: "Osa Land Office", url: "https://osalandoffice.com/", what: "Longest-standing office in Puerto Jiménez (35 years), at the airstrip. Titled lots, forest acreage, Matapalo, Carate, Drake. Also listed on the national MLS" },
    { name: "The Osa Peninsula Properties / Rarewood", url: "https://theosapeninsulaproperties.com/", what: "Puerto Jiménez office; lots, farm and forest land, Golfo Dulce coast; publishes a price list and builds" },
    { name: "Costa Rica Pacific Real Estate", url: "https://www.costaricapacificrealestate.com/", what: "Osa Peninsula and Puerto Jiménez focus, from jungle lots to lodges" },
    { name: "Osa Pen Realty", url: "https://www.osapenrealty.com/", what: "Small local office south of town toward Matapalo" },
    { name: "International Surf Properties", url: "https://internationalsurfproperties.com/", what: "Matapalo and Pavones titled land, surf-oriented; useful buying guide on the site" },
    { name: "Exclusive Homes Costa Rica · Osa pages", url: "https://www.exclusivehomescostarica.com/areas/osa-peninsula-real-estate", what: "Upper-end lots and estates across the peninsula" },
    { name: "Blue Zone Realty International", url: "https://bluezonerealty.com/", what: "Uvita-based, carries Osa Peninsula and Matapalo beachfront listings" },
  ]},
  { group: "Golfo Dulce east · Golfito, Playa Zancudo, Pavones, Pilón", items: [
    { name: "RE/MAX Jungle Properties", url: "https://remaxjungle.com/", what: "Golfito office (Km 1); Golfito, Zancudo, Pavones, Golfo Dulce and the Osa canton" },
    { name: "Pavones Realty Pros", url: "https://pavonesrealtypros.com/", what: "Pavones, Pilón, Zancudo and Golfito; beachfront and off-grid jungle land" },
    { name: "KC Properties Costa Rica", url: "https://www.kcpropertiescostarica.com/", what: "Zancudo, Pavones, Golfito; vacant land and beach houses" },
    { name: "Across Borders Realty & Property Management", url: "https://www.acrossbordersrealty.com/", what: "Golfo Dulce specialist with property management" },
    { name: "Rain Forest Properties", url: "https://www.rainforestproperties.com/", what: "Golfito and San Vito; remote forest and farm land (site blocks some browsers; try again if it refuses)" },
  ]},
  { group: "Drake Bay · Sierpe · Rancho Quemado", items: [
    { name: "Eco Realtors CR", url: "https://ecorealtorscr.com/", what: "Drake Bay beachfront and forest lots" },
    { name: "Pura Vida Paradise · Drake Bay", url: "https://www.puravidaparadise.com/property-for-sale/in/drake+bay", what: "National agency with a Drake Bay page" },
    { name: "Coldwell Banker Costa Rica · Drake Bay, Sierpe, Golfito, Palmar", url: "https://www.coldwellbankercostarica.com/real-estate/drake-bay-costa-rica", what: "Franchise network; large fincas between Sierpe and Drake, Golfito estates, Palmar farms" },
  ]},
  { group: "Costa Ballena · Dominical, Uvita, Ojochal, Cortés (northern canton of Osa)", items: [
    { name: "Osa Tropical Properties", url: "https://osatropicalproperties.com/", what: "Since 2004; Uvita, Dominical, Ojochal; the most complete inventory for the northern canton" },
    { name: "Costa Ballena Property · RE/MAX We Sell Paradise", url: "https://www.costaballenaproperty.com/", what: "Ojochal office; also covers Tres Ríos, Ciudad Cortés, Palmar Norte and Sierpe" },
    { name: "Dominical Real Estate", url: "https://www.dominicalrealty.com/", what: "Dominical, Uvita, Ojochal lots and homes" },
    { name: "2 Costa Rica Real Estate · Osa pages", url: "https://www.2costaricarealestate.com/areas/osa-peninsula-real-estate", what: "Lot-focused search for Uvita, Dominical, Ojochal and the peninsula" },
    { name: "Uvita Luxury", url: "https://www.uvitaluxury.com/", what: "Higher-end; occasionally Matapalo and peninsula acreage" },
    { name: "CostaRicaRealEstate.net", url: "https://costaricarealestate.net/", what: "Dominical-based brokerage directory" },
  ]},
  { group: "National portals and the MLS", items: [
    { name: "re.cr / mls.re.cr (Costa Rica MLS)", url: "https://www.re.cr/", what: "Verified listings from licensed agencies, searchable by canton; the closest thing to a national MLS. Quick search: lots, land & farms under US$75k" },
    { name: "MLS Costa Rica", url: "https://www.mlscr.com/", what: "Second MLS-style aggregator used by many south-Pacific agents" },
    { name: "Properties in Costa Rica · Osa Peninsula", url: "https://www.propertiesincostarica.com/osa-peninsula.html", what: "Long-running aggregator with a dedicated Osa page" },
    { name: "Encuentra24 · lots and land, Puerto Jiménez", url: "https://www.encuentra24.com/costa-rica-en/real-estate-for-sale-lots-land/puntarenas-provincia-puerto-jimenez", what: "The country's biggest classifieds site; agents and private Tico sellers, often the cheapest raw land. Filter by canton" },
    { name: "7th Heaven Properties · Osa Peninsula", url: "https://www.7thheavenproperties.com/real-estate/osa-peninsula/", what: "Caribbean/Central America luxury aggregator; large estates and beachfront" },
    { name: "JamesEdition · Osa Peninsula", url: "https://www.jamesedition.com/real_estate/osa-peninsula", what: "International luxury aggregator (asks you to prove you are human)" },
    { name: "Green Homes For Sale", url: "https://www.greenhomesforsale.com/", what: "Off-grid and eco listings worldwide; occasional Osa jungle properties" },
  ]},
  { group: "Spanish-language classifieds (Tico sellers, cheaper, less vetted: verify title first)", items: [
    { name: "Propiedades.cr · terrenos Golfito", url: "https://propiedades.cr/es/venta-terreno-golfito", what: "National portal; change the canton in the URL or search for Puerto Jiménez and Osa" },
    { name: "Cari Casas · Puerto Jiménez", url: "https://casas.cari.co.cr/casas/puerto-jimenez", what: "Classifieds aggregator by town" },
    { name: "BienesOnline Costa Rica", url: "https://www.bienesonline.co.cr/", what: "Fincas and lotes; search 'Península de Osa'" },
  ], note: "Facebook Marketplace and local groups (search 'Puerto Jiménez compra y venta', 'Osa Peninsula real estate') carry owner-direct lots that never reach the portals. Treat them as leads to run through Registro Nacional, not as listings." },
];

function Section({ g, open, onToggle }: { g: Group; open: boolean; onToggle: () => void }) {
  return (
    <div className="border-b hairline">
      <button onClick={onToggle} className="w-full flex items-baseline justify-between py-4 text-left group">
        <span className="font-display text-2xl text-beige group-hover:text-chartreuse transition">{g.group}</span>
        <span className="text-dust text-sm">{open ? "–" : "+"} <span className="text-[11px] tracking-[0.14em] uppercase">{g.items.length}</span></span>
      </button>
      {open && (
        <ul className="pb-4">
          {g.items.map((s) => (
            <li key={s.name} className="py-2.5 flex gap-6 border-t hairline">
              <div className="flex-1">
                <a href={s.url} target="_blank" rel="noreferrer" className="font-display text-lg text-beige hover:text-chartreuse transition">{s.name} <span className="text-sm text-dust">↗</span></a>
                <p className="text-[12.5px] text-mist leading-relaxed">{s.what}</p>
              </div>
              {s.res && <span className="text-[11px] text-dust whitespace-nowrap pt-2">{s.res}</span>}
            </li>
          ))}
          {g.note && <li className="pt-3 text-[12px] text-dust italic">{g.note}</li>}
        </ul>
      )}
    </div>
  );
}

const TABS = [
  { key: "sources", label: "Sources", intro: "Every number in a reading traces to one of these. Expand a group to see what each dataset contributes and at what resolution." },
  { key: "guides", label: "Guides", intro: "Reading for the purchase itself: the law, the process, residency, and what living on the Osa actually involves." },
  { key: "listings", label: "Where to find land", intro: "Every agency and portal found carrying land in the Osa, Golfo Dulce and Costa Ballena, checked to be live in December 2026. Paste a listing's coordinates into Type corners on the map to read the lot." },
] as const;
type TabKey = (typeof TABS)[number]["key"];

export default function Resources() {
  const [tab, setTab] = useState<TabKey>("listings");
  const [open, setOpen] = useState<Record<string, boolean>>({});
  const [h, setH] = useState<{ built: string | null; missing: string[] } | null>(null);
  useEffect(() => { api.health().then((x) => setH(x.datapack)).catch(() => setH({ built: null, missing: ["api offline"] })); }, []);
  const groups = tab === "sources" ? SOURCES : tab === "guides" ? GUIDES : LISTINGS;
  const isOpen = (k: string) => open[`${tab}:${k}`] ?? (tab !== "sources");
  const toggle = (k: string) => setOpen({ ...open, [`${tab}:${k}`]: !isOpen(k) });
  const t = TABS.find((x) => x.key === tab)!;
  return (
    <div className="flex-1 overflow-y-auto scroll-thin">
      <div className="max-w-3xl mx-auto px-4 md:px-6 py-8 md:py-12">
        <p className="eyebrow">Resources</p>
        <h1 className="font-display text-3xl md:text-5xl font-light text-beige mt-2">Provenance, law, and where the land is listed.</h1>
        <div className="mt-8 flex gap-1 border-b hairline">
          {TABS.map((x) => (
            <button key={x.key} onClick={() => setTab(x.key)} className={`px-4 py-2 text-[11px] tracking-[0.18em] uppercase -mb-px border-b-2 transition ${tab === x.key ? "border-chartreuse text-chartreuse" : "border-transparent text-dust hover:text-mist"}`}>{x.label}</button>
          ))}
        </div>
        <p className="mt-5 text-[13.5px] text-mist leading-relaxed">{t.intro}</p>
        {tab === "sources" && (
          <p className="mt-2 text-[12px] text-dust">Where a layer has no value at a point the category reads “no data” rather than a guessed colour. Data pack {h?.built ? `built ${h.built}` : "not built"}{h?.missing?.length ? ` · missing: ${h.missing.join(", ")}` : ""}.</p>
        )}
        <div className="mt-6">
          {groups.map((g) => <Section key={g.group} g={g} open={isOpen(g.group)} onToggle={() => toggle(g.group)} />)}
        </div>
        {tab === "listings" && (
          <p className="mt-8 text-[12px] text-dust leading-relaxed">Not listed: Point2Homes Costa Rica closed in 2024; Golfito Realty, JJ Properties and American-European did not respond when checked. Brokers in Costa Rica are not licensed the way they are in the US; a listing on an agency site is not a title check.</p>
        )}
      </div>
    </div>
  );
}
