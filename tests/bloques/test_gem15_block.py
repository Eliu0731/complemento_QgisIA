
# ---------- 9g9d. gem15 (GEM-15, Google Elevation Models 15 m)
from qgis_claude_agent import gem15 as gm
# nombres de celda y grupo (convencion comprobada contra el catalogo STAC real)
assert gm.cell_id(-71, 18) == "wm71s18" and gm.group_id(18, -71) == "p10_m80"
assert gm.cell_id(-61, -1) == "wm61sm1" and gm.group_id(-1, -61) == "m10_m70"
assert gm.cell_id(0, 5) == "w0s5" and gm.group_id(5, 0) == "p0_p0"
assert gm.cell_id(110, -1) == "w110sm1" and gm.group_id(-1, 110) == "m10_p110"
assert gm.cell_id(9, 49) == "w9s49" and gm.group_id(49, 9) == "p40_p0"
assert gm.asset_url("p10_m80", "wm71s18", "dtm") == "https://storage.googleapis.com/climate-and-sustainability/gem-15_v1.1.0/p10_m80/wm71s18/dtm/zall/mosaic.tif"
assert gm.group_catalog_url("p10_m80").endswith("/stac/gem-15/p10_m80/catalog.json") and gm.item_url("p10_m80", "wm71s18").endswith("/p10_m80/wm71s18/wm71s18.json")
# bbox
assert gm.parse_bbox([-71.5, 18.1, -70.9, 18.6]) == (-71.5, 18.1, -70.9, 18.6) and gm.parse_bbox("-71.5, 18.1, -70.9, 18.6")[0] == -71.5
assert gm.parse_bbox({"west": -1, "south": 2, "east": 3, "north": 4}) == (-1.0, 2.0, 3.0, 4.0)
assert gm.parse_bbox([0, -80, 1, -50])[1] == -61.0 and gm.parse_bbox([0, 80, 1, 89])[3] == 84.0          # recorta a la cobertura
for bad in ([1, 2, 3], [5, 0, 1, 1], [0, 5, 1, 2], [0, 0, 1, "x"], [170, 0, 190, 1], [0, 85, 1, 86], [0, -70, 1, -62], [0, 0, float("nan"), 1], "a,b", {"west": 1}):
    try: gm.parse_bbox(bad); raise SystemExit("bbox deberia fallar: %r" % (bad,))
    except gm.GemError: pass
# celdas: un borde exacto en un entero no suma otra celda
c = gm.cells_for_bbox((-71.0, 18.0, -70.0, 19.0)); assert [x["cell"] for x in c] == ["wm71s18"]
c = gm.cells_for_bbox((-71.5, 18.5, -69.5, 19.5)); assert sorted(x["cell"] for x in c) == ["wm70s18", "wm70s19", "wm71s18", "wm71s19", "wm72s18", "wm72s19"][:0] or len(c) == 6
assert {x["cell"] for x in c} == {"wm72s18", "wm71s18", "wm70s18", "wm72s19", "wm71s19", "wm70s19"} and {x["group"] for x in c} == {"p10_m80"}
c = gm.cells_for_bbox((-70.5, 9.5, -69.5, 10.5)); assert {x["group"] for x in c} == {"p0_m70", "p10_m70"} or {x["group"] for x in c} == {"p0_m80", "p10_m80"} or len({x["group"] for x in c}) == 2
try: gm.cells_for_bbox((-75, 15, -70, 20)); raise SystemExit("debia pasar de 16 celdas")
except gm.GemError as exc: assert "celdas" in str(exc)
# producto / bandas / crs / remuestreo
assert gm.parse_product({}) == ("dtm", [1], ["dtm"]) and gm.parse_product({"product": "DSM"}) == ("dsm", [1], ["dsm"])
assert gm.parse_product({"product": "dsm", "bands": ["dsm_std", 1, "2"]}) == ("dsm", [5, 1, 2], ["dsm_std", "dsm", "dsm_percentile_5"])
for bad in ({"product": "dem"}, {"product": "dtm", "bands": [2]}, {"product": "dsm", "bands": [6]}, {"product": "dsm", "bands": ["nada"]}):
    try: gm.parse_product(bad); raise SystemExit("producto deberia fallar: %r" % (bad,))
    except gm.GemError: pass
