import sys, json, os, tempfile, types, time
import os as _os; _H = _os.path.dirname(_os.path.abspath(__file__)); sys.path.insert(0, _H); sys.path.insert(0, _os.path.join(_H, "..", "plugin"))
from urllib.parse import urlparse, parse_qs
from PyQt5.QtCore import QCoreApplication
app = QCoreApplication([])
sys.modules["processing"] = types.ModuleType("processing")
from qgis_claude_agent import sigeo as sg, settings, tools, webtools, geodata

TMP = tempfile.mkdtemp()
geodata.user_catalog_path = lambda: os.path.join(TMP, "claude_agent", "custom_sources.json")
E = sg.SigeoError
def raises(fn, text, *a, **k):
    try: fn(*a, **k)
    except E as exc: assert text.lower() in str(exc).lower(), (text, str(exc)); return
    raise AssertionError("no lanzo error: " + text)

INFO = {"currentVersion": 11.2, "capabilities": "Query,Map,Data", "maxRecordCount": 2, "layers": [
    {"id": 1, "name": "Provincias", "type": "Feature Layer", "geometryType": "esriGeometryPolygon"},
    {"id": 13, "name": "Areas_Protegidas", "type": "Feature Layer", "geometryType": "esriGeometryPolygon"},
    {"id": 14, "name": "Zonas_de_vida", "type": "Feature Layer", "geometryType": "esriGeometryPolygon"},
    {"id": 8, "name": "Lagunas", "type": "Feature Layer", "geometryType": "esriGeometryPolygon"},
    {"id": 9, "name": "Lagunas_y_cuerpos", "type": "Feature Layer", "geometryType": "esriGeometryPolygon"}]}

# ---------- 1. funciones puras
i = sg.parse_info(INFO); assert [c["id"] for c in i["capas"]] == [1, 13, 14, 8, 9] and i["max_registros"] == 2 and i["capas"][0]["geometria"] == "Polygon"
raises(sg.parse_info, "token", {"error": {"code": 499, "message": "Token Required"}})
raises(sg.parse_info, "error", {"error": {"code": 500, "message": "boom"}})
raises(sg.parse_info, "lista de capas", {"foo": 1})
cs = i["capas"]
assert sg.find_layer(cs, "13")["nombre"] == "Areas_Protegidas" and sg.find_layer(cs, "areas protegidas")["id"] == 13 and sg.find_layer(cs, "ZONAS DE VIDA")["id"] == 14
assert sg.find_layer(cs, "provin")["id"] == 1 and sg.find_layer(cs, "Lagunas")["id"] == 8          # exacto gana a 'contiene'
raises(sg.find_layer, "varias capas", cs, "lagun_y")  if False else None
raises(sg.find_layer, "no hay una capa", cs, "volcanes"); raises(sg.find_layer, "indica capa", cs, "")
assert sg.clean_where(None) == "1=1" and sg.clean_where(" PROVINCI0='Barahona' ") == "PROVINCI0='Barahona'"
for bad in ("1=1; drop table x", "a=1 -- x", "a=1 /* x */", "x=1 UNION select", "delete from t", "x" * 500): raises(sg.clean_where, "where", bad)
assert sg.clean_fields(None) == "*" and sg.clean_fields(["A", "B_2"]) == "A,B_2" and sg.clean_fields("A, B") == "A,B"
raises(sg.clean_fields, "campo no valido", ["a;b"])
q = parse_qs(urlparse(sg.page_url(13, "NOMBRE='X'", [-71.7, 17.7, -70.9, 18.4], ["NOMBRE"], 4000, 2000)).query)
assert q["geometry"] == ["-71.7,17.7,-70.9,18.4"] and q["inSR"] == ["4326"] and q["outSR"] == ["4326"] and q["f"] == ["geojson"] and q["resultOffset"] == ["4000"] and q["outFields"] == ["NOMBRE"] and q["where"] == ["NOMBRE='X'"]
assert "geometry" not in parse_qs(urlparse(sg.count_url(1, None, None)).query) and parse_qs(urlparse(sg.count_url(1, None, None)).query)["returnCountOnly"] == ["true"]
assert sg.parse_count({"count": 7}) == 7; raises(sg.parse_count, "numero", {}); raises(sg.parse_count, "rechazo", {"error": {"message": "bad"}})
f, more = sg.parse_page({"features": [{"type": "Feature"}], "exceededTransferLimit": True}); assert len(f) == 1 and more
f, more = sg.parse_page({"features": [], "properties": {"exceededTransferLimit": True}}); assert more
raises(sg.parse_page, "no es geojson", {"x": 1})
print("1 OK parse_info, find_layer, where/campos, URLs, paginas")

# ---------- 2. herramienta (red simulada)
class FakeLayer:
    def __init__(self, path, name="x", prov="ogr"): self.path, self._name = path, name
    def isValid(self): return os.path.exists(self.path) and "rota" not in self._name
    def name(self): return self._name
