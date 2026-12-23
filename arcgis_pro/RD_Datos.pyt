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
from rd_datos_pro import comun, entorno_arcpy as ea, composicion, fuentes_rd as rd, ia  # noqa: E402

# nombres tal como los publica el servicio (verificados el 22-dic-2026); 'SIGEO RD: listar capas' muestra los actuales
CAPAS_SIGEO = ["Areas_Protegidas", "Zonas_de_vida", "Provincias", "Lagunas", "Presas", "mangles", "mangles_coral", "arrecife", "dunas", "Estuarios", "inundaciones",
               "Potencial_eolico", "Asoc_suelos", "Capacidad_Product", "reptiles"]
ERRORES = (h.HerramientaError, comun.EntradaError, sc.SoilgridsError, ia.ApiError) + rd.ERRORES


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
        self.tools = [AsistenteIA, SigeoCapas, SigeoRD, Datagua, GeoNames, SoilGrids, IearthBuscar, OneBuscar, OneDescargar, Mineria, Parcelario, Siuben, Iderd, HojasGeologia, HojasTopograficas, ComponerMapa]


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


# ---------------------------------------------------------------- Republica Dominicana
def _espacio():
    p = _param("espacio", "Geodatabase de salida", "DEWorkspace")
    p.value = ea.geodatabase_por_defecto()
    return p


def _validar_gdb(parametro):
    if parametro.valueAsText and not ea.es_gdb(parametro.valueAsText):
        parametro.setErrorMessage("Elige una geodatabase (.gdb).")


def _cargar(messages, archivo, espacio, *partes):
    destino = ea.destino_unico(comun.nombre_salida(*partes)[:60], espacio)
    n = ea.geojson_a_clase(ea.leer_geojson(archivo), destino, "rd")
    ea.agregar_al_mapa(destino)
    messages.addMessage("%s -> %s (%d entidades)" % (partes[-1], destino, n))
    return destino


def _lineas(messages, titulo, filas, formato):
    messages.addMessage("%s (%d):" % (titulo, len(filas)))
    for f in filas:
        messages.addMessage("  " + formato % f)


class OneBuscar(_Base):
    def __init__(self):
        self.label = "ONE: buscar indicadores y capas"
        self.description = "Busca en el Portal Geoestadistico de la ONE indicadores (con su id) y capas geograficas (con su nombre)."

    def getParameterInfo(self):
        return [_param("consulta", "Buscar (p. ej. pobreza provincia)", "GPString")]

    def execute(self, parametros, messages):
        p = _por_nombre(parametros)

        def trabajo():
            r = rd.one_buscar(_texto(p, "consulta"))
            _lineas(messages, "Indicadores", r["indicadores"], "id %(id)s: %(titulo)s [%(tema)s]")
            _lineas(messages, "Capas", r["capas"], "%(capa)s: %(titulo)s")
            messages.addMessage("Usa el id o el nombre en 'ONE: descargar'. Fuente: " + r["cita"])

        _ejecutar(messages, trabajo)


