# Genera aplicar_parche_dominicana.py a partir del plugin de plugin/qgis_claude_agent (bloques incrustados comprimidos).
import base64, json, zlib
import os
_AQUI = os.path.dirname(os.path.abspath(__file__))
B = os.path.join(_AQUI, "..", "..", "plugin", "qgis_claude_agent") + os.sep

def enc(text):
    return base64.b64encode(zlib.compress(text.encode("utf-8"), 9)).decode()

web = open(B + "webtools.py", encoding="utf-8").read()
s0 = web.index('    {\n        "name": "topo_rd",')
s1 = web.index('    {\n        "name": "gem15",')
h0 = web.index("    # ================================================================ dominicana\n")
h1 = web.index("    # ================================================================ gem15\n")
assert s0 < s1 and h0 < h1
schema, handler = web[s0:s1], web[h0:h1]
agent = open(B + "agent.py", encoding="utf-8").read()
lines = "".join(l for l in agent.splitlines(True) if l.startswith("- Para hojas topograficas 1:50.000 de la Republica Dominicana"))
assert lines.count("\n") == 1
mod = open(B + "dominicana.py", encoding="utf-8").read()
cat = json.load(open(B + "catalog.json", encoding="utf-8"))
ids = ["topo_rd_nima", "sgn_geologia_rd", "siuben_rd", "iderd_sini_rd"]
srcs = [e for e in cat["sources"] if e["id"] in ids]
assert [e["id"] for e in srcs] == ids
sources = json.dumps(srcs, ensure_ascii=False)
readme = ("> **@@VER@@** - Datos abiertos de la Republica Dominicana (4 herramientas, sin claves): `topo_rd` baja las **hojas topograficas 1:50.000** de la NGA (serie E733, las de la Univ. de Texas; "
          "como esa pagina esta tras un control anti-bots que no se sortea, se bajan de la tienda del USGS, que aloja los mismos GeoPDF) y las convierte a GeoTIFF; `sgn_geologia` lee en vivo el indice del "
          "**Servicio Geologico Nacional** y baja sus mapas geologicos 1:50.000; `arcgis_hub` busca en el catalogo del **SIUBEN** (o de otro `*.hub.arcgis.com`) y descarga sus servicios de entidades "
          "paginando (indicadores sociales por provincia, municipio o barrio, con filtros `where`/`bbox`); `iderd_geoservicios` lista y descarga por WFS (GeoJSON) las capas de la **IDERD** y del **SINI**. "
          "Las hojas topograficas y geologicas son mapas escaneados (raster con collar), no vectores. Cada descarga pide confirmacion y la salida lleva su cita.\n\n")
DATA = {"mod": enc(mod), "schema": enc(schema), "handler": enc(handler), "prompt": enc(lines), "readme": enc(readme), "sources": enc(sources)}
tpl = open(os.path.join(_AQUI, "..", "plantillas", "plantilla_dominicana.py"), encoding="utf-8").read()
def chunk(b):
    return '"' + '"\n        "'.join(b[i:i + 100] for i in range(0, len(b), 100)) + '"'
data_src = "DATA = {\n" + "".join(f'    "{k}": (\n        {chunk(v)}\n    ),\n' for k, v in DATA.items()) + "}\n"
assert "#@@DATA@@\n" in tpl
out = tpl.replace("#@@DATA@@\n", data_src)
open(os.path.join(_AQUI, "..", "aplicables", "aplicar_parche_dominicana.py"), "w", encoding="utf-8").write(out)
print("generado", len(out), "bytes")
