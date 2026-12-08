"""GEM-15 (Google Elevation Models, 15 m): localizacion de celdas, validacion y recorte.

Modulo puro (sin qgis): la ventana de lectura HTTP la hace GDAL sobre los COG publicos
(/vsicurl), asi que NO se descargan celdas completas (DTM 50-260 MB, DSM 0.2-1.3 GB cada una).
El modulo gdal/osr se recibe por parametro en clip() para poder probarlo sin GDAL.
"""
import json
import math
import re
import time

STAC_BASE = "https://storage.googleapis.com/climate-and-sustainability/gem-15_v1.1.0/stac/gem-15/"
DATA_BASE = "https://storage.googleapis.com/climate-and-sustainability/gem-15_v1.1.0/"
STAC_ROOT = "https://storage.googleapis.com/climate-and-sustainability/gem-15_v1.1.0/stac/catalog.json"
VIEWER = "https://github.com/bertt/gem15"

GSD = 15.0
LAT_MIN, LAT_MAX = -61.0, 84.0
MAX_CELLS = 16
CACHE_SECONDS = 6 * 3600
MAX_GROUP_BYTES = 2_000_000

DSM_BANDS = ["dsm", "dsm_percentile_5", "dsm_percentile_50", "dsm_percentile_95", "dsm_std"]
PRODUCTS = {
    "dtm": {"nombre": "Modelo de terreno (DTM)", "bandas": ["dtm"]},
    "dsm": {"nombre": "Modelo de superficie (DSM)", "bandas": DSM_BANDS},
}
RESAMPLING = ("near", "bilinear", "cubic")

CITA = ("Google, GEM-15 (Google Elevation Models, 15 m), CC-BY-4.0 (c) Google. "
        "Derivado de imagenes opticas estereo submetricas; alturas ortometricas (EGM96) segun el visor bertt/gem15: confirmalo en la documentacion de Google.")


class GemError(ValueError):
    pass


# ------------------------------------------------------------------ nombres
def fmt_coord(v):
    """-71 -> 'm71'; 18 -> '18'; 0 -> '0' (convencion de los ids de celda)."""
    v = int(v)
    return ("m" if v < 0 else "") + str(abs(v))


def group_id(lat0, lon0):
    """Grupo de 10x10 grados por su esquina suroeste: lat 18, lon -71 -> 'p10_m80'."""
    la = int(math.floor(lat0 / 10.0) * 10)
    lo = int(math.floor(lon0 / 10.0) * 10)
    return "%s%d_%s%d" % ("p" if la >= 0 else "m", abs(la), "p" if lo >= 0 else "m", abs(lo))


def cell_id(lon0, lat0):
    """Celda de 1x1 grado por su esquina suroeste: lon -71, lat 18 -> 'wm71s18'."""
    return "w%ss%s" % (fmt_coord(lon0), fmt_coord(lat0))


def asset_url(group, cell, product):
    return "%s%s/%s/%s/zall/mosaic.tif" % (DATA_BASE, group, cell, product)


def group_catalog_url(group):
    return "%s%s/catalog.json" % (STAC_BASE, group)


def item_url(group, cell):
    return "%s%s/%s/%s.json" % (STAC_BASE, group, cell, cell)


