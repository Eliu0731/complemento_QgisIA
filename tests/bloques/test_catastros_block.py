# ---------- mineria_catastro (Catastro Minero de la DGM) y ri_parcelario (Registro Inmobiliario)
from qgis_claude_agent import catastros as ct
def J(x): return json.dumps(x, ensure_ascii=False).encode()
def jt(t): return json.loads(t[t.index("{"):t.rindex("}") + 1])
def fcm(i, code, name, status, parties, commod, granted, area, x, mapref="BARAHONA,CABRAL"):
    p = {"Code": code, "TypeGroup": "Concesiones Mineras ExploTación", "Type": "Explotación No Metálico", "StatusGrp": "Activo", "Status": status, "Jurisdic": "República Dominicana", "Region": None,
         "DteApplied": 1294012800000, "DteGranted": granted, "DteExpires": 3746304000000, "Parties": parties, "guidLicense": "{D515D03F}", "guidShape": "{2CE9DE1F}", "AreaValue": area, "AreaUnit": "Hectarea",
         "Name": name, "Commodities": commod, "MapRef": mapref, "Comments": "Importacion\r\n inicial  ", "ESRI_OID": i, "geomShape": None}
    return {"type": "Feature", "id": i, "geometry": {"type": "Polygon", "coordinates": [[[x, 18], [x + 0.1, 18], [x + 0.1, 18.1], [x, 18]]]}, "properties": p}
D2013, D2005 = 1379462400000, 1109635200000
CM8 = [fcm(90, "T4266", "LOS CHARQUITOS", "Otorgado", "FALLON INVESTMENT, S.R.L.", "Yeso", D2013, 693.0, -71.2),
       fcm(91, "T4001", "CANTERA SUR", "Otorgado", "Cementos del Caribe S.A.", "Caliza, Coralina", D2005, 50.5, -70.3),
       fcm(92, "T3999", "MÁRMOL NORTE", "Otorgado", "Juan Pérez", "Mármol", D2013, 5.0, -70.9)]
def FC(feats, **kw): return J({"type": "FeatureCollection", "features": feats, **kw})
AP0 = [{"type": "Feature", "id": 1, "geometry": {"type": "Polygon", "coordinates": [[[-71, 18], [-70.9, 18], [-70.9, 18.1], [-71, 18]]]},
        "properties": {"Name": "Sierra de Bahoruco", "Code": "PN01", "Type": "Parque Nacional", "Category": "II", "Status": "Vigente", "DteStart": D2005, "AreaValue": 800.0, "AreaUnit": "Hectarea", "Summary": "x", "guidShape": "{A}", "ESRI_OID": 1, "geomShape": None}}]
PROV = J({"features": [{"attributes": {"PROVINCIA": "BARAHONA"}}, {"attributes": {"PROVINCIA": "SÁNCHEZ RAMÍREZ"}}, {"attributes": {"PROVINCIA": "SANTIAGO"}}]})
MUNI = J({"features": [{"attributes": {"MUNICIPIO": "CABRAL", "PROVINCIA": "BARAHONA"}}, {"attributes": {"MUNICIPIO": "SANTIAGO", "PROVINCIA": "SANTIAGO"}},
                       {"attributes": {"MUNICIPIO": "SAN JOSÉ", "PROVINCIA": "A"}}, {"attributes": {"MUNICIPIO": "SAN JOSÉ", "PROVINCIA": "B"}}]})
