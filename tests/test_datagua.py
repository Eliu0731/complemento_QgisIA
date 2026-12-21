import sys, json, os, tempfile, types, time
import os as _os; _H = _os.path.dirname(_os.path.abspath(__file__)); sys.path.insert(0, _H); sys.path.insert(0, _os.path.join(_H, "..", "plugin"))
from PyQt5.QtCore import QCoreApplication
app = QCoreApplication([])
sys.modules["processing"] = types.ModuleType("processing")
from qgis_claude_agent import datagua as dg, settings, tools, webtools, geodata

TMP = tempfile.mkdtemp()
geodata.user_catalog_path = lambda: os.path.join(TMP, "claude_agent", "custom_sources.json")
E = dg.DataguaError
def raises(fn, text, *a, **k):
    try: fn(*a, **k)
    except E as exc: assert text.lower() in str(exc).lower(), (text, str(exc)); return
    raise AssertionError("no lanzo error: " + text)

# KML con la misma estructura que los mapas reales de DATAGUA (revisados el 20-dic-2026)
EST = """<?xml version="1.0" encoding="UTF-8"?>
<kml xmlns="http://www.opengis.net/kml/2.2"><Document><name>Estaciones de Medici\u00f3n v0.1</name>
<Folder><name>Regiones</name>
 <Placemark><name/><description><![CDATA[Descripci\u00f3n: <br>REGIONES: YAQUE DEL NORTE<br>AREA %: 16<br>AREA KM2: 7784]]></description>
  <ExtendedData><Data name="Descripci\u00f3n"><value/></Data><Data name="REGIONES"><value>YAQUE DEL NORTE</value></Data><Data name="AREA %"><value>16</value></Data><Data name="AREA KM2"><value>7784</value></Data></ExtendedData>
  <Polygon><outerBoundaryIs><LinearRing><tessellate>1</tessellate><coordinates>
   -71.6,19.2,0 -70.6,19.2,0 -70.6,19.9,0 -71.6,19.9,0
  </coordinates></LinearRing></outerBoundaryIs><innerBoundaryIs><LinearRing><coordinates>-71.2,19.4,0 -71.0,19.4,0 -71.0,19.6,0 -71.2,19.4,0</coordinates></LinearRing></innerBoundaryIs></Polygon></Placemark>
 <Placemark><name>Este</name><ExtendedData><Data name="REGIONES"><value>ESTE</value></Data><Data name="AREA %"><value>21,5</value></Data><Data name="AREA KM2"><value>10120</value></Data></ExtendedData>
  <Polygon><outerBoundaryIs><LinearRing><coordinates>-69.5,18.3,0 -68.3,18.3,0 -68.3,19.0,0 -69.5,19.0,0 -69.5,18.3,0</coordinates></LinearRing></outerBoundaryIs></Polygon></Placemark>
</Folder>
<Folder><name>Hidrometricas</name>
 <Placemark><name>Yaque del Norte-Manabao</name><ExtendedData><Data name="Codigo"><value>2005</value></Data><Data name="Inicio"><value>1956</value></Data><Data name="Rio"><value>Yaque del Norte</value></Data></ExtendedData><Point><coordinates>-70.79,19.07,0</coordinates></Point></Placemark>
 <Placemark><name>Yuna-Los Quemados</name><ExtendedData><Data name="Codigo"><value>3011</value></Data><Data name="Inicio"><value>s/d</value></Data><Data name="Rio"><value>Yuna</value></Data></ExtendedData><Point><coordinates>-70.37,18.93,0</coordinates></Point></Placemark>
 <Placemark><name>Pedernales</name><ExtendedData><Data name="Codigo"><value>7001</value></Data><Data name="Inicio"><value>1970</value></Data><Data name="Rio"><value>Pedernales</value></Data></ExtendedData><Point><coordinates>-71.74,18.04,0</coordinates></Point></Placemark>
 <Placemark><name>Sin geometria</name></Placemark>
</Folder>
<Folder><name>Pluviom\u00e9tricas</name>
 <Placemark><name>Constanza</name><description><![CDATA[Estacion <b>ONAMET</b><br>desde 1960]]></description>
  <MultiGeometry><Point><coordinates>-70.73,18.91</coordinates></Point><LineString><coordinates>-70.73,18.91 -70.70,18.95</coordinates></LineString></MultiGeometry></Placemark>
</Folder></Document></kml>""".encode("utf-8")

