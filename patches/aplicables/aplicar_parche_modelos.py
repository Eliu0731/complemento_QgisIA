# -*- coding: utf-8 -*-
"""Parche para qgis_claude_agent: anade weather_models (comparacion de modelos meteorologicos sobre un area).

Se aplica sobre TU version instalada sin sustituir archivos: crea meteomodels.py e inserta el codigo nuevo en
webtools.py, agent.py y catalog.json por anclajes. Antes de escribir comprueba TODOS los anclajes y, si falta
alguno, no cambia nada y lo explica. Copia de seguridad en _backup_v<version>_pre_modelos/. Idempotente.

Uso en QGIS: Complementos > Consola de Python > Mostrar editor > abrir este archivo > Ejecutar.
Despues recarga el plugin (Plugin Reloader) o reinicia QGIS. Prueba sin escribir: aplicar(escribir=False).
"""
import base64
import json
import os
import re
import shutil
import zlib

DATA = {
    "mod": (
        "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"
    ),
    "schema": (
        "eNqtVttu20YQfc9XDPQiCaWdpK3TQkYeBFsx3FZ2EKPNg2EIK3IkrUPuMrukYrVwv71nlqREWTRqFDVsk3vhzJkzVyKiv15R/dMz"
        "KuPeiHrfWBUrdrPMJpz6XrS7kbCPnc4LbY1cPLNZrpyi1HrKnTaxzlXKnsKH2Mu4YOtsapc6xnIwOZt+/kCXH25oQ2M8Irq6Ho/p"
        "Qt7OP5/T5dn1VURnyqhE0cVkGtFUJBx9cMrEHNHvv8oGXS8WWpa/TMentNaKrnM2R+FqREunCu2H5O3cMZWGxp8m4xFlJfvCscKO"
        "Isf3Ok0VJUx5aQpAA16az+0DDWy4kWpfhPN+amMl9vr+MKJcYysWdJWJlFtHnoWExMKohNclp2umNC0F2IYKznIGpBI0ZZxgD39O"
        "HtCoBJCIqKRFFEMPGx9EaY8PPTQTGyBvSI0CvljlbfiDwhYqlY1OxTsV9B2By6Wl95TVIuA2doVOygyEDfElOAOJoNjSzR8Xrz9e"
        "XdDXkkkJn2woVwa6UnVMKhZi3vcX1nGsfNGngWhKeMFxYYcjxIR90BnwNTdmidoA7Qm170HlslQuqXyjDZiHBiPUSHCt2WmAUS44"
        "zOdw5E51ONz0RxSXyogLFK2UYPTiEIlB0O2F2DpSlW9r8LXmBG+xMA0OVWERIGBzgP9GIRK0p8mn8UlEf58EccKa48IpH8DHEBoQ"
        "Bn1N7IuF7Bz+Dzz7JZw7HU8i+jS9mQgc5zhVMWyIYIuGA+zOeyI0EFTrUpAIwPaUSq8E4/TyZnpdxSu4czoJDuKAv6F6x9FKmyS4"
        "Z7TlUhSDhxCQVZzD6QgXbcFaTd4ALDnxWMGv2SThJULUPNAPb2tWC3aZhs9AVsYGRr+rMAMsB+QruxkGYoX33PFaS0DjTLl4pdeB"
        "9/2MOiV7b0cUkkOuWPm80Ka0sC9Vf6palM4Q3B4KXEtEQK7AqNeBkUzSVUTVDCshHs8cguAQIzuVS49pklJ/6/s+ASMoaUUA2M0k"
        "7GmQcMym0volG0oNC4GL+hJ4HUEgEs1rJCAyBtzggawGmyFAsCjTAgxD6W9YAyMMFK8kcF0QW+eq52CRoXaFI0l0RHt6ChWQvixh"
        "Bn75ASWL5RttEAOZEsT9OhpnXhtxoPV9RAwYgaJCMC5LPqapkiyldz825WRDPzdxfNwu/9rkZTHz8Yozhfq/ax3htNjkoX3Y+T3y"
        "uvVdOEUtyKXOsD/4MpxX0SpnW0Eo2NosexH12JQZdm57TXTLZpX78tZEeO8uOuhRH3eVZpsbvcfoEICk05565ZwK4jVqqd87Apw5"
        "O4g5UHdrwSzyxJcuourVIOb4blvwO5VLEr9UuUZ2LZ/Rbh6gb3O3a2tN47OtFtcqvnSLsnZyN+wEtW19L0XWeP6pt3upKp7jL33i"
        "9NZRPY8cBMSjHDr+WmrHSQgLkV/LuuugZZyiUhnYskatCiR02lvPOy80tgFzqO4yaWcx3nbZe0yteESZi7Nvi5le+Dffww/VSlVL"
        "SdllivBZLpC+rDIMVii56MqmtVxy1lqFeWsRhqXtLmYDlc01ikH5JbOty/eZ2q66/b/XtTtD8ND25psRvT16+24/1k661eT/WcW2"
        "2aBxSelU0nBIZog4RXDQ4M3RT906d73tmYrzRGdTYUY0xs/RdHp0ft4puOmU/7NYBwodw6//ViDRFU/CBp4zTA2JLOYoAbNMFfGq"
        "q0Kebyee3by1ed1A23ehiO1mFPluZvEKtO5BnFubool22D6eO7gIRakZNqv5BSNC0JeiO6F8oo/tAShcyd0AnqsWh5qvrIy6NFdo"
        "ljJ0yfCHYVj6Xj10+KcaWsv69TF69Q+VukRP"
    ),
    "handler": (
        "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"
    ),
    "prompt": (
        "eNpNkTFPwzAQhXd+xdvSirRMMBQxoKpFDAUEAyO6OtfUKPYFn1MoA7+dc0slpMg5y75333ue4IkSwUno7Z8QpOFOFIEzS5JOWu9s"
        "O1rMV6/LGnfLlxr388cHKxerGqtybbJMFB2PobJOjCESvsWWQQmfTHnL6e2gqzYnYr2Wr/M2+WYGctlLvKk2ktiR5goNoeuGnSfs"
        "kTn0nCgPBmjdoMSEXk6QdVFTjmpVm2hjoNbUDpRMpED4qJmifUzXqHac/GZfYdSTUmOefq7QeNIawWuQA9ZFwRqbSrX1sTkSjYzB"
        "SyM49o2tyXHEx8B/HFA2I5xsfCAFdWYiCwy2m2LxbwdW4yplpM6rL7E+316Oa0Sxs0zOwmCd2YSi6s2+xbkvpw27zuwrKssh8Luk"
        "CsXkCaHk2kt5qWLJrh+m6vTsFw+GpuM="
    ),
    "readme": (
        "eNpNUk1v2kAQvedXzBGocatKzaFSKiFiUA5AlUjNsQz2AFutd6ydNYVLf3vfOkRBQt61mX2f+4Mmky/lffl1MqEpbf8Kp6PE3602"
        "4m37nWptO45MXo266ELtOvZiNAzgWytJNKrXg6vxOqrmq9cFPS1e6EIzLAWtN7MZLfPu8fWRnuabdUFzDtwwLatVQauMMF1EDrWU"
        "ZTkm010U6gOUcRSGsNFup2f6RFH+OO+ZGqGuD0ltDH2BNp2E6QBT0CFycgZyc4Fqzycpact1choe9hqlZkuw5X1/coyxJG0nONPD"
        "YyuNy+CeMi91Gq826SYCPbsWG0xakdlNgimAGmcAMvCQhAQD14QwxN2NZBolTexv0S8E8welB2qvo8hZYnJN3yKK8eBqj3zp5dfy"
        "88/1Eif6wJiyxAE/iD30HBtk+uH2JNHtL7nCnkMDFiY5O0tCMNhwUsQJHaPqefatoH/3g6VMHiVFNh3n+MyB9836e+NZuMSI58jE"
        "Dsh8NasKel69VDmQGMVzDQEFYYELzZhveY8hPB9/Z2IgwoB+iD660FwrGvSDPGPB6lBOGtLB1UDUTptcjDGWfAsgFvXIyeUOcEM5"
        "1kd3QiRWUnXrGP8BAdvAHsOGvhA87lVBQYdgBblm2vLu7j+KYhVx"
    ),
}

