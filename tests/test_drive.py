"""Carpeta de Google Drive: logica pura y herramienta del complemento con QGIS y Drive simulados.

La pagina simulada usa el mismo formato de embeddedfolderview que devuelve Drive (flip-entry). No toca la red.
"""
import io, json, os, sys, tempfile, time, types, zipfile
_H = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, _H); sys.path.insert(0, os.path.join(_H, "..", "plugin"))
from PyQt5.QtCore import QCoreApplication
app = QCoreApplication([])
sys.modules["processing"] = types.ModuleType("processing")
from qgis_claude_agent import drive, drive_core as dc, settings, tools, webtools, geodata

TMP = tempfile.mkdtemp()
geodata.user_catalog_path = lambda: os.path.join(TMP, "claude_agent", "custom_sources.json")


def raises(fn, text, *a):
    try:
        fn(*a)
    except dc.DriveError as exc:
        assert text.lower() in str(exc).lower(), (text, str(exc))
        return
    raise AssertionError("no lanzo error: " + text)


ROOT, HIDRO, USOS = "R" * 33, "H" * 33, "U" * 33


def entrada(ident, nombre, carpeta=False, nativo=False, fecha="23 nov"):
    enlace = ("https://drive.google.com/drive/folders/%s" if carpeta else "https://docs.google.com/document/d/%s/edit" if nativo
              else "https://drive.google.com/file/d/%s/view?usp=drive_web") % ident
    return ('<div class="flip-entry" id="entry-%s" tabindex="0" role="link"><div class="flip-entry-info"><a href="%s" target="_blank">'
            '<div class="flip-entry-visual"></div><div class="flip-entry-title">%s</div></a></div>'
            '<div class="flip-entry-last-modified"><div>%s</div></div></div>') % (ident, enlace, nombre, fecha)


def pagina(titulo, *filas):
    return "<!DOCTYPE html><html><head><title>%s</title></head><body><div class=\"flip-entries\">%s</div></body></html>" % (titulo, "".join(filas))


# ---------- 1. funciones puras
assert dc.id_carpeta("https://drive.google.com/drive/u/0/folders/%s" % ROOT) == ROOT
assert dc.id_carpeta("https://drive.google.com/drive/folders/%s?usp=sharing" % ROOT) == ROOT
assert dc.id_carpeta("https://drive.google.com/embeddedfolderview?id=%s" % ROOT) == ROOT and dc.id_carpeta("  %s  " % ROOT) == ROOT
for malo, texto in (("", "falta"), ("https://evil.com/drive/folders/" + ROOT, "drive.google.com"), ("http://drive.google.com/drive/folders/" + ROOT, "drive.google.com"),
                    ("https://drive.google.com.evil.com/drive/folders/" + ROOT, "drive.google.com"), ("https://drive.google.com/drive/my-drive", "no reconozco"), ("abc", "no reconozco")):
    raises(dc.id_carpeta, texto, malo)

titulo, ent = dc.leer_carpeta(pagina("Capas ", entrada(HIDRO, "09 Hidrograf&iacute;a", carpeta=True), entrada("F" * 33, "R&#39;os &amp; v&iacute;as.gpkg"), entrada("D" * 33, "notas", nativo=True)))
assert titulo == "Capas" and [e["nombre"] for e in ent] == ["09 Hidrografía", "R'os & vías.gpkg", "notas"], ent
assert [e["carpeta"] for e in ent] == [True, False, False] and [e["nativo"] for e in ent] == [False, False, True] and ent[1]["modificado"] == "23 nov"
raises(dc.leer_carpeta, "compartida", "<html><title>Inicia sesion</title></html>")


def f(nombre, i=None):
    return {"id": i or nombre, "nombre": nombre, "carpeta": False, "nativo": False, "modificado": ""}


datos, otros = dc.agrupar([f("geoside norte 12.shp"), f("geoside norte 12.shx"), f("geoside norte 12.dbf"), f("geoside norte 12.prj"), f("geoside norte 12.shp.xml"),
                           f("geoside norte 12.shp.SUAREZ.10352.8804.sr.lock"), f("geoside norte 12.zip"), f("dem.jpg"), f("dem.jgw"), f("dem.jpg.aux.xml"),
                           f("leeme.docx"), f("suelto.dbf"), f("capacidad productiva.gpkg")], "Capas")
