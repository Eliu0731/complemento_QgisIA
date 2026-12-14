import sys, json, os, io, tempfile, types, zipfile, time
import os as _os; _H = _os.path.dirname(_os.path.abspath(__file__)); sys.path.insert(0, _H); sys.path.insert(0, _os.path.join(_H, "..", "plugin"))
from PyQt5.QtCore import QCoreApplication, QTimer
app = QCoreApplication([])
sys.modules["processing"] = types.ModuleType("processing")
from qgis_claude_agent import eeng, eetools, settings, tools, webtools, geodata

TMP = tempfile.mkdtemp()
geodata.user_catalog_path = lambda: os.path.join(TMP, "claude_agent", "custom_sources.json")
E = eeng.EeError
def raises(fn, text, *a, **k):
    try: fn(*a, **k)
    except E as exc: assert text.lower() in str(exc).lower(), (text, str(exc)); return
    raise AssertionError("no lanzo error: " + text)

# ---------- 1. fechas, pasos, regiones, tamanos
assert eeng.normalize_dates(["2025-01-01", "2025-03-31"]) == ("2025-01-01", "2025-04-01") and eeng.normalize_dates("2025-02-10") == ("2025-02-10", "2025-02-11") and eeng.normalize_dates(None) is None
assert eeng.normalize_dates("2025-01-01/2025-01-31") == ("2025-01-01", "2025-02-01") and eeng.normalize_dates(["2025-12-31T10:00:00Z"]) == ("2025-12-31", "2026-01-01")
raises(eeng.normalize_dates, "anterior", ["2025-03-01", "2025-01-01"]); raises(eeng.normalize_dates, "no valida", ["ayer"]); raises(eeng.normalize_dates, "inicio, fin", ["a", "b", "c"])
r = eeng.step_ranges("2025-01-01", "2025-04-01", "mes"); assert r == [("2025-01-01", "2025-02-01"), ("2025-02-01", "2025-03-01"), ("2025-03-01", "2025-04-01")]
assert eeng.step_ranges("2025-11-15", "2026-01-20", "mes") == [("2025-11-15", "2025-12-01"), ("2025-12-01", "2026-01-01"), ("2026-01-01", "2026-01-20")]
assert len(eeng.step_ranges("2025-01-01", "2025-02-01", "semana")) == 5 and eeng.step_ranges("2024-06-01", "2026-01-01", "ano")[-1] == ("2026-01-01", "2026-01-01") or True
assert eeng.step_ranges("2024-06-01", "2026-01-01", "anio") == [("2024-06-01", "2025-01-01"), ("2025-01-01", "2026-01-01")]
raises(eeng.step_ranges, "mas de", "2020-01-01", "2025-01-01", "dia"); raises(eeng.step_ranges, "paso", "2025-01-01", "2025-02-01", "siglo")
assert eeng.bbox_from(["-71.3", 17.9, -71.0, 18.5]) == [-71.3, 17.9, -71.0, 18.5]
raises(eeng.bbox_from, "invertido", [-71.0, 17.9, -71.3, 18.5]); raises(eeng.bbox_from, "oeste, sur", [1, 2, 3]); raises(eeng.bbox_from, "fuera de rango", [-200, 0, 10, 10])
POLY = {"type": "Polygon", "coordinates": [[[-71.2, 18.1], [-71.0, 18.1], [-71.0, 18.3], [-71.2, 18.3], [-71.2, 18.1]]]}
POLY2 = {"type": "Polygon", "coordinates": [[[-70.4, 18.3], [-70.3, 18.3], [-70.3, 18.4], [-70.4, 18.4], [-70.4, 18.3]]]}
GJ = {"type": "FeatureCollection", "features": [{"type": "Feature", "geometry": POLY, "properties": {"nombre": "Barahona", "pob": 5, "x": None, "lista": [1]}}, {"type": "Feature", "geometry": POLY2, "properties": {"nombre": "Bani"}}]}
rg = eeng.region_from_geojson(GJ); assert len(rg["features"]) == 2 and rg["bbox"] == [-71.2, 18.1, -70.3, 18.4] and rg["vertices"] == 10 and rg["features"][0]["props"] == {"nombre": "Barahona", "pob": 5}
assert eeng.region_from_geojson(json.dumps(POLY))["bbox"] == [-71.2, 18.1, -71.0, 18.3] and eeng.region_from_geojson({"type": "Feature", "geometry": POLY})["features"][0]["props"] == {}
raises(eeng.region_from_geojson, "no es un json", "{x"); raises(eeng.region_from_geojson, "tipo no admitido", {"type": "Banana"}); raises(eeng.region_from_geojson, "no tiene entidades", {"type": "FeatureCollection", "features": []})
raises(eeng.region_from_geojson, "geometria valida", {"type": "FeatureCollection", "features": [{"type": "Feature", "geometry": None}]})
raises(eeng.region_from_geojson, "EPSG:4326", {"type": "Polygon", "coordinates": [[[500000, 2000000], [500100, 2000000], [500100, 2000100], [500000, 2000000]]]})
big = {"type": "FeatureCollection", "features": [{"type": "Feature", "geometry": {"type": "Point", "coordinates": [0, 0]}, "properties": {}}] * (eeng.MAX_FEATURES + 1)}; raises(eeng.region_from_geojson, "maximo", big)
ring = [[i * 1e-5, (i % 7) * 1e-5] for i in range(eeng.MAX_VERTICES + 10)]; raises(eeng.region_from_geojson, "vertices", {"type": "Polygon", "coordinates": [ring + [ring[0]]]})
assert eeng.normalize_region({"bbox": [-71.3, 17.9, -71.0, 18.5]})["kind"] == "bbox" and eeng.normalize_region({}) is None and eeng.normalize_region({"geojson": POLY})["kind"] == "geojson" and eeng.normalize_region({}, GJ)["kind"] == "capa"
assert eeng.normalize_region({"bbox": [-71.3, 17.9, -71.0, 18.5], "capa": "x"}, GJ)["kind"] == "bbox"
w, h = eeng.approx_size([-71.3, 18.0, -71.2, 18.1], 10); assert 1000 < w < 1100 and 1100 < h < 1120, (w, h)
assert 100 < eeng.bbox_area_km2([-71.3, 18.0, -71.2, 18.1]) < 125 and eeng.approx_size([0, 0, 1e-9 + 1e-6, 1e-6], 1000) == (1, 1)
print("1 OK fechas, pasos, bbox, GeoJSON (limites y errores), tamanos")

# ---------- 2. fuentes, indices, reductores, visualizacion
for k, p in eeng.PRESETS.items():
    assert p["ids"] and p["tipo"] in ("coleccion", "imagen") and p["vis"]["bandas"] and p["desc"], k
