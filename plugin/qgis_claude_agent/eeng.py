"""Google Earth Engine para el agente (v0.7.0).

Logica pura (validacion, presets, indices, fechas, regiones, limites, errores) y pegamento con la
libreria `earthengine-api`, que se recibe como argumento `ee` para poder probarlo sin la libreria
real. La libreria NO viene con el plugin: se instala con pip en <perfil>/claude_agent/lib (sobrevive a
las actualizaciones del plugin) y se anade AL FINAL de sys.path, para no tapar paquetes de QGIS.

El plugin nunca lee ni guarda el token de Earth Engine: lo hace `ee.Initialize()` con el archivo de
credenciales que crea `ee.Authenticate()` (~/.config/earthengine/credentials). Solo se lee de ese
archivo la clave `project` (el id del proyecto de Google Cloud, que no es un secreto).
"""
import calendar
import csv
import datetime
import json
import math
import os
import re
import sys

from . import geodata

EE_PACKAGE = "earthengine-api"
MAX_VERTICES = 150_000            # vertices de las geometrias que se envian a Earth Engine
MAX_FEATURES = 500                # entidades de una capa para estadisticas
MAX_REGION_JSON = 4_000_000       # bytes de GeoJSON enviados
MAX_PERIODS = 366                 # periodos de una serie temporal
MAX_ROWS_REPLY = 60               # filas que se devuelven al agente (el CSV lleva todas)
DOWNLOAD_BYTES_LIMIT = 32 * 1024 * 1024    # tope de Earth Engine por getDownloadURL (~32 MB)
MAX_IMAGES_WARN = 3000
ACTIONS = ("estado", "instalar", "autenticar", "configurar", "info", "capa", "estadisticas", "descargar", "ejecutar", "exportar", "tareas")


class EeError(Exception):
    """Error esperado: el mensaje se le muestra tal cual al agente."""


# ====================================================================== presets
PALETTES = {
    "ndvi": ["#d73027", "#fc8d59", "#fee08b", "#d9ef8b", "#91cf60", "#1a9850"],
    "agua": ["#ffffff", "#bdd7e7", "#6baed6", "#2171b5", "#08306b"],
    "terreno": ["#006400", "#8fbc8f", "#f5deb3", "#a0522d", "#ffffff"],
    "lluvia": ["#ffffff", "#a6bddb", "#3690c0", "#034e7b"],
    "calor": ["#ffffb2", "#fecc5c", "#fd8d3c", "#e31a1c", "#800026"],
    "verde": ["#f7fcb9", "#addd8e", "#31a354", "#006837"],
    "gris": ["#000000", "#ffffff"],
}
WORLDCOVER_PALETTE = ["#006400", "#ffbb22", "#ffff4c", "#f096ff", "#fa0000", "#b4b4b4", "#f0f0f0", "#0064c8", "#0096a0", "#00cf75", "#fae6a0"]
DYNAMICWORLD_PALETTE = ["#419bdf", "#397d49", "#88b053", "#7a87c6", "#e49635", "#dfc35a", "#c4281b", "#a59b8f", "#b39fe1"]

# Bandas por significado para cada sensor (para los indices).
SENSOR_BANDS = {
    "s2": {"blue": "B2", "green": "B3", "red": "B4", "nir": "B8", "swir1": "B11", "swir2": "B12"},
    "l89": {"blue": "SR_B2", "green": "SR_B3", "red": "SR_B4", "nir": "SR_B5", "swir1": "SR_B6", "swir2": "SR_B7"},
}
# nombre -> (tipo, definicion, min, max, paleta)
INDICES = {
    "ndvi": ("nd", ("nir", "red"), -0.2, 0.9, "ndvi"),
    "ndwi": ("nd", ("green", "nir"), -0.5, 0.5, "agua"),
    "mndwi": ("nd", ("green", "swir1"), -0.5, 0.8, "agua"),
    "nbr": ("nd", ("nir", "swir2"), -0.5, 0.8, "calor"),
    "ndbi": ("nd", ("swir1", "nir"), -0.5, 0.5, "calor"),
    "evi": ("expr", "2.5 * (nir - red) / (nir + 6 * red - 7.5 * blue + 1)", 0.0, 1.0, "ndvi"),
    "savi": ("expr", "1.5 * (nir - red) / (nir + red + 0.5)", 0.0, 1.0, "ndvi"),
}

