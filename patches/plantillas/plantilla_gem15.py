# -*- coding: utf-8 -*-
"""Parche para qgis_claude_agent: anade gem15 (elevacion GEM-15 de Google a 15 m: recorte de DTM/DSM por bbox desde los COG publicos, sin bajar celdas enteras).

Se aplica sobre TU version instalada sin sustituir archivos: crea gem15.py e inserta el codigo nuevo en
webtools.py, agent.py y catalog.json por anclajes. Antes de escribir comprueba TODOS los anclajes y, si falta
alguno, no cambia nada y lo explica. Copia de seguridad en _backup_v<version>_pre_gem15/. Idempotente.

Uso en QGIS: Complementos > Consola de Python > Mostrar editor > abrir este archivo > Ejecutar.
Despues recarga el plugin (Plugin Reloader) o reinicia QGIS. Prueba sin escribir: aplicar(escribir=False).
"""
import base64
import json
import os
import re
import shutil
import zlib

#@@DATA@@

def _u(key):
    return zlib.decompress(base64.b64decode(DATA[key])).decode("utf-8")


def _plugin_dir():
    try:
        from qgis.core import QgsApplication

        cand = os.path.join(QgsApplication.qgisSettingsDirPath(), "python", "plugins", "qgis_claude_agent")
        if os.path.isdir(cand):
            return cand
    except Exception:
        pass
    cand = os.path.join(os.environ.get("APPDATA", ""), "QGIS", "QGIS3", "profiles", "default", "python", "plugins", "qgis_claude_agent")
    if os.path.isdir(cand):
        return cand
    raise RuntimeError("No encuentro la carpeta del plugin qgis_claude_agent.")


def _read(base, name):
    with open(os.path.join(base, name), "r", encoding="utf-8", newline="") as fh:
        return fh.read()


class _Doc:
    """Texto con anclajes que respeta CRLF si el archivo lo usa."""

    def __init__(self, text):
        self.crlf = "\r\n" in text
        self.text = text.replace("\r\n", "\n")

    def has(self, needle):
        return needle in self.text

    def insert_before_any(self, anchors, new, label):
        for anchor in anchors:
            if self.text.count(anchor) == 1:
                self.text = self.text.replace(anchor, new + anchor, 1)
                return
        raise LookupError(f"anclaje no unico o ausente: {label}")

    def replace_once(self, old, new, label):
        if self.text.count(old) != 1:
            raise LookupError(f"anclaje no unico o ausente: {label}")
        self.text = self.text.replace(old, new, 1)

    def out(self):
        return self.text.replace("\n", "\r\n") if self.crlf else self.text


