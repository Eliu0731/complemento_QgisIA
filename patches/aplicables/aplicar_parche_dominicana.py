# -*- coding: utf-8 -*-
"""Parche para qgis_claude_agent: anade topo_rd, sgn_geologia, arcgis_hub e iderd_geoservicios (datos abiertos de la Republica Dominicana: hojas topograficas NGA 1:50.000, mapas geologicos del SGN, ArcGIS Hub del SIUBEN y geoservicios WFS de la IDERD/SINI).

Se aplica sobre TU version instalada sin sustituir archivos: crea dominicana.py e inserta el codigo nuevo en
webtools.py, agent.py y catalog.json por anclajes. Antes de escribir comprueba TODOS los anclajes y, si falta
alguno, no cambia nada y lo explica. Copia de seguridad en _backup_v<version>_pre_dominicana/. Idempotente.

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
        "eNrtWVtv20YWft9fcaAXSoAs28k6QZWmgCxfokUsu1acPLSBMSTH0rgUh50hlajF7m/f78wMdbFlR2mQIAXqB4siOWfO9fvOGRER"
        "/fkvCn+NXExlo0uNUhf62qSN9vJRKm1iVFEqnfMbr/StsMTvjY24UQm+7HcP9jp7e3uUSsoEXcqiijM8oSM9VTkuckFNK42SdPz8"
        "6dPw2vC0tzscnPUo0TnJjAa5LVVZlZr6wpRBuqYzlalSmBe0/2SfJm7zU6kvjk5YzAEJ2t+ns8MXkGhpquwUH17+oYISupTQ40Ia"
        "M9/pC1uKXKYivHCVq1mHr9/Ij8K2OvRaUCHGKheLmySxhAoDMWOFhYU2VOWscWl0RiIv1U6sS0vNXl7Fyrbo90pSrslKstqUUnSd"
        "Yl5v3IzFrcjD/qWSuVMmo6vR6ajt1ooMr1KmvTH4ECaZqJm2HeolCWIgbZeiTNkyoiark8obmZS61aW4srDVb8VPcj2NjSQNdVM1"
        "1tSMDoURE52LqE3RwQ/P9+rPnUHUwnu8KI71R5oT9LJVvXDurqE5Cbjio5qKVLygKNUf8kyLNOoS54gwYwHnCAiaCaMWVjenAks0"
        "PXPys0zw8lbb+QWOnCkJPyGOiOqbwckJ1Mb3HWGMigVemBZGTVUK9XXB9ousTSt2k1UtKOiEOQ1kTj+fDkYdGiGtpqLAg+NRvzc8"
        "7h2dj3YVxEkLtzYNskEaujw9hOusMjMsLOAfmknTJtiNrMvUH8LAnrHUxmA/I/NECTzmCEN8KkqImrEeMDiTCFIfyzi4N5XMYZaP"
        "tIWkVHRWq0rlRVVe22QipwJltSxF97ScF64cdXwL4Svr3FMEoYDTlLT3VrrnIgnF+udCkC2NyseNNjVkXk1x55cG5xDfqMPYeP/f"
        "9n1ZyEkzf0DUHWRggd17WQcPcB5QU9526H4GthqbduUsXNsU6SDmvKcq5dSuPYI9sTQQs1Gh3do8mKxRzbKNZEYE/aXLtfecM4Cb"
        "VKO0fM5yJWaaFEJoLCIg8o1q2omUpd1W0eC4DYoudfROs3Cf9yMQ6CPCqQOoLWqKnflLXbvwZe+PSkTvWy+AH1A5F6WaoVpdNW/U"
        "nAsPKbSmX6x1JmHp4/q5dcowYgccXpbu3NeggetWsYlKU0ngax8lcyMyh42Zw8hxJQygBrIgqLNR07RQa1pyTMaI92NacolnFaMF"
        "u81XOko51Q5sWefm8yc7z/b24LBVPTOPxgFyN6pjpLAP1taDCk01AqLbbPK0QuoBZkRGlYX5SvNlIVP4FFUN1L+38crXcBk+NhC4"
        "HefXgKtMj5V4hMXPHDCGFxO9HYezb0bSzBQ8yzH3a2koPC5Tc3Q6hI3jvDPWcSdlTvrf/pO9kLMoMvb8OpYyrl+9OaP9H4Yt1wiA"
        "aVSeqkR+Od+tEFozk86sBb3DkNMhqzRDXFoPkNmEGwbwltviaxHWKlEFTmqCYccyd2ryg9oxmZxzx9By/JO4FSvcs85iWGKrDI0T"
        "k/mSzDp0wU/rDFmuD97USE0byMtZS+z6axCduLa6MsmC44Rz4T+cFrAXGPxs7/n+V+WzvyeBbSIudtXOYADG+krsdJ+TNjDSi8BG"
        "Lz0feTIygY2+ARnVJPSZRPMF7ABmGyt7PaniR7jh0CHBfImDvs2F8lbhHUs9k6DDpldVvO7U0eDq8BgMEB25Bf4rANUBOgz22ZCB"
        "XKAEBiggX8LQw4MY0hRX2OOVRrCkR3SAwkwxTbRBmyAhVSieRmLGWr3LOHcru0CiGxHLkselts/4XJZ8daPNFJ1QguWAeTdttUkg"
        "zG2GaQBeiRFRWu72LcNpgiY95YVjjlmbBv23+Pe21++3wQUJmGMKIaXudDqtNXqykluGBwhKuuk2AYICcn0H4vzoLCzlxxI7lapA"
        "OtxIUVbAGes4lgt9Igp5ozJcfpAxcwH0LwrmD3YZGHeTh9rBQUxr7AREIBHTAhHBsmoqjQMwGMLm+gLlsY09gBV3STBz1L32blBQ"
        "3ZHjrI8YNiKUlEqBATzQZ1DIGxtVJot4jU+gVtsRDOxDLliKPkzQFMCJo59fr7yEtYye7bUhD+HzDMhl/p/R+XA59vUxXQbvQKfa"
        "MA5xidwImD0YnpxfnvXeDPq964vL87eDYX/Qa6/dPrsaDvqDi8H5aP3+Ye/yEjeRAMe2zrG6uCchdwUSaAw94PiaKl0tOBsI6TFx"
        "Rww1R39nJOqz2VEAzOPPh6kUmSy3Y9LIqiqW+Z0iQXQ5n1w9rMKKJ48OgKrjMauDkG8Gys9gc29ZFx1SJmIjPBr5HN1F3FAbeeD0"
        "GkYe4POw02dsGd0pbm4YFuXNX0KBR/BIhBqPNu6bSeT1p+K3wAS+u0AF/uJxofH+YTV94cB2o3xfuFENrvHtzOcM2vU8CEBgdyPp"
        "byuAKBeAJxbNva2PQph2+bQQ05E7g9qINZujAnj5bK2uLl8HUDvxAeIBR5pdDEj+aglF1FwfrtkLmxXJxBxNwXaNwhKRPU5JPlr0"
        "LFFbvkayD7QLDjy37Gmd4R52aQ1s0VUi+X9tHB2PHCwCxiPgXe/V+bAX/dqgJvuDzyYDnzB8sy+/6iHOtmc3G3XA2eN1qDy7ZUDC"
        "xO4PLe8TXB2HJxiW99p8EC5pn68fCExovbaOS5g1/BjuUiJQ27frElUqTcqnCHUG2ke6xdOV14LWg6PjyyNqDvIbI/iwo0rgf8d4"
        "vjE8ttxr8cz6yGkD+jBWoz5KcP0o8+hwgDhk6KYc83YsXl8eN0CZULWcmu/OkNHvzt7w/5ORmwRCE9YfvbvTwDlQtvdaOJzK+AnZ"
        "pQKn/nNamhvmcmAIN05c9NY1WzyZ845YEjkrIDfDoQDP1Bq/aoR5fQHUdqV78+1oyfhr67v8OlMly2ODIQ7dcpVyKbAr+WeCmI8l"
        "eLWc4ZHwpqHDwiif8AYThAB+pRMj8t8ylXMTWxsQco7PLjLp+1GHxnPqX4429ISLroqN9G2fs577vnuyPJ+O8+7SxKi10vn5Exqw"
        "XvI7usO5T/uVk3zf7K30eccXo9Puv58+eRYOM94eXy41gnsWehqIYhYRaXptJM7g5LVTs/kbJpKX0YepBfGCNF7+CGfshnwH9usP"
        "9ic+7sGrL3/09vzUIncyUke5PgRZpPuuy8y5v6P8T1muLUSQ04pT6Ptr83zOuwbPWfWJVs+//ymxLt/5DifqplbD7xXo1wnFZLis"
        "3C/t8bz4rp+s+AichzDDebM4xfHZvSVzbwfXdbqv4nZzkfnLQo++X6pE+f2F/qHv+4dF+OoWYmHynR7iG7P0wZKkD/6eHP1/pTbK"
        "FA=="
    ),
    "handler": (
        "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"
    ),
    "prompt": (
        "eNpVUsFu2zAMve8reHMCpG6GYhiwoAVaJGhzCYp0PRu0xDraZNEj7bT5+1F2UmwnP4lP5HuPvoJnFIQD/0KFnjtuBN+Cs8PXH9+W"
        "5XK5BE8QEfbUDXW0Cqy5DclAQpgpSSDYPd7D5vvNzcKIeua/pnAsM/5JH6hzGBTH/pX4FXR5ZoudsRviyE1w/N/ECC8kx+ACw+OF"
        "ADu0c8I49tImVee3pgNdb6XbIgbtC3Cc4M9Acrqua/6AE8SBGobC83uKjL5YgRplEiCoPQmQmiNCz7qAxHAk17OQzsspoJC8Wfb5"
        "yt66gJF00rl9fdjsYLanxmYLw8tYHf2TqCHL4IkbzM2gY4FO+BiSkRbQDhZk6MwlQ40iBrI3FGfNqsNQ54TtdICrO5PwxvmbHVxk"
        "xdCG3pSw7WzSdAI32pq2sF1v9mtrPindbWH2OV3/GW/YZ/Whz9BED34BbqBkP0JZltP2gifxOXM9r0ZhFvFkJi+qzotV24oFKDHP"
        "QO8roZZ7qkYy/LYob4v3Vot5+eUv0rXdCQ=="
    ),
    "readme": (
        "eNptkk2P00AMhu/7K3xso2woWhDSroQK9ENFqKB2C8fGSdzUq8m4zEzC9t+vJ2kXDpwyGXv8vn7sj5Ak0+nP+WY6TRK4hRkG8YAF"
        "k4uHisAgbOjUFoZLhJk0bPVgEUbv4EjOYcNkA/oUPFsoDXbkx/eQBznJ3lU5FPiEWsSr0FGe9BsjtcODlvHw9v79JJtMJio+aK2X"
        "n2DkyTHB/MPdXdo/HUI7y10Wz4/0jP4BSmkEyCOcsGZ1RD4gBKf5rToRG5wYQBv4tpDg4XdLYAU8gRcXCNN4jO7spX7QTirUHwO7"
        "7XKb9i/QSPSvLBr2jX6WJD9mizGce2cq00VWmhgjj6vF4gFyX9t9TWKkZszBEAFZ6LhTuwbYVlxSL5MkW3IdlyzxcUwvBdao/xaN"
        "IjkP9Hyr6nhSufqa9ZecyqEra/b7Y1so7tbrnFROy5cY1H4tV63V7vN8rWVH8QZE+UCeZPosGypkSjSPnVWkRVw9KPuLxX4MOmuu"
        "UOMX6LYSGPUdYSVOr72UjCbGxcHJScdWL1JoWt0bPmmnok05x5JGeHBgoz485H90myh/kxeFPOdj7YorclXE+GpAUXKc8T8Go8qv"
        "xRZGyu/r9vt6PEylhzVMNUlWs/lm1tO8clivkiSDb5rzn5U8v1LG2I69oI+KlrRLDyPdsUCu91+KMejGaVytjsoQIWTwBftFuprU"
        "VmLygV3TD7dfHvBolCUYQ10kDSUHzG5uXgCNVTiU"
    ),
    "sources": (
        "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"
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
        # ---- dominicana.py (archivo nuevo)
        mod_path = os.path.join(base, "dominicana.py")
        new_mod = _u("mod")
        old_mod = _read(base, "dominicana.py") if os.path.exists(mod_path) else None
        if old_mod is not None and old_mod.replace("\r\n", "\n") == new_mod:
            report.append("dominicana.py: ya aplicado")
        else:
            changed["dominicana.py"] = new_mod
        # ---- webtools.py
        w = _Doc(_read(base, "webtools.py"))
        if w.has("_tool_topo_rd"):
            report.append("webtools.py: ya aplicado")
        else:
            imp = re.search(r"^from \. import ([^\n]*)$", w.text, re.M)
            if not imp or "geodata" not in imp.group(1):
                raise LookupError("webtools.py / linea 'from . import ...'")
            if "dominicana" not in imp.group(1):
                w.text = w.text[: imp.start()] + "from . import " + imp.group(1) + ", dominicana" + w.text[imp.end():]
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
                anchor_name = next((n for n in ('"gem15"', '"ri_parcelario"', '"mineria_catastro"', '"portal_geoestadistico"', '"weather_data"') if n in mm.group(0)), None)
                if anchor_name is None:
                    raise LookupError(f"webtools.py / {name} (sin anclaje conocido)")
                w.text = w.text[: mm.start()] + mm.group(0).replace(anchor_name, anchor_name + ', "topo_rd", "sgn_geologia", "arcgis_hub", "iderd_geoservicios"', 1) + w.text[mm.end():]
            w.insert_before_any(['    {\n        "name": "gem15",', '    {\n        "name": "weather_models",', '    {\n        "name": "ewds_download",', '    {\n        "name": "capture_map",'], _u("schema"), "webtools.py / esquema")
            w.insert_before_any(["    # ================================================================ gem15\n", "    # ================================================================ weather_models\n", "    # ================================================================== ewds\n", "    # ======================================================= capture_map\n"], _u("handler"), "webtools.py / manejador")
            changed["webtools.py"] = w.out()
        # ---- agent.py (linea de prompt)
        a = _Doc(_read(base, "agent.py"))
        if a.has("topo_rd"):
            report.append("agent.py: ya aplicado")
        else:
            a.insert_before_any(["- Para elevacion de alta resolucion (15 m, sin clave) usa gem15", "- Para concesiones, solicitudes, denuncias y reservas mineras", "- Para estadisticas oficiales de la Republica Dominicana", "- Para comparar modelos meteorologicos", "- Para caudal/inundaciones (GloFAS", "- Para radar SAR", "- Para tiempo y clima"], _u("prompt"), "agent.py / lineas de datos")
            changed["agent.py"] = a.out()
        # ---- catalog.json (4 fuentes nuevas; se anaden solo las que falten)
        cat_text = _read(base, "catalog.json")
        cat = json.loads(cat_text)
        have = {e.get("id") for e in cat["sources"]}
        nuevas = [e for e in json.loads(_u("sources")) if e["id"] not in have]
        if not nuevas:
            report.append("catalog.json: ya aplicado")
        else:
            cat["sources"].extend(nuevas)
            changed["catalog.json"] = json.dumps(cat, ensure_ascii=False, indent=2) + ("\n" if cat_text.endswith("\n") else "")
        # ---- metadata.txt y README.md (solo si hubo cambios)
        if changed:
            mt = _Doc(meta_text)
            mt.replace_once(f"version={old_ver}", f"version={new_ver}", "metadata.txt / version")
            if "changelog=" in mt.text:
                mt.replace_once("changelog=", f"changelog={new_ver} - Republica Dominicana: topo_rd (hojas NGA 1:50.000), sgn_geologia (mapas geologicos SGN), arcgis_hub (SIUBEN) e iderd_geoservicios (WFS IDERD/SINI)\\n", "metadata.txt / changelog")
            changed["metadata.txt"] = mt.out()
            if os.path.exists(os.path.join(base, "README.md")):
                rd = _Doc(_read(base, "README.md"))
                mm = re.search(r"^> \*\*\d+\.\d+\.\d+\*\*", rd.text, re.M)
                if mm and "topo_rd" not in rd.text:
                    rd.text = rd.text[: mm.start()] + _u("readme").replace("> **@@VER@@**", f"> **{new_ver}**", 1) + rd.text[mm.start():]
                    changed["README.md"] = rd.out()
    except LookupError as exc:
        return "NO SE HA CAMBIADO NADA: " + str(exc) + ". Tu version difiere de lo esperado; avisame para adaptar el parche."
    if not changed:
        return "Nada que hacer: " + "; ".join(report)
    if not escribir:
        return "Simulacion correcta. Se modificarian: " + ", ".join(sorted(changed)) + f" (version {old_ver} -> {new_ver})."
    bk = os.path.join(base, f"_backup_v{old_ver}_pre_dominicana")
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