PRESETS = {
    "sentinel2": {
        "desc": "Sentinel-2 SR armonizado (10 m, desde 2017): color, indices; mascara de nubes con SCL.",
        "ids": ["COPERNICUS/S2_SR_HARMONIZED"], "tipo": "coleccion", "sensor": "s2", "escala_m": 10, "reductor": "median",
        "nubes": "CLOUDY_PIXEL_PERCENTAGE", "mascara": "scl", "optico": "B.*", "factor": (0.0001, 0.0),
        "vis": {"bandas": ["B4", "B3", "B2"], "min": 0.0, "max": 0.3},
    },
    "landsat": {
        "desc": "Landsat 8 y 9 Collection 2 nivel 2 (30 m, desde 2013); mascara de nubes con QA_PIXEL.",
        "ids": ["LANDSAT/LC08/C02/T1_L2", "LANDSAT/LC09/C02/T1_L2"], "tipo": "coleccion", "sensor": "l89", "escala_m": 30, "reductor": "median",
        "nubes": "CLOUD_COVER", "mascara": "qa_pixel", "optico": "SR_B.", "factor": (0.0000275, -0.2),
        "vis": {"bandas": ["SR_B4", "SR_B3", "SR_B2"], "min": 0.0, "max": 0.3},
    },
    "sentinel1": {
        "desc": "Sentinel-1 radar GRD (10 m), modo IW, polarizacion VV (decibelios).",
        "ids": ["COPERNICUS/S1_GRD"], "tipo": "coleccion", "sensor": None, "escala_m": 10, "reductor": "mean", "nubes": None, "mascara": None,
        "filtros": [("instrumentMode", "IW"), ("polarizacion", "VV")], "vis": {"bandas": ["VV"], "min": -25.0, "max": 0.0, "paleta": "gris"},
    },
    "srtm": {
        "desc": "SRTM 30 m (elevacion en metros).", "ids": ["USGS/SRTMGL1_003"], "tipo": "imagen", "sensor": None, "escala_m": 30, "reductor": None,
        "nubes": None, "mascara": None, "vis": {"bandas": ["elevation"], "min": 0.0, "max": 3000.0, "paleta": "terreno"},
    },
    "cop30": {
        "desc": "Copernicus DEM GLO-30 (30 m, superficie con arboles y edificios).", "ids": ["COPERNICUS/DEM/GLO30"], "tipo": "coleccion", "sensor": None,
        "escala_m": 30, "reductor": "mosaic", "nubes": None, "mascara": None, "vis": {"bandas": ["DEM"], "min": 0.0, "max": 3000.0, "paleta": "terreno"},
    },
    "worldcover": {
        "desc": "ESA WorldCover 2021 (10 m, 11 clases de cobertura).", "ids": ["ESA/WorldCover/v200"], "tipo": "coleccion", "sensor": None, "escala_m": 10,
        "reductor": "mosaic", "nubes": None, "mascara": None, "categorico": True,
        "vis": {"bandas": ["Map"], "min": 10.0, "max": 100.0, "paleta": WORLDCOVER_PALETTE},
    },
    "dynamicworld": {
        "desc": "Dynamic World (10 m, 9 clases de cobertura casi en tiempo real; usa la moda del periodo).", "ids": ["GOOGLE/DYNAMICWORLD/V1"], "tipo": "coleccion",
        "sensor": None, "escala_m": 10, "reductor": "mode", "nubes": None, "mascara": None, "categorico": True,
        "vis": {"bandas": ["label"], "min": 0.0, "max": 8.0, "paleta": DYNAMICWORLD_PALETTE},
    },
    "jrc_agua": {
        "desc": "JRC Global Surface Water: porcentaje de ocurrencia de agua 1984-2021 (30 m).", "ids": ["JRC/GSW1_4/GlobalSurfaceWater"], "tipo": "imagen",
        "sensor": None, "escala_m": 30, "reductor": None, "nubes": None, "mascara": None, "vis": {"bandas": ["occurrence"], "min": 0.0, "max": 100.0, "paleta": "agua"},
    },
    "hansen": {
        "desc": "Hansen Global Forest Change: cobertura arborea 2000 (30 m); bandas loss, gain, lossyear.", "ids": ["UMD/hansen/global_forest_change_2023_v1_11"], "tipo": "imagen",
        "sensor": None, "escala_m": 30, "reductor": None, "nubes": None, "mascara": None, "vis": {"bandas": ["treecover2000"], "min": 0.0, "max": 100.0, "paleta": "verde"},
    },
    "chirps": {
        "desc": "CHIRPS: lluvia diaria (mm, ~5,5 km, desde 1981); por defecto suma el periodo.", "ids": ["UCSB-CHG/CHIRPS/DAILY"], "tipo": "coleccion", "sensor": None,
        "escala_m": 5566, "reductor": "sum", "nubes": None, "mascara": None, "vis": {"bandas": ["precipitation"], "min": 0.0, "max": 300.0, "paleta": "lluvia"},
    },
    "nisar_humedad": {
        "desc": "NISAR SME2: humedad del suelo (m3/m3, 200 m, desde fines de 2025; PROVISIONAL, sin validar), con la mascara de calidad del producto.",
        "ids": ["NASA/NISAR/L3_SME2"], "tipo": "coleccion", "sensor": None, "escala_m": 200, "reductor": "mean", "nubes": None, "mascara": "nisar_sme2",
        "bandas_def": ["soilMoisture"],
        "vis": {"bandas": ["soilMoisture"], "min": 0.02, "max": 0.5, "paleta": ["8c510a", "d8b365", "f6e8c3", "c7eae5", "5ab4ac", "01665e"]},
    },
    "modis_ndvi": {
        "desc": "MODIS MOD13Q1 NDVI de 16 dias (250 m, desde 2000).", "ids": ["MODIS/061/MOD13Q1"], "tipo": "coleccion", "sensor": None, "escala_m": 250, "reductor": "mean",
        "nubes": None, "mascara": None, "optico": "NDVI|EVI", "factor": (0.0001, 0.0), "vis": {"bandas": ["NDVI"], "min": 0.0, "max": 0.9, "paleta": "ndvi"},
    },
}
REDUCTORES = {"median": "median", "mediana": "median", "mean": "mean", "media": "mean", "min": "min", "minimo": "min", "max": "max", "maximo": "max",
              "sum": "sum", "suma": "sum", "mosaic": "mosaic", "mosaico": "mosaic", "mode": "mode", "moda": "mode", "first": "first", "primera": "first"}
ZONALES = {"mean": "mean", "media": "mean", "median": "median", "mediana": "median", "min": "min", "minimo": "min", "max": "max", "maximo": "max", "sum": "sum", "suma": "sum",
           "stddev": "stdDev", "desv": "stdDev", "std": "stdDev", "count": "count", "cuenta": "count"}


def preset_list():
    return {k: v["desc"] for k, v in PRESETS.items()}


# ================================================================ libreria y sesion
def lib_dir():
    return os.path.join(os.path.dirname(geodata.user_catalog_path()), "lib")


def activate_lib():
    """Anade la carpeta de la libreria AL FINAL de sys.path (los paquetes de QGIS tienen prioridad)."""
    d = lib_dir()
    if os.path.isdir(d) and d not in sys.path:
        sys.path.append(d)
    return d


def import_ee():
    activate_lib()
    try:
        import ee  # noqa: WPS433
    except ImportError as exc:
        raise EeError("La libreria earthengine-api no esta disponible (%s). Usa action='instalar' (pide permiso al usuario) y vuelve a intentarlo." % redact(str(exc))[:200])
    return ee


def credentials_path():
    return os.path.join(os.path.expanduser("~"), ".config", "earthengine", "credentials")


def project_from_credentials():
    """Solo la clave 'project' del archivo de credenciales; nunca se lee ni se devuelve el token."""
    try:
        with open(credentials_path(), encoding="utf-8") as fh:
            value = json.load(fh).get("project")
        return str(value).strip() if value else ""
    except (OSError, ValueError, AttributeError):
        return ""


def resolve_project(option=""):
    return (option or os.environ.get("EARTHENGINE_PROJECT") or project_from_credentials() or "").strip()


_INIT = {"project": None}


