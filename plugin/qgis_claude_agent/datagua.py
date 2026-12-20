"""Herramienta `datagua` (v0.7.2): plataformas de DATAGUA (https://www.datagua.com/plataformas, Gabriel Barinas).

Que hay en esa pagina (revisado el 20-dic-2026):
- "Estaciones de Medicion": mapa de Google My Maps con las estaciones historicas de lluvia, caudal, temperatura, evaporacion...
  del INDRHI y la ONAMET, y las regiones hidrograficas. Se puede exportar como KML publico (sin cuenta).
- "Curvas IDF": mapa de Google My Maps con las estaciones pluviometricas con curvas intensidad-duracion-frecuencia (IICA 1982,
  incluidas en el Reglamento Tecnico del INAPA 2018). Cada estacion enlaza su archivo de curvas en mega.nz.
- "Caudagua": tablero de Looker Studio con caudales mensuales historicos del INDRHI (Hydroserver de BYU). Sin API ni descarga publica.
- "Analisis de Maximas Diarias": aplicacion Streamlit para ajustar precipitaciones maximas diarias. Interactiva, sin API.

Lo que hace la herramienta: descarga el KML de los dos mapas (con confirmacion y limite de tamano), lo convierte a GeoJSON
(una capa por carpeta del mapa y tipo de geometria, con los campos de la ficha de cada punto) y lo carga en el grupo "Claude".
Caudagua y Maximas Diarias solo se abren en el navegador (open_in_browser): no se pueden automatizar.
"""
import json
import os
import re
import time
import xml.etree.ElementTree as ET

from qgis.core import QgsVectorLayer

from . import geodata, settings

TOOL = "datagua"
SITE = "https://www.datagua.com/plataformas"
KML_HOST = "www.google.com"
CACHE_DAYS = 7
MAX_KML_MB = 50
MAX_FEATURES = 20000
CITA = ("DATAGUA (Gabriel Barinas), https://www.datagua.com/plataformas. Estaciones: segun DATAGUA, registros historicos del INDRHI y la ONAMET "
        "(la mayoria probablemente ya no opera). Curvas IDF: estudio del IICA (1982) incluido en el Reglamento Tecnico del INAPA (2018).")

# Mapas de Google My Maps insertados en la pagina de plataformas (id 'mid' de cada mapa).
MAPAS = {
    "estaciones": {
        "mid": "1LqSKTJWq9EOGVUbxjeLzHIO_u_j0gBai",
        "titulo": "Estaciones de Medicion",
        "descripcion": "Estaciones historicas de precipitacion, caudal, temperatura, evaporacion y otros parametros del INDRHI y la ONAMET, y regiones hidrograficas. "
                       "Segun DATAGUA, son ubicaciones de registros historicos: probablemente solo una minoria sigue operando.",
    },
    "curvas_idf": {
        "mid": "1BbYPy2jvr6w0ZArBGHtio_xqkTlWtM-i",
        "titulo": "Curvas IDF",
        "descripcion": "Estaciones pluviometricas con curvas intensidad-duracion-frecuencia (IICA 1982, Reglamento Tecnico del INAPA 2018). "
                       "Cada estacion trae un enlace (mega.nz) a su archivo de curvas: el plugin no descarga de Mega, el enlace queda en la tabla de atributos.",
    },
}
ALIAS = {"estaciones": "estaciones", "estaciones_de_medicion": "estaciones", "estaciones de medicion": "estaciones", "medicion": "estaciones",
         "curvas_idf": "curvas_idf", "curvas idf": "curvas_idf", "idf": "curvas_idf", "curvas": "curvas_idf"}

PLATAFORMAS = [
    {"id": "estaciones", "nombre": "Estaciones de Medicion", "tipo": "Google My Maps", "descargable": True,
     "como": "datagua action='descargar' capa='estaciones'", "pagina": "https://www.google.com/maps/d/viewer?mid=" + MAPAS["estaciones"]["mid"],
     "nota": MAPAS["estaciones"]["descripcion"]},
    {"id": "curvas_idf", "nombre": "Curvas IDF", "tipo": "Google My Maps", "descargable": True,
     "como": "datagua action='descargar' capa='curvas_idf'", "pagina": "https://www.google.com/maps/d/viewer?mid=" + MAPAS["curvas_idf"]["mid"],
     "nota": MAPAS["curvas_idf"]["descripcion"]},
    {"id": "caudagua", "nombre": "Caudagua", "tipo": "Tablero de Looker Studio", "descargable": False,
     "como": "open_in_browser url='https://www.datagua.com/plataformas/caudagua'", "pagina": "https://www.datagua.com/plataformas/caudagua",
     "nota": "Caudales mensuales historicos de rios dominicanos (estadisticas mensuales, historico de caudales medios anuales y curva de duracion) "
             "con datos del INDRHI en el Hydroserver de la Universidad Brigham Young. Es un tablero interactivo: no tiene API ni descarga publica, "
             "y exportar sus tablas, si el autor lo permite, exige tu sesion de Google. El plugin no lo automatiza."},
    {"id": "maximas_diarias", "nombre": "Analisis de Maximas Diarias", "tipo": "Aplicacion Streamlit", "descargable": False,
     "como": "open_in_browser url='https://maximasdiarias.streamlit.app/'", "pagina": "https://maximasdiarias.streamlit.app/",
     "nota": "Ajusta distribuciones de probabilidad a la precipitacion maxima diaria por estacion y da valores por periodo de retorno. "
             "Es interactiva: no tiene API. El plugin solo la abre en el navegador."},
]

