"""NISAR: logica pura, herramienta del complemento con QGIS simulado y lectura real de HDF5 sinteticos por HTTP.

La red de ASF es simulada (servidor local); la lectura por /vsicurl/ es la de GDAL de verdad. Sin h5py/osgeo se salta esa parte:
ejecutalo con un Python que los tenga (p. ej. /usr/bin/python3.12 con python3-gdal, python3-h5py y python3-pyqt5).
"""
import json, os, re, sys, tempfile, threading, time, types
_H = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, _H); sys.path.insert(0, os.path.join(_H, "..", "plugin"))
os.environ["no_proxy"] = os.environ["NO_PROXY"] = "127.0.0.1,localhost"
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse, parse_qs
from PyQt5.QtCore import QCoreApplication
app = QCoreApplication([])
sys.modules["processing"] = types.ModuleType("processing")
from qgis_claude_agent import nisar, nisar_core as nc, settings, tools, webtools, geodata, edl, eeng

TMP = tempfile.mkdtemp()
geodata.user_catalog_path = lambda: os.path.join(TMP, "claude_agent", "custom_sources.json")
E = nc.NisarError
def raises(fn, text, *a, **k):
    try: fn(*a, **k)
    except E as exc: assert text.lower() in str(exc).lower(), (text, str(exc)); return
    raise AssertionError("no lanzo error: " + text)

# ---------- 1. funciones puras y arreglos de ASF
ZONA = [-70.3, 19.0, -70.2, 19.1]
q = parse_qs(urlparse(nc.url_busqueda(nc.params_busqueda("ambos", ZONA, "2026-12-01", "2026-12-31", "validado"))).query)
assert q["dataset"] == ["NISAR"] and q["processingLevel"] == ["SME2,GCOV"] and q["bbox"] == ["-70.300000,19.000000,-70.200000,19.100000"] and q["dataMaturity"] == ["VALIDATED"] and q["output"] == ["geojson"]
# con una escena concreta, ASF responde HTTP 400 si ademas se pide maxResults
q = parse_qs(urlparse(nc.url_busqueda(nc.params_busqueda("humedad", ZONA, maximo=500, escena="NISAR_L3_PR_SME2_039_083_D_079_4005_DHDH_A_20261228T231700"))).query)
assert "maxResults" not in q and "bbox" not in q and q["granule_list"][0].startswith("NISAR_L3_")
assert parse_qs(urlparse(nc.url_busqueda(nc.params_busqueda("humedad", ZONA, maximo=900))).query)["maxResults"] == ["500"]
raises(nc.caja, "zona", [1, 2, 3]); raises(nc.fecha, "aaaa-mm-dd", "ayer"); raises(nc.producto, "producto", "ndvi")

def feature(nivel, fecha, coleccion, mb, orbita="001", cubre=True, proceso="2026-12-29T00:00:00Z", contador="001"):
    nombre = "NISAR_L%s_PR_%s_%s_021_A_078_2000_SHNA_A_%sT100000_%sT100035_P05000_N_F_J_%s" % (
        "3" if nivel == "SME2" else "2", nivel, orbita, fecha.replace("-", ""), fecha.replace("-", ""), contador)
    o, s, e, n = (-71.0, 18.5, -69.5, 19.6) if cubre else (-70.25, 19.0, -69.5, 19.6)
    url = "https://nisar.asf.earthdatacloud.nasa.gov/NISAR/%s/%s/%s.h5" % (coleccion, nombre, nombre)
    return {"type": "Feature", "geometry": {"type": "Polygon", "coordinates": [[[o, s], [e, s], [e, n], [o, n], [o, s]]]},
            "properties": {"sceneName": nombre, "fileName": nombre + ".h5", "url": url, "collectionName": coleccion, "processingLevel": nivel, "platform": "NISAR",
                           "startTime": fecha + "T10:00:00Z", "bytes": {nombre + ".h5": {"bytes": int(mb * 1e6), "format": "HDF5"}, nombre + ".iso.xml": {"bytes": 10}},
                           "flightDirection": "ASCENDING", "pathNumber": 1, "frameNumber": 78, "processingDate": proceso, "mainBandPolarization": ["HH", "HV"], "frameCoverage": "Full"}}