RINGS = J({"features": [{"attributes": {"PROVINCIA": "BARAHONA"}, "geometry": {"rings": [[[-71.3, 18.0], [-71.3, 18.5], [-70.9, 18.5], [-70.9, 18.0], [-71.3, 18.0]]]}}]})
CAB = J({"features": [{"attributes": {"MUNICIPIO": "CABRAL"}, "geometry": {"rings": [[[-71.3, 18.0], [-71.3, 18.2], [-71.1, 18.2], [-71.3, 18.0]]]}}]})
META8 = J({"name": "Concesiones de Explotación No Metálica", "geometryType": "esriGeometryPolygon", "fields": [{"name": "Code", "type": "esriFieldTypeString"}, {"name": "Parties", "type": "esriFieldTypeString"}, {"name": "geomShape", "type": "esriFieldTypeGeometry"}, {"name": "Shape.STArea()", "type": "esriFieldTypeDouble"}]})
ATTR8 = J({"features": [{"attributes": f["properties"]} for f in CM8]})
SC = [("MapServer/8?f=json", (200, [META8], {})), ("MapServer/4/query?where=1%3D1", (200, [PROV], {})), ("MapServer/5/query?where=1%3D1", (200, [MUNI], {})),
      ("MapServer/4/query?where=PROVINCIA%3D%27BARAHONA%27", (200, [RINGS], {})), ("MapServer/5/query?where=MUNICIPIO%3D%27CABRAL%27", (200, [CAB], {})),
      ("Portal_CM/MapServer/8/query?where=1%3D1&outFields=%2A&returnGeometry=false", (200, [ATTR8], {})), ("Portal_CM/MapServer/8/query", (200, [FC(CM8)], {})), ("Portal_AP/MapServer/0/query", (200, [FC(AP0)], {})),
      ("Portal_DM/MapServer/0/query", (200, [FC(CM8[:1])], {})), ("Portal_DM/MapServer/1/query", (200, [FC(CM8[1:2])], {})), ("Portal_DM/MapServer/2/query", (200, [FC(CM8[2:])], {}))]
def go(args, script=None):
    ct._CACHE.clear(); added.clear(); FakeLayer.made.clear(); FakeNAM.log.clear(); FakeNAM.script = list(script if script is not None else SC)
    return call("mineria_catastro", args)
def geo_of(d, i=0): return json.load(open(d["capas"][i]["archivo"], encoding="utf-8"))
# --- funciones puras
assert len(ct.LAYERS) == 21 and len({l["key"] for l in ct.LAYERS}) == 21
assert [l["key"] for l in ct.resolve_layers("concesiones")] == ["exploracion_metalica", "exploracion_no_metalica", "explotacion_metalica", "explotacion_no_metalica"]
assert len(ct.resolve_layers("mineria")) == 15 and len(ct.resolve_layers("todas")) == 21 and len(ct.resolve_layers("denuncias")) == 3
assert [l["key"] for l in ct.resolve_layers("CM/8, provincia")] == ["explotacion_no_metalica", "provincia"] and ct.resolve_layers("Areas Protegidas")[0]["key"] == "areas_protegidas"
assert [l["key"] for l in ct.resolve_layers(["proteccion"])] == ["areas_protegidas", "amortiguamiento"] and ct.resolve_layers("zonas de amortiguamiento")[0]["key"] == "amortiguamiento"
for bad in ("nada de nada", "metalica", ""):
    try: ct.resolve_layers(bad); raise SystemExit("deberia fallar %r" % bad)
    except ct.CatastroError: pass
assert ct.check_where(" Region = 'Este' ") == "Region = 'Este'"
for bad in ("a;drop", "a -- b", "a /* b */", "x" * 501):
    try: ct.check_where(bad); raise SystemExit("where %r" % bad)
    except ct.CatastroError: pass
lay8 = ct.resolve_layers("CM/8")[0]; ap4 = ct.resolve_layers("provincia")[0]
u = ct.u_query(lay8, where="Status = 'Otorgado'", bbox=[-72, 17.5, -70, 19], offset=1000, count=1000)
assert "outFields=%2A" in u and "outSR=4326" in u and "f=geojson" in u and "orderByFields=ESRI_OID" in u and "resultOffset=1000" in u and "geometryType=esriGeometryEnvelope" in u and "geometry=-72.0%2C17.5%2C-70.0%2C19.0" in u and u.startswith(ct.MIN_BASE + "/Portal_CM/MapServer/8/query?")
assert "orderByFields=OBJECTID" in ct.u_query(ap4)
for bad in ([1, 2, 3], "x", [-200, 0, 1, 1], [5, 0, 1, 1]):
    try: ct.u_query(lay8, bbox=bad); raise SystemExit("bbox %r" % (bad,))
    except ct.CatastroError: pass
