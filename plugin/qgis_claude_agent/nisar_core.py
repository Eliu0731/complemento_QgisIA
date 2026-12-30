"""NISAR (radar de banda L de NASA/ISRO) sin QGIS ni RustGIS: busqueda en ASF, acceso con Earthdata, recorte por ventanas
de GCOV (retrodispersion) y SME2 (humedad del suelo) y vista rapida de NASA GIBS.

Lo usan el complemento de QGIS (nisar.py, lee con GDAL) y el de RustGIS (rd/nisar.py, lee con h5py).

Datos verificados el 2026-12-30:
- Busqueda publica: https://api.daac.asf.alaska.edu/services/search/param (dataset=NISAR, processingLevel=GCOV|SME2, dataMaturity).
- Archivos HDF5 en nisar.asf.earthdatacloud.nasa.gov. Con un token de Earthdata el servidor responde con una redireccion a un
  enlace firmado que dura ~1 h y se lee sin credenciales, por trozos (HTTP Range): no hace falta bajar el archivo entero.
- GCOV: /science/LSAR/GCOV/grids/frequencyA/{HHHH,HVHV,mask,xCoordinates,yCoordinates,projection}; potencia lineal; UTM.
- SME2: /science/LSAR/SME2/grids/{soilMoisture,soilMoistureUncertainty,retrievalQualityFlag,...}; EPSG:6933; 200 m; -9999 = sin dato.
"""
import contextlib
import io
import json
import math
import re
import urllib.error
import urllib.request
from collections import OrderedDict
from urllib.parse import urlencode, urlparse

SEARCH_URL = "https://api.daac.asf.alaska.edu/services/search/param"
DATA_HOST = "nisar.asf.earthdatacloud.nasa.gov"
DATA_DOMAIN = ".asf.earthdatacloud.nasa.gov"
UA = "RD-Datos-NISAR/1.0"
NODATA = -9999.0
MIB = 1024 * 1024

PRODUCTOS = {
    "humedad": {"nivel": "SME2", "titulo": "humedad del suelo (SME2, 200 m)", "bloque": 2 * MIB, "raiz": "/science/LSAR/SME2/grids"},
    "retrodispersion": {"nivel": "GCOV", "titulo": "retrodispersion (GCOV)", "bloque": 4 * MIB, "raiz": "/science/LSAR/GCOV/grids/frequencyA"},
}
_ALIAS = {"sme2": "humedad", "soil_moisture": "humedad", "humedad_suelo": "humedad", "gcov": "retrodispersion", "backscatter": "retrodispersion"}
MADUREZ = {"validado": "VALIDATED", "provisional": "PROVISIONAL", "beta": "BETA"}
_ORDEN_MADUREZ = {"validado": 0, "provisional": 1, "beta": 2}
POLARIZACIONES = {"HH": "HHHH", "HV": "HVHV", "VV": "VVVV", "VH": "VHVH"}
CITA = "NISAR (NASA-ISRO SAR), productos de banda L de NASA/JPL distribuidos por ASF DAAC."
AVISO_SME2 = "La humedad del suelo de NISAR (SME2) es PROVISIONAL (sin validar): usala como indicio, no como medida de campo."
SIN_SESION = ("Earthdata no acepto el token (falta, caduco o la cuenta aun no ha autorizado la descarga). Genera o renueva tu sesion y, "
              "la primera vez, descarga un archivo cualquiera desde https://search.asf.alaska.edu con tu cuenta para aceptar las condiciones.")

GIBS_CAPA = "NISAR_L2_Geocoded_Polarimetric_Covariance"
GIBS_PLANTILLA = "https://gibs.earthdata.nasa.gov/wmts/epsg3857/best/" + GIBS_CAPA + "/default/%s/GoogleMapsCompatible_Level13/{z}/{y}/{x}.png"
GIBS_ZMAX = 13
GIBS_NOTA = "Imagen de vista rapida (color falso) de NASA GIBS: sirve para mirar, no para medir. Cada fecha solo tiene las pasadas de ese dia."


class NisarError(ValueError):
    pass


def producto(nombre):
    clave = str(nombre or "").strip().lower().replace(" ", "_").replace("ó", "o")
    clave = _ALIAS.get(clave, clave)
    if clave not in PRODUCTOS:
        raise NisarError("El producto debe ser 'humedad' (SME2) o 'retrodispersion' (GCOV).")
    return clave


def fecha(texto, nombre="fecha"):
    t = str(texto or "").strip()
    if not t:
        return ""
    if not re.fullmatch(r"20\d\d-(0[1-9]|1[0-2])-(0[1-9]|[12]\d|3[01])", t):
        raise NisarError("'%s' debe ser AAAA-MM-DD." % nombre)
    return t


