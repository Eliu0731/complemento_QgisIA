"""Nucleo sin QGIS de la herramienta `sigeo_rd` (v0.7.4; separado en v0.7.5): capas publicas del SIGEO RD, el visor del Ministerio de Medio Ambiente y Recursos Naturales.

Que hay (revisado el 21-dic-2026):
- El visor https://sigeord.ambiente.gob.do pide iniciar sesion (correo, Google o invitado con reCAPTCHA). El plugin NO lo usa ni toca su token interno.
- Parte de sus capas salen del servidor ArcGIS REST del propio Ministerio, que es PUBLICO (sin token ni cuenta):
  https://arcgis.ambiente.gob.do/server/rest/services/Mapas_MIL1/MapServer  (15 capas, consulta habilitada, 2000 registros por pagina).
- El resto de capas del visor (cuencas, aves, regiones, recarga hidrica...) son archivos de su aplicacion y exigen sesion: no se descargan aqui.

Lo que hace la herramienta: lista las capas del servicio y descarga una (con filtro por zona y/o por atributo, paginando) como GeoJSON en EPSG:4326
que se carga en el grupo "Claude".
"""
import json
import os
import re
import time
from urllib.parse import urlencode

from . import geodata

TOOL = "sigeo_rd"
HOST = "arcgis.ambiente.gob.do"
BASE = "https://arcgis.ambiente.gob.do/server/rest/services/Mapas_MIL1/MapServer"
VISOR = "https://sigeord.ambiente.gob.do"
MAX_FEATURES = 20000
MAX_PAGE_BYTES = 40_000_000
MAX_WHERE = 400
CITA = ("Ministerio de Medio Ambiente y Recursos Naturales de la Republica Dominicana, SIGEO RD (servicio ArcGIS Mapas_MIL1). "
        "No se encontro una licencia publicada: cita siempre la fuente.")

SCHEMA = {
    "name": TOOL,
    "description": (
        "Capas publicas del SIGEO RD (Ministerio de Medio Ambiente, sigeord.ambiente.gob.do) desde el servidor ArcGIS REST abierto del Ministerio "
        "(sin cuenta ni token): areas protegidas, zonas de vida, provincias, lagunas, presas, mangles, arrecifes, dunas, estuarios, inundaciones, "
        "potencial eolico, asociacion de suelos, capacidad productiva y reptiles. action='capas' las lista; action='descargar' con capa=<nombre o id> "
        "baja la capa como GeoJSON (EPSG:4326, con paginacion) y la carga; filtra con bbox/capa_region y/o where (SQL de ArcGIS, p. ej. \"PROVINCI0='Barahona'\"). "
        "Las demas capas del visor (cuencas, aves, regiones...) exigen iniciar sesion en la web y el plugin no las descarga: pidelas al Ministerio."
    ),
    "input_schema": {
        "type": "object",
        "properties": {
            "action": {"type": "string", "enum": ["capas", "descargar"]},
            "capa": {"type": "string", "description": "descargar: nombre (p. ej. Areas_Protegidas) o id numerico de la capa del servicio"},
            "bbox": {"type": "array", "items": {"type": "number"}, "minItems": 4, "maxItems": 4, "description": "[oeste, sur, este, norte] en EPSG:4326: solo lo que intersecta"},
            "capa_region": {"type": "string", "description": "Capa del proyecto cuya extension define la region (en vez de bbox)"},
            "where": {"type": "string", "description": "Filtro SQL de ArcGIS sobre los atributos (sin ';')"},
            "campos": {"type": "array", "items": {"type": "string"}, "description": "Campos a traer (por defecto todos)"},
            "name": {"type": "string", "description": "Nombre de la capa en QGIS"},
        },
        "required": ["action"],
    },
}


class SigeoError(Exception):
    pass


def service_url(path="", params=None):
    url = BASE + path
    if params:
        url += "?" + urlencode(params)
    return url


def parse_info(data):
    """Respuesta de MapServer?f=json -> {'capas': [{'id','nombre','geometria'}], 'max_registros', 'capacidades'}."""
    if isinstance(data, dict) and data.get("error"):
        err = data["error"]
        code = err.get("code") if isinstance(err, dict) else None
        if code in (498, 499):
            raise SigeoError("El servicio ahora exige token: el plugin no lo usa. Pide las capas al Ministerio.")
        raise SigeoError("El servidor del Ministerio devolvio un error: %s" % (err.get("message") if isinstance(err, dict) else err))
    if not isinstance(data, dict) or not isinstance(data.get("layers"), list) or not data["layers"]:
        raise SigeoError("El servicio no devolvio la lista de capas (puede estar en mantenimiento o haber cambiado).")
    caps = [{"id": int(l["id"]), "nombre": str(l.get("name") or ""), "geometria": str(l.get("geometryType") or "").replace("esriGeometry", "")}
            for l in data["layers"] if l.get("type", "Feature Layer") == "Feature Layer"]
    return {"capas": caps, "max_registros": int(data.get("maxRecordCount") or 1000), "capacidades": str(data.get("capabilities") or "")}


