"""Datos abiertos de la Republica Dominicana (v0.6.6): funciones puras, sin QGIS ni red.

- Hojas topograficas 1:50.000 de la NGA (serie E733, GeoPDF), las mismas que publica la Biblioteca
  Perry-Castaneda de la Universidad de Texas. Su pagina esta tras un control anti-bots (Anubis) que
  no se sortea: las hojas se bajan de la tienda del USGS, que aloja los mismos archivos sin control.
- Cartografia geologica 1:50.000 del Servicio Geologico Nacional (SGN): PDF georreferenciados.
- ArcGIS Hub (SIUBEN y otros *.hub.arcgis.com): busqueda en el catalogo y descarga de servicios de entidades.
- Geoservicios WMS/WMTS/WFS de la IDERD y del SINI (GeoServer): descarga WFS en GeoJSON.
"""
import json
import re
import time
import unicodedata
from urllib.parse import quote, urlencode, urljoin, urlparse


class DominicanaError(Exception):
    pass


MAX_SHEETS = 6


CITA_NGA = "Hojas topograficas 1:50.000, serie E733, U.S. National Geospatial-Intelligence Agency (NGA/NIMA) con el Instituto Cartografico Militar de la Republica Dominicana; copia en la Biblioteca Perry-Castaneda (Univ. de Texas) y en la tienda del USGS."
CITA_SGN = "Servicio Geologico Nacional (SGN) de la Republica Dominicana, Mapa Geologico 1:50.000 (sgn.gob.do)."
CITA_HUB = "Fuente: el propietario de cada conjunto de datos en ArcGIS Hub (ver 'propietario' y licencia en la ficha); cita tambien la fecha de consulta."
CITA_IDE = "Infraestructura de Datos Espaciales de la Republica Dominicana (IDERD) / SINI: cita la institucion productora de cada capa y la fecha de consulta."

# ============================================================ utilidades
def norm(text):
    t = unicodedata.normalize("NFKD", str(text or "")).encode("ascii", "ignore").decode("ascii")
    return re.sub(r"[^a-z0-9]+", " ", t.lower()).strip()


def parse_bbox(value):
    """[oeste, sur, este, norte] en grados (lista, texto o dict) -> tupla de floats validada para la Republica Dominicana ampliada."""
    try:
        if isinstance(value, dict):
            vals = [value[k] for k in ("west", "south", "east", "north")]
        elif isinstance(value, str):
            vals = [p for p in re.split(r"[,\s;]+", value.strip()) if p]
        else:
            vals = list(value)
        w, s, e, n = (float(v) for v in vals)
    except (TypeError, ValueError, KeyError):
        raise DominicanaError("bbox debe ser [oeste, sur, este, norte] en grados decimales.")
    if not all(-180 <= v <= 180 for v in (w, e)) or not all(-90 <= v <= 90 for v in (s, n)) or w != w or s != s or e != e or n != n:
        raise DominicanaError("bbox fuera de rango: usa grados decimales [oeste, sur, este, norte].")
    if w >= e or s >= n:
        raise DominicanaError("bbox invalido: oeste < este y sur < norte.")
    return (w, s, e, n)


def _intersects(a, b):
    return a[0] < b[2] and b[0] < a[2] and a[1] < b[3] and b[1] < a[3]