def aplicar(base=None, escribir=True):
    base = base or _plugin_dir()
    report, changed, backups = [], {}, []
    meta_text = _read(base, "metadata.txt")
    m = re.search(r"^version=(\d+)\.(\d+)\.(\d+)", meta_text, re.M)
    if not m:
        raise RuntimeError("metadata.txt sin version=")
    old_ver = ".".join(m.groups())
    new_ver = f"{m.group(1)}.{m.group(2)}.{int(m.group(3)) + 1}"
    try:
        # ---- gem15.py (archivo nuevo)
        mod_path = os.path.join(base, "gem15.py")
        new_mod = _u("mod")
        old_mod = _read(base, "gem15.py") if os.path.exists(mod_path) else None
        if old_mod is not None and old_mod.replace("\r\n", "\n") == new_mod:
            report.append("gem15.py: ya aplicado")
        else:
            changed["gem15.py"] = new_mod
        # ---- webtools.py
        w = _Doc(_read(base, "webtools.py"))
        if w.has("_tool_gem15"):
            report.append("webtools.py: ya aplicado")
        else:
            imp = re.search(r"^from \. import ([^\n]*)$", w.text, re.M)
            if not imp or "geodata" not in imp.group(1):
                raise LookupError("webtools.py / linea 'from . import ...'")
            if "gem15" not in imp.group(1):
                w.text = w.text[: imp.start()] + "from . import " + imp.group(1) + ", gem15" + w.text[imp.end():]
            qc = re.search(r"^from qgis\.core import ([^\n]*)$", w.text, re.M)
            if not qc or "QgsRasterLayer" not in qc.group(1):
                raise LookupError("webtools.py / linea 'from qgis.core import ...'")
            names = [n.strip() for n in qc.group(1).split(",") if n.strip()]
            for extra in ("QgsApplication", "QgsTask"):
                if extra not in names:
                    names.append(extra)
            w.text = w.text[: qc.start()] + "from qgis.core import " + ", ".join(sorted(names)) + w.text[qc.end():]
            for name in ("NET_TOOLS", "DATA_WRITE_TOOLS"):
                mm = re.search(r"^%s = \{[^\n]*\}$" % name, w.text, re.M)
                if not mm:
                    raise LookupError(f"webtools.py / {name}")
                anchor_name = next((n for n in ('"ri_parcelario"', '"mineria_catastro"', '"portal_geoestadistico"', '"weather_data"') if n in mm.group(0)), None)
                if anchor_name is None:
                    raise LookupError(f"webtools.py / {name} (sin anclaje conocido)")
                w.text = w.text[: mm.start()] + mm.group(0).replace(anchor_name, anchor_name + ', "gem15"', 1) + w.text[mm.end():]
            w.insert_before_any(['    {\n        "name": "weather_models",', '    {\n        "name": "ewds_download",', '    {\n        "name": "capture_map",'], _u("schema"), "webtools.py / esquema")
            w.insert_before_any(["    # ================================================================ weather_models\n", "    # ================================================================== ewds\n", "    # ======================================================= capture_map\n"], _u("handler"), "webtools.py / manejador")
            w.insert_before_any(["class NetTools:\n"], _u("helper"), "webtools.py / estilo MDE")
            changed["webtools.py"] = w.out()
        # ---- agent.py (linea de prompt)
        a = _Doc(_read(base, "agent.py"))
        if a.has("gem15"):
            report.append("agent.py: ya aplicado")
        else:
            a.insert_before_any(["- Para concesiones, solicitudes, denuncias y reservas mineras", "- Para estadisticas oficiales de la Republica Dominicana", "- Para comparar modelos meteorologicos", "- Para caudal/inundaciones (GloFAS", "- Para radar SAR", "- Para tiempo y clima"], _u("prompt"), "agent.py / lineas de datos")
            changed["agent.py"] = a.out()
        # ---- catalog.json (la ficha gem15 antigua decia que no habia acceso publico: se sustituye)
        cat = json.loads(_read(base, "catalog.json"))
        entry = json.loads(_u("sources"))[0]
        cur = next((i for i, e in enumerate(cat["sources"]) if e.get("id") == "gem15"), None)
        if cur is not None and "stac" in (cat["sources"][cur].get("urls") or {}):
            report.append("catalog.json: ya aplicado")
        else:
            if cur is None:
                cat["sources"].append(entry)
            else:
                cat["sources"][cur] = entry
            changed["catalog.json"] = json.dumps(cat, ensure_ascii=False, indent=2) + ("\n" if _read(base, "catalog.json").endswith("\n") else "")
        # ---- metadata.txt y README.md (solo si hubo cambios)
        if changed:
            mt = _Doc(meta_text)
            mt.replace_once(f"version={old_ver}", f"version={new_ver}", "metadata.txt / version")
            if "changelog=" in mt.text:
                mt.replace_once("changelog=", f"changelog={new_ver} - gem15: elevacion GEM-15 de Google a 15 m (DTM/DSM), recorte por bbox desde COG publicos sin bajar celdas enteras\\n", "metadata.txt / changelog")
            changed["metadata.txt"] = mt.out()
            if os.path.exists(os.path.join(base, "README.md")):
                rd = _Doc(_read(base, "README.md"))
                mm = re.search(r"^> \*\*\d+\.\d+\.\d+\*\*", rd.text, re.M)
                if mm and "gem15" not in rd.text:
                    rd.text = rd.text[: mm.start()] + _u("readme").replace("> **@@VER@@**", f"> **{new_ver}**", 1) + rd.text[mm.start():]
                    changed["README.md"] = rd.out()
    except LookupError as exc:
        return "NO SE HA CAMBIADO NADA: " + str(exc) + ". Tu version difiere de lo esperado; avisame para adaptar el parche."
    if not changed:
        return "Nada que hacer: " + "; ".join(report)
    if not escribir:
        return "Simulacion correcta. Se modificarian: " + ", ".join(sorted(changed)) + f" (version {old_ver} -> {new_ver})."
    bk = os.path.join(base, f"_backup_v{old_ver}_pre_gem15")
    os.makedirs(bk, exist_ok=True)
    for name in changed:
        if os.path.exists(os.path.join(base, name)):
            shutil.copy2(os.path.join(base, name), os.path.join(bk, name))
    for name, text in changed.items():
        with open(os.path.join(base, name), "w", encoding="utf-8", newline="") as fh:
            fh.write(text)
    return f"Parche aplicado ({old_ver} -> {new_ver}). Archivos: " + ", ".join(sorted(changed)) + f". Copia de seguridad en {bk}. Recarga el plugin o reinicia QGIS."


if __name__ == "__main__":
    try:
        print(aplicar())
    except Exception as exc:
        print("ERROR:", exc)
