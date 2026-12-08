# -*- coding: utf-8 -*-
"""Parche para qgis_claude_agent: anade la herramienta ewds_download (GloFAS / Copernicus EWDS).

Se aplica sobre TU version instalada (por ejemplo la 0.6.0 con animaciones) sin sustituir archivos:
inserta el codigo nuevo en los puntos de anclaje. Antes de escribir comprueba TODOS los anclajes y, si
falta alguno, no cambia nada y lo explica. Hace copia de los archivos que toca en _backup_v<version>_pre_ewds/
y es idempotente (si ya esta aplicado, no hace nada).

Uso en QGIS: Complementos > Consola de Python > Mostrar editor > abrir este archivo > Ejecutar.
Despues recarga el plugin (Plugin Reloader) o reinicia QGIS.
Prueba sin escribir: aplicar(escribir=False).
"""
import base64
import json
import os
import re
import shutil
import zlib

DATA = {"geo": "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", "schema": "eNqtVk1vGzcQvedXDHTxClBV2bVRxAYCKLYT5BAnsFvkEASL2eVIortLbvghRSjS395HrmLL8ab1IYIOJIfzwZk3b5aI6O9ntPuNDLcyOqWRbJQvld2YxrIaTe4vKPG1013Q1qR7F9iyWzIpDtaTEnrd2FfzGyputA/SctpX3CTJvBEXOK3emGgU17AhWefcduKMrqOn88u3N2OcNXTJrtnSB4bALOmCoXoTrBMqLj9c3IxPyQkbbrTXnlZaOdvYpa4t1h7X0gqxwvjh89+fU7E+mc6osw6HC6mDHVNtDdUcVQpOs9OWCqfX4kqlfb3Co6TUpgwrKRv2oTw6Llc2Oj+eEN5snRMTNGPzOeo1N9hJeorRshba0iq2oljll/gojZ1Qy02Tnz+bzE5o6VhZP6V3VaOXnCK2FA1Vlf1CH60geRMouuQtLY11QT7B8MFW2PkDKmyXEshNm1231oSVh1zx1iM5XhskqE5a1Iln+uf5jN6+7FOgeUrXKXBBOj9HIQQZfcxJWPGWaYk1oreIgIL9S0xfEeSdivltRESeXtBc3UaTyr7dlf8FnTe87mu6iCmuvPwmzHXDZa6lC8k60tHoWkytOTtASbJFgkPINlKdUYh09efV+Zw6rdgjv706LEOhjy39obziMKX3Gg5hZ6FdmxGGBJo17MNeJ0GnI8q72jZ896yUZmCQqWi1iQg3xdkjGzec+NjkiGvbWnLAgzgqriScX7z69fX1m5dnuKw4ZRaGUEemigHx8ZRuNHkhXtqQve7cKFkDFEAKSn5rq1KrUwI62owPE2WN1APQGaS9nDqGHkoakwH3MKy+2ul9bv+hUzqAARhC6oIogObyen5Cd2cqoVIMKt+MydKBRsUccKtxe3f5j4Rbn/zqVE886DK9D3hD6uyDxkMZMsRPKQbd9PEGMSrXN4Gk5Y4zIPq2S6AGwHzQIW6Ropw2oD2XbbpPOtp0MZToShAKWOeer7I0bLvMWba6RWfv6WVp5xK5BC3+kWaWp4ZLkjsz7BxvRxN4BX/5ByIT20rc6OvkEQ/+sGNx+bHP3MJPdZqKshz2Ojfoq+Ke5saD3npq+AnuDn85PDrbJ1H0Hzhs0GmioZ/i8rfDp7pcg7+4auSBbR8cxkfyK6geTj6OnsLyScFFYxeLcoNmcOU9zSeRN3ZTKtDQalhsdVNuJGC8eZhX8mX0aShiYFPFOpS7YP8z6v1Gzmnc69Vh67jK5cKCB8P/GTcSarVIR0unq6Nhe36bJnqJ5Pm+OkMmv6vf+73K7RTLk3JGRcRI+nZwjIPMFrtvh/XxMJA3rEOZ+VmGAfTY/2VPty1/0eDWe94vEpZnkwfIOpoNu+3592nvvd7xc6LI4LjiW0uYp3kEgaeLHxD1sGN84PgnJzrlL41yDBtMyjRA0/dYnrwFztoIVsIVvpv0wz53H4BP8Hhl28rlb56UVFD79/b2trvl18mzfwEu2U3D", "handler": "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", "catalog": "eNqNVV1vG0cM/CuEnizkLDkB0sIKUMBVlCJo3RqRUT8UhUDtUtI6e8vrfpyjBOlvL7l3spMCLfJ0ut3jcDgcUp8mzk4WMKEHmyYNTAK2pO+ru9drWHJHMThTEpz95PnN1RrmsJJHAy6UYNE4DpSmGmgw057jUYNvKUYKDEcw3rWo15aSqbgY/RHuUGDDHl5jRlhnjgSWYLm6Xi8gEgb0LrkEB2cje947wzDmPzNYLPoGBI81S3bYQHDUUwOH0pJFK1geUiHPDVw0Fy9hH9FyauQ8SZrnl99fNtC/nF2MBy8uXnw3FbJaGXQYEVYlcoczeEd/FUfCzhTJhPJN5vcUFDAXlznNtDY0hlKS6v6YYOdqtfwQPKOd/CkvPUW3c6Qy79An4TlJWeI1YnJ187aWLmpbNsJf0liErmy9M6ivpDVvyZDwunn39ver29X57W8/r35twLBHjc4Rt3jPafqq0m8pR056UYs8ws6Xe4bkAnSRtxglMJxKErl9rULyUUi1+b/oT+MqtkTYYqTUr9yAhrosQCUg9PQRRBOh8kDbqr2VtibK0xksXcaFmGXHsa1uqcU+Aa1ainvJdYRr6fqetGBYU+yFAZypIaaV3Hs6PnC0g8h7zzusbqXx+eTGr98oDdZUy+iv6Hh81AvrkjmgENCXnWe29fNHejXFOBiG2vp89GS19RcuHDRMTzASp+0v0SvtT9UbIu4h5y4t5nMFntX5yDR7yjmjMpcv51GaqK6e988r1UHSzVD75uCSTI3MxTcijuFprmWcDyDnJ5BBG8Mtb0rCuPl2ogd+OM98Prq+d4njyPBLADnZoj+vyszo1PF/QU0+6ySVfKha5WNXnXggtBTrYuKMerIUw1bbjf4dRxHVgv/NtIHBsepS/+TuR6vCWUcylAL7ehxd+AFkjbUJeAclke4HQZSoXMYlIPCJZVVpbNw5LxE6zfVyqnSu7kvKlPTc3pegM3TUhKxHS4891SHdaSHDz+HybDgB3cEyQ2sSsF4yJ/Ed4P9UOasiSlM2mU9LfXPaRXXot1v+AM/gSBglzzNoOeRDEnscZT32GB1uvSyoceg32obpQiN3Tga4GYmIiB1lV+e5vo2LyFfKups73VaimAyXEPYQUZSIuslkuVk3dHCLMqZaoAPZJXLRYlVBsAYE3di97PGe5Hu45+3G2WFBRzJFv4iiiCzxrlBSnKAXHEW7x0TSV4S/Ly/g+seFNFJUdNR2sSKqGjO4iRw4STkivXQt6z3Xvah/RsMfQFDxpeBcLEjHE3c1i5BdLa/v3lQQUa5VKQIbZ3lRyz6xEaE8h73GS6cD7TG7XqoV4tp2qcDjR+kJvdKwzpe91IIyUMq3CvIhy3ZWweV/1bATA1uaTT7/A62JpoY=", "prompt": "eNo9UM1Kg0EMvPsUc7RQ9QF6+qg/tyIU8VjybYKmrpvP3U1r396sghDIMCSZmdzgmSohkTPlOy1emJJakYbrp2yP036NrS1SiyZveHi936/gjSBnbge2c8lGjGQF82zfuOAiVNsGVb5cpQoko9uHFHAgb05VDW/RmNgQ/HT01ofe7mW3nbAoU0NRUJJl8P8HRmWkd+qr0FlcWNDHnYrPcN6tjZEcaSzTBk1D8uSST4KjzQfldbhKHmHo1/AfGXMl+EW61rE8wPjA7dUPwhFkgA==", "readme": "eNpNVF1v3DYQ/Cv7eDYuihPUKOIABq72pQjapEHPqF8CnPbIPZkORSr8UHz/vrOUY+RJJLXLnZ2d4TWdn190l93b83N6Rb38sHlv44/gI9v+iqxkw2lgslxixhbhf/r4YbND/OomTpKCMzXTdpQ0SDAn+sSBBxklFNpJmp2RM+R52nLyJ7pnJISBbrkw7UpMckVJkOJddpkenE3Rx8GZiHXGf10BBSq/eff7O1rNl90FTTHh8CimxDXNv+HExEB9PuUi436WlF0M/dm6HRuulj1Zx8khHB3FlADPMTbfq5vZYyfaXHAyC53ooY5i2TbcuYqPJIFG9p416mJ9cUlDYhtzR9snNwhVVD8c4lOP5P4knHJPqzgZwEDpfoyhPOR+Tb3lU/tOKdpqyr6cJukVZo7egWSxrx3AJNR32LWMwvtjTCOXnoIUY4+vh+QOb8/eo5fiRiagLDxyiHRMrRXU9G50S1M/Z7imyWGLWkeH2xQbCAizY0JfkxSnR9R2JrZWMbX7212jMVePieWqNdE5+lyEgZjEoD3RyrBlpRlsMB04WD7raOde7iucEDBypu9V9FQy9ANcVmaQPC80PsbD3tmeJk4MaZiqMck3FUxVMmUXcK5406/AO/osRrIruF8BmAoqWOdUKg5furkiNjKV1qaHOoNxy08lOkvRUaPNiQeHW1aT9ovF7bMp1nSH6WSKR6oZ0gYPccINpVKJ35ALuLlNHevNYwU1ma5pYx9rUAudnq10TTeeZ2meOirUZfnzpyJVRg/oCTz0X/79+N/mbvvq7p+/tp8hIMglUpbn+YFKGLczGDpE05kXX3ZS3+uIJHh0/asa6OgUJDTjvcy8gMe8NrPL8aqNVWCU0gRDPobBlYpkSHDgAtNkKk5CmxnEfPAy6phDNM42uyzPRKs++QoyiXE1JNQEIU9Fgrq0Uf+sIIAx0WEgi0w1lfE4gFILb3T0N6hBrRAhe4M1qgDDOEV9QhQw3CxJ5wczGcWrTshxan3g0u3Np/sPHf3BWaWKQFV5NFVfq2YImuoBqc3m+Lf58lFXN7fow2txaHKUkpansD1FJ0V59PVRsY+TlxKbRULTqTLDaXmGFj0q0u5r+Br+B+PO7gQ="}