class OneDescargar(_Base):
    def __init__(self):
        self.label = "ONE: descargar indicador o capa"
        self.description = ("Descarga un indicador de la ONE unido a sus limites (provincias, municipios...) o una capa geografica del portal. "
                            "Indica el id del indicador O el nombre de la capa (mira 'ONE: buscar').")

    def getParameterInfo(self):
        return [_param("indicador", "Id del indicador", "GPLong", obligatorio=False),
                _param("capa", "Nombre de la capa (p. ej. geonode:...)", "GPString", obligatorio=False),
                _param("filtros", "Filtros del indicador (opcional; p. ej. Sexo=Mujeres; Anos=2022)", "GPString", obligatorio=False),
                _param("ultimo", "Solo el ultimo periodo", "GPBoolean", obligatorio=False, defecto=True),
                _param("region", "Region (solo para capas; opcional)", "GPExtent", obligatorio=False),
                _espacio()]

    def updateMessages(self, parametros):
        p = _por_nombre(parametros)
        if bool(p["indicador"].value) == bool(p["capa"].valueAsText):
            p["capa"].setErrorMessage("Indica el id de un indicador o el nombre de una capa (uno de los dos).")
        _validar_region(p["region"])
        _validar_gdb(p["espacio"])

    def execute(self, parametros, messages):
        p = _por_nombre(parametros)

        def trabajo():
            espacio = p["espacio"].valueAsText
            if p["indicador"].value:
                filtros = {}
                for parte in [x for x in _texto(p, "filtros").split(";") if x.strip()]:
                    if "=" not in parte:
                        raise comun.EntradaError("Filtro mal escrito '%s': usa Dimension=valor." % parte.strip())
                    k, v = parte.split("=", 1)
                    filtros.setdefault(k.strip(), []).extend(x.strip() for x in v.split(",") if x.strip())
                r = rd.one_indicador(p["indicador"].value, filtros, bool(p["ultimo"].value))
                if r["archivo"]:
                    _cargar(messages, r["archivo"], espacio, "one", r["nombre"])
                    for campo, etiqueta in r["columnas"].items():
                        messages.addMessage("  campo %s = %s" % (campo, etiqueta))
                messages.addMessage("Unidad: %s. Tabla completa: %s" % (r.get("unidad"), r["csv"]))
                for a in r["avisos"]:
                    messages.addWarningMessage(a)
            elif _texto(p, "capa"):
                r = rd.one_capa(_texto(p, "capa"), ea.extent_a_bbox(p["region"].value))
                _cargar(messages, r["archivo"], espacio, "one", r["nombre"])
            else:
                raise comun.EntradaError("Indica el id de un indicador o el nombre de una capa.")
            messages.addMessage("Fuente: " + r["cita"])

        _ejecutar(messages, trabajo)


class Mineria(_Base):
    def __init__(self):
        self.label = "Catastro minero: descargar"
        self.description = "Capas del Catastro Minero de la DGM (concesiones, solicitudes, reservas...). Puedes marcar grupos o capas y filtrar por region, titular o mineral. Informativo, no certifica."

    def getParameterInfo(self):
        return [_param("capas", "Capas o grupos", "GPString", multiple=True, lista=rd.mineria_opciones()),
                _param("region", "Region (extension; vacia = todo el pais)", "GPExtent", obligatorio=False),
                _param("titular", "Titular (contiene, opcional)", "GPString", obligatorio=False),
                _param("mineral", "Mineral (contiene, opcional)", "GPString", obligatorio=False),
                _espacio()]

    def updateMessages(self, parametros):
        _validar_region(parametros[1])
        _validar_gdb(parametros[4])

    def execute(self, parametros, messages):
        p = _por_nombre(parametros)

        def trabajo():
            r = rd.mineria_descargar(_lista(p, "capas"), ea.extent_a_bbox(p["region"].value), _texto(p, "titular"), _texto(p, "mineral"))
            for c in r["capas"]:
                _cargar(messages, c["archivo"], p["espacio"].valueAsText, "mineria", c["nombre"])
            for a in r["avisos"]:
                messages.addWarningMessage(a)
            messages.addMessage("Fuente: " + r["cita"])

        _ejecutar(messages, trabajo)


class Parcelario(_Base):
    def __init__(self):
        self.label = "Registro Inmobiliario: parcelario (WMS)"
        self.description = ("Anade al mapa el WMS publico del parcelario del Registro Inmobiliario (imagen, sin tabla). La consulta y descarga de parcelas la protege una verificacion "
                            "que debes hacer tu mismo en el visor: esta herramienta no la evita.")

    def getParameterInfo(self):
        return []

    def execute(self, parametros, messages):
        def trabajo():
            url = rd.ct.RI_WMS
            capa = ea.agregar_wms(url)
            if capa is None:
                messages.addWarningMessage("No pude anadirlo solo. En Pro: Insert > Connections > New WMS Server y pega " + url)
            else:
                messages.addMessage("WMS anadido. Despliegalo en Contents y deja encendidas las capas que quieras:")
            for l in rd.ct.RI_LAYERS:
                messages.addMessage("  %s (%s)" % (l["nombre"], l["typename"]))
            messages.addMessage("Visor oficial: %s. La informacion es referencial." % rd.ct.RI_VIEWER)

        _ejecutar(messages, trabajo)