SME = feature("SME2", "2026-12-22", "NISAR_L3_SME2_PROVISIONAL_V1", 60)
GCOV = feature("GCOV", "2026-12-16", "NISAR_L2_GCOV_V1", 2500)
url_sme = SME["properties"]["url"]
assert nc.es_url_datos(url_sme) and not nc.es_url_datos("https://evil.com/x.h5") and not nc.es_url_datos("http://nisar.asf.earthdatacloud.nasa.gov/x.h5")
assert geodata.asf_is_download_url(url_sme) and geodata.asf_is_download_url("https://datapool.asf.alaska.edu/x.zip")
assert not geodata.asf_is_download_url("https://asf.earthdatacloud.nasa.gov.evil.com/x.h5")
fila = geodata.asf_scene_rows([SME])
assert fila[0]["bytes"] == 60_000_000, fila
assert set(nisar.SCHEMA["input_schema"]["properties"]["action"]["enum"]) == {"buscar", "humedad", "retrodispersion", "ver", "info"}
assert "nisar" in webtools.NET_TOOLS and "nisar" in tools.WRITE_TOOLS
ent = [e for e in geodata.load_catalog(force=True) if e["id"] == "asf"]
hosts = geodata.catalog_hosts(ent)
assert {"api.daac.asf.alaska.edu", "nisar.asf.earthdatacloud.nasa.gov", "gibs.earthdata.nasa.gov"} <= set(hosts), hosts

# preset de Earth Engine: coleccion correcta, mascara de calidad y banda por defecto
p = eeng.resolve_source({"fuente": "nisar_humedad"})
assert p["ids"] == ["NASA/NISAR/L3_SME2"] and p["mascara"] == "nisar_sme2" and p["bandas_def"] == ["soilMoisture"]
from unittest.mock import MagicMock
fake_ee, img = MagicMock(), MagicMock(name="img")
fake_ee.Image.return_value = img
eeng._prep_function(fake_ee, p, None, None)("x")
img.select.assert_any_call("qualityFlag"); img.select.return_value.bitwiseAnd.assert_called_with(1); assert img.updateMask.called
assert nc.CITA and "PROVISIONAL" in nc.AVISO_SME2.upper()
print("1 OK parametros, lista de escenas, anfitriones, catalogo, preset de Earth Engine")

try:
    import h5py  # noqa: F401
    from osgeo import gdal, osr
    import nisar_sintetico as sintetico
except ImportError as exc:
    print("2 SALTADA (falta %s): ejecutalo con un Python que tenga h5py y osgeo" % exc.name)
    print("ALL PASSED (nisar, parte pura)")
    sys.exit(0)
gdal.UseExceptions()

# ---------- 2. herramienta completa con HDF5 sinteticos servidos por HTTP
DATOS = os.path.join(TMP, "datos"); os.makedirs(DATOS)
xs_s, ys_s, sm, calidad = sintetico.sme2(os.path.join(DATOS, "sme2.h5"))
xs_g, ys_g, hh, hv, mask = sintetico.gcov(os.path.join(DATOS, "gcov.h5"))
BBOX_S = sintetico.centro_wgs84(osr, xs_s, ys_s, 6933, 0.04)
BBOX_G = sintetico.centro_wgs84(osr, xs_g, ys_g, 32619, 0.04)
VISTO = []

