# -*- coding: utf-8 -*-
"""RD Datos: caja de herramientas de ArcGIS Pro (3.x) con datos abiertos de Republica Dominicana.

Mismo nucleo que el complemento de QGIS (qgis_claude_agent) y el servidor MCP: SIGEO RD, DATAGUA, GeoNames, SoilGrids e iEarth (indice).
Anadela en Pro: Catalogo > Cajas de herramientas > clic derecho > Agregar caja de herramientas > RD_Datos.pyt
"""
import json
import os
import sys

_AQUI = os.path.dirname(os.path.abspath(__file__))
for _ruta in (os.path.join(_AQUI, "vendor"), _AQUI):
    if _ruta not in sys.path:
        sys.path.insert(0, _ruta)
os.environ.setdefault("RD_DATOS_DIR", os.path.join(os.path.expanduser("~"), "rd_datos_arcgis"))

import arcpy  # noqa: E402

from rd_datos_mcp import herramientas as h  # noqa: E402
from rd_datos_mcp._nucleo import geodata, soilgrids_core as sc  # noqa: E402
from rd_datos_pro import comun, entorno_arcpy as ea  # noqa: E402

# nombres tal como los publica el servicio (verificados el 22-dic-2026); 'SIGEO RD: listar capas' muestra los actuales
CAPAS_SIGEO = ["Areas_Protegidas", "Zonas_de_vida", "Provincias", "Lagunas", "Presas", "mangles", "mangles_coral", "arrecife", "dunas", "Estuarios", "inundaciones",
               "Potencial_eolico", "Asoc_suelos", "Capacidad_Product", "reptiles"]
ERRORES = (h.HerramientaError, comun.EntradaError, sc.SoilgridsError)


def _param(nombre, etiqueta, tipo, direccion="Input", obligatorio=True, multiple=False, lista=None, defecto=None):
    p = arcpy.Parameter(displayName=etiqueta, name=nombre, datatype=tipo, parameterType="Required" if obligatorio else "Optional", direction=direccion)
    p.multiValue = multiple
    if lista:
        p.filter.type = "ValueList"
        p.filter.list = list(lista)
    if defecto is not None:
        p.value = defecto
    return p


def _por_nombre(parametros):
    return {p.name: p for p in parametros}


def _texto(p, nombre):
    v = p[nombre].valueAsText
    return v.strip() if v else ""


def _lista(p, nombre):
    v = p[nombre].valueAsText
    return [x.strip().strip("'") for x in v.split(";") if x.strip()] if v else []


def _informe(messages, titulo, datos, claves):
    messages.addMessage(titulo)
    for k in claves:
        if datos.get(k) not in (None, "", [], {}):
            messages.addMessage("  %s: %s" % (k, datos[k] if not isinstance(datos[k], (dict, list)) else json.dumps(datos[k], ensure_ascii=False)))
    if datos.get("cita"):
        messages.addMessage("Fuente: %s" % datos["cita"])


def _ejecutar(messages, funcion):
    """Convierte los errores esperados en mensajes claros de Pro."""
    try:
        return funcion()
    except ERRORES as exc:
        messages.addErrorMessage(str(exc))
        raise RuntimeError(str(exc))


def _validar_region(parametro, obligatoria=False, maximo=None):
    if parametro.value is None:
        if obligatoria:
            parametro.setErrorMessage("Indica la region (extension).")
        return
    try:
        bbox = ea.extent_a_bbox(parametro.value)
    except comun.EntradaError as exc:
        parametro.setErrorMessage(str(exc))
        return
    if bbox and maximo and (bbox[2] - bbox[0] > maximo or bbox[3] - bbox[1] > maximo):
        parametro.setErrorMessage("La region es demasiado grande (maximo %g grados por lado): acotala." % maximo)


class Toolbox(object):
    def __init__(self):
        self.label = "RD Datos"
        self.alias = "rd_datos"
        self.description = "Datos abiertos de Republica Dominicana: SIGEO RD, DATAGUA, GeoNames, SoilGrids e iEarth."
        self.tools = [SigeoCapas, SigeoRD, Datagua, GeoNames, SoilGrids, IearthBuscar]


class _Base(object):
    canRunInBackground = False

    def isLicensed(self):
        return True

    def updateParameters(self, parameters):
        return

    def updateMessages(self, parameters):
        return

    def postExecute(self, parameters):
        return


