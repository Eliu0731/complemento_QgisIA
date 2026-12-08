"""Catastro minero (Direccion General de Mineria) y parcelario del Registro Inmobiliario de la Republica Dominicana (sin dependencias de QGIS).

Catastro minero (mapageneral.mineria.gob.do): un ArcGIS Server abierto (cuatro MapServer en /arcgis/rest/services/PortalMapa) con las
concesiones y solicitudes de exploracion y explotacion, las reservas, las denuncias, las areas protegidas y la division politica.
Se consulta con la API REST estandar (query) y se pide siempre outFields=* (con campos explicitos este servidor falla en GeoJSON).

Parcelario del Registro Inmobiliario (servicios.ri.gob.do/ConsultaParcelario): el visor dibuja las parcelas con un WMS publico
(atlas.ri.gob.do), pero la consulta, el KML y el Excel pasan por el servidor del RI, que exige una verificacion reCAPTCHA y limita el uso.
Aqui solo se cargan las capas WMS: el captcha no se automatiza ni se evita.
"""
import datetime
import json
import re
import time
import unicodedata
from collections import Counter
from urllib.parse import urlencode

MIN_BASE = "https://mapageneral.mineria.gob.do/arcgis/rest/services/PortalMapa"
MIN_PORTAL = "https://mapageneral.mineria.gob.do/Site/"
RI_VIEWER = "https://servicios.ri.gob.do/ConsultaParcelario"
RI_WMS = "https://atlas.ri.gob.do/geoserver/wms"
PAGE = 1000                      # maxRecordCount del servidor
MAX_FEATURES = 5000
MAX_BYTES = 80_000_000
CACHE_SECONDS = 1800
MAX_POST_BYTES = 8_000_000

_CACHE = {}


class CatastroError(Exception):
    pass


def norm(text):
    text = unicodedata.normalize("NFKD", str(text if text is not None else ""))
    text = "".join(c for c in text if not unicodedata.combining(c)).lower()
    return re.sub(r"[^a-z0-9]+", " ", text).strip()


def cache_get(key, now=None):
    item = _CACHE.get(key)
    if item and (now or time.time()) - item[0] < CACHE_SECONDS:
        return item[1]
    return None


def cache_put(key, value, now=None):
    _CACHE[key] = (now or time.time(), value)
    return value


