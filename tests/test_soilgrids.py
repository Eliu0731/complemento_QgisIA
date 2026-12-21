import sys, json, os, tempfile, types, time
import os as _os; _H = _os.path.dirname(_os.path.abspath(__file__)); sys.path.insert(0, _H); sys.path.insert(0, _os.path.join(_H, "..", "plugin"))
from urllib.parse import urlparse, parse_qs
from PyQt5.QtCore import QCoreApplication, QTimer
app = QCoreApplication([])
sys.modules["processing"] = types.ModuleType("processing")
from qgis_claude_agent import soilgrids as sgd, soilgrids_core as sc, settings, tools, webtools, geodata, eetools

TMP = tempfile.mkdtemp()
geodata.user_catalog_path = lambda: os.path.join(TMP, "claude_agent", "custom_sources.json")
geodata.data_dir = lambda sub="": (lambda p: (os.makedirs(p, exist_ok=True), p)[1])(os.path.join(TMP, "data", sub))

class FakeLayer:
    made = []
    def __init__(self, path, name="x", *a): self.path, self._name = path, name; FakeLayer.made.append(self)
    def isValid(self): return os.path.exists(self.path)
    def name(self): return self._name
    def crs(self): return types.SimpleNamespace(authid=lambda: "EPSG:4326")
    def width(self): return 354
    def height(self): return 293
    def dataProvider(self): return types.SimpleNamespace(bandStatistics=lambda b: types.SimpleNamespace(minimumValue=1.0, maximumValue=70.0, mean=30.0))
    def extent(self): return types.SimpleNamespace(isNull=lambda: False, isEmpty=lambda: False)
    def setRenderer(self, r): pass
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
sgd.QgsRasterLayer = FakeLayer; sgd.SoilgridsTools._sg2_ramp = staticmethod(lambda l: None)
eetools.QgsTask = FakeTask; eetools.QgsApplication = types.SimpleNamespace(taskManager=lambda: FakeTM())
added = []; sgd.add_result_layer = lambda l: added.append(l) or l
# GDAL no esta en este entorno: se simulan los pasos de raster (se prueban de verdad dentro de QGIS)
RASTER = {"pct": [], "tex": [], "k": []}
def fake_pct(raws, dest_for):
    RASTER["pct"].append(dict(raws)); out = {}
    for v in raws: out[v] = dest_for(v); open(out[v], "wb").write(b"II*\x00pct")
    return out
def fake_tex(raws, dest):
    RASTER["tex"].append(dict(raws)); open(dest, "wb").write(b"II*\x00tex")
    return "CLS", {"Arena": 0, "Franco": 10, "Arcilla": 5}, ("GT", "PROJ")
def fake_k(cls, kmap, ranges, gt, proj, dk, dc):
    RASTER["k"].append((cls, dict(kmap), list(ranges), dk, dc)); open(dk, "wb").write(b"II*\x00k")
    if not ranges: return None
    open(dc, "wb").write(b"II*\x00kc"); return {lab: 1 for _, lab in ranges}
sgd.make_pct, sgd.make_texture, sgd.make_k = fake_pct, fake_tex, fake_k
settings.set_option("read_only", False); settings.set_option("network_tools", True)

CALLS = []; MODE = {"down": False, "xml": False, "short": False}
def fake_request(self, pending, state, url, on_ok, label="", secret=None, **kw):
    CALLS.append((url, kw.get("to_file")))
    if MODE["down"]: return pending.complete("soilgrids: HTTP 503", True)
    q = parse_qs(urlparse(url).query); dest = kw["to_file"]
    assert urlparse(url).netloc == "maps.isric.org" and q["SERVICE"] == ["WCS"] and q["VERSION"] == ["2.0.1"] and q["REQUEST"] == ["GetCoverage"] and q["FORMAT"] == ["image/tiff"]
    assert q["map"][0].endswith(q["COVERAGEID"][0].split("_")[0] + ".map")
    open(dest, "wb").write(b"<ServiceExceptionReport>boom</ServiceExceptionReport>" if MODE["xml"] else b"II*\x00" + b"\x00" * 60)
    on_ok(types.SimpleNamespace(ok=True, path=dest, size=64))
tools.ToolBox._request = fake_request
confirms = []
tb = tools.ToolBox(None, lambda t, s, d, r: (confirms.append((t, s, d)) or True, False))
def call(args):
    out, err = tb.execute("soilgrids", args)
    if isinstance(out, tools.PendingTool):
        res = []; out.on_done(lambda t, e: res.append((t, e))); t0 = time.time()
        while not res and time.time() - t0 < 6: app.processEvents()
        assert res, "timeout"; return res[0]
    return out, err
def jt(t): return json.loads(t[t.index("{"):t.rindex("}") + 1])
B = [-71.7, 17.7, -70.9, 18.4]