class SigeoCapas(_Base):
    def __init__(self):
        self.label = "SIGEO RD: listar capas"
        self.description = "Lista las capas del servicio ArcGIS publico del SIGEO RD (nombre, id y tipo de geometria) para elegir la que descargas con 'SIGEO RD: descargar capa'."

    def getParameterInfo(self):
        return []

    def execute(self, parametros, messages):
        def trabajo():
            res = h.sigeo_capas()
            messages.addMessage("Capas del SIGEO RD (%d); maximo %s registros por consulta:" % (len(res["capas"]), res["registros_por_consulta"]))
            for c in res["capas"]:
                messages.addMessage("  %s  %s  (%s)" % (c["id"], c["nombre"], c["geometria"]))
            messages.addMessage(res["nota"])
            messages.addMessage("Fuente: %s" % res["cita"])

        _ejecutar(messages, trabajo)


class SigeoRD(_Base):
    def __init__(self):
        self.label = "SIGEO RD: descargar capas"
        self.description = ("Descarga una o varias capas del servicio ArcGIS publico del SIGEO RD (Ministerio de Medio Ambiente y Recursos Naturales), cada una como clase de entidades en la geodatabase, y las anade al mapa. "
                            "No usa el inicio de sesion del visor. Las capas que solo estan en el visor (cuencas, aves, regiones...) no estan disponibles: pidelas al Ministerio.")

    def getParameterInfo(self):
        espacio = _param("espacio", "Geodatabase de salida", "DEWorkspace")
        try:
            espacio.value = arcpy.mp.ArcGISProject("CURRENT").defaultGeodatabase
        except Exception:  # noqa: BLE001
            pass
        return [_param("capas", "Capas (marca una o varias)", "GPString", multiple=True, lista=CAPAS_SIGEO, defecto="Areas_Protegidas"),
                _param("region", "Region (extension; vacia = todo el pais)", "GPExtent", obligatorio=False),
                _param("where", "Filtro por atributos (SQL de ArcGIS, opcional; solo con una capa marcada)", "GPString", obligatorio=False),
                espacio,
                _param("prefijo", "Prefijo de los nombres", "GPString", obligatorio=False, defecto="sigeo")]

    def updateMessages(self, parametros):
        _validar_region(parametros[1])
        if parametros[2].valueAsText and parametros[0].valueAsText and len(parametros[0].valueAsText.split(";")) > 1:
            parametros[2].setErrorMessage("El filtro por atributos depende de los campos de cada capa: usalo con una sola capa marcada.")
        ws = parametros[3].valueAsText
        if ws and not ea.es_gdb(ws):
            parametros[3].setErrorMessage("Elige una geodatabase (.gdb).")

    def execute(self, parametros, messages):
        p = _por_nombre(parametros)

        def trabajo():
            capas = _lista(p, "capas")
            where = _texto(p, "where")
            if not capas:
                raise comun.EntradaError("Marca al menos una capa.")
            if where and len(capas) > 1:
                raise comun.EntradaError("El filtro por atributos solo se puede usar con una capa.")
            bbox = ea.extent_a_bbox(p["region"].value)
            espacio, prefijo = p["espacio"].valueAsText, _texto(p, "prefijo")
            hechas, fallos, cita = 0, [], None
            for capa in capas:
                try:
                    res = h.sigeo_descargar(capa, bbox, where)
                    destino = ea.destino_unico(comun.nombre_salida(prefijo, capa), espacio)
                    n = ea.geojson_a_clase(ea.leer_geojson(res["archivo"]), destino, "sigeo_rd")
                except ERRORES as exc:
                    fallos.append("%s: %s" % (capa, exc))
                    messages.addWarningMessage(fallos[-1])
                    continue
                hechas, cita = hechas + 1, res.get("cita")
                messages.addMessage("%s -> %s (%d entidades)" % (capa, destino, n))
                if res.get("aviso"):
                    messages.addWarningMessage(res["aviso"])
                if n != res["entidades"]:
                    messages.addWarningMessage("%s: se descargaron %d entidades pero la clase de salida tiene %d." % (capa, res["entidades"], n))
                ea.agregar_al_mapa(destino)
            if not hechas:
                raise h.HerramientaError("No se pudo descargar ninguna capa. " + " | ".join(fallos))
            messages.addMessage("SIGEO RD: %d de %d capas descargadas." % (hechas, len(capas)))
            if cita:
                messages.addMessage("Fuente: %s" % cita)

        _ejecutar(messages, trabajo)


