# Genera aplicar_parche_georef.py a partir del plugin de plugin/qgis_claude_agent (georef.py incrustado y verificado con md5).
import base64, hashlib, os, re, zlib
_AQUI = os.path.dirname(os.path.abspath(__file__))
B = os.path.join(_AQUI, "..", "..", "plugin", "qgis_claude_agent") + os.sep

def rd(name): return open(B + name, encoding="utf-8", newline="").read()

geo = open(B + "georef.py", "rb").read()
web = rd("webtools.py")
i0 = web.index('    {\n        "name": "georreferenciar",')
i1 = web.index('    {\n        "name": "capture_map",')
schema = web[i0:i1]
h0 = web.index("\n\nclass _GeorefQgis:")
h1 = web.index("\n\ndef install(toolbox_cls):")
handler = web[h0:h1]
ag = rd("agent.py")
prompt = re.search(r"^- Para georreferenciar un mapa escaneado.*\n", ag, re.M).group(0)
readme = rd("README.md")
note = re.search(r"^> \*\*\d+\.\d+\.\d+\*\* - (Nueva herramienta \*\*georreferenciar\*\*.*)$", readme, re.M).group(1)
meta = rd("metadata.txt")
cl = re.search(r"^changelog=\d+\.\d+\.\d+ - ([^\\\n]*)", meta, re.M).group(1)
tpl = open(os.path.join(_AQUI, "..", "plantillas", "plantilla_georef.py"), encoding="utf-8").read()
out = (tpl.replace("@@GEOREF_B64@@", repr(base64.b64encode(zlib.compress(geo, 9)).decode()))
          .replace("@@GEOREF_MD5@@", repr(hashlib.md5(geo).hexdigest()))
          .replace("@@SCHEMA@@", repr(schema)).replace("@@HANDLER@@", repr(handler)).replace("@@PROMPT@@", repr(prompt))
          .replace("@@README_NOTE@@", repr(note)).replace("@@CHANGELOG@@", repr(cl)))
open(os.path.join(_AQUI, "..", "aplicables", "aplicar_parche_georef.py"), "w", encoding="utf-8").write(out)
print("generado", len(out), "bytes")
