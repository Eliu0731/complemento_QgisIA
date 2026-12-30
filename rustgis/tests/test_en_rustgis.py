"""Prueba de integracion: instala el .rgplugin en RustGIS y ejecuta cada herramienta contra servidores simulados.

Uso:  pip install rustgis  &&  python3 rustgis/tests/test_en_rustgis.py
La primera vez RustGIS descarga Python 3.12 y las dependencias del complemento (numpy, rasterio, h5py...). RUSTGIS_PLUGINS_DIR permite reutilizarlos.
"""
import json
import os
import sys
import tempfile

AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [AQUI, os.path.dirname(AQUI)]
TMP = tempfile.mkdtemp()
os.environ.setdefault("RUSTGIS_PLUGINS_DIR", os.path.join(TMP, "plugins"))
os.environ["PYTHONPATH"] = os.path.join(AQUI, "red_falsa")          # el programa del complemento hereda el entorno
os.environ["RD_DATOS_DIR"] = os.path.join(TMP, "datos")
os.environ["RD_PEDIDOS"] = os.path.join(TMP, "pedidos.txt")
os.environ["RD_NISAR_DIR"] = os.path.join(TMP, "nisar_h5")

import casos  # noqa: E402

os.environ["EARTHDATA_TOKEN"] = casos.TOKEN_PRUEBA
import empaquetar  # noqa: E402
import rustgis  # noqa: E402

s = rustgis.Session()
info = s.run("plugin.install", {"path": empaquetar.empaquetar()})
s.run("plugin.prepare", {"id": "rd-datos"})
print("OK instalado:", info["name"], info["version"], "-", len(info["tools"]), "herramientas, skill", info["skills"])


def herramienta(ident, params):
    return s.run("gp.run", {"tool": "plugin:rd-datos/" + ident, "params": params})


for ident, params, n_capas, n_tablas, _ in casos.HERRAMIENTAS:
    r = herramienta(ident, params)
    capas, tablas = r.get("layers") or [], r.get("tables") or []
    assert (len(capas), len(tablas)) == (n_capas, n_tablas), (ident, params, r)
    print("OK", ident, "capas=%d tablas=%d" % (len(capas), len(tablas)))

with open(os.environ["RD_PEDIDOS"], encoding="utf-8") as fh:
    assert "maps.isric.org" in fh.read(), "los servidores simulados deben haber atendido las peticiones"

# la zona tomada de una capa del mapa
s.run("layer.addDataText", {"fileName": "zona.geojson", "name": "mi zona", "text": json.dumps({"type": "FeatureCollection", "features": [
    {"type": "Feature", "properties": {}, "geometry": {"type": "Polygon", "coordinates": [[[-70.6, 18.8], [-70.2, 18.8], [-70.2, 19.1], [-70.6, 18.8]]]}}]})})
r = herramienta("iearth", {"zona": "mi zona"})
assert len(r["layers"]) == 1, r
print("OK zona desde una capa")

# rasteres: se anaden con el comando, con sus nombres de clase
herramienta("gem15", {"bbox": casos.BBOX})
r = s.run("plugin:rd-datos/anadir-descarga", {})
assert r["anadidas"] == ["DEM 15 m GEM-15 DTM"] and not r["fallos"], r
print("OK anadir DEM:", r["anadidas"])
herramienta("soilgrids", {"bbox": casos.BBOX})
r = s.run("plugin:rd-datos/anadir-descarga", {})
assert r["anadidas"] == ["SoilGrids textura_USDA 0-5cm"] and not r["fallos"], r
print("OK anadir raster:", r["anadidas"])
herramienta("hojas", {"codigos": "6072-IV"})
r = s.run("plugin:rd-datos/anadir-descarga", {})
assert len(r["anadidas"]) == 1 and not r["fallos"], r
print("OK anadir PDF:", r["anadidas"])
herramienta("nisar-humedad", {"bbox": casos.ZONA_NISAR})
r = s.run("plugin:rd-datos/anadir-descarga", {})
assert r["anadidas"] == ["NISAR humedad 2026-12-22"] and not r["fallos"], r
print("OK anadir NISAR humedad:", r["anadidas"])
herramienta("nisar-radar", {"bbox": casos.ZONA_NISAR})
r = s.run("plugin:rd-datos/anadir-descarga", {})
assert r["anadidas"] == ["NISAR radar 2026-12-16"] and not r["fallos"], r
print("OK anadir NISAR radar:", r["anadidas"])
antes = set(s.layer_names())
r = s.run("plugin:rd-datos/nisar-ver", {"fecha": "2026-12-22"})
assert r["capa"] == "NISAR GIBS 2026-12-22", r
print("OK vista rapida NISAR:", r["capa"], "-", len(s.layer_names()) - len(antes), "capas de datos nuevas (es un mapa base de teselas)")
s.run("share.exportMap", {"path": os.path.join(TMP, "mapa.png")})
print("Mapa:", os.path.join(TMP, "mapa.png"))
print("TODO OK")