class Siuben(_Base):
    def __init__(self):
        self.label = "SIUBEN: buscar y descargar"
        self.description = "Datos abiertos del SIUBEN (ArcGIS Hub). Sin 'conjunto' lista los que coinciden con la busqueda; con su id o titulo lo descarga."

    def getParameterInfo(self):
        return [_param("consulta", "Buscar (opcional; p. ej. pobreza provincia)", "GPString", obligatorio=False),
                _param("conjunto", "Conjunto a descargar (id o titulo)", "GPString", obligatorio=False),
                _param("region", "Region (opcional)", "GPExtent", obligatorio=False),
                _espacio()]

    def updateMessages(self, parametros):
        _validar_region(parametros[2])
        _validar_gdb(parametros[3])

    def execute(self, parametros, messages):
        p = _por_nombre(parametros)

        def trabajo():
            if _texto(p, "conjunto"):
                r = rd.siuben_descargar(_texto(p, "conjunto"), ea.extent_a_bbox(p["region"].value))
                _cargar(messages, r["archivo"], p["espacio"].valueAsText, "siuben", r["nombre"])
            else:
                r = rd.siuben_buscar(_texto(p, "consulta"))
                _lineas(messages, "Conjuntos (%d en total)" % r["total"], r["conjuntos"], "%(id)s: %(titulo)s")
            messages.addMessage("Fuente: " + r["cita"])

        _ejecutar(messages, trabajo)


class Iderd(_Base):
    def __init__(self):
        self.label = "IDERD / SINI: capas oficiales (WFS)"
        self.description = "Geoservicios de la IDERD y el SINI. Sin 'capa' lista las disponibles; con su nombre (espacio:nombre) la descarga."

    def getParameterInfo(self):
        return [_param("servicio", "Servicio", "GPString", lista=["iderd", "sini"], defecto="iderd"),
                _param("consulta", "Buscar capas (opcional)", "GPString", obligatorio=False),
                _param("capa", "Capa a descargar (espacio:nombre)", "GPString", obligatorio=False),
                _param("region", "Region (opcional)", "GPExtent", obligatorio=False),
                _espacio()]

    def updateMessages(self, parametros):
        _validar_region(parametros[3])
        _validar_gdb(parametros[4])

    def execute(self, parametros, messages):
        p = _por_nombre(parametros)

        def trabajo():
            if _texto(p, "capa"):
                r = rd.ide_descargar(_texto(p, "servicio"), _texto(p, "capa"), ea.extent_a_bbox(p["region"].value))
                _cargar(messages, r["archivo"], p["espacio"].valueAsText, _texto(p, "servicio"), r["nombre"])
                if r.get("en_servicio") and r["en_servicio"] > r["entidades"]:
                    messages.addWarningMessage("Se descargaron %d de %d: acota con la region." % (r["entidades"], r["en_servicio"]))
            else:
                r = rd.ide_capas(_texto(p, "servicio"), _texto(p, "consulta"))
                _lineas(messages, "Capas (%d de %d)" % (r["coinciden"], r["total"]), r["capas"], "%(capa)s: %(titulo)s")
            messages.addMessage("Fuente: " + r["cita"])

        _ejecutar(messages, trabajo)


class _Hojas(_Base):
    familia = "sgn"

    def getParameterInfo(self):
        return [_param("consulta", "Nombre de la hoja (opcional)", "GPString", obligatorio=False),
                _param("region", "Region (opcional)", "GPExtent", obligatorio=False),
                _param("codigos", "Hojas a descargar (codigos como 6072-IV; separados por ;)", "GPString", obligatorio=False),
                _param("convertir", "Convertir a GeoTIFF y anadir al mapa", "GPBoolean", obligatorio=False, defecto=True)]

    def updateMessages(self, parametros):
        _validar_region(parametros[1])

    def execute(self, parametros, messages):
        p = _por_nombre(parametros)

        def trabajo():
            codigos = [c.strip() for c in _texto(p, "codigos").split(";") if c.strip()]
            bbox = ea.extent_a_bbox(p["region"].value)
            sel = rd.hojas(self.familia, _texto(p, "consulta"), bbox, codigos)
            cita = rd.dm.CITA_NGA if self.familia == "topo" else rd.dm.CITA_SGN
            if not codigos:
                _lineas(messages, "Hojas", sel[:80], "%(codigo)s %(nombre)s")
                messages.addMessage("Para descargar, escribe sus codigos (maximo %d por vez). Fuente: %s" % (rd.dm.MAX_SHEETS, cita))
                return
            if len(sel) > rd.dm.MAX_SHEETS:
                raise comun.EntradaError("Son %d hojas; maximo %d por vez." % (len(sel), rd.dm.MAX_SHEETS))
            for hoja in sel:
                pdf = rd.descargar_hoja(self.familia, hoja)
                messages.addMessage("%s %s -> %s" % (hoja["codigo"], hoja["nombre"], pdf))
                if p["convertir"].value:
                    try:
                        tif = ea.pdf_a_tiff(pdf)
                        ea.agregar_al_mapa(tif)
                        messages.addMessage("  GeoTIFF: " + tif)
                    except Exception as exc:  # noqa: BLE001
                        messages.addWarningMessage("No pude convertirla (%s). El PDF queda en disco." % exc)
            messages.addMessage("Fuente: " + cita)

        _ejecutar(messages, trabajo)


