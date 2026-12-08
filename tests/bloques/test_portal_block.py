# ---------- portal_geoestadistico (Portal Geoestadistico de la ONE)
from qgis_claude_agent import portalone as po
def J(x): return json.dumps(x, ensure_ascii=False).encode()
def env(body): return {"header": {"name": "Gestor de datos estadisticos", "success": True, "code": 200}, "body": body}
IND = [
    {"id": 235, "descripcion": "Matrimonios registrados, por año de registro y tipo de matrimonio, según provincia", "definicion": "Número de matrimonios civiles", "unidad_de_medida": "Personas",
     "publicado": True, "indicador_listo": True, "fecha_ultima_actualizacion_revision": "2025-06-09T03:00:00Z", "tipo_dato": "Registros administrativos", "dimensiones_asociadas": [34, 1550, 7174]},
    {"id": 36, "descripcion": "Población total por sexo y zona de residencia, según provincia", "definicion": "Habitantes", "unidad_de_medida": "Personas", "publicado": True, "indicador_listo": True},
    {"id": 99, "descripcion": "Indicador viejo de matrimonios (a eliminar)", "definicion": "", "unidad_de_medida": "", "publicado": False},
    {"id": 50, "descripcion": "Vías de acceso según municipio", "definicion": "", "unidad_de_medida": "Km", "publicado": True, "indicador_listo": False},
]
TREE = env([{"area_id": 29, "order": -999, "name": "Densidad Poblacional", "children": [{"indicator_id": 36, "name": "Población total"}]},
            {"area_id": 30, "name": "Estadísticas vitales", "children": [{"area_id": 31, "name": "Matrimonios", "children": [{"indicator_id": 235, "name": "Matrimonios registrados"}]}]}])
DS = {"total": 3, "datasets": [
    {"pk": "21", "alternate": "geonode:provincias_rd", "title": "Provincias 2021", "abstract": "<p>L&iacute;mites&nbsp;provinciales</p>", "category": {"identifier": "boundaries"}, "keywords": [{"name": "geoportal_onerd"}], "date": "2025-01-01T00:00:00Z", "subtype": "vector"},
    {"pk": "54", "alternate": "geonode:sismos", "title": "Sismos 2021", "abstract": "", "category": {"identifier": "geoscientificInformation"}, "keywords": []},
    {"pk": "60", "alternate": "geonode:sismos2023", "title": "Sismos 2023", "abstract": "", "category": {"identifier": "geoscientificInformation"}, "keywords": []}]}
MAP = {"id": 2, "atributos": {"geospatial_dimensions": {"1550": {"geometry": "provincias_rd", "fields": {"es": [{"field": "name_es", "label": "Provincia"}]}, "join_mode": "id"},
                                                        "68": {"geometry": "municipio_rd", "fields": {"es": [{"field": "name_es", "label": "Municipio"}]}}}}}
DIMS = env({"indicator_id": 235, "dimensions": [
    {"id": 34, "name": "Años", "type": 2, "members": [{"id": 41, "code": "2001", "name": "2001", "order": 13, "members": []}, {"id": 42, "code": "2002", "name": "2002", "order": 14, "members": []}]},
    {"id": 1550, "name": "Provincia", "type": 1, "members": [{"id": 1584, "code": "0502", "name": "AZUA", "members": []}, {"id": 1583, "code": "0603", "name": "BAORUCO", "members": []}, {"id": 1587, "code": "0604", "name": "BARAHONA", "members": []}]},
    {"id": 7174, "name": "Tipo de matrimonio", "type": 3, "members": [{"id": 7177, "code": "", "name": "Canónico", "members": []}]}]})
META = env({"metadata": {"indicator_id": "235", "indicator_name": "Matrimonios registrados, por año y tipo, según provincia", "area": ["Estadísticas vitales"], "note": None, "unit": "Personas",
                         "definition": "Matrimonios civiles", "calculation_methodology": "Conteo", "decimals": "0", "last_update": "2025-06-09 03:00:00+00:00"}})