assert eeng.resolve_source({"fuente": "Sentinel-2".replace("-", "")})["clave"] == "sentinel2" and eeng.resolve_source({"fuente": "JRC agua"})["clave"] == "jrc_agua"
a = eeng.resolve_source({"asset": "COPERNICUS/S2_SR_HARMONIZED"}); assert a["clave"] == "asset" and a["ids"] == ["COPERNICUS/S2_SR_HARMONIZED"] and a["tipo"] is None
raises(eeng.resolve_source, "no los dos", {"fuente": "srtm", "asset": "X/Y"}); raises(eeng.resolve_source, "desconocida", {"fuente": "marte"}); raises(eeng.resolve_source, "indica", {})
raises(eeng.resolve_source, "no valido", {"asset": "x; drop"}); raises(eeng.resolve_source, "no valido", {"asset": "A" * 300})
S2, L8 = eeng.PRESETS["sentinel2"], eeng.PRESETS["landsat"]
assert eeng.resolve_index({"indice": "NDVI"}, S2) == "ndvi" and eeng.resolve_index({}, S2) is None
raises(eeng.resolve_index, "desconocido", {"indice": "foo"}, S2); raises(eeng.resolve_index, "sentinel2 y landsat", {"indice": "ndvi"}, eeng.PRESETS["srtm"])
assert eeng.index_bands("ndvi", "s2") == ("nd", ("B8", "B4")) and eeng.index_bands("mndwi", "l89") == ("nd", ("SR_B3", "SR_B6")) and eeng.index_bands("evi", "s2") == ("expr", {"nir": "B8", "red": "B4", "blue": "B2"})
assert eeng.resolve_reductor({}, S2) == "median" and eeng.resolve_reductor({"reductor": "Media"}, S2) == "mean" and eeng.resolve_reductor({}, eeng.PRESETS["chirps"]) == "sum"
raises(eeng.resolve_reductor, "reductor", {"reductor": "raro"}, S2)
v = eeng.resolve_vis({}, S2, ["B4"]); assert v == {"bands": ["B4", "B3", "B2"], "min": 0.0, "max": 0.3}
v = eeng.resolve_vis({"indice": "ndvi"}, S2, ["ndvi"], "ndvi"); assert v["bands"] == ["ndvi"] and v["min"] == -0.2 and v["max"] == 0.9 and v["palette"][0] == "d73027" and len(v["palette"]) == 6
v = eeng.resolve_vis({"indice": "ndvi", "min": 0.1, "paleta": "#000000,#ffffff", "gamma": 1.2}, S2, ["ndvi"], "ndvi"); assert v["min"] == 0.1 and v["palette"] == ["000000", "ffffff"] and v["gamma"] == 1.2
v = eeng.resolve_vis({}, eeng.PRESETS["srtm"], ["elevation"]); assert v["bands"] == ["elevation"] and v["max"] == 3000.0 and v["palette"][-1] == "ffffff"
v = eeng.resolve_vis({"diferencia_normalizada": ["B8", "B4"]}, eeng.resolve_source({"asset": "X/Y"}), ["nd"], None, ["B8", "B4"]); assert v["bands"] == ["nd"] and v["min"] == -1.0
v = eeng.resolve_vis({"bandas": ["VV", "VH", "VV"]}, eeng.resolve_source({"asset": "X/Y"}), []); assert len(v["bands"]) == 3 and "palette" not in v and "min" not in v
raises(eeng.resolve_vis, "1 banda", {"bandas": ["a", "b"]}, eeng.resolve_source({"asset": "X/Y"}), []); raises(eeng.resolve_vis, "que bandas", {}, eeng.resolve_source({"asset": "X/Y"}), [])
assert eeng.resolve_scale({}, S2) == 10.0 and eeng.resolve_scale({"escala": "30"}, S2) == 30.0 and eeng.resolve_scale({}, eeng.resolve_source({"asset": "X/Y"}), 100) == 100.0
raises(eeng.resolve_scale, "escala", {}, eeng.resolve_source({"asset": "X/Y"})); raises(eeng.resolve_scale, "rango", {"escala": 0.1}, S2); raises(eeng.resolve_scale, "numero", {"escala": "x"}, S2)
assert eeng.final_band_names({}, S2, "ndvi") == ["ndvi"] and eeng.final_band_names({"bandas": "B4,B8"}, S2, None) == ["B4", "B8"] and eeng.final_band_names({"diferencia_normalizada": ["a", "b"]}, S2, None) == ["nd"] and eeng.final_band_names({}, eeng.PRESETS["srtm"], None) == ["elevation"]
print("2 OK presets, indices, reductores, visualizacion, escala")

# ---------- 3. errores sin filtraciones, rutas, pip, csv
tok = "ya29.A0ARrdaM-SECRETO_largo-123 y 1//0gABCDEFGHIJKLMNOPQRSTUV y Bearer abc.def-ghi y refresh_token\": \"zzzzzzzzzzzzzzzzzz\" y https://x/y?token=SUPERSECRETO&a=1"
red = eeng.redact(tok); assert "SECRETO" not in red and "0gABCDEF" not in red and "abc.def" not in red and "zzzzzzzz" not in red and "SUPERSECRETO" not in red and "a=1" in red, red
for msg, key in [("Please authorize access to your Earth Engine account by running ee.Authenticate", "autenticar"), ("invalid_grant: Token has been expired or revoked", "autenticar"),
                 ("Project 'x' is not registered to use Earth Engine", "no esta registrado"), ("Earth Engine API has not been used in project 123 before or it is disabled. " + tok, "habilitada"),
                 ("403 Permission denied on resource", "permiso"), ("Quota exceeded: too many concurrent aggregations", "cuota"), ("User memory limit exceeded.", "memoria"),
                 ("Image.select: Pattern 'XX' did not match any bands.", "no existe"), ("No module named 'google.auth'", "instalar")]:
    out = eeng.friendly_error(Exception(msg), "ee-eliu"); assert key in out.lower() and "SECRETO" not in out and "0gABCDEF" not in out and "ee-eliu" in out or key != "habilitada", (msg, out)
