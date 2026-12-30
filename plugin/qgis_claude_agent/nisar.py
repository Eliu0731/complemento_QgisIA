"""Herramienta `nisar` (v0.7.11): radar NISAR de banda L (humedad del suelo y retrodispersion).

Busqueda publica en ASF, recorte de la zona con la cuenta Earthdata del usuario (sin bajar el archivo entero) y vista rapida
de NASA GIBS. La logica sin QGIS, y lo verificado sobre los formatos, esta en nisar_core.py. El token se obtiene con el mismo
cuadro que asf_download (el modelo nunca ve el usuario, la contrasena ni el token).
"""
import json
import os
import tempfile
import time

from qgis.core import (QgsApplication, QgsColorRampShader, QgsContrastEnhancement, QgsCoordinateReferenceSystem, QgsCoordinateTransform, QgsFillSymbol,
                       QgsMultiBandColorRenderer, QgsProject, QgsRasterLayer, QgsRasterShader, QgsSingleBandGrayRenderer, QgsSingleBandPseudoColorRenderer,
                       QgsSingleSymbolRenderer, QgsTask, QgsVectorLayer)
from qgis.PyQt.QtGui import QColor

from . import edl, geodata, settings
from . import nisar_core as nc

TOOL = "nisar"
MAX_FECHAS_VISTA = 6

SCHEMA = {
    "name": TOOL,
    "description": (
        "NISAR, radar de banda L de NASA/ISRO (datos desde 2025/2026): humedad del suelo (SME2, 200 m, PROVISIONAL sin validar) y retrodispersion "
        "(GCOV, ~10-20 m, HH/HV; la banda L atraviesa parte de la vegetacion y las nubes no la afectan). action='buscar' (por defecto, publica, sin cuenta): "
        "escenas sobre la zona con fecha, % de cobertura y huellas en el mapa. action='humedad' o 'retrodispersion': recorta SOLO la zona de una escena y la "
        "carga como GeoTIFF (necesita cuenta gratuita de Earthdata: el plugin pide el usuario y contrasena en su propio cuadro; tu NUNCA los pidas ni aceptes "
        "en el chat). action='ver': imagen de color falso de NASA GIBS en el mapa, sin cuenta, para mirar (no para medir). action='info': que es cada cosa. "
        "Sin 'fecha' ni 'escena' usa la escena mas reciente que cubra la zona. Para promedios o series de humedad sin descargar usa earth_engine con "
        "fuente='nisar_humedad'. Di siempre la fecha de la escena, si es validada o provisional, y cita NASA/JPL y ASF DAAC."
    ),
    "input_schema": {
        "type": "object",
        "properties": {
            "action": {"type": "string", "enum": ["buscar", "humedad", "retrodispersion", "ver", "info"]},
            "bbox": {"type": "array", "items": {"type": "number"}, "description": "[oeste, sur, este, norte] en grados"},
            "capa": {"type": "string", "description": "Alternativa a bbox: capa cuya extension define la zona"},
            "producto": {"type": "string", "enum": ["humedad", "retrodispersion", "ambos"], "description": "buscar: que producto listar (por defecto ambos)"},
            "fecha": {"type": "string", "description": "AAAA-MM-DD de la pasada"},
            "inicio": {"type": "string", "description": "buscar: desde AAAA-MM-DD"},
            "fin": {"type": "string", "description": "buscar: hasta AAAA-MM-DD"},
            "escena": {"type": "string", "description": "Nombre exacto de una escena devuelta por buscar"},
            "madurez": {"type": "string", "enum": ["cualquiera", "validado", "provisional", "beta"], "description": "Por defecto cualquiera (GCOV tiene validado; SME2 solo provisional)"},
            "polarizaciones": {"type": "array", "items": {"type": "string", "enum": ["HH", "HV", "VV", "VH"]}, "description": "retrodispersion: por defecto HH y HV"},
            "unidades": {"type": "string", "enum": ["db", "lineal"], "description": "retrodispersion: dB (por defecto) o potencia lineal gamma0"},
            "resolucion": {"type": "number", "description": "retrodispersion: metros; si es mayor que la original promedia (reduce el speckle)"},
            "incluir_no_recomendados": {"type": "boolean", "description": "humedad: conservar tambien las celdas que el producto marca como no recomendadas"},
            "fechas": {"type": "array", "items": {"type": "string"}, "description": "ver: varias fechas AAAA-MM-DD (maximo 6)"},
            "name": {"type": "string", "description": "Nombre de la capa en QGIS"},
            "reason": {"type": "string", "description": "Motivo, que se muestra al pedir confirmacion"},
        },
    },
}


