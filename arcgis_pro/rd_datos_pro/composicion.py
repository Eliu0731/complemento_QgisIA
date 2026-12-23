"""Componer mapa: diseno con cuadricula, barra lateral (titulo, escala, norte, ubicacion, creditos, logos) y leyenda/tabla dentro del mapa.

Cada elemento se crea por separado: si uno falla, se avisa y el resto del diseno sale igual.
"""
import os
import time

import arcpy

PAPELES = {"A3": (420.0, 297.0), "A4": (297.0, 210.0), "A2": (594.0, 420.0), "A1": (841.0, 594.0)}
ESTILO = "ArcGIS 2D"


def _rect(x, y, ancho, alto):
    pts = [(x, y), (x, y + alto), (x + ancho, y + alto), (x + ancho, y), (x, y)]
    return arcpy.Polygon(arcpy.Array([arcpy.Point(a, b) for a, b in pts]))


def _limpio(texto):
    return str(texto).replace("&", "&amp;").replace("<", "&lt;")


def buscar_capa(mapa, nombre):
    q = str(nombre or "").strip().strip("'").lower()
    for c in mapa.listLayers():
        if q in (str(c.name).lower(), str(getattr(c, "longName", c.name)).lower()):
            return c
    return None


def _estilo(aprx, clase, preferidos):
    """Primer estilo del sistema cuyo nombre contenga alguno de los preferidos (o el primero que haya)."""
    items = aprx.listStyleItems(ESTILO, clase)
    for p in preferidos:
        for i in items:
            if p.lower() in i.name.lower():
                return i
    return items[0] if items else None


def intervalo_cuadricula(ancho_m):
    """Separacion de la cuadricula en metros para que salgan unas 5 a 10 lineas a lo ancho."""
    mejor = 100
    for v in (200, 500, 1000, 2000, 5000, 10000, 20000, 50000, 100000):
        if v <= ancho_m / 5.0:
            mejor = v
    return mejor


def referencia_espacial(sr):
    lineas = ["Referencia Espacial", "Sistema de coordenadas: %s" % str(sr.name).replace("_", " ")]
    for etiqueta, atributo in (("Proyección", "projectionName"), ("Datum", "datumName"), ("Cod. EPSG", "factoryCode")):
        v = getattr(sr, atributo, None) or getattr(getattr(sr, "GCS", None), atributo, None)
        if v:
            lineas.append("%s: %s" % (etiqueta, str(v).replace("_", " ")))
    return "\n".join(lineas)


def escala_redonda(escala):
    base = 10 ** (len(str(int(escala))) - 1)
    for m in (1, 1.25, 1.5, 2, 2.5, 3, 4, 5, 6, 7.5, 10):
        if base * m >= escala:
            return int(base * m)
    return int(escala)