def quiet_logs():
    """Silencia los logs de depuracion de las librerias de Google (en Windows/QGIS no hay stderr y ensucian la consola)."""
    import logging

    for name in ("googleapiclient", "urllib3", "google", "google_auth_httplib2", "httplib2", "ee"):
        logging.getLogger(name).setLevel(logging.WARNING)


def ensure_init(project, force=False):
    ee = import_ee()
    quiet_logs()
    if not force and _INIT["project"] is not None and _INIT["project"] == (project or ""):
        return ee
    try:
        ee.Initialize(project=project or None)
    except Exception as exc:  # noqa: BLE001
        _INIT["project"] = None
        raise EeError(friendly_error(exc, project))
    _INIT["project"] = project or ""
    return ee


def reset_init():
    _INIT["project"] = None


_TOKEN_PATTERNS = [
    re.compile(r"ya29\.[\w\-.]+"), re.compile(r"1//[\w\-]{20,}"), re.compile(r"(?i)bearer\s+[\w\-.~+/=]+"),
    re.compile(r"(?i)(refresh_token|access_token|client_secret|token)([\"'\s:=]+)[\w\-.~+/=]{12,}"), re.compile(r"[?&](token|key|access_token)=[^&\s]+", re.I),
]


def redact(text):
    out = str(text)
    for pat in _TOKEN_PATTERNS:
        out = pat.sub(lambda m: (m.group(1) + m.group(2) + "***") if m.lastindex and m.lastindex >= 2 else "***", out)
    return out


def friendly_error(exc, project=""):
    """Mensaje claro en espanol para los fallos tipicos de Earth Engine (sin tokens)."""
    msg = redact(str(exc)).strip()
    low = msg.lower()
    proj = project or "<tu proyecto>"
    if any(k in low for k in ("authorize access", "invalid_grant", "reauth", "credentials", "not signed up", "unauthenticated", "invalid authentication")):
        return ("Earth Engine no acepta tu sesion (falta, caduco o fue revocada). Usa action='autenticar': se abre el navegador para que inicies sesion tu mismo; "
                "no pegues ningun codigo ni token en el chat. Detalle: " + msg[:300])
    if "not registered" in low or "not been registered" in low or ("project" in low and "not found" in low):
        return ("El proyecto de Google Cloud '%s' no esta registrado para Earth Engine o no existe. Registralo en https://code.earthengine.google.com/register "
                "o indica otro con action='configurar' proyecto=... Detalle: %s" % (proj, msg[:300]))
    if "has not been used" in low or "service_disabled" in low or "api is not enabled" in low or "permission_denied" in low or "permission denied" in low or "403" in low:
        return ("Sin permiso o la API de Earth Engine no esta habilitada en el proyecto '%s'. Habilitala en "
                "https://console.cloud.google.com/apis/library/earthengine.googleapis.com?project=%s y comprueba que tu cuenta tiene el rol Earth Engine Resource Viewer/Writer. Detalle: %s" % (proj, proj, msg[:300]))
    if "quota" in low or "resource_exhausted" in low or "too many concurrent" in low or "429" in low:
        return "Cuota de Earth Engine agotada o demasiadas peticiones a la vez. Espera unos minutos o reduce el trabajo. Detalle: " + msg[:300]
    if "memory limit" in low or "timed out" in low or ("computation" in low and "too" in low):
        return "Earth Engine no pudo con el calculo (memoria o tiempo). Acota el area o las fechas, usa una escala mayor o 'tile_scale' mas alto, o usa action='exportar'. Detalle: " + msg[:300]
    if "band pattern" in low or ("band" in low and "not found" in low) or "no band named" in low:
        return "Esa banda no existe en la imagen. Consulta las bandas con action='info' (asset o fuente). Detalle: " + msg[:300]
    if "no module named" in low or "importerror" in low:
        return "Falta una dependencia de earthengine-api. Repite action='instalar'. Detalle: " + msg[:300]
    return msg[:700] or "Error desconocido de Earth Engine."


# ====================================================================== fechas
def _d(text):
    try:
        return datetime.date.fromisoformat(str(text).strip()[:10])
    except ValueError:
        raise EeError("Fecha no valida: %r. Usa AAAA-MM-DD." % (text,))


def normalize_dates(value):
    """[inicio, fin] (ambos incluidos) -> (inicio, fin_exclusivo) como 'AAAA-MM-DD'. Una sola fecha = ese dia. None -> None."""
    if value in (None, "", []):
        return None
    if isinstance(value, str):
        value = [p for p in re.split(r"[,/;\s]+", value.strip()) if p]
    if not isinstance(value, (list, tuple)) or not 1 <= len(value) <= 2:
        raise EeError("fechas debe ser [inicio, fin] (AAAA-MM-DD, ambos incluidos) o una sola fecha.")
    a = _d(value[0])
    b = _d(value[1]) if len(value) == 2 else a
    if b < a:
        raise EeError("La fecha final es anterior a la inicial.")
    return a.isoformat(), (b + datetime.timedelta(days=1)).isoformat()


def step_ranges(start, end_exclusive, paso):
    """Periodos consecutivos [(inicio, fin_exclusivo)] de un dia, una semana, un mes o un ano."""
    a, b = _d(start), _d(end_exclusive)
    paso = {"dia": "dia", "day": "dia", "semana": "semana", "week": "semana", "mes": "mes", "month": "mes", "ano": "ano", "anio": "ano", "year": "ano"}.get(str(paso or "mes").lower())
    if paso is None:
        raise EeError("paso debe ser dia, semana, mes o ano.")
    out = []
    cur = a
    while cur < b:
        if paso == "dia":
            nxt = cur + datetime.timedelta(days=1)
        elif paso == "semana":
            nxt = cur + datetime.timedelta(days=7)
        elif paso == "mes":
            y, m = (cur.year + 1, 1) if cur.month == 12 else (cur.year, cur.month + 1)
            nxt = datetime.date(y, m, 1)
        else:
            nxt = datetime.date(cur.year + 1, 1, 1)
        out.append((cur.isoformat(), min(nxt, b).isoformat()))
        cur = nxt
        if len(out) > MAX_PERIODS:
            raise EeError("La serie tendria mas de %d periodos: usa un paso mayor o menos fechas." % MAX_PERIODS)
    return out