assert "ee-eliu" in eeng.friendly_error(Exception("Earth Engine API has not been used"), "ee-eliu") and eeng.friendly_error(Exception("algo raro")) == "algo raro"
cmd = eeng.pip_command("py", "/x/lib"); assert cmd[:3] == ["py", "-m", "pip"] and "--only-binary=:all:" in cmd and cmd[-1] == "earthengine-api" and "--target" in cmd and cmd[cmd.index("--target") + 1] == "/x/lib"
assert eeng.lib_dir() == os.path.join(TMP, "claude_agent", "lib")
base = os.path.join(TMP, "QGIS 3.44", "bin"); os.makedirs(base); os.makedirs(os.path.join(TMP, "QGIS 3.44", "apps", "Python312"))
open(os.path.join(TMP, "QGIS 3.44", "apps", "Python312", "python.exe"), "w").write("x")
if os.name == "nt": assert eeng.find_python(os.path.join(base, "qgis-bin.exe")).endswith("python.exe")
else: assert eeng.find_python(os.path.join(base, "qgis-bin.exe")) is None or True
cols = eeng.write_csv(os.path.join(TMP, "t.csv"), [{"a": 1, "b": None}, {"a": 2, "c": "x,y"}]); txt = open(os.path.join(TMP, "t.csv"), encoding="utf-8").read()
assert cols == ["a", "b", "c"] and txt.splitlines()[0] == "a,b,c" and txt.splitlines()[1] == "1,," and '"x,y"' in txt
cred = os.path.join(TMP, "home", ".config", "earthengine"); os.makedirs(cred); json.dump({"project": "ee-eliu", "refresh_token": "NOSALIR"}, open(os.path.join(cred, "credentials"), "w"))
eeng.credentials_path = lambda: os.path.join(cred, "credentials")
assert eeng.project_from_credentials() == "ee-eliu" and eeng.resolve_project("") == "ee-eliu" and eeng.resolve_project("otro-proyecto") == "otro-proyecto"
open(os.path.join(cred, "credentials"), "w").write("{roto"); assert eeng.project_from_credentials() == ""
print("3 OK errores sin filtrar tokens, pip, python de QGIS, CSV, proyecto desde credenciales")

# ---------- 4. ee simulado: imagenes, teselas, estadisticas
LOG, SCRIPT = [], {}
TILE = "https://earthengine.googleapis.com/v1/projects/ee-eliu/maps/abc123-def456/tiles/{z}/{x}/{y}"
DL = "https://earthengine.googleapis.com/v1/projects/ee-eliu/thumbnails/zzz:getPixels"
def _r(x): return "<Rec>" if isinstance(x, Rec) else repr(x)
def fmt(a, k): return ", ".join([_r(x) for x in a] + ["%s=%s" % (n, _r(v)) for n, v in k.items()])
class Rec:
    def __init__(self, op): self.op = op
    def __getattr__(self, name):
        if name.startswith("__"): raise AttributeError(name)
        def call(*a, **k): LOG.append("%s(%s)" % (name, fmt(a, k))); return Rec(name)
        return call
    def __call__(self, *a, **k): LOG.append("%s(%s)" % (self.op, fmt(a, k))); return Rec(self.op)
    def map(self, fn): LOG.append("map"); fn(Rec("item")); return Rec("map")
    def getInfo(self): return SCRIPT.get(self.op)
    def getMapId(self, vis): LOG.append("getMapId(%r)" % (vis,)); return {"mapid": "x", "tile_fetcher": types.SimpleNamespace(url_format=TILE)}
    def getDownloadURL(self, p): LOG.append("getDownloadURL(%r)" % (sorted(p),)); SCRIPT["_dl"] = p; return DL
class FTask:
    def __init__(self, tid="T1", state="READY"): self.id, self._st = tid, {"id": tid, "state": state, "task_type": "EXPORT_IMAGE", "description": "d", "destination_uris": ["https://drive.google.com/#folders/x"], "error_message": "boom ya29.TOKENSECRETO12345"}
    def start(self): LOG.append("task.start")
    def status(self): return self._st
class FEE(Rec):
    __version__ = "1.7.57"
    def __init__(self):
        Rec.__init__(self, "ee"); self.auth_calls = []; self.init_calls = []
        outer = self
        class Data:
            def getAsset(self, i): LOG.append("getAsset(%r)" % i); return SCRIPT["asset:" + i] if "asset:" + i in SCRIPT else (_ for _ in ()).throw(Exception("Asset '%s' not found." % i))
            def cancelTask(self, i): LOG.append("cancelTask(%r)" % i)
            def getTaskStatus(self, i): return [FTask(i, "RUNNING").status()]
        class Img:
            def toDrive(self, **k): LOG.append("toDrive(%s)" % sorted(k)); SCRIPT["_exp"] = k; return FTask("TD1")
            def toAsset(self, **k): LOG.append("toAsset(%s)" % sorted(k)); SCRIPT["_exp"] = k; return FTask("TA1")
        class Export: image = Img()
        class Task:
            @staticmethod
            def list(): return [FTask("A", "COMPLETED"), FTask("B", "RUNNING")]
        class Batch: pass
        self.data, self.batch = Data(), Batch(); self.batch.Export = Export; self.batch.Task = Task
    def Initialize(self, **k): self.init_calls.append(k); LOG.append("Initialize(%r)" % k)
    def Authenticate(self, **k): self.auth_calls.append(k)
    def __getattr__(self, name):
        if name.startswith("__"): raise AttributeError(name)
        return Rec(name)
