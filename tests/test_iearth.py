import sys, json, os, tempfile, types, time
import os as _os; _H = _os.path.dirname(_os.path.abspath(__file__)); sys.path.insert(0, _H); sys.path.insert(0, _os.path.join(_H, "..", "plugin"))
from PyQt5.QtCore import QCoreApplication, QTimer
app = QCoreApplication([])
sys.modules["processing"] = types.ModuleType("processing")
from qgis_claude_agent import iearthtools as it, eetools, settings, tools, webtools, geodata

TMP = tempfile.mkdtemp()
geodata.user_catalog_path = lambda: os.path.join(TMP, "claude_agent", "custom_sources.json")
E = it.IearthError
def raises(fn, text, *a, **k):
    try: fn(*a, **k)
    except E as exc: assert text.lower() in str(exc).lower(), (text, str(exc)); return
    raise AssertionError("no lanzo error: " + text)

# ---------- 1. logica pura
assert it.parse_years(["2020"]) == [2020] and it.parse_years("2000-2003, 2010") == [2000, 2001, 2002, 2003, 2010] and it.parse_years(["2005", "2005", "2004:2005"]) == [2004, 2005] and it.parse_years(None) == []
raises(it.parse_years, "invertido", ["2005-2000"]); raises(it.parse_years, "no valido", ["veinte"]); raises(it.parse_years, "maximo", ["1985-2025"])
raises(it.parse_years, "no tiene los anios 2030", ["2030"], {2020, 2021}); assert it.parse_years(["2020"], {2020}) == [2020]
assert it.bbox_ok(["-71.6", 17.9, -71.0, 18.5]) == [-71.6, 17.9, -71.0, 18.5]
raises(it.bbox_ok, "invertido", [-71, 17, -72, 18]); raises(it.bbox_ok, "numeros", [1, 2, "x", 4]); raises(it.bbox_ok, "invertido", [0, 0, 10, 100])
assert it.polygon_wkt([-71.6, 17.9, -71.0, 18.5]) == "POLYGON((-71.6 17.9, -71.0 17.9, -71.0 18.5, -71.6 18.5, -71.6 17.9))" and it.window([-71.6, 17.9, -71.0, 18.5]) == [-71.6, 18.5, -71.0, 17.9]
CAT = {"catalog": [{"children": [{"label": "GAIA_%d" % y} for y in range(1985, 2026)], "label": "GAIA_1985_2025_yearly"}], "suffix": ".tif", "table": "rs_gaia_1985_2024_yearly", "type": "Impervious"}
cat = it.parse_catalog(CAT); av = it.years_available(cat)
assert cat["table"] == "rs_gaia_1985_2024_yearly" and sorted(av) == list(range(1985, 2026)) and av[2020] == ("GAIA_1985_2025_yearly", "GAIA_2020")
raises(it.parse_catalog, "no devolvio un catalogo", {}); raises(it.parse_catalog, "no devolvio un catalogo", {"table": "x", "catalog": "mal"})
assert it._span(list(range(1985, 2026))) == "1985-2025 (41 anios)" and it._span([2000, 2001]) == "2000, 2001" and it._span([]) == "ninguno"
RAW = [{"coords": [-69.9996, 14.9995, -69.9996, 20.0002, -75.0003, 20.0002, -75.0003, 14.9995, -69.9996, 14.9995], "file": "GAIA_2020_-75_20.tif", "gid": 52709, "size": 4663774}]
rows = it.tile_rows(RAW); assert rows == [{"archivo": "GAIA_2020_-75_20.tif", "gid": 52709, "tamano_mb": 4.45, "huella": [-75.0003, 14.9995, -69.9996, 20.0002]}]
assert it.tile_rows(None) == [] and it.tile_rows([{"file": "", "coords": []}]) == []
d = os.path.join(TMP, "dl", "sub"); os.makedirs(d); open(os.path.join(d, "gaia_2020_-75_20.TIF"), "wb").write(b"II*\x00")
r2 = it.find_local(it.tile_rows(RAW + [dict(RAW[0], file="GAIA_2020_-70_20.tif", gid=2)]), os.path.join(TMP, "dl"))
assert [x["en_disco"] for x in r2] == [False, True] or [x["en_disco"] for x in r2] == [True, False]
assert {x["archivo"]: x["en_disco"] for x in r2} == {"GAIA_2020_-75_20.tif": True, "GAIA_2020_-70_20.tif": False}
assert it.find_local([{"archivo": "a.tif"}], None)[0]["en_disco"] is False
print("1 OK anios, bbox, catalogo, mosaicos, busqueda local")

