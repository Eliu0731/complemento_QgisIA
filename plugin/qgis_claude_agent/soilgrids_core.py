"""Nucleo sin QGIS de la herramienta `soilgrids` (v0.7.5): textura del suelo (arena, limo, arcilla) de SoilGrids 2.0 (ISRIC) a 250 m.

Verificado el 21-dic-2026 desde QGIS (Barahona):
- WCS 2.0.1 abierto: https://maps.isric.org/mapserv?map=/map/<clay|sand|silt>.map  (30 coverages por variable: 6 profundidades x mean, Q0.05, Q0.5, Q0.95, uncertainty).
- GetCoverage con SUBSET=Lat(..)&SUBSET=Long(..) en EPSG:4326 devuelve un GeoTIFF Int16 en g/kg (dividir entre 10 = %), sin nodata declarado:
  el 0 significa "sin dato" (mar, agua, urbano). Donde hay dato, arena+limo+arcilla suma 999-1001 g/kg.
- Un pixel interior coincide exactamente con la API REST puntual (399/315/286 g/kg).
Licencia CC BY 4.0 (ISRIC). Cita: Poggio et al. (2021), SOIL 7, 217-240, https://doi.org/10.5194/soil-7-217-2021

La reclasificacion a conductividad hidraulica (K) NO trae tabla propia: la aporta el usuario (k_por_textura / rangos_k), porque no se pudo verificar una tabla FAO publicada.
"""
import os
import re

from . import geodata

TOOL = "soilgrids"
HOST = "maps.isric.org"
WCS = "https://maps.isric.org/mapserv"
VARIABLES = ("clay", "sand", "silt")
NOMBRES_VAR = {"clay": "arcilla", "sand": "arena", "silt": "limo"}
ALIAS_VAR = {"arcilla": "clay", "arena": "sand", "limo": "silt", "clay": "clay", "sand": "sand", "silt": "silt"}
PROFUNDIDADES = ("0-5cm", "5-15cm", "15-30cm", "30-60cm", "60-100cm", "100-200cm")
# La cobertura "uncertainty" existe en el WCS pero no se ofrece: su unidad/escala no se verifico (mean y los cuantiles si estan en g/kg).
ESTADISTICOS = ("mean", "Q0.05", "Q0.5", "Q0.95")
MAX_LADO_GRADOS = 6.0
MAX_ARCHIVOS = 12
MAX_PROF_TEXTURA = 3
NODATA_PCT = -9999.0
CITA = ("SoilGrids 2.0 (ISRIC - World Soil Information), 250 m, licencia CC BY 4.0. Poggio et al. (2021), SOIL 7, 217-240, https://doi.org/10.5194/soil-7-217-2021. "
        "Son predicciones modeladas (con incertidumbre), no mediciones de campo.")

# Clases de textura USDA (12) en el orden de los codigos del raster: (codigo, nombre ingles, nombre espanol, color RGB)
TEXTURAS = (
    (1, "sand", "Arena", (250, 240, 150)),
    (2, "loamy sand", "Arena franca", (240, 215, 120)),
    (3, "sandy loam", "Franco arenoso", (225, 185, 105)),
    (4, "loam", "Franco", (190, 160, 90)),
    (5, "silt loam", "Franco limoso", (170, 190, 130)),
    (6, "silt", "Limo", (140, 190, 160)),
    (7, "sandy clay loam", "Franco arcillo arenoso", (215, 150, 110)),
    (8, "clay loam", "Franco arcilloso", (185, 120, 100)),
    (9, "silty clay loam", "Franco arcillo limoso", (150, 125, 130)),
    (10, "sandy clay", "Arcilla arenosa", (200, 100, 80)),
    (11, "silty clay", "Arcilla limosa", (120, 105, 150)),
    (12, "clay", "Arcilla", (140, 70, 70)),
)