def componer(op, avisar, advertir):
    """op: titulo, subtitulo, papel, extension (arcpy Extent o None), capa_encuadre, ubicacion_pais, ubicacion_local, autor, fuente,
    fecha, proyecto, codigo, logos (rutas), tabla, campos, formato ('PDF'|'PNG'|''), carpeta, gdb, rectangulo(extension, sr) -> ruta de clase."""
    aprx = op.get("aprx_abierto") or arcpy.mp.ArcGISProject(op.get("aprx") or "CURRENT")   # con ruta: proceso aparte (mcp_disenar.py)
    mapas = aprx.listMaps()
    if op.get("mapa"):
        mapas = [m for m in mapas if m.name == op["mapa"]]
    mapa = (None if op.get("mapa") else aprx.activeMap) or (mapas or [None])[0]
    if mapa is None:
        raise RuntimeError("El proyecto no tiene ningun mapa.")
    ancho, alto = PAPELES.get(op.get("papel") or "A3", PAPELES["A3"])
    k = ancho / 420.0                      # todo se disena sobre A3 y se escala
    nombre = "RD %s %s" % (str(op["titulo"])[:40], time.strftime("%H%M%S"))
    lyt = aprx.createLayout(ancho, alto, "MILLIMETER", nombre)

    def paso(que, funcion):
        try:
            return funcion()
        except Exception as exc:  # noqa: BLE001
            advertir("No pude crear %s: %s" % (que, exc))
            return None

    barra = 82 * k
    margen = 8 * k
    en_barra = bool(op.get("en_barra"))          # leyenda y tabla en la barra lateral, sin tapar datos
    mx, my = 15 * k, 12 * k                      # sitio para los numeros de la cuadricula
    mw, mh = ancho - barra - mx - 11 * k, alto - 2 * my
    mf = lyt.createMapFrame(_rect(mx, my, mw, mh), mapa, "Mapa principal")

    # ------------------------------------------------ encuadre
    def encuadrar():
        ext = op.get("extension")
        if ext is None and op.get("capa_encuadre"):
            capa = buscar_capa(mapa, op["capa_encuadre"])
            if capa is None:
                raise RuntimeError("no hay una capa '%s' en el mapa" % op["capa_encuadre"])
            ext = mf.getLayerExtent(capa, False, True)
        if ext is None:
            return
        if getattr(ext, "spatialReference", None) is not None and mapa.spatialReference is not None:
            ext = ext.projectAs(mapa.spatialReference)
        mf.camera.setExtent(ext)
        mf.camera.scale = escala_redonda(mf.camera.scale * 1.05)

    paso("el encuadre", encuadrar)

    def cuadricula():
        if getattr(mapa.spatialReference, "type", "") == "Projected":
            preferidos = ("Black Vertical Label Grid", "Black Horizontal Label Grid", "Label Grid")
        else:
            preferidos = ("Black Vertical Label", "Graticule")
        item = _estilo(aprx, "GRID", preferidos)
        mf.addGrid(item)

    paso("la cuadricula", cuadricula)

    def texto(que, t, x, y, w, h, tam, estilo="Regular"):
        if not str(t or "").strip():
            return None
        return paso(que, lambda: aprx.createTextElement(lyt, _rect(x, y, w, h), "POLYGON", _limpio(t), tam * k, "Arial", estilo, name=que))

    # ------------------------------------------------ barra lateral (de arriba hacia abajo)
    bx, bw = ancho - barra, barra - margen
    y = alto - margen

    def bloque(h):
        nonlocal y
        y -= h * k
        return y

    texto("titulo", op["titulo"], bx, bloque(16), bw, 16 * k, 16, "Bold")
    texto("subtitulo", op.get("subtitulo"), bx, bloque(12), bw, 12 * k, 10)
    escala = paso("la escala", lambda: int(round(mf.camera.scale)))
    texto("escala numerica", "ESCALA 1:{:,}".format(escala) if escala else "", bx, bloque(5), bw, 5 * k, 8, "Bold")
    paso("la barra de escala", lambda: lyt.createMapSurroundElement(
        _rect(bx, bloque(10), bw, 9 * k), "SCALE_BAR", mf, _estilo(aprx, "SCALE_BAR", ("Alternating Scale Bar 1 Metric", "Metric")), "Escala"))
    paso("el norte", lambda: lyt.createMapSurroundElement(
        _rect(bx + bw / 2 - 6 * k, bloque(18) + 2 * k, 12 * k, 14 * k), "NORTH_ARROW", mf, _estilo(aprx, "NORTH_ARROW", ("ArcGIS North 1", "ArcGIS North", "Compass North 1")), "Norte"))

    def ubicacion(capa_nombre, rotulo):
        capa = buscar_capa(mapa, capa_nombre)
        fuente = capa.dataSource if capa is not None else capa_nombre
        mini = aprx.createMap("%s %s" % (rotulo, time.strftime("%H%M%S")), "MAP")
        for c in mini.listLayers():
            if getattr(c, "isBasemapLayer", False):
                mini.removeLayer(c)
        base = mini.addDataFromPath(fuente)
        marco = lyt.createMapFrame(_rect(bx, bloque(40), bw, 38 * k), mini, rotulo)

        def gris():
            sim = base.symbology
            sim.renderer.symbol.color = {"RGB": [225, 225, 220, 100]}
            base.symbology = sim

        paso("el color de " + rotulo, gris)
        principal = op.get("resaltar") or paso("el recuadro de " + rotulo, lambda: op["rectangulo"](mf.camera.getExtent(), mapa.spatialReference))
        if principal:
            def rojo():
                r = mini.addDataFromPath(principal)
                sim = r.symbology
                sim.renderer.symbol.color = {"RGB": [220, 0, 0, 100 if op.get("resaltar") else 0]}
                sim.renderer.symbol.outlineColor = {"RGB": [220, 0, 0, 100]}
                sim.renderer.symbol.outlineWidth = 1.5
                r.symbology = sim
            paso("el recuadro de " + rotulo, rojo)
        marco.camera.setExtent(marco.getLayerExtent(base, False, True))
        marco.camera.scale = marco.camera.scale * 1.05

    for campo, rotulo in (("ubicacion_pais", "Ubicacion en el pais"), ("ubicacion_local", "Ubicacion local")):
        if op.get(campo):
            paso(rotulo, lambda campo=campo, rotulo=rotulo: ubicacion(op[campo], rotulo))

    creditos = "\n".join(x for x in (op.get("autor"), "Fecha: " + (op.get("fecha") or time.strftime("%d/%m/%Y")),
                                     ("Fuente: " + op["fuente"]) if op.get("fuente") else "") if x)
    creditos = "\n".join(x.strip() for x in creditos.replace(";", "\n").split("\n"))
    alto_creditos = 22 if en_barra else 36
    texto("creditos", creditos, bx, bloque(alto_creditos), bw, (alto_creditos - 2) * k, 7)
    filas = int(op.get("filas") or 8)
    caja_leyenda = caja_tabla = None
    if en_barra:
        h = (filas + 3) * 5.6 + 16      # clases + limite, contexto y encabezado, mas el titulo
        caja_leyenda = _rect(bx, bloque(h), bw, (h - 2) * k)
        if op.get("tabla"):
            h = (filas + 1) * 5.5 + 2
            caja_tabla = _rect(bx, bloque(h), bw, (h - 2) * k)
    if op.get("nota"):
        texto("nota", op["nota"], bx, bloque(6), bw, 5 * k, 8, "Bold")

    logos = [r for r in op.get("logos") or [] if r]
    if logos:
        base_logos = bloque(18)
        paso_x = bw / len(logos)
        for i, ruta in enumerate(logos):
            paso("el logo " + os.path.basename(ruta), lambda i=i, ruta=ruta: aprx.createPictureElement(
                lyt, _rect(bx + i * paso_x + k, base_logos, paso_x - 2 * k, 15 * k), ruta, "Logo %d" % (i + 1), True))

    texto("referencia espacial", referencia_espacial(mapa.spatialReference), bx, margen, bw, 20 * k, 6)
    texto("codigo de mapa", op.get("codigo"), bx, margen + 21 * k, bw, 6 * k, 9, "Bold")
    texto("proyecto", str(op.get("proyecto") or "").replace(";", "\n"), bx, margen + 28 * k, bw, max(y - margen - 29 * k, 8 * k), 11, "Bold")

    # ------------------------------------------------ dentro del mapa
    texto("codigo en el mapa", op.get("codigo"), mx + 3 * k, my + mh - 9 * k, 40 * k, 6 * k, 9, "Bold")

    def leyenda():
        caja = caja_leyenda or _rect(mx + mw - 63 * k, my + 5 * k, 58 * k, 70 * k)
        ly = lyt.createMapSurroundElement(caja, "LEGEND", mf,
                                          _estilo(aprx, "LEGEND", ("Legend 1",)), "Leyenda")
        ly.title = "Leyenda"

    paso("la leyenda", leyenda)

    if op.get("tabla"):
        def tabla():
            capa = buscar_capa(mapa, op["tabla"])
            if capa is None:
                raise RuntimeError("no hay una capa '%s' en el mapa" % op["tabla"])
            campos = op.get("campos") or [f.name for f in arcpy.ListFields(capa) if f.type not in ("OID", "Geometry")][:5]
            caja = caja_tabla or _rect(mx + mw - 185 * k, my + 5 * k, 118 * k, 36 * k)
            lyt.createTableFrameElement(caja, mf, capa, campos, None, "Tabla")

        paso("la tabla", tabla)

    def retoques():
        """Barra de escala sin numeros encimados y leyenda con letra legible (ajustes del CIM)."""
        definicion = lyt.getDefinition("V3")
        metros = getattr(mapa.spatialReference, "type", "") == "Projected"
        for el in definicion.elements:
            if el.name == "Mapa principal" and metros:
                intervalo = intervalo_cuadricula(mw * mf.camera.scale / 1000.0)
                for cuadricula_cim in getattr(el, "grids", None) or []:
                    cuadricula_cim.isAutoScaled = False
                    for linea in cuadricula_cim.gridLines:
                        linea.pattern.interval = intervalo
            if el.name == "Escala":
                el.divisions, el.subdivisions, el.divisionsBeforeZero, el.unitLabel = 2, 0, 0, "km"
                el.labelFrequency = el.markFrequency = "Divisions"   # sin numero suelto en el primer tramo
            if el.name == "Leyenda":
                el.titleSymbol.symbol.height = 11 * k
                for it in el.items:
                    it.showLayerName = False
                    it.labelSymbol.symbol.height = 8 * k
                    it.headingSymbol.symbol.height = 8.5 * k
        lyt.setDefinition(definicion)

    if hasattr(lyt, "getDefinition"):
        paso("los retoques", retoques)

    salida = None
    formato = (op.get("formato") or "").upper()
    if formato in ("PDF", "PNG"):
        def exportar():
            os.makedirs(op["carpeta"], exist_ok=True)
            seguro = "".join(c if c.isalnum() or c in " -_" else "_" for c in str(op["titulo"]))[:60].strip() or "mapa"
            ruta = os.path.join(op["carpeta"], "%s %s.%s" % (seguro, time.strftime("%Y%m%d_%H%M%S"), formato.lower()))
            (lyt.exportToPDF if formato == "PDF" else lyt.exportToPNG)(ruta, resolution=200)
            return ruta

        salida = paso("el archivo " + formato, exportar)
    if op.get("aprx"):
        aprx.save()
    avisar("Diseno creado: %s (abrelo desde Catalog > Layouts)" % nombre)
    if salida:
        avisar("Exportado a " + salida)
    return {"diseno": nombre, "archivo": salida}
