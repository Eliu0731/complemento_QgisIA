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

DATA = {
    "mod": (
        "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"
        "cB+l"
    ),
    "schema": (
        "eNqNVk1vGkkQvedXlLgA0phAHKw1KAd/hY1kbK/wHlZRZPXMlHF7e7pnu2eQySr72/dVzwRjG8vhADNV1VWvvl5DRPTvO2o/HasK"
        "7kyos+RiNO4kj4qcQ+Z1WWlnRX+KV+WXitjwSmWQUs50dH59RJ6DM3UU9UZjKvqimZ3N9/DSmzm3NExnckp80dzlbEJCKtXsK5dQ"
        "0JYyo1Y8pZOTveO/9j4OhtTL+tQc7U/o9HpOvYq9Zwv70nkEuOWscn1ydLqAMtQl+1udaaYMMcaUKpurMKE8FDjBPmNbacOBxu/H"
        "w/eHY1rDR1jpmEl/QCcuBZraK8F+MFqQot8+XhADGht4EvHoYURLr3I3oHNIWgUcs8dvyUEh8pDmx3ujwT7NjpFj0PRPzaQySf1T"
        "1ziVd1GvzPlK0eLy/BLlpDR1Dzie69yR4TVb/K7gVtkmrnGBTi5nMfHfr6+vgN04arqRucIRwgMDas3u+svnzyIsvS7gL6FbxKz2"
        "PyT0J4oIZ87rJbLaLuJgg0/bW9eNDYmYmhFIWUCW3uU1rKcbY+RvQjfWO1obHZCU2arMAyRSnhCNQh2o9iZQr1Sos8rzG8+Fq/jG"
        "qDXg/61tDq9u2SDI24HzwHeUuUptStUrdR77fKt90YziWoaw5MbIIPWKJdmfPuKo3tdAE8TbSgfEN1SHWnntRCtdwtFcVY4qzZbp"
        "rkabAPZCXWCCBsT3AyqUj6GM5hW6mvq6RP2SeFoSV0ZGKFAAJLTYFVx5nUHQO5vNDw8Ssg5RdBmczhWmsQ9vmQZq1Q77YHsDtS3r"
        "6iZkd1worODj0kZttS7j4rr0Hl3cOhe1aBemHpmEFyejvmmi6DaOArDaZSehDtu6gORrR+ZBBLHV8iAD3PmWvGCHq8dxmpAYoYV0"
        "p9axYbLiknn09iN5CUaMnkBR3qu1xEMfi/BEBWjYVLh5geGrYzQYwWqfUPNo0QT+Jlsc91b6cLWYTT7ufzjoT9HNB43tGR3s2vGp"
        "IM58/T2OlAJ7FOx1rpXdnUO7H29VNK8KeQct7SojtPSJWqaT6bU1uKC3vaxToTQYbTFeT/nUCbetCSQiMhf6uwsNVgy/WukW/Y5K"
        "Lxz4BzAmLc1ifFtO85FYkCx7B262rkg9AEYWxtfNIxPfjF9Khi9Eh61VqHIs7taUYcWAwSgSogP/7kw38+GVfjxLqGtxN624S70n"
        "LPnkrplEVgJj1Zgtz/HuqS3JQDUs3N3MFvxs7NSU5E6k/2g4GA6Ho/1xO4u7OwQaU0VpBOYbk2RZeRGkGtbtc1anOntjP0mM240M"
        "jIQwuWsoFMbnpy9RB70TYPt/4ReKetE0Xy4w3FOqVLKHf8y+LF5JXIVXCemZ57lDt1xDu0ihqXRkdLlF/ZOr4Xmwrdf28Ufy7n/j"
        "/db9"
    ),
    "handler": (
        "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"
    ),
    "helper": (
        "eNqFU9tq3DAQffdXDC4BuXXM5rK5FJqHXgm0ZTfJWyhhbI02AktyJXnJ/n11cRfTNEQPRjo6M2fOeMRJwIPzu54eOCnW445sDVsl"
        "dfziU/W+gLDKsrxBNSA8ysEZRd7KDoFtyXKCwytAhVb2vYn7sLVGx13bo+5MBQNahFHDj89fIPBHjdCi5tiEtCm9sEbB7410TWcs"
        "gVSDsR7WG/fJ9MZG5dtH5LGygN2g82RnwK3Um54+howrRyM3OYh0uCf7T/7Vbu2btf82yr1KoheJJ0WyDtLBT6MJjE1NmJ+18Rm7"
        "StTcnrgs+dHqdHTeDA4+wD1bNIsayjfH4pyftGVVQ0COI3IhWrHECTldRkgsaHHxFzqPSHd6iWfdhFymsHaJJxk5yqlFWmX1Kxvw"
        "pJLy8941+/N1ILHk8134hdHLYfJSwVsQ9dQQ1gWR8oCDKuEArBk1fzGmqkCE1oTYDgIj2c/12CAXynleDZuN2J7ZOPJ73t1uIPYf"
        "G9c6/P3B9OiJvxAaDX6XzrPUjkxyKTrXMp8gNr+OWeaXX0fdeWk0ixKZmF5I4k0Dxl6bwPyoGo4eV9ZsZRKt4aieRKuqKIo/XQoe"
        "9Q=="
    ),
    "prompt": (
        "eNpFUE1Lw0AQvfsr3i0JpEVBBRUvtqWnFEEvIlImu0OMbnd0P4L9986mgrfZN/O+doFHCgR2PJEZxcMyyCVC4Cguz1B9cYVDizh6"
        "GEcTN8iRMPBB8XorMjjGpgikct2JZRebW5Ap7/vKCdkKRlfZo+/lB1/8ndkLXoVjYlXOocVp9BISv6m70aHkwvq5Q504BGU0EKyf"
        "ujlKTx8UYNhZimCvFxTvQNOo2bSEOhS2pSRII3vGe1bRiHpHuwbH0jIrBZttd3PdKmBGNST8FapXq8XDy+Jyed4sT380cXAyW1uO"
        "hsJA4b+k5nCxKrLW7gMfJPHe0ZEDPkdvdS9DtTz7Beare2A="
    ),
    "readme": (
        "eNotUcFu2zAMvfcr3mWAHcRBg80DtkMRJE2NHowBWztgt9Iy6wqQRIOyg+bvR607ieQj3yOf7rDZHA6/zz8Ph80GDV4mjvv2BSNn"
        "RzoROPCFnJdkJevtzn2zb6216kSmwDgXfCl4LyOHvMW+RdyCBs+6CK7IPsEFunD9HcpOdCmsuH/qUS2syklqyL/SLyvldWZ99c7z"
        "Fi0GSiPluoivCcMg7wh85TQKsgRBoIwLp4WSBYkdZ1JvofUHyTj96DCvQ/DOkqo0Ow5GCBthtXe2gYT2Fv2x2e8+ozvWW5vEtJKO"
        "BCdR0LE8PT48lGRWH71pc8Kz7W8qon6yrCpXKseV86JsB10Ly4eFzsxRijPhzc9ZIi/qHe3wmF5FIxlLwKfCNft3s9sOomAitrAB"
        "I5mJi+fEeFvNvWz70cXnjzFD14hz13/7aorOm7WE/z9TnU7N8U/zZXdb725u/gL1sKDe"
    ),
    "sources": (
        "eNqtVE1v20gM/SuEL7YBW4rRpthNsYcma7gXp4e4h0UQGNSIlqcdDdWZkVOh6H8vOVKCXhbYw140FDnkvMevxx8zW89uYNZQu7me"
        "rWDmsSVV7Lb79eYaFjvmxhFsHV0wWfaw55pcXIEY26V6GEzUcBjU60AhkGcYwDjbopprikZN2Y+hJkjTpcXfh/1Srooq9h2FkzWW"
        "RPsgWtHpAysV3m0eAOGPt/f6F+wF6xxG4jfkKQJ3yRqMQFEiE0uwqqUUsk7ujQwKuPu0g44DGHL1aNl830ATNBx5+HzYg2ODDoyw"
        "FFLouGF4OHy408hC3jB0feXkXEG0csfhhQrliMZQjMLycSY3TabNz94x1rMn+bkI7JMlzXQKPYlGopCPOdN3d3D7D7wtrmBhlhPa"
        "GzA2IczHvxX8t2rM3wMK76o3appvJR9QC5FICU49QRe4Fpvw1TyMseYFfHCpD5IRDolfE7fd7f98l8l9peGZQz3Se+0TEdaTlOOM"
        "pW7zEccj5YMUqwLSn6n0KgZyli7ZT8HnNDrhHCiy618cOvK1JZ/yvcQdS71ONjeW4UaPnHBNch+cYvwxaiSx55S6eFOWMXGQVilG"
        "oNjZWBhuy9yhidbo63Xsxcl6rKyzaShHcsfLptgUV6XGK6eGKL7EEZjkleP/+UrOFYZ0PpJvrKfjSwv+/kgtGXMssxKnd/Ib2W09"
        "upVTweML4lKq/oVMisd/h3LEqC7HV0Szn4LmzM/HlJ//HBEcwlmqh62WAyE3wg2g0Tb8a66tPs+TU1X8HR5Zh1HGpA8rGEUv7UVP"
        "Ul4jAgI5kPEvZdjB0SBVlrll2Q9Oeu+iL3gRPMlcYbAiLtQwja72gzZsJ0YP11ewv11vijewu10Wr4jkrotzcFaIwm/OijH2IN0C"
        "HQYErOtjoJYTHR0OFOCr9bW4cyOj8REHOPcCWQDc4/1SF0WLQZbW1L6AVei7xO8zISFjvXH9IPpQsZPlNADVVjcbxwIO2FaSPog0"
        "bRIUOC3Lx5HJQytbaavVhG2uJiwCfeutrDUwvWZluRLWgSWbcEZDcNKZKWY/n34Br7HvFA=="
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