por = {d["nombre"]: d for d in datos}
assert sorted(por) == ["capacidad productiva.gpkg", "dem.jpg", "geoside norte 12.shp", "geoside norte 12.zip"], sorted(por)
assert sorted(a["nombre"] for a in por["geoside norte 12.shp"]["archivos"]) == ["geoside norte 12.dbf", "geoside norte 12.prj", "geoside norte 12.shp", "geoside norte 12.shp.xml", "geoside norte 12.shx"]
assert sorted(a["nombre"] for a in por["dem.jpg"]["archivos"]) == ["dem.jgw", "dem.jpg", "dem.jpg.aux.xml"] and otros == ["leeme.docx", "suelto.dbf"], otros
rej, sobran = dc.agrupar([f("hdr.adf"), f("w001001.adf"), f("w001001x.adf"), f("prj.adf"), f("metadata.xml")], "usos")
assert len(rej) == 1 and rej[0]["tipo"] == "rejilla_esri" and rej[0]["nombre"] == "usos" and len(rej[0]["archivos"]) == 5 and not sobran
for d in datos:
    d["ruta"] = ""
assert [d["nombre"] for d in dc.buscar(datos, "Capacidad_Productiva")] == ["capacidad productiva.gpkg"]
assert [d["nombre"] for d in dc.buscar(datos, "geoside norte 12.zip")] == ["geoside norte 12.zip"]
assert len(dc.buscar(datos, "geoside")) == 2 and dc.buscar(datos, "nada") == [] and dc.buscar(datos, " ") == []
assert dc.nombre_seguro("ríos sur 14.shp") == "ríos sur 14.shp" and dc.nombre_seguro("..\\..\\x.gpkg") == "_.._x.gpkg" and dc.nombre_seguro("CON.shp") == "_CON.shp"
assert "/" not in dc.nombre_seguro("../../etc/passwd") and not dc.nombre_seguro("../../etc/passwd").startswith(".")
raises(dc.nombre_seguro, "no valido", "..")
assert dc.tamano_de("bytes 0-0/139264") == 139264 and dc.tamano_de("") is None and dc.es_pagina_html(b"  <!DOCTYPE html><p>") and not dc.es_pagina_html(b"SQLite format 3\x00")
v = dc.version([{"id": "a", "bytes": 1, "fecha": "x"}])
assert v != dc.version([{"id": "a", "bytes": 2, "fecha": "x"}]) and v != dc.version([{"id": "a", "bytes": 1, "fecha": "y"}])


def zipb(*miembros):
    b = io.BytesIO()
    with zipfile.ZipFile(b, "w") as z:
        for n, data in miembros:
            z.writestr(n, data)
    return b.getvalue()


zp = os.path.join(TMP, "a.zip")
open(zp, "wb").write(zipb(("rios/r.shp", "1"), ("rios/r.shx", "2"), ("malo.py", "x"), ("proyecto.qgz", "y")))
ex, om = dc.extraer_zip(zp, os.path.join(TMP, "z1"))
assert sorted(os.path.basename(p) for p in ex) == ["r.shp", "r.shx"] and om == ["malo.py", "proyecto.qgz"] and not os.path.exists(os.path.join(TMP, "z1", "malo.py"))
open(zp, "wb").write(zipb(("../fuera.gpkg", "x")))
raises(dc.extraer_zip, "peligrosa", zp, os.path.join(TMP, "z2"))
assert not os.path.exists(os.path.join(TMP, "fuera.gpkg"))
open(zp, "wb").write(b"no es un zip")
raises(dc.extraer_zip, "zip", zp, os.path.join(TMP, "z3"))
print("1 OK enlaces, lectura de carpeta, agrupado, busqueda, nombres, ZIP")

# ---------- 2. herramienta con QGIS y Drive simulados
FILES = {}


def archivo(i, data, fecha="Tue, 08 Dec 2026 18:02:39 GMT"):
    ident = i.ljust(33, "_")
    FILES[ident] = [data, fecha]
    return ident


