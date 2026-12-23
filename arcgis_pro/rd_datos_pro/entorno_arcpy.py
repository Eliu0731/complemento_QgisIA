"""Funciones que usan arcpy (solo dentro de ArcGIS Pro). Lo puro esta en comun.py."""
import json
import os

import arcpy

from . import comun


def extent_a_bbox(valor):
    """Parametro Extent -> [oeste, sur, este, norte] en EPSG:4326 (proyecta si hace falta) o None."""
    r = comun.region_de_valor(valor)
    if r is None:
        return None
    sr = getattr(valor, "spatialReference", None)
    codigo = getattr(sr, "factoryCode", 0) if sr is not None else 0
    if sr is not None and getattr(sr, "name", "Unknown") not in ("", "Unknown") and codigo != 4326:
        try:
            e = valor.polygon.projectAs(arcpy.SpatialReference(4326)).extent
            return [float(e.XMin), float(e.YMin), float(e.XMax), float(e.YMax)]
        except Exception as exc:  # noqa: BLE001
            raise comun.EntradaError("No pude pasar la region a EPSG:4326 (%s). Usa una extension en WGS 84 o una capa en otro sistema con transformacion definida." % exc)
    return [r[0], r[1], r[2], r[3]]


def carpeta_temporal():
    return arcpy.env.scratchFolder or os.environ.get("TEMP") or os.path.expanduser("~")


def es_gdb(ruta):
    return str(ruta or "").lower().rstrip("\\/").endswith(".gdb")


def destino_unico(nombre, espacio):
    """Ruta completa libre dentro del espacio de trabajo (sin pisar nada)."""
    return arcpy.CreateUniqueName(nombre, espacio)


def geojson_a_clase(features, destino, nombre_tmp="rd_datos"):
    """Entidades GeoJSON -> clase de entidades (JSON To Features sobre un .geojson normalizado). Devuelve el numero de entidades."""
    feats, _ = comun.preparar_geojson(features)
    geom = comun.tipo_geometria(feats)
    ruta = comun.escribir_geojson(os.path.join(carpeta_temporal(), comun.nombre_salida(nombre_tmp) + ".geojson"), feats)
    try:
        arcpy.conversion.JSONToFeatures(ruta, destino, geom)
    finally:
        try:
            os.remove(ruta)
        except OSError:
            pass
    try:
        if arcpy.Describe(destino).spatialReference.name in ("", "Unknown"):
            arcpy.management.DefineProjection(destino, arcpy.SpatialReference(4326))
    except Exception:  # noqa: BLE001
        pass
    return int(str(arcpy.management.GetCount(destino)[0]))


def leer_geojson(ruta):
    with open(ruta, encoding="utf-8") as fh:
        return json.load(fh)["features"]


# ---------------------------------------------------------------- rasters
def leer_raster(ruta):
    """GeoTIFF -> (array numpy, esquina inferior izquierda, ancho de celda, alto de celda)."""
    r = arcpy.Raster(ruta)
    arr = arcpy.RasterToNumPyArray(r)
    return arr, arcpy.Point(r.extent.XMin, r.extent.YMin), r.meanCellWidth, r.meanCellHeight


def guardar_raster(arr, esquina, ancho, alto, destino, sin_dato=None):
    """Guarda un array como raster (EPSG:4326) y devuelve la ruta."""
    r = arcpy.NumPyArrayToRaster(arr, esquina, ancho, alto, sin_dato)
    r.save(destino)
    arcpy.management.DefineProjection(destino, arcpy.SpatialReference(4326))
    return destino


def tabla_clases(destino, etiquetas):
    """Tabla de atributos del raster de clases: campo 'Clase' con el nombre de cada valor {codigo: etiqueta}."""
    arcpy.management.BuildRasterAttributeTable(destino, "Overwrite")
    if "Clase" not in [f.name for f in arcpy.ListFields(destino)]:
        arcpy.management.AddField(destino, "Clase", "TEXT", field_length=60)
    with arcpy.da.UpdateCursor(destino, ["Value", "Clase"]) as cur:
        for fila in cur:
            fila[1] = etiquetas.get(int(fila[0]), "")
            cur.updateRow(fila)


# ---------------------------------------------------------------- mapa (mejor esfuerzo: no debe romper la herramienta)
def agregar_al_mapa(ruta):
    try:
        aprx = arcpy.mp.ArcGISProject("CURRENT")
        mapa = aprx.activeMap
        if mapa is None:
            return None
        return mapa.addDataFromPath(ruta)
    except Exception:  # noqa: BLE001
        return None