HOW_TO_ADD = "Para comparar modelos (ECMWF, GFS, ICON, GEM, Meteo-France...) sobre un area y ver cual se acerca mas al dato real usa weather_models (forecast / verify / hindcast). Para otras variables"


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
        # ---- meteomodels.py (archivo nuevo)
        mod_path = os.path.join(base, "meteomodels.py")
        new_mod = _u("mod")
        old_mod = _read(base, "meteomodels.py") if os.path.exists(mod_path) else None
        if old_mod is not None and old_mod.replace("\r\n", "\n") == new_mod:
            report.append("meteomodels.py: ya aplicado")
        else:
            changed["meteomodels.py"] = new_mod
        # ---- webtools.py
        w = _Doc(_read(base, "webtools.py"))
        if w.has("_tool_weather_models"):
            report.append("webtools.py: ya aplicado")
        else:
            imp = re.search(r"^from \. import ([^\n]*)$", w.text, re.M)
            if not imp or "geodata" not in imp.group(1):
                raise LookupError("webtools.py / linea 'from . import ...'")
            if "meteomodels" not in imp.group(1):
                w.text = w.text[: imp.start()] + "from . import " + imp.group(1) + ", meteomodels" + w.text[imp.end():]
            if not re.search(r"^import datetime$", w.text, re.M):
                w.replace_once("import csv\n", "import csv\nimport datetime\n", "webtools.py / import datetime")
            for name in ("NET_TOOLS", "DATA_WRITE_TOOLS"):
                mm = re.search(r"^%s = \{[^\n]*\}$" % name, w.text, re.M)
                if not mm or '"weather_data"' not in mm.group(0):
                    raise LookupError(f"webtools.py / {name}")
                w.text = w.text[: mm.start()] + mm.group(0).replace('"weather_data"', '"weather_data", "weather_models"', 1) + w.text[mm.end():]
            w.insert_before_any(['    {\n        "name": "ewds_download",', '    {\n        "name": "capture_map",'], _u("schema"), "webtools.py / esquema")
            w.insert_before_any(["    # ================================================================== ewds\n", "    # ======================================================= capture_map\n"], _u("handler"), "webtools.py / manejador")
            changed["webtools.py"] = w.out()
        # ---- agent.py (linea de prompt)
        a = _Doc(_read(base, "agent.py"))
        if a.has("weather_models"):
            report.append("agent.py: ya aplicado")
        else:
            a.insert_before_any(["- Para caudal/inundaciones (GloFAS", "- Para radar SAR", "- Para tiempo y clima"], _u("prompt"), "agent.py / lineas de datos")
            changed["agent.py"] = a.out()
        # ---- catalog.json (la URL de previsiones archivadas permite el anfitrion sin preguntar)
        cat = json.loads(_read(base, "catalog.json"))
        entry = next((e for e in cat["sources"] if e.get("id") == "open_meteo"), None)
        if entry is None:
            raise LookupError("catalog.json / fuente open_meteo")
        if "previsiones_archivadas" in entry["urls"]:
            report.append("catalog.json: ya aplicado")
        else:
            entry["urls"]["previsiones_archivadas"] = "https://historical-forecast-api.open-meteo.com/v1/forecast"
            if "weather_models" not in entry["how_to"] and "Para otras variables" in entry["how_to"]:
                entry["how_to"] = entry["how_to"].replace("Para otras variables", HOW_TO_ADD, 1)
            changed["catalog.json"] = json.dumps(cat, ensure_ascii=False, indent=2)
        # ---- metadata.txt y README.md (solo si hubo cambios)
        if changed:
            mt = _Doc(meta_text)
            mt.replace_once(f"version={old_ver}", f"version={new_ver}", "metadata.txt / version")
            if "changelog=" in mt.text:
                mt.replace_once("changelog=", f"changelog={new_ver} - Meteorologia: herramienta weather_models (compara ECMWF, GFS, ICON, GEM, Meteo-France... sobre un area; prevision, verificacion contra ERA5 e hindcast; grafico y capa de incertidumbre)\\n", "metadata.txt / changelog")
            changed["metadata.txt"] = mt.out()
            if os.path.exists(os.path.join(base, "README.md")):
                rd = _Doc(_read(base, "README.md"))
                mm = re.search(r"^> \*\*\d+\.\d+\.\d+\*\*", rd.text, re.M)
                if mm and "weather_models" not in rd.text:
                    rd.text = rd.text[: mm.start()] + _u("readme").replace("> **0.6.2**", f"> **{new_ver}**", 1) + rd.text[mm.start():]
                    changed["README.md"] = rd.out()
    except LookupError as exc:
        return "NO SE HA CAMBIADO NADA: " + str(exc) + ". Tu version difiere de lo esperado; avisame para adaptar el parche."
    if not changed:
        return "Nada que hacer: " + "; ".join(report)
    if not escribir:
        return "Simulacion correcta. Se modificarian: " + ", ".join(sorted(changed)) + f" (version {old_ver} -> {new_ver})."
    bk = os.path.join(base, f"_backup_v{old_ver}_pre_modelos")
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