# --------------------------------------------------------------- argumentos
def parse_bbox(value):
    """Acepta [oeste, sur, este, norte] o un dict con west/south/east/north. Devuelve 4 floats."""
    if isinstance(value, dict):
        try:
            value = [value[k] for k in ("west", "south", "east", "north")]
        except KeyError:
            raise GemError("bbox como objeto necesita west, south, east y north.")
    if isinstance(value, str):
        try:
            value = [float(x) for x in re.split(r"[,\s;]+", value.strip()) if x]
        except ValueError:
            raise GemError("bbox debe ser [oeste, sur, este, norte] en grados.")
    if not isinstance(value, (list, tuple)) or len(value) != 4:
        raise GemError("bbox debe ser [oeste, sur, este, norte] en grados decimales (EPSG:4326).")
    try:
        w, s, e, n = (float(x) for x in value)
    except (TypeError, ValueError):
        raise GemError("bbox debe contener numeros.")
    if not all(math.isfinite(x) for x in (w, s, e, n)):
        raise GemError("bbox tiene valores no finitos.")
    if not (-180 <= w < e <= 180):
        raise GemError("bbox: se requiere -180 <= oeste < este <= 180 (no se admite cruzar el antimeridiano: pide dos bbox).")
    if not (s < n):
        raise GemError("bbox: el sur debe ser menor que el norte.")
    if n <= LAT_MIN or s >= LAT_MAX:
        raise GemError("GEM-15 cubre de %g a %g grados de latitud; el bbox queda fuera." % (LAT_MIN, LAT_MAX))
    return (w, max(s, LAT_MIN), e, min(n, LAT_MAX))


def parse_product(args):
    """Devuelve (producto, bandas 1-based, nombres de banda)."""
    product = (args.get("product") or "dtm").strip().lower()
    if product not in PRODUCTS:
        raise GemError("product debe ser 'dtm' (terreno) o 'dsm' (superficie).")
    names = PRODUCTS[product]["bandas"]
    raw = args.get("bands")
    if raw in (None, "", []):
        return product, [1], [names[0]]
    if isinstance(raw, (str, int)):
        raw = [raw]
    out = []
    for b in raw:
        if isinstance(b, str) and b.strip().lower() in names:
            idx = names.index(b.strip().lower()) + 1
        else:
            try:
                idx = int(b)
            except (TypeError, ValueError):
                raise GemError("bands: usa numeros (1-%d) o nombres: %s." % (len(names), ", ".join(names)))
        if not 1 <= idx <= len(names):
            raise GemError("El producto %s tiene %d banda(s): %s." % (product, len(names), ", ".join(names)))
        if idx not in out:
            out.append(idx)
    return product, out, [names[i - 1] for i in out]


def parse_crs(value):
    """None/'native'/'utm' -> None (UTM de la celda central); 'EPSG:4326' o 4326 -> 4326."""
    if value in (None, "", 0):
        return None
    if isinstance(value, str) and value.strip().lower() in ("native", "nativo", "utm", "auto"):
        return None
    m = re.fullmatch(r"(?:epsg:)?\s*(\d{4,6})", str(value).strip(), flags=re.I)
    if not m:
        raise GemError("crs debe ser 'native' (UTM de origen, por defecto) o un codigo EPSG como 'EPSG:4326'.")
    return int(m.group(1))


def parse_resampling(value):
    """None -> automatico (near si no hay que reproyectar, bilinear si si)."""
    if value in (None, ""):
        return None
    v = str(value).strip().lower()
    if v not in RESAMPLING:
        raise GemError("resampling debe ser near, bilinear o cubic.")
    return v


# ------------------------------------------------------------------- celdas
def cells_for_bbox(bbox):
    """Celdas de 1x1 grado que intersectan el bbox (un borde exacto en un entero no suma otra celda)."""
    w, s, e, n = bbox
    eps = 1e-9
    lon_a, lon_b = int(math.floor(w + eps)), int(math.ceil(e - eps)) - 1
    lat_a, lat_b = int(math.floor(s + eps)), int(math.ceil(n - eps)) - 1
    cells = []
    for la in range(lat_a, lat_b + 1):
        for lo in range(lon_a, lon_b + 1):
            cells.append({"cell": cell_id(lo, la), "group": group_id(la, lo), "lon0": lo, "lat0": la})
    if len(cells) > MAX_CELLS:
        raise GemError("El bbox toca %d celdas de 1x1 grado (maximo %d). Acota el area o pide por partes." % (len(cells), MAX_CELLS))
    return cells


def parse_group_catalog(text):
    """Ids de celda que existen en un grupo (catalogo STAC estatico)."""
    try:
        data = json.loads(text)
    except ValueError:
        raise GemError("El catalogo de GEM-15 no es JSON valido.")
    out = set()
    for link in data.get("links", []):
        if link.get("rel") == "item":
            out.add(str(link.get("title") or "").strip() or str(link.get("href", "")).split("/")[-1].replace(".json", ""))
    out.discard("")
    return out


