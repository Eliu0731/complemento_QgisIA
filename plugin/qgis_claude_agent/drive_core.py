"""Carpeta de Google Drive del usuario (v0.7.13): logica pura, sin QGIS.

Lee carpetas compartidas como "cualquier persona con el enlace", sin iniciar sesion y sin claves, con dos direcciones de
Drive que NO son una API oficial (Google puede cambiarlas):
- la vista incrustada de una carpeta (drive.google.com/embeddedfolderview?id=...), para listar;
- la descarga directa (drive.usercontent.google.com/download?id=...), que da tamano y fecha con una peticion de un byte.

El enlace de la carpeta no va en el codigo: lo fija cada usuario y se guarda en los ajustes de QGIS de su equipo.
"""
import hashlib
import html
import os
import re
import unicodedata
import zipfile
from urllib.parse import parse_qs, urlparse

TOOL = "drive"
LIST_URL = "https://drive.google.com/embeddedfolderview?id=%s"
DOWNLOAD_URL = "https://drive.usercontent.google.com/download?id=%s&export=download&confirm=t"
FOLDER_URL = "https://drive.google.com/drive/folders/%s"
HOSTS = ("drive.google.com", "drive.usercontent.google.com")
GROUP = "Drive"
MAX_CARPETAS = 30          # carpetas que se recorren como maximo
MAX_PROFUNDIDAD = 3        # subniveles bajo la carpeta fijada
MAX_CAPAS = 12             # capas que se cargan de una vez
MAX_ARCHIVOS = 60          # archivos que se descargan de una vez
SIN_ANTIVIRUS_MB = 100     # por encima de esto Google no analiza el archivo

VECTOR = (".gpkg", ".geojson", ".kml", ".kmz", ".gml", ".fgb", ".csv")
RASTER = (".tif", ".tiff", ".img", ".asc", ".jp2", ".jpg", ".jpeg", ".png", ".bmp")      # sin .vrt: puede apuntar fuera
SHP_SIDE = (".shx", ".dbf", ".prj", ".cpg", ".qix", ".sbn", ".sbx", ".qpj")
WORLD = (".tfw", ".tifw", ".jgw", ".jpgw", ".pgw", ".pngw", ".bpw", ".bmpw", ".wld")
GRID_EXT = (".adf", ".xml", ".prj", ".aux")
CONTENEDORES = (".gpkg", ".kml", ".kmz", ".gml")       # pueden traer varias capas
IGNORAR = re.compile(r"(\.lock$|^thumbs\.db$|^desktop\.ini$|^\.|^~)", re.I)


class DriveError(Exception):
    pass


_ID = re.compile(r"[A-Za-z0-9_-]{15,100}")


def id_carpeta(valor):
    """ID de la carpeta a partir de un enlace de Drive (o del propio ID)."""
    s = str(valor or "").strip()
    if not s:
        raise DriveError("Falta el enlace de la carpeta de Drive.")
    if "/" in s or ":" in s:
        p = urlparse(s)
        if p.scheme != "https" or (p.hostname or "").lower() != "drive.google.com":
            raise DriveError("El enlace debe ser de una carpeta de https://drive.google.com.")
        m = re.search(r"/folders/([A-Za-z0-9_-]+)", p.path)
        s = m.group(1) if m else (parse_qs(p.query).get("id") or [""])[0]
    if not _ID.fullmatch(s):
        raise DriveError("No reconozco un ID de carpeta en ese enlace (debe ser como https://drive.google.com/drive/folders/...).")
    return s


def leer_carpeta(texto):
    """HTML de embeddedfolderview -> (titulo, [{id, nombre, carpeta, nativo, modificado}])."""
    if "flip-" not in texto:
        raise DriveError("Drive no devolvio la lista de la carpeta: comprueba que este compartida como 'Cualquier persona con el enlace' (Lector).")
    titulo = re.search(r"<title>(.*?)</title>", texto, re.S)
    entradas = []
    for trozo in texto.split('<div class="flip-entry" id="entry-')[1:]:
        ident = re.match(r"([A-Za-z0-9_-]+)", trozo)
        href = re.search(r'<a href="([^"]+)"', trozo)
        nombre = re.search(r'<div class="flip-entry-title">(.*?)</div>', trozo, re.S)
        if not (ident and href and nombre):
            continue
        enlace = html.unescape(href.group(1))
        fecha = re.search(r'<div class="flip-entry-last-modified"><div>(.*?)</div>', trozo, re.S)
        carpeta = "/folders/" in enlace
        entradas.append({"id": ident.group(1), "nombre": html.unescape(nombre.group(1)).strip(), "carpeta": carpeta,
                         "nativo": not carpeta and "/file/d/" not in enlace,      # Docs, Hojas, etc.: no se descargan asi
                         "modificado": html.unescape(fecha.group(1)).strip() if fecha else ""})
    return (html.unescape(titulo.group(1)).strip() if titulo else ""), entradas