# ============================================================ hojas 1:50.000 (rejilla E733: bloque de 30' x 20', 4 cuadrantes de 15' x 10')
TOPO_UT_PAGE = "https://maps.lib.utexas.edu/maps/topo/dominican_republic/"
TOPO_USGS_BASE = "https://store.usgs.gov/assets/MOD/StoreFiles/NGA/"
QUAD_NUM = {"I": 1, "II": 2, "III": 3, "IV": 4}
QUAD_OFF = {"I": (0.25, 1 / 6.0), "II": (0.25, 0.0), "III": (0.0, 0.0), "IV": (0.0, 1 / 6.0)}   # I=NE, II=SE, III=SW, IV=NO
_TOPO_RAW = """Anton Sanchez|6272|I
Arroyo Cano|6172|III
Arroyo Dulce|5969|IV
Azua|6071|II
Bani|6170|IV
Banica|5873|II
Barahona|5970|I
Barrancon|5975|I
Barrera|6070|IV
Bavaro|6572|III
Bayaguana|6272|II
Boca Cachon|5871|IV
Boca Chica|6271|II
Boca del Soco|6371|II
Bonao|6172|IV
Buen Hombre|5975|IV
Cabo Rojo|5869|I
Cabrera|6274|IV
Cevicos|6273|III
Comendador|5872|I
Constanza|6072|I
Cotui|6173|II
Dajabon|5874|I
Derrumbadero|5972|III
Diferencia|5973|I
Duverge|5871|II
El Cercado|5872|II
El Mamey|5975|II
El Salado|6472|II
El Seibo|6372|II
El Valle|6372|IV
Enriquillo|5969|I
Esperanza|6074|IV
Fantino|6173|III
Gajo de Monte|6072|IV
Galvan|5971|IV
Gaspar Hernandez|6174|IV
Guayabito|6174|II
Guaymate|6471|IV
Guerra|6271|I
Hato Mayor del Rey|6372|III
Imbert|6075|III
Isla Beata|5968|IV
Janico|6073|IV
Jarabacoa|6073|II
Jicome|5973|IV
Juan de Herrera|5972|I
Juanillo|6571|III
La Cienaga|5970|II
La Descubierta|5871|I
La Granchorra|6470|I
La Jagua|6273|II
La Monteria|6171|III
La Romana|6471|III
La Salina|5970|IV
La Vacama|6472|I
La Vega|6073|I
Lamedero|5973|II
Las Galeras|6373|I
Las Lisas|6472|IV
Loma de Cabrera|5874|II
Los Alcarrizos|6171|I
Los Ladrillos (Arroyo Limon)|5973|III
Los Llanos|6371|IV
Luperon|6075|IV
Manabao|6073|III
Mano Juan|6470|II
Mao|5974|I
Martin Garcia|5974|IV
Miches|6372|I
Moncion|5974|II
Monte Cristi|5875|I
Monte Plata|6272|III
Nagua|6274|III
Neiba|5971|III
Nizao|6170|I
Oviedo|5969|III
Padre Las Casas|6072|III
Pedernales|5870|II
Pedro Corto|5972|IV
Pepillo Salcedo|5875|II
Pimentel|6173|I
Polo|5970|III
Puerto Escondido|5870|I
Puerto Plata|6075|II
Punta Cana|6571|IV
Punta Ceminche|5869|II
Ramon Santana|6371|I
Restauracion|5873|I
Rincon Chavon|6472|III
Rio San Juan|6174|I
Sabana Buey|6070|I
Sabana de la Mar|6373|III
Sabana Grande de Boya|6272|IV
Sabana Larga|6171|IV
Sabana Queliz|6072|II
Sabana Yegua|6071|III
Sabaneta de Yasica|6175|III
Salcedo|6174|III
Salvaleon de Higuey|6471|I
San Cristobal|6171|II
San Francisco Arriba|6074|I
San Jose de las Matas|6074|III
San Francisco de Macoris|6173|IV
San Jose de Ocoa|6071|I
San Juan|5972|II
San Pedro de Macoris|6371|III
San Rafael del Yuma|6471|II
Sanchez|6273|I
Santa Barbara de Samana|6373|IV
Santiago|6074|II
Santiago Rodriguez|5974|III
Santo Domingo|6271|III
Vicente Noble|5971|II
Villa Altagracia|6172|II
Villa Mella|6271|IV
Villa Riva|6273|IV
Villa Vasquez|5975|III
Villarpando|5971|I
Yayas de Viajama|6071|IV
Zambrana|6172|I"""
# errores de rotulado de las paginas de origen que la gente copia tal cual
TOPO_ALIASES = {"cebrera": "cabrera", "arroya dulce": "arroyo dulce", "arroyo cana": "arroyo cano", "vincente noble": "vicente noble",
                "hato mayor del ray": "hato mayor del rey", "monti cristi": "monte cristi", "sabana grande de boy": "sabana grande de boya"}