# ===================================================================== regiones
def bbox_from(value):
    try:
        w, s, e, n = [float(x) for x in value]
    except (TypeError, ValueError):
        raise EeError("bbox debe ser [oeste, sur, este, norte] en grados (EPSG:4326).")
    if not (-180 <= w < e <= 180 and -90 <= s < n <= 90):
        raise EeError("bbox fuera de rango o invertido: [oeste, sur, este, norte] con oeste<este y sur<norte.")
    return [w, s, e, n]


def _coords_iter(geom):
    t = geom.get("type")
    c = geom.get("coordinates")
    if t == "GeometryCollection":
        for g in geom.get("geometries", []):
            yield from _coords_iter(g)
        return

    def walk(x):
        if x and isinstance(x[0], (int, float)):
            yield x
        else:
            for y in x or []:
                yield from walk(y)

    yield from walk(c)


def geometry_bbox(geom):
    pts = list(_coords_iter(geom))
    if not pts:
        raise EeError("Geometria vacia.")
    xs, ys = [p[0] for p in pts], [p[1] for p in pts]
    return [min(xs), min(ys), max(xs), max(ys)]


def count_vertices(geom):
    return sum(1 for _ in _coords_iter(geom))


VALID_GEOMS = {"Point", "MultiPoint", "LineString", "MultiLineString", "Polygon", "MultiPolygon", "GeometryCollection"}


def region_from_geojson(gj):
    """GeoJSON (Feature, FeatureCollection o geometria) -> {'features': [{'geometry', 'props'}], 'bbox', 'vertices'}."""
    if isinstance(gj, str):
        try:
            gj = json.loads(gj)
        except ValueError:
            raise EeError("geojson no es un JSON valido.")
    if not isinstance(gj, dict):
        raise EeError("geojson debe ser un objeto GeoJSON.")
    t = gj.get("type")
    if t == "FeatureCollection":
        feats = gj.get("features") or []
    elif t == "Feature":
        feats = [gj]
    elif t in VALID_GEOMS:
        feats = [{"type": "Feature", "geometry": gj, "properties": {}}]
    else:
        raise EeError("geojson: tipo no admitido (%r)." % (t,))
    if not feats:
        raise EeError("El GeoJSON no tiene entidades.")
    if len(feats) > MAX_FEATURES:
        raise EeError("Hay %d entidades; el maximo es %d. Filtra o selecciona menos entidades." % (len(feats), MAX_FEATURES))
    out, total, boxes = [], 0, []
    for i, f in enumerate(feats):
        g = (f or {}).get("geometry")
        if not isinstance(g, dict) or g.get("type") not in VALID_GEOMS:
            raise EeError("La entidad %d no tiene una geometria valida." % (i + 1))
        total += count_vertices(g)
        boxes.append(geometry_bbox(g))
        props = {k: v for k, v in ((f.get("properties") or {}).items()) if isinstance(v, (str, int, float)) and not isinstance(v, bool)}
        out.append({"geometry": g, "props": dict(list(props.items())[:6])})
    if total > MAX_VERTICES:
        raise EeError("Las geometrias tienen %d vertices (maximo %d): simplificalas antes (Simplify) o usa bbox." % (total, MAX_VERTICES))
    if len(json.dumps([o["geometry"] for o in out])) > MAX_REGION_JSON:
        raise EeError("Las geometrias pesan demasiado para enviarlas a Earth Engine: simplificalas o usa bbox.")
    bb = [min(b[0] for b in boxes), min(b[1] for b in boxes), max(b[2] for b in boxes), max(b[3] for b in boxes)]
    if not (-180 <= bb[0] and bb[2] <= 180 and -90 <= bb[1] and bb[3] <= 90):
        raise EeError("Las coordenadas deben estar en EPSG:4326 (lon/lat).")
    return {"features": out, "bbox": bb, "vertices": total}


def normalize_region(args, layer_geojson=None):
    """bbox | geojson | (capa ya convertida a GeoJSON por QGIS) -> region o None."""
    if args.get("bbox") not in (None, "", []):
        bb = bbox_from(args["bbox"])
        return {"kind": "bbox", "bbox": bb, "features": None, "vertices": 4}
    if layer_geojson is not None:
        r = region_from_geojson(layer_geojson)
        r["kind"] = "capa"
        return r
    if args.get("geojson") not in (None, "", {}):
        r = region_from_geojson(args["geojson"])
        r["kind"] = "geojson"
        return r
    return None


def approx_size(bbox, scale_m):
    """(ancho_px, alto_px) aproximado de un bbox a una escala en metros."""
    w, s, e, n = bbox
    lat = math.radians((s + n) / 2.0)
    wm = (e - w) * 111320.0 * max(math.cos(lat), 0.01)
    hm = (n - s) * 110574.0
    scale = max(float(scale_m), 0.001)
    return max(1, int(math.ceil(wm / scale))), max(1, int(math.ceil(hm / scale)))


def bbox_area_km2(bbox):
    w, s, e, n = bbox
    lat = math.radians((s + n) / 2.0)
    return abs((e - w) * 111.32 * math.cos(lat) * (n - s) * 110.574)


# =============================================================== fuentes e imagenes
def resolve_source(args):
    fuente, asset = args.get("fuente"), args.get("asset")
    if fuente and asset:
        raise EeError("Indica 'fuente' (un preset) o 'asset' (un id de Earth Engine), no los dos.")
    if fuente:
        key = geodata.fold(fuente).strip().replace(" ", "_").replace("-", "_")
        if key not in PRESETS:
            raise EeError("Fuente desconocida: %r. Presets: %s. Para cualquier otro dato usa asset='<id de Earth Engine>'." % (fuente, ", ".join(PRESETS)))
        p = dict(PRESETS[key])
        p["clave"] = key
        return p
    if asset:
        a = str(asset).strip()
        if not re.fullmatch(r"[A-Za-z0-9_\-./]+", a) or len(a) > 200:
            raise EeError("asset no valido: %r (ejemplo: COPERNICUS/S2_SR_HARMONIZED)." % (asset,))
        return {"clave": "asset", "ids": [a], "tipo": None, "sensor": None, "escala_m": None, "reductor": "median", "nubes": None, "mascara": None, "vis": {}}
    raise EeError("Indica 'fuente' (%s) o 'asset' (id de Earth Engine)." % ", ".join(PRESETS))


