"""Portal Geoestadistico de la ONE de la Republica Dominicana (sin dependencias de QGIS).

El portal (plataforma geoestadistica de la CEPAL) se apoya en dos servicios publicos y sin clave:
  - un "gestor de datos estadisticos" (API REST): indicadores, dimensiones (territorio, anos, sexo...) y registros;
  - un GeoNode con GeoServer: capas geograficas (limites 2010/2021, sismos, areas protegidas, vias, salud...) por WFS.
Un indicador se une a su capa de limites por el id del miembro territorial, como hace el portal.
"""
import csv
import html
import io
import json
import re
import time
import unicodedata
from urllib.parse import urlencode

API = "https://portalgeoestadistico-api.one.gob.do/api/v1"
GEO = "https://portalgeoestadistico-geo.one.gob.do"
MAP_ID = 2                       # geoportal de la ONE en el gestor de datos
MAX_COLS = 80                    # columnas maximas al pivotar un indicador sobre su capa
RECORDS_MAX_BYTES = 120_000_000
WFS_PAGE = 20000
WFS_MAX_FEATURES = 200000
WFS_MAX_BYTES = 150_000_000
CACHE_SECONDS = 6 * 3600
DIM_GEO, DIM_TIME, DIM_OTHER = 1, 2, 3
DIM_KIND = {DIM_GEO: "territorio", DIM_TIME: "tiempo", DIM_OTHER: "categoria"}

_CACHE = {}


class PortalError(Exception):
    pass


# ------------------------------------------------------------------ utilidades
def norm(text):
    text = unicodedata.normalize("NFKD", str(text if text is not None else ""))
    text = "".join(c for c in text if not unicodedata.combining(c)).lower()
    return re.sub(r"[^a-z0-9]+", " ", text).strip()


def natural_key(text):
    return [int(p) if p.isdigit() else p for p in re.split(r"(\d+)", norm(text)) if p != ""]


def cache_get(key, now=None):
    item = _CACHE.get(key)
    if item and (now or time.time()) - item[0] < CACHE_SECONDS:
        return item[1]
    return None


def cache_put(key, value, now=None):
    _CACHE[key] = (now or time.time(), value)
    return value


def unwrap(payload):
    """Quita el sobre {header, body, footer} del gestor de datos; lanza PortalError si no tuvo exito."""
    if isinstance(payload, dict) and "header" in payload and "body" in payload:
        head = payload.get("header") or {}
        if head.get("success") is False:
            raise PortalError(str(head.get("message") or "El gestor de datos devolvio un error"))
        return payload["body"]
    return payload


def parse_json(text, what="respuesta"):
    try:
        return json.loads(text)
    except ValueError:
        snippet = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", str(text or "")))[:160].strip()
        raise PortalError(f"El portal no devolvio JSON valido ({what})" + (f": {snippet}" if snippet else "."))


# ------------------------------------------------------------------ URLs
def u_indicators():
    return API + "/indicator?format=json"


def u_tree():
    return API + "/thematic-tree?format=json&lang=es"


def u_map():
    return f"{API}/map/{MAP_ID}?format=json"


def u_metadata(ind):
    return f"{API}/indicator/{int(ind)}/metadata?format=json&lang=es"


def u_dimensions(ind):
    return f"{API}/indicator/{int(ind)}/dimensions?format=json&lang=es&in=1"


def u_records(ind, member_ids=None):
    url = f"{API}/indicator/{int(ind)}/records?format=json&lang=es"
    if member_ids:
        url += "&members=" + ",".join(str(int(m)) for m in member_ids)
    return url


def u_datasets():
    return GEO + "/api/v2/datasets?page_size=100"


def u_wfs(typename, bbox=None, cql=None, count=None, start=0):
    if not re.fullmatch(r"[A-Za-z0-9_]+:[A-Za-z0-9_\-]+", typename or ""):
        raise PortalError("Nombre de capa no valido (se espera algo como geonode:provincias_rd).")
    params = [("service", "WFS"), ("version", "2.0.0"), ("request", "GetFeature"), ("typeNames", typename),
              ("outputFormat", "application/json"), ("srsName", "EPSG:4326")]
    if bbox:
        w, s, e, n = [float(v) for v in bbox]
        params.append(("bbox", f"{w},{s},{e},{n},EPSG:4326"))
    if cql:
        params.append(("cql_filter", str(cql)))
    if count:
        params.append(("count", int(count)))
    if start:
        params.append(("startIndex", int(start)))
    return GEO + "/geoserver/ows?" + urlencode(params)