def rec(i, y, ym, g, gc, gn, v): return {"id": i, "value": v, "qualitative_value": None, "source_id": 6, "dim_34": y, "code_34": ym, "path_34": ym, "dim_1550": g, "code_1550": gc, "path_1550": gn, "dim_7174": 7177, "code_7174": "", "path_7174": "Canónico"}
RECS = env({"data": [rec(1, 41, "2001", 1584, "0502", "AZUA", 75.0), rec(2, 41, "2001", 1583, "0603", "BAORUCO", 18.0), rec(3, 41, "2001", 1587, "0604", "BARAHONA", 22.0),
                     rec(4, 42, "2002", 1584, "0502", "AZUA", 80.0), rec(5, 42, "2002", 1583, "0603", "BAORUCO", 20.0), rec(6, 42, "2002", 1587, "0604", "BARAHONA", None)]})
def poly(i, code, name, x): return {"type": "Feature", "id": f"provincias_rd.{i}", "geometry": {"type": "MultiPolygon", "coordinates": [[[[x, 18], [x + 1, 18], [x + 1, 19], [x, 18]]]]}, "properties": {"cod_geogra": code, "id": i, "name_es": name, "ogc_fid": i}}
WFS = {"type": "FeatureCollection", "features": [poly(1584, "0502", "AZUA", -71), poly(1583, "0603", "BAORUCO", -72), poly(1587, "0604", "BARAHONA", -71.5), poly(1573, "0109", "ESPAILLAT", -70)]}
CAPS = ('<?xml version="1.0"?><wfs:WFS_Capabilities xmlns:wfs="http://www.opengis.net/wfs/2.0"><FeatureTypeList>'
        '<FeatureType><Name>geonode:provincias_rd</Name><Title>Provincias</Title></FeatureType><FeatureType><Name>geonode:sismos</Name></FeatureType></FeatureTypeList></wfs:WFS_Capabilities>').encode()
BASE_SCRIPT = [("/indicator?format=json", (200, [J(env(IND))], {})), ("thematic-tree", (200, [J(TREE)], {})), ("/api/v2/datasets", (200, [J(DS)], {})), ("/map/2", (200, [J(MAP)], {})),
               ("235/dimensions", (200, [J(DIMS)], {})), ("235/metadata", (200, [J(META)], {})), ("235/records", (200, [J(RECS)], {})), ("provincias_rd", (200, [J(WFS)], {})), ("GetCapabilities", (200, [CAPS], {}))]
def jt(t): return json.loads(t[t.index("{"):t.rindex("}") + 1])
# --- funciones puras
assert po.norm("Población Año-2022") == "poblacion ano 2022" and po.natural_key("2010") < po.natural_key("2022") and po.natural_key("T2") < po.natural_key("T10")
assert po.tree_paths(TREE) == {36: "Densidad Poblacional", 235: "Estadísticas vitales > Matrimonios"}, po.tree_paths(TREE)
assert po.geo_dims(MAP) == {1550: {"capa": "geonode:provincias_rd", "etiqueta": "Provincia"}, 68: {"capa": "geonode:municipio_rd", "etiqueta": "Municipio"}}
dm = po.parse_dimensions(DIMS); assert [d["nombre"] for d in dm] == ["Años", "Provincia", "Tipo de matrimonio"] and len(dm[1]["miembros"]) == 3
rows = po.parse_records(RECS); assert len(rows) == 6 and rows[0]["dims"][1550] == (1584, "0502", "AZUA") and rows[5]["valor"] is None
assert po.resolve_filters(dm, {"Años": ["2001"]}) == {34: {41}} and po.resolve_filters(dm, {"34": 42, "provincia": "azua"}) == {34: {42}, 1550: {1584}}
for bad in ({"Color": "x"}, {"Años": ["1999"]}, {"Pro": "x"}):
    try: po.resolve_filters(dm, bad); raise SystemExit("deberia fallar %r" % bad)
    except po.PortalError: pass
