"""Despacho de herramientas y comandos. La descarga y lectura de cada fuente es la misma del complemento de QGIS."""
import os
import time

from rustgis_plugin import ToolOutput, geojson, host

import comun
import fuentes_rd as rd
from qgis_claude_agent import soilgrids_core as sc
from rd_datos_mcp import herramientas as h
from rd_datos_mcp._nucleo import carpeta_datos

from . import dem
from . import nisar
from . import salida as s
from . import suelos


def _cita(out, r):
    if r.get("cita"):
        out.message("Fuente: %s" % r["cita"])


# ================================================================ Republica Dominicana
def sigeo_capas(req):
    r = h.sigeo_capas()
    out = ToolOutput()
    s.tabla(out, "SIGEO RD capas", r["capas"])
    for c in r["capas"]:
        out.message("%s  %s (%s)" % (c["id"], c["nombre"], c["geometria"]))
    out.message(r["nota"])
    _cita(out, r)
    return out


def sigeo_descargar(req):
    capas, where, bbox = s.lista(req, "capas"), s.texto(req, "where"), s.zona(req)
    if not capas:
        raise comun.EntradaError("Indica al menos una capa (mira 'SIGEO RD: listar capas').")
    if where and len(capas) > 1:
        raise comun.EntradaError("El filtro por atributos solo se puede usar con una capa.")
    out, fallos, r = ToolOutput(), [], None
    for capa in capas:
        host.progress("SIGEO RD: descargando %s" % capa)
        try:
            r = h.sigeo_descargar(capa, bbox, where)
        except h.HerramientaError as exc:
            fallos.append("%s: %s" % (capa, exc))
            out.message("AVISO " + fallos[-1])
            continue
        s.capa_de_archivo(out, "SIGEO " + r["capa"], r["archivo"])
        if r.get("aviso"):
            out.message("AVISO " + r["aviso"])
    if r is None:
        raise comun.EntradaError("No se pudo descargar ninguna capa. " + " | ".join(fallos))
    _cita(out, r)
    return out


def one_buscar(req):
    consulta = s.texto(req, "consulta")
    if not consulta:
        raise comun.EntradaError("Escribe que buscar (p. ej. poblacion, pobreza, municipios).")
    r = rd.one_buscar(consulta)
    out = ToolOutput()
    if r["indicadores"]:
        s.tabla(out, "ONE indicadores", r["indicadores"])
    if r["capas"]:
        s.tabla(out, "ONE capas", r["capas"])
    for i in r["indicadores"]:
        out.message("indicador %s: %s (%s)" % (i["id"], i["titulo"], i["unidad"]))
    for c in r["capas"]:
        out.message("capa %s: %s" % (c["capa"], c["titulo"]))
    if not (r["indicadores"] or r["capas"]):
        out.message("Sin coincidencias para '%s'." % consulta)
    _cita(out, r)
    return out


def one_descargar(req):
    indicador, capa = s.numero(req, "indicador"), s.texto(req, "capa")
    if bool(indicador) == bool(capa):
        raise comun.EntradaError("Indica el id de un indicador O el nombre de una capa (uno de los dos).")
    out = ToolOutput()
    if capa:
        r = rd.one_capa(capa, s.zona(req))
        s.capa_de_archivo(out, "ONE " + r["nombre"], r["archivo"])
        _cita(out, r)
        return out
    filtros = {}
    for parte in [x for x in s.texto(req, "filtros").split(";") if x.strip()]:
        if "=" not in parte:
            raise comun.EntradaError("Filtro mal escrito '%s': usa Dimension=valor." % parte.strip())
        k, v = parte.split("=", 1)
        filtros.setdefault(k.strip(), []).extend(x.strip() for x in v.split(",") if x.strip())
    r = rd.one_indicador(indicador, filtros, bool(req.params.get("ultimo", True)))
    if r["archivo"]:
        s.capa_de_archivo(out, "ONE " + r["nombre"], r["archivo"])
        for campo, etiqueta in r["columnas"].items():
            out.message("campo %s = %s" % (campo, etiqueta))
    out.message("Unidad: %s. Tabla completa: %s" % (r.get("unidad"), r["csv"]))
    for a in r["avisos"]:
        out.message("AVISO " + a)
    _cita(out, r)
    return out


def mineria(req):
    capas = s.lista(req, "capas") or ["concesiones"]
    r = rd.mineria_descargar(capas, s.zona(req), s.texto(req, "titular"), s.texto(req, "mineral"))
    out = ToolOutput()
    for c in r["capas"]:
        s.capa_de_archivo(out, "DGM " + c["titulo"], c["archivo"])
    for a in r["avisos"]:
        out.message("AVISO " + a)
    _cita(out, r)
    return out


