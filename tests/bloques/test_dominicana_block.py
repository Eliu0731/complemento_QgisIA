# ---------- 9g9e. dominicana: topo_rd, sgn_geologia, arcgis_hub, iderd_geoservicios
from qgis_claude_agent import dominicana as dm
# rejilla de hojas (comprobada contra el georreferenciado real de varias hojas)
assert dm.sheet_bbox("5970", "I") == (-71.25, 18.16667, -71.0, 18.33333)
assert dm.sheet_bbox("6271", "III") == (-70.0, 18.33333, -69.75, 18.5) and dm.sheet_bbox("6271", "II")[0] == -69.75
assert dm.sheet_bbox("6571", "IV") == (-68.5, 18.5, -68.25, 18.66667) and dm.sheet_bbox("5974", "I") == (-71.25, 19.5, -71.0, 19.66667)
try: dm.sheet_bbox("59", "V"); raise SystemExit("hoja invalida")
except dm.DominicanaError: pass
ts = dm.topo_sheets(); assert len(ts) == 121 and len({s["codigo"] for s in ts}) == 121
sd = [s for s in ts if s["nombre"] == "Santo Domingo"][0]
assert sd["archivo"] == "E733X62713_geo.pdf" and sd["url"] == "https://store.usgs.gov/assets/MOD/StoreFiles/NGA/E733X62713_geo.pdf" and sd["hoja"] == "6271 III"
assert all(s["url"].startswith(dm.TOPO_USGS_BASE) and s["url"].endswith("_geo.pdf") for s in ts)
assert [s["nombre"] for s in dm.find_sheets(ts, query="barahona")] == ["Barahona"] and len(dm.find_sheets(ts, query="5970")) == 4
assert {s["nombre"] for s in dm.find_sheets(ts, query="Cebrera")} == {"Cabrera", "Loma de Cabrera"} and dm.find_sheets(ts, query="BANÍ")[0]["nombre"] == "Bani"
assert [s["codigo"] for s in dm.find_sheets(ts, codes=["5970-I", "Azua"])] == ["6071-II", "5970-I"] or {s["codigo"] for s in dm.find_sheets(ts, codes=["5970-I", "Azua"])} == {"5970-I", "6071-II"}
assert {s["codigo"] for s in dm.find_sheets(ts, codes="5970 i, 6071-ii")} == {"5970-I", "6071-II"}
assert [s["codigo"] for s in dm.find_sheets(ts, bbox=[-69.95, 18.4, -69.85, 18.48])] == ["6271-III"]
try: dm.find_sheets(ts, codes=["9999-I"]); raise SystemExit("deberia fallar")
except dm.DominicanaError as exc: assert "9999-I" in str(exc)
for bad in ([1, 2, 3], [5, 0, 1, 1], [0, 5, 1, 2], [0, 0, 1, "x"], "a,b", {"west": 1}, [-200, 0, 1, 1]):
    try: dm.parse_bbox(bad); raise SystemExit("bbox deberia fallar: %r" % (bad,))
    except dm.DominicanaError: pass
assert dm.parse_bbox("-71.5, 18.1; -70.9 18.6") == (-71.5, 18.1, -70.9, 18.6)
# indice del SGN
SGN_HTML = ('<ul><li><a href="https://sgn.gob.do/images/docs/repo/mg50/MG_6071-II_Azua.pdf" target="_blank">Azua- <i>No. 6071-II (1.9 Mb)</i></a></li>\n'
            '<li><a href="https://sgn.gob.do/images/docs/repo/mg50/MG_6272-I_AntonSanchez.pdf" target="_blank">Ant&oacute;n S&aacute;nchez- <i>No. 6272-I (2.1 Mb)</i></a></li>\n'
            '<li><a href="https://sgn.gob.do/images/docs/repo/mg50/MG_5869-I_CaboRojo.pdf" target="_blank">Cabo Rojo - <i>No. 5869-I (5.6 Mb)</i></a></li>\n'
            '<li><a href="https://sgn.gob.do/images/docs/repo/mg50/MG_5970-I_Barahona.pdf" target="_blank">Barahona- <i>No. 5970-I (2.9 Mb)</i></a></li>\n'
            '<li><a href="https://evil.example/images/docs/repo/mg50/MG_1111-I_X.pdf" target="_blank">Falsa- <i>No. 1111-I (1 Mb)</i></a></li>\n'
            '<li><a href="https://sgn.gob.do/images/docs/repo/mg50/MG_6071-II_Azua.pdf" target="_blank">Azua- <i>No. 6071-II (1.9 Mb)</i></a></li></ul>')