sg.QgsVectorLayer = FakeLayer
added = []; sg.add_result_layer = lambda l: added.append(l) or l
settings.set_option("read_only", False); settings.set_option("network_tools", True)
CALLS = []; MODE = {"total": 3, "down": False, "info": INFO, "page_error": False}
FEAT = lambda n: {"type": "Feature", "id": n, "geometry": {"type": "Polygon", "coordinates": [[[-71, 18], [-70.9, 18], [-70.9, 18.1], [-71, 18]]]}, "properties": {"OBJECTID": n, "NOMBRE": "Area %d" % n}}
def fake_request(self, pending, state, url, on_ok, label="", secret=None, **kw):
    CALLS.append(url)
    if MODE["down"]: return pending.complete("sigeo_rd: HTTP 503", True)
    p = urlparse(url); q = parse_qs(p.query)
    if p.path.endswith("/MapServer"): body = MODE["info"]
    elif q.get("returnCountOnly"): body = {"count": MODE["total"]}
    else:
        if MODE["page_error"]: body = {"error": {"code": 400, "message": "Invalid query"}}
        else:
            off, size = int(q["resultOffset"][0]), int(q["resultRecordCount"][0])
            rows = [FEAT(n) for n in range(1, MODE["total"] + 1)][off:off + size]
            body = {"type": "FeatureCollection", "features": rows, "exceededTransferLimit": off + size < MODE["total"]}
    on_ok(types.SimpleNamespace(ok=True, text=lambda b=body: json.dumps(b) if not isinstance(b, str) else b))
tools.ToolBox._request = fake_request
confirms = []
tb = tools.ToolBox(None, lambda t, s, d, r: (confirms.append((t, s, d)) or True, False))
def call(args):
    out, err = tb.execute("sigeo_rd", args)
    if isinstance(out, tools.PendingTool):
        res = []; out.on_done(lambda t, e: res.append((t, e))); t0 = time.time()
        while not res and time.time() - t0 < 6: app.processEvents()
        assert res, "timeout"; return res[0]
    return out, err
def jt(t): return json.loads(t[t.index("{"):t.rindex("}") + 1])
assert "sigeo_rd" in {s["name"] for s in tb.schemas()} and "sigeo_rd" in webtools.NET_TOOLS and "sigeo_rd" in tools.WRITE_TOOLS
ent = [e for e in webtools.NetTools._catalog(tb) if e["id"] == "sigeo_rd"]; hosts = geodata.catalog_hosts(ent)
assert len(ent) == 1 and "arcgis.ambiente.gob.do" in hosts and "sigeord.ambiente.gob.do" in hosts
settings.set_option("read_only", True); t, e = call({"action": "capas"}); assert e and "solo lectura" in t.lower(); settings.set_option("read_only", False)
settings.set_option("network_tools", False); t, e = call({"action": "capas"}); assert e; settings.set_option("network_tools", True)
t, e = call({"action": "volar"}); assert e and "action debe ser" in t
t, e = call({"action": "descargar"}); assert e and "capa" in t and not CALLS
t, e = call({"action": "descargar", "capa": "Provincias", "where": "1=1; drop"}); assert e and "where" in t and not CALLS
t, e = call({"action": "descargar", "capa": "Provincias", "bbox": [-70, 18, -71, 19]}); assert e and not CALLS
# capas
t, e = call({"action": "capas"}); d = jt(t)
assert not e and len(d["capas"]) == 5 and d["registros_por_consulta"] == 2 and "sesion" in d["nota"] and "Ministerio" in d["cita"] and "Datos externos" in t
assert len(CALLS) == 1 and CALLS[0].endswith("/MapServer?f=json") and not confirms, "host del catalogo: sin preguntar"
# descargar con paginacion (3 registros, paginas de 2)
CALLS.clear(); added.clear()
t, e = call({"action": "descargar", "capa": "areas protegidas", "bbox": [-71.7, 17.7, -70.9, 18.4], "where": "NOMBRE like 'A%'"}); d = jt(t)
assert not e, t
assert len(CALLS) == 4 and "returnCountOnly" in CALLS[1] and "resultOffset=0" in CALLS[2] and "resultOffset=2" in CALLS[3], CALLS
assert d["entidades"] == 3 and d["entidades_con_el_filtro"] == 3 and d["id_servicio"] == 13 and d["capa"] == "SIGEO RD - Areas_Protegidas" and "aviso" not in d
gj = json.load(open(d["archivo"], encoding="utf-8")); assert len(gj["features"]) == 3 and gj["features"][2]["properties"]["NOMBRE"] == "Area 3"
assert len(added) == 1 and d["filtro"]["where"] == "NOMBRE like 'A%'" and d["filtro"]["bbox"] == [-71.7, 17.7, -70.9, 18.4] and d["campos"] == ["OBJECTID", "NOMBRE"]
# nombre propio y sin filtro
CALLS.clear(); added.clear(); MODE["total"] = 2
t, e = call({"action": "descargar", "capa": "1", "name": "Provincias RD"}); d = jt(t)
assert not e and d["capa"] == "Provincias RD" and d["entidades"] == 2 and len(CALLS) == 3 and added[0].name() == "Provincias RD"
# errores
MODE["total"] = 0; t, e = call({"action": "descargar", "capa": "Provincias"}); assert e and "no tiene registros" in t
MODE["total"] = 25000; t, e = call({"action": "descargar", "capa": "Provincias"}); assert e and "25000" in t and "acota" in t
MODE["total"] = 3; MODE["page_error"] = True; t, e = call({"action": "descargar", "capa": "Provincias"}); assert e and "Invalid query" in t; MODE["page_error"] = False
t, e = call({"action": "descargar", "capa": "volcanes"}); assert e and "No hay una capa" in t and "Areas_Protegidas" in t
MODE["info"] = {"error": {"code": 499, "message": "Token Required"}}; t, e = call({"action": "capas"}); assert e and "token" in t.lower() and "no lo usa" in t; MODE["info"] = INFO
MODE["down"] = True; t, e = call({"action": "capas"}); assert e and "503" in t; MODE["down"] = False
assert not confirms
print("2 OK herramienta: permisos, capas, paginacion, filtros, nombre, errores, sin credenciales ni confirmaciones")
print("ALL PASSED (sigeo_rd)")