class HojasGeologia(_Hojas):
    familia = "sgn"

    def __init__(self):
        self.label = "SGN: geologia 1:50.000"
        self.description = "Hojas del mapa geologico 1:50.000 del Servicio Geologico Nacional. Lista por nombre o region y descarga por codigo."


class HojasTopograficas(_Hojas):
    familia = "topo"

    def __init__(self):
        self.label = "Hojas topograficas 1:50.000"
        self.description = "Hojas topograficas E733 (NGA), copia de la tienda del USGS. Lista por nombre o region y descarga por codigo."


# ---------------------------------------------------------------- composicion
def _rectangulo(extension, sr):
    """Clase de poligono con la extension del mapa principal (para marcarla en los mapas de ubicacion)."""
    e = extension
    anillo = [[e.XMin, e.YMin], [e.XMin, e.YMax], [e.XMax, e.YMax], [e.XMax, e.YMin], [e.XMin, e.YMin]]
    destino = ea.destino_unico("ubicacion_marco", ea.geodatabase_por_defecto())
    arcpy.management.CreateFeatureclass(os.path.dirname(destino), os.path.basename(destino), "POLYGON", spatial_reference=sr)
    with arcpy.da.InsertCursor(destino, ["SHAPE@"]) as cursor:
        cursor.insertRow([arcpy.Polygon(arcpy.Array([arcpy.Point(x, y) for x, y in anillo]), sr)])
    return destino


class ComponerMapa(_Base):
    def __init__(self):
        self.label = "Componer mapa"
        self.description = ("Crea un diseno de mapa con cuadricula, titulo, escala, norte, mapas de ubicacion, creditos, logos, leyenda y tabla, "
                            "y lo exporta. Usa el mapa activo. Separa lineas con punto y coma.")

    def getParameterInfo(self):
        def op(nombre, etiqueta, tipo="GPString", **kw):
            return _param(nombre, etiqueta, tipo, obligatorio=False, **kw)

        return [_param("titulo", "Titulo", "GPString"),
                op("subtitulo", "Subtitulo o ambito"),
                op("papel", "Papel (horizontal)", lista=list(composicion.PAPELES), defecto="A3"),
                op("capa_encuadre", "Encuadrar en la capa", "GPFeatureLayer"),
                op("region", "O encuadrar en esta extension", "GPExtent"),
                op("ubicacion_pais", "Ubicacion en el pais: capa (p. ej. provincias)", "GPFeatureLayer"),
                op("ubicacion_local", "Ubicacion local: capa (p. ej. municipios)", "GPFeatureLayer"),
                op("autor", "Elaborado por (lineas separadas con ;)"),
                op("fuente", "Fuente de los datos"),
                op("fecha", "Fecha (vacia = hoy)"),
                op("proyecto", "Bloque del plan o proyecto (lineas con ;)"),
                op("codigo", "Codigo de mapa (p. ej. AMB-03-AM-A)"),
                op("logos", "Logos (imagenes)", "DEFile", multiple=True),
                op("tabla", "Tabla dentro del mapa: capa", "GPFeatureLayer"),
                op("campos", "Campos de la tabla (separados con ;)"),
                op("formato", "Exportar como", lista=["PDF", "PNG", "No exportar"], defecto="PDF"),
                op("carpeta", "Carpeta de salida", "DEFolder", defecto=os.path.join(os.path.expanduser("~"), "rd_datos_arcgis", "mapas"))]

    def execute(self, parametros, messages):
        p = _por_nombre(parametros)

        def trabajo():
            o = {n: _texto(p, n).strip("'") for n in ("titulo", "subtitulo", "papel", "capa_encuadre", "ubicacion_pais", "ubicacion_local",
                                                      "autor", "fuente", "fecha", "proyecto", "codigo", "tabla", "formato", "carpeta")}
            if not o["titulo"]:
                raise comun.EntradaError("Escribe un titulo.")
            o["extension"] = p["region"].value or None
            o["logos"] = [str(x).strip("'") for x in _lista(p, "logos")]
            o["campos"] = [c.strip() for c in _texto(p, "campos").split(";") if c.strip()]
            o["carpeta"] = o["carpeta"] or os.path.join(os.environ["RD_DATOS_DIR"], "mapas")
            o["rectangulo"] = _rectangulo
            composicion.componer(o, messages.addMessage, messages.addWarningMessage)

        _ejecutar(messages, trabajo)


