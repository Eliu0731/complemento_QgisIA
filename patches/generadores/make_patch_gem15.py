# Genera aplicar_parche_gem15.py a partir del plugin de plugin/qgis_claude_agent (bloques incrustados comprimidos).
import base64, json, zlib
import os
_AQUI = os.path.dirname(os.path.abspath(__file__))
B = os.path.join(_AQUI, "..", "..", "plugin", "qgis_claude_agent") + os.sep

def enc(text):
    return base64.b64encode(zlib.compress(text.encode("utf-8"), 9)).decode()

web = open(B + "webtools.py", encoding="utf-8").read()
s0 = web.index('    {\n        "name": "gem15",')
s1 = web.index('    {\n        "name": "weather_models",')
h0 = web.index("    # ================================================================ gem15\n")
h1 = web.index("    # ================================================================ weather_models\n")
f0 = web.index("def _style_dem(layer, vmin, vmax):")
f1 = web.index("class NetTools:\n")
assert s0 < s1 and h0 < h1 and f0 < f1
schema, handler, helper = web[s0:s1], web[h0:h1], web[f0:f1]
agent = open(B + "agent.py", encoding="utf-8").read()
lines = "".join(l for l in agent.splitlines(True) if l.startswith("- Para elevacion de alta resolucion (15 m, sin clave) usa gem15"))
assert lines.count("\n") == 1
mod = open(B + "gem15.py", encoding="utf-8").read()
cat = json.load(open(B + "catalog.json", encoding="utf-8"))
sources = json.dumps([e for e in cat["sources"] if e["id"] == "gem15"], ensure_ascii=False)
readme = ("> **@@VER@@** - `gem15` descarga elevacion de **GEM-15** (Google Elevation Models, 15 m, abierto y sin clave): recorta el DTM (terreno) o el DSM (superficie, 5 bandas) de un bbox "
          "leyendo solo las ventanas necesarias de los COG publicos (las celdas enteras pesan 50 MB-1.3 GB), lo guarda como GeoTIFF comprimido en UTM de origen (sin remuestreo) y lo carga con rampa hipsometrica. "
          "Informa del % de pixeles validos (el dato tiene huecos), avisa del datum EGM96 y cita a Google (CC-BY-4.0).\n\n")
DATA = {"mod": enc(mod), "schema": enc(schema), "handler": enc(handler), "helper": enc(helper), "prompt": enc(lines), "readme": enc(readme), "sources": enc(sources)}
tpl = open(os.path.join(_AQUI, "..", "plantillas", "plantilla_gem15.py"), encoding="utf-8").read()
def chunk(b):
    return '"' + '"\n        "'.join(b[i:i + 100] for i in range(0, len(b), 100)) + '"'
data_src = "DATA = {\n" + "".join(f'    "{k}": (\n        {chunk(v)}\n    ),\n' for k, v in DATA.items()) + "}\n"
assert "#@@DATA@@\n" in tpl
out = tpl.replace("#@@DATA@@\n", data_src)
open(os.path.join(_AQUI, "..", "aplicables", "aplicar_parche_gem15.py"), "w", encoding="utf-8").write(out)
print("generado", len(out), "bytes")