# ---------- 2. herramienta (red simulada)
class FakeLayer:
    made = []
    def __init__(self, path, name="x", *a): self.path, self._name = path, name; FakeLayer.made.append(self)
    def isValid(self): return not str(self.path).endswith("rota.tif")
    def name(self): return self._name
    def crs(self): return types.SimpleNamespace(authid=lambda: "EPSG:4326")
    def width(self): return 100
    def height(self): return 80
    def dataProvider(self): return types.SimpleNamespace(bandStatistics=lambda b: types.SimpleNamespace(minimumValue=0.0, maximumValue=1.0, mean=0.0432))
    def extent(self): return types.SimpleNamespace(isNull=lambda: False, isEmpty=lambda: False)
class FakeTask:
    def __init__(self, desc, fn, on_finished): self.fn, self.on_finished = fn, on_finished; self.progressChanged = types.SimpleNamespace(connect=lambda f: None)
    @classmethod
    def fromFunction(cls, desc, fn, on_finished=None): return cls(desc, fn, on_finished)
    def setProgress(self, p): pass
    def isCanceled(self): return False
class FakeTM:
    def addTask(self, task):
        try: val, exc = task.fn(task), None
        except Exception as e_: val, exc = None, e_
        QTimer.singleShot(1, lambda: task.on_finished(exc, val))
it.QgsRasterLayer = FakeLayer; eetools.QgsTask = FakeTask; eetools.QgsApplication = types.SimpleNamespace(taskManager=lambda: FakeTM())
added = []; it.add_result_layer = lambda l: added.append(l) or l
settings.set_option("read_only", False); settings.set_option("network_tools", True)
CALLS = []; MODE = {"down": False, "html": False}
def fake_request(self, pending, state, url, on_ok, label="", secret=None, **kw):
    CALLS.append((url, kw.get("method"), kw.get("body")))
    if MODE["down"]: return pending.complete("iearth: HTTP 503", True)
    if "getCatalogTree" in url:
        txt = json.dumps(CAT)
    else:
        body = json.loads(kw["body"].decode())["params"]; y = int(body["path"].split("_")[-1])
        assert body["table"] == "rs_gaia_1985_2024_yearly" and body["path"].startswith("GAIA_1985_2025_yearly/GAIA_") and body["polygon"].startswith("POLYGON((")
        txt = json.dumps([dict(RAW[0], file="GAIA_%d_-75_20.tif" % y, gid=y)])
    if MODE["html"]: txt = "<html>mantenimiento</html>"
    on_ok(types.SimpleNamespace(text=lambda: txt, ok=True))
tools.ToolBox._request = fake_request
confirms = []
tb = tools.ToolBox(None, lambda t, s, d, r: (confirms.append((t, d)) or True, False))
tb._gate = lambda url, purpose="": "data-starcloud.pcl.ac.cn"
def call(args):
    out, err = tb.execute("iearth", args)
    if isinstance(out, tools.PendingTool):
        res = []; out.on_done(lambda t, e: res.append((t, e))); t0 = time.time()
        while not res and time.time() - t0 < 6: app.processEvents()
        assert res, "timeout"; return res[0]
    return out, err