def find_layer(capas, value):
    """Busca por id o por nombre (sin tildes ni mayusculas: exacto, y si no, un unico 'contiene')."""
    text = str(value if value is not None else "").strip()
    if not text:
        raise SigeoError("Indica capa (nombre o id). Capas: %s." % ", ".join("%d %s" % (c["id"], c["nombre"]) for c in capas))
    if text.isdigit():
        for c in capas:
            if c["id"] == int(text):
                return c
    key = geodata.fold(text).replace(" ", "_")
    exact = [c for c in capas if geodata.fold(c["nombre"]).replace(" ", "_") == key]
    if len(exact) == 1:
        return exact[0]
    part = [c for c in capas if key in geodata.fold(c["nombre"]).replace(" ", "_")]
    if len(part) == 1:
        return part[0]
    if len(part) > 1:
        raise SigeoError("'%s' coincide con varias capas: %s." % (text, ", ".join(c["nombre"] for c in part)))
    raise SigeoError("No hay una capa '%s'. Capas: %s." % (text, ", ".join("%d %s" % (c["id"], c["nombre"]) for c in capas)))


def clean_where(where):
    w = str(where or "").strip()
    if not w:
        return "1=1"
    if len(w) > MAX_WHERE:
        raise SigeoError("where es demasiado largo (maximo %d caracteres)." % MAX_WHERE)
    if ";" in w or "--" in w or "/*" in w:
        raise SigeoError("where no admite ';' ni comentarios SQL.")
    if re.search(r"\b(drop|delete|update|insert|alter|create|exec|union)\b", w, re.I):
        raise SigeoError("where solo sirve para filtrar (condiciones sobre atributos).")
    return w


def clean_fields(campos):
    if campos in (None, "", []):
        return "*"
    items = campos if isinstance(campos, (list, tuple)) else re.split(r"[,\s]+", str(campos))
    out = []
    for c in items:
        c = str(c).strip()
        if not c:
            continue
        if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", c):
            raise SigeoError("Campo no valido: '%s'." % c)
        out.append(c)
    return ",".join(out) or "*"


def where_params(where, bbox):
    p = {"where": clean_where(where)}
    if bbox:
        p.update({"geometry": ",".join(repr(float(x)) for x in bbox), "geometryType": "esriGeometryEnvelope", "inSR": "4326",
                  "spatialRel": "esriSpatialRelIntersects"})
    return p


def count_url(layer_id, where, bbox):
    p = where_params(where, bbox)
    p.update({"returnCountOnly": "true", "f": "json"})
    return service_url("/%d/query" % layer_id, p)


def page_url(layer_id, where, bbox, campos, offset, size):
    p = where_params(where, bbox)
    p.update({"outFields": clean_fields(campos), "outSR": "4326", "returnGeometry": "true", "orderByFields": "OBJECTID",
              "resultOffset": str(int(offset)), "resultRecordCount": str(int(size)), "f": "geojson"})
    return service_url("/%d/query" % layer_id, p)


def parse_count(data):
    if isinstance(data, dict) and data.get("error"):
        err = data["error"]
        raise SigeoError("El servidor rechazo la consulta: %s" % (err.get("message") if isinstance(err, dict) else err))
    try:
        return int(data["count"])
    except (KeyError, TypeError, ValueError):
        raise SigeoError("El servidor no devolvio el numero de registros.")


def parse_page(data):
    """Pagina f=geojson -> (features, hay_mas)."""
    if isinstance(data, dict) and data.get("error"):
        err = data["error"]
        raise SigeoError("El servidor rechazo la consulta: %s" % (err.get("message") if isinstance(err, dict) else err))
    if not isinstance(data, dict) or not isinstance(data.get("features"), list):
        raise SigeoError("Respuesta no valida del servidor (no es GeoJSON).")
    more = bool(data.get("exceededTransferLimit") or (data.get("properties") or {}).get("exceededTransferLimit"))
    return data["features"], more


def write_geojson(path, features):
    with open(path, "w", encoding="utf-8") as fh:
        json.dump({"type": "FeatureCollection", "features": features}, fh, ensure_ascii=False)
    return path