SCHEMA = {
    "name": TOOL,
    "description": (
        "Textura del suelo global de SoilGrids 2.0 (ISRIC, 250 m, CC BY 4.0) por el WCS abierto de ISRIC (sin cuenta): arena, limo y arcilla en 6 profundidades "
        "(0-5, 5-15, 15-30, 30-60, 60-100, 100-200 cm). Entrega g/kg crudo y en % (el 0 de SoilGrids = sin dato, se enmascara). "
        "action='info': variables, profundidades y cita (sin red). action='descargar': baja variables/profundidades/estadistico para una region (bbox o capa) y carga rasters en %. "
        "action='textura': baja arena+limo+arcilla de una o varias profundidades y genera el raster de clases de textura USDA (12 clases, con paleta); "
        "si das k_por_textura (K en cm/h por clase) crea ademas un raster de K, y con rangos_k lo reclasifica: el plugin NO trae una tabla de K propia "
        "(no se pudo verificar una tabla FAO), la pone el usuario con su fuente. Region maxima 6x6 grados. Son valores modelados, no medidos."
    ),
    "input_schema": {
        "type": "object",
        "properties": {
            "action": {"type": "string", "enum": ["info", "descargar", "textura"]},
            "variables": {"type": "array", "items": {"type": "string", "enum": ["clay", "sand", "silt", "arcilla", "arena", "limo"]}, "description": "descargar: por defecto las tres"},
            "profundidades": {"type": "array", "items": {"type": "string", "enum": list(PROFUNDIDADES)}, "description": "Por defecto ['0-5cm']. Maximo 12 archivos (variables x profundidades); en textura, 3 profundidades."},
            "estadistico": {"type": "string", "enum": list(ESTADISTICOS), "description": "Por defecto mean (Q0.05/Q0.5/Q0.95 = cuantiles de la prediccion)"},
            "bbox": {"type": "array", "items": {"type": "number"}, "minItems": 4, "maxItems": 4, "description": "[oeste, sur, este, norte] en EPSG:4326 (maximo 6 grados por lado)"},
            "capa_region": {"type": "string", "description": "Capa del proyecto cuya extension define la region (en vez de bbox)"},
            "k_por_textura": {"type": "object", "description": "textura: K en cm/h por clase, p. ej. {\"sand\": 21, \"clay\": 0.06}. Claves en ingles USDA o espanol; las clases sin valor quedan sin dato. Indica la fuente de la tabla en tu respuesta."},
            "rangos_k": {"type": "array", "items": {"type": "object", "properties": {"max": {"type": ["number", "null"]}, "etiqueta": {"type": "string"}}, "required": ["etiqueta"]},
                         "description": "textura (con k_por_textura): clases de K en orden creciente; cada una con limite superior 'max' (cm/h, inclusive; null en la ultima = sin tope) y su etiqueta"},
            "name": {"type": "string", "description": "Prefijo del nombre de las capas en QGIS"},
        },
        "required": ["action"],
    },
}


class SoilgridsError(Exception):
    pass


def parse_variables(value):
    items = value if isinstance(value, (list, tuple)) else ([] if value in (None, "") else re.split(r"[,\s]+", str(value)))
    out = []
    for v in items:
        key = ALIAS_VAR.get(geodata.fold(str(v)).strip())
        if not key:
            raise SoilgridsError("Variable no valida: '%s'. Usa arcilla/clay, arena/sand o limo/silt." % v)
        if key not in out:
            out.append(key)
    return out or list(VARIABLES)


def parse_depths(value, maximum=MAX_ARCHIVOS):
    items = value if isinstance(value, (list, tuple)) else ([] if value in (None, "") else re.split(r"[,\s]+", str(value)))
    out = []
    for d in items:
        d = str(d).strip().replace(" ", "")
        if d and not d.endswith("cm"):
            d += "cm"
        if d not in PROFUNDIDADES:
            raise SoilgridsError("Profundidad no valida: '%s'. Opciones: %s." % (d, ", ".join(PROFUNDIDADES)))
        if d not in out:
            out.append(d)
    out = out or ["0-5cm"]
    if len(out) > maximum:
        raise SoilgridsError("Demasiadas profundidades (%d, maximo %d)." % (len(out), maximum))
    return out


