# Genera aplicar_parche_meta.py a partir del plugin de plugin/qgis_claude_agent (el bloque del proveedor se copia tal cual).
import os, re
_AQUI = os.path.dirname(os.path.abspath(__file__))
B = os.path.join(_AQUI, "..", "..", "plugin", "qgis_claude_agent") + os.sep

prov = open(B + "providers.py", encoding="utf-8").read()
i0 = prov.index('    "meta": {\n')
i1 = prov.index('    "groq": {\n')
block = prov[i0:i1]
readme = open(B + "README.md", encoding="utf-8").read()
mm = re.search(r"^> \*\*\d+\.\d+\.\d+\*\* - (.*)$", readme, re.M)
note = mm.group(1)
meta = open(B + "metadata.txt", encoding="utf-8").read()
cl = re.search(r"^changelog=\d+\.\d+\.\d+ - ([^\\\n]*)", meta, re.M).group(1)
tpl = open(os.path.join(_AQUI, "..", "plantillas", "plantilla_meta.py"), encoding="utf-8").read()
out = tpl.replace("@@PROVIDER@@", repr(block)).replace("@@README_NOTE@@", repr(note)).replace("@@CHANGELOG@@", repr(cl))
open(os.path.join(_AQUI, "..", "aplicables", "aplicar_parche_meta.py"), "w", encoding="utf-8").write(out)
print("generado", len(out), "bytes")