# ============================================================ catalogo de capas del catastro minero
# (clave, servicio, id, nombre, grupos, tipo, color)   tipo: lic = licencia/solicitud/reserva/denuncia, ap = area protegida, cond = amortiguamiento, div = division politica
_RAW = [
    ("exploracion_metalica", "Portal_CM", 1, "Concesiones de exploracion metalica", ["concesiones", "exploracion"], "lic", "#1f78b4"),
    ("exploracion_no_metalica", "Portal_CM", 2, "Concesiones de exploracion no metalica", ["concesiones", "exploracion"], "lic", "#6baed6"),
    ("solicitudes_exploracion_metalica", "Portal_CM", 3, "Solicitudes de exploracion metalica", ["solicitudes", "exploracion"], "lic", "#ff7f00"),
    ("solicitudes_exploracion_no_metalica", "Portal_CM", 4, "Solicitudes de exploracion no metalica", ["solicitudes", "exploracion"], "lic", "#fdbf6f"),
    ("exploracion_inactiva", "Portal_CM", 5, "Exploracion inactiva", ["inactivas", "exploracion"], "lic", "#999999"),
    ("explotacion_metalica", "Portal_CM", 7, "Concesiones de explotacion metalica", ["concesiones", "explotacion"], "lic", "#e31a1c"),
    ("explotacion_no_metalica", "Portal_CM", 8, "Concesiones de explotacion no metalica", ["concesiones", "explotacion"], "lic", "#fb9a99"),
    ("solicitudes_explotacion_metalica", "Portal_CM", 9, "Solicitudes de explotacion metalica", ["solicitudes", "explotacion"], "lic", "#ff7f00"),
    ("solicitudes_explotacion_no_metalica", "Portal_CM", 10, "Solicitudes de explotacion no metalica", ["solicitudes", "explotacion"], "lic", "#fdbf6f"),
    ("explotacion_inactiva", "Portal_CM", 11, "Explotacion inactiva", ["inactivas", "explotacion"], "lic", "#999999"),
    ("reserva_fiscal", "Portal_RE", 0, "Reserva fiscal minera", ["reservas"], "lic", "#6a3d9a"),
    ("reserva_artesanal", "Portal_RE", 1, "Reserva de mineria artesanal", ["reservas"], "lic", "#cab2d6"),
    ("denuncia_activa", "Portal_DM", 0, "Denuncias activas", ["denuncias"], "lic", "#b15928"),
    ("denuncia_en_tramite", "Portal_DM", 1, "Denuncias en tramite", ["denuncias"], "lic", "#dfc27d"),
    ("denuncia_inactiva", "Portal_DM", 2, "Denuncias inactivas", ["denuncias"], "lic", "#999999"),
    ("areas_protegidas", "Portal_AP", 0, "Areas protegidas", ["proteccion"], "ap", "#33a02c"),
    ("amortiguamiento", "Portal_AP", 1, "Zonas de amortiguamiento de areas protegidas", ["proteccion"], "cond", "#b2df8a"),
    ("region", "Portal_AP", 3, "Regiones (division politica)", ["division_politica"], "div", "#555555"),
    ("provincia", "Portal_AP", 4, "Provincias (division politica)", ["division_politica"], "div", "#555555"),
    ("municipio", "Portal_AP", 5, "Municipios (division politica)", ["division_politica"], "div", "#555555"),
    ("distrito", "Portal_AP", 6, "Distritos municipales (division politica)", ["division_politica"], "div", "#555555"),
]
LAYERS = [{"key": k, "svc": s, "id": i, "nombre": n, "grupos": g, "tipo": t, "color": c, "oid": "OBJECTID" if t == "div" else "ESRI_OID"} for k, s, i, n, g, t, c in _RAW]
GROUPS = {
    "concesiones": "concesiones mineras otorgadas (exploracion y explotacion, metalicas y no metalicas)",
    "solicitudes": "solicitudes de concesion en tramite",
    "inactivas": "concesiones inactivas (exploracion y explotacion)",
    "exploracion": "todo lo de exploracion (concesiones, solicitudes e inactivas)",
    "explotacion": "todo lo de explotacion (concesiones, solicitudes e inactivas)",
    "denuncias": "denuncias mineras (activas, en tramite, inactivas)",
    "reservas": "reserva fiscal minera y reserva de mineria artesanal",
    "proteccion": "areas protegidas y sus zonas de amortiguamiento",
    "division_politica": "regiones, provincias, municipios y distritos municipales",
    "mineria": "todas las capas mineras (concesiones, solicitudes, inactivas, reservas y denuncias)",
    "todas": "las 21 capas",
}


def catalog_view():
    return {
        "fuente": "Direccion General de Mineria - Catastro Minero (mapageneral.mineria.gob.do), servidor ArcGIS abierto, sin clave",
        "capas": [{"clave": l["key"], "nombre": l["nombre"], "grupos": l["grupos"]} for l in LAYERS],
        "grupos": GROUPS,
        "filtros": {"holder": "titular (texto del campo Parties)", "commodity": "mineral (campo Commodities)", "concession": "nombre, codigo o numero de solicitud de la concesion", "status": "estado",
                    "place": "provincia, municipio o distrito: se cargan solo las entidades que lo intersectan", "bbox": "[oeste, sur, este, norte]", "granted_from/granted_to": "ano de otorgamiento",
                    "min_area_ha": "area minima en hectareas", "where": "filtro SQL de ArcGIS (avanzado)"},
        "siguiente_paso": "action='info' con una capa para ver sus campos y valores frecuentes; action='load' con layer (clave, grupo o texto) y filtros para cargarla en QGIS.",
    }