SCHEMA = {
    "name": TOOL,
    "description": (
        "Plataformas de DATAGUA (datagua.com/plataformas, hidrologia de la Republica Dominicana). "
        "action='plataformas' lista lo que ofrece (sin red). action='descargar' con capa='estaciones' (estaciones historicas de lluvia, caudal, temperatura... "
        "del INDRHI y la ONAMET, y regiones hidrograficas) o capa='curvas_idf' (estaciones con curvas IDF y el enlace a su archivo) baja el KML publico "
        "del mapa (pide confirmacion; copia local de 7 dias), lo convierte y lo carga como capas (una por carpeta del mapa). Filtra con bbox/capa y carpetas. "
        "Caudagua (caudales mensuales) y Maximas Diarias son aplicaciones web sin API: solo se abren con open_in_browser."
    ),
    "input_schema": {
        "type": "object",
        "properties": {
            "action": {"type": "string", "enum": ["plataformas", "descargar"]},
            "capa": {"type": "string", "enum": ["estaciones", "curvas_idf"], "description": "descargar: que mapa de DATAGUA"},
            "bbox": {"type": "array", "items": {"type": "number"}, "minItems": 4, "maxItems": 4, "description": "[oeste, sur, este, norte] en EPSG:4326: solo lo que cae dentro"},
            "capa_region": {"type": "string", "description": "Capa del proyecto cuya extension define la region (en vez de bbox)"},
            "carpetas": {"type": "array", "items": {"type": "string"}, "description": "Solo las carpetas del mapa cuyo nombre contenga alguno de estos textos (sin distinguir tildes)"},
            "actualizar": {"type": "boolean", "description": "Vuelve a bajar el KML aunque haya una copia de menos de 7 dias"},
            "reason": {"type": "string"},
        },
        "required": ["action"],
    },
}


class DataguaError(Exception):
    pass


# ----------------------------------------------------------------- logica pura
def norm_capa(value):
    key = geodata.fold(value or "").strip().replace("-", "_")
    if key in ALIAS:
        return ALIAS[key]
    raise DataguaError("capa debe ser 'estaciones' o 'curvas_idf'.")


def kml_url(capa):
    return "https://www.google.com/maps/d/kml?mid=%s&forcekml=1" % MAPAS[capa]["mid"]


def _local(tag):
    return tag.rsplit("}", 1)[-1] if isinstance(tag, str) else ""


def _child(el, name):
    for c in el:
        if _local(c.tag) == name:
            return c
    return None


def _children(el, name):
    return [c for c in el if _local(c.tag) == name]


def _text(el, name):
    c = _child(el, name)
    return (c.text or "").strip() if c is not None and c.text else ""


def _coords(text):
    pts = []
    for tok in (text or "").split():
        parts = tok.split(",")
        if len(parts) < 2:
            continue
        try:
            pts.append([float(parts[0]), float(parts[1])])
        except ValueError:
            continue
    return pts


def _ring(el):
    lr = None
    for d in el.iter():
        if _local(d.tag) == "LinearRing":
            lr = d
            break
    if lr is None:
        return []
    pts = _coords(_text(lr, "coordinates"))
    if len(pts) >= 3 and pts[0] != pts[-1]:
        pts.append(list(pts[0]))
    return pts if len(pts) >= 4 else []