def sheet_bbox(code, quad):
    """Caja (oeste, sur, este, norte) aproximada de la hoja a partir de su numero: se calcula con la rejilla de la serie
    (comprobada contra el georreferenciado real de varias hojas); el recuadro exacto esta en el propio GeoPDF."""
    try:
        aa, bb = int(str(code)[:2]), int(str(code)[2:4])
        dx, dy = QUAD_OFF[quad]
    except (ValueError, KeyError):
        raise DominicanaError(f"Hoja invalida: {code} {quad}")
    lon0 = aa * 0.5 - 101.0 + dx
    lat0 = 18 + 1 / 3.0 + (bb - 71) / 3.0 + dy
    return (round(lon0, 5), round(lat0, 5), round(lon0 + 0.25, 5), round(lat0 + 1 / 6.0, 5))


def topo_sheets():
    out = []
    for line in _TOPO_RAW.splitlines():
        name, code, quad = line.split("|")
        out.append({"nombre": name, "hoja": f"{code} {quad}", "codigo": f"{code}-{quad}", "bbox": list(sheet_bbox(code, quad)),
                    "archivo": f"E733X{code}{QUAD_NUM[quad]}_geo.pdf", "url": f"{TOPO_USGS_BASE}E733X{code}{QUAD_NUM[quad]}_geo.pdf"})
    return out


# ============================================================ SGN (geologia 1:50.000)
SGN_INDEX = "https://www.sgn.gob.do/images/mapas/cartog_geologica_sgn/cgeo_rd/"
SGN_INDEX_PDF = "https://www.sgn.gob.do/images/docs/indices/indice_mapa_geo.pdf"
SGN_HOSTS = ("sgn.gob.do", "www.sgn.gob.do")
_SGN_LINK = re.compile(r'<a[^>]+href="([^"]+/mg50/MG_[^"]+\.pdf)"[^>]*>\s*(.*?)\s*<i>\s*No\.\s*(\d{4})\s*-\s*(IV|III|II|I)\s*(?:\(([\d.,]+)\s*Mb\))?', re.S | re.I)


def parse_sgn_index(html_text):
    """Lista de hojas geologicas 1:50.000 de la pagina del SGN. El tamano que rotula la pagina no es fiable: se informa solo como referencia."""
    import html as _html

    out, seen = [], set()
    for m in _SGN_LINK.finditer(html_text or ""):
        url, label, code, quad = m.group(1), _html.unescape(re.sub(r"<[^>]+>", " ", m.group(2))), m.group(3), m.group(4).upper()
        name = re.sub(r"[\s\-–]+$", "", re.sub(r"\s+", " ", label)).strip()
        if (code, quad) in seen or not name:
            continue
        seen.add((code, quad))
        host = urlparse(url).hostname or ""
        if host not in SGN_HOSTS:
            continue
        out.append({"nombre": name, "hoja": f"{code} {quad}", "codigo": f"{code}-{quad}", "bbox": list(sheet_bbox(code, quad)), "url": url,
                    "tamano_pagina_mb": float(m.group(5).replace(",", ".")) if m.group(5) else None})
    if not out:
        raise DominicanaError("No se encontraron hojas en la pagina del SGN (la estructura de la pagina pudo cambiar).")
    return out


# ============================================================ busqueda de hojas (comun a topo y SGN)
def find_sheets(sheets, query=None, bbox=None, codes=None):
    res = list(sheets)
    if codes:
        want = set()
        for c in (codes if isinstance(codes, (list, tuple)) else re.split(r"[,;]+", str(codes))):
            m = re.match(r"^\s*(\d{4})\s*[- ]?\s*(IV|III|II|I)\s*$", str(c), re.I)
            if m:
                want.add(f"{m.group(1)}-{m.group(2).upper()}")
            elif str(c).strip():
                want.add(str(c).strip())
        sel = [s for s in res if s["codigo"] in want or norm(s["nombre"]) in {norm(w) for w in want}]
        unknown = [w for w in want if not any(s["codigo"] == w or norm(s["nombre"]) == norm(w) for s in sel)]
        if unknown:
            raise DominicanaError("Hojas no encontradas: " + ", ".join(sorted(unknown)) + ". Usa action='list' con 'query' para ver los codigos y nombres.")
        res = sel
    if query:
        q = norm(query)
        q = TOPO_ALIASES.get(q, q)
        res = [s for s in res if q in norm(s["nombre"]) or q.replace(" ", "") in s["codigo"].lower().replace("-", "") or q == norm(s["hoja"])]
    if bbox is not None:
        bb = parse_bbox(bbox)
        res = [s for s in res if _intersects(bb, s["bbox"])]
    return res