def estimate(bbox, nbands, res=GSD):
    """Pixeles y bytes sin comprimir del recorte (aprox., plano local)."""
    w, s, e, n = bbox
    mid = math.radians((s + n) / 2.0)
    width_m = (e - w) * 111320.0 * max(math.cos(mid), 0.01)
    height_m = (n - s) * 110574.0
    px = max(1, int(width_m / res)) * max(1, int(height_m / res))
    return {"pixeles": px, "mb_sin_comprimir": round(px * 4 * nbands / 1e6, 1)}


def describe():
    return {
        "fuente": "GEM-15: Google Elevation Models a 15 m (Google, producto abierto)",
        "resolucion_m": GSD,
        "cobertura": "latitudes %g a %g, celdas de 1x1 grado; faltan celdas de mar abierto y hay huecos (NaN) en el dato" % (LAT_MIN, LAT_MAX),
        "productos": {k: {"nombre": v["nombre"], "bandas": v["bandas"]} for k, v in PRODUCTS.items()},
        "formato": "GeoTIFF optimizado para la nube (COG), float32, nodata NaN, en UTM local (EPSG:326xx/327xx)",
        "tamano_por_celda": "DTM ~50-260 MB; DSM (5 bandas) ~0.2-1.3 GB: por eso se recorta el bbox leyendo solo las ventanas necesarias",
        "datum_vertical": "alturas ortometricas EGM96 (EPSG:5773) segun el visor bertt/gem15; no son elipsoidales",
        "licencia": "CC-BY-4.0 (c) Google: cita al productor",
        "catalogo_stac": STAC_ROOT,
        "visor": VIEWER,
        "uso": "action='load' con bbox [oeste, sur, este, norte]; product 'dtm' (terreno, por defecto) o 'dsm'; para ver sin descargar usa action='cells' y add_remote_layer(kind='cog') con la url de la celda.",
    }


# ------------------------------------------------------------------- cache
_CACHE = {}


def cache_get(key):
    hit = _CACHE.get(key)
    if hit and time.time() - hit[0] < CACHE_SECONDS:
        return hit[1]
    return None


def cache_put(key, value):
    _CACHE[key] = (time.time(), value)


# ------------------------------------------------------------------- recorte
def _transform_bounds(osr, src_epsg, dst_srs, bbox):
    s = osr.SpatialReference()
    s.ImportFromEPSG(src_epsg)
    for srs in (s, dst_srs):
        try:
            srs.SetAxisMappingStrategy(osr.OAMS_TRADITIONAL_GIS_ORDER)
        except AttributeError:
            pass
    ct = osr.CoordinateTransformation(s, dst_srs)
    w, so, e, n = bbox
    pts = []
    k = 20
    for i in range(k + 1):
        t = i / float(k)
        pts += [(w + (e - w) * t, so), (w + (e - w) * t, n), (w, so + (n - so) * t), (e, so + (n - so) * t)]
    xs, ys = [], []
    for x, y in pts:
        p = ct.TransformPoint(x, y)
        xs.append(p[0])
        ys.append(p[1])
    return min(xs), min(ys), max(xs), max(ys)


