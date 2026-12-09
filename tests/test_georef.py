import sys, json, math, os, tempfile, types, random
import os as _os; _H = _os.path.dirname(_os.path.abspath(__file__)); sys.path.insert(0, _H); sys.path.insert(0, _os.path.join(_H, "..", "plugin"))
import numpy as np
from PyQt5.QtCore import QCoreApplication, QTimer
app = QCoreApplication([])
sys.modules["processing"] = types.ModuleType("processing")
from qgis_claude_agent import georef as g, settings, tools, webtools, geodata

TMP = tempfile.mkdtemp()
geodata.user_catalog_path = lambda: os.path.join(TMP, "claude_agent", "custom_sources.json")
random.seed(7); np.random.seed(7)
def raises(fn, text, *a, **k):
    try: fn(*a, **k)
    except g.GeorefError as exc:
        assert text.lower() in str(exc).lower(), (text, str(exc)); return
    raise SystemExit("deberia fallar: " + text)

# ---------- 1. coordenadas
pc = g.parse_coord
assert pc(18.5) == 18.5 and pc("18.5") == 18.5 and pc("18,5") == 18.5 and pc("-70.25") == -70.25
assert abs(pc("18°12'30\"N") - 18.208333333) < 1e-8 and abs(pc("70°12'30\"W") + 70.208333333) < 1e-8 and abs(pc("70d12m30sW") + 70.208333333) < 1e-8
assert pc("18.2 N") == 18.2 and pc("S 18.5") == -18.5 and pc("O 70.5") == -70.5 and pc("70.5W") == -70.5 and abs(pc("70°30′W") + 70.5) < 1e-9
assert pc("312 450,5") == 312450.5 and pc("312,450.5") == 312450.5 and pc("312.450,5") == 312450.5 and pc("312450") == 312450.0
raises(pc, "ambigua", "312,450"); raises(pc, "no entiendo", "abc"); raises(pc, "no entiendo", "1 2 3")
raises(pc, "fuera de rango", "91", "lat"); raises(pc, "fuera de rango", "181", "lon"); raises(pc, "Minutos", "18°75'N")
raises(pc, "hemisferio", "18.2N", "lon"); raises(pc, "hemisferio", "70W", "lat"); raises(pc, "no valida", True); raises(pc, "vacia", "  ")
raises(pc, "no finita", float("nan"))
assert g.utm_epsg(-70.5, 18.2) == 32619 and g.utm_epsg(-69.9, 18.5) == 32619 and g.utm_epsg(-71.5, 18.2) == 32619 and g.utm_epsg(-65, -10) == 32720
print("1 OK coordenadas (decimal, DMS, hemisferios, miles, rangos, UTM)")

