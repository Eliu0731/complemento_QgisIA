# Genera aplicar_parche_modelos.py a partir del plugin de plugin/qgis_claude_agent (bloques incrustados comprimidos).
import base64, json, re, zlib, sys
import os
_AQUI = os.path.dirname(os.path.abspath(__file__))
B = os.path.join(_AQUI, "..", "..", "plugin", "qgis_claude_agent") + os.sep

def enc(text):
    raw = zlib.compress(text.encode("utf-8"), 9)
    return base64.b64encode(raw).decode()

web = open(B + "webtools.py", encoding="utf-8").read()
s0 = web.index('    {\n        "name": "weather_models",')
s1 = web.index('    {\n        "name": "ewds_download",')
h0 = web.index("    # ================================================================ weather_models\n")
h1 = web.index("    # ================================================================== ewds\n")
schema, handler = web[s0:s1], web[h0:h1]
agent = open(B + "agent.py", encoding="utf-8").read()
line = next(l for l in agent.splitlines(True) if l.startswith("- Para comparar modelos meteorologicos"))
mod = open(B + "meteomodels.py", encoding="utf-8").read()
readme = ("> **0.6.2** - `weather_models`: compara los principales modelos meteorologicos (ECMWF IFS y AIFS, NOAA GFS, DWD ICON, Canada GEM, Meteo-France...) sobre un **area** "
          "(bbox + rejilla de puntos) con Open-Meteo, gratis y sin clave. `action=forecast`: lluvia y temperatura media del area por modelo para los proximos dias, consenso y dispersion entre modelos, "
          "capa de puntos (total por modelo y rango = mapa de incertidumbre), grafico SVG/PNG y una instantanea guardada. `action=verify`: cuando ya existe el dato real (ERA5, ~6 dias de retraso) "
          "clasifica los modelos por error (sesgo, MAE, RMSE, correlacion, acierto de lluvia) y por dias de adelanto. `action=hindcast`: verificacion inmediata de un periodo pasado con las previsiones archivadas. "
          "El dato real es un reanalisis en malla, no una estacion.\n\n")
how_to_add = "Para comparar modelos (ECMWF, GFS, ICON, GEM, Meteo-France...) sobre un area y ver cual se acerca mas al dato real usa weather_models (forecast / verify / hindcast). Para otras variables"

DATA = {"mod": enc(mod), "schema": enc(schema), "handler": enc(handler), "prompt": enc(line), "readme": enc(readme)}
tpl = open(os.path.join(_AQUI, "..", "plantillas", "plantilla_modelos.py"), encoding="utf-8").read()
def chunk(b):
    return '"' + '"\n        "'.join(b[i:i + 100] for i in range(0, len(b), 100)) + '"'
data_src = "DATA = {\n" + "".join(f'    "{k}": (\n        {chunk(v)}\n    ),\n' for k, v in DATA.items()) + "}\n"
out = tpl.replace("#@@DATA@@\n", data_src).replace("@@HOWTO@@", json.dumps(how_to_add, ensure_ascii=False)[1:-1])
open(os.path.join(_AQUI, "..", "aplicables", "aplicar_parche_modelos.py"), "w", encoding="utf-8").write(out)
print("generado", len(out), "bytes")