def parse_stat(value):
    text = str(value or "mean").strip()
    for s in ESTADISTICOS:
        if s.lower() == text.lower():
            return s
    raise SoilgridsError("Estadistico no valido: '%s'. Opciones: %s." % (text, ", ".join(ESTADISTICOS)))


def check_bbox(bbox):
    try:
        w, s, e, n = [float(x) for x in bbox]
    except (TypeError, ValueError):
        raise SoilgridsError("La region debe ser [oeste, sur, este, norte] con numeros.")
    if not (-180 <= w < e <= 180 and -90 <= s < n <= 90):
        raise SoilgridsError("Region no valida o invertida: usa [oeste, sur, este, norte] en EPSG:4326.")
    if e - w > MAX_LADO_GRADOS or n - s > MAX_LADO_GRADOS:
        raise SoilgridsError("La region es demasiado grande (%.2f x %.2f grados; maximo %g por lado): acotala por provincia o zona." % (e - w, n - s, MAX_LADO_GRADOS))
    return [w, s, e, n]


def plan(args, action, region):
    """Valida los argumentos y devuelve la lista de descargas: [{var, prof, stat, coverage}]."""
    if action == "textura":
        variables = list(VARIABLES)
        depths = parse_depths(args.get("profundidades"), MAX_PROF_TEXTURA)
    else:
        variables = parse_variables(args.get("variables"))
        depths = parse_depths(args.get("profundidades"))
    stat = parse_stat(args.get("estadistico"))
    if region is None:
        raise SoilgridsError("Indica la region con bbox o capa_region.")
    bbox = check_bbox(region)
    if len(variables) * len(depths) > MAX_ARCHIVOS:
        raise SoilgridsError("Son %d archivos (maximo %d): reduce variables o profundidades." % (len(variables) * len(depths), MAX_ARCHIVOS))
    if action == "textura":
        if args.get("rangos_k") and not args.get("k_por_textura"):
            raise SoilgridsError("rangos_k necesita k_por_textura (la tabla de K por clase).")
        table_k(args.get("k_por_textura"))
        clean_ranges(args.get("rangos_k"))
    jobs = [{"var": v, "prof": d, "stat": stat, "coverage": "%s_%s_%s" % (v, d, stat)} for d in depths for v in variables]
    return {"jobs": jobs, "bbox": bbox, "stat": stat, "profundidades": depths, "variables": variables}


def wcs_url(var, coverage, bbox):
    from urllib.parse import urlencode

    w, s, e, n = bbox
    q = [("map", "/map/%s.map" % var), ("SERVICE", "WCS"), ("VERSION", "2.0.1"), ("REQUEST", "GetCoverage"), ("COVERAGEID", coverage), ("FORMAT", "image/tiff"),
         ("SUBSET", "Lat(%s,%s)" % (repr(s), repr(n))), ("SUBSET", "Long(%s,%s)" % (repr(w), repr(e))),
         ("SUBSETTINGCRS", "http://www.opengis.net/def/crs/EPSG/0/4326"), ("OUTPUTCRS", "http://www.opengis.net/def/crs/EPSG/0/4326")]
    return WCS + "?" + urlencode(q)


def stem(job, bbox, stamp):
    tag = "%.3f_%.3f_%.3f_%.3f" % tuple(bbox)
    return geodata.safe_filename("soilgrids_%s_%s_%s_%s_%s" % (job["var"], job["prof"], job["stat"], tag.replace("-", "m"), stamp), "soilgrids")