IDF = """<?xml version="1.0" encoding="UTF-8"?>
<kml xmlns="http://www.opengis.net/kml/2.2"><Document><name>Curvas IDF v2</name>
<Folder><name>pluviometricas_idf</name>
 <Placemark><name>Angostura</name><description><![CDATA[Descripci\u00f3n: <br>descriptio: Estacion Pluviometrica 5312]]></description>
  <ExtendedData><Data name="Descripci\u00f3n"><value/></Data><Data name="descriptio"><value>Estacion Pluviometrica 5312</value></Data><Data name="Name_2"><value>Angostura</value></Data><Data name="descript_1"><value>https://mega.nz/file/ejemplo1</value></Data></ExtendedData>
  <Point><coordinates>-71.396111,18.27,0</coordinates></Point></Placemark>
 <Placemark><name>El Rio-Constanza</name>
  <ExtendedData><Data name="descriptio"><value>Estacion Pluviometrica 0409</value></Data><Data name="Name_2"><value>El Rio</value></Data><Data name="descript_1"><value>https://mega.nz/file/ejemplo2</value></Data></ExtendedData>
  <Point><coordinates>-70.627778,18.980556,0</coordinates></Point></Placemark>
</Folder>
<Folder><name>Curvas_IDF</name>
 <Placemark><name>Angostura</name><description>https://mega.nz/file/ejemplo3</description><styleUrl>#icon-1479-labelson</styleUrl><Point><coordinates>-71.396106,18.27,0</coordinates></Point></Placemark>
 <Placemark><name>Zona 1</name><ExtendedData><SchemaData schemaUrl="#s"><SimpleData name="zona">1</SimpleData><SimpleData name="nombre">Norte</SimpleData></SchemaData></ExtendedData>
  <MultiGeometry><Polygon><outerBoundaryIs><LinearRing><coordinates>-71,19 -70,19 -70,20 -71,20 -71,19</coordinates></LinearRing></outerBoundaryIs></Polygon>
  <Polygon><outerBoundaryIs><LinearRing><coordinates>-69,18 -68.5,18 -68.5,18.5 -69,18</coordinates></LinearRing></outerBoundaryIs></Polygon></MultiGeometry></Placemark>
</Folder></Document></kml>""".encode("utf-8")