def _geoms(el):
    """Elemento de geometria KML -> lista de (tipo, coordenadas) con tipo en Point/LineString/Polygon."""
    kind = _local(el.tag)
    if kind == "Point":
        pts = _coords(_text(el, "coordinates"))
        return [("Point", pts[0])] if pts else []
    if kind == "LineString":
        pts = _coords(_text(el, "coordinates"))
        return [("LineString", pts)] if len(pts) >= 2 else []
    if kind == "Polygon":
        outer = _child(el, "outerBoundaryIs")
        shell = _ring(outer) if outer is not None else []
        if not shell:
            return []
        holes = [h for h in (_ring(i) for i in _children(el, "innerBoundaryIs")) if h]
        return [("Polygon", [shell] + holes)]
    if kind == "MultiGeometry":
        out = []
        for c in el:
            out.extend(_geoms(c))
        return out
    return []


GROUP = {"Point": "puntos", "LineString": "lineas", "Polygon": "poligonos"}


def _merge(parts):
    """[(tipo, coords)] del mismo grupo -> geometria GeoJSON (simple o multiple)."""
    kind = parts[0][0]
    if len(parts) == 1:
        return {"type": kind, "coordinates": parts[0][1]}
    return {"type": "Multi" + kind, "coordinates": [p[1] for p in parts]}


def _strip_html(text):
    text = re.sub(r"<br\s*/?>", "\n", text or "", flags=re.I)
    text = re.sub(r"<[^>]+>", "", text)
    return re.sub(r"[ \t]+", " ", text).strip()[:500]


def _props(pm):
    props = {}
    ext = _child(pm, "ExtendedData")
    if ext is not None:
        for d in ext.iter():
            name = _local(d.tag)
            if name == "Data" and d.get("name"):
                props[d.get("name")] = _text(d, "value")
            elif name == "SimpleData" and d.get("name"):
                props[d.get("name")] = (d.text or "").strip()
    if not props:
        desc = _strip_html(_text(pm, "description"))
        if re.fullmatch(r"https?://\S+", desc):
            props["enlace"] = desc          # p. ej. el archivo de curvas IDF en mega.nz
        elif desc:
            props["descripcion"] = desc
    return props


def parse_kml(data):
    """Bytes de un KML -> {'documento': nombre, 'carpetas': [{'nombre', 'entidades': [{'grupo', 'geometry', 'properties'}]}]}."""
    if not data:
        raise DataguaError("El KML llego vacio.")
    head = data[:4096]
    if data[:2] == b"PK":
        raise DataguaError("Llego un KMZ comprimido en vez de KML (el mapa pudo cambiar de formato).")
    if b"<!DOCTYPE" in head.upper() or b"<!ENTITY" in data.upper():
        raise DataguaError("El archivo no es un KML valido (trae declaraciones DOCTYPE/ENTITY o es una pagina HTML).")
    try:
        root = ET.fromstring(data)
    except ET.ParseError as exc:
        raise DataguaError("No se pudo leer el KML: %s." % exc)
    if _local(root.tag) != "kml":
        raise DataguaError("La respuesta no es un KML (puede que el mapa ya no sea publico o haya cambiado).")
    doc = next((d for d in root.iter() if _local(d.tag) == "Document"), root)
    doc_name = _text(doc, "name") or "DATAGUA"
    folders = {}
    order = []
    count = [0]

    def walk(el, path):
        for c in el:
            t = _local(c.tag)
            if t in ("Folder", "Document"):
                nm = _text(c, "name") or "sin nombre"
                walk(c, path + [nm])
            elif t == "Placemark":
                count[0] += 1
                if count[0] > MAX_FEATURES:
                    raise DataguaError("El mapa tiene mas de %d entidades: se detiene por seguridad." % MAX_FEATURES)
                parts = []
                for g in c:
                    parts.extend(_geoms(g))
                if not parts:
                    continue
                key = " / ".join(path) if path else doc_name
                if key not in folders:
                    folders[key] = []
                    order.append(key)
                base = {"nombre": _text(c, "name"), "carpeta": key}
                extra = _props(c)
                for k, v in extra.items():
                    base[k if k not in ("nombre", "carpeta") else "kml_" + k] = v
                by_group = {}
                for kind, coords in parts:
                    by_group.setdefault(GROUP[kind], []).append((kind, coords))
                for grp, ps in by_group.items():
                    folders[key].append({"grupo": grp, "geometry": _merge(ps), "properties": dict(base)})

    walk(doc, [])
    return {"documento": doc_name, "carpetas": [{"nombre": k, "entidades": folders[k]} for k in order]}


def _bounds(geom):
    xs, ys = [], []

    def add(c):
        if c and isinstance(c[0], (int, float)):
            xs.append(c[0])
            ys.append(c[1])
        else:
            for s in c:
                add(s)

    add(geom["coordinates"])
    return (min(xs), min(ys), max(xs), max(ys)) if xs else None