# ---------------------------------------------------------------- textura USDA
def _clase_escalar(sand, silt, clay):
    """Clase USDA (codigo 1-12) de un punto en % (arena+limo+arcilla ~ 100). 0 si no cae en ninguna."""
    if silt + 1.5 * clay < 15:
        return 1
    if silt + 1.5 * clay >= 15 and silt + 2 * clay < 30:
        return 2
    if (7 <= clay < 20 and sand > 52 and silt + 2 * clay >= 30) or (clay < 7 and silt < 50 and silt + 2 * clay >= 30):
        return 3
    if 7 <= clay < 27 and 28 <= silt < 50 and sand <= 52:
        return 4
    if (silt >= 50 and 12 <= clay < 27) or (50 <= silt < 80 and clay < 12):
        return 5
    if silt >= 80 and clay < 12:
        return 6
    if 20 <= clay < 35 and silt < 28 and sand > 45:
        return 7
    if 27 <= clay < 40 and 20 < sand <= 45:
        return 8
    if 27 <= clay < 40 and sand <= 20:
        return 9
    if clay >= 35 and sand > 45:
        return 10
    if clay >= 40 and silt >= 40:
        return 11
    if clay >= 40 and sand <= 45 and silt < 40:
        return 12
    return 0


def clase_textura(sand, silt, clay):
    """Clase de textura USDA de un punto (porcentajes). Normaliza a suma 100."""
    total = float(sand) + float(silt) + float(clay)
    if total <= 0:
        return 0
    k = 100.0 / total
    return _clase_escalar(float(sand) * k, float(silt) * k, float(clay) * k)


def clases_textura(sand, silt, clay):
    """Version vectorizada (numpy) de clase_textura: arrays en % -> array uint8 (0 = sin dato / sin clase)."""
    import numpy as np

    sand, silt, clay = (np.asarray(a, dtype="float64") for a in (sand, silt, clay))
    total = sand + silt + clay
    ok = total > 0
    k = np.where(ok, 100.0 / np.where(ok, total, 1.0), 0.0)
    s, t, c = sand * k, silt * k, clay * k
    conds = [
        t + 1.5 * c < 15,
        (t + 1.5 * c >= 15) & (t + 2 * c < 30),
        ((c >= 7) & (c < 20) & (s > 52) & (t + 2 * c >= 30)) | ((c < 7) & (t < 50) & (t + 2 * c >= 30)),
        (c >= 7) & (c < 27) & (t >= 28) & (t < 50) & (s <= 52),
        ((t >= 50) & (c >= 12) & (c < 27)) | ((t >= 50) & (t < 80) & (c < 12)),
        (t >= 80) & (c < 12),
        (c >= 20) & (c < 35) & (t < 28) & (s > 45),
        (c >= 27) & (c < 40) & (s > 20) & (s <= 45),
        (c >= 27) & (c < 40) & (s <= 20),
        (c >= 35) & (s > 45),
        (c >= 40) & (t >= 40),
        (c >= 40) & (s <= 45) & (t < 40),
    ]
    out = np.select(conds, list(range(1, 13)), default=0).astype("uint8")
    out[~ok] = 0
    return out


def class_by_name():
    out = {}
    for code, en, es, _ in TEXTURAS:
        out[geodata.fold(en)] = code
        out[geodata.fold(es)] = code
    return out


def table_k(raw):
    """{'sand': 21, 'Arcilla': 0.06} -> {codigo: K cm/h}. Error si una clave no es una clase o un valor no es numerico >= 0."""
    if raw in (None, "", {}):
        return {}
    if not isinstance(raw, dict):
        raise SoilgridsError("k_por_textura debe ser un objeto {clase: K en cm/h}.")
    names = class_by_name()
    out = {}
    for key, val in raw.items():
        code = names.get(geodata.fold(str(key)).strip())
        if not code:
            raise SoilgridsError("Clase de textura desconocida: '%s'. Clases: %s." % (key, ", ".join(t[1] for t in TEXTURAS)))
        try:
            k = float(val)
        except (TypeError, ValueError):
            raise SoilgridsError("K de '%s' no es un numero." % key)
        if not (k >= 0):
            raise SoilgridsError("K de '%s' debe ser >= 0 (cm/h)." % key)
        out[code] = k
    return out


