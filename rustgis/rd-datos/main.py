"""Complemento "RD Datos" para RustGIS (complemento de proceso).

RustGIS arranca este programa una vez por cada comando o herramienta y habla con el por la entrada y la salida estandar.
"""
import os
import sys

AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, AQUI)
# En Windows las tuberias usan la pagina de codigos local; el protocolo es UTF-8.
for flujo in (sys.stdin, sys.stdout, sys.stderr):
    if hasattr(flujo, "reconfigure"):
        flujo.reconfigure(encoding="utf-8", errors="replace")
os.environ.setdefault("RD_DATOS_DIR", os.path.join(os.path.expanduser("~"), "RD_Datos"))

from rustgis_plugin import serve  # noqa: E402

from rd.acciones import manejar  # noqa: E402

if __name__ == "__main__":
    serve(manejar)
