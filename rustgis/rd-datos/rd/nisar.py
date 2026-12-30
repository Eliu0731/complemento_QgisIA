"""NISAR (radar de banda L) en RustGIS: busqueda en ASF, recorte con la cuenta Earthdata, humedad por Earth Engine y vista de GIBS.

La logica y lo verificado sobre los formatos estan en nisar_core.py (compartido con el complemento de QGIS). Aqui se lee el
HDF5 remoto con h5py, solo en la zona pedida, y se escribe el GeoTIFF con rasterio.

El token de Earthdata lo pone el usuario en su equipo (variable EARTHDATA_TOKEN o el archivo que crea el comando
'Cuenta Earthdata'). Nunca es un parametro de una herramienta, para que no pase por el chat.
"""
import datetime
import os
import subprocess
import sys
import time

from rustgis_plugin import ToolOutput, host

import comun
from qgis_claude_agent import eeng
from qgis_claude_agent import nisar_core as nc
from rd_datos_mcp._nucleo import carpeta_datos
from rd_datos_mcp._red import RedError, pedir

from . import salida as s

HOSTS_BUSQUEDA = ("api.daac.asf.alaska.edu",)
HOSTS_EE = ("earthengine.googleapis.com",)
PAIS = [-72.05, 17.45, -68.3, 19.95]     # Republica Dominicana, para la vista rapida sin zona
MAX_MB_MEMORIA = 600
MAX_MB_RED = 1500
MAX_MB_EE = 200
PAGINA_TOKEN = "https://urs.earthdata.nasa.gov"

# Rangos de dibujo (min, max) por banda
RADAR_MIN, RADAR_MAX = [-20, -28, 2], [0, -8, 14]


# ================================================================ token
def ruta_token():
    return os.path.join(carpeta_datos(), "earthdata_token.txt")


def leer_token():
    valor = os.environ.get("EARTHDATA_TOKEN", "").strip()
    if not valor:
        try:
            with open(ruta_token(), encoding="utf-8-sig", errors="replace") as fh:
                valor = next((t for t in (linea.strip() for linea in fh) if t and not t.startswith("#")), "")
        except OSError:
            return ""
    if valor.lower().startswith("bearer "):
        valor = valor[7:].strip()
    if valor and (len(valor) < 8 or not all(c.isalnum() or c in "-._~+/=" for c in valor)):
        raise comun.EntradaError("Lo que hay en %s no parece un token de Earthdata (una sola linea, sin espacios)." % ruta_token())
    return valor


def falta_token():
    return comun.EntradaError("Falta tu token de Earthdata. Usa el comando 'Cuenta Earthdata' (pestana Plugins): abre un archivo de tu equipo "
                              "donde pegas el token que generas en %s (Profile > Generate Token). No lo escribas en el chat." % PAGINA_TOKEN)


PLANTILLA_TOKEN = """# Token de NASA Earthdata para RD Datos (descarga de datos NISAR).
# 1. Crea una cuenta gratuita o entra en https://urs.earthdata.nasa.gov
# 2. En tu perfil elige "Generate Token" y copia el token.
# 3. Pegalo en una linea nueva debajo de estos comentarios y guarda el archivo.
#
# Se guarda en texto sin cifrar en tu equipo: no compartas este archivo y borra el token cuando no lo uses.
# Caduca a los dos meses, mas o menos; si falla, genera otro. No pegues el token en el chat.
"""