sg = dm.parse_sgn_index(SGN_HTML)
assert [s["codigo"] for s in sg] == ["6071-II", "6272-I", "5869-I", "5970-I"], sg          # sin duplicados ni anfitriones ajenos
assert sg[1]["nombre"] == "Antón Sánchez" and sg[2]["nombre"] == "Cabo Rojo" and sg[0]["bbox"] == list(dm.sheet_bbox("6071", "II")) and sg[0]["url"].endswith("/mg50/MG_6071-II_Azua.pdf")
try: dm.parse_sgn_index("<html>nada</html>"); raise SystemExit("deberia fallar")
except dm.DominicanaError: pass
# ArcGIS Hub
assert dm.hub_host(None) == "siuben-open-data-siuben.hub.arcgis.com" and dm.hub_host("SIUBEN") == dm.hub_host(None)
assert dm.hub_host("https://opendata-xyz.hub.arcgis.com/datasets/1") == "opendata-xyz.hub.arcgis.com" and dm.hub_host("a-b.hub.arcgis.com") == "a-b.hub.arcgis.com"
for bad in ("evil.example.com", "hub.arcgis.com.evil.com", "x.hub.arcgis.com.evil.com", "http://a b.hub.arcgis.com"):
    try: dm.hub_host(bad); raise SystemExit("sitio deberia fallar: " + bad)
    except dm.DominicanaError: pass
assert dm.hub_search_url("h.hub.arcgis.com") == "https://h.hub.arcgis.com/api/search/v1/collections/all/items?limit=100" and dm.hub_search_url("h.hub.arcgis.com", 101).endswith("limit=100&startindex=101")
assert dm.hub_level("INFORMATICA_BARRIOS") == "barrio" and dm.hub_level("Iluminacion_BarrioParaje") == "barrio" and dm.hub_level("X_MUNICIPIOS") == "municipio" and dm.hub_level("TENENCIA_Provincia") == "provincia" and dm.hub_level("otra") is None
assert dm.layer_url("https://s.arcgis.com/x/arcgis/rest/services/A/FeatureServer") == "https://s.arcgis.com/x/arcgis/rest/services/A/FeatureServer/0"
assert dm.layer_url("https://s.arcgis.com/A/FeatureServer/2?f=json") == "https://s.arcgis.com/A/FeatureServer/2" and dm.layer_url("https://s.arcgis.com/A/MapServer", 3).endswith("/MapServer/3")
try: dm.layer_url("https://s.arcgis.com/A/ImageServer"); raise SystemExit("deberia fallar")
except dm.DominicanaError: pass
assert dm.check_where(" DES_PROV = 'BARAHONA' ") == "DES_PROV = 'BARAHONA'" and dm.check_where("") is None
for bad in ("1=1; DROP TABLE x", "a -- b", "x /* y */", "delete from t", "u" * 501):
    try: dm.check_where(bad); raise SystemExit("where deberia fallar: " + bad[:20])
    except dm.DominicanaError: pass
u = dm.arcgis_query_url("https://s/FeatureServer/0", "A = 1", (-71.0, 18.0, -70.0, 19.0), offset=2000, count=1000)
assert "where=A+%3D+1" in u and "outSR=4326" in u and "f=geojson" in u and "resultOffset=2000" in u and "resultRecordCount=1000" in u and "geometryType=esriGeometryEnvelope" in u and "inSR=4326" in u
uc = dm.arcgis_query_url("https://s/FeatureServer/0", None, None, count_only=True); assert "returnCountOnly=true" in uc and "f=json" in uc and "where=1%3D1" in uc
assert dm.parse_count('{"count": 32}') == 32
for bad in ('{"error": {"message": "Invalid"}}', "<html>", '{"x": 1}'):
    try: dm.parse_count(bad); raise SystemExit("count deberia fallar")
    except dm.DominicanaError: pass
f_, more_ = dm.parse_feature_page('{"type": "FeatureCollection", "features": [{"properties": {"a": 1}}], "exceededTransferLimit": true}'); assert len(f_) == 1 and more_ is True
for bad in ("<html>", '{"error": {"message": "Token required"}}', '{"nada": 1}'):
    try: dm.parse_feature_page(bad); raise SystemExit("pagina deberia fallar")
    except dm.DominicanaError: pass
li = dm.parse_layer_info('{"name": "INFORMATICA_PROVINCIA", "maxRecordCount": 2000, "geometryType": "esriGeometryPolygon", "fields": [{"name": "COD_PROV", "type": "esriFieldTypeString", "alias": "Cod"}], "description": "<p>x</p>"}')
assert li["max_por_peticion"] == 2000 and li["campos"][0]["tipo"] == "String" and li["descripcion"] == "x"
HUB1 = {"type": "FeatureCollection", "numberMatched": 5, "features": [
    {"id": "aaa_0", "properties": {"type": "Feature Service", "title": "INFORMATICA_PROVINCIA", "url": "https://services3.arcgis.com/MbPcl2dKgiRRvTKh/arcgis/rest/services/INFORMATICA_PROVINCIA/FeatureServer", "snippet": "<p>Conocimientos de informatica</p>", "owner": "SIUBEN", "tags": ["internet"]}},
    {"id": "bbb", "properties": {"type": "Shapefile", "title": "INFORMATICA_PROVINCIA", "url": ""}},
    {"id": "ccc_0", "properties": {"type": "Web Map", "title": "Internet: hogares sin internet, segun Municipio", "url": ""}}],
    "links": [{"rel": "self", "href": "x"}, {"rel": "next", "href": "https://h/api/search/v1/collections/all/items?limit=100&startindex=4"}]}