def siuben(req):
    conjunto, out = s.texto(req, "conjunto"), ToolOutput()
    if conjunto:
        r = rd.siuben_descargar(conjunto, s.zona(req))
        s.capa_de_archivo(out, "SIUBEN " + r["nombre"], r["archivo"])
        if r["en_servicio"] > r["entidades"]:
            out.message("AVISO: se descargaron %d de %d; acota con la zona." % (r["entidades"], r["en_servicio"]))
    else:
        r = rd.siuben_buscar(s.texto(req, "consulta"))
        s.tabla(out, "SIUBEN conjuntos", r["conjuntos"])
        for c in r["conjuntos"]:
            out.message("%s: %s" % (c["id"], c["titulo"]))
    _cita(out, r)
    return out


def iderd(req):
    servicio, capa, out = s.texto(req, "servicio") or "iderd", s.texto(req, "capa"), ToolOutput()
    servicio = servicio.lower()
    if capa:
        r = rd.ide_descargar(servicio, capa, s.zona(req))
        s.capa_de_archivo(out, "%s %s" % (servicio.upper(), r["nombre"]), r["archivo"])
        if r.get("en_servicio") and r["en_servicio"] > r["entidades"]:
            out.message("AVISO: se descargaron %d de %d; acota con la zona." % (r["entidades"], r["en_servicio"]))
    else:
        r = rd.ide_capas(servicio, s.texto(req, "consulta"))
        s.tabla(out, "%s capas" % servicio.upper(), r["capas"])
        out.message("%d de %d capas coinciden." % (r["coinciden"], r["total"]))
        for c in r["capas"]:
            out.message("%s: %s" % (c["capa"], c["titulo"]))
    _cita(out, r)
    return out


def hojas(req):
    familia = "topo" if s.texto(req, "familia").lower().startswith("topo") else "sgn"
    codigos, bbox = s.lista(req, "codigos"), s.zona(req)
    elegidas = rd.hojas(familia, s.texto(req, "consulta"), bbox, codigos)
    cita = rd.dm.CITA_NGA if familia == "topo" else rd.dm.CITA_SGN
    nombre_familia = "topograficas" if familia == "topo" else "geologicas"
    out = ToolOutput()
    if not codigos:
        s.tabla(out, "Hojas " + nombre_familia, [{"codigo": x["codigo"], "nombre": x["nombre"], "url": x["url"]} for x in elegidas])
        for x in elegidas[:80]:
            out.message("%s %s" % (x["codigo"], x["nombre"]))
        out.message("%d hojas. Para descargar, vuelve a ejecutar con sus codigos (maximo %d)." % (len(elegidas), rd.dm.MAX_SHEETS))
    else:
        if len(elegidas) > rd.dm.MAX_SHEETS:
            raise comun.EntradaError("Son %d hojas; maximo %d por vez." % (len(elegidas), rd.dm.MAX_SHEETS))
        hechas = []
        for x in elegidas:
            host.progress("Descargando hoja %s %s" % (x["codigo"], x["nombre"]))
            ruta = rd.descargar_hoja(familia, x)
            hechas.append((ruta, "Hoja %s %s" % (x["codigo"], x["nombre"])))
            out.message("%s %s -> %s" % (x["codigo"], x["nombre"], ruta))
        s.registrar(hechas)
        out.message("Para verlas en el mapa usa el comando 'Anadir ultima descarga'. Una hoja sin coordenadas se abre como escaneo: georreferenciala.")
    out.message("Fuente: " + cita)
    return out


def datagua(req):
    elegida = s.texto(req, "capa").lower()
    capa = "curvas_idf" if "idf" in elegida else "estaciones"
    r = h.datagua_descargar(capa, s.zona(req), s.lista(req, "carpetas"))
    out = ToolOutput()
    for c in r["capas"]:
        s.capa_de_archivo(out, c["capa"], c["archivo"])
    out.message("%s (%s)" % (r["mapa"], r["origen"]))
    _cita(out, r)
    return out


# ================================================================ fuentes globales
def geonames(req):
    r = h.geonames_buscar(pais=s.texto(req, "pais") or "DO", consulta=s.texto(req, "consulta"), clase=s.texto(req, "clase")[:1].strip("—-"),
                          codigo=s.texto(req, "codigo"), admin1=s.texto(req, "admin1"), poblacion_min=s.numero(req, "poblacion_min", 0),
                          bbox=s.zona(req), exacto=bool(req.params.get("exacto")), limite=s.numero(req, "limite", 500))
    out = ToolOutput()
    if "archivo" not in r:
        out.message(r.get("aviso") or "Sin coincidencias.")
        return out
    s.capa_de_archivo(out, r["nombre_sugerido"], r["archivo"])
    if r.get("aviso"):
        out.message("AVISO " + r["aviso"])
    out.message(r["altura"])
    _cita(out, r)
    return out