class Datagua(_Base):
    def __init__(self):
        self.label = "DATAGUA: estaciones y curvas IDF"
        self.description = ("Baja los mapas publicos de DATAGUA (estaciones de medicion historicas con regiones hidrograficas y cuencas, o estaciones con curvas IDF) y crea una clase de entidades "
                            "por carpeta y tipo de geometria. Caudagua y Maximas Diarias no tienen API y no se incluyen.")

    def getParameterInfo(self):
        return [_param("capa", "Mapa", "GPString", lista=["estaciones", "curvas_idf"], defecto="estaciones"),
                _param("region", "Region (extension, opcional)", "GPExtent", obligatorio=False),
                _param("carpetas", "Carpetas del mapa (opcional; separadas por ;)", "GPString", obligatorio=False),
                _param("espacio", "Geodatabase de salida", "DEWorkspace", direccion="Input"),
                _param("prefijo", "Prefijo de los nombres", "GPString", defecto="datagua")]

    def updateMessages(self, parametros):
        _validar_region(parametros[1])
        ws = parametros[3].valueAsText
        if ws and not ea.es_gdb(ws):
            parametros[3].setErrorMessage("Elige una geodatabase (.gdb): los nombres de campo de DATAGUA no caben en shapefiles.")

    def execute(self, parametros, messages):
        p = _por_nombre(parametros)

        def trabajo():
            bbox = ea.extent_a_bbox(p["region"].value)
            carpetas = [c.strip() for c in _texto(p, "carpetas").split(";") if c.strip()]
            res = h.datagua_descargar(_texto(p, "capa"), bbox, carpetas)
            espacio = p["espacio"].valueAsText
            messages.addMessage("DATAGUA: %s (%s)" % (res["mapa"], res["origen"]))
            for c in res["capas"]:
                destino = ea.destino_unico(comun.nombre_salida(_texto(p, "prefijo"), c["capa"]), espacio)
                n = ea.geojson_a_clase(ea.leer_geojson(c["archivo"]), destino, "datagua")
                messages.addMessage("  %s -> %s (%d entidades)" % (c["capa"], destino, n))
                ea.agregar_al_mapa(destino)
            messages.addMessage("Fuente: %s" % res["cita"])

        _ejecutar(messages, trabajo)


class GeoNames(_Base):
    def __init__(self):
        self.label = "GeoNames: buscar nombres"
        self.description = ("Busca nombres geograficos en el volcado de GeoNames de un pais (pueblos clase P, montanas T, rios H...) y crea una clase de puntos. Exige al menos un filtro. "
                            "La altura de GeoNames no se incluye: leela del DEM.")

    def getParameterInfo(self):
        return [_param("pais", "Pais (codigo ISO-2)", "GPString", defecto="DO"),
                _param("consulta", "Texto del nombre (opcional)", "GPString", obligatorio=False),
                _param("clase", "Clase GeoNames (opcional)", "GPString", obligatorio=False, lista=["A", "H", "L", "P", "R", "S", "T", "U", "V"]),
                _param("codigo", "Codigo de caracteristica (opcional; p. ej. PPL, MT, PK, STM)", "GPString", obligatorio=False),
                _param("admin1", "Provincia / division admin. 1 (opcional)", "GPString", obligatorio=False),
                _param("poblacion_min", "Poblacion minima (opcional)", "GPLong", obligatorio=False),
                _param("region", "Region (extension, opcional)", "GPExtent", obligatorio=False),
                _param("limite", "Maximo de puntos", "GPLong", defecto=500),
                _param("salida", "Clase de puntos de salida", "DEFeatureClass", direccion="Output")]

    def updateMessages(self, parametros):
        _validar_region(parametros[6])

    def execute(self, parametros, messages):
        p = _por_nombre(parametros)

        def trabajo():
            bbox = ea.extent_a_bbox(p["region"].value)
            pob = int(p["poblacion_min"].value or 0)
            res = h.geonames_buscar(pais=_texto(p, "pais") or "DO", consulta=_texto(p, "consulta"), clase=_texto(p, "clase"), codigo=_texto(p, "codigo"),
                                    admin1=_texto(p, "admin1"), poblacion_min=pob, bbox=bbox, limite=int(p["limite"].value or 500))
            if not res.get("archivo"):
                messages.addWarningMessage(res.get("aviso") or "Sin coincidencias.")
                raise RuntimeError(res.get("aviso") or "Sin coincidencias.")
            n = ea.geojson_a_clase(ea.leer_geojson(res["archivo"]), p["salida"].valueAsText, "geonames")
            _informe(messages, "GeoNames: %d puntos" % n, res, ["coincidencias_totales", "por_codigo", "volcado_del", "altura", "aviso"])

        _ejecutar(messages, trabajo)


