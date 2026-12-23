"""Copia a arcgis_pro/vendor/ el codigo compartido (sin QGIS) para que la caja de herramientas sea autonoma.

Uso (desde la raiz del repositorio):  python3 arcgis_pro/herramientas/empaquetar.py
Copia: plugin/qgis_claude_agent/{geodata, datagua_core, iearth_core, sigeo_core, soilgrids_core}.py, catalog.json y __init__.py
       servidor_mcp/rd_datos_mcp/{__init__, _nucleo, _red, herramientas}.py   (sin servidor.py: Pro no necesita 'mcp')
"""
import os
import shutil
import sys

RAIZ = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
DESTINO = os.path.join(RAIZ, "arcgis_pro", "vendor")
PLUGIN = ("__init__.py", "api_core.py", "providers.py", "portalone.py", "catastros.py", "dominicana.py", "geodata.py", "datagua_core.py", "iearth_core.py", "sigeo_core.py", "soilgrids_core.py", "catalog.json")
MCP = ("__init__.py", "_nucleo.py", "_red.py", "herramientas.py")


def copiar(origen, destino, archivos):
    os.makedirs(destino, exist_ok=True)
    for nombre in archivos:
        shutil.copyfile(os.path.join(origen, nombre), os.path.join(destino, nombre))


def main():
    if os.path.isdir(DESTINO):
        shutil.rmtree(DESTINO)
    copiar(os.path.join(RAIZ, "plugin", "qgis_claude_agent"), os.path.join(DESTINO, "qgis_claude_agent"), PLUGIN)
    copiar(os.path.join(RAIZ, "servidor_mcp", "rd_datos_mcp"), os.path.join(DESTINO, "rd_datos_mcp"), MCP)
    print("vendor/ actualizado:", ", ".join(sorted(os.listdir(DESTINO))))


if __name__ == "__main__":
    sys.exit(main())