assert len(po.apply_filters(rows, {34: {41}})) == 3 and po.keep_latest(rows, 34)[1] == "2002" and len(po.keep_latest(rows, 34)[0]) == 3
cols, tab, info = po.pivot(rows, 1550, dm); assert [c[1] for c in cols] == ["2001", "2002"] and [c[0] for c in cols] == ["v_2001", "v_2002"] and tab[1584]["vals"] == {"2001": 75.0, "2002": 80.0}
assert info["dimensiones_columnas"] == ["Años"] and info["constantes"] == {"Tipo de matrimonio": "Canónico"} and tab[1587]["vals"]["2002"] is None
try: po.pivot(rows, 1550, dm, max_cols=1); raise SystemExit("max_cols")
except po.PortalError as exc: assert "Acota" in str(exc)
feats, st = po.join_features([json.loads(json.dumps(f)) for f in WFS["features"]], cols, tab)
assert st["poligonos"] == 4 and st["unidos"] == 3 and st["sin_dato"] == 1 and st["datos_sin_poligono"] == 0 and feats[0]["properties"]["v_2001"] == 75.0 and feats[3]["properties"]["v_2001"] is None
# union por codigo cuando el id no coincide
alt = [{"type": "Feature", "geometry": None, "properties": {"id": 9, "cod_geogra": "0502"}}]; f2, s2 = po.join_features(alt, cols, tab); assert s2["unidos"] == 1 and f2[0]["properties"]["v_2002"] == 80.0
csv_text = po.long_csv(rows, dm, 1550); assert csv_text.splitlines()[0].startswith("Provincia,codigo_Provincia,Años,codigo_Años") and "AZUA,0502,2001,2001,Tipo de matrimonio" not in csv_text and len(csv_text.splitlines()) == 7
u = po.u_wfs("geonode:provincias_rd", [-70.6, 19.3, -70.4, 19.5], "name_es='SANTIAGO'", 5, 10); assert "typeNames=geonode%3Aprovincias_rd" in u and "bbox=-70.6%2C19.3%2C-70.4%2C19.5%2CEPSG%3A4326" in u and "cql_filter=name_es%3D%27SANTIAGO%27" in u and "count=5" in u and "startIndex=10" in u and "srsName=EPSG%3A4326" in u
for badn in ("provincias_rd", "geonode:x;y", "geonode:a b", ""):
    try: po.u_wfs(badn); raise SystemExit("typename %r" % badn)
    except po.PortalError: pass
