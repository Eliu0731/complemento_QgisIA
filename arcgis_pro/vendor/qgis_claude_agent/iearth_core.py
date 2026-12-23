"""Nucleo sin QGIS de la herramienta `iearth` (v0.7.1): datos de iEarth DataHub (Laboratorio Peng Cheng, Star Cloud), por ejemplo GAIA (id=13).

Lo que hace: consulta el catalogo y el indice de mosaicos de iEarth (publico, sin sesion), dice que mosaicos cubren tu zona y anio,
y carga/mosaica/recorta en QGIS los .tif que el usuario haya descargado con su propia cuenta. La DESCARGA exige iniciar sesion en
iEarth: el plugin no la automatiza ni pide ni guarda tokens.
"""
import json
import os
import re
import time

from . import geodata

TOOL = "iearth"
API = "https://data-starcloud.pcl.ac.cn/aiforearth/api"
SITE = "https://data-starcloud.pcl.ac.cn/iearthdata"
DEFAULT_ID = 13
MAX_YEARS = 12
MAX_TILES_REPLY = 60
KNOWN = {13: "GAIA: superficie artificial impermeable global, anual 1985-2025 (30 m, mosaicos de 5x5 grados)"}

SCHEMA = {
    "name": TOOL,
    "description": (
        "Datos de iEarth DataHub (Laboratorio Peng Cheng): por defecto id=13 = GAIA (superficie construida/impermeable anual 1985-2025, 30 m). "
        "El indice es publico pero la DESCARGA exige que el usuario inicie sesion en https://data-starcloud.pcl.ac.cn/iearthdata: el plugin no la automatiza ni pide tokens. "
        "Flujo: catalogo (que anios/capas hay) -> buscar (mosaicos que cubren la region y el/los anios, tamano, cuales ya estan en disco y una lista para bajarlos tu mismo) -> "
        "el usuario descarga los .tif a la carpeta indicada -> cargar (mosaica, recorta a la region y abre la capa). "
        "Para GAIA 1985-2018 tambien sirve Google Earth Engine (asset Tsinghua/FROM-GLC/GAIA/v10) sin descargar nada. Cita: Gong et al. (2020), Remote Sensing of Environment 236, 111510."
    ),
    "input_schema": {
        "type": "object",
        "properties": {
            "action": {"type": "string", "enum": ["catalogo", "buscar", "cargar"]},
            "id": {"type": "integer", "description": "Id del dato en iEarth (13 = GAIA). Otros ids funcionan si comparten la misma estructura (sin verificar)."},
            "anios": {"type": "array", "items": {"type": "string"}, "description": "Anios o rangos: [\"2020\"], [\"2000-2005\"], [\"1990\", \"2024\"] (maximo 12)"},
            "bbox": {"type": "array", "items": {"type": "number"}, "minItems": 4, "maxItems": 4, "description": "[oeste, sur, este, norte] en EPSG:4326"},
            "capa": {"type": "string", "description": "Capa del proyecto cuya extension define la region (se reproyecta a EPSG:4326)"},
            "carpeta": {"type": "string", "description": "Carpeta donde estan (o se pondran) los .tif descargados; por defecto la carpeta de datos del plugin (iearth)"},
            "recortar": {"type": "boolean", "description": "cargar: recorta a la region y guarda un GeoTIFF pequeno (true por defecto)"},
            "name": {"type": "string", "description": "cargar: nombre de la capa"},
        },
        "required": ["action"],
    },
}

INSTRUCCIONES = (
    "Descarga (la haces tu, con tu cuenta): 1) inicia sesion en https://data-starcloud.pcl.ac.cn/iearthdata/login; "
    "2) abre https://data-starcloud.pcl.ac.cn/iearthdata/map?id={id}&r_id={id}; 3) elige/descarga los archivos de la lista "
    "(el codigo de la pagina indica que permite dibujar un poligono para seleccionar mosaicos y ofrece una herramienta de descarga masiva en la propia plataforma: usa solo la que ofrezca el sitio oficial); "
    "4) guarda los .tif en la carpeta indicada y pidele al agente action='cargar'."
)


class IearthError(Exception):
    pass


# ----------------------------------------------------------------- logica pura
def parse_years(spec, available=None):
    """['2000-2003', '2010'] -> [2000, 2001, 2002, 2003, 2010] (ordenado, sin repetir)."""
    if spec in (None, "", []):
        return []
    items = spec if isinstance(spec, (list, tuple)) else re.split(r"[;,\s]+", str(spec))
    out = set()
    for it in items:
        s = str(it).strip()
        if not s:
            continue
        m = re.fullmatch(r"(\d{4})\s*[-:/]\s*(\d{4})", s)
        if m:
            a, b = int(m.group(1)), int(m.group(2))
            if b < a:
                raise IearthError("Rango de anios invertido: %s." % s)
            out.update(range(a, b + 1))
        elif re.fullmatch(r"\d{4}", s):
            out.add(int(s))
        else:
            raise IearthError("Anio no valido: '%s' (usa 2020 o 2000-2005)." % s)
    years = sorted(out)
    if available is not None:
        missing = [y for y in years if y not in available]
        if missing:
            raise IearthError("Ese dato no tiene los anios %s. Disponibles: %s." % (", ".join(map(str, missing)), _span(sorted(available))))
    if len(years) > MAX_YEARS:
        raise IearthError("Pediste %d anios; el maximo por consulta es %d." % (len(years), MAX_YEARS))
    return years