# ---------------------------------------------------------------- Asistente IA
class _Valor(object):
    """Parametro simulado para que el asistente llame a las herramientas de la caja."""

    def __init__(self, nombre, valor):
        self.name, self.value = nombre, valor

    @property
    def valueAsText(self):
        if self.value is None:
            return None
        return ";".join(str(v) for v in self.value) if isinstance(self.value, (list, tuple)) else str(self.value)


class _Recoge(object):
    def __init__(self):
        self.lineas = []

    def addMessage(self, t):
        self.lineas.append(str(t))

    def addWarningMessage(self, t):
        self.lineas.append("AVISO: %s" % t)

    def addErrorMessage(self, t):
        self.lineas.append("ERROR: %s" % t)


class _Region(object):
    spatialReference = None

    def __init__(self, bbox):
        if not isinstance(bbox, (list, tuple)) or len(bbox) != 4:
            raise comun.EntradaError("bbox debe ser [oeste, sur, este, norte].")
        self.XMin, self.YMin, self.XMax, self.YMax = [float(v) for v in bbox]


def _correr(clase, valores):
    recoge = _Recoge()
    herramienta = clase()
    todos = {p.name: p.value for p in herramienta.getParameterInfo()}   # los que el modelo no dio llevan su valor por defecto
    todos.update(valores)
    herramienta.execute([_Valor(k, v) for k, v in todos.items()], recoge)
    return "\n".join(recoge.lineas)