def caja(bbox):
    """[oeste, sur, este, norte] en grados, validado."""
    try:
        o, s, e, n = [float(v) for v in bbox]
    except (TypeError, ValueError):
        raise NisarError("La zona debe ser [oeste, sur, este, norte] en grados.")
    if not (-180 <= o < e <= 180 and -90 <= s < n <= 90):
        raise NisarError("Zona fuera de rango o invertida (oeste, sur, este, norte).")
    return [o, s, e, n]


# ================================================================ busqueda
def params_busqueda(prod, bbox=None, inicio="", fin="", madurez="", maximo=250, escena=""):
    if str(prod).strip().lower() == "ambos":
        nivel = ",".join(v["nivel"] for v in PRODUCTOS.values())
    else:
        nivel = PRODUCTOS[producto(prod)]["nivel"]
    params = {"dataset": "NISAR", "processingLevel": nivel, "output": "geojson"}
    if escena:                                            # ASF responde HTTP 400 si se pide maxResults junto con una escena
        if not re.fullmatch(r"NISAR_[A-Za-z0-9_]{20,200}", escena):
            raise NisarError("El nombre de escena no es valido (cópialo de la busqueda).")
        params["granule_list"] = escena
        return params
    params["maxResults"] = str(max(1, min(int(maximo), 500)))
    params["bbox"] = ",".join("%.6f" % v for v in caja(bbox))
    inicio, fin = fecha(inicio, "inicio"), fecha(fin, "fin")
    if inicio and fin and inicio > fin:
        raise NisarError("La fecha inicial es posterior a la final.")
    if inicio:
        params["start"] = inicio + "T00:00:00Z"
    if fin:
        params["end"] = fin + "T23:59:59Z"
    madurez = str(madurez or "").strip().lower()
    if madurez and madurez != "cualquiera":
        if madurez not in MADUREZ:
            raise NisarError("madurez debe ser validado, provisional, beta o cualquiera.")
        params["dataMaturity"] = MADUREZ[madurez]
    return params


def url_busqueda(params):
    return SEARCH_URL + "?" + urlencode(params)


def _anillos(geom):
    if not isinstance(geom, dict):
        return []
    if geom.get("type") == "Polygon":
        return [geom["coordinates"][0]] if geom.get("coordinates") else []
    if geom.get("type") == "MultiPolygon":
        return [p[0] for p in geom.get("coordinates") or [] if p]
    return []


def _recortar(anillo, o, s, e, n):
    """Sutherland-Hodgman: recorta un anillo contra el rectangulo."""
    puntos = [(float(p[0]), float(p[1])) for p in anillo]
    if len(puntos) > 1 and puntos[0] == puntos[-1]:
        puntos = puntos[:-1]
    for eje, limite, mayor in ((0, o, True), (0, e, False), (1, s, True), (1, n, False)):
        if not puntos:
            break
        dentro = (lambda p: p[eje] >= limite) if mayor else (lambda p: p[eje] <= limite)
        salida = []
        for i, actual in enumerate(puntos):
            previo = puntos[i - 1]
            if dentro(actual) != dentro(previo):
                t = (limite - previo[eje]) / (actual[eje] - previo[eje])
                salida.append((previo[0] + t * (actual[0] - previo[0]), previo[1] + t * (actual[1] - previo[1])))
            if dentro(actual):
                salida.append(actual)
        puntos = salida
    return puntos


def cobertura(anillos, bbox):
    """Fraccion (0-1) de la zona que cae dentro de la huella (aproximada, en grados)."""
    o, s, e, n = bbox
    area = 0.0
    for anillo in anillos:
        p = _recortar(anillo, o, s, e, n)
        if len(p) >= 3:
            area += abs(sum(p[i - 1][0] * p[i][1] - p[i][0] * p[i - 1][1] for i in range(len(p)))) / 2.0
    return min(1.0, area / ((e - o) * (n - s)))