def clean_ranges(raw):
    """rangos_k -> [(max|None, etiqueta)] en orden creciente; solo el ultimo puede no tener tope."""
    if raw in (None, "", []):
        return []
    if not isinstance(raw, (list, tuple)) or not raw:
        raise SoilgridsError("rangos_k debe ser una lista de {max, etiqueta}.")
    out, prev = [], None
    for i, item in enumerate(raw):
        if not isinstance(item, dict) or not str(item.get("etiqueta") or "").strip():
            raise SoilgridsError("Cada rango necesita 'etiqueta'.")
        mx = item.get("max")
        if mx is None:
            if i != len(raw) - 1:
                raise SoilgridsError("Solo el ultimo rango puede ir sin 'max'.")
        else:
            try:
                mx = float(mx)
            except (TypeError, ValueError):
                raise SoilgridsError("'max' del rango '%s' no es un numero." % item.get("etiqueta"))
            if prev is not None and mx <= prev:
                raise SoilgridsError("Los 'max' de rangos_k deben ir en orden creciente.")
            prev = mx
        out.append((mx, str(item["etiqueta"]).strip()))
    if len(out) > 20:
        raise SoilgridsError("rangos_k admite hasta 20 rangos.")
    return out


def range_index(value, ranges):
    """Codigo (1..n) del rango que contiene value; limite superior inclusivo."""
    for i, (mx, _) in enumerate(ranges, 1):
        if mx is None or value <= mx:
            return i
    return len(ranges)


# ---------------------------------------------------------------- rasters (GDAL, solo dentro de QGIS)
def _gdal():
    from osgeo import gdal

    gdal.UseExceptions()
    return gdal


def read_band(path):
    gdal = _gdal()
    ds = gdal.Open(path)
    arr = ds.GetRasterBand(1).ReadAsArray()
    return arr, ds.GetGeoTransform(), ds.GetProjection()


def _write(path, array, gt, proj, gdal_type, nodata=None, colors=None, names=None):
    gdal = _gdal()
    ysize, xsize = array.shape
    ds = gdal.GetDriverByName("GTiff").Create(path, xsize, ysize, 1, gdal_type, options=["COMPRESS=DEFLATE", "TILED=YES"])
    ds.SetGeoTransform(gt)
    ds.SetProjection(proj)
    band = ds.GetRasterBand(1)
    if nodata is not None:
        band.SetNoDataValue(nodata)
    if colors:
        ct = gdal.ColorTable()
        for code, rgb in colors.items():
            ct.SetColorEntry(int(code), tuple(rgb) + (255,))
        band.SetRasterColorTable(ct)
        band.SetRasterColorInterpretation(gdal.GCI_PaletteIndex)
    if names:
        band.SetCategoryNames(names)
    band.WriteArray(array)
    band.FlushCache()
    ds = None
    return path


def pct_arrays(arrays):
    """{var: array g/kg} -> {var: array % float32}. 0 = sin dato (con las tres variables, donde arena+limo+arcilla = 0); el sin dato queda en NODATA_PCT."""
    import numpy as np

    shapes = {a.shape for a in arrays.values()}
    if len(shapes) != 1:
        raise SoilgridsError("Los rasters descargados no tienen el mismo tamano.")
    if all(v in arrays for v in VARIABLES):
        nodata = sum(arrays[v].astype("int32") for v in VARIABLES) == 0
    else:
        nodata = None
    out = {}
    for var, arr in arrays.items():
        mask = nodata if nodata is not None else (arr == 0)
        out[var] = np.where(mask, NODATA_PCT, arr.astype("float32") / 10.0).astype("float32")
    return out