_BBOX = {"type": "array", "items": {"type": "number"}, "description": "[oeste, sur, este, norte] en WGS 84"}
_TXT = {"type": "string"}
HERRAMIENTAS_IA = [
    ia.herramienta("listar_capas_mapa", "Capas del mapa activo de ArcGIS Pro: nombre, tipo, CRS, numero de entidades y campos."),
    ia.herramienta("consultar_tabla", "Lee filas de la tabla de una capa del mapa (maximo 50) y cuenta las que cumplen el filtro.",
                   {"capa": _TXT, "campos": {"type": "array", "items": _TXT}, "where": _TXT, "limite": {"type": "integer"}}, ["capa"]),
    ia.herramienta("sigeo_capas", "Lista las capas publicas del SIGEO RD (Ministerio de Medio Ambiente)."),
    ia.herramienta("sigeo_descargar", "Descarga capas del SIGEO RD a la geodatabase y las anade al mapa. Sin bbox baja todo el pais.",
                   {"capas": {"type": "array", "items": _TXT}, "bbox": _BBOX, "where": _TXT}, ["capas"]),
    ia.herramienta("geonames_buscar", "Puntos de nombres geograficos (GeoNames) a la geodatabase. clase: P pueblos, T montanas, H rios. Exige algun filtro.",
                   {"pais": _TXT, "consulta": _TXT, "clase": _TXT, "codigo": _TXT, "bbox": _BBOX, "limite": {"type": "integer"}}),
    ia.herramienta("datagua_descargar", "Estaciones de medicion ('estaciones') o con curvas IDF ('curvas_idf') de DATAGUA.", {"capa": _TXT, "bbox": _BBOX}, ["capa"]),
    ia.herramienta("soilgrids", "Textura del suelo SoilGrids 250 m como raster. producto: 'textura' (clases USDA) o 'porcentaje' (arena, limo, arcilla). Maximo 6 x 6 grados.",
                   {"producto": _TXT, "bbox": _BBOX, "profundidades": {"type": "array", "items": _TXT, "description": "p. ej. 0-5cm, 5-15cm, 15-30cm"}}, ["bbox"]),
]
HERRAMIENTAS_IA += [
    ia.herramienta("one_buscar", "Busca indicadores (id) y capas en el Portal Geoestadistico de la ONE (provincias, municipios, poblacion, pobreza...).", {"consulta": _TXT}, ["consulta"]),
    ia.herramienta("one_descargar", "Descarga de la ONE un indicador (indicador=id, unido a sus limites) o una capa (capa=nombre) a la geodatabase.",
                   {"indicador": {"type": "integer"}, "capa": _TXT, "filtros": {"type": "string", "description": "Dimension=valor; ..."}, "ultimo": {"type": "boolean"}, "bbox": _BBOX}),
    ia.herramienta("mineria_descargar", "Catastro minero (DGM). capas: grupos o claves (%s)." % ", ".join(rd.mineria_opciones()[:12]),
                   {"capas": {"type": "array", "items": _TXT}, "bbox": _BBOX, "titular": _TXT, "mineral": _TXT}, ["capas"]),
    ia.herramienta("parcelario_wms", "Anade al mapa el WMS del parcelario del Registro Inmobiliario (solo imagen)."),
    ia.herramienta("siuben", "Datos abiertos del SIUBEN. Sin conjunto busca; con conjunto (id o titulo) descarga.", {"consulta": _TXT, "conjunto": _TXT, "bbox": _BBOX}),
    ia.herramienta("iderd", "Capas oficiales WFS de IDERD o SINI. Sin capa lista; con capa (espacio:nombre) descarga.",
                   {"servicio": {"type": "string", "enum": ["iderd", "sini"]}, "consulta": _TXT, "capa": _TXT, "bbox": _BBOX}),
    ia.herramienta("hojas", "Hojas 1:50.000: familia 'sgn' (geologia) o 'topo'. Sin codigos lista por consulta o bbox; con codigos descarga (maximo 6).",
                   {"familia": {"type": "string", "enum": ["sgn", "topo"]}, "consulta": _TXT, "codigos": {"type": "array", "items": _TXT}, "bbox": _BBOX}, ["familia"]),
]
HERRAMIENTAS_IA += [
    ia.herramienta("componer_mapa", "Crea y exporta un diseno de mapa completo (titulo, cuadricula, escala, norte, leyenda, ubicacion, creditos) con el mapa activo. "
                   "Las capas se indican por su nombre en el mapa (usa listar_capas_mapa). No inventes autor, plan ni codigo: omitelos si el usuario no los dio.",
                   {n: _TXT for n in ("titulo", "subtitulo", "papel", "capa_encuadre", "ubicacion_pais", "ubicacion_local", "autor", "fuente", "proyecto", "codigo", "tabla", "campos", "formato")},
                   ["titulo"]),
]
HERRAMIENTA_CODIGO = ia.herramienta("ejecutar_arcpy", "Ejecuta codigo Python con arcpy dentro de ArcGIS Pro y devuelve lo impreso con print.", {"codigo": _TXT}, ["codigo"])


