"""Ayudantes sin arcpy: preparar GeoJSON para JSON To Features, nombres validos, tablas de texto de K, region."""
import json
import re

RESERVADOS = {"objectid", "shape", "shape_length", "shape_area", "fid", "oid", "globalid", "geometry"}
GEOMETRIAS = {"Point": "POINT", "MultiPoint": "MULTIPOINT", "LineString": "POLYLINE", "MultiLineString": "POLYLINE", "Polygon": "POLYGON", "MultiPolygon": "POLYGON"}


class EntradaError(Exception):
    pass


def nombre_campo(texto, usados=()):
    """Nombre de campo valido para una geodatabase: letras, digitos y _, no empieza con digito, sin reservados, unico, maximo 60."""
    n = re.sub(r"[^0-9A-Za-z_]", "_", str(texto or "").strip())
    n = re.sub(r"_+", "_", n).strip("_") or "campo"
    if n[0].isdigit():
        n = "c_" + n
    if n.lower() in RESERVADOS:
        n += "_1"
    n = n[:60]
    base, i = n, 1
    ocupados = {u.lower() for u in usados}
    while n.lower() in ocupados:
        i += 1
        n = "%s_%d" % (base[:56], i)
    return n


def nombre_salida(*partes):
    """Nombre de clase de entidades/raster valido (sin espacios ni tildes, no empieza con digito), maximo 60."""
    import unicodedata

    texto = "_".join(str(p) for p in partes if p not in (None, ""))
    texto = unicodedata.normalize("NFKD", texto).encode("ascii", "ignore").decode("ascii")
    texto = re.sub(r"[^0-9A-Za-z_]", "_", texto)
    texto = re.sub(r"_+", "_", texto).strip("_") or "salida"
    if texto[0].isdigit():
        texto = "d_" + texto
    return texto[:60]


def tipo_geometria(features):
    """Valor de geometry_type de JSON To Features para el tipo dominante de un GeoJSON; error si no hay geometrias."""
    cuenta = {}
    for f in features:
        g = (f.get("geometry") or {}).get("type")
        if g in GEOMETRIAS:
            cuenta[GEOMETRIAS[g]] = cuenta.get(GEOMETRIAS[g], 0) + 1
    if not cuenta:
        raise EntradaError("Las entidades no traen geometrias que ArcGIS pueda convertir.")
    return max(cuenta, key=cuenta.get)


def _escalar(v):
    if v is None or isinstance(v, (str, int, float)) and not isinstance(v, bool):
        return v
    if isinstance(v, bool):
        return "true" if v else "false"
    return json.dumps(v, ensure_ascii=False)


def preparar_geojson(features):
    """Entidades GeoJSON -> (entidades normalizadas, {campo original: campo nuevo}).

    JSON To Features toma el esquema de la PRIMERA entidad: aqui todas llevan los mismos campos con nombres validos, la primera es la que
    menos nulos tiene, y las columnas con tipos mezclados o nulas en la primera pasan a texto (los nulos a '') para no perder datos.
    """
    if not features:
        raise EntradaError("No hay entidades que convertir.")
    claves = []
    for f in features:
        for k in (f.get("properties") or {}):
            if k not in claves:
                claves.append(k)
    mapa = {}
    for k in claves:
        mapa[k] = nombre_campo(k, mapa.values())
    filas = []
    for f in features:
        props = f.get("properties") or {}
        filas.append({mapa[k]: _escalar(props.get(k)) for k in claves})
    orden = sorted(range(len(features)), key=lambda i: sum(v is None for v in filas[i].values()))      # estable
    primero = orden[0]
    texto = set()
    for nuevo in mapa.values():
        tipos = {type(r[nuevo]) for r in filas if r[nuevo] is not None}
        if not tipos or tipos == {str}:
            texto.add(nuevo)                                   # texto (o todo nulo): los nulos pasan a ''
        elif tipos <= {int, float}:
            if filas[primero][nuevo] is None:
                texto.add(nuevo)                               # el esquema sale de la primera entidad: si ahi es nulo, mejor texto
            elif tipos == {int, float}:
                for r in filas:
                    if r[nuevo] is not None:
                        r[nuevo] = float(r[nuevo])
        else:
            texto.add(nuevo)                                   # tipos mezclados
    for r in filas:
        for nuevo in texto:
            v = r[nuevo]
            r[nuevo] = "" if v is None else (v if isinstance(v, str) else str(v))
    orden_final = [primero] + [i for i in range(len(features)) if i != primero]
    out = [{"type": "Feature", "geometry": features[i].get("geometry"), "properties": filas[i]} for i in orden_final]
    return out, mapa


def escribir_geojson(ruta, features):
    with open(ruta, "w", encoding="utf-8") as fh:
        json.dump({"type": "FeatureCollection", "features": features}, fh, ensure_ascii=False)
    return ruta


def parse_k(texto):
    """'clay=0.06; sand=21' (o una por linea) -> {'clay': 0.06, 'sand': 21.0}. Acepta coma decimal."""
    out = {}
    for parte in re.split(r"[;\n]+", str(texto or "")):
        parte = parte.strip()
        if not parte:
            continue
        if "=" not in parte:
            raise EntradaError("Tabla K: '%s' no tiene el formato clase=valor (p. ej. clay=0.06)." % parte)
        clase, valor = parte.split("=", 1)
        try:
            out[clase.strip()] = float(valor.strip().replace(",", "."))
        except ValueError:
            raise EntradaError("Tabla K: el valor de '%s' no es un numero." % clase.strip())
    return out


def parse_rangos(texto):
    """'2:Baja; 5:Media; :Alta' -> [{'max': 2.0, 'etiqueta': 'Baja'}, ..., {'max': None, 'etiqueta': 'Alta'}] (limite superior en cm/h)."""
    out = []
    for parte in re.split(r"[;\n]+", str(texto or "")):
        parte = parte.strip()
        if not parte:
            continue
        if ":" not in parte:
            raise EntradaError("Rangos K: '%s' no tiene el formato limite:etiqueta (p. ej. 2:Baja)." % parte)
        limite, etiqueta = parte.split(":", 1)
        limite = limite.strip().replace(",", ".")
        try:
            mx = float(limite) if limite else None
        except ValueError:
            raise EntradaError("Rangos K: el limite '%s' no es un numero." % limite)
        out.append({"max": mx, "etiqueta": etiqueta.strip()})
    return out


def region_de_valor(valor):
    """Valor de un parametro Extent (objeto con XMin.. o texto 'xmin ymin xmax ymax') -> (xmin, ymin, xmax, ymax) o None."""
    if valor in (None, ""):
        return None
    if all(hasattr(valor, a) for a in ("XMin", "YMin", "XMax", "YMax")):
        return float(valor.XMin), float(valor.YMin), float(valor.XMax), float(valor.YMax)
    partes = re.findall(r"-?\d+(?:[.,]\d+)?", str(valor))
    if len(partes) < 4:
        raise EntradaError("No pude leer la region: usa una extension (oeste, sur, este, norte).")
    return tuple(float(p.replace(",", ".")) for p in partes[:4])