JUMA = archivo("juma", b"SQLite format 3\x00" + b"j" * 2000)
CAP = archivo("cap", b"SQLite format 3\x00" + b"c" * 5000)
ZIPF = archivo("zip", zipb(("sur/cauces.shp", "shp"), ("sur/cauces.shx", "shx"), ("sur/cauces.dbf", "dbf"), ("virus.exe", "MZ")))
GRID = [(n, archivo(n.replace(".", ""), b"adf" * 10)) for n in ("hdr.adf", "w001001.adf", "w001001x.adf")]
SHP = [(n, archivo(n.replace(".", ""), b"s" * 100)) for n in ("cuencas.shp", "cuencas.shx", "cuencas.dbf")]
FOLDERS = {
    ROOT: pagina("Capas ", entrada(HIDRO, "09 Hidrografía", carpeta=True), entrada(USOS, "usos", carpeta=True), entrada(JUMA, "Juma.gpkg"),
                 entrada(CAP, "capacidad productiva.gpkg"), entrada(ZIPF, "cauces_sur.zip"), entrada("D" * 33, "notas", nativo=True)),
    HIDRO: pagina("09 Hidrografía", *[entrada(i, n) for n, i in SHP]),
    USOS: pagina("usos", *[entrada(i, n) for n, i in GRID]),
}
CALLS = []


def fake_request(self, pending, state, url, on_ok, label="", secret=None, **kw):
    CALLS.append(url)
    ident = url.split("id=")[1].split("&")[0]
    if "embeddedfolderview" in url:
        if ident not in FOLDERS:
            pending.complete(label + ": HTTP 404", True)
            return
        res = types.SimpleNamespace(ok=True, status=200, headers={}, text=lambda: FOLDERS[ident])
    else:
        data, fecha = FILES[ident]
        if (kw.get("headers") or {}).get("Range"):
            res = types.SimpleNamespace(ok=True, status=206, headers={"content-range": "bytes 0-0/%d" % len(data), "last-modified": fecha}, body=data[:1])
        else:
            data = BAJADA.get(ident, data)
            assert kw["max_bytes"] > 0
            os.makedirs(os.path.dirname(kw["to_file"]), exist_ok=True)
            open(kw["to_file"], "wb").write(data)
            res = types.SimpleNamespace(ok=True, status=200, headers={}, path=kw["to_file"])
    self._guard(pending, lambda: on_ok(res))


BAJADA = {}
tools.ToolBox._request = fake_request


class FakeLayer:
    creadas = []

    def __init__(self, uri, name, provider, options=None):
        self.uri, self._name, self.provider, self.options = uri, name, provider, options
        FakeLayer.creadas.append(self)

    def isValid(self): return True
    def name(self): return self._name
    def fields(self): return [types.SimpleNamespace(name=lambda: "CLAVE")]
    def crs(self): return types.SimpleNamespace(isValid=lambda: True)


class FakeVector(FakeLayer):
    class LayerOptions:
        loadDefaultStyle = True


class Sub:
    def __init__(self, uri, name): self._u, self._n = uri, name
    def uri(self): return self._u
    def name(self): return self._n
    def providerKey(self): return "ogr"


SUBS = {}
drive.QgsVectorLayer = FakeVector
drive.QgsRasterLayer = FakeLayer
drive.QgsProviderRegistry = types.SimpleNamespace(instance=lambda: types.SimpleNamespace(
    querySublayers=lambda p: [Sub("%s|layername=%s" % (p, n), n) for n in SUBS.get(os.path.basename(p), [os.path.splitext(os.path.basename(p))[0]])]))
added = []
drive.add_result_layer = lambda l: added.append(l) or l
drive._layer_summary = lambda l: {"name": l.name(), "geometry": "Polygon"}

confirms, respuesta = [], [True]
tb = tools.ToolBox(None, lambda t, s, d, r: (confirms.append((t, s, d)) or respuesta[0], False))


def call(args):
    out, err = tb.execute("drive", args)
    if isinstance(out, tools.PendingTool):
        res = []
        out.on_done(lambda t, e: res.append((t, e)))
        t0 = time.time()
        while not res and time.time() - t0 < 6:
            app.processEvents()
        assert res, "timeout"
        return res[0]
    return out, err