# =============================================================== estilos
def _estilo_humedad(layer):
    paradas = [(0.02, "#8c510a"), (0.12, "#d8b365"), (0.20, "#f6e8c3"), (0.28, "#c7eae5"), (0.36, "#5ab4ac"), (0.50, "#01665e")]
    items = [QgsColorRampShader.ColorRampItem(v, QColor(c), "%.2f m3/m3" % v) for v, c in paradas]
    rampa = QgsColorRampShader(paradas[0][0], paradas[-1][0])
    rampa.setColorRampType(QgsColorRampShader.Interpolated)
    rampa.setColorRampItemList(items)
    sombreado = QgsRasterShader()
    sombreado.setRasterShaderFunction(rampa)
    layer.setRenderer(QgsSingleBandPseudoColorRenderer(layer.dataProvider(), 1, sombreado))


def _realce(layer, banda, minimo, maximo):
    ce = QgsContrastEnhancement(layer.dataProvider().dataType(banda))
    ce.setContrastEnhancementAlgorithm(QgsContrastEnhancement.StretchToMinimumMaximum)
    ce.setMinimumValue(minimo)
    ce.setMaximumValue(maximo)
    return ce


def _estilo_radar(layer, nombres):
    """dB: color (HH, HV, HH-HV) si hay las tres bandas; si no, gris. En lineal se deja el estilo por defecto."""
    if nombres[:3] == ["HH_dB", "HV_dB", "HH_menos_HV_dB"]:
        r = QgsMultiBandColorRenderer(layer.dataProvider(), 1, 2, 3)
        r.setRedContrastEnhancement(_realce(layer, 1, -20, 0))
        r.setGreenContrastEnhancement(_realce(layer, 2, -28, -8))
        r.setBlueContrastEnhancement(_realce(layer, 3, 2, 14))
        layer.setRenderer(r)
    elif nombres and nombres[0].endswith("_dB"):
        r = QgsSingleBandGrayRenderer(layer.dataProvider(), 1)
        r.setContrastEnhancement(_realce(layer, 1, -25, 0))
        layer.setRenderer(r)