def _ejecutor(espacio, permitir_codigo):
    def ejecutar(nombre, a):
        region = _Region(a["bbox"]) if a.get("bbox") else None
        if nombre == "listar_capas_mapa":
            return ea.listar_capas_mapa()
        if nombre == "consultar_tabla":
            return ea.consultar_tabla(a.get("capa"), a.get("campos"), a.get("where", ""), a.get("limite", 20))
        if nombre == "sigeo_capas":
            return _correr(SigeoCapas, {})
        if nombre == "sigeo_descargar":
            return _correr(SigeoRD, {"capas": a.get("capas"), "region": region, "where": a.get("where"), "espacio": espacio, "prefijo": "sigeo"})
        if nombre == "geonames_buscar":
            destino = ea.destino_unico(comun.nombre_salida("geonames", a.get("clase") or a.get("codigo") or a.get("consulta")), espacio)
            texto = _correr(GeoNames, {"pais": a.get("pais") or "DO", "consulta": a.get("consulta"), "clase": a.get("clase"), "codigo": a.get("codigo"), "admin1": None,
                                       "poblacion_min": None, "region": region, "limite": a.get("limite") or 500, "salida": destino})
            ea.agregar_al_mapa(destino)
            return texto + "\nSalida: " + destino
        if nombre == "datagua_descargar":
            return _correr(Datagua, {"capa": a.get("capa"), "region": region, "carpetas": None, "espacio": espacio, "prefijo": "datagua"})
        if nombre == "soilgrids":
            modo = "Arena, limo y arcilla (%)" if str(a.get("producto", "")).startswith("porc") else "Clases de textura USDA"
            return _correr(SoilGrids, {"modo": modo, "region": region, "profundidades": a.get("profundidades") or ["0-5cm"], "estadistico": "mean", "espacio": espacio,
                                       "prefijo": "SoilGrids", "tabla_k": None, "rangos_k": None})
        if nombre == "one_buscar":
            return _correr(OneBuscar, {"consulta": a.get("consulta")})
        if nombre == "one_descargar":
            return _correr(OneDescargar, {"indicador": a.get("indicador"), "capa": a.get("capa"), "filtros": a.get("filtros"), "ultimo": a.get("ultimo", True),
                                          "region": region, "espacio": espacio})
        if nombre == "mineria_descargar":
            return _correr(Mineria, {"capas": a.get("capas"), "region": region, "titular": a.get("titular"), "mineral": a.get("mineral"), "espacio": espacio})
        if nombre == "parcelario_wms":
            return _correr(Parcelario, {})
        if nombre == "siuben":
            return _correr(Siuben, {"consulta": a.get("consulta"), "conjunto": a.get("conjunto"), "region": region, "espacio": espacio})
        if nombre == "iderd":
            return _correr(Iderd, {"servicio": a.get("servicio") or "iderd", "consulta": a.get("consulta"), "capa": a.get("capa"), "region": region, "espacio": espacio})
        if nombre == "hojas":
            return _correr(HojasTopograficas if a.get("familia") == "topo" else HojasGeologia,
                           {"consulta": a.get("consulta"), "region": region, "codigos": a.get("codigos"), "convertir": True})
        if nombre == "componer_mapa":
            valores = {k: a.get(k) for k in ("titulo", "subtitulo", "capa_encuadre", "ubicacion_pais", "ubicacion_local", "autor", "fuente", "proyecto", "codigo", "tabla", "campos")}
            valores.update(papel=a.get("papel") or "A3", formato=a.get("formato") or "PDF")
            return _correr(ComponerMapa, valores)
        if nombre == "ejecutar_arcpy" and permitir_codigo:
            return ea.ejecutar_codigo(a.get("codigo") or "")
        raise comun.EntradaError("Herramienta no disponible: %s" % nombre)

    return ejecutar