def resolve_layers(spec):
    """spec: texto o lista (clave, grupo, 'CM/8' o texto del nombre). Devuelve capas sin repetir y en orden."""
    items = spec if isinstance(spec, (list, tuple)) else str(spec if spec is not None else "").split(",")
    found = []
    for raw in items:
        tok = norm(raw)
        if not tok:
            continue
        tok_key = tok.replace(" ", "_")
        picked = [l for l in LAYERS if l["key"] == tok_key]
        if not picked and tok_key in GROUPS:
            picked = [l for l in LAYERS if tok_key == "todas" or (tok_key == "mineria" and l["tipo"] == "lic") or tok_key in l["grupos"]]
        if not picked:
            m = re.fullmatch(r"(?:portal )?(cm|re|dm|ap) (\d+)", tok)
            if m:
                picked = [l for l in LAYERS if l["svc"] == "Portal_" + m.group(1).upper() and l["id"] == int(m.group(2))]
        if not picked:
            picked = [l for l in LAYERS if tok in norm(l["nombre"]) or tok_key in l["key"]]
            if len(picked) > 1:
                raise CatastroError(f"'{raw}' coincide con varias capas: {', '.join(l['key'] for l in picked)}. Usa una clave exacta o un grupo ({', '.join(GROUPS)}).")
        if not picked:
            raise CatastroError(f"No conozco la capa '{raw}'. Claves: {', '.join(l['key'] for l in LAYERS)}. Grupos: {', '.join(GROUPS)}.")
        for l in picked:
            if l not in found:
                found.append(l)
    if not found:
        raise CatastroError("Indica 'layer' (clave, grupo o texto). Usa action='layers' para verlas.")
    return found


# ============================================================ URLs y peticiones
def u_layer(layer, extra=""):
    return f"{MIN_BASE}/{layer['svc']}/MapServer/{layer['id']}{extra}"


def u_meta(layer):
    return u_layer(layer) + "?f=json"


def check_where(text):
    text = str(text).strip()
    if len(text) > 500 or any(tok in text for tok in (";", "--", "/*", "*/")):
        raise CatastroError("'where' no valido: maximo 500 caracteres y sin ';' ni comentarios SQL.")
    return text


def _bbox_param(bbox):
    try:
        w, s, e, n = (float(x) for x in bbox)
    except (TypeError, ValueError):
        raise CatastroError("bbox debe ser [oeste, sur, este, norte] en grados.")
    if not (-180 <= w < e <= 180 and -90 <= s < n <= 90):
        raise CatastroError("bbox fuera de rango: usa grados [oeste, sur, este, norte] con oeste < este y sur < norte.")
    return f"{w},{s},{e},{n}"


def query_params(layer, where="1=1", bbox=None, offset=0, count=PAGE, geometry=None, fmt="geojson", geometry_out=True, out_fields="*"):
    p = {"where": where or "1=1", "outFields": out_fields, "returnGeometry": "true" if geometry_out else "false", "outSR": "4326", "f": fmt}
    if layer.get("oid"):
        p["orderByFields"] = layer["oid"]
    p["resultOffset"] = str(int(offset))
    p["resultRecordCount"] = str(int(count))
    if bbox is not None:
        p.update({"geometry": _bbox_param(bbox), "geometryType": "esriGeometryEnvelope", "inSR": "4326", "spatialRel": "esriSpatialRelIntersects"})
    if geometry is not None:
        p.update({"geometry": json.dumps(geometry, separators=(",", ":")), "geometryType": "esriGeometryPolygon", "inSR": "4326", "spatialRel": "esriSpatialRelIntersects"})
    return p


def u_query(layer, **kw):
    return u_layer(layer, "/query?") + urlencode(query_params(layer, **kw))