def _abrir_en_el_equipo(ruta):
    try:
        if sys.platform.startswith("win"):
            os.startfile(ruta)  # noqa: S606 - archivo propio, con el editor del usuario
        else:
            subprocess.Popen(["open" if sys.platform == "darwin" else "xdg-open", ruta], stdin=subprocess.DEVNULL,
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
        return True
    except (OSError, AttributeError):
        return False


def cuenta(req):
    """Comando: crea (si falta) y abre el archivo del token."""
    ruta = ruta_token()
    if not os.path.exists(ruta):
        with open(ruta, "w", encoding="utf-8") as fh:
            fh.write(PLANTILLA_TOKEN)
        try:
            os.chmod(ruta, 0o600)
        except OSError:
            pass
    abierto = _abrir_en_el_equipo(ruta)
    hay = bool(leer_token())
    texto = "%s %s. %s" % ("Se abrio" if abierto else "Abre", ruta, "Ya hay un token guardado." if hay else "Pega ahi tu token y guarda.")
    host.notify("RD Datos: " + texto)
    return {"archivo": ruta, "hay_token": hay, "report": texto}


# ================================================================ busqueda
def _producto_de_texto(texto):
    t = texto.lower()
    if t.startswith("humedad"):
        return "humedad"
    if t.startswith(("retro", "radar")):
        return "retrodispersion"
    return "ambos"


def _consultar(params, bbox):
    try:
        datos = pedir(nc.url_busqueda(params), HOSTS_BUSQUEDA, max_mb=25, timeout=90)
    except RedError as exc:
        raise comun.EntradaError("ASF no respondio: %s" % str(exc)[:200])
    return nc.escenas(nc.leer_json(datos.decode("utf-8", "replace")), bbox)


def buscar(req):
    bbox = nc.caja(s.zona(req, obligatoria=True))
    prod = _producto_de_texto(s.texto(req, "producto"))
    madurez = s.texto(req, "madurez")
    params = nc.params_busqueda(prod, bbox, s.texto(req, "inicio"), s.texto(req, "fin"), madurez, maximo=500)
    host.progress("NISAR: buscando escenas en ASF")
    lista = _consultar(params, bbox)
    out = ToolOutput()
    if not lista:
        out.message("ASF no tiene escenas NISAR para esa zona y esas fechas. Amplia el periodo o revisa la zona.")
        return out
    s.tabla(out, "NISAR escenas", [dict(f, producto=e["producto"]) for f, e in zip(nc.filas(lista, 100), lista)])
    huellas = nc.huellas(lista)
    if huellas["features"]:
        out.layer("NISAR huellas", huellas)
    fechas = sorted({e["fecha"] for e in lista}, reverse=True)
    out.message("%d escenas. Fechas mas recientes: %s" % (len(lista), ", ".join(fechas[:8])))
    for e in lista[:6]:
        out.message("%s %s %s cubre %s%% %s MB %s" % (e["fecha"], e["producto"], e["madurez"], e.get("cubre_pct", "?"), e["mb"] or "?", e["escena"]))
    if any(e["producto"] == "SME2" for e in lista):
        out.message(nc.AVISO_SME2)
    out.message("Fuente: " + nc.CITA)
    return out


# ================================================================ recorte
def _transformar(bbox, epsg):
    from rasterio.warp import transform_bounds

    return transform_bounds("EPSG:4326", "EPSG:%d" % epsg, *bbox, densify_pts=21)


def escribir(destino, resultado):
    """GeoTIFF float32 con nombres de banda (se escribe aparte y se renombra al final)."""
    import rasterio
    from rasterio.transform import Affine

    bandas = resultado["bandas"]
    filas_, cols = bandas[0][1].shape
    parcial = destino + ".parcial.tif"
    try:
        with rasterio.open(parcial, "w", driver="GTiff", height=filas_, width=cols, count=len(bandas), dtype="float32", nodata=nc.NODATA,
                           crs="EPSG:%d" % resultado["epsg"], transform=Affine.from_gdal(*resultado["gt"]), compress="deflate", predictor=3) as dst:
            for i, (nombre, datos) in enumerate(bandas, 1):
                dst.write(datos, i)
                dst.set_band_description(i, nombre)
        os.replace(parcial, destino)
    finally:
        if os.path.exists(parcial):
            os.remove(parcial)


def _recortar(req, prod):
    bbox = nc.caja(s.zona(req, obligatoria=True))
    args = {"polarizaciones": s.texto(req, "polarizaciones"), "resolucion": s.texto(req, "resolucion"),
            "unidades": "lineal" if s.texto(req, "unidades").lower().startswith("lineal") else "db",
            "incluir_no_recomendados": bool(req.params.get("incluir_no_recomendados"))}
    opts = nc.opciones(args)
    escena, dia = s.texto(req, "escena"), nc.fecha(s.texto(req, "fecha"))
    if escena and ("_%s_" % nc.PRODUCTOS[prod]["nivel"]) not in escena:
        raise comun.EntradaError("Esa escena no es del producto %s." % nc.PRODUCTOS[prod]["nivel"])
    token = leer_token()
    if not token:
        raise falta_token()
    params = nc.params_busqueda(prod, bbox, dia, dia, s.texto(req, "madurez"), maximo=500, escena=escena)
    host.progress("NISAR: buscando la escena")
    lista = _consultar(params, bbox)
    if not lista:
        raise comun.EntradaError("ASF no tiene escenas NISAR de ese producto para la zona%s. Usa 'NISAR: buscar escenas' para ver las fechas."
                                 % (" el " + dia if dia else ""))
    elegida = lista[0] if escena else nc.elegir(lista, dia)
    carpeta = carpeta_datos("nisar")
    base = os.path.join(carpeta, comun.nombre_salida("NISAR", prod, elegida["fecha"].replace("-", ""), time.strftime("%H%M%S")))
    destino, n = base + ".tif", 1
    while os.path.exists(destino):
        n += 1
        destino = "%s_%d.tif" % (base, n)

    host.progress("NISAR: leyendo la zona (%s)" % elegida["fecha"])
    try:
        firmado = nc.url_firmada(elegida["url"], token)
        remoto = nc.LectorRemoto(firmado, bloque=nc.PRODUCTOS[prod]["bloque"], max_mb=MAX_MB_RED)
        fuente = nc.FuenteH5(remoto)
        try:
            res = nc.extraer(fuente, prod, bbox, _transformar, opts, max_mb=MAX_MB_MEMORIA,
                             progreso=lambda pct: host.progress("NISAR: %d %% (%d MB leidos)" % (pct, remoto.bajado // (1024 * 1024))))
        finally:
            fuente.cerrar()
    except (OSError, KeyError) as exc:
        raise comun.EntradaError("No se pudo leer el archivo NISAR: " + nc.redactar(exc, token)[:300])
    except nc.NisarError as exc:
        raise comun.EntradaError(nc.redactar(exc, token))
    escribir(destino, res)

    nombre = "NISAR %s %s" % ("humedad" if prod == "humedad" else "radar", elegida["fecha"])
    s.registrar([(destino, nombre)])
    out = ToolOutput()
    out.message("%s (%s, %s m, EPSG:%d) -> %s" % (nombre, elegida["madurez"], res["resolucion_m"], res["epsg"], destino))
    out.message("Escena: %s, %s %s UTC" % (elegida["escena"], elegida["fecha"], elegida["hora_utc"]))
    for r in res["resumen"]:
        out.message("%s: " % r["banda"] + ", ".join("%s=%s" % (k, v) for k, v in r.items() if k != "banda"))
    if prod == "humedad":
        out.message(nc.AVISO_SME2)
    for a in res["avisos"]:
        out.message("AVISO " + a)
    if elegida.get("cubre_pct", 100) < 99:
        otras = [e["escena"] for e in lista if e["fecha"] == elegida["fecha"] and e["producto"] == elegida["producto"] and e["escena"] != elegida["escena"]][:3]
        out.message("AVISO: la escena solo cubre el %s%% de la zona.%s" % (elegida["cubre_pct"], (" Otras del mismo dia: " + ", ".join(otras)) if otras else ""))
    out.message("Leidos %d MB de %s MB del archivo." % (remoto.bajado // (1024 * 1024), elegida["mb"] or "?"))
    out.message("Para verlo en el mapa usa el comando 'Anadir ultima descarga'.")
    out.message("Fuente: " + nc.CITA)
    return out


def humedad(req):
    return _recortar(req, "humedad")


def radar(req):
    return _recortar(req, "retrodispersion")


# ================================================================ Earth Engine
def _fechas_ee(req):
    fin = nc.fecha(s.texto(req, "fin"), "fin") or datetime.date.today().isoformat()
    inicio = nc.fecha(s.texto(req, "inicio"), "inicio") or (datetime.date.fromisoformat(fin) - datetime.timedelta(days=30)).isoformat()
    if inicio > fin:
        raise comun.EntradaError("La fecha inicial es posterior a la final.")
    return [inicio, fin]


def humedad_gee(req):
    bbox = nc.caja(s.zona(req, obligatoria=True))
    fechas = _fechas_ee(req)
    reductor = "median" if s.texto(req, "resumen").lower().startswith("median") else "mean"
    args = {"fuente": "nisar_humedad", "fechas": fechas, "reductor": reductor}
    region = eeng.normalize_region({"bbox": bbox})
    proyecto = eeng.resolve_project(s.texto(req, "proyecto"))
    host.progress("Earth Engine: preparando NISAR/L3_SME2")
    try:
        ee = eeng.ensure_init(proyecto)
        imagen, meta, preset = eeng.build_image(ee, args, region)
        if not meta.get("n_imagenes"):
            raise comun.EntradaError("Earth Engine no tiene imagenes NISAR SME2 para esa zona entre %s y %s." % tuple(fechas))
        url, info = eeng.download(ee, imagen, region, args, preset, MAX_MB_EE * 1_000_000)
    except eeng.EeError as exc:
        raise comun.EntradaError(_mensaje_ee(exc))
    except comun.EntradaError:
        raise
    except Exception as exc:  # noqa: BLE001
        raise comun.EntradaError(_mensaje_ee(eeng.friendly_error(exc, proyecto)))
    host.progress("Earth Engine: descargando")
    try:
        datos = pedir(url, HOSTS_EE, max_mb=MAX_MB_EE, timeout=300)
    except RedError as exc:
        raise comun.EntradaError("No se pudo descargar de Earth Engine: " + eeng.redact(str(exc))[:200])
    if datos[:4] not in (b"II*\x00", b"MM\x00*", b"II+\x00", b"MM\x00+"):
        raise comun.EntradaError("Earth Engine no devolvio un GeoTIFF.")
    nombre = "NISAR humedad GEE %s a %s" % tuple(fechas)
    destino = os.path.join(carpeta_datos("nisar"), comun.nombre_salida("NISAR", "humedad_gee", fechas[0].replace("-", ""), fechas[1].replace("-", ""),
                                                                      time.strftime("%H%M%S")) + ".tif")
    with open(destino, "wb") as fh:
        fh.write(datos)
    s.registrar([(destino, nombre)])
    out = ToolOutput()
    out.message("%s (%s de %s imagenes, %s m, %s) -> %s" % (nombre, "mediana" if reductor == "median" else "media", meta.get("n_imagenes"),
                                                           info["escala_m"], info["crs"], destino))
    out.message("Humedad del suelo en m3/m3, solo celdas que el producto marca como recomendadas. " + nc.AVISO_SME2)
    out.message("Para verlo en el mapa usa el comando 'Anadir ultima descarga'.")
    out.message("Fuente: NASA/JPL/NISAR (2026), NISAR Provisional Soil Moisture (Version 1), doi:10.5067/NIL3SME2-P1, via Google Earth Engine.")
    return out


def _mensaje_ee(exc):
    texto = str(exc)
    if "sesion" in texto or "action='autenticar'" in texto:
        return ("Earth Engine no tiene una sesion valida en este equipo. Si ya usas Earth Engine en QGIS con este complemento, esa sesion sirve; "
                "si no, inicia sesion una vez con 'earthengine authenticate' (paquete earthengine-api). Detalle: " + eeng.redact(texto)[-300:])
    return eeng.redact(texto)[:700]


# ================================================================ vista rapida (comando)
def ver(req):
    dia = nc.fecha(req.params.get("fecha"))
    if not dia:
        host.progress("NISAR: buscando la fecha mas reciente")
        lista = _consultar(nc.params_busqueda("retrodispersion", PAIS, maximo=500), PAIS)
        for candidata in sorted({e["fecha"] for e in lista}, reverse=True)[:6]:
            if nc.gibs_hay_datos(candidata, PAIS, timeout=8):
                dia = candidata
                break
        if not dia:
            raise comun.EntradaError("No encontre una fecha reciente con imagen en NASA GIBS. Escribe una fecha (AAAA-MM-DD).")
    nombre = "NISAR GIBS " + dia
    host.run("map.addTiles", {"url": nc.gibs_url(dia), "name": nombre, "kind": "raster", "minZoom": 0, "maxZoom": nc.GIBS_ZMAX,
                              "attribution": "NASA GIBS; NISAR (NASA/JPL, ISRO)", "overlay": True})
    nota = "%s anadida. %s Si no se ve nada en tu zona, ese dia no hubo pasada: prueba otra fecha." % (nombre, nc.GIBS_NOTA)
    host.notify("RD Datos: " + nombre + " anadida.")
    return {"capa": nombre, "fecha": dia, "report": nota}


def estilo(layer_id, nombre, ruta):
    """Colores para las capas NISAR recien anadidas. Si algo falla, la capa se queda con el estilo por defecto."""
    if not nombre.startswith("NISAR "):
        return
    try:
        if nombre.startswith("NISAR humedad"):
            host.run("raster.symbology", {"layer": layer_id, "type": "stretch", "band": 1, "ramp": "BrBG"})
            host.run("raster.stretch", {"layer": layer_id, "type": "custom", "min": 0.02, "max": 0.5})
            return
        import rasterio

        with rasterio.open(ruta) as ds:
            bandas = tuple(ds.descriptions)
        if bandas == ("HH_dB", "HV_dB", "HH_menos_HV_dB"):     # color: HH, HV, HH-HV
            host.run("raster.stretch", {"layer": layer_id, "type": "custom", "min": RADAR_MIN, "max": RADAR_MAX})
    except Exception:  # noqa: BLE001 - el estilo no debe impedir anadir la capa
        pass