def texture_array(sand, silt, clay):
    """Arrays g/kg -> (clases USDA uint8, 0 = sin dato; conteo de pixeles por clase en espanol)."""
    if not (sand.shape == silt.shape == clay.shape):
        raise SoilgridsError("Los rasters descargados no tienen el mismo tamano.")
    cls = clases_textura(sand.astype("float64") / 10.0, silt.astype("float64") / 10.0, clay.astype("float64") / 10.0)
    return cls, {es: int((cls == code).sum()) for code, _, es, _ in TEXTURAS}


def k_arrays(cls, kmap, ranges):
    """Clases de textura + {codigo: K cm/h} -> (K float32 con NODATA_PCT, raster de rangos uint8 o None, conteo por rango o None)."""
    import numpy as np

    k = np.full(cls.shape, NODATA_PCT, dtype="float32")
    for code, val in kmap.items():
        k[cls == code] = val
    if not ranges:
        return k, None, None
    rc = np.zeros(cls.shape, dtype="uint8")
    valid = k != NODATA_PCT
    maxes = [mx for mx, _ in ranges]
    for i, mx in enumerate(maxes, 1):
        lower = maxes[i - 2] if i > 1 else None
        sel = valid & (k <= mx if mx is not None else True)
        if lower is not None:
            sel &= k > lower
        rc[sel & (rc == 0)] = i
    return k, rc, {lab: int((rc == i).sum()) for i, (_, lab) in enumerate(ranges, 1)}


def k_class_colors(n):
    """Colores {codigo: RGB} de n clases de K (de rojo = lenta a azul = rapida)."""
    ramp = [(215, 48, 39), (252, 141, 89), (254, 224, 144), (224, 243, 248), (145, 191, 219), (69, 117, 180)]
    return {i: ramp[min(len(ramp) - 1, round((i - 1) * (len(ramp) - 1) / max(1, n - 1)))] for i in range(1, n + 1)}


# ---- GDAL (solo dentro de QGIS): leen/escriben con las funciones puras de arriba
def make_pct(raw_paths, dest_for):
    """raw_paths {var: ruta g/kg} -> {var: ruta % Float32}."""
    arrays, gt, proj = {}, None, None
    for var, path in raw_paths.items():
        arrays[var], gt, proj = read_band(path)
    return {var: _write(dest_for(var), pct, gt, proj, _gdal().GDT_Float32, nodata=NODATA_PCT) for var, pct in pct_arrays(arrays).items()}


def make_texture(raw_paths, dest):
    """Raster de clases USDA (Byte, 0 = sin dato) y conteo de pixeles por clase."""
    sand, gt, proj = read_band(raw_paths["sand"])
    silt, _, _ = read_band(raw_paths["silt"])
    clay, _, _ = read_band(raw_paths["clay"])
    cls, counts = texture_array(sand, silt, clay)
    colors = {code: rgb for code, _, _, rgb in TEXTURAS}
    names = [""] + [es for _, _, es, _ in TEXTURAS]
    _write(dest, cls, gt, proj, _gdal().GDT_Byte, nodata=0, colors=colors, names=names)
    return cls, counts, (gt, proj)


def make_k(cls, kmap, ranges, gt, proj, dest_k, dest_class):
    """Raster de K (cm/h, Float32) por clase de textura; con ranges, ademas raster de rangos (Byte)."""
    k, rc, counts = k_arrays(cls, kmap, ranges)
    _write(dest_k, k, gt, proj, _gdal().GDT_Float32, nodata=NODATA_PCT)
    if rc is None:
        return None
    colors = k_class_colors(len(ranges))
    _write(dest_class, rc, gt, proj, _gdal().GDT_Byte, nodata=0, colors=colors, names=[""] + [lab for _, lab in ranges])
    return counts


def free_name(folder, name):
    path = os.path.join(folder, name)
    base, ext = os.path.splitext(path)
    n = 1
    while os.path.exists(path):
        n += 1
        path = "%s_%d%s" % (base, n, ext)
    return path