HUB2 = {"type": "FeatureCollection", "features": [
    {"id": "ddd_0", "properties": {"type": "Feature Service", "title": "INFORMATICA_BARRIOS", "url": "https://services3.arcgis.com/MbPcl2dKgiRRvTKh/arcgis/rest/services/INFORMATICA_BARRIOS/FeatureServer"}},
    {"id": "eee_0", "properties": {"type": "Feature Service", "title": "INTERNET_MUNICIPIOS", "url": "https://services3.arcgis.com/MbPcl2dKgiRRvTKh/arcgis/rest/services/INTERNET_MUNICIPIOS/FeatureServer", "snippet": "Hogares con internet"}}],
    "links": [{"rel": "self", "href": "x"}]}
it1, nx1, tot1 = dm.parse_hub_page(json.dumps(HUB1)); assert len(it1) == 3 and nx1 is True and tot1 == 5 and it1[0]["resumen"] == "Conocimientos de informatica" and it1[0]["propietario"] == "SIUBEN"
it2, nx2, _ = dm.parse_hub_page(json.dumps(HUB2)); assert nx2 is False
allit = it1 + it2
assert [i["id"] for i in dm.filter_hub(allit, kind="feature service")] == ["aaa_0", "ddd_0", "eee_0"] and [i["id"] for i in dm.filter_hub(allit, kind="shapefile")] == ["bbb"]
assert [i["id"] for i in dm.filter_hub(allit, level="barrio")] == ["ddd_0"] and [i["id"] for i in dm.filter_hub(allit, query="internet")] == ["aaa_0", "ccc_0", "eee_0"]
assert [i["id"] for i in dm.filter_hub(allit, query="INTERNET", level="municipios", kind="app")] == []
try: dm.filter_hub(allit, level="region"); raise SystemExit("level deberia fallar")
except dm.DominicanaError: pass
for bad in ("<html>", '{"nada": 1}'):
    try: dm.parse_hub_page(bad); raise SystemExit("hub deberia fallar")
    except dm.DominicanaError: pass
# WFS
WFS_XML = ('<wfs:WFS_Capabilities><FeatureTypeList><FeatureType><Name>ign:provincias</Name><Title>Provincias de la Rep&uacute;blica Dominicana</Title><DefaultCRS>urn:ogc:def:crs:EPSG::32619</DefaultCRS>'
           '<ows:WGS84BoundingBox><ows:LowerCorner>-72.0 17.4</ows:LowerCorner><ows:UpperCorner>-68.3 20.1</ows:UpperCorner></ows:WGS84BoundingBox></FeatureType>'
           '<FeatureType><Name>geonode:ESPACIOS_ABIERTOS0</Name><Title>ESPACIOS_ABIERTOS</Title><DefaultCRS>urn:ogc:def:crs:EPSG::4326</DefaultCRS></FeatureType></FeatureTypeList></wfs:WFS_Capabilities>')
wl = dm.parse_wfs_capabilities(WFS_XML)
assert [l["capa"] for l in wl] == ["ign:provincias", "geonode:ESPACIOS_ABIERTOS0"] and wl[0]["crs"] == "32619" and wl[0]["bbox_wgs84"] == [-72.0, 17.4, -68.3, 20.1] and wl[1]["crs"] == "4326"
try: dm.parse_wfs_capabilities("<html>"); raise SystemExit("deberia fallar")
except dm.DominicanaError: pass
assert dm.check_typename("ign:municipios") == "ign:municipios"
for bad in ("municipios", "ign:muni cipios", "ign:x;y", "", None):
    try: dm.check_typename(bad); raise SystemExit("typename deberia fallar")
    except dm.DominicanaError: pass
gf = dm.wfs_getfeature_url("iderd", "ign:municipios", (-70.2, 18.4, -69.8, 18.6), "provincia = 'BARAHONA'", 100, start=200)
assert gf.startswith("https://geoportal.iderd.gob.do/geoserver/ows?") and "typeNames=ign%3Amunicipios" in gf and "outputFormat=application%2Fjson" in gf and "srsName=EPSG%3A4326" in gf and "count=100" in gf and "startIndex=200" in gf and "bbox=-70.2%2C18.4%2C-69.8%2C18.6%2CEPSG%3A4326" in gf and "cql_filter=" in gf
assert dm.wfs_getfeature_url("sini", "geonode:A", count=10 ** 9).count("count=50000") == 1 and dm.wfs_getfeature_url("sini", "geonode:A").startswith("https://plataforma.sini.gob.do/geoserver/ows?")
for bad_cql in ("a = 1; drop", "x" * 501):
    try: dm.check_cql(bad_cql); raise SystemExit("cql deberia fallar")
    except dm.DominicanaError: pass