def jt(t):
    return json.loads(t[t.index("{"):t.rindex("}") + 1])


assert "drive" in {s["name"] for s in tb.schemas()} and "drive" in webtools.NET_TOOLS and "drive" in tools.WRITE_TOOLS
settings.set_option("read_only", True); t, e = call({"action": "listar"}); assert e and "solo lectura" in t.lower(); settings.set_option("read_only", False)
settings.set_option("network_tools", False); t, e = call({"action": "listar"}); assert e; settings.set_option("network_tools", True)
t, e = call({"action": "borrar"}); assert e and "action debe ser" in t
assert settings.drive_folder() == ""
t, e = call({"action": "estado"}); assert not e and jt(t)["carpeta_fijada"] is False
t, e = call({"action": "listar"}); assert e and "fijar" in t and not CALLS
# fijar: enlace malo, carpeta que no abre, rechazo y aceptacion
t, e = call({"action": "fijar", "carpeta": "https://evil.com/folders/x"}); assert e and "drive.google.com" in t and not CALLS
t, e = call({"action": "fijar", "carpeta": "Z" * 33}); assert e and "404" in t and not settings.drive_folder()
respuesta[0] = False; t, e = call({"action": "fijar", "carpeta": "https://drive.google.com/drive/u/0/folders/" + ROOT}); assert e and not settings.drive_folder()
respuesta[0] = True; t, e = call({"action": "fijar", "carpeta": "https://drive.google.com/drive/u/0/folders/" + ROOT})
assert not e and jt(t) == {"fijada": True, "carpeta": "Capas", "elementos": 6} and settings.drive_folder() == ROOT, t
t, e = call({"action": "estado"}); assert not e and ROOT not in t and jt(t)["carpeta_fijada"] is True

# listar: raiz, subcarpeta, texto; sin confirmar ni descargar
confirms.clear(); CALLS.clear()
t, e = call({"action": "listar"}); d = jt(t)
assert not e and d["carpeta"] == "Capas" and [x["nombre"] for x in d["datos"]] == ["capacidad productiva.gpkg", "cauces_sur.zip", "Juma.gpkg"], d
assert [(s["subcarpeta"], s["datos"]) for s in d["subcarpetas"]] == [("09 Hidrografía", 1), ("usos", 1)] and len(CALLS) == 3 and not confirms
assert t.startswith("[Datos externos de drive.google.com")
t, e = call({"action": "listar", "subcarpeta": "hidrografia"}); d = jt(t); assert [x["nombre"] for x in d["datos"]] == ["cuencas.shp"] and d["datos"][0]["archivos"] == 3
t, e = call({"action": "listar", "texto": "usos"}); d = jt(t); assert [(x["nombre"], x["tipo"]) for x in d["datos"]] == [("usos", "rejilla_esri")]