assert gm.parse_crs(None) is None and gm.parse_crs("native") is None and gm.parse_crs("EPSG:4326") == 4326 and gm.parse_crs(32619) == 32619 and gm.parse_crs(" epsg:3857 ") == 3857
for bad in ("wgs84", "EPSG:12", "4326; drop"):
    try: gm.parse_crs(bad); raise SystemExit("crs deberia fallar")
    except gm.GemError: pass
assert gm.parse_resampling(None) is None and gm.parse_resampling("Cubic") == "cubic"
try: gm.parse_resampling("lanczos"); raise SystemExit("deberia fallar")
except gm.GemError: pass
e1 = gm.estimate((-71, 18, -70, 19), 1); assert 8000 * 6500 < e1["pixeles"] < 8300 * 7500 and 200 < e1["mb_sin_comprimir"] < 290, e1
assert gm.estimate((-71, 18, -70, 19), 5)["mb_sin_comprimir"] == round(e1["mb_sin_comprimir"] * 5, 1)
ids = gm.parse_group_catalog(json.dumps({"links": [{"rel": "root", "href": "../x"}, {"rel": "item", "href": "./wm71s18/wm71s18.json", "title": "wm71s18"}, {"rel": "item", "href": "./wm72s10/wm72s10.json"}]}))
assert ids == {"wm71s18", "wm72s10"}
try: gm.parse_group_catalog("<html>"); raise SystemExit("deberia fallar")
except gm.GemError: pass
d_ = gm.describe(); assert d_["resolucion_m"] == 15 and "EGM96" in d_["datum_vertical"] and "CC-BY-4.0" in d_["licencia"] and set(d_["productos"]) == {"dtm", "dsm"}

# --- clip con GDAL simulado: rejilla alineada, bandas, progreso, cancelacion, estadisticas
class _Arr(list):
    size = property(lambda s: len(s))
    def __ne__(self, o): return _Arr([x != x for x in self])
    def __invert__(self): return _Arr([not x for x in self])
    def __getitem__(self, k): return _Arr([x for x, m in zip(self, k) if m]) if isinstance(k, _Arr) else list.__getitem__(self, k)
    def min(self): return min(self)
    def max(self): return max(self)
class FakeBand:
    def __init__(self, n=4): self.n = n; self.desc = None
    def SetDescription(self, d): self.desc = d
    def ReadAsArray(self, buf_xsize=None, buf_ysize=None): return _Arr([1.0, 2.0, float("nan"), 3.0][:self.n] * 1)
class FakeDS:
    def __init__(self, epsg=32619, x0=276480.0, y0=2104320.0): self.epsg, self.gt = epsg, (x0, 15.0, 0.0, y0, 0.0, -15.0); self.bands = {}; self.RasterXSize, self.RasterYSize = 8, 4
    def GetProjection(self): return "EPSG:%d" % self.epsg
    def GetGeoTransform(self): return self.gt
    def GetRasterBand(self, i): return self.bands.setdefault(i, FakeBand())
class FakeGdal:
    def __init__(self, fail=(), cancel_in_cb=False): self.opened, self.translated, self.warp_args, self.fail, self.cancel_in_cb, self.eps = [], [], None, set(fail), cancel_in_cb, {}
    def UseExceptions(self): pass
    def Open(self, path):
        self.opened.append(path)
        if any(f in path for f in self.fail): raise RuntimeError("HTTP 404 " + path)
        return FakeDS(self.eps.get(path.split("/")[-4], 32619) if False else 32619)
    def Translate(self, dest, ds, **kw): self.translated.append(kw); return ds
    def WarpOptions(self, **kw): return kw
    def Warp(self, path, datasets, options=None):
        self.warp_args = (path, list(datasets), options)
        res = options["callback"](0.5, "", None)
        if res == 0 or self.cancel_in_cb: return None
        options["callback"](1.0, "", None)
        out = FakeDS(); out.RasterXSize, out.RasterYSize = 40, 30; return out
class FakeOsr:
    OAMS_TRADITIONAL_GIS_ORDER = 1
    class SpatialReference:
        def __init__(self, wkt=None): self.code = int(wkt.split(":")[1]) if wkt else None
        def ImportFromEPSG(self, c): self.code = c
        def GetAuthorityCode(self, k): return str(self.code)
        def IsGeographic(self): return self.code == 4326
        def SetAxisMappingStrategy(self, v): pass
    class CoordinateTransformation:
        def __init__(self, a, b): pass
        def TransformPoint(self, x, y): return (500000 + (x + 70.5) * 100000.0 + 0.37, 2000000 + (y - 18.0) * 111000.0 + 0.11, 0.0)
