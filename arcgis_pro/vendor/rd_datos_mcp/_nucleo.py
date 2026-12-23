"""Carga la logica pura (sin QGIS) del complemento: geodata, datagua_core e iearth_core.

Si el paquete `qgis_claude_agent` no esta instalado, se busca en la carpeta plugin/ del repositorio (../../plugin).
`qgis_claude_agent/__init__.py` solo define classFactory con importacion diferida, asi que importar sus modulos no necesita QGIS.
"""
import os
import sys

try:
    from qgis_claude_agent import datagua_core, geodata, iearth_core, sigeo_core, soilgrids_core  # noqa: F401
except ImportError:
    _plugin = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "plugin"))
    sys.path.insert(0, _plugin)
    from qgis_claude_agent import datagua_core, geodata, iearth_core, sigeo_core, soilgrids_core  # noqa: F401,E402

USER_AGENT = "rd-datos-mcp/0.1 (+https://github.com/Eliu0731/complemento_qgisia; uso interactivo de un analista)"


def carpeta_datos(sub=""):
    """Carpeta de trabajo: variable RD_DATOS_DIR o ~/rd_datos_mcp."""
    base = os.environ.get("RD_DATOS_DIR") or os.path.join(os.path.expanduser("~"), "rd_datos_mcp")
    ruta = os.path.join(base, sub) if sub else base
    os.makedirs(ruta, exist_ok=True)
    return ruta