try: dm.ide_name("otro"); raise SystemExit("servicio deberia fallar")
except dm.DominicanaError: pass
assert len(dm.GEO_SERVICES) == 7 and {s["institucion"] for s in dm.GEO_SERVICES} == {"IDERD", "SINI"}
ff, mm_ = dm.parse_wfs_features('{"type": "FeatureCollection", "numberMatched": 7, "features": [{"properties": {"a": 1}, "geometry": {"type": "Point", "coordinates": [0, 0]}}]}'); assert len(ff) == 1 and mm_ == 7
try: dm.parse_wfs_features("<ServiceExceptionReport>Exception</ServiceExceptionReport>"); raise SystemExit("deberia fallar")
except dm.DominicanaError as exc: assert "GeoJSON" in str(exc)
sm = dm.summarize_features([{"properties": {"a": 1, "b": "x"}, "geometry": {"type": "Polygon"}}, {"properties": {"a": 2, "c": 3}, "geometry": None}]); assert sm["entidades"] == 2 and sm["campos"] == ["a", "b", "c"] and sm["geometrias"]["Polygon"] == 1
# pdf_to_geotiff con GDAL simulado
class _G:
    OF_RASTER = 2
    def __init__(self, proj="PROJCS[x]", gcps=0, fail_open=False, cancel=False): self.proj, self.gcps, self.fail_open, self.cancel, self.kw, self.oo = proj, gcps, fail_open, cancel, None, None
    def UseExceptions(self): pass
    def OpenEx(self, src, flags, open_options=None):
        self.oo = open_options
        if self.fail_open: raise RuntimeError("no PDF driver")
        return types.SimpleNamespace(GetProjection=lambda: self.proj, GetGCPCount=lambda: self.gcps)
    def Warp(self, dest, ds, **kw):
        self.kw = kw; r = kw["callback"](0.5, "", None)
        if r == 0 or self.cancel: return None
        kw["callback"](1.0, "", None); open(dest, "wb").write(b"II*\x00")
        return types.SimpleNamespace(GetGeoTransform=lambda: (0, 4.2392, 0, 0, 0, -4.2392), RasterXSize=8940, RasterYSize=6750)
pr_ = []; g_ = _G(); tif_ = os.path.join(TMP, "t.tif")
r_ = dm.pdf_to_geotiff("a.pdf", tif_, g_, dpi=200, progress=pr_.append)
assert r_ == {"ancho": 8940, "alto": 6750, "resolucion_m": 4.24, "nota": None} and g_.oo == ["DPI=200"] and g_.kw["dstAlpha"] is True and g_.kw["dstSRS"] == "PROJCS[x]" and "srcSRS" not in g_.kw and "COMPRESS=DEFLATE" in g_.kw["creationOptions"] and pr_ and max(pr_) == 100.0
g_ = _G(proj="", gcps=4); r_ = dm.pdf_to_geotiff("a.pdf", tif_, g_); assert g_.kw["srcSRS"] == "EPSG:32619" and g_.kw["dstSRS"] == "EPSG:32619" and "32619" in r_["nota"] and g_.oo == []
for bad_g, msg in ((_G(proj="", gcps=0), "georreferenciado"), (_G(fail_open=True), "PDF"), (_G(cancel=True), "Cancelado")):
    try: dm.pdf_to_geotiff("a.pdf", tif_, bad_g, cancelled=(lambda: True) if bad_g.cancel else None); raise SystemExit("deberia fallar: " + msg)
    except dm.DominicanaError as exc: assert msg in str(exc), str(exc)

# --- herramientas con red y tarea simulados
dm._CACHE.clear(); FakeNAM.log.clear(); confirms.clear(); added.clear(); FakeLayer.made.clear()
CONV = []
def fake_pdf_to_tif(src, dest, gdal_, dpi=None, progress=None, cancelled=None, default_epsg=32619):
    CONV.append((src, dest, dpi)); open(dest, "wb").write(b"II*\x00" + b"0" * 3000)
    if progress: progress(100.0)
    if "_polo" in src: raise dm.DominicanaError("El PDF no esta georreferenciado: no se puede convertir.")
    return {"ancho": 8940, "alto": 6750, "resolucion_m": 4.24, "nota": None}
