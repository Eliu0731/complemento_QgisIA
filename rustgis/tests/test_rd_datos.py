"""Pruebas del complemento hablando su protocolo, sin RustGIS ni internet.

Uso:  python3 rustgis/tests/test_rd_datos.py      (SoilGrids necesita numpy y rasterio; sin ellos se omite)
"""
import json
import os
import subprocess
import sys
import tempfile

AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [AQUI, os.path.dirname(AQUI)]
import casos  # noqa: E402
import empaquetar  # noqa: E402

OBRA = empaquetar.armar()
TMP = tempfile.mkdtemp()
ENTORNO = dict(os.environ, PYTHONPATH=os.path.join(AQUI, "red_falsa"), RD_DATOS_DIR=os.path.join(TMP, "datos"), RD_PEDIDOS=os.path.join(TMP, "pedidos.txt"))


def llamar(kind, ident, params, layers=None, respuestas=None):
    """Una llamada como la hace RustGIS: una linea de entrada; contesta las peticiones al host; devuelve (resultado, peticiones)."""
    p = subprocess.Popen([sys.executable, "main.py"], cwd=OBRA, env=ENTORNO, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, encoding="utf-8")
    p.stdin.write(json.dumps({"abi": 1, "kind": kind, "id": ident, "params": params, "layers": layers or {}, "lang": "es"}, ensure_ascii=False) + "\n")
    p.stdin.flush()
    pedidas, final = [], None
    for linea in p.stdout:
        m = json.loads(linea)
        if "call" in m:
            pedidas.append(m["call"])
            p.stdin.write(json.dumps({"ok": (respuestas or {}).get(m["call"]["op"], {})}) + "\n")
            p.stdin.flush()
        elif "ok" in m or "error" in m:
            final = m
    _, errores = p.communicate(timeout=120)
    assert final is not None, errores
    return final, pedidas


try:
    import numpy, rasterio  # noqa: F401,E401
    CON_RASTER = True
except ImportError:
    CON_RASTER = False

with open(os.path.join(OBRA, "plugin.json"), encoding="utf-8") as fh:
    manifiesto = json.load(fh)
declaradas = {t["id"] for t in manifiesto["tools"]}
assert declaradas == {c[0] for c in casos.HERRAMIENTAS}, "cada herramienta declarada tiene al menos un caso"
for t in manifiesto["tools"]:
    nombres = [p["name"] for p in t["params"]]
    assert len(nombres) == len(set(nombres)), t["id"]
assert os.path.isfile(os.path.join(OBRA, "skills", manifiesto["skills"][0], "SKILL.md"))
print("OK manifiesto: %d herramientas, %d comandos" % (len(declaradas), len(manifiesto["commands"])))

for ident, params, n_capas, n_tablas, texto in casos.HERRAMIENTAS:
    if ident in ("gem15", "soilgrids") and not CON_RASTER:
        print("-- omitida %s (falta numpy/rasterio)" % ident)
        continue
    r, pedidas = llamar("tool", ident, params)
    assert "ok" in r, (ident, params, r)
    res = r["ok"]
    junto = "\n".join(res["messages"]) + json.dumps([res["layers"], res["tables"]], ensure_ascii=False)
    assert not pedidas, "las herramientas no piden nada al host"
    assert (len(res["layers"]), len(res["tables"])) == (n_capas, n_tablas), (ident, params, len(res["layers"]), len(res["tables"]), res["messages"])
    assert texto in junto, (ident, texto, res["messages"])
    print("OK", ident, {k: v for k, v in params.items() if k != "bbox"})

# la zona sale de la extension de una capa
zona = {"type": "FeatureCollection", "features": [{"type": "Feature", "properties": {}, "geometry": {"type": "LineString", "coordinates": [[-70.6, 18.8], [-70.2, 19.1]]}}]}
r, _ = llamar("tool", "iearth", {"zona": "mi zona", "anios": "2020"}, layers={"mi zona": zona})
assert "ok" in r and r["ok"]["layers"], r
print("OK zona desde una capa")

# errores legibles
for ident, params, texto in (("sigeo-descargar", {"capas": "no-existe"}, "No hay una capa"), ("geonames", {}, "al menos un filtro"),
                             ("one-descargar", {}, "uno de los dos"), ("iearth", {}, "Indica la zona"),
                             ("iearth", {"bbox": "1, 2, 0, 3"}, "invertida")):
    r, _ = llamar("tool", ident, params)
    assert texto in r.get("error", ""), (ident, params, r)
print("OK errores")

# comandos: anadir la ultima descarga y el WMS del parcelario
llamar("tool", "hojas", {"familia": "geologia SGN", "codigos": "6072-IV"})
r, pedidas = llamar("command", "anadir-descarga", {})
assert "ok" in r and [c["op"] for c in pedidas] == ["layer.addData", "host.notify"] and pedidas[0]["params"]["path"].endswith(".pdf"), (r, pedidas)
r, pedidas = llamar("command", "parcelario", {"capa": "aprobadas"})
assert pedidas[0]["op"] == "service.add" and pedidas[0]["params"]["layer"] == "Aprobados:Aprobados", pedidas
assert "solo imagen" in r["ok"]["report"]
r, _ = llamar("command", "parcelario", {"capa": "xx"})
assert "no valida" in r["error"]
print("OK comandos")
print("TODO OK")
