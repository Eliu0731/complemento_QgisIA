"""Pruebas sin red de las herramientas (la red se simula). Ejecutar: python3 test_herramientas.py"""
import io, json, os, sys, tempfile, time, zipfile
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, ".."))
TMP = tempfile.mkdtemp()
os.environ["RD_DATOS_DIR"] = TMP
from rd_datos_mcp import _red, herramientas as h
from rd_datos_mcp._nucleo import iearth_core as ie, geodata

LLAMADAS = []

def falso(respuestas):
    def pedir(url, hosts, max_mb=50, timeout=120, headers=None, cuerpo=None, a_archivo=None):
        LLAMADAS.append((url, cuerpo))
        for clave, valor in respuestas.items():
            if clave in url:
                if isinstance(valor, Exception):
                    raise valor
                datos = valor(cuerpo) if callable(valor) else valor
                if a_archivo:
                    with open(a_archivo, "wb") as fh:
                        fh.write(datos)
                    return a_archivo
                return datos
        raise _red.RedError("sin respuesta simulada para " + url)
    h._red.pedir = pedir

def lanza(fn, texto, *a, **k):
    try:
        fn(*a, **k)
    except h.HerramientaError as exc:
        assert texto.lower() in str(exc).lower(), (texto, str(exc)); return
    raise AssertionError("no lanzo error: " + texto)

KML = """<?xml version="1.0" encoding="UTF-8"?>
<kml xmlns="http://www.opengis.net/kml/2.2"><Document><name>Estaciones de Medicion v0.1</name>
<Folder><name>Registros de Lluvia</name>
 <Placemark><name>Barahona</name><ExtendedData><Data name="CODIGO"><value>Estacion Pluviometrica 4986</value></Data><Data name="COORDENADAS DECIMALES"><value>18.21389,-71.10278</value></Data></ExtendedData><Point><coordinates>-71.10278,18.21389,0</coordinates></Point></Placemark>
 <Placemark><name>Santiago</name><ExtendedData><Data name="CODIGO"><value>Estacion Pluviometrica 1001</value></Data></ExtendedData><Point><coordinates>-70.69,19.45,0</coordinates></Point></Placemark>
</Folder>
<Folder><name>Cuencas</name>
 <Placemark><name>Cuenca Barahona</name><Polygon><outerBoundaryIs><LinearRing><coordinates>-71.5,18.0,0 -71.0,18.0,0 -71.0,18.5,0 -71.5,18.5,0 -71.5,18.0,0</coordinates></LinearRing></outerBoundaryIs></Polygon></Placemark>
 <Placemark><name>Cuenca Cibao</name><Polygon><outerBoundaryIs><LinearRing><coordinates>-70.9,19.3,0 -70.4,19.3,0 -70.4,19.8,0 -70.9,19.8,0 -70.9,19.3,0</coordinates></LinearRing></outerBoundaryIs></Polygon></Placemark>
</Folder></Document></kml>""".encode("utf-8")
BARAHONA = [-71.7, 17.7, -70.9, 18.4]

# 1 catalogo y plataformas (sin red)
r = h.fuentes_buscar("hidrologia datagua")
assert r["resultados"] and r["total_en_catalogo"] >= 50, r["total_en_catalogo"]
assert any("datagua" in json.dumps(x).lower() for x in r["resultados"])
p = h.datagua_plataformas()
assert len(p["plataformas"]) == 4 and "datagua" in p["sitio"]
print("1 OK catalogo y plataformas")

# 2 datagua
falso({"google.com/maps/d/kml": KML})
lanza(h.datagua_descargar, "capa", "otra")
r = h.datagua_descargar("estaciones", bbox=BARAHONA)
assert r["entidades_en_el_mapa"] == 4 and r["entidades_devueltas"] == 2, r
assert {c["geometria"] for c in r["capas"]} == {"puntos", "poligonos"}
for c in r["capas"]:
    gj = json.load(open(c["archivo"], encoding="utf-8"))
    assert gj["type"] == "FeatureCollection" and gj["features"], c
pts = [c for c in r["capas"] if c["geometria"] == "puntos"][0]
f = json.load(open(pts["archivo"], encoding="utf-8"))["features"][0]
assert f["geometry"]["coordinates"][:2] == [-71.10278, 18.21389], f["geometry"]
assert r["origen"].startswith("descargado") and os.path.isfile(r["kml"])
n = len(LLAMADAS)
r2 = h.datagua_descargar("estaciones", carpetas=["lluvia"])           # segunda vez: copia local
assert len(LLAMADAS) == n and r2["origen"].startswith("copia local") and r2["entidades_devueltas"] == 2
lanza(h.datagua_descargar, "nada que devolver", "estaciones", bbox=[0, 0, 1, 1])
lanza(h.datagua_descargar, "bbox", "estaciones", bbox=[1, 2, 3])
falso({"google.com/maps/d/kml": b"<html><body>login</body></html>"})
os.remove(r["kml"])
lanza(h.datagua_descargar, "datagua", "estaciones", bbox=BARAHONA, actualizar=True)
assert not os.path.exists(r["kml"]), "no debe guardar copia de algo que no es KML"
falso({"google.com/maps/d/kml": _red.RedError("HTTP 500")})
lanza(h.datagua_descargar, "500", "estaciones", bbox=BARAHONA, actualizar=True)
print("2 OK datagua: filtros, coordenadas, copia local, errores sin guardar basura")