class SoilGrids(_Base):
    def __init__(self):
        self.label = "SoilGrids: textura del suelo"
        self.description = ("Textura del suelo de SoilGrids 2.0 (ISRIC, 250 m, CC BY 4.0) por su WCS abierto: arena, limo y arcilla en % por profundidad, o el raster de clases de textura USDA (12). "
                            "Con una tabla de K por clase que pongas tu (con su fuente) tambien crea el raster de conductividad hidraulica y su reclasificacion; la caja no trae tabla propia. "
                            "Son valores modelados, no mediciones. Region maxima 6 x 6 grados.")

    def getParameterInfo(self):
        return [_param("modo", "Producto", "GPString", lista=["Arena, limo y arcilla (%)", "Clases de textura USDA"], defecto="Clases de textura USDA"),
                _param("region", "Region (extension)", "GPExtent"),
                _param("profundidades", "Profundidades", "GPString", multiple=True, lista=list(sc.PROFUNDIDADES), defecto="0-5cm"),
                _param("estadistico", "Estadistico", "GPString", lista=list(sc.ESTADISTICOS), defecto="mean"),
                _param("espacio", "Geodatabase o carpeta de salida", "DEWorkspace", direccion="Input"),
                _param("prefijo", "Prefijo de los nombres", "GPString", defecto="SoilGrids"),
                _param("tabla_k", "Tabla de K por clase, cm/h (opcional; p. ej. clay=0.06; sand=21). Pon su fuente.", "GPString", obligatorio=False),
                _param("rangos_k", "Rangos de K (opcional; limite:etiqueta; p. ej. 2:Baja; 5:Media; :Alta)", "GPString", obligatorio=False)]

    def updateMessages(self, parametros):
        _validar_region(parametros[1], obligatoria=True, maximo=sc.MAX_LADO_GRADOS)
        if parametros[2].valueAsText and len(parametros[2].valueAsText.split(";")) > (sc.MAX_PROF_TEXTURA if parametros[0].valueAsText == "Clases de textura USDA" else 4):
            parametros[2].setErrorMessage("Demasiadas profundidades para una sola ejecucion.")
        if parametros[7].valueAsText and not parametros[6].valueAsText:
            parametros[7].setErrorMessage("Los rangos de K necesitan la tabla de K por clase.")

    def execute(self, parametros, messages):
        p = _por_nombre(parametros)

        def trabajo():
            bbox = ea.extent_a_bbox(p["region"].value)
            texturas = _texto(p, "modo") == "Clases de textura USDA"
            profs = _lista(p, "profundidades") or ["0-5cm"]
            kmap = sc.table_k(comun.parse_k(_texto(p, "tabla_k"))) if texturas else {}
            rangos = sc.clean_ranges(comun.parse_rangos(_texto(p, "rangos_k"))) if texturas else []
            if rangos and not kmap:
                raise comun.EntradaError("Los rangos de K necesitan la tabla de K por clase.")
            res = h.soilgrids_descargar(bbox, variables=list(sc.VARIABLES), profundidades=profs, estadistico=_texto(p, "estadistico") or "mean")
            espacio, prefijo = p["espacio"].valueAsText, _texto(p, "prefijo") or "SoilGrids"
            ext = "" if ea.es_gdb(espacio) else ".tif"
            por_prof = {}
            for a in res["archivos"]:
                por_prof.setdefault(a["profundidad"], {})[a["variable"]] = a["archivo"]
            salidas = []

            def ruta(*partes):
                return arcpy.CreateUniqueName(comun.nombre_salida(prefijo, *partes) + ext, espacio)

            for prof, rutas in por_prof.items():
                datos = {v: ea.leer_raster(r) for v, r in rutas.items()}
                esq, ancho, alto = datos["clay"][1], datos["clay"][2], datos["clay"][3]
                arr = {v: d[0] for v, d in datos.items()}
                if not texturas:
                    for var, pct in sc.pct_arrays(arr).items():
                        dest = ea.guardar_raster(pct, esq, ancho, alto, ruta(sc.NOMBRES_VAR[var], prof, "pct"), sc.NODATA_PCT)
                        salidas.append(dest)
                    continue
                cls, conteo = sc.texture_array(arr["sand"], arr["silt"], arr["clay"])
                dest = ea.guardar_raster(cls, esq, ancho, alto, ruta("textura_USDA", prof), 0)
                etiquetas = {code: es for code, _, es, _ in sc.TEXTURAS}
                try:
                    ea.tabla_clases(dest, etiquetas)
                except Exception as exc:  # noqa: BLE001
                    messages.addWarningMessage("No pude crear la tabla de clases (%s): el raster tiene codigos 1-12 (ver la leyenda en el informe)." % exc)
                salidas.append(dest)
                messages.addMessage("Textura %s, pixeles por clase: %s" % (prof, json.dumps({k: v for k, v in conteo.items() if v}, ensure_ascii=False)))
                if kmap:
                    k, rc, cnt = sc.k_arrays(cls, kmap, rangos)
                    salidas.append(ea.guardar_raster(k, esq, ancho, alto, ruta("K_cm_h", prof), sc.NODATA_PCT))
                    if rc is not None:
                        dk = ea.guardar_raster(rc, esq, ancho, alto, ruta("K_clases", prof), 0)
                        try:
                            ea.tabla_clases(dk, {i: lab for i, (_, lab) in enumerate(rangos, 1)})
                        except Exception as exc:  # noqa: BLE001
                            messages.addWarningMessage("No pude crear la tabla de clases de K (%s)." % exc)
                        salidas.append(dk)
                        messages.addMessage("K clases %s: %s" % (prof, json.dumps(cnt, ensure_ascii=False)))
            for s in salidas:
                capa = ea.agregar_al_mapa(s)
                if capa is not None and texturas and "textura_USDA" in s:
                    ea.simbologia_clases(capa, "Clase", {es: rgb for _, _, es, rgb in sc.TEXTURAS})
                messages.addMessage("  -> %s" % s)
            messages.addMessage("Unidades: %% (0-100); el sin dato de SoilGrids (0 g/kg) queda como NoData. Los crudos en g/kg estan en %s" % os.path.dirname(res["archivos"][0]["archivo"]))
            if kmap:
                messages.addMessage("K asignado con la tabla que pusiste (cm/h): cita su fuente. Es una estimacion por clase de textura, no una medida.")
            messages.addMessage("Fuente: %s" % res["cita"])

        _ejecutar(messages, trabajo)