class H(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    def log_message(self, *a): pass
    def do_GET(self, cuerpo=True):
        VISTO.append((self.path, self.headers.get("Authorization"), self.headers.get("Range")))
        ruta = os.path.join(DATOS, os.path.basename(self.path.split("?")[0]))
        if not os.path.isfile(ruta):
            self.send_response(404); self.send_header("Content-Length", "0"); self.end_headers(); return
        total = os.path.getsize(ruta); ini, fin, cod = 0, total - 1, 200
        m = re.match(r"bytes=(\d+)-(\d*)", self.headers.get("Range") or "")
        if m: ini, fin, cod = int(m.group(1)), min(int(m.group(2) or total - 1), total - 1), 206
        self.send_response(cod); self.send_header("Content-Length", str(fin - ini + 1)); self.send_header("Accept-Ranges", "bytes")
        if cod == 206: self.send_header("Content-Range", "bytes %d-%d/%d" % (ini, fin, total))
        self.end_headers()
        if cuerpo:
            with open(ruta, "rb") as fh: fh.seek(ini); self.wfile.write(fh.read(fin - ini + 1))
    def do_HEAD(self): self.do_GET(False)

class S(ThreadingHTTPServer):
    daemon_threads = True
    def handle_error(self, *a): pass        # GDAL corta conexiones antes de tiempo
srv = S(("127.0.0.1", 0), H); threading.Thread(target=srv.serve_forever, daemon=True).start()
BASE = "http://127.0.0.1:%d" % srv.server_address[1]

# QGIS simulado: tareas sincronas y capas de mentira
class FakeTask:
    def __init__(self, fn, done): self.fn, self.done = fn, done
    def setProgress(self, v): pass
    def isCanceled(self): return False
    def cancel(self): pass
    @staticmethod
    def fromFunction(nombre, fn, on_finished=None): return FakeTask(fn, on_finished)
    def run(self):
        try: valor = self.fn(self)
        except Exception as exc: self.done(exc); return
        self.done(None, valor)
nisar.QgsTask = FakeTask
nisar.QgsApplication = types.SimpleNamespace(taskManager=lambda: types.SimpleNamespace(addTask=lambda t: t.run()))
class FakeLayer:
    def __init__(self, src, name="x", prov="gdal"): self.src, self._name, self.prov, self.renderer = src, name, prov, None
    def isValid(self): return True
    def name(self): return self._name
    def setRenderer(self, r): self.renderer = r
    def dataProvider(self): return MagicMock()
nisar.QgsRasterLayer = FakeLayer; nisar.QgsVectorLayer = FakeLayer
added = []; nisar.add_result_layer = lambda l: added.append(l) or l
nisar._layer_summary = lambda l: {"nombre": l.name()}
settings.set_option("read_only", False); settings.set_option("network_tools", True)

FEATURES = {"SME2": [SME], "GCOV": [GCOV]}
CALLS = []
def fake_request(self, pending, state, url, on_ok, label="", secret=None, **kw):
    CALLS.append(url)
    niveles = parse_qs(urlparse(url).query).get("processingLevel", [""])[0].split(",")
    body = {"type": "FeatureCollection", "features": [f for n in niveles for f in FEATURES.get(n, [])]}
    self._guard(pending, lambda: on_ok(types.SimpleNamespace(ok=True, text=lambda: json.dumps(body))))
tools.ToolBox._request = fake_request
FIRMAS = []
def fake_firmada(url, token, abrir=None, timeout=60):
    FIRMAS.append((url, token))
    if token != "TOKEN-BUENO": raise E("Earthdata no acepto la sesion (token %s)" % token)
    return BASE + ("/sme2.h5" if "_SME2_" in url else "/gcov.h5") + "?Signature=SECRETO"
nc.url_firmada = fake_firmada
confirms, respuesta = [], [True]
tb = tools.ToolBox(None, lambda t, s, d, r: (confirms.append((t, s, d)) or respuesta[0], False))
TOKEN = [""]
settings.get_source_token = lambda sid: TOKEN[0]
logins = []
tb.ask_login = lambda titulo, motivo: logins.append(motivo) and None

def call(args):
    out, err = tb.execute("nisar", args)
    if isinstance(out, tools.PendingTool):
        res = []; out.on_done(lambda t, e: res.append((t, e))); t0 = time.time()
        while not res and time.time() - t0 < 60: app.processEvents()
        assert res, "timeout"; return res[0]
    return out, err
def jt(t): return json.loads(t[t.index("{"):t.rindex("}") + 1])

t, e = call({"action": "info"}); assert not e and "sin iniciar" in t
t, e = call({"action": "buscar"}); assert e and "bbox" in t and not CALLS
t, e = call({"action": "buscar", "bbox": BBOX_S}); d = jt(t)
assert not e, t
assert d["escenas"] == 2 and d["fechas_recientes"] == ["2026-12-22", "2026-12-16"] and "aviso" in d and "Datos externos" in t
assert added[-1].name() == "NISAR huellas" and not confirms and not FIRMAS

# sin sesion: pide las credenciales en su propio cuadro y, si se cancela, no descarga
t, e = call({"action": "humedad", "bbox": BBOX_S}); assert e and "cancel" in t.lower() and logins and len(confirms) == 1 and not FIRMAS, t
# rechazo de la confirmacion
respuesta[0] = False; n = len(logins)
t, e = call({"action": "humedad", "bbox": BBOX_S}); assert e and "rechazo" in t and len(logins) == n and not FIRMAS
respuesta[0] = True
# token malo: error sin el token y sin archivo a medias
TOKEN[0] = "TOKEN-MALO"
antes = set(os.listdir(geodata.data_dir("nisar")))
t, e = call({"action": "humedad", "bbox": BBOX_S}); assert e and "No se pudo leer NISAR" in t and "TOKEN-MALO" not in t, t
assert set(os.listdir(geodata.data_dir("nisar"))) == antes

# humedad
TOKEN[0] = "TOKEN-BUENO"; added.clear(); VISTO.clear()
t, e = call({"action": "humedad", "bbox": BBOX_S}); d = jt(t)
assert not e, t
assert d["fecha"] == "2026-12-22" and d["crs"] == "EPSG:6933" and d["madurez"] == "provisional" and "SECRETO" not in t and "TOKEN" not in t
assert d["capa"]["nombre"] == "NISAR humedad 2026-12-22" and added[-1].renderer is not None and any("provisional" in a.lower() for a in d["avisos"])
assert confirms[-1][2] == url_sme, "se confirma con la URL sin firmar"
ds = gdal.Open(d["archivo"]); assert ds.RasterCount == 2 and ds.GetRasterBand(1).GetNoDataValue() == -9999
a = ds.ReadAsArray()[0]; buenos = a[a != -9999]; assert buenos.size and 0.05 <= buenos.min() and buenos.max() <= 0.45
assert (a == -9999).any(), "las celdas no recomendadas quedan sin dato"
ds = None
assert VISTO and all(v[1] is None for v in VISTO), "el token nunca viaja a la URL firmada"
t, e = call({"action": "humedad", "bbox": BBOX_S, "incluir_no_recomendados": True, "name": "Humedad todo"}); d = jt(t)
assert not e and d["capa"]["nombre"] == "Humedad todo"
ds = gdal.Open(d["archivo"]); assert (ds.ReadAsArray()[0] != -9999).sum() > buenos.size; ds = None

# retrodispersion
t, e = call({"action": "retrodispersion", "bbox": BBOX_G}); d = jt(t)
assert not e, t
assert d["crs"] == "EPSG:32619" and d["madurez"] == "validado"
ds = gdal.Open(d["archivo"]); assert ds.RasterCount == 3 and ds.GetRasterBand(1).GetDescription() == "HH_dB"; assert added[-1].renderer is not None; ds = None
t, e = call({"action": "retrodispersion", "bbox": BBOX_G, "resolucion": 100, "polarizaciones": ["HH"], "unidades": "lineal"}); d = jt(t)
assert not e, t
assert d["resolucion_m"] == 100
# errores de la herramienta
t, e = call({"action": "retrodispersion", "bbox": BBOX_G, "escena": SME["properties"]["sceneName"]}); assert e and "no es del producto" in t
FEATURES["GCOV"] = []; t, e = call({"action": "retrodispersion", "bbox": BBOX_G}); assert e and "no tiene escenas" in t; FEATURES["GCOV"] = [GCOV]
t, e = call({"action": "humedad", "bbox": [-60.0, 10.0, -59.9, 10.1]}); assert e, t

# ver: capas XYZ de GIBS sin cuenta ni confirmacion
TOKEN[0] = ""; added.clear(); n = len(confirms)
nc.gibs_hay_datos = lambda dia, bbox: dia == "2026-12-22"
t, e = call({"action": "ver", "fechas": ["2026-12-22", "2026-12-16"], "bbox": BBOX_S}); d = jt(t)
assert not e and d["capas"] == ["NISAR GIBS 2026-12-22"] and d["sin_imagen"] == ["2026-12-16"] and len(confirms) == n, t
assert added[-1].prov == "wms" and "{z}/{y}/{x}" in added[-1].src and "2026-12-22" in added[-1].src
t, e = call({"action": "ver", "fecha": "2026-12-16"}); d = jt(t); assert not e and d["capas"] == ["NISAR GIBS 2026-12-16"]
nc.gibs_hay_datos = lambda dia, bbox: False
t, e = call({"action": "ver", "bbox": BBOX_S}); assert not e and "no tiene imagen" in t
srv.shutdown()
print("2 OK herramienta: buscar, confirmacion, sesion, humedad, radar, vista GIBS, errores, sin token en mensajes")
print("ALL PASSED (nisar)")
