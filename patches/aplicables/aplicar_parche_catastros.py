# -*- coding: utf-8 -*-
"""Parche para qgis_claude_agent: anade mineria_catastro (Catastro Minero de la DGM, Republica Dominicana) y ri_parcelario (capas WMS del parcelario del Registro Inmobiliario).

Se aplica sobre TU version instalada sin sustituir archivos: crea catastros.py e inserta el codigo nuevo en
webtools.py, agent.py y catalog.json por anclajes. Antes de escribir comprueba TODOS los anclajes y, si falta
alguno, no cambia nada y lo explica. Copia de seguridad en _backup_v<version>_pre_catastros/. Idempotente.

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
        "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"
        "pfE5pei/xjez2g=="
    ),
    "handler": (
        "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"
        "v0zQ/z9W9dIr"
    ),
    "prompt": (
        "eNqFUstu20AMvOcreJMNyPoAFy1g2EUaNA6CPtCjQK8Yl8Bqqe5DTf6+s5J76Kk3crkczgy5o2eOTM6Ck6QWJLWUzKvTXIaaDBJK"
        "cMqJ3ihKkjgjHDVIZFQ5CtIpWparDsunQWetSDQBJqtjQJBn+iJTufianwz9CAJTSbyCKfeOM6ccjTYnjeJcxbiXOshXiPP6bbsn"
        "dhm1943nN4mpod0HajS8WEMbx+NklcXM3kB3uxS98dBUjfSiHhMSbTL0eY7tTYpvSVLmwVry5cqx67ptR0fNTFzJn+7P7+BLoIEz"
        "2uu0OHLW2VJ3t1s9nDg68fDgJoS9JBD3UH7VRdhDGO2iXjmq/c+VqP0NEJ/3dScG4HhlSqWOmOogG41GhLT5cf4Kwo/LJlPxeXH9"
        "LyOI8/T5/AhfEHx8xeNK7IHkVa8SqAQs93h4/nb8dNjT0/en44EwEA4W8XXjQWsus2ZZkktJvwpCg06adVEPaozJ0Ru80jqqpLJo"
        "DVKvC6Q8zFssbAntayqp6kKGhlETJIEQYpyRRdrYJKHX0F+i/cb51fMskNXrQM0/JvVxaLaQmKvwtMCh9hM76u7+ANT9Bg8="
    ),
    "readme": (
        "eNpFks2O2zAMhO/7FDwmgbtBe9wCRYJ0sV20AdqkaI8JLXGzBGTRlWQjefuO7P7cKJme4TfUB1qtNpsfj4fNZrWiN3SQfmiDOqaP"
        "1mlEEfmBziglKZ8cF84l2Zm8ZMfpwiQBErs/97SvjQYpLxQgokmcU4v0JPjAod7vZzFaZEmjeku0Te7p+UjcqqRiywd695Yc95xp"
        "4Sw6yVCQTDfKhtm0DHCvSnLtgyWeDG7zqUynhjSyKzpybihJNaqVlzhEp7XkJJDvkxW5qOcq7nXU6kQ9XArQlwR3etEAMvRi0ALv"
        "wKmhKRAODUku7A160WbRhsJw4UQLaI9a3dbdgCC1V1t7RUoKxIba1q5kdPz2paEh1iGHTipG1q61YBckNFv2dk/npKeekxO4K+Kf"
        "s3fWGXUIihY/90eaV2dLJI9x5+5MjEFa9hX6FfaWQFZxOQKlknus8IAUpgU+x85aDVpt3lMeagR5CIXX/za++LzHzI9XyC8Rul5k"
        "Bthtv37ffdrSr0Hqq+iRg0aKNrFJGIWikoxa8KKy/H9BDAR04eynH7EFcN9qz1/MSGf2/hT4Jul8f3f3Gw5I9kE="
    ),
    "sources": (
        "eNqdVk1vGzcQ/SsDXSQXwsp2P2HDB8N2XadRq1pBewgCYbSkVky5yy25K1tx89/7hlzJkto4QU9LcsnhmzdvZvj2qWdU74x6pam0"
        "NzzLueHQeDfzqjekXsWllt9X3TKNZZ8jpcky3eu6nVuTM107GMCgYhpcG6/z3LiKbjU2s5Xd42T/SIziDl04vxbDE+epZhNkXemQ"
        "x8tclesAAzrIUf1YW+c5WlynWZNmg1I3LPcH/KgcbadHQwoOI9O0MDokU3HemBVj6HXQfsW0MCEHtDWxb3QAcDvEZVVb5Ua2sdew"
        "WnsHqEZhmOM+Lp1vTNFyaXTVOBxWZmUEKdW4rhEmBh4HBPpQTq9MZ69sQY+pjcNYGVBpGicwxWwDmJY9NpnI15B0aFi5IS10vozO"
        "CZyMpkBuFBi79Pnt3ZR4brRvsC+YinLLK50Jj5yDvgAm3/a4NpFZ91BZx6r3DpMVArEwWsLe+FZjBUzpKsRAXzNwkVsALNvEPwJ9"
        "fTsWEhfOlwweXTgjcMue+i8FG1K4HcPHA/H04Q9sRt9kNygIrW34XEIY2iB0rHVFLcSUwz+AzVO8O1jRyT/1+sF5ldz0WyGqrRCT"
        "37uzTuOdBBOkuObi0rPq9qZdVGRtR3vbqd9Ot+qRyb7MYlQOFBXX9gWVkFnzId7mEq5OHQmVKsr42bJePLO+457lSi2gSBcD3nor"
        "ND31atwGMAjzsmnqcDYalVxzZyLrzmeFm2fKjaam0aMEPC9M+MJTafMIcJuRMABlhdEk3jvGqd5HGFy6hxmcTZkuUlhq7xMFTIeF"
        "6IwkdV110be81j70aXB6QjlsSV4Uvq1jHvVFnfiXc4kF/FkxYgMBL8BUC8tJy1FTOHuEHX3JCByRssO+YCylL7T3G9IrJefCWKBA"
        "4JB2n05UrlyqGUOybSFb5nP3SI4e4Js+yuiSSuw5o8vJHd3fTN8ImC6LcV2WZTskjZ7SeHY1/rsb3d9sRtfbtcvJxxG2S1HQfvRk"
        "1MfRX6326wjbtc2PRlsVLr4CKVjoiBHNSl3EcMHWRmdvtXs1/fUXsIhT0/uLb74+/Q5kLC4K7d4HV50D+6MpHZ0cHx/jQAP5grRI"
        "Sa1R9RCeTCK7aSbezGoIQYMrc9hJJtsf1IU4qteimRQmpuRdVbq5sSbuGfxXj/miLvK7CVgFzR2UQIzkm7OScrzEVc5Lq5DYIagq"
        "ygmCkUoU1VJ7vQIAptPjk+9fQjhxSnt61apYnBDr19IuokADbm81CgMhRIgLOPxjPKXkkTsX7W+q3x5SKZCi1yTMQD+PX49uHvEv"
        "4lhFz/SjKboqmSp6VyS9vrqcvLn66fKwF7gil5WuCHy2E9ylct/ZXEDGUtxeiNW54IcfsYMgadtYyZS0k+c6LtMlrwlKxZ1IenQR"
        "K7qsSOzeZbAN/xiNYON/fG0gMjWYYrkM6vu/LcBvgJsd4PFH7JObAOyMu/+bcrQzTmUdIK2plI4NBty1qVX8W3T7q53mUkBEP+87"
        "/exX7Bjq3dKbaiqeEZk3m5p71Ulosof4odyr2dzg3p1DyO2QKods/GxZ3kvp55qMs/2uatqt6g+UbBBkHZL6pXPQQJ4rDc9tFD3j"
        "LTRv5TWU0UQEJHJIItoIpQ14amyFP3C1rmamms29ewgxryo891rcODPqon9YffpHZ/TBuVIql9d08i1AnfwwpPQk9M/AUbRdA1vX"
        "27wbIPGg3ph6R6k+OCupbD+VdMhHeVSEEukAaSD7Q+InOgBYSzyf0mNSqVlsaRndWKrRNsAKDjO4kFfWB6bKEJIB7OMoEDZ4MKHO"
        "vvsHiPMQFw=="
    ),
}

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
        # ---- catastros.py (archivo nuevo)
        mod_path = os.path.join(base, "catastros.py")
        new_mod = _u("mod")
        old_mod = _read(base, "catastros.py") if os.path.exists(mod_path) else None
        if old_mod is not None and old_mod.replace("\r\n", "\n") == new_mod:
            report.append("catastros.py: ya aplicado")
        else:
            changed["catastros.py"] = new_mod
        # ---- webtools.py
        w = _Doc(_read(base, "webtools.py"))
        if w.has("_tool_mineria_catastro"):
            report.append("webtools.py: ya aplicado")
        else:
            imp = re.search(r"^from \. import ([^\n]*)$", w.text, re.M)
            if not imp or "geodata" not in imp.group(1):
                raise LookupError("webtools.py / linea 'from . import ...'")
            if "catastros" not in imp.group(1):
                w.text = w.text[: imp.start()] + "from . import " + imp.group(1) + ", catastros" + w.text[imp.end():]
            if not re.search(r"^import datetime$", w.text, re.M):
                w.replace_once("import csv\n", "import csv\nimport datetime\n", "webtools.py / import datetime")
            for name in ("NET_TOOLS", "DATA_WRITE_TOOLS"):
                mm = re.search(r"^%s = \{[^\n]*\}$" % name, w.text, re.M)
                if not mm or ('"weather_data"' not in mm.group(0) and '"portal_geoestadistico"' not in mm.group(0)):
                    raise LookupError(f"webtools.py / {name}")
                anchor_name = '"portal_geoestadistico"' if '"portal_geoestadistico"' in mm.group(0) else '"weather_data"'
                w.text = w.text[: mm.start()] + mm.group(0).replace(anchor_name, anchor_name + ', "mineria_catastro", "ri_parcelario"', 1) + w.text[mm.end():]
            w.insert_before_any(['    {\n        "name": "weather_models",', '    {\n        "name": "ewds_download",', '    {\n        "name": "capture_map",'], _u("schema"), "webtools.py / esquema")
            w.insert_before_any(["    # ================================================================ weather_models\n", "    # ================================================================== ewds\n", "    # ======================================================= capture_map\n"], _u("handler"), "webtools.py / manejador")
            changed["webtools.py"] = w.out()
        # ---- agent.py (linea de prompt)
        a = _Doc(_read(base, "agent.py"))
        if a.has("mineria_catastro"):
            report.append("agent.py: ya aplicado")
        else:
            a.insert_before_any(["- Para estadisticas oficiales de la Republica Dominicana", "- Para comparar modelos meteorologicos", "- Para caudal/inundaciones (GloFAS", "- Para radar SAR", "- Para tiempo y clima"], _u("prompt"), "agent.py / lineas de datos")
            changed["agent.py"] = a.out()
        # ---- catalog.json (fuente nueva: sus anfitriones quedan permitidos sin preguntar)
        cat = json.loads(_read(base, "catalog.json"))
        have = {e.get("id") for e in cat["sources"]}
        new_sources = [s for s in json.loads(_u("sources")) if s["id"] not in have]
        if not new_sources:
            report.append("catalog.json: ya aplicado")
        else:
            cat["sources"].extend(new_sources)
            changed["catalog.json"] = json.dumps(cat, ensure_ascii=False, indent=2)
        # ---- metadata.txt y README.md (solo si hubo cambios)
        if changed:
            mt = _Doc(meta_text)
            mt.replace_once(f"version={old_ver}", f"version={new_ver}", "metadata.txt / version")
            if "changelog=" in mt.text:
                mt.replace_once("changelog=", f"changelog={new_ver} - Republica Dominicana: mineria_catastro (Catastro Minero de la DGM: 21 capas con filtros por titular, mineral, estado y lugar) y ri_parcelario (capas WMS del parcelario del Registro Inmobiliario)\\n", "metadata.txt / changelog")
            changed["metadata.txt"] = mt.out()
            if os.path.exists(os.path.join(base, "README.md")):
                rd = _Doc(_read(base, "README.md"))
                mm = re.search(r"^> \*\*\d+\.\d+\.\d+\*\*", rd.text, re.M)
                if mm and "mineria_catastro" not in rd.text:
                    rd.text = rd.text[: mm.start()] + _u("readme").replace("> **@@VER@@**", f"> **{new_ver}**", 1) + rd.text[mm.start():]
                    changed["README.md"] = rd.out()
    except LookupError as exc:
        return "NO SE HA CAMBIADO NADA: " + str(exc) + ". Tu version difiere de lo esperado; avisame para adaptar el parche."
    if not changed:
        return "Nada que hacer: " + "; ".join(report)
    if not escribir:
        return "Simulacion correcta. Se modificarian: " + ", ".join(sorted(changed)) + f" (version {old_ver} -> {new_ver})."
    bk = os.path.join(base, f"_backup_v{old_ver}_pre_catastros")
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
