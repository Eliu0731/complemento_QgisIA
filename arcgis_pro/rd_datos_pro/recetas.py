"""Prepara un mapa tematico (dentro de un proyecto copia) a partir de una receta JSON: recorta a una unidad territorial,
disuelve por categoria, calcula hectareas y porcentaje y aplica colores y nombres claros. Usa arcpy."""
import os
import unicodedata

import arcpy


def plano(t):
    return "".join(c for c in unicodedata.normalize("NFD", str(t or "")) if not unicodedata.combining(c)).strip().lower()


def buscar_unidad(fuente, valor):
    """(campo, geometria, valor tal como esta escrito) de la primera entidad que tenga un campo de texto igual a valor (sin tildes ni mayusculas)."""
    campos = [f.name for f in arcpy.ListFields(fuente) if f.type == "String"]
    with arcpy.da.SearchCursor(fuente, ["SHAPE@"] + campos) as cursor:
        for fila in cursor:
            for campo, v in zip(campos, fila[1:]):
                if plano(v) == plano(valor):
                    return campo, fila[0], v
    raise RuntimeError("No encontre '%s' en %s" % (valor, fuente))


def _simbolo(capa, relleno, borde, ancho):
    sim = capa.symbology
    sim.renderer.symbol.color = {"RGB": relleno}
    sim.renderer.symbol.outlineColor = {"RGB": borde}
    sim.renderer.symbol.outlineWidth = ancho
    capa.symbology = sim


def preparar(aprx, receta, datos, gdb):
    """Crea en aprx un mapa nuevo receta['mapa'] y devuelve las opciones que necesita componer()."""
    if not arcpy.Exists(gdb):
        arcpy.management.CreateFileGDB(os.path.dirname(gdb), os.path.basename(gdb))
    sr = arcpy.SpatialReference(int(receta.get("epsg", 32619)))
    provincias = None
    for m in aprx.listMaps():
        for c in m.listLayers():
            if c.name == receta["capa_unidades"]:
                provincias = c.dataSource
    if provincias is None:
        raise RuntimeError("El proyecto no tiene la capa %s" % receta["capa_unidades"])
    campo_nombre, forma, nombre_unidad = buscar_unidad(provincias, receta["unidad"])

    limite = arcpy.CreateUniqueName("limite", gdb)
    arcpy.management.CreateFeatureclass(gdb, os.path.basename(limite), "POLYGON", spatial_reference=sr)
    with arcpy.da.InsertCursor(limite, ["SHAPE@"]) as cursor:
        cursor.insertRow([forma.projectAs(sr)])

    arcpy.env.workspace = datos
    clases = arcpy.ListFeatureClasses()
    if not clases:
        raise RuntimeError("No hay capas en %s" % datos)
    recorte = arcpy.CreateUniqueName("recorte", gdb)
    arcpy.analysis.Clip(os.path.join(datos, clases[0]), limite, recorte)
    resumen = arcpy.CreateUniqueName("resumen", gdb)
    arcpy.management.Dissolve(recorte, resumen, receta["campo"])
    for nombre, alias, largo in (("CLASE", "Clase", 60), ("HECTAREAS", "Hectáreas", 20), ("PORCIENTO", "%", 10)):
        arcpy.management.AddField(resumen, nombre, "TEXT", field_length=largo, field_alias=alias)
    etiquetas = {v: e for v, e, _ in receta["clases"]}
    with arcpy.da.SearchCursor(resumen, ["SHAPE@AREA"]) as cursor:
        total = sum(f[0] for f in cursor) or 1.0
    with arcpy.da.UpdateCursor(resumen, [receta["campo"], "SHAPE@AREA", "CLASE", "HECTAREAS", "PORCIENTO"]) as cursor:
        for fila in cursor:
            fila[2] = etiquetas.get(fila[0], fila[0])
            fila[3] = "{:,}".format(int(round(fila[1] / 10000.0)))
            fila[4] = "{:.1f}".format(100.0 * fila[1] / total)
            cursor.updateRow(fila)
    filas = int(arcpy.management.GetCount(resumen)[0])

    mapa = aprx.createMap(receta["mapa"], "MAP")
    for c in mapa.listLayers():
        mapa.removeLayer(c)
    mapa.spatialReference = sr

    contexto = mapa.addDataFromPath(provincias)
    contexto.name = "Otras provincias"
    _simbolo(contexto, [236, 236, 232, 100], [130, 130, 130, 100], 0.7)
    for etiqueta in contexto.listLabelClasses():
        etiqueta.expression = "$feature." + campo_nombre
        # la unidad ya va en el titulo: su nombre no se escribe encima de las clases
        etiqueta.SQLQuery = "%s <> '%s'" % (campo_nombre, str(nombre_unidad).replace("'", "''"))
    contexto.showLabels = True

    tema = mapa.addDataFromPath(resumen)
    tema.name = receta["titulo_capa"]
    sim = tema.symbology
    sim.updateRenderer("UniqueValueRenderer")
    sim.renderer.fields = [receta["campo"]]
    colores = {v: c for v, _, c in receta["clases"]}
    for grupo in sim.renderer.groups:
        grupo.heading = receta.get("encabezado", "")
        for item in grupo.items:
            valor = item.values[0][0]
            item.symbol.color = {"RGB": list(colores.get(valor, [180, 180, 180])) + [100]}
            item.symbol.outlineColor = {"RGB": [110, 110, 110, 100]}
            item.symbol.outlineWidth = 0.2
            item.label = etiquetas.get(valor, valor)
    tema.symbology = sim

    borde = mapa.addDataFromPath(limite)
    borde.name = "Límite de " + receta["unidad"]
    _simbolo(borde, [0, 0, 0, 0], [0, 0, 0, 100], 2.0)
    mapa.moveLayer(contexto, tema, "BEFORE")
    mapa.moveLayer(tema, borde, "BEFORE")
    return {"mapa": mapa.name, "capa_encuadre": borde.name, "ubicacion_pais": "Otras provincias",
            "tabla": tema.name, "campos": ["CLASE", "HECTAREAS", "PORCIENTO"],
            "en_barra": True, "filas": filas, "resaltar": limite, "nota": "Superficie total: {:,} ha".format(int(round(total / 10000.0)))}