# ------------------------------------------------------------------ indicadores y capas
def parse_indicators(payload):
    data = unwrap(payload)
    if not isinstance(data, list):
        raise PortalError("Lista de indicadores inesperada.")
    out = []
    for it in data:
        if not isinstance(it, dict) or "id" not in it:
            continue
        out.append({
            "id": it["id"],
            "titulo": (it.get("descripcion") or "").strip(),
            "definicion": (it.get("definicion") or "").strip(),
            "unidad": (it.get("unidad_de_medida") or "").strip(),
            "decimales": it.get("numero_decimales_consulta"),
            "publicado": it.get("publicado") is not False,
            "actualizado": str(it.get("fecha_ultima_actualizacion_revision") or "")[:10],
            "tipo_dato": (it.get("tipo_dato") or "").strip(),
            "dimensiones": it.get("dimensiones_asociadas") or [],
        })
    return out


def tree_paths(payload):
    """{indicator_id: 'Tema > Subtema'} a partir del arbol tematico."""
    body = unwrap(payload)
    paths = {}

    def walk(nodes, trail):
        for node in nodes or []:
            if not isinstance(node, dict):
                continue
            if "indicator_id" in node and not node.get("children"):
                paths.setdefault(int(node["indicator_id"]), " > ".join(trail))
            else:
                walk(node.get("children"), trail + [str(node.get("name") or "")] if node.get("name") else trail)

    walk(body if isinstance(body, list) else [], [])
    return paths



def u_wfs_caps():
    return GEO + "/geoserver/ows?service=WFS&version=2.0.0&request=GetCapabilities"


def parse_wfs_names(text):
    """Nombres de capa que el GeoServer sirve como vectores (WFS) al publico; vacio si no se reconoce la respuesta."""
    if "FeatureType" not in (text or ""):
        return set()
    return {m.strip() for m in re.findall(r"<(?:\w+:)?Name>\s*([^<\s]+)\s*</(?:\w+:)?Name>", text) if ":" in m}


def wms_uri(typename):
    if not re.fullmatch(r"[A-Za-z0-9_]+:[A-Za-z0-9_\-]+", typename or ""):
        raise PortalError("Nombre de capa no valido (usa 'espacio:nombre', p. ej. geonode:sismos).")
    return f"contextualWMSLegend=0&crs=EPSG:3857&dpiMode=7&featureCount=10&format=image/png&layers={typename}&styles&tilePixelRatio=0&url={GEO}/geoserver/ows"


def parse_datasets(payload):
    if not isinstance(payload, dict):
        raise PortalError("Lista de capas inesperada.")
    out = []
    for d in payload.get("datasets") or []:
        alt = d.get("alternate") or ""
        if not alt:
            continue
        cat = d.get("category")
        out.append({
            "pk": d.get("pk"),
            "capa": alt,
            "titulo": (d.get("title") or "").strip(),
            "resumen": re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", d.get("abstract") or ""))).strip()[:300],
            "categoria": (cat.get("identifier") if isinstance(cat, dict) else cat) or "",
            "palabras": [k.get("name") for k in (d.get("keywords") or []) if isinstance(k, dict)],
            "fecha": str(d.get("date") or "")[:10],
            "tipo": d.get("subtype") or d.get("resource_type") or "",
        })
    return out


def search_items(items, query, fields, limit=15):
    """Todas las palabras de la consulta deben aparecer; el titulo pesa mas."""
    tokens = norm(query).split()
    if not tokens:
        return items[:limit]
    scored = []
    for it in items:
        main = norm(it.get(fields[0], ""))
        rest = " ".join(norm(it.get(f, "")) if not isinstance(it.get(f), list) else norm(" ".join(map(str, it.get(f)))) for f in fields[1:])
        hay = main + " " + rest
        if not all(t in hay for t in tokens):
            continue
        score = sum(3 for t in tokens if t in main) + sum(1 for t in tokens if t in rest) + (2 if norm(query) in main else 0)
        scored.append((-score, str(it.get("id", it.get("capa", ""))), it))
    scored.sort(key=lambda x: (x[0], x[1]))
    return [x[2] for x in scored[:limit]]