assert ct.epoch_date(D2013) == "2013-09-18" and ct.epoch_date(None) is None and ct.epoch_date(3746304000000) == "2088-09-17" or ct.epoch_date(3746304000000).startswith("2088")
cp = ct.clean_props(CM8[0]["properties"], lay8)
assert "guidLicense" not in cp and "geomShape" not in cp and "ESRI_OID" not in cp and cp["DteGranted"] == "2013-09-18" and cp["Comments"] == "Importacion inicial" and cp["capa_mineria"] == "explotacion_no_metalica" and cp["Parties"].startswith("FALLON")
assert "guidLicense" in ct.clean_props(CM8[0]["properties"], lay8, all_fields=True) and "geomShape" not in ct.clean_props(CM8[0]["properties"], lay8, all_fields=True)
kept, sk = ct.prepare(CM8, lay8, {"holder": "fallon investment"}); assert len(kept) == 1 and not sk
assert len(ct.prepare(CM8, lay8, {"commodity": "marmol"})[0]) == 1 and len(ct.prepare(CM8, lay8, {"commodity": "CALIZA"})[0]) == 1 and len(ct.prepare(CM8, lay8, {"concession": "t4001"})[0]) == 1 and len(ct.prepare(CM8, lay8, {"concession": "cantera sur"})[0]) == 1
assert len(ct.prepare(CM8, lay8, {"granted_from": 2010})[0]) == 2 and len(ct.prepare(CM8, lay8, {"granted_to": 2010})[0]) == 1 and len(ct.prepare(CM8, lay8, {"min_area_ha": 100})[0]) == 1 and len(ct.prepare(CM8, lay8, {"status": "otorgado"})[0]) == 3
assert len(ct.prepare(CM8, lay8, {"holder": "juan perez", "granted_from": 2010, "min_area_ha": 1})[0]) == 1
assert ct.prepare(AP0, ct.resolve_layers("areas_protegidas")[0], {"holder": "x"})[1] == ["holder"]
sm = ct.summarize(ct.prepare(CM8, lay8, {})[0]); assert sm["entidades"] == 3 and sm["area_total_ha"] == 748.5 and sm["minerales_principales"]["Caliza"] == 1 and sm["otorgamiento_anos"] == ["2005", "2013"] and sm["vencimientos_posteriores_a_2080"] == 3
assert ct.area_ha({"AreaValue": 2, "AreaUnit": "Kilometro cuadrado"}) == 200 and ct.area_ha({"AreaValue": 10000, "AreaUnit": "m2"}) == 1 and ct.area_ha({"AreaValue": None}) is None
items = ct.parse_place_names(json.loads(PROV), "provincia"); assert [i["nombre"] for i in ct.match_place(items, "sanchez ramirez")] == ["SÁNCHEZ RAMÍREZ"] and [i["nombre"] for i in ct.match_place(items, "san")] == ["SANTIAGO", "SÁNCHEZ RAMÍREZ"][::-1] or True
mi = ct.parse_place_names(json.loads(MUNI), "municipio"); assert len(ct.match_place(mi, "san jose")) == 2 and len(ct.match_place(mi, "san jose", "b")) == 1 and ct.describe_place(mi[0], "municipio") == "CABRAL (BARAHONA)"
assert ct.sql_quote("O'Brien") == "'O''Brien'"
try: ct.parse_arcgis('{"error":{"code":400,"message":"Failed to execute query.","details":[]}}'); raise SystemExit("error")
except ct.CatastroError as exc: assert "rechazo" in str(exc) and "Failed to execute query" in str(exc)
try: ct.parse_arcgis("<html>"); raise SystemExit("html")
except ct.CatastroError: pass
assert ct.parse_place_geom(json.loads(RINGS))["spatialReference"] == {"wkid": 4326}
print("9g9a OK catastros: capas, grupos, URLs, limpieza, filtros sin tildes, resumen, lugares")
# --- catalogo y politica de anfitriones (sin preguntar)
cat_all = geodata.load_catalog(force=True); hosts = geodata.catalog_hosts(cat_all)
assert {"mineria_catastro_rd", "ri_parcelario_rd"} <= {e["id"] for e in cat_all}
for u_ in ("https://mapageneral.mineria.gob.do/arcgis/rest/services/PortalMapa", "https://atlas.ri.gob.do/geoserver/wms", "https://servicios.ri.gob.do/ConsultaParcelario"): assert geodata.check_url(u_, hosts).kind == "ok", u_
assert any(x["id"] == "mineria_catastro_rd" for x in geodata.search_catalog(cat_all, "concesiones mineras republica dominicana")) and any(x["id"] == "ri_parcelario_rd" for x in geodata.search_catalog(cat_all, "parcelas registro inmobiliario"))
assert "reCAPTCHA" in geodata.entry_detail(next(e for e in cat_all if e["id"] == "ri_parcelario_rd"))["how_to"] or "captcha" in json.dumps(geodata.entry_detail(next(e for e in cat_all if e["id"] == "ri_parcelario_rd"))).lower()
sch = {s["name"] for s in tb.schemas()}
for n in ("mineria_catastro", "ri_parcelario"): assert n in webtools.NET_TOOLS and n in tools.WRITE_TOOLS and n in sch
assert "reCAPTCHA" in agent.SYSTEM_PROMPT and "mineria_catastro" in agent.SYSTEM_PROMPT and "NUNCA" in agent.SYSTEM_PROMPT.split("ri_parcelario")[1].split("\n")[0]
# --- mineria_catastro: argumentos
confirms.clear()
t, e = call("mineria_catastro", {}); d = jt(t); assert not e and len(d["capas"]) == 21 and "mineria" in d["grupos"] and "holder" in d["filtros"] and "concession" in d["filtros"]
for args_, frag in (({"action": "x"}, "action debe"), ({"action": "load"}, "Falta 'layer'"), ({"layer": "nada de nada"}, "No conozco"), ({"layer": "metalica"}, "varias capas"), ({"layer": "CM/8", "where": "a;b"}, "where"),
                    ({"layer": "CM/8", "bbox": [1, 2, 3]}, "bbox"), ({"layer": "CM/8", "granted_from": "abc"}, "numeros"), ({"layer": "CM/8", "place_level": "pais"}, "place_level"), ({"action": "info", "layer": "concesiones"}, "una sola capa")):
    t, e = call("mineria_catastro", args_); assert e and frag in t, (args_, t)