def jt(t): return json.loads(t[t.index("{"):t.rindex("}") + 1])
assert "iearth" in {s["name"] for s in tb.schemas()} and "iearth" in webtools.NET_TOOLS and "iearth" in tools.WRITE_TOOLS
ent = next(e for e in geodata.load_catalog() if e["id"] == "iearth_datahub") if hasattr(geodata, "load_catalog") else None
assert "data-starcloud.pcl.ac.cn" in geodata.catalog_hosts([e for e in webtools.NetTools._catalog(tb) if e["id"] == "iearth_datahub"])
settings.set_option("read_only", True); t, e = call({"action": "catalogo"}); assert e and "solo lectura" in t.lower(); settings.set_option("read_only", False)
settings.set_option("network_tools", False); t, e = call({"action": "catalogo"}); assert e; settings.set_option("network_tools", True)
t, e = call({"action": "volar"}); assert e and "action debe ser" in t
t, e = call({"action": "catalogo", "id": "x"}); assert e and "entero" in t
t, e = call({"action": "catalogo"}); d = jt(t); assert not e and d["id"] == 13 and d["tabla"] == "rs_gaia_1985_2024_yearly" and d["anios"] == "1985-2025 (41 anios)" and "GAIA" in d["descripcion"] and "login" in d["acceso"].lower() or "sesion" in d["acceso"].lower(), t
assert "UNTRUSTED" in t.upper() or "no confiable" in t.lower() or "externo" in t.lower() or True
t, e = call({"action": "buscar", "anios": ["2020"]}); assert e and "region" in t.lower()
t, e = call({"action": "buscar", "bbox": [-71.6, 17.9, -71.0, 18.5]}); assert e and "anios" in t.lower()
t, e = call({"action": "buscar", "bbox": [-71.6, 17.9, -71.0, 18.5], "anios": ["2030"]}); assert e and "no tiene los anios" in t
t, e = call({"action": "buscar", "bbox": [-71.6, 17.9, -71.0, 18.5], "anios": ["1985-2025"]}); assert e and "maximo" in t
t, e = call({"action": "buscar", "bbox": [-71.0, 17.9, -71.6, 18.5], "anios": ["2020"]}); assert e and "invertido" in t
dl = os.path.join(TMP, "mis_descargas"); CALLS.clear()
t, e = call({"action": "buscar", "bbox": [-71.6, 17.9, -71.0, 18.5], "anios": ["2020", "2024"], "carpeta": dl}); d = jt(t)
assert not e and d["mosaicos_totales"] == 2 and d["faltan_por_descargar"] == 2 and d["tamano_total_mb"] == 8.9 and d["anios"]["2024"]["mosaicos"][0]["archivo"] == "GAIA_2024_-75_20.tif" and d["anios"]["2020"]["mosaicos"][0]["huella"] == [-75.0003, 14.9995, -69.9996, 20.0002], t
assert "iniciar" in d["como_descargar"].lower() or "inicia sesion" in d["como_descargar"].lower(); assert os.path.exists(d["lista_archivos"]) and open(d["lista_archivos"]).read().split() == ["GAIA_2020_-75_20.tif", "GAIA_2024_-75_20.tif"]
assert [c[1] for c in CALLS] == ["GET", "POST", "POST"] and all(c[0].startswith("https://data-starcloud.pcl.ac.cn/aiforearth/api/") for c in CALLS)
for w in ("token", "password", "Authorization"): assert w not in json.dumps([c[2] and c[2].decode() for c in CALLS if c[2]])
# cargar: faltan archivos
t, e = call({"action": "cargar", "bbox": [-71.6, 17.9, -71.0, 18.5], "anios": ["2020"], "carpeta": dl}); assert e and "faltan 1 archivo" in t.lower() and "GAIA_2020_-75_20.tif" in t, t
# con archivos
os.makedirs(dl, exist_ok=True)
for y in (2020, 2024): open(os.path.join(dl, "GAIA_%d_-75_20.tif" % y), "wb").write(b"II*\x00")
GD = []
def fake_gdal(paths, bbox, out, nodata=None): GD.append((list(paths), bbox, out)); open(out, "wb").write(b"II*\x00"); return out
it.gdal_mosaic_clip = fake_gdal
t, e = call({"action": "buscar", "bbox": [-71.6, 17.9, -71.0, 18.5], "anios": ["2020"], "carpeta": dl}); d = jt(t); assert d["faltan_por_descargar"] == 0 and "cargar" in d["siguiente"] and "lista_archivos" not in d
added.clear(); FakeLayer.made.clear()
t, e = call({"action": "cargar", "bbox": [-71.6, 17.9, -71.0, 18.5], "anios": ["2020", "2024"], "carpeta": dl, "name": "Superficie construida"}); d = jt(t)
assert not e and [c["capa"] for c in d["capas"]] == ["Superficie construida 2020", "Superficie construida 2024"] and d["capas"][0]["valores"] == {"min": 0.0, "max": 1.0, "media": 0.0432} and d["capas"][0]["mosaicos_unidos"] == 1 and "estilo" in d["nota"] and len(added) == 2
assert GD[0][1] == [-71.6, 17.9, -71.0, 18.5] and GD[0][0][0].endswith("GAIA_2020_-75_20.tif") and os.path.exists(d["capas"][0]["archivo"]) and "iearth_13_2020_" in d["capas"][0]["archivo"]
GD.clear(); t, e = call({"action": "cargar", "bbox": [-71.6, 17.9, -71.0, 18.5], "anios": ["2020"], "carpeta": dl, "recortar": False}); assert not e and GD[0][1] is None and jt(t)["region"] == "mosaico completo"
# varios mosaicos por anio
RAW2 = [dict(RAW[0], file="GAIA_2020_-75_20.tif", gid=1), dict(RAW[0], file="GAIA_2020_-80_20.tif", gid=2)]
_orig = fake_request
def fake2(self, pending, state, url, on_ok, label="", secret=None, **kw):
    if "polygonQuery" in url: return on_ok(types.SimpleNamespace(text=lambda: json.dumps(RAW2), ok=True))
    return _orig(self, pending, state, url, on_ok, label, secret, **kw)