def resolve_reductor(args, preset):
    r = args.get("reductor") or preset.get("reductor") or "median"
    key = REDUCTORES.get(geodata.fold(r).strip())
    if key is None:
        raise EeError("reductor debe ser uno de: median, mean, min, max, sum, mosaic, mode, first.")
    return key


def resolve_index(args, preset):
    idx = geodata.fold(args.get("indice") or "").strip()
    if not idx:
        return None
    if idx not in INDICES:
        raise EeError("indice desconocido: %r. Disponibles: %s (o diferencia_normalizada=[banda1, banda2])." % (idx, ", ".join(INDICES)))
    if preset.get("sensor") not in SENSOR_BANDS:
        raise EeError("El indice %s solo esta definido para sentinel2 y landsat. Para otro dato usa diferencia_normalizada=[banda1, banda2]." % idx)
    return idx


def index_bands(idx, sensor):
    kind, spec = INDICES[idx][0], INDICES[idx][1]
    bands = SENSOR_BANDS[sensor]
    if kind == "nd":
        return kind, (bands[spec[0]], bands[spec[1]])
    return kind, {k: bands[k] for k in ("nir", "red", "blue")}


def resolve_vis(args, preset, final_bands, idx=None, nd=None):
    """Parametros de visualizacion para getMapId. final_bands: bandas de la imagen final."""
    base = dict(preset.get("vis") or {})
    bandas = args.get("bandas_vis") or (args.get("bandas") if args.get("bandas") else None)
    if isinstance(bandas, str):
        bandas = [b.strip() for b in bandas.split(",") if b.strip()]
    pal = args.get("paleta") if args.get("paleta") not in (None, "", []) else None
    vmin, vmax = args.get("min"), args.get("max")
    if idx:
        bandas = bandas or [idx]
        _, _, imin, imax, ipal = INDICES[idx]
        vmin = imin if vmin is None else vmin
        vmax = imax if vmax is None else vmax
        pal = pal or ipal
    elif nd:
        bandas = bandas or ["nd"]
        vmin = -1.0 if vmin is None else vmin
        vmax = 1.0 if vmax is None else vmax
        pal = pal or "ndvi"
    else:
        bandas = bandas or base.get("bandas") or (final_bands[:3] if final_bands and len(final_bands) >= 3 else (final_bands[:1] if final_bands else None))
        vmin = base.get("min") if vmin is None else vmin
        vmax = base.get("max") if vmax is None else vmax
        pal = pal or base.get("paleta")
    if not bandas:
        raise EeError("No se que bandas mostrar: indica bandas=[...] (1 con paleta, o 3 para color).")
    if len(bandas) not in (1, 3):
        raise EeError("Para visualizar indica 1 banda (con paleta) o 3 bandas (color), no %d." % len(bandas))
    if isinstance(pal, str):
        pal = PALETTES.get(geodata.fold(pal), None) or [c.strip() for c in pal.split(",") if c.strip()]
    vis = {"bands": list(bandas)}
    if vmin is not None:
        vis["min"] = float(vmin)
    if vmax is not None:
        vis["max"] = float(vmax)
    if args.get("gamma") not in (None, ""):
        vis["gamma"] = float(args["gamma"])
    if pal and len(bandas) == 1:
        vis["palette"] = [str(c).lstrip("#") for c in pal]
    return vis


# ============================================================== pegamento con ee
def region_geometry(ee, region):
    """ee.Geometry (union) de la region."""
    if region["kind"] == "bbox":
        w, s, e, n = region["bbox"]
        return ee.Geometry.Rectangle([w, s, e, n], "EPSG:4326", False)
    geoms = [ee.Geometry(f["geometry"], "EPSG:4326", False) for f in region["features"]]
    return geoms[0] if len(geoms) == 1 else ee.FeatureCollection([ee.Feature(g) for g in geoms]).geometry()


def region_features(ee, region):
    """ee.FeatureCollection con las propiedades de cada entidad (para reduceRegions)."""
    if region["kind"] == "bbox":
        return ee.FeatureCollection([ee.Feature(region_geometry(ee, region), {"region": "bbox", "_i": 1})])
    feats = []
    for i, f in enumerate(region["features"]):
        props = dict(f["props"])
        props["_i"] = i + 1
        feats.append(ee.Feature(ee.Geometry(f["geometry"], "EPSG:4326", False), props))
    return ee.FeatureCollection(feats)


def _prep_function(ee, preset, idx, nd):
    """Funcion que se aplica a cada imagen: factor de escala, mascara de nubes e indice."""
    sensor = preset.get("sensor")
    scale = preset.get("factor")
    optico = preset.get("optico")
    mascara = preset.get("mascara") if preset.get("_mascara", True) else None

    def prep(img):
        img = ee.Image(img)
        if mascara == "scl":
            scl = img.select("SCL")
            keep = scl.neq(1).And(scl.neq(3)).And(scl.neq(8)).And(scl.neq(9)).And(scl.neq(10))
            img = img.updateMask(keep)
        elif mascara == "qa_pixel":
            img = img.updateMask(img.select("QA_PIXEL").bitwiseAnd(30).eq(0))
        elif mascara == "nisar_sme2":     # bit 0 de qualityFlag: recuperacion no recomendada
            img = img.updateMask(img.select("qualityFlag").bitwiseAnd(1).eq(0))
        if scale and optico:
            bands = img.select(optico)
            img = img.addBands(bands.multiply(scale[0]).add(scale[1]), None, True)
        if idx:
            kind, spec = index_bands(idx, sensor)
            if kind == "nd":
                img = img.addBands(img.normalizedDifference(list(spec)).rename(idx))
            else:
                img = img.addBands(img.expression(INDICES[idx][1], {k: img.select(v) for k, v in spec.items()}).rename(idx))
        elif nd:
            img = img.addBands(img.normalizedDifference(list(nd)).rename("nd"))
        return img

    return prep


def asset_type(ee, asset_id):
    try:
        info = ee.data.getAsset(asset_id)
    except Exception as exc:  # noqa: BLE001
        raise EeError("No pude leer el asset %r: %s" % (asset_id, friendly_error(exc)))
    t = str(info.get("type", "")).upper()
    if t in ("IMAGE_COLLECTION", "IMAGECOLLECTION"):
        return "coleccion"
    if t == "IMAGE":
        return "imagen"
    raise EeError("El asset %r es de tipo %s: solo se admiten Image e ImageCollection." % (asset_id, t or "desconocido"))