def escenas(datos, bbox=None):
    """Convierte la respuesta GeoJSON de ASF en una lista ordenada (la mas reciente primero), sin reprocesados repetidos."""
    if not isinstance(datos, dict) or "features" not in datos:
        detalle = datos.get("error") if isinstance(datos, dict) else datos
        raise NisarError("ASF rechazo la busqueda: " + str(detalle)[:300])
    mejores = {}
    for f in datos.get("features") or []:
        pr = f.get("properties") or {}
        nombre, url = pr.get("sceneName") or "", pr.get("url") or ""
        if not nombre or not url:
            continue
        archivo = pr.get("fileName") or url.rsplit("/", 1)[-1]
        peso = pr.get("bytes")
        if isinstance(peso, dict):
            peso = (peso.get(archivo) or {}).get("bytes")
        coleccion = str(pr.get("collectionName") or "")
        madurez = "beta" if "BETA" in coleccion else ("provisional" if "PROVISIONAL" in coleccion else "validado")
        inicio = str(pr.get("startTime") or "")
        anillos = _anillos(f.get("geometry"))
        e = {
            "escena": nombre, "fecha": inicio[:10], "hora_utc": inicio[11:19], "producto": pr.get("processingLevel"), "madurez": madurez,
            "mb": round(float(peso) / 1e6, 1) if peso else None, "paso": str(pr.get("flightDirection") or "")[:3].lower(),
            "orbita": pr.get("pathNumber"), "marco": pr.get("frameNumber"), "polarizacion": "+".join(pr.get("mainBandPolarization") or []),
            "marco_completo": pr.get("frameCoverage"), "url": url, "procesado": str(pr.get("processingDate") or ""), "anillos": anillos,
        }
        if bbox is not None:
            e["cubre_pct"] = round(100.0 * cobertura(anillos, bbox), 1)
        # Misma adquisicion reprocesada (cambian CRID y contador): se queda la de mayor madurez y mas reciente.
        partes = nombre.split("_")
        clave = tuple(partes[3:13]) if len(partes) >= 14 else (nombre,)
        previa = mejores.get(clave)
        if previa is None or (_ORDEN_MADUREZ[madurez], _invertir(e["procesado"])) < (_ORDEN_MADUREZ[previa["madurez"]], _invertir(previa["procesado"])):
            mejores[clave] = e
    lista = sorted(mejores.values(), key=lambda e: (e["fecha"], e["hora_utc"], e.get("cubre_pct") or 0, e["escena"]), reverse=True)
    return lista


def _invertir(texto):
    """Clave para que una fecha ISO mas reciente ordene antes."""
    return tuple(-ord(c) for c in texto)


def elegir(lista, dia=""):
    """La escena que mejor sirve: la mas reciente que cubra casi toda la zona; si ninguna, la que mas cubra."""
    dia = fecha(dia)
    candidatas = [e for e in lista if not dia or e["fecha"] == dia]
    if not candidatas:
        fechas = sorted({e["fecha"] for e in lista}, reverse=True)[:8]
        raise NisarError("No hay escenas NISAR para esa zona%s.%s" % ((" el " + dia) if dia else "", (" Fechas con datos: " + ", ".join(fechas)) if fechas else " Amplia las fechas."))
    completas = [e for e in candidatas if e.get("cubre_pct", 100) >= 99]
    if completas:
        return max(completas, key=lambda e: (e["fecha"], -_ORDEN_MADUREZ[e["madurez"]], e["procesado"]))
    mejor = max(candidatas, key=lambda e: (e.get("cubre_pct", 0), e["fecha"], -_ORDEN_MADUREZ[e["madurez"]]))
    if not mejor.get("cubre_pct", 100):
        raise NisarError("Las escenas encontradas no cubren la zona.")
    return mejor


def huellas(lista):
    """FeatureCollection de las huellas, sin la URL firmada ni listas internas."""
    fc = {"type": "FeatureCollection", "features": []}
    for e in lista:
        if not e["anillos"]:
            continue
        geom = {"type": "Polygon", "coordinates": [e["anillos"][0]]} if len(e["anillos"]) == 1 else {"type": "MultiPolygon", "coordinates": [[a] for a in e["anillos"]]}
        fc["features"].append({"type": "Feature", "geometry": geom, "properties": {k: v for k, v in e.items() if k not in ("anillos", "procesado")}})
    return fc


def filas(lista, limite=25):
    claves = ("fecha", "hora_utc", "madurez", "cubre_pct", "mb", "paso", "orbita", "marco", "polarizacion", "escena")
    return [{k: e[k] for k in claves if e.get(k) not in (None, "")} for e in lista[:limite]]


# ================================================================ acceso con Earthdata
def es_url_datos(url):
    try:
        u = urlparse(str(url))
    except ValueError:
        return False
    host = (u.hostname or "").lower()
    return u.scheme == "https" and not u.username and not u.password and (host == DATA_HOST or host.endswith(DATA_DOMAIN))


def redactar(texto, token=""):
    """Quita el token y la firma de los enlaces temporales de cualquier mensaje."""
    t = str(texto)
    if token:
        t = t.replace(token, "***")
    t = re.sub(r"(https?://[^\s?\"']+)\?[^\s\"']+", r"\1?***", t)
    return re.sub(r"(?i)bearer\s+[\w\-.~+/=]+", "Bearer ***", t)