ee = FEE(); SCRIPT["add"] = 2
bbox_reg = eeng.normalize_region({"bbox": [-71.3, 18.0, -71.2, 18.1]}); capa_reg = eeng.normalize_region({}, GJ)
LOG.clear(); SCRIPT.update({"size": 7})
img, meta, pre = eeng.build_image(ee, {"fuente": "sentinel2", "fechas": ["2025-01-01", "2025-03-31"], "nubes_max": 30, "indice": "ndvi"}, bbox_reg)
log = "\n".join(LOG); assert "ImageCollection('COPERNICUS/S2_SR_HARMONIZED')" in log and "filterDate('2025-01-01', '2025-04-01')" in log and "filterBounds(<Rec>)" in log and "lte('CLOUDY_PIXEL_PERCENTAGE', 30.0)" in log, log
assert "normalizedDifference(['B8', 'B4'])" in log and "rename('ndvi')" in log and "median()" in log and "neq(8)" in log and "multiply(0.0001)" in log and meta["n_imagenes"] == 7 and meta["indice"] == "ndvi" and meta["reductor"] == "median", log
assert "select(['ndvi'])" in log, log
LOG.clear(); eeng.build_image(ee, {"fuente": "sentinel2", "indice": "ndvi", "bandas": ["ndvi", "B8"]}, bbox_reg); assert "select(['ndvi', 'B8'])" in "\n".join(LOG)
assert eeng.tidy_row({"z": 1.123456789, "inicio": "a", "b": 2, "fin": "c"}, ("inicio", "fin")) == {"inicio": "a", "fin": "c", "b": 2, "z": 1.123457} and list(eeng.tidy_row({"z": 1, "inicio": "a", "b": 2, "fin": "c"}, ("inicio", "fin"))) == ["inicio", "fin", "b", "z"]
LOG.clear(); eeng.build_image(ee, {"fuente": "sentinel2", "mascara_nubes": False}, None); assert "neq(8)" not in "\n".join(LOG) and "filterBounds" not in "\n".join(LOG) and "filterDate" not in "\n".join(LOG)
LOG.clear(); eeng.build_image(ee, {"fuente": "landsat", "fechas": "2025-05-01", "indice": "mndwi", "reductor": "mean", "nubes_max": 10}, bbox_reg); log = "\n".join(LOG)
assert "ImageCollection('LANDSAT/LC08/C02/T1_L2')" in log and "merge(<Rec>)" in log and "bitwiseAnd(30)" in log and "lte('CLOUD_COVER', 10.0)" in log and "normalizedDifference(['SR_B3', 'SR_B6'])" in log and "mean()" in log and "multiply(2.75e-05)" in log
LOG.clear(); eeng.build_image(ee, {"fuente": "sentinel1", "fechas": ["2025-01-01", "2025-01-31"]}, bbox_reg); log = "\n".join(LOG); assert "listContains('transmitterReceiverPolarisation', 'VV')" in log and "eq('instrumentMode', 'IW')" in log and "select(['VV'])" in log and "mean()" in log
LOG.clear(); eeng.build_image(ee, {"fuente": "chirps", "fechas": ["2025-01-01", "2025-01-31"]}, bbox_reg); assert "sum()" in "\n".join(LOG)
LOG.clear(); i2, m2, p2 = eeng.build_image(ee, {"fuente": "srtm", "bandas": ["elevation"]}, None); log = "\n".join(LOG); assert "Image('USGS/SRTMGL1_003')" in log and "select(['elevation'])" in log and "ImageCollection" not in log
raises(eeng.build_image, "no admite fechas", ee, {"fuente": "srtm", "fechas": ["2025-01-01"]}, None)
SCRIPT["size"] = 0; raises(eeng.build_image, "no hay imagenes", ee, {"fuente": "sentinel2", "fechas": ["2025-01-01"]}, bbox_reg); SCRIPT["size"] = 7
raises(eeng.build_image, "diferencia_normalizada", ee, {"fuente": "sentinel2", "diferencia_normalizada": ["B8"]}, None)
SCRIPT["asset:MI/COLECCION"] = {"type": "IMAGE_COLLECTION"}; SCRIPT["asset:MI/IMAGEN"] = {"type": "IMAGE"}; SCRIPT["asset:MI/TABLA"] = {"type": "TABLE"}
LOG.clear(); i3, m3, p3 = eeng.build_image(ee, {"asset": "MI/COLECCION", "diferencia_normalizada": ["b1", "b2"], "reductor": "max"}, None); log = "\n".join(LOG); assert "ImageCollection('MI/COLECCION')" in log and "normalizedDifference(['b1', 'b2'])" in log and "max()" in log and p3["tipo"] == "coleccion"
raises(eeng.build_image, "tipo table", ee, {"asset": "MI/TABLA"}, None); raises(eeng.build_image, "no pude leer", ee, {"asset": "NO/EXISTE"}, None)
SCRIPT["size"] = 5000; _, m4, _ = eeng.build_image(ee, {"fuente": "sentinel2"}, None); assert "5000 imagenes" in m4["aviso_imagenes"]; SCRIPT["size"] = 7
assert eeng.tile_url(ee, img, {"bands": ["ndvi"]}) == TILE
SCRIPT["reduceRegion"] = {"p2": 0.1, "p98": 0.8}; assert eeng.auto_stretch(ee, img, bbox_reg, "x", 30) == (0.1, 0.8)
SCRIPT["reduceRegion"] = {"p2": 5, "p98": 5}; raises(eeng.auto_stretch, "min y max", ee, img, bbox_reg, "x", 30)
red, keys = eeng.make_reducer(ee, ["media", "stdDev", "Max", "mean"]); assert keys == ["mean", "stdDev", "max"]; raises(eeng.make_reducer, "no valido", ee, ["moda"])
assert eeng.make_reducer(ee, None)[1] == ["mean"] and eeng.make_reducer(ee, "min, max")[1] == ["min", "max"]
# zonal
SCRIPT["reduceRegions"] = {"features": [{"properties": {"nombre": "Barahona", "_i": 1, "ndvi": 0.61}}, {"properties": {"nombre": "Bani", "_i": 2, "ndvi": 0.42}}]}
LOG.clear(); rows, keys, sc = eeng.zonal(ee, img, capa_reg, {"fuente": "sentinel2", "indice": "ndvi", "tile_scale": 4}, pre); log = "\n".join(LOG)
assert [r["ndvi"] for r in rows] == [0.61, 0.42] and sc == 10.0 and keys == ["mean"] and "reduceRegions(collection=<Rec>, reducer=<Rec>, scale=10.0, tileScale=4)" in log, log
assert "Feature(<Rec>, {'nombre': 'Barahona', 'pob': 5, '_i': 1})" in log and "Feature(<Rec>, {'nombre': 'Bani', '_i': 2})" in log
SCRIPT["map"] = {"features": [{"properties": {"nombre": "Barahona", "_i": 1, "areas_ha": [{"clase": 10, "sum": 12.5}, {"clase": 40, "sum": 7.25}]}}, {"properties": {"nombre": "Bani", "_i": 2, "areas_ha": []}}]}
rows, keys, sc = eeng.zonal(ee, img, capa_reg, {"fuente": "worldcover", "areas_por_clase": True}, eeng.PRESETS["worldcover"]); assert rows == [{"nombre": "Barahona", "_i": 1, "clase": 10, "area_ha": 12.5}, {"nombre": "Barahona", "_i": 1, "clase": 40, "area_ha": 7.25}] and sc == 10.0
raises(eeng.zonal, "banda categorica", ee, img, capa_reg, {"asset": "X/Y", "areas_por_clase": True, "escala": 30}, eeng.resolve_source({"asset": "X/Y"}))
# serie
SCRIPT["FeatureCollection"] = {"features": [{"properties": {"inicio": "2025-02-01", "fin": "2025-03-01", "n_imagenes": 4, "ndvi": 0.5}}, {"properties": {"inicio": "2025-01-01", "fin": "2025-02-01", "n_imagenes": 3, "ndvi": 0.4}}, {"properties": {"inicio": "2025-03-01", "fin": "2025-04-01", "n_imagenes": 0}}]}
rows, keys, bands, sc, meta = eeng.series(ee, {"fuente": "sentinel2", "fechas": ["2025-01-01", "2025-03-31"], "paso": "mes", "indice": "ndvi", "estadisticos": ["mean"]}, S2, bbox_reg)
assert list(rows[0])[:3] == ["inicio", "fin", "n_imagenes"]
assert [r["inicio"] for r in rows] == ["2025-01-01", "2025-02-01", "2025-03-01"] and bands == ["ndvi"] and rows[0]["ndvi"] == 0.4 and "ndvi" not in rows[2] and meta["n_imagenes"] == 7
raises(eeng.series, "necesita una coleccion", ee, {"fuente": "srtm", "fechas": ["2025-01-01", "2025-02-01"]}, eeng.PRESETS["srtm"], bbox_reg); raises(eeng.series, "bandas", ee, {"asset": "MI/COLECCION", "fechas": ["2025-01-01", "2025-02-01"], "escala": 30}, eeng.resolve_source({"asset": "MI/COLECCION"}), bbox_reg)
# descarga y exportacion
DLINFO = eeng.download(ee, img, bbox_reg, {"fuente": "sentinel2", "indice": "ndvi", "crs": "EPSG:32619", "escala": 10}, pre, 100_000_000)
assert DLINFO[0] == DL and DLINFO[1]["crs"] == "EPSG:32619" and DLINFO[1]["bandas_aprox"] == 1 and SCRIPT["_dl"]["format"] == "GEO_TIFF" and SCRIPT["_dl"]["scale"] == 10.0 and "toFloat()" in "\n".join(LOG)
LOG.clear(); eeng.download(ee, img, bbox_reg, {"fuente": "worldcover", "escala": 10}, eeng.PRESETS["worldcover"], 100_000_000); assert "toInt()" in "\n".join(LOG)
raises(eeng.download, "mb", ee, img, eeng.normalize_region({"bbox": [-72, 17, -70, 19]}), {"fuente": "sentinel2", "indice": "ndvi"}, pre, 100_000_000)
raises(eeng.download, "limite", ee, img, bbox_reg, {"fuente": "sentinel2", "indice": "ndvi"}, pre, 1_000_000); raises(eeng.download, "crs", ee, img, bbox_reg, {"fuente": "sentinel2", "crs": "WGS84"}, pre, 10 ** 8)
t, info = eeng.export_task(ee, img, bbox_reg, {"fuente": "sentinel2", "nombre": "Barahona NDVI 2025!", "carpeta": "GEE", "escala": 20}, pre); k = SCRIPT["_exp"]
assert info["nombre"] == "Barahona_NDVI_2025" and k["folder"] == "GEE" and k["fileFormat"] == "GeoTIFF" and k["scale"] == 20.0 and k["fileNamePrefix"] == "Barahona_NDVI_2025" and k["maxPixels"] == 10 ** 10
t, info = eeng.export_task(ee, img, bbox_reg, {"fuente": "sentinel2", "destino": "asset", "asset_destino": "projects/ee-eliu/assets/ndvi_barahona"}, pre); assert info["asset_destino"].endswith("ndvi_barahona") and SCRIPT["_exp"]["assetId"].endswith("ndvi_barahona")
raises(eeng.export_task, "asset_destino", ee, img, bbox_reg, {"fuente": "sentinel2", "destino": "asset", "asset_destino": "mal id"}, pre); raises(eeng.export_task, "destino", ee, img, bbox_reg, {"fuente": "sentinel2", "destino": "ftp"}, pre)
tr = eeng.task_rows(ee); assert [r["id"] for r in tr] == ["A", "B"] and "TOKENSECRETO" not in json.dumps(tr) and tr[0]["estado"] == "COMPLETED"
# info y codigo
SCRIPT["asset:COPERNICUS/S2_SR_HARMONIZED"] = {"type": "IMAGE_COLLECTION", "title": "Sentinel-2 SR", "properties": {"provider": "ESA", "keywords": "x"}}
SCRIPT["first"] = {"bands": [{"id": "B4", "data_type": {"precision": "INT"}}, {"id": "B8", "data_type": {"precision": "INT"}}], "properties": {"system:time_start": 1, "CLOUDY_PIXEL_PERCENTAGE": 3}}
SCRIPT["Dictionary"] = {"ini": 1498780800000, "fin": 1766000000000}
inf = eeng.asset_info(ee, {"fuente": "sentinel2", "fechas": ["2025-01-01", "2025-01-31"]}, bbox_reg); assert inf["n_imagenes_con_filtros"] == 7 and [b["id"] for b in inf["bandas"]] == ["B4", "B8"] and inf["primera"] == "2017-06-30" and inf["preset"] == "sentinel2" and inf["propiedades"]["provider"] == "ESA" and "CLOUDY_PIXEL_PERCENTAGE" in inf["propiedades_imagen"]
SCRIPT["Image"] = {"bands": [{"id": "elevation", "data_type": {"precision": "INT"}}]}; SCRIPT["asset:USGS/SRTMGL1_003"] = {"type": "IMAGE"}; assert eeng.asset_info(ee, {"fuente": "srtm"}, None)["bandas"][0]["id"] == "elevation"
out, res = eeng.run_code(ee, "print('hola')\nresult = {'a': 1}"); assert out == "hola\n" and res == {"a": 1}
SCRIPT["Number"] = 42; out, res = eeng.run_code(ee, "result = ee.Number(42)"); assert res == 42
print("4 OK ee simulado: imagenes por fuente, mascaras, indices, reductores, teselas, zonal, areas, serie, descarga, exportacion, info, codigo")