def _u(key):
    return zlib.decompress(base64.b64decode(DATA[key])).decode("utf-8")


def _plugin_dir():
    try:
        import qgis.utils

        mod = qgis.utils.plugins.get("qgis_claude_agent")
        if mod is not None:
            import importlib

            return os.path.dirname(importlib.import_module(mod.__class__.__module__.rsplit(".", 1)[0]).__file__)
    except Exception:
        pass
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

    def insert_before(self, anchor, new, label):
        if self.text.count(anchor) != 1:
            raise LookupError(f"anclaje no unico o ausente: {label}")
        self.text = self.text.replace(anchor, new + anchor, 1)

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
        # ---- geodata.py
        g = _Doc(_read(base, "geodata.py"))
        if g.has("EWDS_BASE"):
            report.append("geodata.py: ya aplicado")
        else:
            g.insert_before("# ======================================================================= GBIF\n", _u("geo"), "geodata.py / seccion GBIF")
            changed["geodata.py"] = g.out()
        # ---- webtools.py
        w = _Doc(_read(base, "webtools.py"))
        if w.has("_tool_ewds_download"):
            report.append("webtools.py: ya aplicado")
        else:
            if not re.search(r"^import time$", w.text, re.M):
                w.replace_once("import tempfile\nimport traceback\n", "import tempfile\nimport time\nimport traceback\n", "webtools.py / import time")
            if "QTimer" not in w.text.split("from qgis.core")[0]:
                w.replace_once("from qgis.PyQt.QtCore import QUrl", "from qgis.PyQt.QtCore import QTimer, QUrl", "webtools.py / import QTimer")
            for name in ("NET_TOOLS", "DATA_WRITE_TOOLS"):
                w.replace_once(f"{name} = {{", f'{name} = {{"ewds_download", ', f"webtools.py / {name}")
            w.insert_before("GBIF_URL = ", "EWDS_POLL_SECONDS = 6          # intervalo inicial de consulta de la cola del EWDS (crece hasta EWDS_POLL_MAX_SECONDS)\nEWDS_POLL_MAX_SECONDS = 20\n", "webtools.py / GBIF_URL")
            w.insert_before('    {\n        "name": "capture_map",', _u("schema"), "webtools.py / esquema capture_map")
            w.insert_before("    # ======================================================= capture_map\n", _u("handler"), "webtools.py / manejador capture_map")
            changed["webtools.py"] = w.out()
        # ---- net.py
        n = _Doc(_read(base, "net.py"))
        if n.has("private-token"):
            report.append("net.py: ya aplicado")
        else:
            n.replace_once('("authorization", "x-api-key", "cookie")', '("authorization", "x-api-key", "cookie", "private-token")', "net.py / cabeceras en redirecciones")
            changed["net.py"] = n.out()
        # ---- dock.py
        d = _Doc(_read(base, "dock.py"))
        if d.has("Pedir datos al EWDS"):
            report.append("dock.py: ya aplicado")
        else:
            extra = '        "Pedir datos al EWDS (Copernicus)": ("Pedir y descargar", ""),\n'
            if not d.has('"Descargar MDE de OpenTopography"'):
                extra = '        "Descargar MDE de OpenTopography": ("Descargar", ""),\n' + extra
            d.replace_once('        "Descargar archivo": ("Descargar", ""),\n', '        "Descargar archivo": ("Descargar", ""),\n' + extra, "dock.py / CONFIRM_TEXTS")
            changed["dock.py"] = d.out()
        # ---- agent.py (linea de prompt)
        a = _Doc(_read(base, "agent.py"))
        if a.has("ewds_download"):
            report.append("agent.py: ya aplicado")
        else:
            a.insert_before("- Para radar SAR", _u("prompt"), "agent.py / linea de radar SAR")
            changed["agent.py"] = a.out()
        # ---- catalog.json
        cat_text = _read(base, "catalog.json")
        cat = json.loads(cat_text)
        if any(e.get("id") == "ewds" for e in cat["sources"]):
            report.append("catalog.json: ya aplicado")
        else:
            cat["sources"].insert(min(4, len(cat["sources"])), json.loads(_u("catalog")))
            changed["catalog.json"] = json.dumps(cat, ensure_ascii=False, indent=2)
        # ---- metadata.txt y README.md (solo si hubo cambios de codigo)
        if changed:
            mt = _Doc(meta_text)
            mt.replace_once(f"version={old_ver}", f"version={new_ver}", "metadata.txt / version")
            if "changelog=" in mt.text:
                mt.replace_once("changelog=", f"changelog={new_ver} - GloFAS: herramienta ewds_download (Copernicus EWDS: caudal historico por bbox, con tu token; cola de trabajos y recuperacion por job_id)\\n", "metadata.txt / changelog")
            changed["metadata.txt"] = mt.out()
            if os.path.exists(os.path.join(base, "README.md")):
                rd = _Doc(_read(base, "README.md"))
                mm = re.search(r"^> \*\*\d+\.\d+\.\d+\*\*", rd.text, re.M)
                if mm and "ewds_download" not in rd.text:
                    note = _u("readme").replace("> **0.5.2**", f"> **{new_ver}**", 1)
                    rd.text = rd.text[: mm.start()] + note + rd.text[mm.start():]
                    changed["README.md"] = rd.out()
    except LookupError as exc:
        return "NO SE HA CAMBIADO NADA: " + str(exc) + ". Tu version difiere de lo esperado; avisame para adaptar el parche."
    if not changed:
        return "Nada que hacer: " + "; ".join(report)
    if not escribir:
        return "Simulacion correcta. Se modificarian: " + ", ".join(sorted(changed)) + f" (version {old_ver} -> {new_ver})."
    bk = os.path.join(base, f"_backup_v{old_ver}_pre_ewds")
    os.makedirs(bk, exist_ok=True)
    for name in changed:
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