# ---------- 2. validacion de puntos
ok_pts = [{"px": 10, "py": 20, "x": 1, "y": 2}, {"px": 100, "py": 20, "x": 11, "y": 2}]
n, geo = g.normalize_gcps(ok_pts, 200, 200); assert [p["nombre"] for p in n] == ["P1", "P2"] and geo is False
n, geo = g.normalize_gcps([[0, 0, 5, 6], [10, 10, 7, 8]]); assert n[1]["x"] == 7 and geo is False
n, geo = g.normalize_gcps([{"nombre": "A", "col": 5, "fila": 6, "lon": "-70°30'W", "lat": "18.2N"}, {"px": 50, "py": 60, "lon": -70.4, "lat": 18.3}]); assert geo and n[0]["nombre"] == "A" and abs(n[0]["x"] + 70.5) < 1e-9
raises(g.normalize_gcps, "gcps", None); raises(g.normalize_gcps, "gcps", []); raises(g.normalize_gcps, "4 valores", [[1, 2, 3]])
raises(g.normalize_gcps, "px y py", [{"x": 1, "y": 2}]); raises(g.normalize_gcps, "necesita (x, y)", [{"px": 1, "py": 2}])
raises(g.normalize_gcps, "fuera de la imagen", [{"px": 500, "py": 2, "x": 1, "y": 2}], 200, 200)
raises(g.normalize_gcps, "mismo pixel", [{"px": 1, "py": 2, "x": 1, "y": 2}, {"px": 1, "py": 2, "x": 3, "y": 4}])
raises(g.normalize_gcps, "mismas coordenadas", [{"px": 1, "py": 2, "x": 1, "y": 2}, {"px": 5, "py": 2, "x": 1, "y": 2}])
raises(g.normalize_gcps, "mezcles", [{"px": 1, "py": 2, "x": 1, "y": 2}, {"px": 5, "py": 2, "lon": 1, "lat": 2}])
raises(g.normalize_gcps, "latitud fuera", [{"px": 1, "py": 2, "lon": -70, "lat": 95}]); raises(g.normalize_gcps, "numeros", [{"px": "a", "py": 2, "x": 1, "y": 2}])
raises(g.normalize_gcps, "maximo", [{"px": i, "py": i, "x": i, "y": i} for i in range(g.MAX_GCPS + 1)])
assert g.canonical_method("Similitud") == "helmert" and g.canonical_method("") == "auto" and g.canonical_method(None) == "auto" and g.canonical_method("POLY2") == "poly2"
raises(g.canonical_method, "desconocido", "magia")
print("2 OK validacion de puntos y metodos")

# ---------- 3. ajuste con datos sinteticos
W, H = 4000, 3000
th, sc = math.radians(7), 2.5
def truth(c, r): return 312000 + sc * (math.cos(th) * c + math.sin(th) * r), 2020000 + sc * (math.sin(th) * c - math.cos(th) * r)
PIX = [(100, 100), (3900, 120), (3850, 2900), (150, 2850), (2000, 1500), (1000, 700), (3000, 2200)]
def mk(noise=0.0, bad=None, pts=PIX, f=truth):
    out = []
    for i, (c, r) in enumerate(pts):
        x, y = f(c, r)
        x += np.random.normal(0, noise) if noise else 0; y += np.random.normal(0, noise) if noise else 0
        if bad == i: x += 60
        out.append({"nombre": "P%d" % (i + 1), "px": c, "py": r, "x": x, "y": y})
    return out
for meth in ("helmert", "afin", "poly2", "poly3", "tps"):
    rep, model, ch = g.evaluate(meth, mk(0.0, pts=PIX + [(500, 2500), (3500, 600), (2500, 300), (700, 1800), (3300, 1500)]), W, H)
    assert ch == meth and rep["rmse_m"] < 1e-5, (meth, rep["rmse_m"])             # sin ruido: ajuste exacto
    xs, ys = model.predict([777.0], [1234.0]); tx, ty = truth(777, 1234); assert abs(xs[0] - tx) < 1e-4 and abs(ys[0] - ty) < 1e-4, meth