def clip(sources, bbox, bands, band_names, out_path, gdal, osr, dst_epsg=None, resampling=None,
         progress=None, cancelled=None, centre=None):
    """Recorta el bbox (EPSG:4326) de varias celdas COG y escribe un GeoTIFF comprimido.

    sources: lista de dicts {cell, url}; progress(pct) y cancelled() son opcionales.
    Devuelve un dict con tamano, CRS, % de pixeles validos, minimo y maximo.
    """
    gdal.UseExceptions()
    opened, skipped, epsgs = [], [], {}
    for i, src in enumerate(sources):
        if cancelled and cancelled():
            raise GemError("Cancelado.")
        try:
            ds = gdal.Open("/vsicurl/" + src["url"])
        except Exception as exc:
            skipped.append("%s: %s" % (src["cell"], str(exc).strip()[:120]))
            continue
        srs = osr.SpatialReference(wkt=ds.GetProjection())
        code = srs.GetAuthorityCode(None)
        if not code:
            skipped.append("%s: sin CRS" % src["cell"])
            continue
        epsgs[src["cell"]] = int(code)
        opened.append((src, ds))
        if progress:
            progress(5.0 * (i + 1) / len(sources))
    if not opened:
        raise GemError("No se pudo abrir ninguna celda de GEM-15: " + ("; ".join(skipped) or "sin fuentes") + ".")

    if dst_epsg is None:
        name = (centre or {}).get("cell")
        dst_epsg = epsgs.get(name) or max(set(epsgs.values()), key=list(epsgs.values()).count)
    dst = osr.SpatialReference()
    dst.ImportFromEPSG(dst_epsg)
    try:
        dst.SetAxisMappingStrategy(osr.OAMS_TRADITIONAL_GIS_ORDER)
    except AttributeError:
        pass
    geographic = bool(dst.IsGeographic())
    res = GSD / 111320.0 if geographic else GSD
    xmin, ymin, xmax, ymax = _transform_bounds(osr, 4326, dst, bbox)
    ref = next((ds for src, ds in opened if epsgs[src["cell"]] == dst_epsg), None)
    if ref is not None and not geographic:               # alinea a la rejilla de origen: sin remuestreo
        gt = ref.GetGeoTransform()
        x0, y0, step = gt[0], gt[3], abs(gt[1])
        xmin = x0 + math.floor((xmin - x0) / step) * step
        xmax = x0 + math.ceil((xmax - x0) / step) * step
        ymin = y0 - math.ceil((y0 - ymin) / step) * step
        ymax = y0 - math.floor((y0 - ymax) / step) * step
    reproject = any(code != dst_epsg for code in epsgs.values()) or geographic
    method = resampling or ("bilinear" if reproject else "near")

    datasets = []
    for src, ds in opened:
        if bands == [1]:
            datasets.append(ds)
        else:
            datasets.append(gdal.Translate("", ds, format="VRT", bandList=list(bands)))

    def cb(complete, message, data):
        if progress:
            progress(5.0 + 90.0 * complete)
        return 0 if (cancelled and cancelled()) else 1

    opts = gdal.WarpOptions(
        format="GTiff", outputBounds=(xmin, ymin, xmax, ymax), dstSRS="EPSG:%d" % dst_epsg, xRes=res, yRes=res,
        resampleAlg=method, srcNodata="nan", dstNodata="nan", multithread=True, callback=cb,
        creationOptions=["COMPRESS=DEFLATE", "PREDICTOR=3", "TILED=YES", "BIGTIFF=IF_SAFER"],
    )
    out = gdal.Warp(out_path, datasets, options=opts)
    if out is None:
        raise GemError("Cancelado." if (cancelled and cancelled()) else "GDAL no pudo escribir el recorte.")
    for i, name in enumerate(band_names, 1):
        try:
            out.GetRasterBand(i).SetDescription(name)
        except Exception:
            pass
    width, height = out.RasterXSize, out.RasterYSize
    b1 = out.GetRasterBand(1)
    sample = b1.ReadAsArray(buf_xsize=min(width, 1024), buf_ysize=min(height, 1024))
    valid = sample[~_isnan(sample)]
    stats = {
        "ancho": width, "alto": height, "epsg": dst_epsg, "resolucion": round(res, 8) if geographic else res,
        "celdas_usadas": [s["cell"] for s, _ in opened], "celdas_omitidas": skipped,
        "remuestreo": method, "validos_pct": round(100.0 * valid.size / max(sample.size, 1), 1),
        "min": round(float(valid.min()), 1) if valid.size else None,
        "max": round(float(valid.max()), 1) if valid.size else None,
    }
    out = None
    datasets = None
    if progress:
        progress(100.0)
    return stats


def _isnan(arr):
    return arr != arr