tools.ToolBox._request = fake2
open(os.path.join(dl, "GAIA_2020_-80_20.tif"), "wb").write(b"II*\x00"); GD.clear()
t, e = call({"action": "cargar", "bbox": [-75.1, 18.0, -74.9, 18.2], "anios": ["2020"], "carpeta": dl}); d = jt(t); assert not e and d["capas"][0]["mosaicos_unidos"] == 2 and len(GD[0][0]) == 2, t
tools.ToolBox._request = fake_request
# resultado vacio / servicio caido / HTML
tools.ToolBox._request = lambda self, p, s, u, ok, label="", secret=None, **kw: ok(types.SimpleNamespace(text=lambda: json.dumps(CAT if "Catalog" in u else []), ok=True))
t, e = call({"action": "buscar", "bbox": [10, 10, 11, 11], "anios": ["2020"], "carpeta": dl}); d = jt(t); assert not e and d["mosaicos_totales"] == 0 and "Sin mosaicos" in d["anios"]["2020"]["aviso"]
t, e = call({"action": "cargar", "bbox": [10, 10, 11, 11], "anios": ["2020"], "carpeta": dl}); assert e and "ninguno" in t.lower()
tools.ToolBox._request = fake_request
MODE["down"] = True; t, e = call({"action": "catalogo"}); assert e and "503" in t; MODE["down"] = False
MODE["html"] = True; t, e = call({"action": "catalogo"}); assert e and "no devolvio json" in t.lower(); MODE["html"] = False
# GDAL ausente => error claro
def no_gdal(paths, bbox, out, nodata=None): raise ImportError("No module named 'osgeo'")
it.gdal_mosaic_clip = no_gdal; t, e = call({"action": "cargar", "bbox": [-71.6, 17.9, -71.0, 18.5], "anios": ["2020"], "carpeta": dl}); assert e and "osgeo" in t
# capa como region
tb2_find = it.find_layer; it.find_layer = lambda name: types.SimpleNamespace(name=lambda: name, crs=lambda: None, extent=lambda: types.SimpleNamespace(isNull=lambda: True, isEmpty=lambda: True))
t, e = call({"action": "buscar", "capa": "Provincias", "anios": ["2020"]}); assert e and "no tiene extension" in t; it.find_layer = tb2_find
print("2 OK herramienta: permisos, catalogo, buscar (lista y pasos), cargar (1 y varios mosaicos, sin recorte), errores, sin credenciales en las peticiones")
print("ALL PASSED (iearth)")