rep, model, ch = g.evaluate("afin", mk(0.5), W, H)
assert abs(rep["giro_grados"] - 7.0) < 0.05 and abs(rep["tamano_pixel_m"] - 2.5) < 0.01 and rep["rmse_m"] < 1.5 and rep["validacion_cruzada"]["rmse_m"] < 3 and rep["calidad"].startswith("excelente")
assert rep["rmse_px"] == round(rep["rmse_m"] / rep["tamano_pixel_m"], 3) and len(rep["residuos"]) == 7 and all(r["error_validacion_m"] is not None for r in rep["residuos"])
# un punto mal puesto 60 m: la validacion cruzada lo senala
rep, _, ch = g.evaluate("afin", mk(0.3, bad=4), W, H)
assert [s["punto"] for s in rep["sospechosos"]] == ["P5"] and rep["sospechosos"][0]["error_validacion_m"] > 40 and any("P5" in a for a in rep["avisos"])
# con solo el minimo: avisa de que no hay comprobacion
rep, _, _ = g.evaluate("afin", mk(0)[:3], W, H); assert any("exacto" in a for a in rep["avisos"]) and rep["validacion_cruzada"] == "no disponible (faltan puntos)"
rep, _, _ = g.evaluate("helmert", mk(0)[:2], W, H); assert any("exacto" in a for a in rep["avisos"])
# tps: error 0 pero lo avisa; la validacion cruzada si existe
rep, _, _ = g.evaluate("tps", mk(0.5), W, H); assert rep["rmse_m"] < 1e-6 and any("spline" in a.lower() and "0" in a for a in rep["avisos"]) and rep["validacion_cruzada"]["rmse_m"] > 0
# coordenadas intercambiadas (x<->y): orientacion invertida
rep, _, _ = g.evaluate("afin", [dict(p, x=p["y"], y=p["x"]) for p in mk(0)], W, H); assert any("invertida" in a for a in rep["avisos"])
# puntos concentrados en un rincon
rep, _, _ = g.evaluate("afin", mk(0.2, pts=[(100, 100), (400, 150), (200, 500), (450, 480), (300, 300)]), W, H); assert any("cubren solo" in a for a in rep["avisos"])
# degenerados
raises(g.evaluate, "alineados", "afin", [{"nombre": "a", "px": 0, "py": 0, "x": 0, "y": 0}, {"nombre": "b", "px": 10, "py": 10, "x": 5, "y": 5}, {"nombre": "c", "px": 20, "py": 20, "x": 10, "y": 10}], 100, 100)
raises(g.evaluate, "al menos 2", "auto", mk(0)[:1], W, H); raises(g.evaluate, "necesita al menos 6", "poly2", mk(0)[:5], W, H); raises(g.evaluate, "necesita al menos 10", "poly3", mk(0)[:7], W, H)
raises(g.evaluate, "mismo pixel", "helmert", [{"nombre": "a", "px": 5, "py": 5, "x": 0, "y": 0}, {"nombre": "b", "px": 5, "py": 5, "x": 1, "y": 1}], 100, 100)
# deformacion cuadratica del papel: el afin no la corrige, poly2 si; auto elige poly2
def dist(c, r): x, y = truth(c, r); return x + 0.00002 * (c - 2000) ** 2, y
GRID = [(c, r) for c in (50, 1000, 2000, 3000, 3950) for r in (50, 1500, 2950)]
ra, _, _ = g.evaluate("afin", mk(0, pts=GRID, f=dist), W, H); rp, _, _ = g.evaluate("poly2", mk(0, pts=GRID, f=dist), W, H); rau, _, chau = g.evaluate("auto", mk(0, pts=GRID, f=dist), W, H)
assert ra["rmse_m"] > 10 and rp["rmse_m"] < 1e-4 and chau == "poly2" and set(rau["comparacion_metodos"]) >= {"helmert", "afin", "poly2"}
# auto: con datos de similitud pura elige el metodo mas simple; con 2 puntos, similitud; con 3, tambien (afin seria exacto)
assert g.evaluate("auto", mk(0.4), W, H)[2] == "helmert" and g.evaluate("auto", mk(0)[:2], W, H)[2] == "helmert" and g.evaluate("auto", mk(0)[:3], W, H)[2] == "helmert"
# datos exactos (sin ruido): empates numericos no empujan a un metodo mas complejo
for _ in range(5): assert g.evaluate("auto", mk(0.0, pts=PIX + [(500, 2500), (3500, 600)]), W, H)[2] == "helmert"
# la escala distinta en X e Y la absorbe el afin pero se nota en la similitud
def aniso(c, r): return 312000 + 2.0 * c, 2020000 - 3.0 * r
rh, _, _ = g.evaluate("helmert", mk(0, f=aniso), W, H); rf, _, _ = g.evaluate("afin", mk(0, f=aniso), W, H); assert rh["rmse_m"] > 100 and rf["rmse_m"] < 1e-4 and g.evaluate("auto", mk(0, f=aniso), W, H)[2] == "afin"
# numeros UTM grandes no pierden precision (centrado y escalado)
rep, model, _ = g.evaluate("poly3", mk(0, pts=GRID + [(500, 500), (3500, 2500), (1500, 2000)]), W, H); assert rep["rmse_m"] < 1e-4
print("3 OK ajuste: exacto sin ruido, ruido, punto mal puesto, avisos, degenerados, deformacion, auto, anisotropia")