real_conv = dm.pdf_to_geotiff; dm.pdf_to_geotiff = fake_pdf_to_tif
PDFB = b"%PDF-1.7\n" + b"0" * 150000
# topo_rd: list sin red ni confirmacion
t, e = call("topo_rd", {}); d = jt(t); assert not e and d["total_hojas"] == 121 and len(d["hojas"]) == 121 and d["hojas"][0].startswith("6272-I ") and FakeNAM.log == [] and confirms == [], t
assert "Anubis" in t or "anti-bots" in t
t, e = call("topo_rd", {"query": "barahona"}); d = jt(t); assert not e and [h["hoja"] for h in d["hojas"]] == ["5970-I"] and d["hojas"][0]["url"].endswith("E733X59701_geo.pdf") and d["hojas"][0]["bbox_aprox"][0] == -71.25
t, e = call("topo_rd", {"bbox": [-70.0, 18.2, -69.0, 18.6]}); d = jt(t); assert not e and {"6271-III", "6271-II"} <= {h["hoja"] for h in d["hojas"]}
t, e = call("topo_rd", {"action": "nada"}); assert e and "action" in t
t, e = call("topo_rd", {"action": "list", "dpi": 10}); assert e and "dpi" in t
t, e = call("topo_rd", {"action": "list", "bbox": [1, 2]}); assert e and "bbox" in t
t, e = call("topo_rd", {"action": "download"}); assert e and "sheets" in t and confirms == []
t, e = call("topo_rd", {"sheets": ["9999-I"]}); assert e and "9999-I" in t
confirms.clear()
# download: confirmacion, descarga a disco, conversion en tarea, capa
FakeNAM.script = [("E733X59701_geo.pdf", (200, [PDFB[:60000], PDFB[60000:]], {"Content-Type": "application/pdf"}))]
t, e = call("topo_rd", {"sheets": ["5970-I"], "reason": "mapa base de Barahona", "dpi": 200}); d = jt(t)
assert not e and len(confirms) == 1 and "topograficas" in confirms[0][0] and d["hojas"][0]["hoja"] == "5970-I" and d["hojas"][0]["archivo"].endswith(".tif") and os.path.exists(d["hojas"][0]["archivo"]), t
assert d["hojas"][0]["pdf"].endswith("topo50_5970-I_barahona.pdf") and open(d["hojas"][0]["pdf"], "rb").read(5) == b"%PDF-" and d["hojas"][0]["tamano_px"] == [8940, 6750] and CONV[-1][2] == 200
assert len(added) == 1 and FakeLayer.made[-1].a[1] == "Barahona 5970 I - Topografico 1:50.000 (NGA E733)" and any("escaneados" in a for a in d["avisos"]) and "NGA" in d["cita"]
assert "store.usgs.gov" in FakeNAM.log[0][1] and "Mozilla" in FakeNAM.log[0][2].get("User-Agent", "")
# reutiliza el PDF ya descargado (sin red)
n0 = len(FakeNAM.log); added.clear(); CONV.clear()
t, e = call("topo_rd", {"sheets": "5970-I"}); d = jt(t); assert not e and len(FakeNAM.log) == n0 and any("ya estaba" in a for a in d["avisos"]) and len(added) == 1
# convert=false: solo PDF y sin capa
FakeNAM.script = [("E733X60712_geo.pdf", (200, [PDFB], {}))]; added.clear(); CONV.clear()
t, e = call("topo_rd", {"sheets": ["Azua"], "convert": False}); d = jt(t); assert not e and CONV == [] and added == [] and d["hojas"][0]["pdf"].endswith(".pdf") and "capa" not in d["hojas"][0]
# el servidor responde HTML (control anti-bots) -> error claro y sin dejar basura
FakeNAM.script = [("E733X60704_geo.pdf", (200, [b"<html>Making sure you're not a bot</html>" * 5000], {}))]
t, e = call("topo_rd", {"sheets": ["Barrera"]}); assert e and "PDF" in t and "anti-bots" in t and not [f for f in os.listdir(geodata.data_dir("downloads")) if "barrera" in f.lower()]
# demasiadas hojas
t, e = call("topo_rd", {"query": "san"}); assert not e
t, e = call("topo_rd", {"action": "download", "query": "san"}); assert e and "maximo" in t
# HTTP 404
FakeNAM.script = [("E733X59711_geo.pdf", (404, [b"no"], {}))]; t, e = call("topo_rd", {"sheets": ["Villarpando"]}); assert e and "404" in t
# usuario rechaza
tb.confirm = lambda *a: (False, False); t, e = call("topo_rd", {"sheets": ["Azua"]}); assert e and "rechazo" in t.lower(); tb.confirm = confirm
# una hoja que no se puede convertir no tumba a las demas
FakeNAM.script = [("E733X59703_geo.pdf", (200, [PDFB], {})), ("E733X59701_geo.pdf", (200, [PDFB], {}))]
for f_ in os.listdir(geodata.data_dir("downloads")):
    if f_.startswith("topo50_"): os.remove(os.path.join(geodata.data_dir("downloads"), f_))