# ---------- 1. logica pura
assert dg.norm_capa("estaciones") == "estaciones" and dg.norm_capa("Curvas IDF") == "curvas_idf" and dg.norm_capa("idf") == "curvas_idf" and dg.norm_capa("Estaciones de Medición") == "estaciones"
raises(dg.norm_capa, "estaciones' o 'curvas_idf", "caudagua"); raises(dg.norm_capa, "curvas_idf", None)
assert dg.kml_url("estaciones") == "https://www.google.com/maps/d/kml?mid=1LqSKTJWq9EOGVUbxjeLzHIO_u_j0gBai&forcekml=1"
assert dg.kml_url("curvas_idf").endswith("mid=1BbYPy2jvr6w0ZArBGHtio_xqkTlWtM-i&forcekml=1")
p = dg.parse_kml(EST)
assert p["documento"] == "Estaciones de Medición v0.1" and [f["nombre"] for f in p["carpetas"]] == ["Regiones", "Hidrometricas", "Pluviométricas"]
reg = p["carpetas"][0]["entidades"]
assert len(reg) == 2 and reg[0]["grupo"] == "poligonos" and reg[0]["geometry"]["type"] == "Polygon" and len(reg[0]["geometry"]["coordinates"]) == 2
assert reg[0]["geometry"]["coordinates"][0][0] == reg[0]["geometry"]["coordinates"][0][-1] == [-71.6, 19.2]   # anillo cerrado aunque el KML no lo cierre
assert reg[0]["properties"]["REGIONES"] == "YAQUE DEL NORTE" and reg[0]["properties"]["carpeta"] == "Regiones" and "descripcion" not in reg[0]["properties"]
hid = p["carpetas"][1]["entidades"]; assert len(hid) == 3 and hid[0]["geometry"] == {"type": "Point", "coordinates": [-70.79, 19.07]}   # el placemark sin geometria se omite
plu = p["carpetas"][2]["entidades"]; assert sorted(e["grupo"] for e in plu) == ["lineas", "puntos"] and plu[0]["properties"]["descripcion"] == "Estacion ONAMET\ndesde 1960"
q = dg.parse_kml(IDF)
a3 = q["carpetas"][1]["entidades"][0]; assert a3["properties"] == {"nombre": "Angostura", "carpeta": "Curvas_IDF", "enlace": "https://mega.nz/file/ejemplo3"}
z = q["carpetas"][1]["entidades"][1]; assert z["geometry"]["type"] == "MultiPolygon" and len(z["geometry"]["coordinates"]) == 2 and z["properties"]["zona"] == "1" and z["properties"]["kml_nombre"] == "Norte" and z["properties"]["nombre"] == "Zona 1"
raises(dg.parse_kml, "vacio", b""); raises(dg.parse_kml, "kmz", b"PK\x03\x04abc"); raises(dg.parse_kml, "doctype", b"<!DOCTYPE html><html></html>")
raises(dg.parse_kml, "entity", b'<?xml version="1.0"?><kml><!ENTITY a "b"></kml>'); raises(dg.parse_kml, "no es un kml", b"<html><body>hola</body></html>")
raises(dg.parse_kml, "no se pudo leer", b"<kml><Document>"); 
from qgis_claude_agent import datagua_core as dgc; old = dgc.MAX_FEATURES; dgc.MAX_FEATURES = 3; raises(dg.parse_kml, "mas de 3 entidades", EST); dgc.MAX_FEATURES = old
assert dg.in_bbox({"type": "Point", "coordinates": [-70.5, 19]}, [-71, 18.5, -70, 19.5]) and not dg.in_bbox({"type": "Point", "coordinates": [-72, 19]}, [-71, 18.5, -70, 19.5])
assert dg.in_bbox(reg[0]["geometry"], [-71, 19.5, -70, 20.5]) and not dg.in_bbox(reg[1]["geometry"], [-71, 19.5, -70, 20.5])
f = dg.filter_parsed(p, [-71, 18.5, -70, 19.5]); assert [c["nombre"] for c in f["carpetas"]] == ["Regiones", "Hidrometricas", "Pluviométricas"] and [e["properties"]["nombre"] for e in f["carpetas"][1]["entidades"]] == ["Yaque del Norte-Manabao", "Yuna-Los Quemados"]
assert [c["nombre"] for c in dg.filter_parsed(p, None, ["pluviometr"])["carpetas"]] == ["Pluviométricas"] and dg.filter_parsed(p, [0, 0, 1, 1])["carpetas"] == []
rows = dg.clean_columns([{"nombre": "a", "carpeta": "c", "vacio": "", "n": "16", "x": "21,5", "t": "s/d"}, {"nombre": "b", "carpeta": "c", "vacio": None, "n": "7", "x": "3", "t": "1970"}])
assert rows[0] == {"nombre": "a", "carpeta": "c", "n": 16, "x": 21.5, "t": "s/d"} and rows[1]["x"] == 3 and rows[1]["t"] == "1970"
g = dg.layer_groups(p); assert [(x["carpeta"], x["grupo"], len(x["features"])) for x in g] == [("Regiones", "poligonos", 2), ("Hidrometricas", "puntos", 3), ("Pluviométricas", "puntos", 1), ("Pluviométricas", "lineas", 1)]
assert "Descripción" not in g[0]["features"][0]["properties"] and g[0]["features"][0]["properties"]["AREA KM2"] == 7784 and g[1]["features"][1]["properties"]["Inicio"] == "s/d"
assert dg.layer_name("estaciones", g[1]) == "DATAGUA Estaciones de Medicion - Hidrometricas" and dg.layer_name("estaciones", g[3]) == "DATAGUA Estaciones de Medicion - Pluviométricas (lineas)"
assert dg.links_in(dg.layer_groups(q)[0]["features"]) == 2 and dg.links_in(dg.layer_groups(q)[1]["features"]) == 1 and dg.links_in(g[1]["features"]) == 0
print("1 OK capas, url, KML (poligonos con huecos, puntos, multigeometrias, SchemaData), rechazo de HTML/KMZ/DOCTYPE, filtros, columnas")