def plano(texto):
    """Minusculas, sin tildes y con _ - como espacios, para comparar nombres."""
    s = "".join(c for c in unicodedata.normalize("NFKD", str(texto or "").lower()) if not unicodedata.combining(c))
    return " ".join(re.sub(r"[_\-]+", " ", s).split())


def nombre_seguro(nombre):
    """Nombre de archivo valido en Windows y Linux, conservando espacios y tildes (los acompanantes de un .shp deben coincidir)."""
    s = re.sub(r'[<>:"/\\|?*\x00-\x1f]+', "_", str(nombre or "")).strip().rstrip(". ").lstrip(".")
    if not s:
        raise DriveError("Nombre de archivo no valido en la carpeta de Drive: %r." % nombre)
    if len(s) > 150:
        raise DriveError("Nombre de archivo demasiado largo en la carpeta de Drive: %s..." % s[:60])
    if re.fullmatch(r"(con|prn|aux|nul|com\d|lpt\d)", s.split(".")[0], re.I):
        s = "_" + s
    return s


def agrupar(entradas, nombre_de_carpeta):
    """Archivos de UNA carpeta -> (datos cargables, nombres de los demas archivos).

    Cada dato: {nombre, tipo, principal, archivos}. Los acompanantes de un shapefile o de una imagen van juntos y una
    carpeta con una rejilla de Esri (hdr.adf + w001001.adf) cuenta como un solo raster.
    """
    ficheros = [e for e in entradas if not e["carpeta"] and not e["nativo"] and not IGNORAR.search(e["nombre"])]
    por_nombre = {e["nombre"].lower(): e for e in ficheros}
    usados, datos = set(), []

    def anadir(nombre, tipo, principal, archivos):
        usados.update(a["id"] for a in archivos)
        datos.append({"nombre": nombre, "tipo": tipo, "principal": principal, "archivos": archivos})

    if "hdr.adf" in por_nombre and any(re.fullmatch(r"w\d{6}\.adf", n) for n in por_nombre):
        rejilla = [e for n, e in por_nombre.items() if n.endswith(GRID_EXT)]
        anadir(nombre_de_carpeta, "rejilla_esri", por_nombre["hdr.adf"], rejilla)
    for e in ficheros:
        if e["id"] in usados:
            continue
        n = e["nombre"].lower()
        tronco, ext = os.path.splitext(n)
        if ext == ".shp":
            lados = [tronco + s for s in SHP_SIDE] + [n + ".xml"]
            anadir(e["nombre"], "shapefile", e, [e] + [por_nombre[x] for x in lados if x in por_nombre])
        elif ext in RASTER:
            lados = [tronco + s for s in WORLD + (".prj",)] + [n + s for s in (".aux.xml", ".ovr", ".xml")]
            anadir(e["nombre"], "raster", e, [e] + [por_nombre[x] for x in lados if x in por_nombre])
        elif ext in VECTOR:
            anadir(e["nombre"], "vector", e, [e])
        elif ext == ".zip":
            anadir(e["nombre"], "zip", e, [e])
    datos.sort(key=lambda d: plano(d["nombre"]))
    return datos, sorted(e["nombre"] for e in ficheros if e["id"] not in usados)


def indice(arbol):
    """arbol = [{ruta: [..], titulo, entradas}] -> todos los datos, cada uno con su 'ruta' (texto, '' = carpeta fijada)."""
    out = []
    for nodo in arbol:
        nombre = nodo["ruta"][-1] if nodo["ruta"] else (nodo.get("titulo") or "carpeta").strip()
        for d in agrupar(nodo["entradas"], nombre)[0]:
            d["ruta"] = "/".join(nodo["ruta"])
            out.append(d)
    return out


def en_subcarpeta(datos, subcarpeta):
    """Filtra por subcarpeta (nombre o parte, sin tildes), incluyendo lo que cuelga de ella."""
    if not str(subcarpeta or "").strip():
        return datos
    q = plano(subcarpeta.strip("/ "))
    return [d for d in datos if q in plano(d["ruta"])]


def buscar(datos, consulta):
    """Datos que corresponden a 'consulta': nombre exacto, nombre sin extension o todas las palabras en ruta/nombre."""
    q = plano(consulta)
    if not q:
        return []
    for criterio in (lambda d: q in (plano(d["nombre"]), plano((d["ruta"] + "/" + d["nombre"]).lstrip("/"))),
                     lambda d: q == plano(os.path.splitext(d["nombre"])[0]),
                     lambda d: all(w in plano(d["ruta"] + " " + d["nombre"]) for w in q.split())):
        hallados = [d for d in datos if criterio(d)]
        if hallados:
            return hallados
    return []


def tamano_de(content_range):
    """'bytes 0-0/139264' -> 139264 (None si no viene)."""
    m = re.match(r"\s*bytes\s+[^/]+/(\d+)\s*$", str(content_range or ""))
    return int(m.group(1)) if m else None