def reduce_collection(ee, coll, reductor):
    if reductor == "first":
        return ee.Image(coll.first())
    return {"median": coll.median, "mean": coll.mean, "min": coll.min, "max": coll.max, "sum": coll.sum, "mosaic": coll.mosaic, "mode": coll.mode}[reductor]()


def build_collection(ee, args, preset, region, check=True):
    """Coleccion filtrada y preparada (escala, mascara, indice). -> (coleccion, meta)."""
    nd = args.get("diferencia_normalizada")
    if nd is not None:
        if not (isinstance(nd, (list, tuple)) and len(nd) == 2 and all(isinstance(x, str) and x for x in nd)):
            raise EeError("diferencia_normalizada debe ser [banda1, banda2] (por ejemplo ['B8','B4']).")
    idx = resolve_index(args, preset)
    ids = preset["ids"]
    coll = ee.ImageCollection(ids[0])
    for extra in ids[1:]:
        coll = coll.merge(ee.ImageCollection(extra))
    for key, val in preset.get("filtros") or []:
        if key == "polarizacion":
            coll = coll.filter(ee.Filter.listContains("transmitterReceiverPolarisation", val)).select([val])
        else:
            coll = coll.filter(ee.Filter.eq(key, val))
    dates = normalize_dates(args.get("fechas"))
    if dates:
        coll = coll.filterDate(*dates)
    if region is not None:
        coll = coll.filterBounds(region_geometry(ee, region))
    nubes = args.get("nubes_max")
    if nubes not in (None, "") and preset.get("nubes"):
        coll = coll.filter(ee.Filter.lte(preset["nubes"], float(nubes)))
    meta = {"fuente": preset.get("clave"), "ids": ids, "fechas": list(dates) if dates else None}
    if check:
        try:
            n = int(coll.size().getInfo())
        except Exception as exc:  # noqa: BLE001
            raise EeError(friendly_error(exc))
        meta["n_imagenes"] = n
        if n == 0:
            raise EeError("No hay imagenes con esos filtros (fuente, fechas, area, nubes). Amplia las fechas o sube nubes_max.")
        if n > MAX_IMAGES_WARN:
            meta["aviso_imagenes"] = "Se combinan %d imagenes: puede ser lento; acota fechas o area." % n
    p = dict(preset)
    if args.get("mascara_nubes") is False:
        p["_mascara"] = False
    prep = _prep_function(ee, p, idx, nd)
    if idx or nd or p.get("mascara") or p.get("factor"):
        coll = coll.map(prep)
    meta["indice"] = idx or ("nd(%s,%s)" % tuple(nd) if nd else None)
    return coll, meta


def build_image(ee, args, region, check=True):
    """Imagen final a partir de los argumentos comunes. -> (imagen, meta, preset)."""
    preset = resolve_source(args)
    if preset["clave"] == "asset":
        preset["tipo"] = asset_type(ee, preset["ids"][0])
    if preset["tipo"] == "imagen":
        if args.get("fechas"):
            raise EeError("Ese dato es una sola imagen: no admite fechas.")
        nd = args.get("diferencia_normalizada")
        idx = resolve_index(args, preset)
        img = ee.Image(preset["ids"][0])
        meta = {"fuente": preset["clave"], "ids": preset["ids"], "indice": idx}
        if idx or nd:
            img = _prep_function(ee, preset, idx, nd)(img)
    else:
        coll, meta = build_collection(ee, args, preset, region, check)
        red = resolve_reductor(args, preset)
        img = reduce_collection(ee, coll, red)
        meta["reductor"] = red
    if args.get("bandas"):
        bands = args["bandas"] if isinstance(args["bandas"], list) else [b.strip() for b in str(args["bandas"]).split(",") if b.strip()]
        img = img.select(bands)
    elif meta.get("indice") or args.get("diferencia_normalizada"):
        # con un indice se trabaja solo con esa banda (si no, las estadisticas y las descargas traen todas las bandas)
        img = img.select([meta.get("indice") or "nd"])
    elif preset.get("bandas_def"):
        img = img.select(preset["bandas_def"])
    return img, meta, preset


def final_band_names(args, preset, idx):
    """Bandas esperadas tras build_image, sin llamar a Earth Engine (solo para presets)."""
    if args.get("bandas"):
        return args["bandas"] if isinstance(args["bandas"], list) else [b.strip() for b in str(args["bandas"]).split(",") if b.strip()]
    if idx:
        return [idx]
    if args.get("diferencia_normalizada"):
        return ["nd"]
    return (preset.get("vis") or {}).get("bandas") or []


def auto_stretch(ee, image, region, band, scale):
    """Percentiles 2-98 de una banda en la region (para datos sin min/max conocidos)."""
    geom = region_geometry(ee, region)
    res = image.select(band).reduceRegion(reducer=ee.Reducer.percentile([2, 98]), geometry=geom, scale=scale, bestEffort=True, maxPixels=100000000).getInfo()
    vals = sorted(v for v in (res or {}).values() if isinstance(v, (int, float)))
    if len(vals) < 2 or vals[0] == vals[-1]:
        raise EeError("No pude estirar el contraste automaticamente: indica min y max.")
    return vals[0], vals[-1]


def tile_url(ee, image, vis):
    m = image.getMapId(vis)
    fetcher = m.get("tile_fetcher") if isinstance(m, dict) else None
    url = getattr(fetcher, "url_format", None)
    if not url:
        raise EeError("Earth Engine no devolvio la URL de teselas.")
    return url


def tidy_row(props, first=()):
    """Fila ordenada (primero las columnas indicadas) y con los decimales recortados."""
    out = {}
    for k in first:
        if k in props:
            out[k] = props[k]
    for k in sorted(props):
        if k not in out:
            out[k] = props[k]
    return {k: (round(v, 6) if isinstance(v, float) else v) for k, v in out.items()}


def make_reducer(ee, names):
    if isinstance(names, str):
        names = [n.strip() for n in names.split(",") if n.strip()]
    keys = []
    for n in names or ["mean"]:
        k = ZONALES.get(geodata.fold(n).strip().replace("_", ""))
        if k is None:
            raise EeError("Estadistico no valido: %r. Usa: mean, median, min, max, sum, stdDev, count." % (n,))
        if k not in keys:
            keys.append(k)
    red = getattr(ee.Reducer, keys[0])()
    for k in keys[1:]:
        red = red.combine(getattr(ee.Reducer, k)(), None, True)
    return red, keys


