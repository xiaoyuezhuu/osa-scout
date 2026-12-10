// Key settlements and landmarks, coordinates from OpenStreetMap via Nominatim (settlement features), 2026-12-10.
// Curated anchors shown at every zoom; villages and hamlets come from OSM place nodes in the data pack.
export interface Place { name: string; lat: number; lon: number; tier: 1 | 2; kind?: "town" | "village" | "landmark" }

export const PLACES: Place[] = [
  { name: "Puerto Jiménez", lat: 8.5354, lon: -83.3061, tier: 1, kind: "town" },
  { name: "Golfito", lat: 8.6395, lon: -83.1692, tier: 1, kind: "town" },
  { name: "Agujitas · Bahía Drake", lat: 8.6891, lon: -83.6645, tier: 1, kind: "town" },
  { name: "Sierpe", lat: 8.8619, lon: -83.4711, tier: 1, kind: "town" },
  { name: "Palmar Norte", lat: 8.9620, lon: -83.4564, tier: 1, kind: "town" },
  { name: "Puerto Cortés", lat: 8.9648, lon: -83.5243, tier: 1, kind: "town" },
  { name: "Uvita", lat: 9.1731, lon: -83.7364, tier: 1, kind: "town" },
  { name: "Cabo Matapalo", lat: 8.3748, lon: -83.2914, tier: 1, kind: "landmark" },
];

/** Plain-language meaning of an OSM protected-area name for the warning banner. Not a legal opinion. */
export function protectedMeaning(name: string): string {
  const n = name.toLowerCase();
  if (n.includes("parque nacional")) return "National park: state land under SINAC. It cannot be bought or built on.";
  if (n.includes("humedal")) return "Protected wetland: no drainage, fill or construction; title may exist but use is frozen by SINAC.";
  if (n.includes("reserva forestal")) return "Forest reserve: private titles exist inside it, but clearing and building need SINAC permits and are heavily restricted. Verify the title's history before anything else.";
  if (n.includes("refugio")) return "Wildlife refuge: some refuges mix state and private land. Any sale needs SINAC confirmation of the category and of what can be built.";
  return "Protected boundary per OpenStreetMap. Confirm the SINAC category before considering it.";
}