def post_body(layer, **kw):
    body = urlencode(query_params(layer, **kw)).encode("ascii")
    if len(body) > MAX_POST_BYTES:
        raise CatastroError("El contorno del lugar es demasiado grande para enviarlo al servidor: usa bbox en su lugar.")
    return body


def parse_arcgis(text, what="respuesta"):
    try:
        data = json.loads(text)
    except ValueError:
        raise CatastroError(f"El servidor de Mineria no devolvio JSON valido ({what}): {str(text)[:160]!r}")
    if isinstance(data, dict) and isinstance(data.get("error"), dict):
        err = data["error"]
        detail = "; ".join(str(d) for d in (err.get("details") or []))
        raise CatastroError(f"El servidor de Mineria rechazo la peticion ({what}): {err.get('message') or err.get('code')}{(' - ' + detail) if detail else ''}. "
                            "Si usaste 'where', revisa los nombres de campo (ver action='info').")
    if not isinstance(data, dict):
        raise CatastroError(f"Respuesta inesperada del servidor de Mineria ({what}).")
    return data


# ============================================================ lugares (provincia / municipio / distrito)
PLACE_LEVELS = {
    "provincia": ("provincia", "PROVINCIA", []),
    "municipio": ("municipio", "MUNICIPIO", ["PROVINCIA"]),
    "distrito": ("distrito", "DISTRITOM", ["PROVINCIA", "MUNICIPIO"]),
}


def place_layer(level):
    return next(l for l in LAYERS if l["key"] == PLACE_LEVELS[level][0])


def u_place_names(level):
    layer = place_layer(level)
    _, name_f, ctx = PLACE_LEVELS[level]
    p = {"where": "1=1", "outFields": ",".join([name_f] + ctx), "returnGeometry": "false", "f": "json", "orderByFields": "OBJECTID", "resultOffset": "0", "resultRecordCount": str(PAGE)}
    return u_layer(layer, "/query?") + urlencode(p)


def parse_place_names(payload, level):
    _, name_f, ctx = PLACE_LEVELS[level]
    out = []
    for ft in payload.get("features") or []:
        a = ft.get("attributes") or {}
        if a.get(name_f):
            out.append({"nombre": a[name_f], **{c.lower(): a.get(c) for c in ctx}})
    return out


def match_place(items, text, province=None, level="provincia"):
    """Coincidencias exactas (sin tildes ni mayusculas); si no hay, las que contienen el texto."""
    key = norm(text)
    pool = items
    if province:
        pool = [i for i in items if norm(i.get("provincia")) == norm(province)] or [i for i in items if norm(province) in norm(i.get("provincia"))]
    exact = [i for i in pool if norm(i["nombre"]) == key]
    return exact or [i for i in pool if key and key in norm(i["nombre"])]


def describe_place(item, level):
    extra = [item.get("provincia")] if level != "provincia" and item.get("provincia") else []
    if level == "distrito" and item.get("municipio"):
        extra.append(item["municipio"])
    return item["nombre"] + (f" ({', '.join(extra)})" if extra else "")


def sql_quote(text):
    return "'" + str(text).replace("'", "''") + "'"


def u_place_geom(level, item):
    layer = place_layer(level)
    _, name_f, ctx = PLACE_LEVELS[level]
    conds = [f"{name_f}={sql_quote(item['nombre'])}"] + [f"{c}={sql_quote(item[c.lower()])}" for c in ctx if item.get(c.lower())]
    p = {"where": " AND ".join(conds), "outFields": name_f, "returnGeometry": "true", "outSR": "4326", "f": "json"}
    return u_layer(layer, "/query?") + urlencode(p)


def parse_place_geom(payload):
    rings = []
    for ft in payload.get("features") or []:
        rings.extend((ft.get("geometry") or {}).get("rings") or [])
    if not rings:
        raise CatastroError("El servidor no devolvio el contorno del lugar.")
    return {"rings": rings, "spatialReference": {"wkid": 4326}}


