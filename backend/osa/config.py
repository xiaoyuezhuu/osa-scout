import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DATA_DIR = Path(os.environ.get("OSA_DATA_DIR") or ROOT / "data")   # a mounted volume in production
DB_PATH = DATA_DIR / "osa_scout.db"
API_KEY = os.environ.get("OSA_API_KEY") or None                     # when set, every /api route needs X-Osa-Key
ALLOWED_ORIGINS = [o.strip() for o in os.environ.get("OSA_ALLOWED_ORIGINS", "http://localhost:3000,http://127.0.0.1:3000").split(",") if o.strip()]
SCHEDULE = os.environ.get("OSA_SCHEDULE", "0") == "1"                # run the nightly crawl and weekly feed in-process

# Region of interest: Osa Peninsula + Canton of Golfito + southern Osa canton
BBOX = {"west": -83.80, "south": 8.20, "east": -82.95, "north": 8.95}
# Map default view (Golfo Dulce centred)
MAP_CENTER = {"lat": 8.58, "lon": -83.35, "zoom": 10.2}

# Planar CRS for metric distances: CR05 / CRTM05
METRIC_CRS = "EPSG:5367"

# ---- Data-pack sources (all keyless; verified 2026-12-10, see docs/research/feasibility.md)
DEM_URL = (
    "https://copernicus-dem-30m.s3.amazonaws.com/"
    "Copernicus_DSM_COG_10_N08_00_W084_00_DEM/Copernicus_DSM_COG_10_N08_00_W084_00_DEM.tif"
)
HANSEN_LOSSYEAR_URL = (
    "https://storage.googleapis.com/earthenginepartners-hansen/GFC-2024-v1.12/"
    "Hansen_GFC-2024-v1.12_lossyear_10N_090W.tif"
)
LHASA_URL = "https://gpm.nasa.gov/sites/default/files/downloads/global-landslide-susceptibility-map-2-27-23.tif"
GEM_FAULTS_URL = (
    "https://raw.githubusercontent.com/GEMScienceTools/gem-global-active-faults/master/"
    "geojson/gem_active_faults_harmonized.geojson"
)
GEOFABRIK_PBF_URL = "https://download.geofabrik.de/central-america/costa-rica/costa-rica-latest.osm.pbf"
GLOFAS_BASE = "https://data.source.coop/nlebovits/jrc-glofas"
GLOFAS_TILE = "ID48_N10_W90"
GLOFAS_FILES = {
    "glofas_rp10_class": f"{GLOFAS_BASE}/hazard-rp10/{GLOFAS_TILE}/{GLOFAS_TILE}_RP10_depth_reclass.tif",
    "glofas_rp100_class": f"{GLOFAS_BASE}/hazard-rp100/{GLOFAS_TILE}/{GLOFAS_TILE}_RP100_depth_reclass.tif",
    "glofas_rp100_depth": f"{GLOFAS_BASE}/depth-rp100/{GLOFAS_TILE}/{GLOFAS_TILE}_RP100_depth.tif",
}

CNE_BASE = "https://services8.arcgis.com/XvhbIGOePiqXJBao/arcgis/rest/services"
CNE_LAYERS = {
    # key: (service name, layer index, human label)
    "cne_flood_potential": ("Áreas_con_potencial_de_inundación", 0, "CNE: áreas con potencial de inundación"),
    "cne_coastal_flood": ("Áreas_costeras_inundables", 0, "CNE: áreas costeras inundables"),
    "cne_flood_tr25": ("Amenaza_Sismo_Inundación_WFL1", 0, "CNE: amenaza inundación Tr 25 años"),
    "cne_flood_tr50": ("Amenaza_Sismo_Inundación_WFL1", 1, "CNE: amenaza inundación Tr 50 años"),
    "cne_flood_tr100": ("Amenaza_Sismo_Inundación_WFL1", 2, "CNE: amenaza inundación Tr 100 años"),
    "cne_landslides": ("Deslizamientos_", 0, "CNE: deslizamientos"),
    "cne_landslide_crowns": ("Coronas_de_deslizamiento", 0, "CNE: coronas de deslizamiento"),
    "cne_faults": ("Fallas", 0, "CNE: fallas"),
    "cne_cyclone_bands": ("CR_Ciclonesinfluencia_CR_franjasCiclonInfluencia_1", 0, "CNE: franjas de influencia ciclónica"),
}

# Live APIs
SOILGRIDS_URL = "https://rest.isric.org/soilgrids/v2.0/properties/query"
SOILGRIDS_CLASS_URL = "https://rest.isric.org/soilgrids/v2.0/classification/query"
USGS_URL = "https://earthquake.usgs.gov/fdsnws/event/1/query"
OPEN_METEO_ARCHIVE = "https://archive-api.open-meteo.com/v1/archive"
OPEN_METEO_CLIMATE = "https://climate-api.open-meteo.com/v1/climate"
NOMINATIM_URL = "https://nominatim.openstreetmap.org/search"
USER_AGENT = "osa-scout/0.1 (personal land research tool)"

# CNE narrative zones from the canton hazard documents already reviewed by the owner.
CNE_NAMED_ZONES = {
    "osa_flood": ["Vergel", "Caña Blanca", "Palmar Norte", "Palmar Sur", "Cortés", "Delicias", "La Navidad",
                  "Pavón", "Sierpe", "Finca 12", "Ciudad Cortés", "Tres Ríos", "Coronado", "Uvita"],
    "golfito_flood": ["Bambú", "Puerto Jiménez", "Tigre", "Dos Brazos", "Agujas", "Esquinas", "Piedras Blancas",
                      "Río Claro", "Villa Briceño", "Finca 29", "Cotos", "La Unión", "INVU", "La Campiña",
                      "Conte", "La Vaca", "Pueblo de Dios", "Zaragoza"],
    "golfito_landslide": ["Gamba", "Finca Nubes", "Golfito", "Kilómetro 7", "Bajo Cedros", "Bajo Bonita",
                          "Dos Brazos", "Sirena", "Río Claro"],
    "liquefaction": ["Dominical", "Bahía", "Piñuela", "Tortuga Abajo", "Chácara", "Punta Mala", "Delicias",
                     "Cortés", "Puerto Pilón", "Manzanillo", "Zancudo", "Puntarenitas", "Golfito", "Carate",
                     "Jiménez", "Lajitas", "Agujas"],
}