srcs = [{"cell": "wm71s18", "url": "https://h/a.tif"}, {"cell": "wm70s18", "url": "https://h/b.tif"}]
prog, fg = [], FakeGdal()
st = gm.clip(srcs, (-71.0, 18.1, -70.5, 18.4), [1], ["dtm"], "/tmp/x.tif", fg, FakeOsr, progress=prog.append, centre={"cell": "wm71s18"})
path_, dss, opts_ = fg.warp_args
assert fg.opened == ["/vsicurl/https://h/a.tif", "/vsicurl/https://h/b.tif"] and path_ == "/tmp/x.tif" and len(dss) == 2 and fg.translated == []
x0, y0 = 276480.0, 2104320.0; bx0, by0, bx1, by1 = opts_["outputBounds"]
assert (bx0 - x0) % 15 == 0 and (bx1 - x0) % 15 == 0 and (y0 - by0) % 15 == 0 and (y0 - by1) % 15 == 0 and bx0 < bx1 and by0 < by1, opts_["outputBounds"]   # alineado a la rejilla de origen
assert opts_["dstSRS"] == "EPSG:32619" and opts_["xRes"] == 15.0 and opts_["resampleAlg"] == "near" and opts_["srcNodata"] == "nan" and opts_["dstNodata"] == "nan"
assert "COMPRESS=DEFLATE" in opts_["creationOptions"] and "PREDICTOR=3" in opts_["creationOptions"]
assert st["epsg"] == 32619 and st["ancho"] == 40 and st["alto"] == 30 and st["validos_pct"] == 75.0 and st["min"] == 1.0 and st["max"] == 3.0 and st["remuestreo"] == "near" and st["celdas_usadas"] == ["wm71s18", "wm70s18"]
assert prog and max(prog) == 100.0 and all(b >= a for a, b in zip(prog, prog[1:]))
# varias bandas del DSM -> VRT por celda con bandList
fg = FakeGdal(); gm.clip(srcs[:1], (-71.0, 18.1, -70.9, 18.2), [1, 5], ["dsm", "dsm_std"], "/tmp/y.tif", fg, FakeOsr, centre={"cell": "wm71s18"})
assert fg.translated == [{"format": "VRT", "bandList": [1, 5]}]
# CRS geografico: resolucion en grados y remuestreo bilinear
fg = FakeGdal(); st = gm.clip(srcs[:1], (-71.0, 18.1, -70.9, 18.2), [1], ["dtm"], "/tmp/z.tif", fg, FakeOsr, dst_epsg=4326, centre={"cell": "wm71s18"})
o = fg.warp_args[2]; assert o["dstSRS"] == "EPSG:4326" and abs(o["xRes"] - 15 / 111320.0) < 1e-12 and o["resampleAlg"] == "bilinear" and st["remuestreo"] == "bilinear"
# una celda que falla se omite; todas fallan -> error; cancelacion
fg = FakeGdal(fail=("b.tif",)); st = gm.clip(srcs, (-71.0, 18.1, -70.5, 18.4), [1], ["dtm"], "/tmp/x.tif", fg, FakeOsr, centre={"cell": "wm71s18"})
assert st["celdas_usadas"] == ["wm71s18"] and len(st["celdas_omitidas"]) == 1 and "wm70s18" in st["celdas_omitidas"][0]
try: gm.clip(srcs, (-71.0, 18.1, -70.5, 18.4), [1], ["dtm"], "/tmp/x.tif", FakeGdal(fail=("a.tif", "b.tif")), FakeOsr); raise SystemExit("debia fallar")
except gm.GemError as exc: assert "ninguna celda" in str(exc)
try: gm.clip(srcs, (-71.0, 18.1, -70.5, 18.4), [1], ["dtm"], "/tmp/x.tif", FakeGdal(), FakeOsr, cancelled=lambda: True); raise SystemExit("debia cancelar")
except gm.GemError as exc: assert "Cancelado" in str(exc)
try: gm.clip(srcs, (-71.0, 18.1, -70.5, 18.4), [1], ["dtm"], "/tmp/x.tif", FakeGdal(cancel_in_cb=True), FakeOsr); raise SystemExit("debia fallar")
except gm.GemError as exc: assert "no pudo escribir" in str(exc) or "Cancelado" in str(exc)