def resolve_scale(args, preset, default=None):
    esc = args.get("escala")
    if esc in (None, ""):
        esc = preset.get("escala_m") or default
    if esc in (None, ""):
        raise EeError("Indica 'escala' en metros (resolucion de trabajo) para este dato.")
    try:
        esc = float(esc)
    except (TypeError, ValueError):
        raise EeError("escala debe ser un numero (metros).")
    if not 1 <= esc <= 100000:
        raise EeError("escala fuera de rango (1 a 100000 m).")
    return esc


def zonal(ee, image, region, args, preset):
    """Estadisticas por entidad (reduceRegions). -> (filas, claves, escala)."""
    scale = resolve_scale(args, preset)
    reducer, keys = make_reducer(ee, args.get("estadisticos"))
    fc = region_features(ee, region)
    tile = int(args.get("tile_scale") or 2)
    if args.get("areas_por_clase"):
        band = (args.get("bandas") or final_band_names(args, preset, None) or [None])[0]
        if not band:
            raise EeError("areas_por_clase necesita una banda categorica (bandas=['Map'] o un preset de clases).")
        area = ee.Image.pixelArea().divide(10000).addBands(image.select([band]))
        grouped = ee.Reducer.sum().group(1, "clase")

        def per(f):
            r = area.reduceRegion(reducer=grouped, geometry=f.geometry(), scale=scale, maxPixels=1000000000, bestEffort=True, tileScale=tile)
            return f.set("areas_ha", r.get("groups"))

        out = fc.map(per).getInfo()
        rows = []
        for f in out.get("features", []):
            props = dict(f.get("properties") or {})
            groups = props.pop("areas_ha", None) or []
            for g in groups:
                row = dict(props)
                row["clase"] = g.get("clase")
                row["area_ha"] = round(float(g.get("sum", 0)), 4)
                rows.append(row)
        return rows, ["clase", "area_ha"], scale
    res = image.reduceRegions(collection=fc, reducer=reducer, scale=scale, tileScale=tile).getInfo()
    first = tuple(((region.get("features") or [{}])[0].get("props") or {}))
    rows = [tidy_row(f.get("properties") or {}, first) for f in (res or {}).get("features", [])]
    return rows, keys, scale


def series(ee, args, preset, region):
    """Serie temporal por periodos: un valor por banda y periodo sobre la union de la region."""
    dates = normalize_dates(args.get("fechas"))
    if not dates or preset.get("tipo") == "imagen":
        raise EeError("La serie necesita una coleccion y fechas=[inicio, fin].")
    ranges = step_ranges(dates[0], dates[1], args.get("paso") or "mes")
    coll, meta = build_collection(ee, args, preset, region, check=True)
    red = resolve_reductor(args, preset)
    geom = region_geometry(ee, region)
    scale = resolve_scale(args, preset)
    reducer, keys = make_reducer(ee, args.get("estadisticos"))
    bands = args.get("bandas")
    if isinstance(bands, str):
        bands = [b.strip() for b in bands.split(",") if b.strip()]
    idx = resolve_index(args, preset)
    bands = bands or ([idx] if idx else ([ "nd"] if args.get("diferencia_normalizada") else (preset.get("vis") or {}).get("bandas")))
    if not bands:
        raise EeError("Indica bandas=[...] para la serie.")
    periods = ee.List([{"inicio": a, "fin": b} for a, b in ranges])

    def per(p):
        p = ee.Dictionary(p)
        s, e = ee.Date(p.get("inicio")), ee.Date(p.get("fin"))
        sub = coll.filterDate(s, e)
        img = reduce_collection(ee, sub, red).select(bands)
        val = img.reduceRegion(reducer=reducer, geometry=geom, scale=scale, maxPixels=1000000000, bestEffort=True, tileScale=int(args.get("tile_scale") or 2))
        return ee.Feature(None, val).set({"inicio": p.get("inicio"), "fin": p.get("fin"), "n_imagenes": sub.size()})

    res = ee.FeatureCollection(periods.map(per)).getInfo()
    rows = [tidy_row(f.get("properties") or {}, ("inicio", "fin", "n_imagenes")) for f in (res or {}).get("features", [])]
    rows.sort(key=lambda r: r.get("inicio") or "")
    return rows, keys, bands, scale, meta


def download(ee, image, region, args, preset, max_bytes):
    """URL de descarga de un GeoTIFF recortado. -> (url, info)."""
    scale = resolve_scale(args, preset)
    geom = region_geometry(ee, region)
    crs = str(args.get("crs") or "EPSG:4326").strip()
    if not re.fullmatch(r"EPSG:\d{4,6}", crs, re.I):
        raise EeError("crs debe ser EPSG:XXXX (por ejemplo EPSG:4326 o EPSG:32619).")
    w, h = approx_size(region["bbox"], scale)
    nb = len(final_band_names(args, preset, resolve_index(args, preset) if preset.get("sensor") else None)) or 1
    est = w * h * nb * 4
    limit = min(DOWNLOAD_BYTES_LIMIT, int(max_bytes))
    if est > limit:
        raise EeError("La descarga seria de ~%.0f MB (%dx%d px, %d banda/s), por encima del limite de %.0f MB. Reduce el area, sube la escala, pide menos bandas o usa action='exportar' (a Drive)."
                      % (est / 1048576, w, h, nb, limit / 1048576))
    if w * h > 50_000_000 or max(w, h) > 10000:
        raise EeError("La imagen tendria %dx%d px: demasiado grande. Sube la escala o reduce el area." % (w, h))
    img = image.clip(geom)
    img = img.toInt() if preset.get("categorico") else img.toFloat()
    url = img.getDownloadURL({"scale": scale, "region": geom, "format": "GEO_TIFF", "crs": crs})
    return url, {"escala_m": scale, "crs": crs, "pixeles": [w, h], "bandas_aprox": nb, "mb_estimados": round(est / 1048576, 1)}