def simbologia_clases(capa, campo, colores):
    """Colores por valor unico {etiqueta: (r, g, b)}. Devuelve True si se aplico."""
    try:
        sym = capa.symbology
        sym.updateColorizer("RasterUniqueValueColorizer")
        sym.colorizer.field = campo
        for grupo in sym.colorizer.groups:
            for item in grupo.items:
                rgb = colores.get(item.label)
                if rgb:
                    item.color = {"RGB": [int(rgb[0]), int(rgb[1]), int(rgb[2]), 100]}
        capa.symbology = sym
        return True
    except Exception:  # noqa: BLE001
        return False


# ---------------------------------------------------------------- Asistente IA: mapa, tablas y codigo
def geodatabase_por_defecto():
    try:
        return arcpy.mp.ArcGISProject("CURRENT").defaultGeodatabase
    except Exception:  # noqa: BLE001
        return getattr(arcpy.env, "workspace", None)


def _capas_del_mapa():
    mapa = arcpy.mp.ArcGISProject("CURRENT").activeMap
    if mapa is None:
        raise RuntimeError("No hay un mapa activo: abre un mapa en ArcGIS Pro.")
    return [c for c in mapa.listLayers() if not c.isGroupLayer and not c.isBasemapLayer]


def _capa(nombre):
    capas = _capas_del_mapa()
    for c in capas:
        if c.name == nombre:
            return c
    raise RuntimeError("No hay una capa '%s' en el mapa. Capas: %s" % (nombre, ", ".join(c.name for c in capas)))


def listar_capas_mapa():
    salida = []
    for c in _capas_del_mapa():
        info = {"nombre": c.name}
        try:
            d = arcpy.Describe(c)
            info["tipo"] = getattr(d, "shapeType", None) or d.dataType
            sr = getattr(d, "spatialReference", None)
            info["crs"] = getattr(sr, "name", None)
            if c.isFeatureLayer:
                info["entidades"] = int(str(arcpy.management.GetCount(c)[0]))
                info["campos"] = [f.name for f in arcpy.ListFields(c)][:40]
        except Exception as exc:  # noqa: BLE001
            info["aviso"] = str(exc)[:200]
        salida.append(info)
    return json.dumps(salida, ensure_ascii=False)


def consultar_tabla(capa, campos=None, where="", limite=20):
    c = _capa(capa)
    campos = list(campos or [f.name for f in arcpy.ListFields(c) if f.type != "Geometry"][:15])
    limite = max(1, min(int(limite or 20), 50))
    filas, total = [], 0
    with arcpy.da.SearchCursor(c, campos, where or None) as cursor:
        for fila in cursor:
            total += 1
            if len(filas) < limite:
                filas.append(dict(zip(campos, fila)))
    return json.dumps({"capa": capa, "filas_que_cumplen": total, "filas": filas}, ensure_ascii=False, default=str)


DISENO_PROHIBIDO = ("createLayout", "createMapFrame", "createMapSurroundElement", "createTableFrameElement", "createTextElement", "createPictureElement",
                   "createGraphicElement", "listLayouts", "importDocument", "getDefinition", "setDefinition", "openView", "exportToPDF", "exportToPNG")


def ejecutar_codigo(codigo):
    """Ejecuta ArcPy y devuelve lo impreso. Solo se ofrece al modelo si el usuario marco la casilla."""
    import contextlib
    import io

    # tocar disenos por codigo cerro ArcGIS Pro (fallo de LayoutCore.dll): para eso esta la herramienta componer_mapa
    if any(x.lower() in codigo.lower() for x in DISENO_PROHIBIDO):
        raise RuntimeError("No se permite crear ni modificar disenos (layouts) con codigo: puede cerrar ArcGIS Pro. Usa componer_mapa; si falla, informa el error al usuario.")
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        exec(compile(codigo, "<asistente>", "exec"), {"arcpy": arcpy, "os": os, "json": json})  # noqa: S102
    return buf.getvalue() or "Ejecutado sin salida (usa print para ver resultados)."


# ---------------------------------------------------------------- WMS y PDF
def agregar_wms(url):
    try:
        mapa = arcpy.mp.ArcGISProject("CURRENT").activeMap
        return mapa.addDataFromPath(url, "WMS")
    except Exception:  # noqa: BLE001
        return None


def pdf_a_tiff(pdf, dpi=200):
    """GeoPDF -> GeoTIFF con la herramienta PDF To TIFF de Pro (conserva la georreferencia del PDF)."""
    tif = os.path.splitext(pdf)[0] + ".tif"
    if not os.path.isfile(tif):
        arcpy.conversion.PDFToTIFF(pdf, tif, resolution=dpi, geotiff_tags="GEOTIFF_TAGS")
    return tif