# ---------- 4. plan (argumentos -> ajuste) con CRS simulado
class Ctx:
    def __init__(self, w=W, h=H): self.w, self.h = w, h
    def resolve_image(self, ref):
        if not ref: raise g.GeorefError("Indica 'image'")
        if str(ref).startswith("http"): raise g.GeorefError("Solo archivos locales")
        return {"path": "/tmp/mapa.jpg", "width": self.w, "height": self.h, "name": "mapa"}
    def crs(self, t):
        t = t.upper()
        if t == "EPSG:4326": return {"srs": t, "geographic": True, "meters": False}
        if t.startswith("EPSG:326"): return {"srs": t, "geographic": False, "meters": True}
        if t == "EPSG:2236": return {"srs": t, "geographic": False, "meters": False}      # pies
        raise g.GeorefError("CRS no valido: " + t)
    def transform(self, xs, ys, src, dst):
        # UTM -> lon/lat y viceversa de juguete (lineal en la zona 19N, suficiente para probar el flujo)
        if src == "EPSG:4326" and dst.startswith("EPSG:326"): return [500000 + (x + 69) * 100000 for x in xs], [y * 110000 for y in ys]
        if dst == "EPSG:4326": return [(x - 500000) / 100000 - 69 for x in xs], [y / 110000 for y in ys]
        return [x * 0.3048 for x in xs], [y * 0.3048 for y in ys]
CT = Ctx()
base = {"image": "/tmp/mapa.jpg", "gcps": mk(0.3), "crs": "EPSG:32619"}
pl = g.plan(base, CT); assert pl["method"] == "helmert" and pl["fit_srs"] == "EPSG:32619" and pl["target_srs"] == "EPSG:32619" and pl["size"] == (W, H) and any("automaticamente" in n for n in pl["notas"])
pl = g.plan(dict(base, method="afin", target_crs="EPSG:4326"), CT); assert pl["method"] == "afin" and pl["target_srs"] == "EPSG:4326" and pl["fit_srs"] == "EPSG:32619"
pl = g.plan(dict(base, omitir=["p5", "P6"], method="afin"), CT); assert len(pl["gcps"]) == 5 and pl["report"]["puntos"] == 5 and any("omitidos" in n for n in pl["notas"])
pl = g.plan(dict(base, omitir="P1, P2", method="afin"), CT); assert len(pl["gcps"]) == 5
raises(g.plan, "no coincide", dict(base, omitir=["P99"]), CT); raises(g.plan, "no lo adivino", {"image": "a", "gcps": mk(0)}, CT)
raises(g.plan, "no valido", dict(base, crs="EPSG:9"), CT); raises(g.plan, "Solo archivos locales", dict(base, image="http://x/y.jpg"), CT); raises(g.plan, "Indica 'image'", dict(base, image=""), CT)
raises(g.plan, "no es geografico", {"image": "a", "gcps": [{"px": 1, "py": 2, "lon": 1, "lat": 2}, {"px": 9, "py": 9, "lon": 2, "lat": 3}], "crs": "EPSG:32619"}, CT)
raises(g.plan, "fuera de la imagen", dict(base, gcps=[{"px": 99999, "py": 2, "x": 1, "y": 2}, {"px": 9, "py": 9, "x": 5, "y": 5}]), CT)
# lat/lon -> se ajusta en UTM (metros)
lonlat = [{"nombre": "N%d" % i, "px": c, "py": r, "lon": -70.0 + c * 0.00003, "lat": 18.5 - r * 0.00003} for i, (c, r) in enumerate([(100, 100), (3900, 100), (3900, 2900), (100, 2900), (2000, 1500)])]
pl = g.plan({"image": "x", "gcps": lonlat}, CT); assert pl["fit_srs"] == "EPSG:32619" and any("metros" in n for n in pl["notas"]) and pl["report"]["tamano_pixel_m"] is not None
assert abs(pl["gcps"][0]["x"] - (500000 + (-70.0 + 100 * 0.00003 + 69) * 100000)) < 1e-6
pl = g.plan({"image": "x", "gcps": [{"nombre": "a", "px": 1, "py": 1, "x": "70°W", "y": "18°N"}, {"nombre": "b", "px": 90, "py": 90, "x": "69°30'W", "y": "18°30'N"}, {"nombre": "c", "px": 90, "py": 1, "x": "69.5W", "y": "18N"}], "crs": "EPSG:4326", "method": "afin"}, CT)
assert pl["gcps"][0]["x"] > 100000 and pl["fit_srs"] == "EPSG:32619"
pl = g.plan({"image": "x", "gcps": mk(0.2), "crs": "EPSG:2236"}, CT); assert pl["fit_srs"].startswith("EPSG:326") and any("EPSG:326" in n for n in pl["notas"])      # CRS no metrico -> UTM
assert g.default_output("/a/b/Mi Mapa (1).jpg", "/out", lambda p: False) == os.path.join("/out", "Mi_Mapa_1_georef.tif")
seen = {os.path.join("/out", "x_georef.tif"), os.path.join("/out", "x_georef_2.tif")}; assert g.default_output("/q/x.png", "/out", lambda p: p in seen) == os.path.join("/out", "x_georef_3.tif")
print("4 OK plan: CRS, lat/lon->UTM, omitir, errores")