def export_task(ee, image, region, args, preset):
    """Crea (sin lanzar) la tarea de exportacion de una imagen. -> (tarea, info)."""
    dest = geodata.fold(args.get("destino") or "drive").strip()
    scale = resolve_scale(args, preset)
    geom = region_geometry(ee, region)
    crs = str(args.get("crs") or "EPSG:4326").strip()
    if not re.fullmatch(r"EPSG:\d{4,6}", crs, re.I):
        raise EeError("crs debe ser EPSG:XXXX.")
    name = re.sub(r"[^\w\-]+", "_", str(args.get("nombre") or "ee_export")).strip("_")[:90] or "ee_export"
    img = image.clip(geom)
    img = img.toInt() if preset.get("categorico") else img.toFloat()
    info = {"destino": dest, "nombre": name, "escala_m": scale, "crs": crs}
    if dest == "drive":
        folder = str(args.get("carpeta") or "EarthEngine")[:100]
        info["carpeta"] = folder
        task = ee.batch.Export.image.toDrive(image=img, description=name, folder=folder, fileNamePrefix=name, region=geom, scale=scale, crs=crs, maxPixels=10_000_000_000, fileFormat="GeoTIFF")
    elif dest == "asset":
        asset_id = str(args.get("asset_destino") or "").strip()
        if not re.fullmatch(r"(projects/[\w\-]+/assets/|users/[\w\-]+/)[\w\-/]+", asset_id):
            raise EeError("asset_destino debe ser projects/<proyecto>/assets/<nombre> (o users/<usuario>/<nombre>).")
        info["asset_destino"] = asset_id
        task = ee.batch.Export.image.toAsset(image=img, description=name, assetId=asset_id, region=geom, scale=scale, crs=crs, maxPixels=10_000_000_000)
    else:
        raise EeError("destino debe ser 'drive' o 'asset'.")
    return task, info


def task_rows(ee, limit=10):
    rows = []
    for t in ee.batch.Task.list()[:limit]:
        st = t.status() or {}
        rows.append({"id": st.get("id") or getattr(t, "id", None), "estado": st.get("state"), "tipo": st.get("task_type"), "descripcion": st.get("description"),
                     "error": redact(st.get("error_message") or "")[:300] or None, "destino": st.get("destination_uris")})
    return rows


def asset_info(ee, args, region):
    """Ficha de un dato: tipo, bandas, rango de fechas, propiedades y numero de imagenes (con filtros opcionales)."""
    preset = resolve_source(args)
    asset_id = preset["ids"][0]
    kind = preset.get("tipo") or asset_type(ee, asset_id)
    out = {"asset": asset_id, "tipo": kind}
    if preset["clave"] != "asset":
        out["preset"] = preset["clave"]
        out["descripcion"] = preset["desc"]
        out["escala_m"] = preset.get("escala_m")
    meta = ee.data.getAsset(asset_id)
    for k in ("title", "description"):
        if meta.get(k):
            out[k] = str(meta[k])[:300]
    props = meta.get("properties") or {}
    for k in ("title", "provider", "keywords", "visualization_0_bands", "visualization_0_min", "visualization_0_max", "visualization_0_name"):
        if props.get(k) is not None:
            out.setdefault("propiedades", {})[k] = str(props[k])[:200]
    if kind == "coleccion":
        coll = ee.ImageCollection(asset_id)
        dates = normalize_dates(args.get("fechas"))
        if dates:
            coll = coll.filterDate(*dates)
        if region is not None:
            coll = coll.filterBounds(region_geometry(ee, region))
        out["n_imagenes_con_filtros"] = int(coll.size().getInfo())
        first = coll.first().getInfo() if out["n_imagenes_con_filtros"] else None
        if first:
            out["bandas"] = [{"id": b.get("id"), "tipo": (b.get("data_type") or {}).get("precision")} for b in first.get("bands", [])][:40]
            out["propiedades_imagen"] = sorted((first.get("properties") or {}).keys())[:30]
        rng = ee.Dictionary({"ini": coll.aggregate_min("system:time_start"), "fin": coll.aggregate_max("system:time_start")}).getInfo()
        if rng.get("ini") is not None:
            out["primera"] = datetime.datetime.fromtimestamp(rng["ini"] / 1000, datetime.timezone.utc).date().isoformat()
            out["ultima"] = datetime.datetime.fromtimestamp(rng["fin"] / 1000, datetime.timezone.utc).date().isoformat()
    else:
        img = ee.Image(asset_id).getInfo()
        out["bandas"] = [{"id": b.get("id"), "tipo": (b.get("data_type") or {}).get("precision")} for b in img.get("bands", [])][:40]
    return out


def run_code(ee, code, max_chars=8000):
    """Ejecuta codigo Python con `ee` ya inicializado. Devuelve (salida_impresa, result_serializable)."""
    import contextlib
    import io

    ns = {"ee": ee, "result": None, "__name__": "__ee__"}
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf), contextlib.redirect_stderr(buf):
        exec(compile(code, "<earth_engine>", "exec"), ns)
    res = ns.get("result")
    if res is not None and hasattr(res, "getInfo"):
        res = res.getInfo()
    return buf.getvalue()[-max_chars:], res


# ======================================================================== salida
def write_csv(path, rows, columns=None):
    cols = columns or []
    for r in rows:
        for k in r:
            if k not in cols:
                cols.append(k)
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=cols, extrasaction="ignore")
        w.writeheader()
        for r in rows:
            w.writerow({k: ("" if r.get(k) is None else r.get(k)) for k in cols})
    return cols


def pip_command(python_exe, target):
    """Comando de pip para instalar earthengine-api en `target` solo con ruedas (sin compilar ni ejecutar setup.py)."""
    return [python_exe, "-m", "pip", "install", "--target", target, "--only-binary=:all:", "--disable-pip-version-check", "--no-input", "--upgrade", EE_PACKAGE]


def find_python(exe=None):
    """python.exe de la instalacion de QGIS (sys.executable es qgis-bin.exe)."""
    exe = exe or sys.executable
    base = os.path.dirname(os.path.dirname(exe))
    names = ("python.exe", "python3.exe") if os.name == "nt" else ("python3", "python")
    cands = []
    apps = os.path.join(base, "apps")
    if os.path.isdir(apps):
        for d in sorted(os.listdir(apps), reverse=True):
            if d.lower().startswith("python"):
                cands += [os.path.join(apps, d, n) for n in names]
    cands += [os.path.join(os.path.dirname(exe), n) for n in names]
    if os.name != "nt":
        cands += [exe]
    for c in cands:
        if os.path.isfile(c):
            return c
    return None