def soilgrids(req):
    bbox = s.zona(req, obligatoria=True)
    texturas = not s.texto(req, "producto").lower().startswith("arena")
    prof = s.texto(req, "profundidad") or "0-5cm"
    estadistico = s.texto(req, "estadistico") or "mean"
    k_texto, rangos_texto = s.texto(req, "tabla_k"), s.texto(req, "rangos_k")
    k_por_clase = sc.table_k(comun.parse_k(k_texto)) if (texturas and k_texto) else {}
    rangos = sc.clean_ranges(comun.parse_rangos(rangos_texto)) if (texturas and rangos_texto) else []
    if rangos_texto and not k_por_clase:
        raise comun.EntradaError("Los rangos de K necesitan la tabla de K por clase (y solo aplican a las clases de textura).")
    host.progress("SoilGrids: descargando arena, limo y arcilla (%s)" % prof)
    r = h.soilgrids_descargar(bbox, variables=list(sc.VARIABLES), profundidades=[prof], estadistico=estadistico)
    crudos = {a["variable"]: a["archivo"] for a in r["archivos"]}
    carpeta, sello = carpeta_datos("soilgrids"), time.strftime("%Y%m%d_%H%M%S")

    def destino(*partes):
        return sc.free_name(carpeta, comun.nombre_salida("SoilGrids", *partes, sello) + ".tif")

    out = ToolOutput()
    host.progress("SoilGrids: calculando")
    if texturas:
        hechas, conteo, conteo_k = suelos.texturas(crudos, destino("textura_USDA", prof), k_por_clase, rangos,
                                                   destino("K_cm_h", prof), destino("K_clases", prof))
        out.message("Pixeles por clase de textura: " + ", ".join("%s=%d" % (k, v) for k, v in conteo.items() if v))
        out.message("Codigos: " + ", ".join("%d=%s" % (c, es) for c, _, es, _ in sc.TEXTURAS))
        if k_por_clase:
            out.message("K asignada con la tabla que diste (cm/h): cita su fuente. Es una estimacion por clase, no una medida.")
            if conteo_k:
                out.message("Pixeles por rango de K: " + ", ".join("%s=%d" % kv for kv in conteo_k.items()))
    else:
        hechas = suelos.porcentajes(crudos, lambda var: destino(sc.NOMBRES_VAR[var], prof, "pct"))
    hechas = [(ruta, "SoilGrids %s %s" % (nombre, prof)) for ruta, nombre in hechas]
    s.registrar(hechas)
    for ruta, nombre in hechas:
        out.message("%s -> %s" % (nombre, ruta))
    out.message("Para verlos en el mapa usa el comando 'Anadir ultima descarga'. Valores modelados a 250 m, no mediciones.")
    _cita(out, r)
    return out


def gem15(req):
    bbox = s.zona(req, obligatoria=True)
    producto = "dsm" if s.texto(req, "producto").lower().startswith("superficie") else "dtm"
    epsg = 4326 if s.texto(req, "crs").lower().startswith("wgs") else None
    destino = sc.free_name(carpeta_datos("gem15"), comun.nombre_salida("GEM15", producto, time.strftime("%Y%m%d_%H%M%S")) + ".tif")
    host.progress("GEM-15: buscando las celdas")
    r = dem.recortar(bbox, producto, destino, epsg=epsg, progreso=lambda pct: host.progress("GEM-15: descargando %d %%" % pct))
    nombre = "DEM 15 m GEM-15 %s" % producto.upper()
    s.registrar([(destino, nombre)])
    out = ToolOutput()
    out.message("%s: %d x %d pixeles (%s), alturas de %s a %s m -> %s" % (nombre, r["ancho"], r["alto"], r["crs"], r["min"], r["max"], destino))
    if r["validos_pct"] < 100:
        out.message("El %.1f %% de los pixeles no tiene dato (huecos del propio GEM-15, a menudo en cauces, agua o mar). "
                    "Rellenalos antes de calcular drenaje o cuencas." % (100 - r["validos_pct"]))
    if r["sin_cobertura"]:
        out.message("Sin cobertura GEM-15 en las celdas: %s" % ", ".join(r["sin_cobertura"]))
    if producto == "dsm":
        out.message("El DSM incluye arboles y edificios: no lo uses para pendientes ni hidrologia.")
    out.message("Para verlo en el mapa usa el comando 'Anadir ultima descarga'.")
    _cita(out, r)
    return out