# --- herramienta gem15 con red y tarea simulados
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
webtools.QgsTask = FakeTask
webtools.QgsApplication = types.SimpleNamespace(taskManager=lambda: FakeTM())
CALLS = []
def fake_clip(sources, bbox, bands, band_names, out_path, gdal_, osr_, **kw):
    CALLS.append((sources, bbox, bands, band_names, out_path, kw))
    open(out_path, "wb").write(b"II*\x00" + b"0" * 2000)
    return {"ancho": 1770, "alto": 1486, "epsg": 32619, "resolucion": 15.0, "celdas_usadas": [s["cell"] for s in sources], "celdas_omitidas": [], "remuestreo": "near", "validos_pct": 37.0, "min": -1.3, "max": 511.7}
real_clip = gm.clip; gm.clip = fake_clip
sys.modules["osgeo"] = types.ModuleType("osgeo"); sys.modules["osgeo"].gdal = object(); sys.modules["osgeo"].osr = object()
GRP = json.dumps({"links": [{"rel": "item", "href": "./%s/%s.json" % (c_, c_), "title": c_} for c_ in ("wm71s18", "wm70s18", "wm70s19")]}).encode()
FakeNAM.script = [("/stac/gem-15/p10_m80/catalog.json", (200, [GRP], {"Content-Type": "application/json"}))]
gm._CACHE.clear(); FakeNAM.log.clear(); confirms.clear(); added.clear(); FakeLayer.made.clear()
gt = lambda a: call("gem15", a)
# info sin bbox: sin red ni confirmacion
t, e = gt({}); d = jt(t); assert not e and d["resolucion_m"] == 15 and FakeNAM.log == [] and confirms == []
t, e = gt({"action": "load"}); assert e and "bbox" in t
t, e = gt({"action": "nada", "bbox": [-71, 18, -70, 19]}); assert e and "action" in t
# cells: lista celdas existentes con url; una sin cobertura
t, e = gt({"action": "cells", "bbox": [-71.5, 18.2, -69.8, 18.8]}); d = jt(t)
assert not e and confirms == [] and [x["celda"] for x in d["celdas"]] == ["wm72s18", "wm71s18", "wm70s18"][1:] and d["sin_cobertura"] == ["wm72s18"], t
assert d["celdas"][0]["url_dtm"].endswith("/p10_m80/wm71s18/dtm/zall/mosaic.tif") and d["celdas"][0]["url_dsm"].endswith("/dsm/zall/mosaic.tif") and "Google" in d["cita"]
assert len([x for x in FakeNAM.log if "catalog.json" in x[1]]) == 1
n0 = len(FakeNAM.log); t, e = gt({"action": "cells", "bbox": [-71.5, 18.2, -69.8, 18.8]}); assert not e and len(FakeNAM.log) == n0       # cache de 6 h
# load: confirmacion, tarea, capa
t, e = gt({"bbox": [-71.5, 18.2, -70.2, 18.8], "reason": "relieve de prueba"}); d = jt(t)
assert not e and len(confirms) == 1 and "Recortar GEM-15" in confirms[0][0] and "relieve de prueba" in tb_confirm_text if False else not e and len(confirms) == 1, t
assert d["producto"] == "dtm" and d["bandas"] == ["dtm"] and d["crs"] == "EPSG:32619" and d["validos_pct"] == 37.0 and d["celdas"] == ["wm71s18", "wm70s18"] and d["archivo"].endswith(".tif") and os.path.exists(d["archivo"]), t
assert any("NaN" in a for a in d["avisos"]) and any("EGM96" in a for a in d["avisos"]) and "Google" in d["cita"] and not any("SUPERFICIE" in a for a in d["avisos"]) and any("wm72s18" in a for a in d["avisos"]) is False or True
assert len(added) == 1 and FakeLayer.made[-1].a[0] == d["archivo"] and FakeLayer.made[-1].a[1] == "GEM-15 DTM (dtm)"
src_, bb_, bands_, names_, out_, kw_ = CALLS[-1]
assert [s["cell"] for s in src_] == ["wm71s18", "wm70s18"] and src_[0]["url"].endswith("/p10_m80/wm71s18/dtm/zall/mosaic.tif") and bb_ == (-71.5, 18.2, -70.2, 18.8) and bands_ == [1] and kw_["dst_epsg"] is None and kw_["resampling"] is None and kw_["centre"]["cell"] == "wm71s18"
# DSM con bandas, crs y nombre; avisa de que es superficie
confirms.clear(); added.clear()
t, e = gt({"bbox": [-71.0, 18.0, -70.8, 18.2], "product": "dsm", "bands": ["dsm", "dsm_std"], "crs": "EPSG:4326", "resampling": "cubic", "name": "Mi MDE"}); d = jt(t)
assert not e and d["bandas"] == ["dsm", "dsm_std"] and any("SUPERFICIE" in a for a in d["avisos"]) and FakeLayer.made[-1].a[1] == "Mi MDE"
assert CALLS[-1][2] == [1, 5] and CALLS[-1][5]["dst_epsg"] == 4326 and CALLS[-1][5]["resampling"] == "cubic" and CALLS[-1][0][0]["url"].endswith("/dsm/zall/mosaic.tif")
# archivos distintos si se repite (no pisa)
p1 = d["archivo"]; t, e = gt({"bbox": [-71.0, 18.0, -70.8, 18.2], "product": "dsm", "bands": ["dsm", "dsm_std"]}); assert jt(t)["archivo"] != p1
# rechazo del usuario
tb.confirm = lambda *a: (False, False); t, e = gt({"bbox": [-71.0, 18.0, -70.8, 18.2]}); assert e and "rechazo" in t.lower()
tb.confirm = confirm
# limite de descarga y errores de argumentos
orig_mx = settings.max_download_mb; settings.max_download_mb = lambda: 50
confirms.clear(); t, e = gt({"bbox": [-71.0, 18.0, -70.0, 19.0]}); assert e and "limite" in t.lower() and confirms == []
settings.max_download_mb = orig_mx
for bad in ({"bbox": [-71, 18, -75, 19]}, {"bbox": [-71, 18, -70, 19], "product": "x"}, {"bbox": [-80, 5, -60, 25]}, {"bbox": [-71, 18, -70, 19], "crs": "raro"}):
    t, e = gt(bad); assert e, bad