# ============================================================ ArcGIS Hub
HUB_SITES = {"siuben": "siuben-open-data-siuben.hub.arcgis.com"}
_HUB_HOST = re.compile(r"^[a-z0-9][a-z0-9-]*\.hub\.arcgis\.com$")
ARCGIS_HOST_SUFFIXES = (".arcgis.com", ".arcgisonline.com")
HUB_PAGE = 100
HUB_MAX_PAGES = 12
HUB_LEVELS = {"provincia": "PROVINCIA", "municipio": "MUNICIPIO", "barrio": "BARRIO"}
_CACHE = {}
CACHE_SECONDS = 3600


def cache_get(key):
    hit = _CACHE.get(key)
    if hit and time.time() - hit[0] < CACHE_SECONDS:
        return hit[1]
    return None


def cache_put(key, value):
    if len(_CACHE) > 40:
        _CACHE.clear()
    _CACHE[key] = (time.time(), value)


def hub_host(site):
    s = (site or "siuben").strip().lower()
    if s in HUB_SITES:
        return HUB_SITES[s]
    if "://" in s:
        s = urlparse(s).hostname or ""
    if _HUB_HOST.match(s):
        return s
    raise DominicanaError("'site' debe ser 'siuben' o un sitio de ArcGIS Hub (nombre.hub.arcgis.com).")


def hub_search_url(host, start=None, limit=HUB_PAGE):
    q = {"limit": limit}
    if start:
        q["startindex"] = int(start)
    return f"https://{host}/api/search/v1/collections/all/items?" + urlencode(q)


def parse_hub_page(text):
    """-> (items, hay_siguiente, total)"""
    try:
        data = json.loads(text)
        feats = data["features"]
    except (ValueError, KeyError, TypeError):
        raise DominicanaError("Respuesta inesperada del catalogo de ArcGIS Hub (no es la API de busqueda).")
    items = []
    for f in feats:
        p = f.get("properties") or {}
        title = p.get("title") or p.get("name") or ""
        items.append({"id": f.get("id") or p.get("id"), "tipo": p.get("type") or "", "titulo": str(title), "url": p.get("url") or "",
                      "resumen": re.sub(r"<[^>]+>", " ", str(p.get("snippet") or "")).strip()[:240], "propietario": p.get("owner") or "",
                      "modificado": p.get("modified"), "etiquetas": p.get("tags") or [], "licencia": re.sub(r"<[^>]+>", " ", str(p.get("licenseInfo") or "")).strip()[:200]})
    nxt = any(l.get("rel") == "next" for l in (data.get("links") or []))
    return items, nxt, data.get("numberMatched")


def hub_level(title):
    t = norm(title).replace(" ", "")
    for key in ("barrio", "municipio", "provincia"):
        if key in t:
            return key
    return None


def filter_hub(items, query=None, kind=None, level=None):
    res = items
    if kind:
        k = norm(kind)
        alias = {"feature service": "feature service", "servicio": "feature service", "servicio de entidades": "feature service", "capa": "feature service",
                 "shapefile": "shapefile", "mapa": "web map", "web map": "web map", "app": "web mapping application"}
        k = alias.get(k, k)
        res = [i for i in res if norm(i["tipo"]) == k]
    if level:
        lv = norm(level)
        lv = {"provincia": "provincia", "provincias": "provincia", "municipio": "municipio", "municipios": "municipio", "barrio": "barrio", "barrios": "barrio", "paraje": "barrio"}.get(lv)
        if lv is None:
            raise DominicanaError("level debe ser provincia, municipio o barrio.")
        res = [i for i in res if hub_level(i["titulo"]) == lv]
    if query:
        words = norm(query).split()
        res = [i for i in res if all(w in norm(i["titulo"] + " " + i["resumen"] + " " + " ".join(map(str, i["etiquetas"]))) for w in words)]
    return res


def is_arcgis_url(url):
    host = (urlparse(url or "").hostname or "").lower()
    return host.endswith(ARCGIS_HOST_SUFFIXES) and url.lower().startswith("https://")