class IearthBuscar(_Base):
    def __init__(self):
        self.label = "iEarth GAIA: buscar mosaicos"
        self.description = ("Busca en el indice publico de iEarth DataHub los mosaicos de GAIA (superficie construida 1985-2025, 30 m) que cubren tu region y anios, y te da la lista para descargarlos "
                            "con tu propia cuenta. Esta caja no descarga ni usa tu sesion; para mosaicar y recortar los .tif usa las herramientas de Pro (Mosaic To New Raster, Clip Raster).")

    def getParameterInfo(self):
        return [_param("region", "Region (extension)", "GPExtent"),
                _param("anios", "Anios (p. ej. 2000-2024 o 2000;2012;2024)", "GPString", defecto="2020"),
                _param("carpeta", "Carpeta donde pondras los .tif (opcional)", "DEFolder", obligatorio=False)]

    def updateMessages(self, parametros):
        _validar_region(parametros[0], obligatoria=True)

    def execute(self, parametros, messages):
        p = _por_nombre(parametros)

        def trabajo():
            bbox = ea.extent_a_bbox(p["region"].value)
            anios = [a.strip() for a in _texto(p, "anios").replace(",", ";").split(";") if a.strip()]
            res = h.iearth_buscar(bbox, anios, carpeta=_texto(p, "carpeta"))
            _informe(messages, "iEarth: mosaicos que cubren la region", res, ["mosaicos_totales", "faltan_por_descargar", "tamano_total_mb", "lista_archivos", "como_descargar", "siguiente"])

        _ejecutar(messages, trabajo)