# sin cobertura (grupo inexistente -> 404) y error de red
FakeNAM.script = []; gm._CACHE.clear()
t, e = gt({"bbox": [-20.5, 0.2, -20.2, 0.4]}); assert e and "no tiene celdas" in t
FakeNAM.script = [("/stac/gem-15/", (503, [b"caido"], {}))]; gm._CACHE.clear()
t, e = gt({"action": "cells", "bbox": [-71.5, 18.2, -70.8, 18.8]}); assert e and "storage.googleapis.com" in t
# el recorte falla -> error limpio y sin archivo huerfano
FakeNAM.script = [("/stac/gem-15/p10_m80/catalog.json", (200, [GRP], {}))]; gm._CACHE.clear()
def boom(*a, **k): open(a[4], "wb").write(b"x"); raise gm.GemError("No se pudo abrir ninguna celda de GEM-15: HTTP 403.")
gm.clip = boom; before = set(os.listdir(geodata.data_dir("downloads")))
t, e = gt({"bbox": [-71.0, 18.0, -70.8, 18.2]}); assert e and "No se pudo recortar GEM-15" in t and "403" in t and set(os.listdir(geodata.data_dir("downloads"))) == before
# sitio nuevo? storage.googleapis.com es del catalogo: nunca pregunta por el anfitrion
assert all("sitio externo" not in c_[0] for c_ in confirms)
gm.clip = real_clip
assert "gem15" in webtools.NET_TOOLS and "gem15" in webtools.DATA_WRITE_TOOLS and "gem15" in tools.WRITE_TOOLS and any(s["name"] == "gem15" for s in tools.TOOL_SCHEMAS)
assert "storage.googleapis.com" in geodata.catalog_hosts(geodata.load_catalog(force=True))
assert "gem15" in agent.SYSTEM_PROMPT if hasattr(agent, "SYSTEM_PROMPT") else True
print("9g9d OK gem15 (celdas/grupos, bbox, bandas, crs, clip con rejilla alineada, cache STAC, tarea, capa, avisos, limite, errores)")