def layer_url(service_url, layer=0):
    u = (service_url or "").split("?")[0].rstrip("/")
    if re.search(r"/(FeatureServer|MapServer)/\d+$", u, re.I):
        return u
    if re.search(r"/(FeatureServer|MapServer)$", u, re.I):
        return f"{u}/{int(layer)}"
    raise DominicanaError("La URL no es un servicio ArcGIS (FeatureServer/MapServer).")


def check_where(where):
    w = str(where or "").strip()
    if not w:
        return None
    if len(w) > 500 or re.search(r";|--|/\*|\b(drop|delete|update|insert|alter|exec)\b", w, re.I):
        raise DominicanaError("Filtro 'where' no permitido (solo condiciones SQL de lectura, hasta 500 caracteres).")
    return w


def arcgis_query_url(lurl, where=None, bbox=None, offset=None, count=None, count_only=False, ids_only=False):
    q = {"where": where or "1=1", "outFields": "*", "f": "geojson" if not (count_only or ids_only) else "json", "outSR": 4326, "returnGeometry": "true"}
    if count_only:
        q = {"where": where or "1=1", "returnCountOnly": "true", "f": "json"}
    if bbox is not None:
        w, s, e, n = parse_bbox(bbox)
        q.update({"geometry": f"{w},{s},{e},{n}", "geometryType": "esriGeometryEnvelope", "inSR": 4326, "spatialRel": "esriSpatialRelIntersects"})
    if offset is not None:
        q["resultOffset"] = int(offset)
    if count is not None and not count_only:
        q["resultRecordCount"] = int(count)
    return lurl + "/query?" + urlencode(q)


def parse_count(text):
    try:
        data = json.loads(text)
        if "error" in data:
            raise DominicanaError("El servicio devolvio un error: " + str((data["error"] or {}).get("message", ""))[:200])
        return int(data["count"])
    except (ValueError, KeyError, TypeError):
        raise DominicanaError("Respuesta inesperada al contar entidades.")


def parse_feature_page(text):
    try:
        data = json.loads(text)
    except ValueError:
        raise DominicanaError("El servicio no devolvio GeoJSON valido.")
    if isinstance(data, dict) and "error" in data:
        raise DominicanaError("El servicio devolvio un error: " + str((data["error"] or {}).get("message", ""))[:200])
    feats = data.get("features") if isinstance(data, dict) else None
    if not isinstance(feats, list):
        raise DominicanaError("El servicio no devolvio entidades.")
    return feats, bool(data.get("exceededTransferLimit") or (data.get("properties") or {}).get("exceededTransferLimit"))


def parse_layer_info(text):
    try:
        d = json.loads(text)
        if "error" in d:
            raise DominicanaError("El servicio devolvio un error: " + str((d["error"] or {}).get("message", ""))[:200])
        return {"nombre": d.get("name"), "geometria": d.get("geometryType"), "max_por_peticion": d.get("maxRecordCount") or 1000,
                "campos": [{"nombre": f.get("name"), "tipo": str(f.get("type", "")).replace("esriFieldType", ""), "alias": f.get("alias")} for f in d.get("fields", [])][:80],
                "descripcion": re.sub(r"<[^>]+>", " ", str(d.get("description") or ""))[:400].strip()}
    except (ValueError, TypeError, AttributeError):
        raise DominicanaError("No se pudo leer la ficha de la capa ArcGIS.")


