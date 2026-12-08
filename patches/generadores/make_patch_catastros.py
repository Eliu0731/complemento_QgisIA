# Genera aplicar_parche_catastros.py a partir del plugin de plugin/qgis_claude_agent (bloques incrustados comprimidos).
import base64, json, zlib
import os
_AQUI = os.path.dirname(os.path.abspath(__file__))
B = os.path.join(_AQUI, "..", "..", "plugin", "qgis_claude_agent") + os.sep

def enc(text):
    return base64.b64encode(zlib.compress(text.encode("utf-8"), 9)).decode()

web = open(B + "webtools.py", encoding="utf-8").read()
s0 = web.index('    {\n        "name": "mineria_catastro",')
s1 = web.index('    {\n        "name": "weather_models",')
h0 = web.index("    # ================================================================ mineria_catastro\n")
h1 = web.index("    # ================================================================ weather_models\n")
assert s0 < s1 and h0 < h1
schema, handler = web[s0:s1], web[h0:h1]
agent = open(B + "agent.py", encoding="utf-8").read()
lines = "".join(l for l in agent.splitlines(True) if l.startswith("- Para concesiones, solicitudes, denuncias y reservas mineras") or l.startswith("- Para parcelas catastrales del Registro Inmobiliario"))
assert lines.count("\n") == 2
mod = open(B + "catastros.py", encoding="utf-8").read()
cat = json.load(open(B + "catalog.json", encoding="utf-8"))
sources = json.dumps([e for e in cat["sources"] if e["id"] in ("mineria_catastro_rd", "ri_parcelario_rd")], ensure_ascii=False)
readme = ("> **@@VER@@** - Republica Dominicana: `mineria_catastro` descarga el **Catastro Minero** de la Direccion General de Mineria (servidor ArcGIS abierto): 21 capas (concesiones y solicitudes de "
          "exploracion y explotacion, inactivas, reservas, denuncias, areas protegidas y division politica) con filtros por titular, mineral, estado, ano, area, lugar (provincia/municipio/distrito), bbox o SQL, "
          "un resumen y simbologia por tipo. `ri_parcelario` carga como mapa (WMS publico) las parcelas aprobadas, historicas y anuladas del Registro Inmobiliario; su consulta/descarga "
          "(KML, Excel) exige un reCAPTCHA que el plugin no resuelve ni evita: se descarga a mano desde el visor y se carga con `add_layer`.\n\n")
DATA = {"mod": enc(mod), "schema": enc(schema), "handler": enc(handler), "prompt": enc(lines), "readme": enc(readme), "sources": enc(sources)}
tpl = open(os.path.join(_AQUI, "..", "plantillas", "plantilla_catastros.py"), encoding="utf-8").read()
def chunk(b):
    return '"' + '"\n        "'.join(b[i:i + 100] for i in range(0, len(b), 100)) + '"'
data_src = "DATA = {\n" + "".join(f'    "{k}": (\n        {chunk(v)}\n    ),\n' for k, v in DATA.items()) + "}\n"
assert "#@@DATA@@\n" in tpl
out = tpl.replace("#@@DATA@@\n", data_src)
open(os.path.join(_AQUI, "..", "aplicables", "aplicar_parche_catastros.py"), "w", encoding="utf-8").write(out)
print("generado", len(out), "bytes")
