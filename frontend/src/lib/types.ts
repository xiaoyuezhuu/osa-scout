export type Level = "green" | "amber" | "red" | "none";

export interface Category {
  level: Level;
  headline: string;
  reasons: string[];
  data: Record<string, unknown>;
}

export interface RiskReport {
  lat: number;
  lon: number;
  in_water?: boolean;
  in_region: boolean;
  place: { display_name?: string; locality?: string; district?: string; canton?: string; error?: string } | null;
  named_zone_flags: { zone: string; category: string; matched: string }[];
  categories: Record<string, Category>;
  overall: { level: Level; score: number | null; red: string[]; amber: string[]; coverage: string };
  rainfall: { annual_mm?: Record<string, number>; mean_annual_mm?: number; max_daily_mm?: number; max_daily_date?: string; source?: string; error?: string } | null;
  cyclone_band?: Record<string, unknown> | null;
  climate?: ClimateProjection | null;
  scale?: { grade: "parcel" | "locality"; place?: string | null; radius_m?: number | null; note: string };
  polygon?: { area_m2?: number; area_ha?: number; perimeter_m?: number; elevation_min_m?: number | null; elevation_max_m?: number | null; corners?: [number, number][]; bounds?: number[]; samples?: number; note?: string; error?: string };
}

export interface ClimateProjection {
  models: Record<string, { precip_1991_2000_mm: number | null; precip_2041_2050_mm: number | null; precip_change_pct: number | null; days_over_50mm_1991_2000: number | null; days_over_50mm_2041_2050: number | null; tmax_change_c: number | null }>;
  precip_change_pct_range: [number, number] | null;
  models_wetter: number;
  models_drier: number;
  source: string;
  error?: string;
}

export interface Parcel {
  id: number;
  name: string;
  lat: number;
  lon: number;
  polygon: GeoJSON.Polygon | null;
  area_m2: number | null;
  price_usd: number | null;
  listing_url: string | null;
  notes: string | null;
  status: "watching" | "visited" | "shortlist" | "rejected";
  risk: RiskReport | null;
  risk_at: string | null;
  created_at: string;
  updated_at: string;
  rating?: Rating;
}

export interface Rating {
  overall: number | null;
  land: number | null;
  value: number | null;
  listing: number;
  notes: { land: string; value: string; listing: string };
  asks: string[];
  weights: { land: number; value: number; listing: number };
}

export const CATEGORY_LABELS: Record<string, string> = {
  elevation: "Elevation",
  slope: "Slope & landform",
  flood: "Flood",
  landslide: "Landslide",
  seismic: "Seismic & faults",
  soil: "Soil",
  forest: "Forest cover",
  protected: "Protected areas",
  coast: "Coast & maritime zone",
  access: "Access & roads",
};

export const CATEGORY_ORDER = ["flood", "landslide", "slope", "elevation", "seismic", "soil", "coast", "protected", "access", "forest"];

export const ZONE_CATEGORY_LABELS: Record<string, string> = {
  osa_flood: "CNE Osa flood list",
  golfito_flood: "CNE Golfito flood / mudflow list",
  golfito_landslide: "CNE Golfito landslide list",
  liquefaction: "CNE liquefaction / amplification list",
};

export type LocationGrade = "parcel" | "locality" | "manual" | "none";

export interface Listing {
  id: number;
  source: string;
  source_id: string;
  url: string;
  title: string;
  price_usd: number | null;
  area_m2: number | null;
  price_per_m2: number | null;
  lat: number | null;
  lon: number | null;
  location_grade: LocationGrade;
  locality: string | null;
  canton: string | null;
  area: "Osa Peninsula" | "Golfito & Pavones" | "Costa Ballena" | null;
  description: string;
  image: string | null;
  land_types: string[];
  kind: "land" | "land+building" | "unknown";
  tenure: "titled" | "concession" | "mixed" | "unknown";
  place_name: string | null;
  place_radius_m: number | null;
  manual_polygon: GeoJSON.Polygon | null;
  risk: RiskReport | null;
  risk_at: string | null;
  first_seen: string;
  last_seen: string;
  is_new: boolean;
}

export interface ListingFacets {
  total: number;
  by_source: Record<string, number>;
  by_grade: Record<string, number>;
  by_canton: Record<string, number>;
  by_area: Record<string, number>;
  by_kind: Record<string, number>;
  by_tenure: Record<string, number>;
  by_land_type: Record<string, number>;
  last_run: { at: string; stats: { source: string; listings: number; located: number; seconds: number }[] } | null;
  new_7d: number;
  runs: { at: string }[];
  sources: Record<string, string>;
}

export const LAND_TYPES = ["beachfront", "beach", "ocean view", "rainforest", "river", "mountain", "farm", "town lot"];
export const GRADE_LABELS: Record<LocationGrade, string> = { parcel: "located by the listing", manual: "located by you", locality: "placed at the village", none: "no location" };

export const AREAS = ["Osa Peninsula", "Golfito & Pavones", "Costa Ballena"] as const;