# ============================================================ IDERD / SINI (GeoServer)
GEO_SERVICES = [
    {"id": "iderd_wms", "institucion": "IDERD", "tipo": "WMS", "url": "https://geoportal.iderd.gob.do/geoserver/ows?service=wms&version=1.3.0&request=GetCapabilities"},
    {"id": "iderd_wmts", "institucion": "IDERD", "tipo": "WMTS", "url": "https://geoportal.iderd.gob.do/geoserver/gwc/service/wmts?REQUEST=GetCapabilities"},
    {"id": "iderd_wfs", "institucion": "IDERD", "tipo": "WFS", "url": "https://geoportal.iderd.gob.do/geoserver/ows?service=wfs&version=2.0.0&request=GetCapabilities"},
    {"id": "iderd_csw", "institucion": "IDERD", "tipo": "CSW (catalogo de metadatos)", "url": "https://metadatos.iderd.gob.do/geonetwork/srv/spa/csw?SERVICE=CSW&REQUEST=GetCapabilities"},
    {"id": "sini_wms", "institucion": "SINI", "tipo": "WMS", "url": "https://plataforma.sini.gob.do/geoserver/ows?service=wms&version=1.3.0&request=GetCapabilities"},
    {"id": "sini_wmts", "institucion": "SINI", "tipo": "WMTS", "url": "https://plataforma.sini.gob.do/geoserver/gwc/service/wmts?REQUEST=GetCapabilities"},
    {"id": "sini_wfs", "institucion": "SINI", "tipo": "WFS", "url": "https://plataforma.sini.gob.do/geoserver/ows?service=wfs&version=2.0.0&request=GetCapabilities"},
]
IDE_HOSTS = ("geoportal.iderd.gob.do", "plataforma.sini.gob.do", "metadatos.iderd.gob.do")
IDE_OWS = {"iderd": "https://geoportal.iderd.gob.do/geoserver/ows", "sini": "https://plataforma.sini.gob.do/geoserver/ows"}
WFS_MAX_FEATURES = 50000
WFS_DEFAULT_FEATURES = 5000


def service_by_id(sid):
    s = norm(sid).replace(" ", "_")
    for e in GEO_SERVICES:
        if e["id"] == s:
            return e
    raise DominicanaError("Servicio desconocido: " + str(sid) + ". Usa action='services' para ver los identificadores (iderd_wfs, sini_wfs, iderd_wms...).")


def ide_name(value):
    v = norm(value)
    if v in IDE_OWS:
        return v
    raise DominicanaError("'service' debe ser 'iderd' o 'sini'.")


def parse_wfs_capabilities(xml):
    types = re.findall(r"<(?:\w+:)?FeatureType[ >].*?</(?:\w+:)?FeatureType>", xml or "", re.S)
    if not types:
        raise DominicanaError("La respuesta no es un GetCapabilities WFS valido (sin capas).")
    out = []
    for f in types:
        n = re.search(r"<(?:\w+:)?Name>([^<]+)", f)
        t = re.search(r"<(?:\w+:)?Title>([^<]*)", f)
        c = re.search(r"DefaultCRS>([^<]+)", f)
        b = re.search(r"LowerCorner>([^<]+)</[^>]*LowerCorner>\s*<[^>]*UpperCorner>([^<]+)<", f)
        item = {"capa": n.group(1).strip() if n else "", "titulo": (t.group(1).strip() if t else ""), "crs": (c.group(1).strip().split(":")[-1] if c else None)}
        if b:
            try:
                lo, hi = [float(x) for x in b.group(1).split()], [float(x) for x in b.group(2).split()]
                item["bbox_wgs84"] = [lo[0], lo[1], hi[0], hi[1]]
            except ValueError:
                pass
        if item["capa"]:
            out.append(item)
    return out


def parse_wms_layers(xml):
    out = []
    for m in re.finditer(r"<Layer[^>]*queryable=\"1\"[^>]*>\s*<Name>([^<]+)</Name>\s*<Title>([^<]*)</Title>", xml or ""):
        out.append({"capa": m.group(1).strip(), "titulo": m.group(2).strip()})
    return out


def wfs_capabilities_url(ide):
    return IDE_OWS[ide_name(ide)] + "?" + urlencode({"service": "WFS", "version": "2.0.0", "request": "GetCapabilities"})


def wms_capabilities_url(ide):
    return IDE_OWS[ide_name(ide)] + "?" + urlencode({"service": "WMS", "version": "1.3.0", "request": "GetCapabilities"})


def check_typename(name):
    n = str(name or "").strip()
    if not re.match(r"^[A-Za-z0-9_.\-]+:[A-Za-z0-9_.\-]+$", n):
        raise DominicanaError("'layer' debe ser el nombre completo con espacio de nombres, ej. 'ign:municipios' (usa action='layers').")
    return n


def check_cql(cql):
    c = str(cql or "").strip()
    if not c:
        return None
    if len(c) > 500 or ";" in c:
        raise DominicanaError("Filtro 'cql' no permitido (hasta 500 caracteres, sin ';').")
    return c


