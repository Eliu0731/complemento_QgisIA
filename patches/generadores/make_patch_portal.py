# Genera aplicar_parche_portal.py a partir del plugin de plugin/qgis_claude_agent (bloques incrustados comprimidos).
import base64, json, zlib
import os
_AQUI = os.path.dirname(os.path.abspath(__file__))
B = os.path.join(_AQUI, "..", "..", "plugin", "qgis_claude_agent") + os.sep

def enc(text):
    return base64.b64encode(zlib.compress(text.encode("utf-8"), 9)).decode()

web = open(B + "webtools.py", encoding="utf-8").read()
s0 = web.index('    {\n        "name": "portal_geoestadistico",')
s1 = web.index('    {\n        "name": "weather_models",')
h0 = web.index("    # ================================================================ portal_geoestadistico\n")
h1 = web.index("    # ================================================================ weather_models\n")
assert s0 < s1 and h0 < h1
schema, handler = web[s0:s1], web[h0:h1]
agent = open(B + "agent.py", encoding="utf-8").read()
line = next(l for l in agent.splitlines(True) if l.startswith("- Para estadisticas oficiales de la Republica Dominicana"))
mod = open(B + "portalone.py", encoding="utf-8").read()
cat = json.load(open(B + "catalog.json", encoding="utf-8"))
source = json.dumps(next(e for e in cat["sources"] if e["id"] == "portal_geoestadistico_one"), ensure_ascii=False)
readme = ("> **@@VER@@** - `portal_geoestadistico`: acceso al **Portal Geoestadistico de la ONE** (Republica Dominicana): ~339 indicadores estadisticos (X Censo 2022, censos historicos, "
          "estadisticas vitales, genero, economia, ambiente...) y las capas geograficas oficiales del GeoNode (limites, sismos, areas protegidas, vias, salud, educacion). `action=search` busca por tema o "
          "palabra; `info` muestra la ficha y las dimensiones; `indicator` descarga los valores (con filtros por dimension y `latest`), los une a la capa de limites de su territorio "
          "(provincia, municipio, distrito...), crea la capa con una simbologia graduada y guarda un CSV largo; `layer` descarga una capa del GeoNode por WFS (con bbox y filtro CQL). "
          "Sin clave. Cita siempre a la ONE y el periodo.\n\n")
DATA = {"mod": enc(mod), "schema": enc(schema), "handler": enc(handler), "prompt": enc(line), "readme": enc(readme), "source": enc(source)}
tpl = open(os.path.join(_AQUI, "..", "plantillas", "plantilla_portal.py"), encoding="utf-8").read()
def chunk(b):
    return '"' + '"\n        "'.join(b[i:i + 100] for i in range(0, len(b), 100)) + '"'
data_src = "DATA = {\n" + "".join(f'    "{k}": (\n        {chunk(v)}\n    ),\n' for k, v in DATA.items()) + "}\n"
assert "#@@DATA@@\n" in tpl
out = tpl.replace("#@@DATA@@\n", data_src)
open(os.path.join(_AQUI, "..", "aplicables", "aplicar_parche_portal.py"), "w", encoding="utf-8").write(out)
print("generado", len(out), "bytes")