def in_bbox(geom, bbox):
    """Puntos: dentro del bbox. Lineas/poligonos: su rectangulo envolvente corta el bbox."""
    b = _bounds(geom)
    if b is None:
        return False
    w, s, e, n = bbox
    if geom["type"] == "Point":
        return w <= b[0] <= e and s <= b[1] <= n
    return not (b[2] < w or b[0] > e or b[3] < s or b[1] > n)


def filter_parsed(parsed, bbox=None, carpetas=None):
    keys = [geodata.fold(k).strip() for k in (carpetas or []) if str(k).strip()]
    out = []
    for f in parsed["carpetas"]:
        if keys and not any(k in geodata.fold(f["nombre"]) for k in keys):
            continue
        ents = [x for x in f["entidades"] if bbox is None or in_bbox(x["geometry"], bbox)]
        if ents:
            out.append({"nombre": f["nombre"], "entidades": ents})
    return {"documento": parsed["documento"], "carpetas": out}


def _num(v):
    if v in (None, ""):
        return None
    try:
        return int(v) if re.fullmatch(r"-?\d+", v.strip()) else float(v.replace(",", "."))
    except (ValueError, AttributeError):
        raise ValueError


def clean_columns(rows):
    """Quita columnas vacias en todas las filas y convierte a numero las columnas que lo son enteras."""
    keys = []
    for r in rows:
        for k in r:
            if k not in keys:
                keys.append(k)
    empty = [k for k in keys if k not in ("nombre", "carpeta") and all(str(r.get(k) or "").strip() == "" for r in rows)]
    for r in rows:
        for k in empty:
            r.pop(k, None)
    for k in keys:
        if k in empty or k in ("nombre", "carpeta"):
            continue
        vals = [r.get(k) for r in rows]
        try:
            conv = [_num(v) if isinstance(v, str) else v for v in vals]
        except ValueError:
            continue
        if any(c is not None for c in conv):
            for r, c in zip(rows, conv):
                r[k] = c
    return rows


def layer_groups(parsed):
    """-> [{'carpeta', 'grupo', 'features': [...]}] una entrada por carpeta y tipo de geometria."""
    out = []
    for f in parsed["carpetas"]:
        grupos = {}
        for e in f["entidades"]:
            grupos.setdefault(e["grupo"], []).append(e)
        for grp in ("puntos", "lineas", "poligonos"):
            ents = grupos.get(grp)
            if not ents:
                continue
            props = clean_columns([dict(e["properties"]) for e in ents])
            feats = [{"type": "Feature", "geometry": e["geometry"], "properties": p} for e, p in zip(ents, props)]
            out.append({"carpeta": f["nombre"], "grupo": grp, "multiple": len(grupos) > 1, "features": feats})
    return out


def layer_name(capa, entry):
    nm = "DATAGUA %s - %s" % (MAPAS[capa]["titulo"], entry["carpeta"])
    return nm + (" (%s)" % entry["grupo"]) if entry["multiple"] else nm


def links_in(features):
    n = 0
    for f in features:
        if any(isinstance(v, str) and v.strip().lower().startswith("http") for v in f["properties"].values()):
            n += 1
    return n


def write_geojson(path, features):
    with open(path, "w", encoding="utf-8") as fh:
        json.dump({"type": "FeatureCollection", "features": features}, fh, ensure_ascii=False)
    return path


def fresh(path, days=CACHE_DAYS):
    return os.path.isfile(path) and os.path.getsize(path) > 0 and (time.time() - os.path.getmtime(path)) < days * 86400