def wfs_getfeature_url(ide, typename, bbox=None, cql=None, count=WFS_DEFAULT_FEATURES, start=None):
    q = {"service": "WFS", "version": "2.0.0", "request": "GetFeature", "typeNames": check_typename(typename), "outputFormat": "application/json",
         "srsName": "EPSG:4326", "count": max(1, min(int(count), WFS_MAX_FEATURES))}
    if start:
        q["startIndex"] = int(start)
    if bbox is not None:
        w, s, e, n = parse_bbox(bbox)
        q["bbox"] = f"{w},{s},{e},{n},EPSG:4326"
    c = check_cql(cql)
    if c:
        q["cql_filter"] = c
    return IDE_OWS[ide_name(ide)] + "?" + urlencode(q)


def parse_wfs_features(text):
    try:
        d = json.loads(text)
    except ValueError:
        head = (text or "")[:200].replace("\n", " ")
        raise DominicanaError("El WFS no devolvio GeoJSON" + (": " + head if "Exception" in head else "") + ".")
    feats = d.get("features") if isinstance(d, dict) else None
    if not isinstance(feats, list):
        raise DominicanaError("El WFS no devolvio entidades.")
    return feats, d.get("numberMatched")


# ============================================================ resumen de atributos
def summarize_features(feats, limit=12):
    """Resumen de atributos y tipos de geometria para el modelo (sin volcar la capa entera)."""
    geoms = {}
    keys = []
    for f in feats[:2000]:
        g = ((f or {}).get("geometry") or {}).get("type") or "sin geometria"
        geoms[g] = geoms.get(g, 0) + 1
        for k in (f.get("properties") or {}):
            if k not in keys:
                keys.append(k)
    sample = [dict(list((f.get("properties") or {}).items())[:8]) for f in feats[:3]]
    return {"entidades": len(feats), "geometrias": geoms, "campos": keys[:60], "muestra": sample}


# ============================================================ GeoPDF -> GeoTIFF
def pdf_to_geotiff(src, dest, gdal, dpi=None, progress=None, cancelled=None, default_epsg=32619):
    """Convierte un GeoPDF (hoja 1:50.000) en un GeoTIFF RGBA norte-arriba, comprimido. gdal se inyecta (osgeo.gdal)."""
    gdal.UseExceptions()
    opts = ["DPI=%d" % int(dpi)] if dpi else []
    try:
        ds = gdal.OpenEx(src, gdal.OF_RASTER, open_options=opts)
    except Exception as exc:
        raise DominicanaError("GDAL no pudo abrir el PDF (¿falta el controlador PDF en tu QGIS?): " + str(exc)[:200])
    if ds is None:
        raise DominicanaError("GDAL no pudo abrir el PDF.")
    proj = ds.GetProjection()
    kw = {"format": "GTiff", "resampleAlg": "near", "dstAlpha": True,
          "creationOptions": ["COMPRESS=DEFLATE", "PREDICTOR=2", "TILED=YES", "BIGTIFF=IF_SAFER"]}
    note = None
    if not proj:
        if not ds.GetGCPCount():
            raise DominicanaError("El PDF no esta georreferenciado: no se puede convertir.")
        kw["srcSRS"] = "EPSG:%d" % default_epsg
        note = "El PDF no declaraba CRS: se asumio EPSG:%d (UTM 19N)." % default_epsg
    kw["dstSRS"] = proj or "EPSG:%d" % default_epsg

    def cb(complete, message, data):
        if progress:
            try:
                progress(float(complete) * 100.0)
            except Exception:
                pass
        return 0 if (cancelled and cancelled()) else 1

    kw["callback"] = cb
    try:
        out = gdal.Warp(dest, ds, **kw)
    except Exception as exc:
        raise DominicanaError("La conversion fallo: " + str(exc)[:200])
    if out is None:
        raise DominicanaError("Cancelado" if cancelled and cancelled() else "La conversion no produjo resultado.")
    gt = out.GetGeoTransform()
    res = {"ancho": out.RasterXSize, "alto": out.RasterYSize, "resolucion_m": round(abs(gt[1]), 2), "nota": note}
    out = None
    ds = None
    return res