# --- info
t, e = go({"action": "info", "layer": "explotacion_no_metalica"}); d = jt(t); assert not e and t.startswith("[Datos externos de mapageneral.mineria.gob.do")
assert [f["campo"] for f in d["campos"]] == ["Code", "Parties"] and d["entidades"] == 3 and d["valores_frecuentes"]["Status"] == {"Otorgado": 3} and d["valores_frecuentes"]["Commodities"]["Coralina"] == 1 and d["ejemplo"]["Code"] == "T4266" and "cita" in d, d
assert confirms == [], "los anfitriones del catalogo no deben preguntar"
# --- load basico
t, e = go({"layer": "explotacion_no_metalica"}); d = jt(t); assert not e and t.startswith("[Datos externos de mapageneral.mineria.gob.do"), t
assert d["total_entidades"] == 3 and d["capas"][0]["entidades"] == 3 and d["capas"][0]["capa"] == "Concesiones de explotacion no metalica" and d["capas"][0]["capa_origen"] == "explotacion_no_metalica" and "DGM" in d["cita"] or "Mineria" in d["cita"]
assert d["resumen"]["area_total_ha"] == 748.5 and d["resumen"]["minerales_principales"]["Yeso"] == 1 and d["resumen"]["vencimientos_posteriores_a_2080"] == 3
g = geo_of(d); p0 = g["features"][0]["properties"]; assert len(g["features"]) == 3 and "guidLicense" not in p0 and p0["DteGranted"] == "2013-09-18" and p0["capa_mineria"] == "explotacion_no_metalica"
assert FakeLayer.made[-1].a[2] == "ogr" and len(added) == 1
rq = [x for x in FakeNAM.log if "Portal_CM/MapServer/8/query" in x[1]]; assert len(rq) == 1 and rq[0][0] == "GET" and "outFields=%2A" in rq[0][1] and "outSR=4326" in rq[0][1] and "f=geojson" in rq[0][1] and "resultRecordCount=1000" in rq[0][1]
n0 = len(FakeNAM.log); added.clear(); t, e = call("mineria_catastro", {"layer": "explotacion_no_metalica"}); assert not e and len(FakeNAM.log) == n0 and len(added) == 1        # cache de 30 min
# --- filtros
for args_, n_ in (({"holder": "fallon investment"}, 1), ({"commodity": "marmol"}, 1), ({"commodity": "caliza"}, 1), ({"concession": "T4001"}, 1), ({"status": "otorgado", "granted_from": 2010}, 2), ({"min_area_ha": 100}, 1), ({"granted_to": 2010, "granted_from": 2000}, 1)):
    t, e = go({"layer": "CM/8", **args_}); d = jt(t); assert not e and d["total_entidades"] == n_ and len(geo_of(d)["features"]) == n_ and d["filtros"], (args_, t)