def _span(years):
    if not years:
        return "ninguno"
    return "%d-%d (%d anios)" % (years[0], years[-1], len(years)) if len(years) > 3 else ", ".join(map(str, years))


def parse_catalog(data):
    """Respuesta de getCatalogTree -> {'table', 'suffix', 'tipo', 'grupos': [{'label', 'hijos': [{'label', 'anio'}]}]}."""
    if not isinstance(data, dict) or not data.get("table") or not isinstance(data.get("catalog"), list):
        raise IearthError("iEarth no devolvio un catalogo para ese id (¿id inexistente o servicio en mantenimiento?).")
    groups = []
    for g in data["catalog"]:
        kids = []
        for c in g.get("children") or []:
            label = str(c.get("label") or "")
            m = re.findall(r"(?<!\d)(\d{4})(?!\d)", label)
            kids.append({"label": label, "anio": int(m[-1]) if m else None})
        groups.append({"label": str(g.get("label") or ""), "hijos": kids})
    return {"table": str(data["table"]), "suffix": str(data.get("suffix") or ""), "tipo": str(data.get("type") or ""), "grupos": groups}


def years_available(cat):
    return {k["anio"]: (g["label"], k["label"]) for g in cat["grupos"] for k in g["hijos"] if k["anio"] is not None}


def bbox_ok(bbox):
    try:
        w, s, e, n = [float(x) for x in bbox]
    except (TypeError, ValueError):
        raise IearthError("bbox debe ser [oeste, sur, este, norte] con numeros.")
    if not (-180 <= w < e <= 180 and -90 <= s < n <= 90):
        raise IearthError("bbox no valido o invertido: usa [oeste, sur, este, norte] en grados (EPSG:4326).")
    return [w, s, e, n]


def polygon_wkt(b):
    w, s, e, n = b
    return "POLYGON((%s %s, %s %s, %s %s, %s %s, %s %s))" % (w, s, e, s, e, n, w, n, w, s)


def tile_rows(items):
    """Respuesta de polygonQuery -> filas normalizadas y ordenadas."""
    rows = []
    for it in items or []:
        coords = it.get("coords") or []
        xs, ys = coords[0::2], coords[1::2]
        foot = [round(min(xs), 4), round(min(ys), 4), round(max(xs), 4), round(max(ys), 4)] if xs and ys else None
        rows.append({"archivo": str(it.get("file") or ""), "gid": it.get("gid"), "tamano_mb": round((it.get("size") or 0) / 1_048_576, 2), "huella": foot})
    rows.sort(key=lambda r: r["archivo"])
    return [r for r in rows if r["archivo"]]


def find_local(rows, folder):
    """Marca cada fila con 'ruta' si el .tif existe (busca en la carpeta y subcarpetas, sin distinguir mayusculas)."""
    found = {}
    if folder and os.path.isdir(folder):
        for base, _dirs, files in os.walk(folder):
            for f in files:
                found.setdefault(f.lower(), os.path.join(base, f))
    for r in rows:
        r["ruta"] = found.get(r["archivo"].lower())
        r["en_disco"] = bool(r["ruta"])
    return rows


def window(bbox):
    """projWin de GDAL: [ulx, uly, lrx, lry]."""
    w, s, e, n = bbox
    return [w, n, e, s]


def gdal_mosaic_clip(paths, bbox, out_path, nodata=None):
    """Mosaica (si hay varios) y recorta a bbox (o copia entera si bbox es None). Devuelve out_path. Necesita GDAL (viene con QGIS)."""
    from osgeo import gdal  # noqa: PLC0415

    gdal.UseExceptions()
    src = paths[0]
    vrt = None
    if len(paths) > 1:
        vrt = out_path + ".vrt"
        ds = gdal.BuildVRT(vrt, list(paths))
        if ds is None:
            raise IearthError("GDAL no pudo mosaicar los archivos.")
        ds = None
        src = vrt
    opts = {"format": "GTiff", "creationOptions": ["COMPRESS=DEFLATE", "TILED=YES"]}
    if bbox:
        opts["projWin"] = window(bbox)
        opts["projWinSRS"] = "EPSG:4326"
    res = gdal.Translate(out_path, src, **opts)
    if res is None:
        raise IearthError("GDAL no pudo recortar el raster.")
    res = None
    if vrt and os.path.exists(vrt):
        try:
            os.remove(vrt)
        except OSError:
            pass
    return out_path


# ----------------------------------------------------------------- herramienta