class NisarTools:
    """Manejadores de la herramienta nisar (se copian a ToolBox junto a los de NetTools)."""

    def _tool_nisar(self, args):
        action = geodata.fold(args.get("action") or "buscar").strip()
        try:
            if action == "info":
                out = nc.describir()
                hay, usuario, caduca = edl.status()
                out["sesion_earthdata"] = ("iniciada como %s (caduca %s)" % (usuario, caduca or "?")) if hay else "sin iniciar (se pedira al descargar)"
                return _dump(out, 6000)
            if action == "buscar":
                return self._nisar_buscar(args)
            if action == "ver":
                return self._nisar_ver(args)
            if action in ("humedad", "retrodispersion"):
                return self._nisar_recortar(args, action)
        except nc.NisarError as exc:
            raise ToolError(str(exc))
        raise ToolError("action debe ser buscar, humedad, retrodispersion, ver o info.")

    def _nisar_zona(self, args, obligatoria=True):
        if args.get("bbox") not in (None, "", []):
            return nc.caja(args["bbox"])
        if args.get("capa"):
            layer = find_layer(args["capa"])
            ext = layer.extent()
            if ext.isNull() or ext.isEmpty():
                raise ToolError("La capa '%s' no tiene extension." % layer.name())
            tr = QgsCoordinateTransform(layer.crs(), QgsCoordinateReferenceSystem("EPSG:4326"), QgsProject.instance().transformContext())
            e = tr.transformBoundingBox(ext)
            return nc.caja([e.xMinimum(), e.yMinimum(), e.xMaximum(), e.yMaximum()])
        if obligatoria:
            raise ToolError("Indica la zona: bbox=[oeste, sur, este, norte] o capa=<nombre>.")
        return None

    def _nisar_consultar(self, pending, state, params, bbox, then):
        """Busca en ASF (publico) y pasa la lista de escenas a then(lista)."""

        def ok(res):
            try:
                lista = nc.escenas(nc.leer_json(res.text()), bbox)
                then(lista)
            except nc.NisarError as exc:
                raise ToolError(str(exc))

        self._request(pending, state, nc.url_busqueda(params), ok, "nisar", max_bytes=25_000_000, timeout_ms=120000)

    # ------------------------------------------------------------ buscar
    def _nisar_buscar(self, args):
        bbox = self._nisar_zona(args)
        prod = args.get("producto") or "ambos"
        dia = nc.fecha(args.get("fecha"))
        params = nc.params_busqueda(prod, bbox, args.get("inicio") or dia, args.get("fin") or dia, args.get("madurez"), maximo=500, escena=str(args.get("escena") or "").strip())
        self._gate(nc.SEARCH_URL)
        pending, state = self._pending()

        def listo(lista):
            if not lista:
                return pending.complete("ASF no tiene escenas NISAR para esa zona y esas fechas. Amplia el periodo o revisa la zona.", False)
            out = {"escenas": len(lista), "fechas_recientes": sorted({e["fecha"] for e in lista}, reverse=True)[:12]}
            out["resultados"] = [dict(f, producto=e["producto"]) for f, e in zip(nc.filas(lista, 20), lista)]
            fd, path = tempfile.mkstemp(prefix="nisar_huellas_", suffix=".geojson", dir=geodata.data_dir("nisar"))
            with os.fdopen(fd, "w", encoding="utf-8") as fh:
                json.dump(nc.huellas(lista), fh)
            layer = QgsVectorLayer(path, args.get("name") or "NISAR huellas", "ogr")
            if layer.isValid():
                layer.setRenderer(QgsSingleSymbolRenderer(QgsFillSymbol.createSimple({"style": "no", "outline_color": "#d62728", "outline_width": "0.5"})))
                add_result_layer(layer)
                out["capa"] = layer.name()
            if any(e["producto"] == "SME2" for e in lista):
                out["aviso"] = nc.AVISO_SME2
            out["siguiente"] = "nisar action='humedad' o 'retrodispersion' con la misma zona (y fecha= o escena=); action='ver' para mirar sin cuenta."
            out["cita"] = nc.CITA
            pending.complete(geodata.untrusted(_dump(out, 9000), "api.daac.asf.alaska.edu"), False)

        self._nisar_consultar(pending, state, params, bbox, listo)
        return pending

    # ------------------------------------------------------------ recortar
    def _nisar_recortar(self, args, prod):
        bbox = self._nisar_zona(args)
        opts = nc.opciones(args)
        escena = str(args.get("escena") or "").strip()
        if escena and ("_%s_" % nc.PRODUCTOS[prod]["nivel"]) not in escena:
            raise ToolError("Esa escena no es del producto %s." % nc.PRODUCTOS[prod]["nivel"])
        dia = nc.fecha(args.get("fecha"))
        params = nc.params_busqueda(prod, bbox, dia, dia, args.get("madurez"), maximo=500, escena=escena)
        self._gate(nc.SEARCH_URL)
        self._gate("https://%s/" % nc.DATA_HOST)
        pending, state = self._pending()

        def encontrada(lista):
            if not lista:
                raise ToolError("ASF no tiene escenas NISAR de ese producto para la zona%s. Usa action='buscar' para ver las fechas." % (" el " + dia if dia else ""))
            elegida = lista[0] if escena else nc.elegir(lista, dia)
            destino = self._nisar_destino(prod, elegida["fecha"])
            resumen = "%s del %s (%s), cubre %s%% de la zona." % (nc.PRODUCTOS[prod]["titulo"], elegida["fecha"], elegida["madurez"], elegida.get("cubre_pct", "?"))
            ok, _ = self.confirm(
                "Recortar NISAR",
                (args.get("reason") or "Recorte de datos NISAR solicitado por el agente.") + "\n" + resumen
                + "\nArchivo original: %s MB; solo se lee la parte de tu zona.\nDestino: %s" % (elegida.get("mb") or "?", destino),
                elegida["url"],
                False,
            )
            if not ok:
                raise ToolError("El usuario rechazo la descarga. No la reintentes sin preguntar.")

            def leer():
                self._nisar_leer(pending, state, args, prod, bbox, opts, elegida, lista, destino)

            if settings.get_source_token(edl.SOURCE_ID):
                leer()
            else:
                self._edl_login(pending, state, leer, "Para descargar datos NISAR hace falta una cuenta gratuita de NASA Earthdata (urs.earthdata.nasa.gov).")

        self._nisar_consultar(pending, state, params, bbox, encontrada)
        return pending

    def _nisar_destino(self, prod, dia):
        carpeta = geodata.data_dir("nisar")
        base = os.path.join(carpeta, "nisar_%s_%s_%s" % (prod, dia.replace("-", ""), time.strftime("%H%M%S")))
        destino, n = base + ".tif", 1
        while os.path.exists(destino):
            n += 1
            destino = "%s_%d.tif" % (base, n)
        return destino

    def _nisar_leer(self, pending, state, args, prod, bbox, opts, escena, lista, destino):
        token = settings.get_source_token(edl.SOURCE_ID)
        max_mb = min(max(settings.max_download_mb(), 50), 1500)

        def work(task):
            from osgeo import gdal, osr

            firmado = nc.url_firmada(escena["url"], token)
            with nc.config_gdal(gdal, nc.PRODUCTOS[prod]["bloque"]):
                fuente = nc.FuenteGdal(gdal, "/vsicurl/" + firmado)
                try:
                    res = nc.extraer(fuente, prod, bbox, nc.transformador_osr(osr), opts, max_mb=max_mb, progreso=task.setProgress, cancelado=task.isCanceled)
                finally:
                    fuente.cerrar()
            nc.escribir_gtiff(gdal, osr, destino, res)
            res["nombres"] = [n for n, _ in res.pop("bandas")]
            return res

        def finished(exc, value=None):
            if pending._result is not None:      # cancelado por el usuario
                return
            if exc is not None or not value:
                if os.path.exists(destino):
                    try:
                        os.remove(destino)
                    except OSError:
                        pass
                motivo = nc.redactar(exc, token) if exc is not None else "sin resultado"
                return pending.complete("No se pudo leer NISAR: " + motivo[:600], True)

            def ok():
                avisos = list(value["avisos"])
                if escena["producto"] == "SME2":
                    avisos.insert(0, nc.AVISO_SME2)
                if escena.get("cubre_pct", 100) < 99:
                    otras = [e["escena"] for e in lista if e["fecha"] == escena["fecha"] and e["escena"] != escena["escena"] and e["producto"] == escena["producto"]][:3]
                    avisos.append("La escena solo cubre el %s%% de la zona.%s" % (escena["cubre_pct"], (" Otras del mismo dia: " + ", ".join(otras)) if otras else ""))
                out = {"archivo": destino, "bytes": os.path.getsize(destino), "escena": escena["escena"], "fecha": escena["fecha"], "hora_utc": escena["hora_utc"],
                       "madurez": escena["madurez"], "paso": escena["paso"], "resolucion_m": value["resolucion_m"], "crs": "EPSG:%d" % value["epsg"],
                       "bandas": value["resumen"], "avisos": avisos, "cita": nc.CITA}
                nombre = args.get("name") or ("NISAR %s %s" % ("humedad" if prod == "humedad" else "radar", escena["fecha"]))
                layer = QgsRasterLayer(destino, nombre)
                if layer.isValid():
                    try:
                        if prod == "humedad":
                            _estilo_humedad(layer)
                        else:
                            _estilo_radar(layer, value["nombres"])
                    except Exception:  # noqa: BLE001 - el estilo no debe perder el resultado
                        pass
                    add_result_layer(layer)
                    out["capa"] = _layer_summary(layer)
                else:
                    out["capa"] = "El archivo se creo pero QGIS no pudo abrirlo; usa add_layer con la ruta."
                pending.complete(_dump(out, 6000), False)

            self._guard(pending, ok)

        task = QgsTask.fromFunction("NISAR: leyendo la zona", work, on_finished=finished)
        state["job"] = task
        pending.keepalive = (state, task)
        QgsApplication.taskManager().addTask(task)

    # ------------------------------------------------------------ ver (GIBS)
    def _nisar_ver(self, args):
        pedidas = args.get("fechas") or ([args["fecha"]] if args.get("fecha") else [])
        pedidas = [nc.fecha(f) for f in pedidas if f][:MAX_FECHAS_VISTA]
        bbox = self._nisar_zona(args, obligatoria=not pedidas)
        self._gate(nc.gibs_url("2026-12-16").split("/wmts/")[0] + "/")
        pending, state = self._pending()

        def mostrar(candidatas):
            def work(task):
                if bbox is None:
                    return candidatas
                con_datos = []
                for i, dia in enumerate(candidatas):
                    if task.isCanceled() or len(con_datos) >= (len(pedidas) or 1):
                        break
                    if nc.gibs_hay_datos(dia, bbox):
                        con_datos.append(dia)
                    task.setProgress(100 * (i + 1) / len(candidatas))
                return con_datos

            def finished(exc, value=None):
                if pending._result is not None:
                    return
                if exc is not None:
                    return pending.complete("No se pudo consultar NASA GIBS: " + str(exc)[:300], True)

                def ok():
                    if not value:
                        return pending.complete("NASA GIBS no tiene imagen NISAR sobre esa zona en esas fechas. Usa action='buscar' para ver las fechas con pasadas.", False)
                    capas = []
                    for dia in value:
                        uri = "type=xyz&url=%s&zmin=0&zmax=%d&crs=EPSG:3857" % (nc.gibs_url(dia), nc.GIBS_ZMAX)
                        nombre = args.get("name") if args.get("name") and len(value) == 1 else "NISAR GIBS " + dia
                        layer = QgsRasterLayer(uri, nombre, "wms")
                        if layer.isValid():
                            add_result_layer(layer)
                            capas.append(nombre)
                    if not capas:
                        return pending.complete("QGIS no pudo crear la capa de teselas de GIBS.", True)
                    sin = [d for d in pedidas if d not in value]
                    out = {"capas": capas, "nota": nc.GIBS_NOTA, "cita": "NASA GIBS / Worldview; " + nc.CITA}
                    if sin:
                        out["sin_imagen"] = sin
                    pending.complete(_dump(out, 3000), False)

                self._guard(pending, ok)

            task = QgsTask.fromFunction("NISAR: consultando NASA GIBS", work, on_finished=finished)
            state["job"] = task
            pending.keepalive = (state, task)
            QgsApplication.taskManager().addTask(task)

        if pedidas:
            mostrar(pedidas)
        else:
            self._gate(nc.SEARCH_URL)
            params = nc.params_busqueda("retrodispersion", bbox, maximo=500)
            self._nisar_consultar(pending, state, params, bbox, lambda lista: mostrar(sorted({e["fecha"] for e in lista}, reverse=True)[:8]))
        return pending


def register_methods(net_tools_cls):
    for key, value in NisarTools.__dict__.items():
        if key.startswith("_nisar_") or key == "_tool_nisar":
            setattr(net_tools_cls, key, value)


# Al final para evitar el import circular (tools -> webtools -> nisar -> tools).
from .tools import ToolError, _dump, _layer_summary, add_result_layer, find_layer  # noqa: E402