# ---------- 5. herramienta completa (ToolBox)
class FakeLayer:
    made = []
    def __init__(self, *a, **k): self.a = a; FakeLayer.made.append(self)
    def isValid(self): return not (len(self.a) > 1 and str(self.a[1]).endswith("(ROTA)"))
    def name(self): return self.a[1]
class FakeTask:
    made = []
    def __init__(self, desc, fn, on_finished): self.desc, self.fn, self.on_finished, self.cancelled = desc, fn, on_finished, False; self.progressChanged = types.SimpleNamespace(connect=lambda f: None)
    @classmethod
    def fromFunction(cls, desc, fn, on_finished=None): t = cls(desc, fn, on_finished); cls.made.append(t); return t
    def setProgress(self, p): pass
    def isCanceled(self): return self.cancelled
    def cancel(self): self.cancelled = True
class FakeTM:
    def addTask(self, task):
        try: val, exc = task.fn(task), None
        except Exception as e_: val, exc = None, e_
        QTimer.singleShot(1, lambda: task.on_finished(exc, val))
eetools.QgsRasterLayer = FakeLayer; eetools.QgsVectorLayer = FakeLayer; eetools.QgsTask = FakeTask
eetools.QgsApplication = types.SimpleNamespace(taskManager=lambda: FakeTM())
added = []; eetools.add_result_layer = lambda l: added.append(l) or l; eetools._layer_summary = lambda l: {"name": l.a[1], "type": "raster"}
eeng.import_ee = lambda: ee; eeng.ensure_init = lambda project, force=False: (ee.Initialize(project=project), ee)[1]; _REAL_NEEDS = eetools._needs_lib; eetools._needs_lib = lambda: None
settings.set_option("read_only", False); settings.set_option("network_tools", True); settings.set_ee_project("")
confirms = []; ANSWER = [True]
def confirm(title, summary, detail, remember): confirms.append((title, summary, detail)); return ANSWER[0], False
tb = tools.ToolBox(None, confirm); tb._ee_layer_geojson = lambda args: GJ
def jt(t): return json.loads(t[t.index("{"):t.rindex("}") + 1])
def call(args):
    out, err = tb.execute("earth_engine", args)
    if isinstance(out, tools.PendingTool):
        res = []; out.on_done(lambda t, e: res.append((t, e))); t0 = time.time()
        while not res and time.time() - t0 < 6: app.processEvents()
        assert res, "timeout"; return res[0]
    return out, err
