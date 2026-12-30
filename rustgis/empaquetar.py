"""Arma dist/rd-datos-<version>.rgplugin.

Uso (desde la raiz del repositorio):  python3 rustgis/empaquetar.py
Junta rustgis/rd-datos/ con el codigo compartido del complemento de QGIS (plugin/), el servidor MCP (servidor_mcp/)
y los ayudantes sin arcpy de la caja de ArcGIS Pro (arcgis_pro/rd_datos_pro/{comun, fuentes_rd}.py).
"""
import json
import os
import shutil
import sys
import zipfile

AQUI = os.path.dirname(os.path.abspath(__file__))
RAIZ = os.path.dirname(AQUI)
PLUGIN = ("__init__.py", "api_core.py", "providers.py", "portalone.py", "catastros.py", "dominicana.py", "geodata.py", "datagua_core.py",
          "iearth_core.py", "sigeo_core.py", "soilgrids_core.py", "gem15.py", "nisar_core.py", "eeng.py", "catalog.json")
MCP = ("__init__.py", "_nucleo.py", "_red.py", "herramientas.py")
PRO = ("comun.py", "fuentes_rd.py")


def copiar(origen, destino, archivos):
    os.makedirs(destino, exist_ok=True)
    for nombre in archivos:
        shutil.copyfile(os.path.join(origen, nombre), os.path.join(destino, nombre))


def armar():
    obra = os.path.join(AQUI, "build", "rd-datos")
    shutil.rmtree(obra, ignore_errors=True)
    shutil.copytree(os.path.join(AQUI, "rd-datos"), obra, ignore=shutil.ignore_patterns("__pycache__"))
    copiar(os.path.join(RAIZ, "plugin", "qgis_claude_agent"), os.path.join(obra, "qgis_claude_agent"), PLUGIN)
    copiar(os.path.join(RAIZ, "servidor_mcp", "rd_datos_mcp"), os.path.join(obra, "rd_datos_mcp"), MCP)
    copiar(os.path.join(RAIZ, "arcgis_pro", "rd_datos_pro"), obra, PRO)
    return obra


def empaquetar():
    obra = armar()
    with open(os.path.join(obra, "plugin.json"), encoding="utf-8") as fh:
        version = json.load(fh)["version"]
    destino = os.path.join(AQUI, "dist", "rd-datos-%s.rgplugin" % version)
    os.makedirs(os.path.dirname(destino), exist_ok=True)
    with zipfile.ZipFile(destino, "w", zipfile.ZIP_DEFLATED) as zf:
        for base, carpetas, archivos in os.walk(obra):
            carpetas.sort()
            for nombre in sorted(archivos):
                ruta = os.path.join(base, nombre)
                zf.write(ruta, os.path.relpath(ruta, obra).replace(os.sep, "/"))
    return destino


if __name__ == "__main__":
    print(empaquetar())
    sys.exit(0)