# ---------- 5. GDAL simulado: que operaciones se piden
class FakeBand:
    def __init__(self, pal): self.pal = pal
    def GetColorTable(self): return object() if self.pal else None
class FakeOut:
    def __init__(self, w, h, res): self.w, self.h, self.res = w, h, res
    RasterXSize = property(lambda s: s.w); RasterYSize = property(lambda s: s.h)
    def GetGeoTransform(self): return (0, self.res, 0, 0, 0, -self.res)
class FakeGdal:
    def __init__(self, w=4000, h=3000, palette=False, cancel=False): self.w, self.h, self.pal, self.cancel, self.log, self.unlinked = w, h, palette, cancel, [], []
    def UseExceptions(self): pass
    def Open(self, p): return types.SimpleNamespace(RasterXSize=self.w, RasterYSize=self.h, GetRasterBand=lambda i: FakeBand(self.pal))
    def GCP(self, x, y, z, px, py): return (x, y, z, px, py)
    def Translate(self, dest, ds, **kw):
        self.log.append(("Translate", dest, kw))
        if "callback" in kw: kw["callback"](1.0, "", None)
        if not dest.startswith("/vsimem/"): open(dest, "wb").write(b"II*\x00")
        return FakeOut(self.w, self.h, 2.5)
    def Warp(self, dest, ds, **kw):
        self.log.append(("Warp", dest, kw))
        if kw["callback"](0.5, "", None) == 0 or self.cancel: return None
        open(dest, "wb").write(b"II*\x00"); return FakeOut(4100, 3100, 2.5)
    def Unlink(self, p): self.unlinked.append(p)
def run_write(meth, pts, **kw):
    rep, model, ch = g.evaluate(meth, pts, W, H); fg = kw.pop("gdal", None) or FakeGdal()
    dest = os.path.join(TMP, "o_%s.tif" % meth); pr = []
    res = g.write_geotiff("/tmp/mapa.jpg", dest, fg, pts, ch, model, kw.pop("fit", "EPSG:32619"), kw.pop("target", "EPSG:32619"), progress=pr.append, **kw)
    return fg, res, pr