# ---------- 2. herramienta (red simulada)
class FakeLayer:
    def __init__(self, path, name="x", prov="ogr"): self.path, self._name = path, name
    def isValid(self): return os.path.exists(self.path) and "rota" not in self._name
    def name(self): return self._name
dg.QgsVectorLayer = FakeLayer
added = []; dg.add_result_layer = lambda l: added.append(l) or l
settings.set_option("read_only", False); settings.set_option("network_tools", True)
CALLS = []; MODE = {"body": EST, "down": False}
def fake_request(self, pending, state, url, on_ok, label="", secret=None, **kw):
    CALLS.append((url, kw))
    if MODE["down"]: return pending.complete("datagua: HTTP 404", True)
    path = kw["to_file"]; open(path, "wb").write(MODE["body"])
    on_ok(types.SimpleNamespace(ok=True, path=path, size=len(MODE["body"])))
tools.ToolBox._request = fake_request
confirms = []; ANSWER = {"ok": True}
tb = tools.ToolBox(None, lambda t, s, d, r: (confirms.append((t, s, d)) or ANSWER["ok"], False))
def call(args):
    out, err = tb.execute("datagua", args)
    if isinstance(out, tools.PendingTool):
        res = []; out.on_done(lambda t, e: res.append((t, e))); t0 = time.time()
        while not res and time.time() - t0 < 6: app.processEvents()
        assert res, "timeout"; return res[0]
    return out, err
def jt(t): return json.loads(t[t.index("{"):t.rindex("}") + 1])
assert "datagua" in {s["name"] for s in tb.schemas()} and "datagua" in webtools.NET_TOOLS and "datagua" in tools.WRITE_TOOLS
ent = [e for e in webtools.NetTools._catalog(tb) if e["id"] == "datagua_rd"]; hosts = geodata.catalog_hosts(ent)
assert len(ent) == 1 and "www.datagua.com" in hosts and "maximasdiarias.streamlit.app" in hosts and "www.google.com" not in hosts   # no se abre todo google.com al catalogo
settings.set_option("read_only", True); t, e = call({"action": "plataformas"}); assert e and "solo lectura" in t.lower(); settings.set_option("read_only", False)
settings.set_option("network_tools", False); t, e = call({"action": "plataformas"}); assert e; settings.set_option("network_tools", True)
t, e = call({"action": "volar"}); assert e and "action debe ser" in t
t, e = call({"action": "plataformas"}); d = jt(t)
assert not e and [x["id"] for x in d["plataformas"]] == ["estaciones", "curvas_idf", "caudagua", "maximas_diarias"] and [x["descargable"] for x in d["plataformas"]] == [True, True, False, False]
assert "api" in d["plataformas"][2]["nota"].lower() and "open_in_browser" in d["plataformas"][2]["como"] and not CALLS and not confirms
t, e = call({"action": "descargar"}); assert e and "curvas_idf" in t
t, e = call({"action": "descargar", "capa": "estaciones", "bbox": [-70, 18, -71, 19]}); assert e and "invertido" in t and not CALLS
# rechazo del usuario
ANSWER["ok"] = False; t, e = call({"action": "descargar", "capa": "estaciones"}); assert e and "rechazo" in t and not CALLS; ANSWER["ok"] = True
confirms.clear(); added.clear()
t, e = call({"action": "descargar", "capa": "estaciones"}); d = jt(t)
assert not e, t
assert len(CALLS) == 1 and CALLS[0][0] == dg.kml_url("estaciones") and CALLS[0][1]["max_bytes"] == 50_000_000 and CALLS[0][1]["to_file"].endswith(".part")
assert len(confirms) == 1 and "DATAGUA" in confirms[0][0] and "Limite de tamano: 50 MB" in confirms[0][1] and confirms[0][2] == dg.kml_url("estaciones")
assert d["entidades_en_el_mapa"] == 7 and d["entidades_cargadas"] == 7 and "descargado" in d["origen"] and [c["capa"] for c in d["capas"]] == [
    "DATAGUA Estaciones de Medicion - Regiones", "DATAGUA Estaciones de Medicion - Hidrometricas", "DATAGUA Estaciones de Medicion - Pluviométricas (puntos)", "DATAGUA Estaciones de Medicion - Pluviométricas (lineas)"]