assert po.u_records(235, [41, 5]).endswith("&members=41,5") and "members" not in po.u_records(235)
try: po.unwrap({"header": {"success": False, "message": "no existe"}, "body": None}); raise SystemExit("unwrap")
except po.PortalError as exc: assert "no existe" in str(exc)
# --- herramienta: busqueda
cat_ids = [e["id"] for e in geodata.load_catalog(force=True)]; assert "portal_geoestadistico_one" in cat_ids
assert geodata.check_url(po.API + "/indicator", geodata.catalog_hosts(geodata.load_catalog(force=True))).kind == "ok" and geodata.check_url(po.u_wfs("geonode:x"), geodata.catalog_hosts(geodata.load_catalog(force=True))).kind == "ok"
assert any(x["id"] == "portal_geoestadistico_one" for x in geodata.search_catalog(geodata.load_catalog(force=True), "censo republica dominicana provincia"))
po._CACHE.clear(); FakeNAM.log.clear(); confirms.clear(); FakeNAM.script = list(BASE_SCRIPT)
t, e = call("portal_geoestadistico", {"query": "matrimonios provincia"}); assert not e and "Datos externos de portalgeoestadistico.one.gob.do" in t, t
d = jt(t); assert [x["id"] for x in d["indicadores"]] == [235] and d["indicadores"][0]["tema"] == "Estadísticas vitales > Matrimonios" and d["total_indicadores"] == 3 and d["capas"] == [] and "action='info'" in d["siguiente_paso"], d
assert len(FakeNAM.log) == 4 and confirms == []
n = len(FakeNAM.log); t, e = call("portal_geoestadistico", {"query": "sismos", "kind": "layers"}); d = jt(t); assert not e and [c["capa"] for c in d["capas"]] == ["geonode:sismos", "geonode:sismos2023"] and "indicadores" not in d and len(FakeNAM.log) == n, d
t, e = call("portal_geoestadistico", {"query": "poblacion", "kind": "indicators"}); d = jt(t); assert [x["id"] for x in d["indicadores"]] == [36] and "capas" not in d and len(FakeNAM.log) == n    # todo en cache
t, e = call("portal_geoestadistico", {}); d = jt(t); assert not e and d["temas"] == {"Densidad Poblacional": 1, "Estadísticas vitales": 1} and "indicadores" not in d, d
t, e = call("portal_geoestadistico", {"query": "zzzz"}); assert not e and "Sin coincidencias" in jt(t)["nota"]
t, e = call("portal_geoestadistico", {"query": "vias municipio", "kind": "indicators"}); assert [x["id"] for x in jt(t)["indicadores"]] == [50], t        # indicador_listo=false tambien se muestra (el portal lo publica)
t, e = call("portal_geoestadistico", {"action": "otra"}); assert e and "action debe ser" in t
t, e = call("portal_geoestadistico", {"action": "info"}); assert e and "indicator_id" in t
t, e = call("portal_geoestadistico", {"action": "layer"}); assert e and "layer" in t
t, e = call("portal_geoestadistico", {"indicator_id": "abc"}); assert e and "enteros" in t
t, e = call("portal_geoestadistico", {"layer": "geonode:x", "bbox": [1, 2, 3]}); assert e and "bbox" in t
t, e = call("portal_geoestadistico", {"indicator_id": 235, "filters": ["x"]}); assert e and "filters" in t
# --- info
FakeNAM.log.clear(); t, e = call("portal_geoestadistico", {"action": "info", "indicator_id": 235}); assert not e, t
d = jt(t); assert d["indicador"]["titulo"].startswith("Matrimonios") and d["indicador"]["unidad"] == "Personas" and d["se_puede_mapear"] is True and "geonode:provincias_rd" in d["siguiente_paso"]
dd_ = {x["nombre"]: x for x in d["dimensiones"]}; assert dd_["Provincia"]["capa_de_limites"] == "geonode:provincias_rd" and dd_["Años"]["tipo"] == "tiempo" and dd_["Provincia"]["miembros"] == 3 and "capa_de_limites" not in dd_["Años"]
# --- indicador completo: unido a la capa de limites
added.clear(); FakeLayer.made.clear(); FakeNAM.log.clear(); po._CACHE.clear()
t, e = call("portal_geoestadistico", {"indicator_id": 235, "name": "Matrimonios"}); assert not e, t
d = jt(t); assert d["registros"] == 6 and d["capa"] == "Matrimonios" and d["union"]["unidos"] == 3 and d["union"]["sin_dato"] == 1 and d["union"]["capa_limites"] == "geonode:provincias_rd" and d["union"]["dimension_territorial"] == "Provincia", d
assert [c["campo"] for c in d["columnas"]] == ["v_2001", "v_2002"] and d["union"]["constantes"] == {"Tipo de matrimonio": "Canónico"} and "ONE" in d["cita"]
gj = json.load(open(d["archivo"], encoding="utf-8")); byname = {f["properties"]["name_es"]: f["properties"] for f in gj["features"]}
assert byname["AZUA"]["v_2001"] == 75.0 and byname["AZUA"]["v_2002"] == 80.0 and byname["BARAHONA"]["v_2002"] is None and byname["ESPAILLAT"]["v_2001"] is None and len(gj["features"]) == 4
assert [l.name() for l in added] == ["Matrimonios"] and FakeLayer.made[-1].a[2] == "ogr"
csv_rows = list(_csv.DictReader(open(d["csv"], encoding="utf-8"))); assert len(csv_rows) == 6 and csv_rows[0]["Provincia"] == "AZUA" and csv_rows[0]["valor"] == "75.0" and csv_rows[5]["valor"] == ""
assert [x[1].split("?")[0].rsplit("/", 2)[-2:] for x in FakeNAM.log][:4] == [["map", "2"], ["235", "dimensions"], ["235", "metadata"], ["235", "records"]] and "provincias_rd" in FakeNAM.log[-1][1] and confirms == []
# filtros: un valor por dimension -> se envian como members (como hace el portal) y se aplican tambien al recibir
FakeNAM.log.clear(); added.clear(); t, e = call("portal_geoestadistico", {"indicator_id": 235, "filters": {"Años": "2001"}}); assert not e, t
d = jt(t); assert d["registros"] == 3 and [c["campo"] for c in d["columnas"]] == ["v_valor"] and "members=41" in [x[1] for x in FakeNAM.log if "235/records" in x[1]][0], d
FakeNAM.log.clear(); t, e = call("portal_geoestadistico", {"indicator_id": 235, "filters": {"Años": ["2001", "2002"]}}); assert "members=" not in [x[1] for x in FakeNAM.log if "235/records" in x[1]][0]
t, e = call("portal_geoestadistico", {"indicator_id": 235, "latest": True}); d = jt(t); assert not e and d["registros"] == 3 and "2002" in d["avisos"][0] and [c["campo"] for c in d["columnas"]] == ["v_valor"], d
t, e = call("portal_geoestadistico", {"indicator_id": 235, "filters": {"Años": "1900"}}); assert e and "no es un valor" in t and "2001" in t
t, e = call("portal_geoestadistico", {"indicator_id": 235, "filters": {"Sexo": "x"}}); assert e and "Dimensiones:" in t
t, e = call("portal_geoestadistico", {"indicator_id": 235, "geo_dimension": "Años"}); assert e and "no tiene capa de limites" in t
# estilo por cuantiles (si hay QGIS) no rompe la carga; style=false lo omite
t, e = call("portal_geoestadistico", {"indicator_id": 235, "style": False}); assert not e and "simbologia" not in jt(t)
# ningun territorio coincide -> CSV si, mapa no
FakeNAM.script = [(p, s) if p != "provincias_rd" else (p, (200, [J({"type": "FeatureCollection", "features": [poly(5, "9999", "OTRA", 0)]})], {})) for p, s in BASE_SCRIPT]
t, e = call("portal_geoestadistico", {"indicator_id": 235}); assert e and "Ningun territorio" in t, t
# indicador inexistente / sin registros
FakeNAM.script = [("999/", (200, [J({"header": {"success": True}, "body": {"dimensions": []}})], {}))] + [(p, s) for p, s in BASE_SCRIPT]
t, e = call("portal_geoestadistico", {"action": "info", "indicator_id": 999}); assert e, t
FakeNAM.script = list(BASE_SCRIPT[:6]) + [("235/records", (200, [J(env({"data": []}))], {}))]
t, e = call("portal_geoestadistico", {"indicator_id": 235}); assert e and "no tiene registros" in t, t
FakeNAM.script = list(BASE_SCRIPT[:6]) + [("235/records", (500, [b"boom"], {}))]
t, e = call("portal_geoestadistico", {"indicator_id": 235}); assert e and "HTTP 500" in t, t
# --- capa de limites con varias vigencias: se descartan los poligonos sin dato; duplicados con valor distinto se avisan
po._CACHE.clear(); FakeNAM.script = list(BASE_SCRIPT[:6]) + [("235/records", (200, [J(RECS)], {})), ("provincias_rd", (200, [J({"type": "FeatureCollection", "features": [poly(1584, "0502", "AZUA", -71)] + [poly(9000 + i, "99%02d" % i, "VIEJA%d" % i, -60) for i in range(4)]})], {}))]
added.clear(); t, e = call("portal_geoestadistico", {"indicator_id": 235, "filters": {"Años": "2001"}}); assert not e, t
d = jt(t); assert d["union"]["poligonos"] == 5 and d["union"]["poligonos_descartados_sin_dato"] == 4 and json.load(open(d["archivo"], encoding="utf-8"))["features"].__len__() == 1 and "mezcla varias vigencias" in " ".join(d["avisos"]), d
dupe = json.loads(json.dumps(RECS)); dupe["body"]["data"].append(rec(7, 41, "2001", 1584, "0502", "AZUA", 76.0)); dupe["body"]["data"][0]["id"] = 1
po._CACHE.clear(); FakeNAM.script = list(BASE_SCRIPT[:6]) + [("235/records", (200, [J(dupe)], {})), BASE_SCRIPT[7]]
t, e = call("portal_geoestadistico", {"indicator_id": 235, "filters": {"Años": "2001"}}); d = jt(t); assert not e and d["union"]["duplicados_con_valor_distinto"] == 1 and "valores distintos" in " ".join(d["avisos"]), d
assert json.load(open(d["archivo"], encoding="utf-8"))["features"][0]["properties"]["v_valor"] == 76.0, "gana el id mayor"; assert "registro_id" in open(d["csv"], encoding="utf-8").readline()
# sin dimension territorial con capa -> tabla
po._CACHE.clear(); FakeNAM.script = [("/map/2", (200, [J({"id": 2, "atributos": {"geospatial_dimensions": {"68": {"geometry": "municipio_rd"}}}})], {}))] + BASE_SCRIPT[4:7]
added.clear(); FakeLayer.made.clear(); t, e = call("portal_geoestadistico", {"indicator_id": 235}); assert not e, t
d = jt(t); assert d["capa"] and "tabla" in d["aviso"] and FakeLayer.made[-1].a[2] == "delimitedtext" and "geomType=none" in str(FakeLayer.made[-1].a[0]) and os.path.exists(d["csv"]), d
# --- capas del GeoNode
po._CACHE.clear(); FakeNAM.script = list(BASE_SCRIPT); added.clear(); FakeLayer.made.clear(); FakeNAM.log.clear()
t, e = call("portal_geoestadistico", {"layer": "geonode:provincias_rd", "bbox": [-72.5, 17.5, -70.5, 19.5], "cql_filter": "name_es='AZUA'"}); assert not e, t
d = jt(t); assert d["entidades"] == 4 and d["capa_origen"] == "geonode:provincias_rd" and d["titulo"] == "Provincias 2021" and d["capa"] == "Provincias 2021" and "name_es" in d["campos"] and d["resumen"] == "Límites provinciales", d
wf = FakeNAM.log[-1][1]; assert "bbox=-72.5%2C17.5%2C-70.5%2C19.5%2CEPSG%3A4326" in wf and "cql_filter=name_es%3D%27AZUA%27" in wf
t, e = call("portal_geoestadistico", {"layer": "Provincias 2021"}); assert not e and jt(t)["capa_origen"] == "geonode:provincias_rd"          # por titulo
t, e = call("portal_geoestadistico", {"layer": "21"}); assert not e and jt(t)["capa_origen"] == "geonode:provincias_rd"                           # por pk
FakeNAM.script = list(BASE_SCRIPT) + [("typeNames=geonode%3Asismos&", (200, [J({"type": "FeatureCollection", "features": WFS["features"][:1]})], {}))]
t, e = call("portal_geoestadistico", {"layer": "sismos"}); assert not e and jt(t)["capa_origen"] == "geonode:sismos", t                    # nombre corto exacto
t, e = call("portal_geoestadistico", {"layer": "sismos 20"}); d = jt(t); assert not e and len(d["coincidencias"]) == 2 and "capa" not in d
t, e = call("portal_geoestadistico", {"layer": "nada de nada"}); assert e and "No encuentro" in t
FakeNAM.script = [("/api/v2/datasets", (200, [J(DS)], {})), ("geonode%3Anada", (200, [b'<?xml version="1.0"?><ows:ExceptionReport><ows:Exception>Could not locate nada</ows:Exception></ows:ExceptionReport>'], {}))]
t, e = call("portal_geoestadistico", {"layer": "geonode:nada"}); assert e and "JSON valido" in t and "Could not locate" in t, t
FakeNAM.script = [("/api/v2/datasets", (200, [J(DS)], {})), ("provincias_rd", (200, [J({"type": "FeatureCollection", "features": []})], {}))]
t, e = call("portal_geoestadistico", {"layer": "geonode:provincias_rd"}); assert e and "no devolvio entidades" in t
# --- capas que el GeoServer solo sirve como mapa (no estan en el WFS publico): se cargan como WMS y la busqueda las marca
po._CACHE.clear(); FakeNAM.script = list(BASE_SCRIPT); added.clear(); FakeLayer.made.clear(); FakeNAM.log.clear()
t, e = call("portal_geoestadistico", {"layer": "geonode:sismos2023"}); assert not e, t
d = jt(t); assert d["modo"] == "wms" and "solo publica esta capa como mapa" in d["aviso"] and FakeLayer.made[-1].a[2] == "wms" and "layers=geonode:sismos2023" in FakeLayer.made[-1].a[0] and "&url=https://portalgeoestadistico-geo.one.gob.do/geoserver/ows" in FakeLayer.made[-1].a[0], d
assert not [x for x in FakeNAM.log if "GetFeature" in x[1]], "no debe pedir el WFS"
t, e = call("portal_geoestadistico", {"query": "sismos", "kind": "layers"}); d = jt(t); flags = {c["capa"]: c.get("solo_mapa") for c in d["capas"]}; assert flags == {"geonode:sismos": None, "geonode:sismos2023": True} and "solo_mapa" in d["nota_capas"], d
# paginacion WFS
po.WFS_PAGE = 2; FakeNAM.log.clear()
FakeNAM.script = [("/api/v2/datasets", (200, [J(DS)], {})), ("startIndex=2", (200, [J({"type": "FeatureCollection", "features": WFS["features"][2:3]})], {})), ("provincias_rd", (200, [J({"type": "FeatureCollection", "features": WFS["features"][:2]})], {}))]
t, e = call("portal_geoestadistico", {"layer": "geonode:provincias_rd"}); po.WFS_PAGE = 20000; d = jt(t); assert not e and d["entidades"] == 3 and "aviso_limite" not in d and len([x for x in FakeNAM.log if "provincias_rd" in x[1] and "service=WFS" in x[1]]) == 2, d
po.WFS_PAGE = 2; FakeNAM.script = [("/api/v2/datasets", (200, [J(DS)], {})), ("provincias_rd", (200, [J({"type": "FeatureCollection", "features": WFS["features"][:2]})], {}))]
t, e = call("portal_geoestadistico", {"layer": "geonode:provincias_rd", "max_features": 2}); po.WFS_PAGE = 20000; d = jt(t); assert not e and d["entidades"] == 2 and "max_features" in d["aviso_limite"], d
# cancelar a mitad
po._CACHE.clear(); FakeNAM.script = list(BASE_SCRIPT)
out_, err_ = tb.execute("portal_geoestadistico", {"indicator_id": 235}); assert isinstance(out_, tools.PendingTool); res = []; out_.on_done(lambda t_, e_: res.append((t_, e_))); out_.cancel(); spin(lambda: res); assert res[0] == ("Cancelado por el usuario.", True)
for _ in range(50): app.processEvents(); time.sleep(0.002)
assert "portal_geoestadistico" in webtools.NET_TOOLS and "portal_geoestadistico" in tools.WRITE_TOOLS and "portal_geoestadistico" in {s["name"] for s in tb.schemas()}
print("9g8 OK portal_geoestadistico (busqueda, ficha, indicador unido a limites con filtros/latest/estilo, tabla sin territorio, capas WFS, paginacion, errores, cancelacion)")
