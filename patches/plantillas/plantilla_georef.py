# -*- coding: utf-8 -*-
"""Parche para qgis_claude_agent: anade la herramienta `georreferenciar` (v0.6.8).

Georreferencia mapas escaneados y fotos aereas a partir de puntos de control (pixel -> coordenada) que da el usuario.
Crea georef.py y edita webtools.py (herramienta y esquema), agent.py (una regla del prompt), metadata.txt y README.md.
Requiere un plugin 0.6.x (el de las herramientas dominicanas/GEM-15). Antes de escribir comprueba TODOS los anclajes y, si
falta alguno, no cambia nada y lo explica. Copia de seguridad en _backup_v<version>_pre_georef/. Idempotente.

Uso en QGIS: Complementos > Consola de Python > Mostrar editor > abrir este archivo > Ejecutar.
Despues recarga el plugin (Plugin Reloader) o reinicia QGIS. Prueba sin escribir: aplicar(escribir=False).
"""
import base64
import hashlib
import os
import re
import shutil
import zlib

GEOREF_B64 = @@GEOREF_B64@@
GEOREF_MD5 = @@GEOREF_MD5@@
SCHEMA_BLOCK = @@SCHEMA@@
HANDLER_BLOCK = @@HANDLER@@
PROMPT_LINE = @@PROMPT@@
README_NOTE = @@README_NOTE@@
CHANGELOG_LINE = @@CHANGELOG@@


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

    def replace_once(self, old, new, label):
        if self.text.count(old) != 1:
            raise LookupError(f"anclaje no unico o ausente: {label}")
        self.text = self.text.replace(old, new, 1)

    def out(self):
        return self.text.replace("\n", "\r\n") if self.crlf else self.text


def aplicar(base=None, escribir=True):
    base = base or _plugin_dir()
    report, changed, new_files, backups = [], {}, {}, []
    meta_text = _read(base, "metadata.txt")
    m = re.search(r"^version=(\d+)\.(\d+)\.(\d+)", meta_text, re.M)
    if not m:
        raise RuntimeError("metadata.txt sin version=")
    old_ver = ".".join(m.groups())
    new_ver = f"{m.group(1)}.{m.group(2)}.{int(m.group(3)) + 1}"
    georef_src = zlib.decompress(base64.b64decode(GEOREF_B64))
    if hashlib.md5(georef_src).hexdigest() != GEOREF_MD5:
        print("PARCHE NO APLICADO: el modulo incrustado esta danado (md5 distinto). Descarga el archivo de nuevo.")
        return False
    try:
        # ---- georef.py (archivo nuevo)
        gpath = os.path.join(base, "georef.py")
        if os.path.exists(gpath):
            with open(gpath, "rb") as fh:
                cur = fh.read()
            if hashlib.md5(cur).hexdigest() == GEOREF_MD5:
                report.append("georef.py: ya aplicado")
            else:
                new_files["georef.py"] = georef_src
        else:
            new_files["georef.py"] = georef_src
        # ---- webtools.py
        w = _Doc(_read(base, "webtools.py"))
        if w.has('"name": "georreferenciar"'):
            report.append("webtools.py: ya aplicado")
        else:
            imp = "from . import geodata, settings, edl, meteomodels, portalone, catastros, gem15, dominicana\n"
            w.replace_once(imp, imp.replace("dominicana\n", "dominicana, georef\n"), "webtools.py / importacion de modulos")
            if "    find_layer,\n" not in w.text:
                w.replace_once("    ToolError,\n    _dump,\n", "    ToolError,\n    find_layer,\n    _dump,\n", "webtools.py / importacion de find_layer")
            w.replace_once('VISION_TOOLS = {"capture_map"}\n',
                           'LOCAL_WRITE_TOOLS = {"georreferenciar"}      # escriben un archivo nuevo pero no usan la red\nVISION_TOOLS = {"capture_map"}\n',
                           "webtools.py / VISION_TOOLS")
            w.replace_once('    {\n        "name": "capture_map",', SCHEMA_BLOCK + '    {\n        "name": "capture_map",', "webtools.py / esquema capture_map")
            w.replace_once("WRITE_TOOLS.update(DATA_WRITE_TOOLS)\n", "WRITE_TOOLS.update(DATA_WRITE_TOOLS)\nWRITE_TOOLS.update(LOCAL_WRITE_TOOLS)\n", "webtools.py / WRITE_TOOLS")
            w.replace_once("\n\ndef install(toolbox_cls):", HANDLER_BLOCK + "\n\ndef install(toolbox_cls):", "webtools.py / install")
            changed["webtools.py"] = w.out()
        # ---- agent.py (regla del prompt)
        a = _Doc(_read(base, "agent.py"))
        if a.has("Para georreferenciar un mapa escaneado"):
            report.append("agent.py: ya aplicado")
        else:
            a.replace_once("- No inventes URL, ids de coleccion", PROMPT_LINE + "- No inventes URL, ids de coleccion", "agent.py / regla del prompt")
            changed["agent.py"] = a.out()
        # ---- metadata.txt y README.md (solo si hubo cambios)
        if changed or new_files:
            mt = _Doc(meta_text)
            mt.replace_once(f"version={old_ver}", f"version={new_ver}", "metadata.txt / version")
            if "changelog=" in mt.text:
                mt.replace_once("changelog=", "changelog=" + new_ver + " - " + CHANGELOG_LINE + "\\n", "metadata.txt / changelog")
            changed["metadata.txt"] = mt.out()
            if os.path.exists(os.path.join(base, "README.md")):
                rd = _Doc(_read(base, "README.md"))
                mm = re.search(r"^> \*\*\d+\.\d+\.\d+\*\*", rd.text, re.M)
                if mm and "georreferenciar" not in rd.text:
                    rd.text = rd.text[: mm.start()] + "> **" + new_ver + "** - " + README_NOTE + "\n\n" + rd.text[mm.start():]
                    changed["README.md"] = rd.out()
    except LookupError as e:
        print("PARCHE NO APLICADO (no se ha modificado nada):", e)
        print("Tu version de ese archivo difiere de la esperada (este parche es para el plugin 0.6.x): enviame el archivo y lo adapto.")
        return False
    if not changed and not new_files:
        print("Nada que hacer:", "; ".join(report))
        return True
    if not escribir:
        print("Simulacion correcta. Se modificarian/crearian:", ", ".join(sorted(set(changed) | set(new_files))))
        return True
    bdir = os.path.join(base, f"_backup_v{old_ver}_pre_georef")
    os.makedirs(bdir, exist_ok=True)
    for name in set(changed) | set(new_files):
        src = os.path.join(base, name)
        if os.path.exists(src):
            shutil.copy2(src, os.path.join(bdir, name))
            backups.append(name)
    for name, text in changed.items():
        with open(os.path.join(base, name), "w", encoding="utf-8", newline="") as fh:
            fh.write(text)
    for name, data in new_files.items():
        with open(os.path.join(base, name), "wb") as fh:
            fh.write(data)
    print(f"Parche aplicado: {old_ver} -> {new_ver}. Archivos: {', '.join(sorted(set(changed) | set(new_files)))}.")
    print(f"Copia de seguridad en {bdir}")
    print("Recarga el plugin (Plugin Reloader) o reinicia QGIS; la herramienta se llama 'georreferenciar'.")
    return True


if __name__ == "__main__":
    aplicar()
else:
    try:
        aplicar()
    except Exception as exc:  # al ejecutarlo desde la consola de QGIS, mostrar el error sin romper la sesion
        print("Error al aplicar el parche:", exc)