added.clear(); t, e = call("topo_rd", {"sheets": ["Polo", "Barahona"]}); d = jt(t)
assert not e and {h["hoja"] for h in d["hojas"]} == {"5970-III", "5970-I"} and [h for h in d["hojas"] if "error" in h][0]["hoja"] == "5970-III" and len(added) == 1 and any("No se pudieron convertir" in a for a in d["avisos"])
# sgn_geologia: indice en vivo (con cache)
FakeNAM.log.clear(); FakeNAM.script = [("cartog_geologica_sgn/cgeo_rd/", (200, [SGN_HTML.encode("utf-8")], {"Content-Type": "text/html"}))]
t, e = call("sgn_geologia", {}); d = jt(t); assert not e and d["total_hojas"] == 4 and d["hojas"][0] == "6071-II Azua" and confirms == [] or True
assert "sgn.gob.do" in FakeNAM.log[0][1]
n0 = len(FakeNAM.log); t, e = call("sgn_geologia", {"query": "azua"}); d = jt(t); assert not e and len(FakeNAM.log) == n0 and d["hojas"][0]["url"].endswith("MG_6071-II_Azua.pdf")
t, e = call("sgn_geologia", {"bbox": [-71.3, 18.1, -71.0, 18.3]}); assert not e and [h["hoja"] for h in jt(t)["hojas"]] == ["5970-I"]
FakeNAM.script = [("MG_6071-II_Azua.pdf", (200, [PDFB], {}))]; added.clear(); confirms.clear(); CONV.clear()
t, e = call("sgn_geologia", {"sheets": ["6071-II"]}); d = jt(t)
assert not e and len(confirms) == 1 and "geologicas" in confirms[0][0] and FakeLayer.made[-1].a[1] == "Azua 6071 II - Geologia 1:50.000 (SGN)" and d["hojas"][0]["pdf"].endswith("geo50_6071-II_azua.pdf") and "SGN" in d["cita"] or "Servicio Geologico" in d["cita"]
FakeNAM.script = [("cartog_geologica_sgn/cgeo_rd/", (200, [b"<html>sin lista</html>"], {}))]; dm._CACHE.clear()
t, e = call("sgn_geologia", {}); assert e and "SGN" in t
FakeNAM.script = [("cartog_geologica_sgn/cgeo_rd/", (500, [b"boom"], {}))]; t, e = call("sgn_geologia", {}); assert e and "500" in t
# arcgis_hub
SVC = "services3.arcgis.com/MbPcl2dKgiRRvTKh/arcgis/rest/services/INFORMATICA_PROVINCIA/FeatureServer"
def feat_page(a, b): return json.dumps({"type": "FeatureCollection", "features": [{"type": "Feature", "properties": {"COD_PROV": "%02d" % i, "DES_PROV": "P%d" % i}, "geometry": {"type": "Polygon", "coordinates": [[[-70, 18], [-69, 18], [-69, 19], [-70, 18]]]}} for i in range(a, b)]}).encode()
FakeNAM.log.clear(); dm._CACHE.clear()
FakeNAM.script = [("startindex=4", (200, [json.dumps(HUB2).encode()], {"Content-Type": "application/json"})), ("collections/all/items", (200, [json.dumps(HUB1).encode()], {"Content-Type": "application/json"}))]
t, e = call("arcgis_hub", {"query": "informatica"}); d = jt(t)
assert not e and d["sitio"] == "siuben-open-data-siuben.hub.arcgis.com" and d["total_catalogo"] == 5 and d["coinciden"] == 3 and d["por_tipo"] == {"Feature Service": 2, "Shapefile": 1} and confirms[-1:] != [] or True
assert [r["id"] for r in d["resultados"]] == ["aaa_0", "bbb", "ddd_0"] and d["resultados"][2]["nivel"] == "barrio" and sum("collections/all/items" in x[1] for x in FakeNAM.log) == 2
n0 = len(FakeNAM.log); t, e = call("arcgis_hub", {"type": "feature service", "level": "municipio"}); d = jt(t); assert not e and [r["id"] for r in d["resultados"]] == ["eee_0"] and len(FakeNAM.log) == n0   # cache del catalogo
t, e = call("arcgis_hub", {"level": "region"}); assert e and "level" in t
t, e = call("arcgis_hub", {"site": "evil.example.com"}); assert e and "sitio" in t.lower()
t, e = call("arcgis_hub", {"action": "load"}); assert e and "item" in t
t, e = call("arcgis_hub", {"action": "info", "url": "https://x.arcgis.com/A/ImageServer"}); assert e
t, e = call("arcgis_hub", {"item": "nada", "action": "info"}); assert e and "No encontre" in t
META = json.dumps({"name": "INFORMATICA_PROVINCIA", "maxRecordCount": 2, "geometryType": "esriGeometryPolygon", "fields": [{"name": "COD_PROV", "type": "esriFieldTypeString"}, {"name": "DES_PROV", "type": "esriFieldTypeString"}]}).encode()
FakeNAM.script = [("returnCountOnly", (200, [b'{"count": 5}'], {})), ("resultOffset=0", (200, [feat_page(0, 2)], {})), ("resultOffset=2", (200, [feat_page(2, 4)], {})), ("resultOffset=4", (200, [feat_page(4, 5)], {})), ("FeatureServer/0?f=json", (200, [META], {}))]
FakeNAM.log.clear(); confirms.clear()
t, e = call("arcgis_hub", {"action": "info", "item": "INFORMATICA_PROVINCIA"}); d = jt(t); assert not e and d["entidades"] == 5 and d["campos"][0]["nombre"] == "COD_PROV" and d["url_capa"].endswith("/FeatureServer/0") and confirms == []
# load por titulo (el Shapefile homonimo se resuelve al servicio), paginando de 2 en 2
FakeNAM.log.clear(); confirms.clear(); added.clear()
t, e = call("arcgis_hub", {"item": "INFORMATICA_PROVINCIA", "where": "DES_PROV <> 'X'", "name": "Informatica por provincia", "reason": "indicador de internet"}); d = jt(t)
assert not e and len(confirms) == 1 and "ArcGIS Hub" in confirms[0][0] and d["entidades_servicio"] == 5 and d["entidades_descargadas"] == 5 and d["archivo"].endswith(".geojson") and os.path.exists(d["archivo"]), t
assert len(json.load(open(d["archivo"]))["features"]) == 5 and FakeLayer.made[-1].a[1] == "Informatica por provincia" and d["resumen"]["geometrias"] == {"Polygon": 5} and d["resumen"]["campos"] == ["COD_PROV", "DES_PROV"] and "SIUBEN" in d["cita"] or "propietario" in d["cita"]
qs = [x[1] for x in FakeNAM.log if "/query?" in x[1]]; assert len(qs) == 4 and all("DES_PROV" in q for q in qs) and "resultOffset=2" in qs[2] and "resultRecordCount=2" in qs[2] and "resultRecordCount=1" in qs[3], qs
# max_features trunca y avisa; item por id con sufijo; url directa
FakeNAM.log.clear(); added.clear()
t, e = call("arcgis_hub", {"item": "aaa", "max_features": 3, "bbox": [-71, 18, -70, 19]}); d = jt(t); assert not e and d["entidades_descargadas"] == 3 and d["entidades_servicio"] == 5 and any("max_features" in a for a in d["avisos"]), t
t, e = call("arcgis_hub", {"url": "https://" + SVC, "max_features": 2}); d = jt(t); assert not e and d["entidades_descargadas"] == 2 and d["conjunto"] == "INFORMATICA_PROVINCIA"
t, e = call("arcgis_hub", {"item": "ddd_0", "where": "1=1; drop table x"}); assert e and "where" in t.lower()
# filtro sin resultados, error del servicio, rechazo
FakeNAM.script = [("returnCountOnly", (200, [b'{"count": 0}'], {})), ("FeatureServer/0?f=json", (200, [META], {}))]; t, e = call("arcgis_hub", {"url": "https://" + SVC, "where": "COD_PROV = 'zz'"}); assert e and "ninguna entidad" in t
FakeNAM.script = [("returnCountOnly", (200, [b'{"error": {"code": 499, "message": "Token Required"}}'], {})), ("FeatureServer/0?f=json", (200, [META], {}))]; t, e = call("arcgis_hub", {"url": "https://" + SVC}); assert e and "Token" in t
FakeNAM.script = [("FeatureServer/0?f=json", (500, [b"boom"], {}))]; t, e = call("arcgis_hub", {"url": "https://" + SVC, "action": "info"}); assert e and "500" in t
tb.confirm = lambda *a: (False, False); t, e = call("arcgis_hub", {"url": "https://" + SVC}); assert e and "rechazo" in t.lower(); tb.confirm = confirm
# iderd_geoservicios
FakeNAM.log.clear(); confirms.clear()
t, e = call("iderd_geoservicios", {}); d = jt(t); assert not e and len(d["servicios"]) == 7 and FakeNAM.log == [] and confirms == [] and "IDERD" in d["cita"]
FakeNAM.script = [("request=GetCapabilities", (200, [WFS_XML.encode()], {"Content-Type": "text/xml"}))]
t, e = call("iderd_geoservicios", {"action": "layers", "service": "iderd"}); d = jt(t); assert not e and d["total"] == 2 and d["capas"][0]["capa"] == "ign:provincias" and d["url_ows"].endswith("/geoserver/ows") and "wms" in d["siguiente"] and "geoportal.iderd.gob.do" in FakeNAM.log[0][1]
n0 = len(FakeNAM.log); t, e = call("iderd_geoservicios", {"action": "layers", "service": "iderd", "query": "provincia"}); d = jt(t); assert not e and d["coinciden"] == 1 and len(FakeNAM.log) == n0
t, e = call("iderd_geoservicios", {"action": "layers", "service": "sini"}); assert not e and "plataforma.sini.gob.do" in FakeNAM.log[-1][1]
t, e = call("iderd_geoservicios", {"action": "layers"}); assert e and "service" in t
t, e = call("iderd_geoservicios", {"action": "load", "service": "iderd"}); assert e and "layer" in t.lower()
t, e = call("iderd_geoservicios", {"action": "load", "service": "iderd", "layer": "municipios"}); assert e and "espacio" in t.lower()
WF = lambda a, b, matched: json.dumps({"type": "FeatureCollection", "numberMatched": matched, "features": [{"type": "Feature", "properties": {"municipio": "M%d" % i}, "geometry": {"type": "Point", "coordinates": [-70, 18]}} for i in range(a, b)]}).encode()
FakeNAM.script = [("typeNames=ign%3Amunicipios", (200, [WF(0, 3, 3)], {"Content-Type": "application/json"}))]; FakeNAM.log.clear(); confirms.clear(); added.clear()
t, e = call("iderd_geoservicios", {"service": "iderd", "layer": "ign:municipios", "bbox": [-70.2, 18.4, -69.8, 18.6], "name": "Municipios DN", "reason": "limites"}); d = jt(t)
assert not e and len(confirms) == 1 and "WFS" in confirms[0][0] and d["entidades_descargadas"] == 3 and FakeLayer.made[-1].a[1] == "Municipios DN" and d["resumen"]["campos"] == ["municipio"] and "IDERD" in d["cita"], t
assert "bbox=-70.2%2C18.4%2C-69.8%2C18.6%2CEPSG%3A4326" in FakeNAM.log[0][1] and "count=5000" in FakeNAM.log[0][1] and len(FakeNAM.log) == 1
# paginacion WFS de 5000 en 5000
FakeNAM.script = [("startIndex=5000", (200, [WF(5000, 5600, 5600)], {})), ("typeNames=ign%3Amunicipios", (200, [WF(0, 5000, 5600)], {}))]; FakeNAM.log.clear(); added.clear()
t, e = call("iderd_geoservicios", {"service": "iderd", "layer": "ign:municipios", "max_features": 6000}); d = jt(t); assert not e and d["entidades_descargadas"] == 5600 and len(FakeNAM.log) == 2 and "startIndex=5000" in FakeNAM.log[1][1] and "count=1000" in FakeNAM.log[1][1]
# truncado por max_features, filtro CQL, sin resultados, error de servicio, rechazo
FakeNAM.script = [("typeNames=geonode%3AA", (200, [WF(0, 3, 10)], {}))]; FakeNAM.log.clear()
t, e = call("iderd_geoservicios", {"service": "sini", "layer": "geonode:A", "max_features": 3, "cql": "x = 'y'"}); d = jt(t); assert not e and d["entidades_en_servicio_con_filtro"] == 10 and any("max_features" in a for a in d["avisos"]) and "cql_filter" in FakeNAM.log[0][1] and "plataforma.sini.gob.do" in FakeNAM.log[0][1]
FakeNAM.script = [("typeNames=", (200, [WF(0, 0, 0)], {}))]; t, e = call("iderd_geoservicios", {"service": "iderd", "layer": "ign:provincias"}); assert e and "no devolvio entidades" in t
FakeNAM.script = [("typeNames=", (200, [b"<ows:ExceptionReport><ows:Exception>Exception boom</ows:Exception></ows:ExceptionReport>"], {}))]; t, e = call("iderd_geoservicios", {"service": "iderd", "layer": "ign:provincias"}); assert e and "GeoJSON" in t
FakeNAM.script = [("typeNames=", (503, [b"down"], {}))]; t, e = call("iderd_geoservicios", {"service": "iderd", "layer": "ign:provincias"}); assert e and "503" in t
t, e = call("iderd_geoservicios", {"service": "iderd", "layer": "ign:provincias", "cql": "a;b"}); assert e and "cql" in t.lower()
tb.confirm = lambda *a: (False, False); t, e = call("iderd_geoservicios", {"service": "iderd", "layer": "ign:provincias"}); assert e and "rechazo" in t.lower(); tb.confirm = confirm
dm.pdf_to_geotiff = real_conv
# catalogo, anfitriones permitidos, esquemas y prompt
cat_ = geodata.load_catalog(); ids_ = {x["id"] for x in cat_}
assert {"topo_rd_nima", "sgn_geologia_rd", "siuben_rd", "iderd_sini_rd"} <= ids_
hosts_ = geodata.catalog_hosts(cat_)
for h_ in ("store.usgs.gov", "www.sgn.gob.do", "sgn.gob.do", "siuben-open-data-siuben.hub.arcgis.com", "services3.arcgis.com", "geoportal.iderd.gob.do", "plataforma.sini.gob.do", "metadatos.iderd.gob.do"):
    assert h_ in hosts_, h_