assert "soilgrids" in {s["name"] for s in tb.schemas()} and "soilgrids" in webtools.NET_TOOLS and "soilgrids" in tools.WRITE_TOOLS
ent = [e for e in webtools.NetTools._catalog(tb) if e["id"] == "soilgrids"]; assert len(ent) == 1 and "maps.isric.org" in geodata.catalog_hosts(ent)
# permisos y validaciones: ninguna llega a la red
settings.set_option("read_only", True); t, e = call({"action": "descargar", "bbox": B}); assert e and "solo lectura" in t.lower(); settings.set_option("read_only", False)
settings.set_option("network_tools", False); t, e = call({"action": "descargar", "bbox": B}); assert e; settings.set_option("network_tools", True)
for args, text in (({"action": "volar"}, "action debe ser"), ({"action": "descargar"}, "region"), ({"action": "descargar", "bbox": [-80, 10, -70, 20]}, "demasiado grande"),
                   ({"action": "descargar", "bbox": B, "variables": ["roca"]}, "no valida"), ({"action": "descargar", "bbox": B, "profundidades": ["0-10cm"]}, "no valida"),
                   ({"action": "descargar", "bbox": B, "estadistico": "media"}, "no valido"), ({"action": "textura", "bbox": B, "estadistico": "uncertainty"}, "uncertainty"),
                   ({"action": "textura", "bbox": B, "rangos_k": [{"max": 1, "etiqueta": "a"}]}, "k_por_textura"), ({"action": "textura", "bbox": B, "k_por_textura": {"roca": 1}}, "desconocida"),
                   ({"action": "textura", "bbox": B, "profundidades": ["0-5cm", "5-15cm", "15-30cm", "30-60cm"]}, "demasiadas")):
    t, e = call(args); assert e and text in t.lower(), (args, t)
assert not CALLS
# info (sin red)
t, e = call({"action": "info"}); d = json.loads(t); assert not e and d["licencia"] == "CC BY 4.0" and len(d["profundidades"]) == 6 and "Poggio" in d["cita"] and not CALLS
print("1 OK permisos, validaciones y info sin red")

# descargar: 3 variables x 2 profundidades
t, e = call({"action": "descargar", "bbox": B, "profundidades": ["0-5cm", "5-15cm"]}); d = jt(t)
assert not e, t
assert [parse_qs(urlparse(u).query)["COVERAGEID"][0] for u, _ in CALLS] == ["clay_0-5cm_mean", "sand_0-5cm_mean", "silt_0-5cm_mean", "clay_5-15cm_mean", "sand_5-15cm_mean", "silt_5-15cm_mean"]
q0 = parse_qs(urlparse(CALLS[0][0]).query); assert q0["SUBSET"] == ["Lat(17.7,18.4)", "Long(-71.7,-70.9)"]
assert len(RASTER["pct"]) == 2 and set(RASTER["pct"][0]) == {"clay", "sand", "silt"} and len(d["capas"]) == 6 and len(added) == 6
assert d["capas"][0]["capa"] == "SoilGrids arcilla 0-5cm (%) mean" and "crudo_g_kg" in d["capas"][0] and d["estadistico"] == "mean" and "CC BY 4.0" in d["cita"] and "Datos externos" in t
assert all(os.path.exists(f["crudo_g_kg"]) for f in d["capas"]) and not confirms
print("2 OK descargar: URLs WCS, orden, rasters %, capas y cita")

# una variable, cuantil, nombre propio
CALLS.clear(); added.clear(); RASTER["pct"].clear()
t, e = call({"action": "descargar", "bbox": B, "variables": ["arcilla"], "estadistico": "Q0.05", "profundidades": ["30-60cm"], "name": "Test"}); d = jt(t)
assert not e and len(CALLS) == 1 and "clay_30-60cm_Q0.05" in CALLS[0][0] and d["capas"][0]["capa"] == "Test arcilla 30-60cm (%) Q0.05" and list(RASTER["pct"][0]) == ["clay"]
print("3 OK una variable, cuantil y nombre")

# textura sin K
CALLS.clear(); added.clear(); RASTER["tex"].clear()
t, e = call({"action": "textura", "bbox": B, "variables": ["clay"]}); d = jt(t)
assert not e and len(CALLS) == 3 and set(RASTER["tex"][0]) == {"clay", "sand", "silt"} and not RASTER["k"]
assert d["capas"][0]["capa"] == "SoilGrids textura USDA 0-5cm" and d["capas"][0]["pixeles_por_clase"]["Franco"] == 10 and "Sin k_por_textura no se calcula K" in d["k"]
# textura con K y rangos
CALLS.clear(); added.clear()
KT = {"sand": 21, "Arcilla": 0.06}; RK = [{"max": 1, "etiqueta": "Lenta"}, {"max": None, "etiqueta": "Rapida"}]
t, e = call({"action": "textura", "bbox": B, "k_por_textura": KT, "rangos_k": RK}); d = jt(t)
assert not e and RASTER["k"][-1][1] == {1: 21.0, 12: 0.06} and RASTER["k"][-1][2] == [(1.0, "Lenta"), (None, "Rapida")]
assert [c["capa"] for c in d["capas"]] == ["SoilGrids textura USDA 0-5cm", "SoilGrids K (cm/h) 0-5cm", "SoilGrids K clases 0-5cm"] and "cita su fuente" in d["k"]
print("4 OK textura, K por tabla del usuario y rangos")

# errores de red / respuesta
CALLS.clear(); MODE["xml"] = True; t, e = call({"action": "descargar", "bbox": B}); assert e and "no devolvio un GeoTIFF" in t and "boom" in t and len(CALLS) == 1; MODE["xml"] = False
MODE["down"] = True; t, e = call({"action": "descargar", "bbox": B}); assert e and "503" in t; MODE["down"] = False
assert not confirms
print("5 OK errores: respuesta no TIFF y servicio caido")
print("ALL PASSED (soilgrids)")