def geo_dims(map_payload):
    """{id_dimension: {'capa': 'geonode:...', 'etiqueta': ..}} desde la configuracion del mapa del portal."""
    body = map_payload
    attrs = body.get("atributos") if isinstance(body, dict) else None
    if attrs is None:
        attrs = unwrap(body).get("atributos") if isinstance(unwrap(body), dict) else None
    if not isinstance(attrs, dict):
        raise PortalError("Configuracion del portal inesperada.")
    out = {}
    for key, cfg in (attrs.get("geospatial_dimensions") or {}).items():
        if not isinstance(cfg, dict) or not cfg.get("geometry"):
            continue
        geom = str(cfg["geometry"])
        fields = (cfg.get("fields") or {}).get("es") or []
        out[int(key)] = {"capa": geom if ":" in geom else "geonode:" + geom,
                         "etiqueta": (fields[0].get("label") if fields and isinstance(fields[0], dict) else "") or ""}
    return out


def parse_dimensions(payload):
    """Dimensiones del indicador con sus miembros (aplanados)."""
    body = unwrap(payload)
    dims = body.get("dimensions") if isinstance(body, dict) else None
    if not isinstance(dims, list):
        raise PortalError("Dimensiones del indicador inesperadas.")
    out = []

    def flat(members):
        for m in members or []:
            if isinstance(m, dict) and "id" in m:
                yield {"id": int(m["id"]), "codigo": str(m.get("code") or ""), "nombre": str(m.get("name") or ""), "orden": m.get("order") or 0}
                yield from flat(m.get("members"))

    for d in dims:
        if not isinstance(d, dict) or "id" not in d:
            continue
        out.append({"id": int(d["id"]), "nombre": str(d.get("name") or ""), "tipo": d.get("type") or DIM_OTHER,
                    "miembros": list(flat(d.get("members")))})
    return out


def parse_metadata(payload):
    body = unwrap(payload)
    meta = body.get("metadata") if isinstance(body, dict) else None
    return meta if isinstance(meta, dict) else {}


def parse_records(payload):
    """Filas normalizadas: {'valor', 'texto', 'fuente', 'rid' (id del registro), 'dims': {id_dim: (id_miembro, codigo, etiqueta)}}."""
    body = unwrap(payload)
    data = body.get("data") if isinstance(body, dict) else None
    if not isinstance(data, list):
        raise PortalError("Registros del indicador inesperados.")
    rows = []
    for rec in data:
        if not isinstance(rec, dict):
            continue
        dims = {}
        for key, val in rec.items():
            m = re.fullmatch(r"dim_(\d+)", key)
            if m and val is not None:
                n = m.group(1)
                dims[int(n)] = (int(val), str(rec.get("code_" + n) or ""), str(rec.get("path_" + n) or ""))
        value = rec.get("value")
        rows.append({"valor": float(value) if isinstance(value, (int, float)) and not isinstance(value, bool) else None,
                     "texto": rec.get("qualitative_value"), "fuente": rec.get("source_id"), "rid": rec.get("id"), "dims": dims})
    return rows


# ------------------------------------------------------------------ filtros
def _find_dim(dims, key):
    k = norm(key)
    for d in dims:
        if str(d["id"]) == str(key).strip() or norm(d["nombre"]) == k:
            return d
    hits = [d for d in dims if k and k in norm(d["nombre"])]
    return hits[0] if len(hits) == 1 else None