def es_pagina_html(cabecera):
    ini = (cabecera or b"")[:200].lstrip().lower()
    return ini.startswith((b"<!doctype html", b"<html"))


def version(archivos):
    """Huella de la version en Drive de un dato (ids, tamanos y fechas)."""
    base = "|".join(sorted("%s:%s:%s" % (a["id"], a.get("bytes"), a.get("fecha")) for a in archivos))
    return hashlib.sha1(base.encode("utf-8")).hexdigest()[:10]


def clave(dato):
    """Nombre corto de carpeta local para un dato (evita rutas demasiado largas en Windows)."""
    completo = (dato["ruta"] + "/" + dato["nombre"]).lstrip("/")
    legible = re.sub(r"[^\w\-]+", "_", dato["nombre"]).strip("_")[:32]
    return "%s_%s" % (legible or "dato", hashlib.sha1(completo.encode("utf-8")).hexdigest()[:6])


def legible(n):
    if n is None:
        return "?"
    for unidad, div in (("GB", 1e9), ("MB", 1e6), ("KB", 1e3)):
        if n >= div:
            return "%.1f %s" % (n / div, unidad)
    return "%d bytes" % n


def extraer_zip(zip_path, destino, max_bytes=2_000_000_000):
    """Extrae solo archivos de datos GIS, sin salirse de 'destino'. -> (rutas extraidas, nombres omitidos)."""
    permitidas = VECTOR + RASTER + SHP_SIDE + WORLD + (".shp", ".adf", ".ovr", ".aux", ".xml")
    extraidos, omitidos, total = [], [], 0
    raiz = os.path.realpath(destino)
    try:
        with zipfile.ZipFile(zip_path) as zf:
            for info in zf.infolist():
                if info.is_dir():
                    continue
                if not info.filename.lower().endswith(permitidas):
                    omitidos.append(info.filename)
                    continue
                final = os.path.realpath(os.path.join(destino, info.filename))
                if not final.startswith(raiz + os.sep):
                    raise DriveError("Ruta peligrosa dentro del ZIP: %s." % info.filename)
                total += info.file_size
                if total > max_bytes:
                    raise DriveError("El ZIP descomprimido superaria %s." % legible(max_bytes))
                os.makedirs(os.path.dirname(final), exist_ok=True)
                with zf.open(info) as src, open(final, "wb") as dst:
                    while True:
                        trozo = src.read(1 << 20)
                        if not trozo:
                            break
                        dst.write(trozo)
                extraidos.append(final)
    except (zipfile.BadZipFile, RuntimeError, NotImplementedError) as exc:
        raise DriveError("No se pudo abrir el ZIP (%s)." % exc)
    return extraidos, omitidos


SCHEMA = {
    "name": TOOL,
    "description": (
        "Carpeta de Google Drive del usuario, fijada en los ajustes del complemento: sus capas propias (limites, rios, vias, "
        "geologia, capacidad productiva, etc.). 'listar' dice que hay (y en que subcarpetas); 'cargar' baja lo pedido (pide "
        "confirmacion con nombres y tamanos; si ya hay copia local de esa version no vuelve a bajar) y lo abre como capas en el "
        "grupo Claude; 'fijar' guarda otro enlace de carpeta (pide confirmacion); 'estado' dice si hay carpeta fijada. Usala "
        "cuando el usuario hable de 'mis capas', 'las de Drive' o una capa suya que no este en el proyecto. No pidas el enlace "
        "si ya hay carpeta fijada. Solo lee carpetas compartidas por enlace y no puede subir ni modificar nada en Drive."
    ),
    "input_schema": {
        "type": "object",
        "properties": {
            "action": {"type": "string", "enum": ["listar", "cargar", "fijar", "estado"]},
            "archivo": {"type": "array", "items": {"type": "string"},
                        "description": "cargar: nombres tal como salen en listar (p. ej. ['capacidad productiva.gpkg'] o ['usos']); basta parte del nombre si es unico"},
            "subcarpeta": {"type": "string", "description": "listar/cargar: limitar a una subcarpeta (nombre o parte)"},
            "texto": {"type": "string", "description": "listar: mostrar solo lo que contenga estas palabras, en cualquier subcarpeta"},
            "capa": {"type": "string", "description": "cargar: si el archivo trae varias capas (GeoPackage, KML), cargar solo las que contengan este texto"},
            "con_estilo": {"type": "boolean", "description": "cargar: aplicar el estilo guardado dentro del GeoPackage (por defecto no)"},
            "actualizar": {"type": "boolean", "description": "cargar: volver a descargar aunque haya copia local (la copia anterior no se toca)"},
            "carpeta": {"type": "string", "description": "fijar: enlace de la carpeta de Drive que ha dado el usuario en el chat"},
            "reason": {"type": "string", "description": "Motivo, que se muestra al pedir confirmacion"},
        },
        "required": ["action"],
    },
}