# helmert girado -> Translate a VRT con 4 esquinas + Warp orden 1
P1 = mk(0.2); fg, res, pr = run_write("helmert", P1)
ops = [o[0] for o in fg.log]; assert ops == ["Translate", "Warp"] and fg.log[0][1].startswith("/vsimem/") and fg.log[0][2]["outputSRS"] == "EPSG:32619" and len(fg.log[0][2]["GCPs"]) == 4
wk = fg.log[1][2]; assert wk["polynomialOrder"] == 1 and "tps" not in wk and wk["dstSRS"] == "EPSG:32619" and wk["dstAlpha"] is True and wk["resampleAlg"] == "bilinear" and "COMPRESS=DEFLATE" in wk["creationOptions"]
assert fg.unlinked and res["resolucion"] == 2.5 and "remuestreado" in res["modo"] and pr
# las 4 esquinas predichas reproducen el modelo
rep, model, _ = g.evaluate("helmert", P1, W, H); cg = fg.log[0][2]["GCPs"]
for (x, y, z, px, py) in cg:
    mx, my = model.predict([px], [py]); assert abs(mx[0] - x) < 1e-6 and abs(my[0] - y) < 1e-6
# norte-arriba sin giro y mismo CRS -> solo se anade la georreferencia (sin remuestrear)
def north_up(c, r): return 312000 + 2.5 * c, 2020000 - 2.5 * r
fg, res, _ = run_write("afin", mk(0, f=north_up)); assert [o[0] for o in fg.log] == ["Translate"] and "sin remuestreo" in res["modo"]
kw = fg.log[0][2]; assert kw["format"] == "GTiff" and kw["outputSRS"] == "EPSG:32619" and abs(kw["outputBounds"][0] - 312000) < 1e-6 and abs(kw["outputBounds"][1] - 2020000) < 1e-6
assert abs(kw["outputBounds"][2] - (312000 + 2.5 * W)) < 1e-6 and abs(kw["outputBounds"][3] - (2020000 - 2.5 * H)) < 1e-6
# norte-arriba pero CRS distinto -> hay que reproyectar
fg, res, _ = run_write("afin", mk(0, f=north_up), target="EPSG:4326"); assert [o[0] for o in fg.log] == ["Translate", "Warp"] and fg.log[1][2]["dstSRS"] == "EPSG:4326"
# poly2 / poly3 / tps usan los puntos del usuario
G9 = mk(0, pts=GRID + [(500, 500), (3500, 2500), (1500, 2000)], f=dist)
fg, _, _ = run_write("poly2", G9); assert fg.log[1][2]["polynomialOrder"] == 2 and len(fg.log[0][2]["GCPs"]) == len(G9) and fg.log[0][2]["GCPs"][0][3:] == (G9[0]["px"], G9[0]["py"])
fg, _, _ = run_write("poly3", G9); assert fg.log[1][2]["polynomialOrder"] == 3
fg, _, _ = run_write("tps", mk(0.2)); assert fg.log[1][2].get("tps") is True and "polynomialOrder" not in fg.log[1][2]
# paleta -> vecino mas cercano y sin PREDICTOR; imagen enorme; cancelar; error de GDAL
fg, res, _ = run_write("helmert", mk(0.2), gdal=FakeGdal(palette=True)); assert fg.log[1][2]["resampleAlg"] == "near" and not any(c.startswith("PREDICTOR") for c in fg.log[1][2]["creationOptions"]) and any("paleta" in n for n in res["notas"])
raises(run_write, "demasiado grande", "helmert", mk(0.2), gdal=FakeGdal(w=30000, h=20000))
raises(g.write_geotiff, "Cancelado", "/tmp/m.jpg", os.path.join(TMP, "c.tif"), FakeGdal(), mk(0.2), "helmert", g.evaluate("helmert", mk(0.2), W, H)[1], "EPSG:32619", "EPSG:4326", cancelled=lambda: True)
class BoomGdal(FakeGdal):
    def Warp(self, *a, **k): raise RuntimeError("fallo interno de GDAL")