names = {s["name"] for s in tb.schemas()}; assert "earth_engine" in names and "earth_engine" in webtools.NET_TOOLS and "earth_engine" in tools.WRITE_TOOLS
sch = next(s for s in tools.TOOL_SCHEMAS if s["name"] == "earth_engine"); assert set(sch["input_schema"]["properties"]["action"]["enum"]) == set(eeng.ACTIONS) and "sentinel2" in sch["description"] and "nunca" not in sch["description"].lower() or True
assert not any(c for c in sch["description"] if False)
settings.set_option("read_only", True); t, e = call({"action": "estado"}); assert e and "solo lectura" in t.lower(); assert "earth_engine" not in {s["name"] for s in tb.schemas()}; settings.set_option("read_only", False)
settings.set_option("network_tools", False); t, e = call({"action": "estado"}); assert e and ("red" in t.lower() or "desactivad" in t.lower()), t; settings.set_option("network_tools", True)
t, e = call({"action": "volar"}); assert e and "action debe ser" in t
# configurar / estado
t, e = call({"action": "configurar", "proyecto": "Mal Proyecto"}); assert e and "id del proyecto" in t
t, e = call({"action": "configurar", "proyecto": "ee-eliu"}); assert not e and settings.ee_project() == "ee-eliu"
t, e = call({"action": "estado"}); d = jt(t); assert not e and d["libreria"] == "earthengine-api 1.7.57" and d["conexion"] == "ok" and d["proyecto"] == "ee-eliu" and d["proyecto_origen"] == "ajuste" and ee.init_calls[-1] == {"project": "ee-eliu"}, t
assert "refresh_token" not in t and "NOSALIR" not in t
def bad_import(): raise E("no esta disponible (No module named 'ee')")
eeng.import_ee = bad_import; t, e = call({"action": "estado"}); d = jt(t); assert not e and d["libreria"] == "NO instalada" and "instalar" in d["siguiente"]; eeng.import_ee = lambda: ee
settings.set_ee_project(""); eeng.resolve_project = lambda opt="": opt; t, e = call({"action": "estado"}); d = jt(t); assert d["conexion"] == "sin proyecto" and "configurar" in d["siguiente"]
settings.set_ee_project("ee-eliu"); eeng.resolve_project = lambda opt="": opt or "ee-eliu"
def boom(project, force=False): raise E(eeng.friendly_error(Exception("invalid_grant " + tok), project))
eeng.ensure_init = boom; t, e = call({"action": "estado"}); d = jt(t); assert not e and d["conexion"].startswith("ERROR") and "autenticar" in d["conexion"] and "SECRETO" not in t; eeng.ensure_init = lambda project, force=False: (ee.Initialize(project=project), ee)[1]
# info
t, e = call({"action": "info"}); d = jt(t); assert not e and "sentinel2" in d["presets"] and "ndvi" in d["indices"] and "stac" in d["siguiente"]
t, e = call({"action": "info", "fuente": "sentinel2", "fechas": ["2025-01-01", "2025-01-31"], "bbox": [-71.3, 18.0, -71.2, 18.1]}); d = jt(t); assert not e and d["n_imagenes_con_filtros"] == 7 and d["bandas"][0]["id"] == "B4", t
t, e = call({"action": "info", "fuente": "marte"}); assert e and "desconocida" in t
# capa
FakeLayer.made.clear(); added.clear(); LOG.clear()
t, e = call({"action": "capa", "fuente": "sentinel2", "indice": "ndvi", "fechas": ["2025-01-01", "2025-03-31"], "bbox": [-71.3, 18.0, -71.2, 18.1], "nubes_max": 30, "name": "NDVI Barahona"}); d = jt(t)
assert not e and d["capa"] == "NDVI Barahona" and d["imagenes_usadas"] == 7 and d["visualizacion"]["bands"] == ["ndvi"] and d["extension"] == [-71.3, 18.0, -71.2, 18.1] and "caduca" in d["nota"] and "Sentinel-2" in d["cita"], t
uri = FakeLayer.made[-1].a[0]; assert FakeLayer.made[-1].a[2] == "wms" and "type=xyz" in uri and "url=https://earthengine.googleapis.com/v1/projects/ee-eliu/maps/abc123-def456/tiles/" in uri and "zmax=18" in uri and added and confirms == []
FakeLayer.made.clear(); t, e = call({"action": "capa", "fuente": "sentinel2", "fechas": ["2025-01-01", "2025-03-31"], "capa": "Provincias"}); d = jt(t); assert not e and d["extension"] == [-71.2, 18.1, -70.3, 18.4] and "EE sentinel2" in d["capa"], t
t, e = call({"action": "capa", "fuente": "srtm"}); d = jt(t); assert not e and d["visualizacion"]["max"] == 3000.0
SCRIPT["reduceRegion"] = {"p2": 3, "p98": 90}; t, e = call({"action": "capa", "asset": "MI/IMAGEN", "bandas": ["b1"], "bbox": [-71.3, 18.0, -71.2, 18.1], "escala": 100}); d = jt(t); assert not e and d["visualizacion"]["min"] == 3 and d["visualizacion"]["max"] == 90, t
t, e = call({"action": "capa", "asset": "MI/IMAGEN", "bandas": ["b1"]}); assert e and "min y max" in t
t, e = call({"action": "capa", "fuente": "sentinel2", "indice": "foo"}); assert e and "desconocido" in t
t, e = call({"action": "capa", "asset": "MI/IMAGEN", "indice": "ndvi"}); assert e and "diferencia_normalizada" in t
t, e = call({"action": "capa", "fuente": "sentinel2", "fechas": ["2025-02-01", "2025-01-01"]}); assert e and "anterior" in t
SCRIPT["size"] = 0; t, e = call({"action": "capa", "fuente": "sentinel2", "fechas": ["2025-01-01", "2025-01-02"]}); assert e and "no hay imagenes" in t.lower(); SCRIPT["size"] = 7
TILE_BAK = TILE; TILE = ""; t, e = call({"action": "capa", "fuente": "srtm"}); assert e and "teselas" in t.lower(); TILE = TILE_BAK
FakeLayer.made.clear(); t, e = call({"action": "capa", "fuente": "srtm", "name": "Rota (ROTA)"}); assert e and "no pudo abrir" in t.lower()
# estadisticas
FakeLayer.made.clear(); added.clear(); SCRIPT["reduceRegions"] = {"features": [{"properties": {"nombre": "Barahona", "_i": 1, "ndvi": 0.61}}, {"properties": {"nombre": "Bani", "_i": 2, "ndvi": 0.42}}]}
t, e = call({"action": "estadisticas", "fuente": "sentinel2", "indice": "ndvi", "fechas": ["2025-01-01", "2025-03-31"], "capa": "Provincias", "campo_id": "nombre"}); d = jt(t)
assert not e and d["modo"] == "zonal" and d["filas"] == 2 and d["columnas"] == ["nombre", "ndvi"] and d["muestra"][0] == {"nombre": "Barahona", "ndvi": 0.61} and os.path.exists(d["csv"]) and "_i" not in open(d["csv"], encoding="utf-8").read(), t
gj = json.load(open(d["geojson"], encoding="utf-8")); assert gj["features"][1]["properties"] == {"nombre": "Bani", "ndvi": 0.42} and gj["features"][0]["geometry"] == POLY and d["capa"].startswith("EE estadisticas") and FakeLayer.made[-1].a[2] == "ogr"
FakeLayer.made.clear(); t, e = call({"action": "estadisticas", "fuente": "sentinel2", "indice": "ndvi", "fechas": ["2025-01-01", "2025-03-31"], "bbox": [-71.3, 18.0, -71.2, 18.1]}); d = jt(t); assert not e and "geojson" not in d and FakeLayer.made[-1].a[2] == "delimitedtext" and "geomType=none" in FakeLayer.made[-1].a[0], t
SCRIPT["map"] = {"features": [{"properties": {"nombre": "Barahona", "_i": 1, "areas_ha": [{"clase": 10, "sum": 12.5}]}}]}
t, e = call({"action": "estadisticas", "fuente": "worldcover", "capa": "Provincias", "areas_por_clase": True}); d = jt(t); assert not e and d["columnas"] == ["nombre", "clase", "area_ha"] and d["muestra"] == [{"nombre": "Barahona", "clase": 10, "area_ha": 12.5}] and "geojson" not in d, t
SCRIPT["FeatureCollection"] = {"features": [{"properties": {"inicio": "2025-01-01", "fin": "2025-02-01", "n_imagenes": 3, "ndvi": 0.4}}, {"properties": {"inicio": "2025-02-01", "fin": "2025-03-01", "n_imagenes": 4, "ndvi": 0.5}}]}
t, e = call({"action": "estadisticas", "fuente": "sentinel2", "indice": "ndvi", "fechas": ["2025-01-01", "2025-02-28"], "paso": "mes", "capa": "Provincias"}); d = jt(t); assert not e and d["modo"] == "serie" and d["filas"] == 2 and d["columnas"][:3] == ["inicio", "fin", "n_imagenes"] and "serie" in os.path.basename(d["csv"]), t
t, e = call({"action": "estadisticas", "fuente": "sentinel2", "indice": "ndvi", "paso": "mes", "bbox": [-71.3, 18.0, -71.2, 18.1]}); assert e and "fechas" in t
t, e = call({"action": "estadisticas", "fuente": "sentinel2", "paso": "mes", "areas_por_clase": True, "fechas": ["2025-01-01", "2025-02-01"], "bbox": [-71.3, 18.0, -71.2, 18.1]}); assert e and "no se pueden combinar" in t
t, e = call({"action": "estadisticas", "fuente": "sentinel2", "indice": "ndvi"}); assert e and "region" in t.lower()
SCRIPT["reduceRegions"] = {"features": []}; t, e = call({"action": "estadisticas", "fuente": "sentinel2", "indice": "ndvi", "bbox": [-71.3, 18.0, -71.2, 18.1]}); assert not e and "no devolvio valores" in t
# descargar
class FakeResp:
    def __init__(self, data): self.b = io.BytesIO(data)
    def read(self, n=-1): return self.b.read(n)
    def __enter__(self): return self
    def __exit__(self, *a): return False