class _SinRedireccion(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def url_firmada(url, token, abrir=None, timeout=60):
    """Enlace temporal (sin credenciales) al archivo. El token solo se envia al servidor de datos de ASF y nunca se reenvia."""
    if not es_url_datos(url):
        raise NisarError("La URL no es un archivo de NISAR en ASF: no se envia el token a otros sitios.")
    if not token:
        raise NisarError(SIN_SESION)
    abrir = abrir or urllib.request.build_opener(_SinRedireccion).open
    peticion = urllib.request.Request(url, headers={"Authorization": "Bearer " + token, "User-Agent": UA})
    try:
        respuesta = abrir(peticion, timeout=timeout)
    except urllib.error.HTTPError as exc:
        destino = (exc.headers.get("Location") or "") if exc.headers else ""
        if exc.code in (301, 302, 303, 307, 308) and destino:
            host = (urlparse(destino).hostname or "").lower()
            if not destino.startswith("https://") or not host or "urs.earthdata" in host:
                raise NisarError(SIN_SESION)
            return destino
        if exc.code in (401, 403):
            raise NisarError(SIN_SESION + " (HTTP %d)" % exc.code)
        raise NisarError("ASF respondio HTTP %d al pedir el archivo." % exc.code)
    except urllib.error.URLError as exc:
        raise NisarError("No se pudo conectar con ASF: " + redactar(exc.reason, token)[:200])
    codigo = getattr(respuesta, "status", None)
    try:
        respuesta.close()
    except Exception:  # noqa: BLE001
        pass
    raise NisarError("ASF no devolvio el enlace temporal esperado (HTTP %s)." % codigo)


class LectorRemoto(io.RawIOBase):
    """Archivo de solo lectura sobre HTTP Range con cache de bloques, para abrir un HDF5 remoto con h5py."""

    def __init__(self, url, bloque=4 * MIB, max_mb=1500, abrir=None, max_bloques=64, timeout=120):
        super().__init__()
        self._url, self._bloque, self._max = url, int(bloque), int(max_mb * MIB)
        self._abrir, self._timeout, self._maxb = abrir or urllib.request.urlopen, timeout, max_bloques
        self._cache, self._pos, self._tam = OrderedDict(), 0, None
        self.bajado = 0
        self._pedir(0, 0)

    def _pedir(self, primero, ultimo):
        """Descarga los bloques [primero, ultimo] en una sola peticion y los guarda."""
        ini = primero * self._bloque
        fin = (ultimo + 1) * self._bloque - 1
        if self._tam is not None:
            fin = min(fin, self._tam - 1)
        if self.bajado + (fin - ini + 1) > self._max:
            raise NisarError("La lectura supera el limite de %d MB: acota la zona o sube el limite." % (self._max // MIB))
        peticion = urllib.request.Request(self._url, headers={"Range": "bytes=%d-%d" % (ini, fin), "User-Agent": UA})
        try:
            with self._abrir(peticion, timeout=self._timeout) as r:
                if getattr(r, "status", 206) != 206:
                    raise NisarError("El servidor no admite lectura por partes.")
                datos = r.read()
                rango = r.headers.get("Content-Range") or ""
        except urllib.error.HTTPError as exc:
            raise NisarError("No se pudo leer el archivo (HTTP %d). El enlace temporal dura 1 hora: vuelve a intentarlo." % exc.code)
        except urllib.error.URLError as exc:
            raise NisarError("No se pudo leer el archivo: " + redactar(exc.reason)[:200])
        if self._tam is None:
            total = rango.rsplit("/", 1)[-1]
            if not total.isdigit():
                raise NisarError("El servidor no indico el tamano del archivo.")
            self._tam = int(total)
        self.bajado += len(datos)
        for i in range(primero, ultimo + 1):
            trozo = datos[(i - primero) * self._bloque:(i - primero + 1) * self._bloque]
            if trozo:
                self._cache[i] = trozo
                self._cache.move_to_end(i)

    def readable(self):
        return True

    def seekable(self):
        return True

    def seek(self, desplazamiento, desde=0):
        base = 0 if desde == 0 else (self._pos if desde == 1 else self._tam)
        self._pos = max(0, base + desplazamiento)
        return self._pos

    def tell(self):
        return self._pos

    def readinto(self, destino):
        vista = memoryview(destino).cast("B")
        n = max(0, min(len(vista), self._tam - self._pos))
        if not n:
            return 0
        primero, ultimo = self._pos // self._bloque, (self._pos + n - 1) // self._bloque
        faltan = [i for i in range(primero, ultimo + 1) if i not in self._cache]
        while faltan:  # tramos contiguos en una sola peticion (como mucho 8 bloques)
            j = 1
            while j < len(faltan) and j < 8 and faltan[j] == faltan[0] + j:
                j += 1
            self._pedir(faltan[0], faltan[j - 1])
            faltan = faltan[j:]
        hecho = 0
        for i in range(primero, ultimo + 1):
            trozo = self._cache.get(i)
            if trozo is None:  # expulsado por una lectura muy grande
                self._pedir(i, i)
                trozo = self._cache[i]
            desde = self._pos + hecho - i * self._bloque
            parte = trozo[desde:desde + (n - hecho)]
            vista[hecho:hecho + len(parte)] = parte
            hecho += len(parte)
        while len(self._cache) > self._maxb:
            self._cache.popitem(last=False)
        self._pos += hecho
        return hecho


# ================================================================ rejilla y recorte
def ventana(xs, ys, limites):
    """Ventana de celdas que tocan `limites` (xmin, ymin, xmax, ymax en el CRS del archivo).

    -> (fila0, nfilas, col0, ncols, geotransform, voltear)
    """
    import numpy as np

    xs, ys = np.asarray(xs, dtype="float64"), np.asarray(ys, dtype="float64")
    if xs.ndim != 1 or ys.ndim != 1 or xs.size < 2 or ys.size < 2:
        raise NisarError("El archivo no trae coordenadas de rejilla en el formato esperado.")
    dx, dy = float(xs[1] - xs[0]), float(ys[1] - ys[0])
    mx, my = abs(dx) / 2.0, abs(dy) / 2.0
    xmin, ymin, xmax, ymax = limites
    cols = np.nonzero((xs + mx > xmin) & (xs - mx < xmax))[0]
    filas_ = np.nonzero((ys + my > ymin) & (ys - my < ymax))[0]
    if not cols.size or not filas_.size:
        raise NisarError("La escena elegida no cubre la zona pedida.")
    f0, nf, c0, nc = int(filas_[0]), int(filas_.size), int(cols[0]), int(cols.size)
    voltear = dy > 0
    arriba = float(ys[f0:f0 + nf].max()) + my
    gt = (float(xs[c0]) - mx, abs(dx), 0.0, arriba, 0.0, -abs(dy))
    return f0, nf, c0, nc, gt, voltear


def promediar(arreglo, factor):
    """Media por bloques factor x factor ignorando NaN (multilook en potencia lineal)."""
    import numpy as np

    if factor <= 1:
        return arreglo
    f, c = arreglo.shape
    nf, nc = math.ceil(f / factor), math.ceil(c / factor)
    lleno = np.full((nf * factor, nc * factor), np.nan, dtype="float32")
    lleno[:f, :c] = arreglo
    bloques = lleno.reshape(nf, factor, nc, factor)
    validos = np.isfinite(bloques)
    cuenta = validos.sum(axis=(1, 3))
    suma = np.where(validos, bloques, 0.0).sum(axis=(1, 3), dtype="float64")
    with np.errstate(invalid="ignore", divide="ignore"):
        media = np.where(cuenta > 0, suma / np.maximum(cuenta, 1), np.nan)
    return media.astype("float32")


def _resumen(nombre, a):
    import numpy as np

    ok = np.isfinite(a) & (a != NODATA)
    if not ok.any():
        return {"banda": nombre, "validos_pct": 0.0}
    v = a[ok].astype("float64")
    return {"banda": nombre, "validos_pct": round(100.0 * ok.sum() / a.size, 1), "min": round(float(v.min()), 4), "media": round(float(v.mean()), 4), "max": round(float(v.max()), 4)}


def _sin_nan(a):
    import numpy as np

    return np.where(np.isfinite(a), a, NODATA).astype("float32")


def procesar_gcov(potencias, mascara=None, unidades="db", factor=1):
    """potencias: {'HH': arreglo, 'HV': ...} en potencia lineal -> [(nombre, float32 con NODATA)]."""
    import numpy as np

    unidades = str(unidades or "db").lower()
    if unidades not in ("db", "lineal"):
        raise NisarError("unidades debe ser 'db' o 'lineal'.")
    bandas = []
    for pol, a in potencias.items():
        a = np.array(a, dtype="float32")
        a[~(a > 0)] = np.nan
        if mascara is not None:
            m = np.asarray(mascara)
            a[(m == 0) | (m == 255)] = np.nan
        a = promediar(a, factor)
        if unidades == "db":
            with np.errstate(invalid="ignore", divide="ignore"):
                a = 10.0 * np.log10(a)
        bandas.append(("%s_%s" % (pol, "dB" if unidades == "db" else "lineal"), a))
    nombres = [n for n, _ in bandas]
    if unidades == "db" and nombres[:2] == ["HH_dB", "HV_dB"]:
        bandas.append(("HH_menos_HV_dB", bandas[0][1] - bandas[1][1]))
    return [(n, _sin_nan(a)) for n, a in bandas]


def procesar_sme2(humedad, incertidumbre=None, calidad=None, solo_recomendados=True):
    """-> ([(nombre, float32 con NODATA)], avisos)."""
    import numpy as np

    h = np.array(humedad, dtype="float32")
    h[~((h >= 0) & (h <= 1))] = np.nan
    total = int(np.isfinite(h).sum())
    avisos = []
    if calidad is not None:
        malo = (np.asarray(calidad).astype("int64") & 1) != 0
        no_recomendados = int((np.isfinite(h) & malo).sum())
        if solo_recomendados:
            h[malo] = np.nan
            if total and no_recomendados:
                avisos.append("Se descartaron %d%% de las celdas con dato por la marca de calidad del producto (incluir_no_recomendados=true para verlas)." % round(100.0 * no_recomendados / total))
        elif total and no_recomendados:
            avisos.append("Incluye celdas NO recomendadas por el producto (%d%% de las que tienen dato)." % round(100.0 * no_recomendados / total))
    bandas = [("humedad_m3m3", h)]
    if incertidumbre is not None:
        u = np.array(incertidumbre, dtype="float32")
        u[~(u >= 0) | ~np.isfinite(h)] = np.nan
        bandas.append(("incertidumbre_m3m3", u))
    return [(n, _sin_nan(a)) for n, a in bandas], avisos


class FuenteH5:
    """Lee un HDF5 (ruta o archivo abierto, p. ej. LectorRemoto) con h5py."""

    def __init__(self, origen):
        import h5py

        self.f = h5py.File(origen, "r")

    def existe(self, camino):
        return camino in self.f

    def todo(self, camino):
        return self.f[camino][()]

    def epsg(self, camino):
        import numpy as np

        d = self.f[camino]
        return int(np.ravel(d.attrs.get("epsg_code", d[()]))[0])

    def ventana(self, camino, f0, nf, c0, nc):
        return self.f[camino][f0:f0 + nf, c0:c0 + nc]

    def cerrar(self):
        self.f.close()


@contextlib.contextmanager
def config_gdal(gdal, bloque):
    """Ajustes de /vsicurl solo para este hilo y solo mientras dura la lectura."""
    ajustes = {"CPL_VSIL_CURL_CHUNK_SIZE": str(bloque), "CPL_VSIL_CURL_USE_HEAD": "NO", "GDAL_DISABLE_READDIR_ON_OPEN": "EMPTY_DIR",
               "GDAL_HTTP_TIMEOUT": "120", "GDAL_HTTP_MAX_RETRY": "2", "GDAL_HTTP_RETRY_DELAY": "2"}
    previos = {k: gdal.GetThreadLocalConfigOption(k) for k in ajustes}
    for clave, valor in ajustes.items():
        gdal.SetThreadLocalConfigOption(clave, valor)
    try:
        yield
    finally:
        for clave, valor in previos.items():
            gdal.SetThreadLocalConfigOption(clave, valor)


class FuenteGdal:
    """Lee un HDF5 con la API multidimensional de GDAL (la que trae QGIS), tambien por /vsicurl/."""

    def __init__(self, gdal, ruta):
        if gdal.GetDriverByName("HDF5") is None:
            raise NisarError("El GDAL de este QGIS no trae el controlador HDF5, necesario para leer NISAR. Actualiza QGIS (instalador oficial u OSGeo4W con gdal-hdf5).")
        try:
            self.ds = gdal.OpenEx(ruta, gdal.OF_MULTIDIM_RASTER, allowed_drivers=["HDF5"])
        except RuntimeError as exc:
            raise NisarError("GDAL no pudo abrir el archivo: " + redactar(exc)[:300])
        if self.ds is None:
            raise NisarError("GDAL no pudo abrir el archivo: " + redactar(gdal.GetLastErrorMsg())[:300])
        self.raiz = self.ds.GetRootGroup()

    def _md(self, camino):
        try:
            return self.raiz.OpenMDArrayFromFullname(camino)
        except RuntimeError:
            return None

    def existe(self, camino):
        return self._md(camino) is not None

    def todo(self, camino):
        return self._md(camino).ReadAsArray()

    def epsg(self, camino):
        import numpy as np

        md = self._md(camino)
        if md is None:
            raise NisarError("El archivo no indica su sistema de coordenadas.")
        atributo = md.GetAttribute("epsg_code")
        valor = atributo.Read() if atributo is not None else md.ReadAsArray()
        return int(np.ravel(valor)[0])

    def ventana(self, camino, f0, nf, c0, nc):
        a = self._md(camino).ReadAsArray(array_start_idx=[f0, c0], count=[nf, nc])
        if a is None:
            raise NisarError("No se pudo leer el archivo (el enlace temporal dura 1 hora: vuelve a intentarlo).")
        return a

    def cerrar(self):
        self.raiz = self.ds = None


def transformador_osr(osr):
    def transformar(bbox, epsg):
        origen, destino = osr.SpatialReference(), osr.SpatialReference()
        origen.ImportFromEPSG(4326)
        destino.ImportFromEPSG(int(epsg))
        for srs in (origen, destino):
            srs.SetAxisMappingStrategy(osr.OAMS_TRADITIONAL_GIS_ORDER)
        o, s, e, n = bbox
        return osr.CoordinateTransformation(origen, destino).TransformBounds(o, s, e, n, 21)

    return transformar


def escribir_gtiff(gdal, osr, destino, resultado):
    bandas = resultado["bandas"]
    filas_, cols = bandas[0][1].shape
    ds = gdal.GetDriverByName("GTiff").Create(destino, cols, filas_, len(bandas), gdal.GDT_Float32, ["COMPRESS=DEFLATE", "PREDICTOR=3", "TILED=YES"])
    if ds is None:
        raise NisarError("No se pudo crear el GeoTIFF en " + destino)
    ds.SetGeoTransform(resultado["gt"])
    srs = osr.SpatialReference()
    srs.ImportFromEPSG(resultado["epsg"])
    ds.SetProjection(srs.ExportToWkt())
    for i, (nombre, a) in enumerate(bandas, 1):
        banda = ds.GetRasterBand(i)
        banda.SetNoDataValue(NODATA)
        banda.SetDescription(nombre)
        banda.WriteArray(a)
    ds.FlushCache()
    ds = None


def opciones(args):
    """Valida las opciones de recorte comunes."""
    pols = args.get("polarizaciones") or ["HH", "HV"]
    if isinstance(pols, str):
        pols = re.split(r"[;,+\s]+", pols)
    pols = [p.strip().upper() for p in pols if str(p).strip()]
    if not pols or any(p not in POLARIZACIONES for p in pols):
        raise NisarError("polarizaciones debe ser una lista de HH, HV, VV o VH.")
    res = args.get("resolucion")
    try:
        res = float(res) if res not in (None, "") else None
    except (TypeError, ValueError):
        raise NisarError("resolucion debe ser un numero en metros.")
    if res is not None and not 0 < res <= 1000:
        raise NisarError("resolucion debe estar entre 1 y 1000 m.")
    unidades = str(args.get("unidades") or "db").strip().lower()
    if unidades not in ("db", "lineal"):
        raise NisarError("unidades debe ser 'db' o 'lineal'.")
    return {"polarizaciones": sorted(set(pols), key=("HH", "HV", "VV", "VH").index), "unidades": unidades, "resolucion": res,
            "solo_recomendados": not args.get("incluir_no_recomendados")}


def extraer(fuente, prod, bbox, transformar, opts, max_mb=600, progreso=None, cancelado=None):
    """Recorta la zona. transformar(bbox_wgs84, epsg) -> (xmin, ymin, xmax, ymax).

    -> {"bandas": [(nombre, array)], "gt", "epsg", "resolucion_m", "avisos", "resumen"}
    """
    prod = producto(prod)
    raiz = PRODUCTOS[prod]["raiz"]

    def paso(pct):
        if cancelado is not None and cancelado():
            raise NisarError("Cancelado.")
        if progreso is not None:
            progreso(pct)

    def camino(nombre):
        return raiz + "/" + nombre

    paso(5)
    eje_x, eje_y = camino("xCoordinates"), camino("yCoordinates")
    geografico = False
    if not fuente.existe(eje_x) and fuente.existe(camino("longitude")):
        eje_x, eje_y, geografico = camino("longitude"), camino("latitude"), True
    if not fuente.existe(eje_x):
        raise NisarError("El archivo no contiene la rejilla esperada (%s): puede ser otro producto o una version nueva del formato." % eje_x)
    epsg = 4326 if geografico else fuente.epsg(camino("projection"))
    limites = transformar(caja(bbox), epsg)
    f0, nf, c0, nc, gt, voltear = ventana(fuente.todo(eje_x), fuente.todo(eje_y), limites)

    avisos = []
    if prod == "humedad":
        variables = ["soilMoisture"]
        n_bandas = 2
    else:
        variables = [POLARIZACIONES[p] for p in opts["polarizaciones"] if fuente.existe(camino(POLARIZACIONES[p]))]
        faltan = [p for p in opts["polarizaciones"] if not fuente.existe(camino(POLARIZACIONES[p]))]
        if not variables:
            raise NisarError("La escena no tiene las polarizaciones pedidas (%s)." % ", ".join(faltan))
        if faltan:
            avisos.append("La escena no tiene %s." % ", ".join(faltan))
        n_bandas = len(variables) + 1
    mb = nf * nc * 4 * n_bandas / 1e6
    if mb > max_mb:
        raise NisarError("La zona ocuparia ~%d MB en memoria (%d x %d celdas), por encima del limite de %d MB. Acota la zona." % (mb, nc, nf, max_mb))

    def leer(nombre):
        a = fuente.ventana(camino(nombre), f0, nf, c0, nc)
        return a[::-1, :] if voltear else a

    factor = 1
    if prod == "humedad":
        h = leer("soilMoisture")
        paso(55)
        u = leer("soilMoistureUncertainty") if fuente.existe(camino("soilMoistureUncertainty")) else None
        q = leer("retrievalQualityFlag") if fuente.existe(camino("retrievalQualityFlag")) else None
        if q is None:
            avisos.append("El archivo no trae marca de calidad: no se pudo filtrar.")
        bandas, mas = procesar_sme2(h, u, q, opts["solo_recomendados"])
        avisos += mas
    else:
        potencias = {}
        inverso = {v: k for k, v in POLARIZACIONES.items()}
        for i, v in enumerate(variables):
            potencias[inverso[v]] = leer(v)
            paso(10 + int(70 * (i + 1) / len(variables)))
        m = leer("mask") if fuente.existe(camino("mask")) else None
        nativa = abs(gt[1])
        if opts["resolucion"] and opts["resolucion"] > nativa * 1.5:
            factor = int(round(opts["resolucion"] / nativa))
            avisos.append("Promediado de %g m a %g m en potencia lineal (reduce el ruido speckle)." % (nativa, nativa * factor))
        bandas = procesar_gcov(potencias, m, opts["unidades"], factor)
    paso(90)
    gt = (gt[0], gt[1] * factor, 0.0, gt[3], 0.0, gt[5] * factor)
    resumen = [_resumen(n, a) for n, a in bandas]
    if not any(r["validos_pct"] for r in resumen):
        raise NisarError("No hay ningun dato valido en la zona para esta escena (fuera de la franja, agua, ciudad o filtrado por calidad). Prueba otra fecha.")
    return {"bandas": bandas, "gt": gt, "epsg": epsg, "resolucion_m": round(abs(gt[1]), 3), "avisos": avisos, "resumen": resumen}


# ================================================================ NASA GIBS (vista rapida)
def gibs_url(dia):
    dia = fecha(dia)
    if not dia:
        raise NisarError("Falta la fecha (AAAA-MM-DD).")
    return GIBS_PLANTILLA % dia


def tesela(lon, lat, z):
    n = 2 ** z
    x = int((lon + 180.0) / 360.0 * n)
    r = math.radians(max(-85.0511, min(85.0511, lat)))
    y = int((1.0 - math.asinh(math.tan(r)) / math.pi) / 2.0 * n)
    return min(n - 1, max(0, x)), min(n - 1, max(0, y))


def gibs_hay_datos(dia, bbox, abrir=None, timeout=30):
    """True si GIBS tiene imagen (no una tesela vacia) en el centro o las esquinas de la zona."""
    abrir = abrir or urllib.request.urlopen
    o, s, e, n = caja(bbox)
    z = 8
    puntos = [((o + e) / 2, (s + n) / 2), (o, s), (o, n), (e, s), (e, n)]
    for x, y in dict.fromkeys(tesela(lon, lat, z) for lon, lat in puntos):
        url = gibs_url(dia).replace("{z}", str(z)).replace("{y}", str(y)).replace("{x}", str(x))
        try:
            with abrir(urllib.request.Request(url, headers={"User-Agent": UA}), timeout=timeout) as r:
                if len(r.read()) > 1000:
                    return True
        except urllib.error.HTTPError:
            continue
        except urllib.error.URLError as exc:
            raise NisarError("No se pudo consultar NASA GIBS: " + str(exc.reason)[:200])
    return False


def describir():
    return {
        "productos": {k: v["titulo"] for k, v in PRODUCTOS.items()},
        "busqueda": "publica, sin cuenta (ASF DAAC)",
        "descarga": "cuenta gratuita de NASA Earthdata; se lee solo el recorte de la zona (no el archivo entero, que pesa 0,6-6 GB en GCOV)",
        "vista_rapida": GIBS_NOTA,
        "earth_engine": "NASA/NISAR/L3_SME2 (humedad del suelo, sin descargar archivos)",
        "avisos": [AVISO_SME2, "Hueco permanente del instrumento: 2026-07-27 a 2026-08-10.", "No mezcles productos validados y provisionales en una misma serie."],
        "cita": CITA,
    }


def leer_json(texto):
    try:
        return json.loads(texto)
    except ValueError:
        raise NisarError("ASF no devolvio JSON: " + str(texto)[:300])