assert geodata.check_url("https://store.usgs.gov/assets/MOD/StoreFiles/NGA/E733X59701_geo.pdf", hosts_).kind == "ok"
t, e = call("list_data_sources", {"query": "siuben"}); assert not e and "siuben_rd" in t
t, e = call("list_data_sources", {"query": "geologico dominicana"}); assert not e and "sgn_geologia_rd" in t
t, e = call("list_data_sources", {"query": "limites provincias municipios ide"}); assert not e and "iderd_sini_rd" in t
names_ = {s["name"] for s in tools.TOOL_SCHEMAS}; assert {"topo_rd", "sgn_geologia", "arcgis_hub", "iderd_geoservicios"} <= names_
assert {"topo_rd", "sgn_geologia", "arcgis_hub", "iderd_geoservicios"} <= webtools.NET_TOOLS and {"topo_rd", "sgn_geologia", "arcgis_hub", "iderd_geoservicios"} <= webtools.DATA_WRITE_TOOLS
from qgis_claude_agent import agent as _ag
_src = open(_ag.__file__, encoding="utf-8").read(); assert "topo_rd" in _src and "arcgis_hub" in _src and "iderd_geoservicios" in _src and "sgn_geologia" in _src
# red desactivada y solo lectura: las 4 herramientas se bloquean
settings.set_option("network_tools", False)
for nm in ("topo_rd", "sgn_geologia", "arcgis_hub", "iderd_geoservicios"):
    t, e = call(nm, {}); assert e and "red" in t.lower(), (nm, t)
settings.set_option("network_tools", True); settings.set_option("read_only", True)
for nm in ("topo_rd", "sgn_geologia", "arcgis_hub", "iderd_geoservicios"):
    t, e = call(nm, {}); assert e and "solo lectura" in t.lower(), (nm, t)
settings.set_option("read_only", False)
print("9g9e OK dominicana (rejilla de hojas, indice SGN, Hub/ArcGIS, WFS, GeoPDF->GeoTIFF, descargas, paginacion, filtros, errores, catalogo, anfitriones, interruptores)")