# cargar: rechazo (no baja nada), aceptacion, copia local, cambio remoto y 'actualizar'
t, e = call({"action": "cargar"}); assert e and "archivo" in t
t, e = call({"action": "cargar", "archivo": ["no existe"]}); assert e and "Juma.gpkg" in t
respuesta[0] = False; CALLS.clear(); t, e = call({"action": "cargar", "archivo": "juma"})
assert e and "rechazo" in t and len(confirms) == 1 and "Juma.gpkg" in confirms[0][2] and "2.0 KB" in confirms[0][2] and not added
assert len([u for u in CALLS if "download" in u]) == 1, "solo la consulta de tamano"
respuesta[0] = True; t, e = call({"action": "cargar", "archivo": "juma"}); d = jt(t)
assert not e and d["datos"][0]["origen"] == "descargado ahora" and d["capas"] == [{"name": "Juma", "geometry": "Polygon", "campos": ["CLAVE"]}], t
primera = d["datos"][0]["carpeta_local"]
assert open(os.path.join(primera, "Juma.gpkg"), "rb").read() == FILES[JUMA][0] and os.path.isfile(os.path.join(primera, ".completo"))
assert added[-1].options.loadDefaultStyle is False and added[-1].uri.endswith("Juma.gpkg|layername=Juma")
n = len(confirms); CALLS.clear(); t, e = call({"action": "cargar", "archivo": ["Juma.gpkg"], "con_estilo": True}); d = jt(t)
assert not e and len(confirms) == n and d["datos"][0]["origen"].startswith("copia local") and added[-1].options.loadDefaultStyle is True
assert not [u for u in CALLS if "download" in u and "Range" not in u] or len([u for u in CALLS if "download" in u]) == 1
open(os.path.join(primera, "Juma.gpkg"), "ab").write(b"editado por el usuario")        # una edicion local no se pisa
t, e = call({"action": "cargar", "archivo": "juma"}); assert not e and len(confirms) == n and jt(t)["datos"][0]["carpeta_local"] == primera
t, e = call({"action": "cargar", "archivo": "juma", "actualizar": True}); d = jt(t)
assert not e and len(confirms) == n + 1 and d["datos"][0]["carpeta_local"] == primera + "_2" and open(os.path.join(primera, "Juma.gpkg"), "rb").read().endswith(b"editado por el usuario")
t, e = call({"action": "cargar", "archivo": "juma"}); assert jt(t)["datos"][0]["carpeta_local"] == primera + "_2", "usa la copia mas reciente"
FILES[JUMA][1] = "Wed, 30 Dec 2026 10:00:00 GMT"                                        # cambia en Drive
t, e = call({"action": "cargar", "archivo": "juma"}); d = jt(t)
assert not e and d["datos"][0]["origen"] == "descargado ahora" and not d["datos"][0]["carpeta_local"].startswith(primera)
print("2 OK fijar, listar, confirmacion, copia local sin pisar ediciones, version nueva")

# varias cosas a la vez: shapefile de subcarpeta, rejilla y ZIP
added.clear(); confirms.clear()
t, e = call({"action": "cargar", "archivo": ["cuencas", "usos", "cauces_sur.zip"]}); d = jt(t)
assert not e and len(confirms) == 1 and "09 Hidrografía/cuencas.shp" in confirms[0][2] and "3 archivos" in confirms[0][2], t
assert [c["name"] for c in d["capas"]] == ["cuencas", "usos", "cauces"], d
assert added[0].provider == "ogr" and added[0].uri.endswith("cuencas.shp") and added[1].provider == "gdal" and added[1].uri.endswith("hdr.adf")
assert "virus.exe" in d["avisos"][0] and not any("virus.exe" in n for _, _, ns in os.walk(TMP) for n in ns)
# GeoPackage con varias capas y filtro 'capa'
SUBS["capacidad productiva.gpkg"] = ["clases", "rios"]
added.clear(); t, e = call({"action": "cargar", "archivo": "capacidad", "capa": "clas"}); d = jt(t)
assert not e and [c["name"] for c in d["capas"]] == ["capacidad productiva - clases"], t
t, e = call({"action": "cargar", "archivo": "capacidad", "capa": "zzz"}); assert not e and "clases" in jt(t)["avisos"][0] and jt(t)["capas"] == []
# ambiguo, limite de tamano y pagina de error en lugar del archivo
t, e = call({"action": "cargar", "archivo": "gpkg"}); assert e and "coincide con varios" in t
FILES[CAP][1] = "Thu, 31 Dec 2026 10:00:00 GMT"
settings.set_option("max_download_mb", 0); n = len(confirms); t, e = call({"action": "cargar", "archivo": "capacidad"}); assert e and "limite" in t and len(confirms) == n
settings.set_option("max_download_mb", 300)
BAJADA[CAP] = b"<!DOCTYPE html><html>Quota exceeded</html>"
added.clear(); t, e = call({"action": "cargar", "archivo": "capacidad"}); assert e and "no coincide" in t and not added, t
malos = [r for r, _, ns in os.walk(os.path.join(TMP, "claude_agent", "data", "drive")) for n in ns if n.endswith(".part")]
assert not malos, malos
BAJADA.clear(); t, e = call({"action": "cargar", "archivo": "capacidad"}); assert not e and jt(t)["datos"][0]["origen"] == "descargado ahora", t
# el enlace no aparece en lo que se devuelve al modelo
t, e = call({"action": "listar"}); assert ROOT not in t
print("3 OK shapefile, rejilla, ZIP filtrado, varias capas, limite y descarga fallida")
print("ALL PASSED")
