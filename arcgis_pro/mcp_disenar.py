"""Servidor MCP "rd-disenar": crea disenos de mapa en proyectos .aprx de RD_CARPETA_PROYECTOS.

Se ejecuta con el python del entorno de ArcGIS que tiene fastmcp. Cada peticion corre en un proceso aparte
(si ArcPy falla no se cae el servidor ni ArcGIS Pro) y compone sobre una COPIA del proyecto: el original no se toca.
"""
import json
import os
import shutil
import subprocess
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
MARCA = "RD_RESULTADO "


def dentro(ruta):
    """Ruta absoluta, solo si esta dentro de la carpeta permitida."""
    raiz = os.environ.get("RD_CARPETA_PROYECTOS", "")
    if not raiz:
        raise ValueError("Falta la variable RD_CARPETA_PROYECTOS.")
    raiz, r = os.path.realpath(raiz), os.path.realpath(ruta)
    if os.path.commonpath([os.path.normcase(raiz), os.path.normcase(r)]) != os.path.normcase(raiz):
        raise ValueError("Fuera de la carpeta permitida (%s): %s" % (raiz, ruta))
    return r


# ------------------------------------------------------------- proceso de trabajo (importa arcpy)
def trabajo_inspeccionar(o):
    import arcpy

    aprx = arcpy.mp.ArcGISProject(o["aprx"])
    return {"mapas": [{"nombre": m.name, "capas": [c.longName for c in m.listLayers()]} for m in aprx.listMaps()],
            "disenos": [d.name for d in aprx.listLayouts()]}


def trabajo_componer(o):
    import arcpy

    from rd_datos_pro import composicion

    original = o["aprx"]
    copia = "%s_mapa_%s.aprx" % (os.path.splitext(original)[0], time.strftime("%Y%m%d_%H%M%S"))
    shutil.copy2(original, copia)
    gdb = arcpy.mp.ArcGISProject(copia).defaultGeodatabase
    o = dict(o)
    receta = os.path.join(os.path.dirname(original), "recetas", os.path.basename(o.get("mapa") or "-") + ".json")
    if os.path.isfile(receta):   # mapa tematico: se prepara antes de componer
        from rd_datos_pro import recetas

        with open(receta, encoding="utf-8") as f:
            r = json.load(f)
        gdb = os.path.join(os.path.dirname(original), "mapas", "rd_mapas.gdb")
        os.makedirs(os.path.dirname(gdb), exist_ok=True)
        proyecto = arcpy.mp.ArcGISProject(copia)
        o.update(recetas.preparar(proyecto, r, dentro(os.path.join(os.path.dirname(original), r["datos"])), gdb))
        o["aprx_abierto"] = proyecto   # el mismo objeto compone y guarda: abrirlo dos veces impide guardar

    def rectangulo(e, sr):
        destino = arcpy.CreateUniqueName("ubicacion_marco", gdb)
        arcpy.management.CreateFeatureclass(os.path.dirname(destino), os.path.basename(destino), "POLYGON", spatial_reference=sr)
        anillo = [[e.XMin, e.YMin], [e.XMin, e.YMax], [e.XMax, e.YMax], [e.XMax, e.YMin], [e.XMin, e.YMin]]
        with arcpy.da.InsertCursor(destino, ["SHAPE@"]) as cursor:
            # arcpy.AsShape supone WGS 84: con un mapa en metros el recuadro se perdia
            cursor.insertRow([arcpy.Polygon(arcpy.Array([arcpy.Point(x, y) for x, y in anillo]), sr)])
        return destino

    mensajes = []
    opciones = dict(o, aprx=copia, rectangulo=rectangulo, carpeta=os.path.join(os.path.dirname(original), "mapas"))
    r = composicion.componer(opciones, mensajes.append, lambda t: mensajes.append("AVISO: " + t))
    return {"proyecto_copia": copia, "diseno": r["diseno"], "archivo": r["archivo"], "mensajes": mensajes}


TRABAJOS = {"inspeccionar": trabajo_inspeccionar, "componer": trabajo_componer}


def _en_proceso(nombre, opciones):
    p = subprocess.run([sys.executable, os.path.abspath(__file__), "--trabajo", nombre], input=json.dumps(opciones),
                       capture_output=True, text=True, timeout=900)
    for linea in reversed(p.stdout.splitlines()):
        if linea.startswith(MARCA):
            return json.loads(linea[len(MARCA):])
    raise RuntimeError("ArcPy termino sin resultado (codigo %s). %s" % (p.returncode, p.stderr[-1500:]))


def servidor():
    from fastmcp import FastMCP

    mcp = FastMCP("rd-disenar")

    @mcp.tool
    def inspeccionar_proyecto(aprx: str) -> dict:
        """Mapas, capas y disenos de un proyecto .aprx."""
        return _en_proceso("inspeccionar", {"aprx": dentro(aprx)})

    @mcp.tool
    def componer_mapa(aprx: str, titulo: str, mapa: str = "", subtitulo: str = "", capa_encuadre: str = "", papel: str = "A3",
                      ubicacion_pais: str = "", ubicacion_local: str = "", autor: str = "", fuente: str = "", fecha: str = "",
                      proyecto: str = "", codigo: str = "", logos: list[str] | None = None, tabla: str = "",
                      campos: list[str] | None = None, formato: str = "PNG") -> dict:
        """Crea un diseno (cuadricula, barra lateral, ubicacion, leyenda, tabla) en una copia del proyecto y lo exporta (PNG o PDF).
        Las capas se nombran como aparecen en el mapa; ubicacion_pais y ubicacion_local son la capa de cada mapa de ubicacion."""
        o = dict(locals())
        o["aprx"] = dentro(aprx)
        o["logos"] = [dentro(x) for x in logos or []]
        return _en_proceso("componer", o)

    mcp.run()


if __name__ == "__main__":
    if len(sys.argv) > 2 and sys.argv[1] == "--trabajo":
        datos = json.load(sys.stdin)
        print(MARCA + json.dumps(TRABAJOS[sys.argv[2]](datos)))
    else:
        servidor()