# 3 geonames
fila = lambda i, nom, cls, cod, lat, lon, pob, adm: "\t".join([str(i), nom, nom, "", str(lat), str(lon), cls, cod, "DO", "", adm, "", "", "", str(pob), "1234", "", "America/Santo_Domingo", "2020-01-01"])
TXT = "\n".join([fila(1, "Barahona", "P", "PPLA", 18.2085, -71.1008, 90000, "04"), fila(2, "Pico Duarte", "T", "MT", 19.0231, -70.9985, 0, "08"),
                 fila(3, "Rio Yaque del Norte", "H", "STM", 19.6, -70.9, 0, "25"), fila(4, "Barahona Sur", "P", "PPL", 18.1, -71.2, 500, "04")])
buf = io.BytesIO()
with zipfile.ZipFile(buf, "w") as zf:
    zf.writestr("DO.txt", TXT)
falso({"/DO.zip": buf.getvalue(), "admin1CodesASCII": b"DO.04\tBarahona\tBarahona\t1\nDO.08\tLa Vega\tLa Vega\t2\n"})
lanza(h.geonames_buscar, "al menos un filtro")
lanza(h.geonames_buscar, "iso-2", pais="Dominicana", consulta="x")
r = h.geonames_buscar("DO", consulta="barahona", clase="P")
assert r["coincidencias_totales"] == 2 and r["puntos_devueltos"] == 2, r
assert r["primeros"][0]["nombre"] == "Barahona" and r["primeros"][0]["provincia"] == "Barahona", r["primeros"][0]
gj = json.load(open(r["archivo"], encoding="utf-8"))
assert all("elevacion_m" not in f["properties"] for f in gj["features"]), "la altura de GeoNames no debe salir"
assert gj["features"][0]["geometry"]["coordinates"] == [-71.1008, 18.2085]
r = h.geonames_buscar("DO", clase="T", codigo="MT")
assert r["primeros"][0]["nombre"] == "Pico Duarte"
r = h.geonames_buscar("DO", consulta="zzz")
assert r["coincidencias_totales"] == 0
os.remove(os.path.join(TMP, "geonames", "DO.zip"))
falso({"/DO.zip": b"no es un zip", "admin1CodesASCII": b""})
lanza(h.geonames_buscar, "no es valido", "DO", consulta="barahona")
assert not os.path.exists(os.path.join(TMP, "geonames", "DO.zip")), "debe borrar la copia corrupta"
print("3 OK geonames: filtros, provincia, sin elevacion, zip corrupto")

# 4 iearth
CAT = {"table": "gaia", "suffix": "tif", "type": "raster", "catalog": [{"label": "GAIA", "children": [{"label": "GAIA_%d" % y} for y in (2000, 2004, 2020)]}]}
TILES = [{"file": "GAIA_2020_-75_20.tif", "gid": 1, "size": 31_986_688, "coords": [-75, 15, -70, 15, -70, 20, -75, 20]}]
def api(cuerpo):
    q = json.loads(cuerpo)["params"]
    assert "POLYGON" in q["polygon"] and q["table"] == "gaia"
    return json.dumps(TILES).encode()
falso({"getCatalogTree": json.dumps(CAT).encode(), "polygonQuery": api})
c = h.iearth_catalogo()
assert c["anios"] and "2000" in c["anios"], c
carpeta = os.path.join(TMP, "ie"); os.makedirs(carpeta)
r = h.iearth_buscar([-71.7, 17.7, -70.9, 18.4], ["2020"], carpeta=carpeta)
assert r["mosaicos_totales"] == 1 and r["faltan_por_descargar"] == 1 and os.path.isfile(r["lista_archivos"]), r
assert "iniciar sesion" in r["como_descargar"] or "inicia sesion" in r["como_descargar"]
open(os.path.join(carpeta, "GAIA_2020_-75_20.tif"), "wb").write(b"x")
r = h.iearth_buscar([-71.7, 17.7, -70.9, 18.4], ["2020"], carpeta=carpeta)
assert r["faltan_por_descargar"] == 0 and "siguiente" in r
lanza(h.iearth_buscar, "no tiene los anios", [-71.7, 17.7, -70.9, 18.4], ["2021"], carpeta=carpeta)
lanza(h.iearth_buscar, "bbox", [1, 2], ["2020"])
lanza(h.iearth_buscar, "anios", [-71.7, 17.7, -70.9, 18.4], [])
assert not any(b and (b"token" in b.lower() or b"password" in b.lower()) for _, b in LLAMADAS), "no debe enviar credenciales"
print("4 OK iearth: catalogo, buscar, en disco, errores, sin credenciales")