def resolve_filters(dims, filters):
    """filters: {'Anos': ['2022'], 'Sexo': 'Mujeres'} (nombre o id de dimension; miembros por id, codigo o nombre).
    Devuelve {id_dim: set(id_miembro)} o lanza PortalError con las opciones validas."""
    chosen = {}
    for key, wanted in (filters or {}).items():
        dim = _find_dim(dims, key)
        if dim is None:
            raise PortalError(f"Dimension '{key}' no encontrada. Dimensiones: " + ", ".join(f"{d['nombre']} (id {d['id']})" for d in dims))
        wanted = wanted if isinstance(wanted, (list, tuple)) else [wanted]
        ids = set()
        for w in wanted:
            ws = str(w).strip()
            exact = [m for m in dim["miembros"] if str(m["id"]) == ws or m["codigo"] == ws or norm(m["nombre"]) == norm(ws)]
            if not exact:
                exact = [m for m in dim["miembros"] if norm(ws) and norm(ws) in norm(m["nombre"])]
            if not exact:
                sample = ", ".join(m["nombre"] for m in dim["miembros"][:25])
                raise PortalError(f"'{ws}' no es un valor de '{dim['nombre']}'. Algunos validos: {sample}")
            ids.update(m["id"] for m in exact)
        chosen[dim["id"]] = ids
    return chosen


def apply_filters(rows, chosen):
    if not chosen:
        return rows
    return [r for r in rows if all((r["dims"].get(d) or (None,))[0] in ids for d, ids in chosen.items())]


def keep_latest(rows, time_dim):
    """Se queda con el ultimo periodo presente (por orden natural de la etiqueta)."""
    labels = {r["dims"][time_dim][2] for r in rows if time_dim in r["dims"]}
    if not labels:
        return rows, None
    last = max(labels, key=natural_key)
    return [r for r in rows if r["dims"].get(time_dim, (0, "", None))[2] == last], last


# ------------------------------------------------------------------ pivote y union
def slug(text, maxlen=48):
    s = unicodedata.normalize("NFKD", str(text))
    s = "".join(c for c in s if not unicodedata.combining(c))
    s = re.sub(r"[^A-Za-z0-9]+", "_", s).strip("_")
    return s[:maxlen] or "valor"


def pivot(rows, geo_dim, dims_meta, max_cols=MAX_COLS):
    """Una fila por territorio y una columna por combinacion de las demas dimensiones que varian.
    Devuelve (columnas[(campo, etiqueta)], tabla{id_miembro: {'codigo','nombre','vals'}}, info)."""
    other_ids = sorted({d for r in rows for d in r["dims"] if d != geo_dim})
    varying = [d for d in other_ids if len({r["dims"][d][0] for r in rows if d in r["dims"]}) > 1]
    tipo = {d["id"]: d["tipo"] for d in dims_meta}
    varying.sort(key=lambda d: (0 if tipo.get(d) == DIM_TIME else 1, d))
    constants = {d: next(r["dims"][d][2] for r in rows if d in r["dims"]) for d in other_ids if d not in varying}
    labels, table, dup, conf = {}, {}, 0, 0
    for r in rows:
        if geo_dim not in r["dims"]:
            continue
        gid, gcode, gname = r["dims"][geo_dim]
        label = " | ".join(r["dims"][d][2] for d in varying if d in r["dims"]) or "valor"
        labels.setdefault(label, None)
        ent = table.setdefault(gid, {"codigo": gcode, "nombre": gname, "vals": {}})
        val = r["valor"] if r["valor"] is not None else r["texto"]
        rid = r.get("rid") if isinstance(r.get("rid"), int) else -1
        rids = ent.setdefault("rids", {})
        if label in ent["vals"]:
            dup += 1
            if ent["vals"][label] != val:
                conf += 1
            if rid < rids.get(label, -1):          # el portal a veces carga dos versiones del mismo dato: gana el registro mas reciente (id mayor)
                continue
        ent["vals"][label] = val
        rids[label] = rid
    ordered = sorted(labels, key=natural_key)
    if len(ordered) > max_cols:
        raise PortalError(f"El indicador tiene {len(ordered)} combinaciones de columnas (maximo {max_cols}). Acota con 'filters' (por ejemplo un ano o un sexo) o usa latest=true.")
    cols, used = [], set()
    for lab in ordered:
        base = "v_" + slug(lab)
        name, i = base, 2
        while name.lower() in used:
            name = f"{base}_{i}"
            i += 1
        used.add(name.lower())
        cols.append((name, lab))
    return cols, table, {"dimensiones_columnas": [next((d["nombre"] for d in dims_meta if d["id"] == v), str(v)) for v in varying],
                         "constantes": {next((d["nombre"] for d in dims_meta if d["id"] == k), str(k)): v for k, v in constants.items()},
                         "duplicados_ignorados": dup, **({"duplicados_con_valor_distinto": conf} if conf else {})}