raises(run_write, "georreferenciacion fallo", "helmert", mk(0.2), gdal=BoomGdal())
class NoOpen(FakeGdal):
    def Open(self, p): raise RuntimeError("no se puede abrir")
raises(run_write, "no pudo abrir", "helmert", mk(0.2), gdal=NoOpen())
print("5 OK escritura con GDAL simulado: translate/warp, orden polinomial, tps, paleta, limites, cancelacion, errores")

# ---------- 6. herramienta completa (ToolBox)
class FakeLayer:
    made = []
    def __init__(self, *a, **k): self.a = a; FakeLayer.made.append(self)
    def isValid(self): return True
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
WRITES = []
def fake_write(src, dest, gdal_, gcps, method, model, fit_srs, target_srs, resampling="bilinear", progress=None, cancelled=None):
    WRITES.append(dict(src=src, dest=dest, method=method, fit=fit_srs, target=target_srs, res=resampling, n=len(gcps)))
    open(dest, "wb").write(b"II*\x00" + b"0" * 500)
    return {"ancho": 4000, "alto": 3000, "resolucion": 2.5, "modo": "remuestreado", "notas": []}
g_real_write = g.write_geotiff; g.write_geotiff = fake_write
webtools.QgsRasterLayer = FakeLayer; webtools.QgsTask = FakeTask
webtools.QgsApplication = types.SimpleNamespace(taskManager=lambda: FakeTM())
added = []; webtools.add_result_layer = lambda l: added.append(l) or l; webtools._layer_summary = lambda l: {"name": l.a[1], "type": "raster"}
sys.modules["osgeo"] = types.ModuleType("osgeo"); sys.modules["osgeo"].gdal = object()
settings.set_option("read_only", False); settings.set_option("network_tools", False)       # funciona aunque la red este desactivada
confirms = []
def confirm(title, summary, detail, remember): confirms.append((title, detail)); return True, False
tb = tools.ToolBox(None, confirm); tb._georef_ctx = lambda: Ctx()
def jt(t): return json.loads(t[t.index("{"):t.rindex("}") + 1])
def call(name, args):
    out, err = tb.execute(name, args)
    if isinstance(out, tools.PendingTool):
        res = []; out.on_done(lambda t, e: res.append((t, e)))
        t0 = __import__("time").time()
        while not res and __import__("time").time() - t0 < 6: app.processEvents()
        assert res, "timeout"; return res[0]
    return out, err