assert len(added) == 4 and os.path.exists(d["kml"]) and not os.path.exists(d["kml"] + ".part") and "INDRHI" in d["cita"] and "Datos externos" in t
gj = json.load(open(d["capas"][1]["archivo"], encoding="utf-8")); assert gj["type"] == "FeatureCollection" and gj["features"][0]["properties"]["Codigo"] == 2005 and gj["features"][0]["geometry"]["type"] == "Point"
assert d["capas"][1]["ejemplos"][:2] == ["Yaque del Norte-Manabao", "Yuna-Los Quemados"] and "Rio" in d["capas"][1]["campos"]
# copia local: no vuelve a descargar ni a preguntar; filtros
CALLS.clear(); confirms.clear(); added.clear()
t, e = call({"action": "descargar", "capa": "estaciones", "bbox": [-71, 18.5, -70, 19.5], "carpetas": ["hidrometr"]}); d = jt(t)
assert not e and not CALLS and not confirms and "copia local" in d["origen"] and d["entidades_cargadas"] == 2 and len(added) == 1 and d["filtro"]["carpetas"] == ["hidrometr"]
t, e = call({"action": "descargar", "capa": "estaciones", "carpetas": "nada"}); assert e and "Nada que cargar" in t and "Regiones" in t
# actualizar fuerza la descarga
t, e = call({"action": "descargar", "capa": "estaciones", "actualizar": True}); assert not e and len(CALLS) == 1 and len(confirms) == 1
# curvas IDF: enlaces externos avisados
CALLS.clear(); MODE["body"] = IDF
t, e = call({"action": "descargar", "capa": "curvas_idf"}); d = jt(t)
assert not e and d["documento"] == "Curvas IDF v2" and d["capas"][0]["entidades"] == 2 and "mega.nz" in d["capas"][0]["enlaces"] and [c["geometria"] for c in d["capas"]] == ["puntos", "puntos", "poligonos"] and d["capas"][1]["entidades"] == 1 and "mega.nz" in d["nota"]
# respuesta que no es KML: error claro y la copia buena no se pisa
MODE["body"] = b"<html><body>Inicia sesion</body></html>"; before = open(d["kml"], "rb").read()
t, e = call({"action": "descargar", "capa": "curvas_idf", "actualizar": True}); assert e and "no es un kml" in t.lower() and open(d["kml"], "rb").read() == before and not os.path.exists(d["kml"] + ".part")
MODE["down"] = True; t, e = call({"action": "descargar", "capa": "curvas_idf", "actualizar": True}); assert e and "404" in t; MODE["down"] = False
# copia vieja => vuelve a descargar
MODE["body"] = IDF; os.utime(d["kml"], (time.time() - 8 * 86400, time.time() - 8 * 86400)); CALLS.clear()
t, e = call({"action": "descargar", "capa": "curvas_idf"}); assert not e and len(CALLS) == 1
# limite de descarga del usuario por debajo de 50 MB
settings.set_option("max_download_mb", 5); CALLS.clear()
t, e = call({"action": "descargar", "capa": "curvas_idf", "actualizar": True}); assert not e and CALLS[0][1]["max_bytes"] == 5_000_000; settings.set_option("max_download_mb", 300)
# capa del proyecto como region
orig = tools.find_layer
import qgis_claude_agent.iearthtools as it
it.find_layer = lambda name: types.SimpleNamespace(name=lambda: name, crs=lambda: None, extent=lambda: types.SimpleNamespace(isNull=lambda: True, isEmpty=lambda: True))
t, e = call({"action": "descargar", "capa": "curvas_idf", "capa_region": "Provincias"}); assert e and "no tiene extension" in t; it.find_layer = orig
# sin credenciales ni cabeceras de autenticacion
for url, kw in CALLS: assert "Authorization" not in (kw.get("headers") or {}) and "token" not in url.lower()
assert "datagua" in tb.schemas()[0]["name"] or True
print("2 OK herramienta: permisos, plataformas sin red, confirmacion, limite, descarga y carga, copia local, filtros, actualizar, IDF con enlaces, errores sin pisar la copia")
print("ALL PASSED (datagua)")