def join_features(features, cols, table, auto_drop=False):
    """Anade los valores a los poligonos por id (o por codigo si el id no coincide). Devuelve (features, estadisticas).
    auto_drop: si la capa mezcla varias vigencias (mas poligonos sin dato que con dato), descarta los que no tienen dato."""
    by_code = {e["codigo"]: gid for gid, e in table.items() if e["codigo"]}
    used, matched, flags = set(), 0, []
    for f in features:
        props = f.setdefault("properties", {})
        gid = None
        try:
            gid = int(props.get("id"))
        except (TypeError, ValueError):
            pass
        if gid not in table:
            code = next((str(props[k]) for k in ("cod_geogra", "codigo", "cod") if props.get(k) not in (None, "")), None)
            gid = by_code.get(code, gid)
        ent = table.get(gid)
        for field, lab in cols:
            props[field] = ent["vals"].get(lab) if ent else None
        flags.append(bool(ent))
        if ent:
            matched += 1
            used.add(gid)
    missing = [table[g]["nombre"] for g in table if g not in used]
    total = len(features)
    dropped = 0
    if auto_drop and matched and total - matched > matched:
        features = [f for f, ok in zip(features, flags) if ok]
        dropped = total - matched
    stats = {"poligonos": total, "unidos": matched, "sin_dato": total - matched, "datos_sin_poligono": len(missing), "ejemplos_sin_poligono": missing[:8]}
    if dropped:
        stats["poligonos_descartados_sin_dato"] = dropped
    return features, stats


def long_csv(rows, dims_meta, geo_dim):
    names = {d["id"]: d["nombre"] for d in dims_meta}
    dim_ids = sorted({d for r in rows for d in r["dims"]}, key=lambda d: (d != geo_dim, d))
    buf = io.StringIO()
    w = csv.writer(buf)
    head = []
    for d in dim_ids:
        head += [names.get(d, f"dim_{d}"), f"codigo_{names.get(d, d)}"]
    w.writerow(head + ["valor", "valor_texto", "fuente_id", "registro_id"])
    for r in rows:
        line = []
        for d in dim_ids:
            _, code, label = r["dims"].get(d, (None, "", ""))
            line += [label, code]
        w.writerow(line + ["" if r["valor"] is None else r["valor"], r["texto"] or "", r["fuente"] if r["fuente"] is not None else "", r.get("rid") if r.get("rid") is not None else ""])
    return buf.getvalue()


def choose_geo_dim(dims_meta, mapped, wanted=None):
    """Elige la dimension territorial que tiene capa de limites. wanted: nombre o id."""
    cands = [d for d in dims_meta if d["id"] in mapped]
    if wanted:
        d = _find_dim(dims_meta, wanted)
        if d is None or d["id"] not in mapped:
            raise PortalError(f"La dimension '{wanted}' no tiene capa de limites. Con capa: " + ", ".join(f"{c['nombre']} (id {c['id']})" for c in cands))
        return d
    if not cands:
        return None
    geo_typed = [c for c in cands if c["tipo"] == DIM_GEO]
    return (geo_typed or cands)[0]


def describe_dims(dims_meta, mapped, sample=12):
    out = []
    for d in dims_meta:
        ent = {"id": d["id"], "nombre": d["nombre"], "tipo": DIM_KIND.get(d["tipo"], str(d["tipo"])), "miembros": len(d["miembros"]),
               "ejemplos": [m["nombre"] for m in d["miembros"][:sample]]}
        if d["id"] in mapped:
            ent["capa_de_limites"] = mapped[d["id"]]["capa"]
        out.append(ent)
    return out


def merge_wfs(pages):
    feats = []
    for p in pages:
        feats.extend(p.get("features") or [])
    return {"type": "FeatureCollection", "features": feats}