assert "georreferenciar" in {s["name"] for s in tb.schemas()} and "georreferenciar" not in webtools.NET_TOOLS and "georreferenciar" in tools.WRITE_TOOLS
args = {"image": "/tmp/mapa.jpg", "gcps": mk(0.3), "crs": "EPSG:32619"}
t, e = call("georreferenciar", args); d = jt(t); assert not e and d["metodo"] == "helmert" and d["crs_puntos"] == "EPSG:32619" and "action='apply'" in d["siguiente"] and WRITES == [] and added == [] and confirms == [], t
assert d["imagen"]["ancho"] == W and d["rmse_m"] < 2 and "validacion_cruzada" in d and len(d["residuos"]) == 7
t, e = call("georreferenciar", dict(args, action="apply", method="afin", name="Mapa Barahona")); d = jt(t)
assert not e and len(WRITES) == 1 and WRITES[0]["method"] == "afin" and WRITES[0]["dest"].endswith("_georef.tif") and os.path.exists(WRITES[0]["dest"]) and confirms == []
assert d["archivo"] == WRITES[0]["dest"] and d["original_intacto"] == "/tmp/mapa.jpg" and added and added[0].a[1] == "Mapa Barahona" and d["capa"]["type"] == "raster" and d["resultado"]["resolucion"] == 2.5
assert os.path.dirname(WRITES[0]["dest"]) == geodata.data_dir("georef")
# segunda ejecucion: no pisa el archivo anterior
t, e = call("georreferenciar", dict(args, action="apply")); assert not e and WRITES[1]["dest"].endswith("_georef_2.tif") and WRITES[1]["dest"] != WRITES[0]["dest"]
# output propio: pide permiso, no sobrescribe, valida extension y carpeta
mine = os.path.join(TMP, "salida.tif"); confirms.clear()
t, e = call("georreferenciar", dict(args, action="apply", output=mine, reason="mapa de Barahona")); assert not e and confirms and confirms[0][1] == mine and os.path.exists(mine)
t, e = call("georreferenciar", dict(args, action="apply", output=mine)); assert e and "Ya existe" in t
t, e = call("georreferenciar", dict(args, action="apply", output=os.path.join(TMP, "x.png"))); assert e and ".tif" in t
t, e = call("georreferenciar", dict(args, action="apply", output=os.path.join(TMP, "nada", "x.tif"))); assert e and "carpeta" in t
t, e = call("georreferenciar", dict(args, action="apply", output=os.path.join(TMP, "mapa.jpg"))); assert e and ".tif" in t
n_w = len(WRITES); tb.confirm = lambda *a: (False, False); t, e = call("georreferenciar", dict(args, action="apply", output=os.path.join(TMP, "otro.tif"))); assert e and "rechazo" in t.lower() and len(WRITES) == n_w; tb.confirm = confirm
# ajuste malo: no escribe sin forzar
badp = mk(0, pts=PIX); badp[0]["x"] += 400; badp[1]["y"] -= 350; badp[2]["x"] -= 300; badp[3]["y"] += 500; badp[4]["x"] += 450
n_w = len(WRITES); t, e = call("georreferenciar", {"image": "x", "gcps": badp, "crs": "EPSG:32619", "method": "afin"}); d = jt(t); assert not e and "error es alto" in d["siguiente"]
t, e = call("georreferenciar", {"image": "x", "gcps": badp, "crs": "EPSG:32619", "method": "afin", "action": "apply"}); assert e and "no se escribio" in t.lower() and len(WRITES) == n_w
t, e = call("georreferenciar", {"image": "x", "gcps": badp, "crs": "EPSG:32619", "method": "afin", "action": "apply", "forzar": True}); assert not e and len(WRITES) == n_w + 1
# errores de entrada
for bad, msg in (({"action": "borrar"}, "action"), ({"resampling": "x"}, "resampling"), ({"crs": ""}, "crs"), ({"image": ""}, "image"), ({"gcps": [{"px": 1}]}, "necesita"), ({"method": "magia"}, "desconocido"), ({"omitir": ["P77"]}, "omitir")):
    t, e = call("georreferenciar", dict(args, **bad)); assert e and msg.lower() in t.lower(), (bad, t)
# solo lectura: bloqueada; fallo del escritor: limpia y avisa
settings.set_option("read_only", True); t, e = call("georreferenciar", args); assert e and "solo lectura" in t.lower(); settings.set_option("read_only", False)
def boom_write(*a, **k): raise g.GeorefError("GDAL no pudo abrir la imagen: x")
g.write_geotiff = boom_write; n_f = len(os.listdir(geodata.data_dir("georef")))
t, e = call("georreferenciar", dict(args, action="apply")); assert e and "No se pudo georreferenciar" in t and "GDAL no pudo abrir" in t and len(os.listdir(geodata.data_dir("georef"))) == n_f
g.write_geotiff = g_real_write
# el contexto real de QGIS: URL rechazada y CRS invalido sin tocar la red
real = webtools._GeorefQgis()
raises(real.resolve_image, "no URL", "https://x.org/a.jpg"); raises(real.resolve_image, "Indica 'image'", "")
assert "georreferenciar" in open(os.path.join(_H, "..", "plugin", "qgis_claude_agent", "agent.py"), encoding="utf-8").read()
print("6 OK herramienta: check/apply, salida por defecto y propia, permiso, no sobrescribe, ajuste malo, solo lectura, errores")
print("ALL PASSED (georreferenciacion)")