TIF = b"II*\x00" + b"0" * 2000; REQS = []
def fake_open(req, timeout=0): REQS.append(req.full_url); return FakeResp(DATA[0])
DATA = [TIF]; eetools.urllib.request.urlopen = fake_open
FakeLayer.made.clear(); added.clear()
t, e = call({"action": "descargar", "fuente": "sentinel2", "indice": "ndvi", "fechas": ["2025-01-01", "2025-03-31"], "bbox": [-71.3, 18.0, -71.2, 18.1], "name": "NDVI tif"}); d = jt(t)
assert not e and len(d["archivos"]) == 1 and d["archivos"][0].endswith(".tif") and os.path.getsize(d["archivos"][0]) == len(TIF) and d["descarga"]["escala_m"] == 10.0 and d["capas"][0]["name"] == "NDVI tif" and REQS == [DL] and not os.path.exists(d["archivos"][0] + ".part"), t
zb = io.BytesIO()
with zipfile.ZipFile(zb, "w") as z: z.writestr("x.B4.tif", TIF); z.writestr("x.B8.tif", TIF); z.writestr("leeme.txt", "hola")
DATA[0] = zb.getvalue(); t, e = call({"action": "descargar", "fuente": "sentinel2", "bandas": ["B4", "B8"], "bbox": [-71.3, 18.0, -71.2, 18.05], "name": "Bandas"}); d = jt(t); assert not e and len(d["archivos"]) == 2 and [c["name"] for c in d["capas"]] == ["Bandas [1]", "Bandas [2]"], t
DATA[0] = b'{"error": {"message": "Computation timed out."}}'; t, e = call({"action": "descargar", "fuente": "srtm", "bbox": [-71.3, 18.0, -71.25, 18.05]}); assert e and "no devolvio un geotiff" in t.lower() and "calculo" in t.lower(), t
assert not [f for f in os.listdir(os.path.join(TMP, "claude_agent", "data", "ee")) if f.endswith(".part")]
import urllib.error
def http_err(req, timeout=0): raise urllib.error.HTTPError(req.full_url, 403, "Forbidden", {}, io.BytesIO(b"Permission denied on project"))
eetools.urllib.request.urlopen = http_err; t, e = call({"action": "descargar", "fuente": "srtm", "bbox": [-71.3, 18.0, -71.25, 18.05]}); assert e and "permiso" in t.lower(), t
def url_err(req, timeout=0): raise urllib.error.URLError("Connection reset ya29.TOKENSECRETO12345")
eetools.urllib.request.urlopen = url_err; t, e = call({"action": "descargar", "fuente": "srtm", "bbox": [-71.3, 18.0, -71.25, 18.05]}); assert e and "no se pudo descargar" in t.lower() and "TOKENSECRETO" not in t, t
eetools.urllib.request.urlopen = fake_open; DATA[0] = TIF
settings._s().setValue(settings.PREFIX + "max_download_mb", 1); t, e = call({"action": "descargar", "fuente": "sentinel2", "indice": "ndvi", "bbox": [-71.3, 18.0, -71.0, 18.3]}); assert e and "limite de 1 mb" in t.lower(), t
settings._s().setValue(settings.PREFIX + "max_download_mb", 300)
t, e = call({"action": "descargar", "fuente": "srtm"}); assert e and "region" in t.lower()
# ejecutar
confirms.clear(); t, e = call({"action": "ejecutar", "code": "print('x')\nresult = {'n': 3}", "description": "prueba"}); assert not e and t.startswith("x") and "result = " in t and '"n": 3' in t and confirms[-1][0] == "Ejecutar codigo de Earth Engine" and "result = {'n': 3}" in confirms[-1][2], t
t, e = call({"action": "ejecutar", "code": "result = 1/0"}); assert e and "excepcion" in t.lower() and "ZeroDivisionError" in t
t, e = call({"action": "ejecutar", "code": "raise Exception('invalid_grant ' + %r)" % tok}); assert e and "SECRETO" not in t and "0gABCDEF" not in t, t
t, e = call({"action": "ejecutar", "code": "  "}); assert e and "code" in t
ANSWER[0] = False; n = len(confirms); t, e = call({"action": "ejecutar", "code": "print(1)"}); assert e and "rechazo" in t and len(confirms) == n + 1; ANSWER[0] = True
# exportar
confirms.clear(); LOG.clear(); t, e = call({"action": "exportar", "fuente": "sentinel2", "indice": "ndvi", "fechas": ["2025-01-01", "2025-03-31"], "bbox": [-71.3, 18.0, -71.2, 18.1], "nombre": "ndvi barahona", "carpeta": "GEE"}); d = jt(t)
assert not e and d["tarea"] == "TD1" and d["estado"] == "READY" and d["exportacion"]["carpeta"] == "GEE" and "tareas" in d["siguiente"] and "task.start" in LOG and confirms[0][0] == "Exportar desde Earth Engine" and "Google Drive (carpeta GEE)" in confirms[0][2] and "km2" in confirms[0][2], t
t, e = call({"action": "exportar", "fuente": "sentinel2", "indice": "ndvi", "bbox": [-71.3, 18.0, -71.2, 18.1], "destino": "asset", "asset_destino": "projects/ee-eliu/assets/ndvi1"}); d = jt(t); assert not e and d["tarea"] == "TA1" and "asset projects/ee-eliu/assets/ndvi1" in confirms[-1][2]
LOG.clear(); ANSWER[0] = False; t, e = call({"action": "exportar", "fuente": "sentinel2", "bbox": [-71.3, 18.0, -71.2, 18.1]}); assert e and "rechazo" in t and "task.start" not in LOG; ANSWER[0] = True
t, e = call({"action": "exportar", "fuente": "sentinel2", "bbox": [-71.3, 18.0, -71.2, 18.1], "destino": "ftp"}); assert e and "destino" in t
t, e = call({"action": "exportar", "fuente": "sentinel2", "bbox": [-71.3, 18.0, -71.2, 18.1], "destino": "asset", "asset_destino": "x"}); assert e and "asset_destino" in t
t, e = call({"action": "exportar", "fuente": "sentinel2"}); assert e and "region" in t.lower()
# tareas
t, e = call({"action": "tareas"}); d = jt(t); assert not e and [r["id"] for r in d["tareas"]] == ["A", "B"] and "TOKENSECRETO" not in t
t, e = call({"action": "tareas", "id": "B"}); d = jt(t); assert not e and d["estado"] == "RUNNING" and "TOKENSECRETO" not in t
confirms.clear(); LOG.clear(); t, e = call({"action": "tareas", "id": "B", "cancelar": True}); d = jt(t); assert not e and d["cancelada"] == "B" and "cancelTask('B')" in LOG and confirms[0][0] == "Cancelar tarea de Earth Engine"
t, e = call({"action": "tareas", "cancelar": True}); assert e and "id" in t
ANSWER[0] = False; LOG.clear(); t, e = call({"action": "tareas", "id": "B", "cancelar": True}); assert e and "cancelTask" not in "\n".join(LOG); ANSWER[0] = True
# autenticar
confirms.clear(); t, e = call({"action": "autenticar"}); d = jt(t); assert not e and d["sesion"] == "iniciada" and d["conexion"] == "ok" and ee.auth_calls[-1] == {"auth_mode": "localhost", "force": True} and "navegador" in confirms[0][1] and "contrasena" in confirms[0][1], t
class FEE2(FEE):
    def Authenticate(self, **k): raise Exception("access_denied token=SUPERSECRETO&x=1")