def iearth(req):
    bbox = s.zona(req, obligatoria=True)
    anios = s.lista(req, "anios") or ["2020"]
    r = h.iearth_buscar(bbox, anios, carpeta=s.texto(req, "carpeta"))
    out = ToolOutput()
    huellas = []
    for anio, datos in r["anios"].items():
        for m in datos["mosaicos"]:
            if m.get("huella"):
                o, sur, e, n = m["huella"]
                huellas.append(geojson.feature(geojson.polygon([[o, sur], [e, sur], [e, n], [o, n]]),
                                               {"anio": int(anio), "archivo": m["archivo"], "mb": m["mb"], "en_disco": "si" if m["en_disco"] else "no"}))
        if datos.get("aviso"):
            out.message("AVISO %s: %s" % (anio, datos["aviso"]))
    if huellas:
        out.layer("iEarth GAIA mosaicos", geojson.collection(huellas))
    out.message("Mosaicos: %d (%.1f MB). Faltan por descargar: %d." % (r["mosaicos_totales"], r["tamano_total_mb"], r["faltan_por_descargar"]))
    for clave in ("lista_archivos", "como_descargar", "siguiente"):
        if r.get(clave):
            out.message(str(r[clave]))
    _cita(out, r)
    return out


HERRAMIENTAS = {
    "sigeo-capas": sigeo_capas, "sigeo-descargar": sigeo_descargar, "one-buscar": one_buscar, "one-descargar": one_descargar,
    "mineria": mineria, "siuben": siuben, "iderd": iderd, "hojas": hojas, "datagua": datagua,
    "geonames": geonames, "soilgrids": soilgrids, "iearth": iearth, "gem15": gem15,
    "nisar-buscar": nisar.buscar, "nisar-humedad": nisar.humedad, "nisar-radar": nisar.radar, "nisar-humedad-gee": nisar.humedad_gee,
}


# ================================================================ comandos (pueden pedir cosas a RustGIS)
def anadir_descarga(req):
    archivos = s.leer_registro()
    if not archivos:
        raise comun.EntradaError("No hay ninguna descarga pendiente de anadir (GEM-15, NISAR, SoilGrids y las hojas 1:50.000 dejan archivos).")
    hechos, fallos = [], []
    for a in archivos:
        if not os.path.isfile(a["ruta"]):
            fallos.append("%s: ya no existe" % a["ruta"])
            continue
        try:
            r = host.run("layer.addData", {"path": a["ruta"], "name": a["nombre"]})
            hechos.append(a["nombre"])
            if isinstance(r, dict) and r.get("layer") is not None:
                nisar.estilo(r["layer"], a["nombre"], a["ruta"])
        except Exception as exc:  # noqa: BLE001 - una capa que falla no debe parar las demas
            fallos.append("%s: %s" % (a["nombre"], exc))
    if not hechos:
        raise comun.EntradaError("No se pudo anadir nada. " + " | ".join(fallos))
    host.notify("RD Datos: %d capas anadidas." % len(hechos))
    return {"anadidas": hechos, "fallos": fallos}


def parcelario(req):
    clave = str(req.params.get("capa") or "aprobadas").strip()
    capa = next((l for l in rd.ct.RI_LAYERS if clave.lower() in (l["key"], l["nombre"].lower(), l["typename"].lower())), None)
    if capa is None:
        raise comun.EntradaError("Capa no valida. Usa: " + ", ".join(l["key"] for l in rd.ct.RI_LAYERS))
    r = host.run("service.add", {"url": rd.ct.RI_WMS, "type": "wms", "layer": capa["typename"], "name": capa["nombre"]})
    nota = ("Es el WMS publico del Registro Inmobiliario: solo imagen, informacion referencial. La consulta y descarga de parcelas "
            "tiene una verificacion que debes hacer tu en %s." % rd.ct.RI_VIEWER)
    return {"capa": capa["nombre"], "resultado": r, "report": "%s anadida al mapa. %s" % (capa["nombre"], nota)}


COMANDOS = {"anadir-descarga": anadir_descarga, "parcelario": parcelario, "nisar-ver": nisar.ver, "cuenta-earthdata": nisar.cuenta}


def manejar(req):
    tabla = HERRAMIENTAS if req.kind == "tool" else COMANDOS
    funcion = tabla.get(req.id)
    if funcion is None:
        raise ValueError("No existe '%s' en RD Datos." % req.id)
    return funcion(req)