class AsistenteIA(_Base):
    def __init__(self):
        self.label = "Asistente IA"
        self.description = ("Pide en lenguaje normal: el modelo que elijas consulta las capas del mapa y usa las herramientas de datos de esta caja. "
                            "Se envian al proveedor elegido tu pedido, nombres de capas y campos y las filas que consulte (con Ollama todo queda en tu equipo). "
                            "El uso lo cobra cada proveedor. Si permites ejecutar codigo, el modelo puede modificar o borrar datos sin pedir confirmacion.")

    def getParameterInfo(self):
        d = ia.PROVIDERS["anthropic"]
        espacio = _param("espacio", "Geodatabase de salida", "DEWorkspace")
        espacio.value = ea.geodatabase_por_defecto()
        return [_param("proveedor", "Proveedor", "GPString", lista=ia.etiquetas(), defecto=d["label"]),
                _param("modelo", "Modelo", "GPString", obligatorio=False, lista=d["models"], defecto=d["models"][0]),
                _param("otro_modelo", "Otro modelo (escribe su id; manda sobre la lista)", "GPString", obligatorio=False),
                _param("pedido", "Que quieres hacer", "GPString"),
                _param("clave", "API key (dejala vacia si ya esta guardada)", "GPStringHidden", obligatorio=False),
                _param("recordar", "Recordar la clave en este equipo (cifrada con Windows)", "GPBoolean", obligatorio=False, defecto=True),
                _param("continuar", "Continuar la conversacion anterior", "GPBoolean", obligatorio=False, defecto=False),
                _param("permitir_codigo", "Permitir que ejecute codigo ArcPy (puede cambiar o borrar datos)", "GPBoolean", obligatorio=False, defecto=False),
                espacio,
                _param("url_base", "URL base (solo Qwen, Ollama o Personalizado)", "GPString", obligatorio=False)]

    def updateParameters(self, parametros):
        p = _por_nombre(parametros)
        if not p["proveedor"].valueAsText:
            return
        try:
            modelos = ia.PROVIDERS[ia.id_de_etiqueta(p["proveedor"].valueAsText)]["models"]
        except ia.ApiError:
            return
        proveedor = ia.id_de_etiqueta(p["proveedor"].valueAsText)
        escrita = str(p["clave"].value or "").strip() if p["clave"].value else ""
        clave = ia.buscar_clave(os.path.join(os.environ["RD_DATOS_DIR"], "claves.json"), proveedor, escrita)
        modelos = ia.modelos_de_cuenta(proveedor, clave, p["url_base"].valueAsText or "")
        if list(p["modelo"].filter.list) != list(modelos):
            actual = p["modelo"].valueAsText
            p["modelo"].filter.list = list(modelos)
            p["modelo"].value = actual if actual in modelos else (modelos[0] if modelos else None)

    def updateMessages(self, parametros):
        p = _por_nombre(parametros)
        ws = p["espacio"].valueAsText
        if ws and not ea.es_gdb(ws):
            p["espacio"].setErrorMessage("Elige una geodatabase (.gdb).")
        if p["proveedor"].valueAsText and not p["clave"].value:
            try:
                proveedor = ia.id_de_etiqueta(p["proveedor"].valueAsText)
            except ia.ApiError:
                return
            if ia.buscar_clave(os.path.join(os.environ["RD_DATOS_DIR"], "claves.json"), proveedor):
                p["clave"].setWarningMessage("Ya hay una clave para este proveedor: deja el campo vacio. Escribe otra solo si quieres cambiarla.")

    def execute(self, parametros, messages):
        p = _por_nombre(parametros)

        def trabajo():
            proveedor = ia.id_de_etiqueta(_texto(p, "proveedor"))
            modelo = _texto(p, "otro_modelo") or _texto(p, "modelo")
            if not modelo:
                raise comun.EntradaError("Elige un modelo o escribe su id en 'Otro modelo'.")
            base = os.environ["RD_DATOS_DIR"]
            os.makedirs(base, exist_ok=True)
            claves, charla = os.path.join(base, "claves.json"), os.path.join(base, "conversacion.json")
            escrita = str(p["clave"].value or "").strip()
            cliente = ia.Cliente(proveedor, ia.buscar_clave(claves, proveedor, escrita), _texto(p, "url_base"))
            codigo = bool(p["permitir_codigo"].value)
            def recordar():
                if escrita and p["recordar"].value:
                    try:
                        ia.guardar_clave(claves, proveedor, escrita)
                        messages.addMessage("Clave guardada (cifrada) en este equipo: la proxima vez deja el campo vacio.")
                    except ia.ApiError as exc:
                        messages.addWarningMessage(str(exc))

            try:
                historial = ia.cargar_conversacion(charla, proveedor, modelo) if p["continuar"].value else []
                messages.addMessage("%s / %s%s" % (cliente.info["label"], modelo, " (continua la conversacion)" if historial else ""))
                texto, mensajes, usos = ia.conversar(
                    cliente, modelo, _texto(p, "pedido"), HERRAMIENTAS_IA + ([HERRAMIENTA_CODIGO] if codigo else []),
                    _ejecutor(p["espacio"].valueAsText, codigo), historial=historial, sistema=ia.SISTEMA + (ia.CON_CODIGO if codigo else ia.SIN_CODIGO),
                    avisar=messages.addMessage, cancelado=lambda: bool(getattr(arcpy.env, "isCancelled", False)))
                messages.addMessage("\n===== RESPUESTA =====\n" + texto)
                messages.addMessage("Tokens: %d de entrada, %d de salida." % (usos["input_tokens"], usos["output_tokens"]))
                ia.guardar_conversacion(charla, proveedor, modelo, mensajes)
            except Exception as exc:
                if getattr(exc, "status", None) not in (401, 403):  # la clave no fue rechazada: se conserva
                    recordar()
                raise
            recordar()

        _ejecutar(messages, trabajo)