# 5 red: hosts y redirecciones
import importlib; importlib.reload(_red); h._red = _red
for url in ("http://www.google.com/x", "https://localhost/x", "https://127.0.0.1/x", "https://user@www.google.com/x", "https://evil.example.com/x"):
    try: _red.pedir(url, {"www.google.com"})
    except _red.RedError: pass
    else: raise AssertionError("debia bloquear " + url)
print("5 OK red: http, local, credenciales y anfitriones no permitidos bloqueados")

# 6 SIGEO RD y SoilGrids (red simulada)
from urllib.parse import urlparse, parse_qs
INFO = {"capabilities": "Query,Map,Data", "maxRecordCount": 2, "layers": [
    {"id": 1, "name": "Provincias", "type": "Feature Layer", "geometryType": "esriGeometryPolygon"},
    {"id": 13, "name": "Areas_Protegidas", "type": "Feature Layer", "geometryType": "esriGeometryPolygon"}]}
FEAT = lambda n: {"type": "Feature", "id": n, "geometry": {"type": "Polygon", "coordinates": [[[-71, 18], [-70.9, 18], [-70.9, 18.1], [-71, 18]]]}, "properties": {"OBJECTID": n, "NOMBRE": "Area %d" % n}}
ESTADO = {"total": 3, "xml": False}
def sigeo_resp(url):
    q = parse_qs(urlparse(url).query)
    if urlparse(url).path.endswith("/MapServer"): return json.dumps(INFO).encode()
    if q.get("returnCountOnly"): return json.dumps({"count": ESTADO["total"]}).encode()
    off, tam = int(q["resultOffset"][0]), int(q["resultRecordCount"][0])
    filas = [FEAT(n) for n in range(1, ESTADO["total"] + 1)][off:off + tam]
    return json.dumps({"type": "FeatureCollection", "features": filas, "exceededTransferLimit": off + tam < ESTADO["total"]}).encode()
def pedir_sg(url, hosts, max_mb=50, timeout=120, headers=None, cuerpo=None, a_archivo=None):
    LLAMADAS.append((url, cuerpo))
    host = urlparse(url).netloc
    assert host in hosts, (host, hosts)
    if host == "arcgis.ambiente.gob.do":
        return sigeo_resp(url)
    assert host == "maps.isric.org"
    datos = b"<ServiceExceptionReport>boom</ServiceExceptionReport>" if ESTADO["xml"] else b"II*\x00" + b"\x00" * 60
    open(a_archivo, "wb").write(datos); return a_archivo
h._red.pedir = pedir_sg
LLAMADAS.clear()
c = h.sigeo_capas(); assert [x["id"] for x in c["capas"]] == [1, 13] and "Ministerio" in c["cita"]
LLAMADAS.clear()
r = h.sigeo_descargar("areas protegidas", bbox=[-71.7, 17.7, -70.9, 18.4], where="NOMBRE like 'A%'")
assert r["entidades"] == 3 and r["id_servicio"] == 13 and len(LLAMADAS) == 4 and "resultOffset=2" in LLAMADAS[3][0]
gj = json.load(open(r["archivo"], encoding="utf-8")); assert len(gj["features"]) == 3
lanza(h.sigeo_descargar, "no hay una capa", "volcanes"); lanza(h.sigeo_descargar, "where", "1", where="1=1; drop")
ESTADO["total"] = 0; lanza(h.sigeo_descargar, "no tiene registros", "Provincias")
ESTADO["total"] = 25000; lanza(h.sigeo_descargar, "acota", "Provincias"); ESTADO["total"] = 3
LLAMADAS.clear()
r = h.soilgrids_descargar([-71.7, 17.7, -70.9, 18.4], profundidades=["0-5cm"])
assert [a["variable"] for a in r["archivos"]] == ["clay", "sand", "silt"] and all(os.path.isfile(a["archivo"]) for a in r["archivos"]) and "CC BY 4.0" in r["cita"] and len(LLAMADAS) == 3
assert parse_qs(urlparse(LLAMADAS[0][0]).query)["COVERAGEID"] == ["clay_0-5cm_mean"]
lanza(h.soilgrids_descargar, "demasiado grande", [-80, 10, -70, 20]); lanza(h.soilgrids_descargar, "no valida", [-71.7, 17.7, -70.9, 18.4], variables=["roca"])
ESTADO["xml"] = True; lanza(h.soilgrids_descargar, "no devolvio un geotiff", [-71.7, 17.7, -70.9, 18.4]); ESTADO["xml"] = False
assert not os.path.exists(os.path.join(TMP, "soilgrids", "x")) and not [f for f in os.listdir(os.path.join(TMP, "soilgrids")) if "boom" in f]
print("6 OK sigeo_rd y soilgrids: paginas, filtros, errores, GeoTIFF invalido")
print("ALL PASSED (servidor_mcp)")