# ----------------------------------------------------------------- herramienta
class DataguaTools:
    def _tool_datagua(self, args):
        action = geodata.fold(args.get("action") or "").strip()
        if action not in ("plataformas", "descargar"):
            raise ToolError("action debe ser plataformas o descargar.")
        if action == "plataformas":
            out = {"sitio": SITE, "plataformas": PLATAFORMAS,
                   "verificado": "Pagina revisada el 20-dic-2026; los dos mapas exportan KML publico. Caudagua y Maximas Diarias no tienen API.",
                   "cita": CITA}
            return json.dumps(out, ensure_ascii=False, indent=1)
        try:
            capa = norm_capa(args.get("capa"))
        except DataguaError as exc:
            raise ToolError(str(exc))
        bbox = None
        if args.get("bbox") not in (None, "", []) or args.get("capa_region"):
            bbox = self._ie_region({"bbox": args.get("bbox"), "capa": args.get("capa_region")})
        carpetas = args.get("carpetas") or []
        if isinstance(carpetas, str):
            carpetas = [carpetas]
        folder = geodata.data_dir("datagua")
        kml_path = os.path.join(folder, "datagua_%s.kml" % capa)
        if fresh(kml_path) and not args.get("actualizar"):
            with open(kml_path, "rb") as fh:
                return self._dg_finish(capa, fh.read(), kml_path, bbox, carpetas, cached=True)
        url = kml_url(capa)
        dec = geodata.check_url(url, {KML_HOST})
        if dec.kind != "ok":
            raise ToolError("URL bloqueada: %s." % dec.reason)
        max_mb = min(settings.max_download_mb(), MAX_KML_MB)
        ok, _ = self.confirm(
            "Descargar datos de DATAGUA",
            (args.get("reason") or "Mapa '%s' de DATAGUA (Google My Maps, KML publico)." % MAPAS[capa]["titulo"])
            + "\nDestino: %s\nLimite de tamano: %d MB. Se guarda una copia local de %d dias." % (kml_path, max_mb, CACHE_DAYS),
            url,
            False,
        )
        if not ok:
            raise ToolError("El usuario rechazo la descarga. No la reintentes sin preguntar.")
        pending, state = self._pending()
        tmp = kml_path + ".part"

        def done(res):
            with open(res.path, "rb") as fh:
                data = fh.read()
            try:
                text = self._dg_finish(capa, data, kml_path, bbox, carpetas, cached=False)
            except ToolError:
                try:
                    os.remove(res.path)
                except OSError:
                    pass
                raise
            os.replace(res.path, kml_path)
            pending.complete(text, False)

        self._request(pending, state, url, done, "datagua", headers={"Accept": "application/vnd.google-earth.kml+xml, application/xml, */*"},
                      max_bytes=max_mb * 1_000_000, to_file=tmp, timeout_ms=180000)
        return pending

    def _dg_finish(self, capa, data, kml_path, bbox, carpetas, cached):
        try:
            parsed = parse_kml(data)
        except DataguaError as exc:
            raise ToolError("DATAGUA: %s" % exc)
        total = sum(len(f["entidades"]) for f in parsed["carpetas"])
        sel = filter_parsed(parsed, bbox, carpetas)
        groups = layer_groups(sel)
        if not groups:
            disp = [f["nombre"] for f in parsed["carpetas"]]
            raise ToolError("Nada que cargar con esos filtros (%d entidades en el mapa). Carpetas del mapa: %s." % (total, ", ".join(disp[:30]) or "ninguna"))
        out_dir = os.path.join(geodata.data_dir("datagua"), "%s_%s" % (capa, time.strftime("%Y%m%d_%H%M%S")))
        os.makedirs(out_dir, exist_ok=True)
        layers = []
        for i, g in enumerate(groups, 1):
            fname = "%02d_%s_%s.geojson" % (i, geodata.safe_filename(g["carpeta"], "capa")[:60], g["grupo"])
            path = write_geojson(os.path.join(out_dir, fname), g["features"])
            name = layer_name(capa, g)
            layer = QgsVectorLayer(path, name, "ogr")
            info = {"capa": name, "carpeta": g["carpeta"], "geometria": g["grupo"], "entidades": len(g["features"]), "archivo": path,
                    "campos": list(g["features"][0]["properties"].keys())[:25],
                    "ejemplos": [f["properties"].get("nombre") for f in g["features"][:5] if f["properties"].get("nombre")]}
            n_links = links_in(g["features"])
            if n_links:
                info["enlaces"] = "%d entidades traen enlaces externos (p. ej. mega.nz): quedan en la tabla; el plugin no los descarga." % n_links
            if layer.isValid():
                add_result_layer(layer)
            else:
                info["aviso"] = "QGIS no pudo abrir el GeoJSON; cargalo con add_layer."
            layers.append(info)
        res = {"mapa": MAPAS[capa]["titulo"], "documento": parsed["documento"], "kml": kml_path,
               "origen": "copia local (menos de %d dias)" % CACHE_DAYS if cached else "descargado ahora de Google My Maps",
               "entidades_en_el_mapa": total, "entidades_cargadas": sum(x["entidades"] for x in layers),
               "carpetas_del_mapa": [f["nombre"] for f in parsed["carpetas"]], "filtro": {"bbox": bbox, "carpetas": carpetas or None},
               "capas": layers, "nota": MAPAS[capa]["descripcion"], "cita": CITA}
        return geodata.untrusted(json.dumps(res, ensure_ascii=False, indent=1), "datagua / google my maps")


def register_methods(net_tools_cls):
    for key, value in DataguaTools.__dict__.items():
        if key.startswith("_dg_") or key == "_tool_datagua":
            setattr(net_tools_cls, key, value)


# Al final para evitar el import circular (tools -> webtools -> datagua -> tools).
from .tools import ToolError, add_result_layer  # noqa: E402