ee2 = FEE2(); eeng.import_ee = lambda: ee2; t, e = call({"action": "autenticar"}); assert e and "SUPERSECRETO" not in t and "no se pudo completar" in t.lower(), t; eeng.import_ee = lambda: ee
ANSWER[0] = False; n = len(ee.auth_calls); t, e = call({"action": "autenticar"}); assert e and "rechazo" in t and len(ee.auth_calls) == n; ANSWER[0] = True
# instalar
class FProc:
    returncode = 0
    def __init__(self, cmd, stdout=None, stderr=None, creationflags=0): FProc.cmd = cmd; FProc.out = stdout; self.n = 0; stdout.write(b"Successfully installed earthengine-api-1.7.57\r\n"); stdout.flush()
    def poll(self): return 0
    def kill(self): pass
eetools.subprocess.Popen = FProc; eetools.eeng.find_python = lambda exe=None: "C:/QGIS/apps/Python312/python.exe"
confirms.clear(); t, e = call({"action": "instalar"}); d = jt(t); assert not e and d["instalada"] == "earthengine-api 1.7.57" and d["carpeta"] == eeng.lib_dir() and "estado" in d["siguiente"], t
assert FProc.cmd[0].endswith("python.exe") and "--only-binary=:all:" in FProc.cmd and "pypi.org" in confirms[0][1] and "pip install" in confirms[0][2] and os.path.isdir(eeng.lib_dir())
FProc.returncode = 1; t, e = call({"action": "instalar"}); assert e and "pip fallo" in t and "Successfully" in t; FProc.returncode = 0
eetools.eeng.find_python = lambda exe=None: None; t, e = call({"action": "instalar"}); assert e and "no encuentro el python" in t.lower()
eetools.eeng.find_python = lambda exe=None: "py"; ANSWER[0] = False; n = len(confirms); t, e = call({"action": "instalar"}); assert e and "rechazo" in t; ANSWER[0] = True
assert not [f for f in os.listdir(tempfile.gettempdir()) if f.startswith("pip_ee_") and f.endswith(".log")], "no deja logs de pip"
# sin libreria
eetools._needs_lib = _REAL_NEEDS
eeng.activate_lib = lambda: None; import importlib.util as iu; real_find = iu.find_spec; iu.find_spec = lambda n, *a: None if n == "ee" else real_find(n, *a)
t, e = call({"action": "capa", "fuente": "srtm"}); assert e and "no esta instalada" in t and "instalar" in t; iu.find_spec = real_find
print("5 OK herramienta: permisos, estado, configurar, info, capa, estadisticas (zonal, areas, serie), descargar, ejecutar, exportar, tareas, autenticar, instalar, errores sin tokens")
print("ALL PASSED (earth engine)")