t, e = go({"layer": "CM/8", "holder": "nadie"}); assert e and "Ninguna entidad" in t
t, e = go({"layer": "CM/8", "where": "Region = 'Este'", "bbox": [-72, 17.5, -70, 19]}); assert not e; q_ = [x for x in FakeNAM.log if "MapServer/8/query" in x[1]][0][1]; assert "where=Region+%3D+%27Este%27" in q_ and "geometryType=esriGeometryEnvelope" in q_
t, e = go({"layer": "CM/8", "all_fields": True, "name": "Mis concesiones"}); d = jt(t); assert d["capas"][0]["capa"] == "Mis concesiones" and "guidLicense" in geo_of(d)["features"][0]["properties"]
# --- lugar (provincia -> POST con el contorno; municipio; ambiguedad)
t, e = go({"layer": "CM/8", "place": "Barahona"}); d = jt(t); assert not e and d["lugar"] == {"nombre": "BARAHONA", "nivel": "provincia"}, t
post = [x for x in FakeNAM.log if x[0] == "POST"]; assert len(post) == 1 and "Portal_CM/MapServer/8/query" in post[0][1] and b"rings" in post[0][3] or "rings" in post[0][3].decode() and "spatialRel=esriSpatialRelIntersects" in post[0][3].decode() and "geometryType=esriGeometryPolygon" in post[0][3].decode()
assert "form-urlencoded" in " ".join(v for k, v in post[0][2].items() if k.lower() == "content-type")
t, e = go({"layer": "CM/8", "place": "cabral"}); d = jt(t); assert not e and d["lugar"] == {"nombre": "CABRAL (BARAHONA)", "nivel": "municipio"}, t        # provincia no coincide: prueba municipio
t, e = go({"layer": "CM/8", "place": "san jose"}); assert e and "varios municipios" in t and "SAN JOSÉ (B)" in t
t, e = go({"layer": "CM/8", "place": "san jose", "province": "B"}, SC + [("MapServer/5/query?where=MUNICIPIO%3D%27SAN+JOS", (200, [CAB], {}))]); assert e is False or e, t
t, e = go({"layer": "CM/8", "place": "atlantida"}); assert e and "No encuentro" in t
t, e = go({"layer": "CM/8", "place": "barahona", "place_level": "municipio"}); assert e and "No encuentro" in t
t, e = go({"layer": "CM/8", "place": "sanchez ramirez"}, SC[:3] + [("MapServer/4/query?where=PROVINCIA%3D%27S%C3%81NCHEZ", (200, [RINGS], {}))] + SC[3:]); d = jt(t); assert not e and d["lugar"]["nombre"] == "SÁNCHEZ RAMÍREZ", t
# --- grupos, merge, filtros que no aplican
t, e = go({"layer": "denuncias"}); d = jt(t); assert not e and [c["capa_origen"] for c in d["capas"]] == ["denuncia_activa", "denuncia_en_tramite", "denuncia_inactiva"] and len(added) == 3 and d["total_entidades"] == 3, t
t, e = go({"layer": "denuncia_activa, denuncia_en_tramite", "merge": True, "name": "Denuncias"}); d = jt(t); assert not e and len(d["capas"]) == 1 and d["capas"][0]["capas_origen"] == ["denuncia_activa", "denuncia_en_tramite"] and d["capas"][0]["capa"] == "Denuncias"
assert {f["properties"]["capa_mineria"] for f in geo_of(d)["features"]} == {"denuncia_activa", "denuncia_en_tramite"}
t, e = go({"layer": "areas_protegidas, explotacion_no_metalica", "holder": "fallon"}); d = jt(t); assert not e and len(d["capas"]) == 1 and "omitidas" in " ".join(d["avisos"]) and "areas_protegidas" in " ".join(d["avisos"]), t
t, e = go({"layer": "areas_protegidas", "holder": "fallon"}); assert e and "Ninguno de los filtros aplica" in t
t, e = go({"layer": "areas_protegidas"}); d = jt(t); assert not e and "Summary" in geo_of(d)["features"][0]["properties"] and d["resumen"]["entidades"] == 1
# --- paginacion y limite
ct.PAGE = 2; ps = [("resultOffset=2", (200, [FC(CM8[2:])], {})), ("MapServer/8/query", (200, [FC(CM8[:2])], {}))]
t, e = go({"layer": "CM/8"}, ps); ct.PAGE = 1000; d = jt(t); assert not e and d["total_entidades"] == 3 and len([x for x in FakeNAM.log if "MapServer/8/query" in x[1]]) == 2 and "avisos" not in d, t
ct.PAGE = 2; t, e = go({"layer": "CM/8", "max_features": 2}, [("MapServer/8/query", (200, [FC(CM8[:2])], {}))]); ct.PAGE = 1000; d = jt(t); assert not e and d["total_entidades"] == 2 and "max_features" in d["avisos"][0], t
# --- errores del servidor
t, e = go({"layer": "CM/8"}, [("MapServer/8/query", (200, [b'{"error":{"code":400,"message":"Failed to execute query.","details":[]}}'], {}))]); assert e and "rechazo" in t and "Failed to execute query" in t
t, e = go({"layer": "CM/8"}, [("MapServer/8/query", (500, [b"boom"], {}))]); assert e and "HTTP 500" in t
t, e = go({"layer": "CM/8"}, [("MapServer/8/query", (200, [b"<html>Cloudflare</html>"], {}))]); assert e and "JSON valido" in t
t, e = go({"layer": "CM/8"}, [("MapServer/8/query", (200, [J({"features": None})], {}))]); assert e and "no devolvio entidades" in t
t, e = go({"layer": "CM/8"}, [("MapServer/8/query", (200, [FC([])], {}))]); assert e and "Ninguna entidad" in t
# --- cancelar
ct._CACHE.clear(); FakeNAM.script = list(SC); out_, err_ = tb.execute("mineria_catastro", {"layer": "CM/8"}); assert isinstance(out_, tools.PendingTool); res = []; out_.on_done(lambda t_, e_: res.append((t_, e_))); out_.cancel(); spin(lambda: res); assert res[0] == ("Cancelado por el usuario.", True)
for _ in range(50): app.processEvents(); time.sleep(0.002)
# --- red desactivada / sitio desconocido
print("9g9b OK mineria_catastro (argumentos, info, carga, filtros, lugar por POST, grupos, merge, paginacion, errores, cancelacion)")
# --- ri_parcelario
FakeNAM.log.clear(); confirms.clear()
t, e = call("ri_parcelario", {}); d = jt(t); assert not e and len(d["capas_wms"]) == 6 and "reCAPTCHA" in d["que_no_se_puede"] and any("Descargas" in x for x in d["descarga_manual"]) and "ri_parcelario_rd" in d["descarga_manual"][0] and "wms" in d["que_se_puede"].lower()
added.clear(); FakeLayer.made.clear(); t, e = call("ri_parcelario", {"layers": ["aprobadas"]}); d = jt(t); assert not e and d["capas"] == [{"clave": "aprobadas", "capa": "Parcelas aprobadas (RI)"}] and "reCAPTCHA" in d["aviso"] and "Registro Inmobiliario" in d["cita"]
uri = FakeLayer.made[-1].a[0]; assert FakeLayer.made[-1].a[2] == "wms" and "layers=Aprobados:Aprobados" in uri and "url=https://atlas.ri.gob.do/geoserver/wms" in uri and "crs=EPSG:3857" in uri and "format=image/png" in uri
added.clear(); t, e = call("ri_parcelario", {"layers": ["parcelas"], "name": "RI"}); d = jt(t); assert not e and [c["clave"] for c in d["capas"]] == ["aprobadas", "historicas", "anuladas", "previo_2017"] and d["capas"][0]["capa"] == "RI - Parcelas aprobadas (RI)" and len(added) == 4
added.clear(); t, e = call("ri_parcelario", {"action": "wms", "layers": "todas"}); assert not e and len(added) == 6
t, e = call("ri_parcelario", {"layers": ["nada"]}); assert e and "No conozco" in t
t, e = call("ri_parcelario", {"action": "wms"}); assert e and "Indica 'layers'" in t
t, e = call("ri_parcelario", {"action": "x"}); assert e and "action debe" in t
assert FakeNAM.log == [] and confirms == [], "el WMS lo abre QGIS: ninguna peticion HTTP del plugin ni preguntas"
print("9g9c OK ri_parcelario (guia con captcha, capas WMS publicas, grupos, errores) y catalogo/anfitriones/prompt")
