"""Ayudantes del complemento: zona de trabajo, capas y tablas de salida, y registro de la ultima descarga."""
import json
import os
import re
import time

from rustgis_plugin import geojson

import comun
from rd_datos_mcp._nucleo import carpeta_datos

# Por encima de esto no se manda la capa por el protocolo: se deja en disco y se anade con 'Anadir ultima descarga'.
MAX_BYTES_EN_LINEA = 80_000_000


def texto(req, nombre):
    v = req.params.get(nombre)
    return "" if v is None else str(v).strip()


def lista(req, nombre):
    return [x.strip() for x in re.split(r"[;,]+", texto(req, nombre)) if x.strip()]


def numero(req, nombre, defecto=None):
    v = texto(req, nombre)
    if not v:
        return defecto
    try:
        return int(float(v))
    except ValueError:
        raise comun.EntradaError("'%s' debe ser un numero." % nombre)


def zona(req, obligatoria=False):
    """[oeste, sur, este, norte] en WGS 84, del texto 'bbox' o de la extension de la capa 'zona'. None si no se dio."""
    escrito = texto(req, "bbox")
    if escrito:
        partes = [p for p in re.split(r"[;,\s]+", escrito.strip("[]() ")) if p]
        try:
            valores = [float(p) for p in partes]
        except ValueError:
            raise comun.EntradaError("La zona debe ser 'oeste, sur, este, norte' en grados, con punto decimal.")
        if len(valores) != 4:
            raise comun.EntradaError("La zona necesita 4 numeros: oeste, sur, este, norte.")
    elif texto(req, "zona"):
        xs, ys = [], []
        for f in req.features("zona"):
            for x, y in geojson.positions(f.get("geometry")):
                xs.append(x)
                ys.append(y)
        if not xs:
            raise comun.EntradaError("La capa de zona no tiene geometrias.")
        valores = [min(xs), min(ys), max(xs), max(ys)]
    elif obligatoria:
        raise comun.EntradaError("Indica la zona: elige una capa o escribe 'oeste, sur, este, norte'.")
    else:
        return None
    o, s, e, n = valores
    if not (-180 <= o < e <= 180 and -90 <= s < n <= 90):
        raise comun.EntradaError("Zona no valida o invertida (oeste, sur, este, norte): %s" % valores)
    return valores


def capa_de_archivo(salida, nombre, ruta):
    """Anade el GeoJSON de `ruta` como capa; si es muy grande la deja en disco para anadirla despues."""
    if os.path.getsize(ruta) > MAX_BYTES_EN_LINEA:
        registrar([(ruta, nombre)], agregar=True)
        salida.message("'%s' pesa %d MB: queda en %s. Anadela con el comando 'Anadir ultima descarga'." % (nombre, os.path.getsize(ruta) // 1_000_000, ruta))
        return
    with open(ruta, encoding="utf-8") as fh:
        datos = json.load(fh)
    salida.layer(nombre, datos)
    salida.message("%s: %d entidades (copia en %s)" % (nombre, len(datos.get("features") or []), ruta))


def tabla(salida, nombre, filas):
    """Anade una tabla sin geometria a partir de una lista de diccionarios."""
    limpias = []
    for fila in filas:
        limpias.append(geojson.feature(None, {k: (v if v is None or isinstance(v, (str, int, float)) else json.dumps(v, ensure_ascii=False)) for k, v in fila.items()}))
    salida.table(nombre, geojson.collection(limpias))


def _estado():
    return os.path.join(carpeta_datos(), "ultima_descarga.json")


def registrar(archivos, agregar=False):
    """Guarda [(ruta, nombre)] como la ultima descarga (para el comando 'Anadir ultima descarga')."""
    previos = leer_registro() if agregar else []
    nuevos = previos + [{"ruta": r, "nombre": n} for r, n in archivos]
    with open(_estado(), "w", encoding="utf-8") as fh:
        json.dump({"cuando": time.strftime("%Y-%m-%d %H:%M:%S"), "archivos": nuevos}, fh, ensure_ascii=False, indent=1)


def leer_registro():
    try:
        with open(_estado(), encoding="utf-8") as fh:
            return json.load(fh).get("archivos") or []
    except (OSError, ValueError):
        return []