# ============================================================ entidades: limpieza, filtros y resumen
DATE_FIELDS = ("DteApplied", "DteGranted", "DteExpires", "DtePegged", "DteRenewal", "DteStart")
KEEP = {
    "lic": ["Code", "Name", "Type", "TypeGroup", "StatusGrp", "Status", "Parties", "Commodities", "DteApplied", "DteGranted", "DteExpires", "AreaValue", "AreaUnit", "Region", "MapRef",
            "RespOffice", "Renewal", "ApplNo", "OldCode", "TypeCode", "Interest", "Comments", "comentarioLegal", "Archived"],
    "ap": ["Code", "Name", "Type", "SubType", "Category", "SubCateg", "StatusGrp", "Status", "DteStart", "AreaValue", "AreaUnit", "Jurisdic", "BaseLegal", "Summary", "MapRef"],
    "cond": ["Code", "Name", "CondType", "CondDesc", "CondValue", "CondUnit", "Category", "SubCateg"],
}


def epoch_date(ms):
    if not isinstance(ms, (int, float)):
        return ms
    try:
        return (datetime.datetime(1970, 1, 1) + datetime.timedelta(milliseconds=ms)).strftime("%Y-%m-%d")
    except (OverflowError, ValueError, OSError):
        return None


def clean_props(props, layer, all_fields=False):
    out = {}
    if all_fields:
        keys = [k for k in props if k != "geomShape" and not k.startswith("Shape")]
    elif layer["tipo"] == "div":
        keys = [k for k in props if not k.startswith("Shape")]
    else:
        keys = [k for k in KEEP[layer["tipo"]] if k in props]
    for k in keys:
        v = props.get(k)
        if k in DATE_FIELDS:
            v = epoch_date(v)
        elif isinstance(v, str):
            v = re.sub(r"\s+", " ", v).strip()[:600]
        out[k] = v
    out["capa_mineria"] = layer["key"]
    return out


def area_ha(props):
    v, unit = props.get("AreaValue"), norm(props.get("AreaUnit"))
    if not isinstance(v, (int, float)):
        return None
    if unit.startswith("hect") or not unit:
        return float(v)
    if unit.startswith("km") or unit.startswith("kilom"):
        return float(v) * 100
    if unit.startswith("m"):
        return float(v) / 10000
    return float(v)


def _has(value, text):
    return all(t in norm(value) for t in norm(text).split())


def apply_filters(feats, layer, flt):
    """Filtros por texto sin tildes ni mayusculas. Devuelve (entidades, filtros_no_aplicables)."""
    skipped, out = [], list(feats)
    sample = (feats[0].get("properties") or {}) if feats else {}
    text_filters = [("holder", ["Parties"]), ("commodity", ["Commodities", "CommoditiesCd"]), ("concession", ["Name", "Code", "OldCode", "ApplNo"]), ("status", ["Status", "StatusGrp"])]
    for key, fields in text_filters:
        if not flt.get(key):
            continue
        present = [f for f in fields if f in sample]
        if feats and not present:
            skipped.append(key)
            continue
        out = [f for f in out if any(_has((f.get("properties") or {}).get(fl), flt[key]) for fl in present)]
    if flt.get("granted_from") or flt.get("granted_to"):
        if feats and "DteGranted" not in sample:
            skipped.append("granted")
        else:
            lo, hi = flt.get("granted_from"), flt.get("granted_to")
            keep = []
            for f in out:
                d = (f.get("properties") or {}).get("DteGranted")
                y = int(d[:4]) if isinstance(d, str) and re.match(r"\d{4}", d) else None
                if y is not None and (lo is None or y >= lo) and (hi is None or y <= hi):
                    keep.append(f)
            out = keep
    if flt.get("min_area_ha") is not None:
        if feats and "AreaValue" not in sample:
            skipped.append("min_area_ha")
        else:
            out = [f for f in out if (area_ha(f.get("properties") or {}) or 0) >= flt["min_area_ha"]]
    return out, skipped


def prepare(feats, layer, flt, all_fields=False):
    """Limpia propiedades y aplica filtros. Devuelve (entidades, filtros_no_aplicables)."""
    cleaned = []
    for f in feats:
        cleaned.append({"type": "Feature", "geometry": f.get("geometry"), "properties": clean_props(f.get("properties") or {}, layer, all_fields)})
    return apply_filters(cleaned, layer, flt)


def summarize(feats, top=8):
    props = [f.get("properties") or {} for f in feats]
    out = {"entidades": len(props)}
    areas = [a for a in (area_ha(p) for p in props) if a is not None]
    if areas:
        out["area_total_ha"] = round(sum(areas), 1)
    for field, label, split in (("Parties", "titulares_principales", None), ("Commodities", "minerales_principales", ","), ("Status", "estados", None), ("Type", "tipos", None)):
        vals = Counter()
        for p in props:
            v = p.get(field)
            if not v:
                continue
            for part in ([x.strip() for x in str(v).split(split)] if split else [str(v).strip()]):
                if part:
                    vals[part] += 1
        if vals:
            out[label] = dict(vals.most_common(top))
    years = [d[:4] for d in (p.get("DteGranted") for p in props) if isinstance(d, str) and re.match(r"\d{4}", d)]
    if years:
        out["otorgamiento_anos"] = [min(years), max(years)]
    far = sum(1 for p in props if isinstance(p.get("DteExpires"), str) and p["DteExpires"][:4].isdigit() and int(p["DteExpires"][:4]) >= 2080)
    if far:
        out["vencimientos_posteriores_a_2080"] = far
    return out


def describe_layer(layer, meta, attrs, top=12):
    """info de una capa: campos y valores frecuentes."""
    fields = [{"campo": f.get("name"), "tipo": str(f.get("type", "")).replace("esriFieldType", "")} for f in (meta.get("fields") or []) if not str(f.get("name", "")).startswith("Shape") and f.get("type") != "esriFieldTypeGeometry"]
    rows = [a.get("attributes") or {} for a in (attrs.get("features") or [])]
    out = {"clave": layer["key"], "nombre": layer["nombre"], "geometria": str(meta.get("geometryType", "")).replace("esriGeometry", "").lower() or "poligono", "campos": fields,
           "entidades": len(rows) if not attrs.get("exceededTransferLimit") else f">{len(rows)}"}
    freq = {}
    for name in ("Type", "TypeGroup", "Status", "StatusGrp", "Region", "RespOffice", "Category", "SubCateg", "SubType", "REGION", "PROVINCIA"):
        c = Counter(str(r[name]) for r in rows if r.get(name) not in (None, ""))
        if c and len(c) <= 60:
            freq[name] = dict(c.most_common(top))
    com = Counter()
    for r in rows:
        for part in str(r.get("Commodities") or "").split(","):
            if part.strip():
                com[part.strip()] += 1
    if com:
        freq["Commodities"] = dict(com.most_common(top))
    if freq:
        out["valores_frecuentes"] = freq
    if rows:
        out["ejemplo"] = {k: v for k, v in clean_props(rows[0], layer).items() if v not in (None, "")}
    return out


def merge_pages(pages):
    feats = []
    for p in pages:
        feats.extend(p.get("features") or [])
    return feats


# ============================================================ parcelario del Registro Inmobiliario
RI_LAYERS = [
    {"key": "aprobadas", "typename": "Aprobados:Aprobados", "nombre": "Parcelas aprobadas (RI)", "desc": "parcelas con deslinde aprobado", "grupos": ["parcelas"]},
    {"key": "historicas", "typename": "ParcelasHistoricas:ParcelasHistoricas", "nombre": "Parcelas historicas (RI)", "desc": "parcelas historicas del catastro", "grupos": ["parcelas"]},
    {"key": "anuladas", "typename": "Anulados:Anulados", "nombre": "Parcelas anuladas (RI)", "desc": "parcelas anuladas", "grupos": ["parcelas"]},
    {"key": "previo_2017", "typename": "ResultantesSicyp:AprobadosAnterior2017", "nombre": "Resultantes previo a 2017 (RI)", "desc": "parcelas resultantes anteriores a 2017 (SICYP)", "grupos": ["parcelas"]},
    {"key": "municipios", "typename": "Municipios:Municipios", "nombre": "Municipios (RI)", "desc": "limites municipales de referencia del RI", "grupos": ["limites"]},
    {"key": "provincias", "typename": "Provincias:Provincias", "nombre": "Provincias (RI)", "desc": "limites provinciales de referencia del RI", "grupos": ["limites"]},
]
RI_GROUPS = {"parcelas": "las cuatro capas de parcelas", "limites": "provincias y municipios", "todas": "las seis capas"}


def ri_overview():
    return {
        "fuente": "Registro Inmobiliario (Poder Judicial) - Consulta parcelario catastral (servicios.ri.gob.do/ConsultaParcelario)",
        "capas_wms": [{"clave": l["key"], "nombre": l["nombre"], "descripcion": l["desc"], "grupos": l["grupos"]} for l in RI_LAYERS],
        "grupos": RI_GROUPS,
        "que_se_puede": "action='wms': cargar esas capas como mapa (WMS publico del RI) para verlas y superponerlas. Son imagenes: sin tabla de atributos.",
        "que_no_se_puede": "El RI protege la consulta de parcelas (datos de una parcela, KML y Excel) con una verificacion reCAPTCHA y limites de uso; el plugin no la resuelve ni la evita.",
        "descarga_manual": ["1) open_in_browser con source_id='ri_parcelario_rd' (o la URL del visor)", "2) acepta el descargo, activa las capas, acerca el mapa a un zoom entre 15 y 18",
                            "3) boton Descargas > KML o Excel y resuelve la verificacion tu mismo", "4) pasame la ruta del archivo y lo cargo con add_layer (KML/GeoJSON/GPKG) o lo reviso si es Excel/CSV"],
        "aviso": "El RI indica que la informacion es solo referencial; para datos certificados hay que tramitarlos en el RI.",
    }


def resolve_ri(spec):
    items = spec if isinstance(spec, (list, tuple)) else str(spec if spec is not None else "").split(",")
    found = []
    for raw in items:
        tok = norm(raw).replace(" ", "_")
        if not tok:
            continue
        picked = [l for l in RI_LAYERS if l["key"] == tok or tok in (l["typename"].lower(), l["typename"].split(":")[-1].lower())]
        if not picked and tok in RI_GROUPS:
            picked = [l for l in RI_LAYERS if tok == "todas" or tok in l["grupos"]]
        if not picked:
            picked = [l for l in RI_LAYERS if tok in l["key"] or tok in norm(l["nombre"]).replace(" ", "_")]
        if not picked:
            raise CatastroError(f"No conozco la capa '{raw}'. Claves: {', '.join(l['key'] for l in RI_LAYERS)}. Grupos: {', '.join(RI_GROUPS)}.")
        for l in picked:
            if l not in found:
                found.append(l)
    if not found:
        raise CatastroError("Indica 'layers' (por ejemplo ['aprobadas'] o 'parcelas').")
    return found


def ri_wms_uri(typename):
    if not re.fullmatch(r"[A-Za-z0-9_]+:[A-Za-z0-9_\-]+", typename or ""):
        raise CatastroError("Nombre de capa no valido.")
    return f"contextualWMSLegend=0&crs=EPSG:3857&dpiMode=7&featureCount=10&format=image/png&layers={typename}&styles&tilePixelRatio=0&url={RI_WMS}"
