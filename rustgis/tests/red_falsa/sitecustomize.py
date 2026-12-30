"""Servidores simulados para las pruebas: se carga solo al poner esta carpeta en PYTHONPATH.

Sustituye la apertura de URL de urllib, de modo que el complemento corre entero sin salir a internet.
Las respuestas imitan el formato que esperan los lectores; no son datos reales.
"""
import io
import json
import os
import tempfile
import urllib.error
import urllib.request
import zipfile
from urllib.parse import parse_qs, urlsplit

PEDIDOS = os.environ.get("RD_PEDIDOS", "")


def _punto(x, y, **p):
    return {"type": "Feature", "geometry": {"type": "Point", "coordinates": [x, y]}, "properties": p}


def _poligono(**p):
    anillo = [[-70.6, 18.8], [-70.2, 18.8], [-70.2, 19.1], [-70.6, 19.1], [-70.6, 18.8]]
    return {"type": "Feature", "geometry": {"type": "Polygon", "coordinates": [anillo]}, "properties": p}


def _fc(*feats, **extra):
    return dict({"type": "FeatureCollection", "features": list(feats)}, **extra)


def _sobre(cuerpo):
    return {"header": {"success": True}, "body": cuerpo}


def _pdf():
    objetos = [b"<< /Type /Catalog /Pages 2 0 R >>", b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
               b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 200 200] /Contents 4 0 R >>"]
    trazo = b"0 0 1 rg 20 20 160 160 re f\n" + b"% relleno\n" * 150
    objetos.append(b"<< /Length %d >>\nstream\n" % len(trazo) + trazo + b"endstream")
    salida, posiciones = bytearray(b"%PDF-1.4\n"), []
    for i, obj in enumerate(objetos, 1):
        posiciones.append(len(salida))
        salida += b"%d 0 obj\n" % i + obj + b"\nendobj\n"
    inicio = len(salida)
    salida += b"xref\n0 %d\n0000000000 65535 f \n" % (len(objetos) + 1)
    for pos in posiciones:
        salida += b"%010d 00000 n \n" % pos
    salida += b"trailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n" % (len(objetos) + 1, inicio)
    return bytes(salida)


def _tiff(valor):
    import numpy as np
    from rasterio.io import MemoryFile
    from rasterio.transform import from_bounds

    datos = np.full((20, 20), valor, dtype="int16")
    datos[0, :] = 0                                  # una fila sin dato
    with MemoryFile() as mem:
        with mem.open(driver="GTiff", height=20, width=20, count=1, dtype="int16", crs="EPSG:4326", transform=from_bounds(-70.6, 18.8, -70.2, 19.1, 20, 20)) as dst:
            dst.write(datos, 1)
        return mem.read()


def _gem():
    """GeoTIFF float32 en UTM 19N que hace de celda GEM-15 (rampa de alturas sobre BBOX, con una fila sin dato)."""
    import numpy as np
    from rasterio.transform import from_origin

    ruta = os.path.join(tempfile.mkdtemp(), "gem_falso.tif")
    alto, ancho, paso = 360, 450, 100.0
    datos = np.tile(np.linspace(100.0, 900.0, ancho, dtype="float32"), (alto, 1))
    datos[180, :] = np.nan
    with _abrir_raster(ruta, "w", driver="GTiff", height=alto, width=ancho, count=1, dtype="float32", crs="EPSG:32619",
                       transform=from_origin(330000.0, 2114000.0, paso, paso), nodata=float("nan")) as dst:
        dst.write(datos, 1)
    return ruta


try:                                                   # las celdas GEM-15 las lee GDAL, no urllib
    import rasterio
except ImportError:
    rasterio = None
else:
    _abrir_raster = rasterio.open

    def _abrir_simulado(ruta, *args, **kwargs):
        if str(ruta).startswith("/vsicurl/https://storage.googleapis.com/"):
            if PEDIDOS:
                with open(PEDIDOS, "a", encoding="utf-8") as fh:
                    fh.write(str(ruta) + "\n")
            ruta = _gem()
        return _abrir_raster(ruta, *args, **kwargs)

    rasterio.open = _abrir_simulado


# ---------------------------------------------------------------- NISAR (HDF5 sinteticos, generados al pedirlos)
NISAR_DIR = os.environ.get("RD_NISAR_DIR", "")
NISAR_FIRMADO = "d111111abcdef8.cloudfront.net"


def _escena(nivel, fecha, coleccion, mb):
    nombre = "NISAR_L%s_PR_%s_001_021_A_078_2000_SHNA_A_%sT100000_%sT100035_P05000_N_F_J_001" % (
        "3" if nivel == "SME2" else "2", nivel, fecha.replace("-", ""), fecha.replace("-", ""))
    url = "https://nisar.asf.earthdatacloud.nasa.gov/NISAR/%s/%s/%s.h5" % (coleccion, nombre, nombre)
    f = _poligono(sceneName=nombre, fileName=nombre + ".h5", url=url, collectionName=coleccion, processingLevel=nivel, startTime=fecha + "T10:00:00Z",
                  bytes={nombre + ".h5": {"bytes": int(mb * 1e6)}}, flightDirection="ASCENDING", pathNumber=1, frameNumber=78,
                  processingDate="2026-12-29T00:00:00Z", mainBandPolarization=["HH", "HV"], frameCoverage="Full")
    f["geometry"]["coordinates"] = [[[-71.0, 18.5], [-69.8, 18.5], [-69.8, 19.4], [-71.0, 19.4], [-71.0, 18.5]]]
    return f


def _archivo_nisar(clave):
    ruta = os.path.join(NISAR_DIR, clave + ".h5")
    if not os.path.isfile(ruta):
        import importlib.util

        origen = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", "tests", "nisar_sintetico.py")
        spec = importlib.util.spec_from_file_location("nisar_sintetico", origen)
        modulo = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(modulo)
        os.makedirs(NISAR_DIR, exist_ok=True)
        if clave == "sme2":
            modulo.sme2(ruta, x0=-6832634.0, y0=2414797.0)
        else:
            modulo.gcov(ruta, x0=337600.0, y0=2110880.0)
    return ruta


class _Parcial(io.BytesIO):
    status = 206

    def __init__(self, datos, rango):
        super().__init__(datos)
        self.headers = {"Content-Range": rango}


def _nisar(peticion, url, u):
    """ASF: redireccion firmada (solo con el token de prueba) y lectura por partes del archivo firmado."""
    if u.hostname == "nisar.asf.earthdatacloud.nasa.gov":
        bueno = peticion.get_header("Authorization") == "Bearer TOKEN-DE-PRUEBA"
        clave = "sme2" if "_SME2_" in u.path else "gcov"
        destino = "https://%s/%s.h5?Signature=FIRMA" % (NISAR_FIRMADO, clave) if bueno else "https://urs.earthdata.nasa.gov/oauth/authorize"
        raise urllib.error.HTTPError(url, 303, "See Other", {"Location": destino}, None)
    assert peticion.get_header("Authorization") is None, "el token no debe viajar al enlace firmado"
    with open(_archivo_nisar(u.path.strip("/")[:-3]), "rb") as fh:
        total = fh.seek(0, 2)
        ini, fin = (int(v) for v in peticion.get_header("Range").split("=")[1].split("-"))
        fin = min(fin, total - 1)
        fh.seek(ini)
        return _Parcial(fh.read(fin - ini + 1), "bytes %d-%d/%d" % (ini, fin, total))


def responder(url, cuerpo):
    u = urlsplit(url)
    host, ruta, q = u.hostname, u.path, {k: v[0] for k, v in parse_qs(u.query).items()}
    if host == "api.daac.asf.alaska.edu":
        if "granule_list" in q and "maxResults" in q:          # como el ASF real
            raise urllib.error.HTTPError(url, 400, "Cannot use maxResults with non-wildcard granule_list", {}, io.BytesIO(b"{}"))
        niveles = q["processingLevel"].split(",")
        escenas = {"SME2": _escena("SME2", "2026-12-22", "NISAR_L3_SME2_PROVISIONAL_V1", 60), "GCOV": _escena("GCOV", "2026-12-16", "NISAR_L2_GCOV_V1", 2500)}
        return _fc(*[escenas[n] for n in niveles])
    if host == "gibs.earthdata.nasa.gov":
        return b"\x89PNG" + b"0" * 2000
    if host == "earthengine.googleapis.com":
        return _tiff(1)
    if host == "storage.googleapis.com" and ruta.endswith("/catalog.json"):
        return {"links": [{"rel": "item", "title": c, "href": "./%s/%s.json" % (c, c)} for c in ("wm71s18", "wm71s19")]}
    if host == "maps.isric.org":
        return _tiff({"clay": 450, "sand": 200, "silt": 350}[q["map"].split("/")[-1].split(".")[0]])
    if host == "www.google.com":
        return (b'<?xml version="1.0"?><kml xmlns="http://www.opengis.net/kml/2.2"><Document><name>DATAGUA</name><Folder><name>Pluviometricas</name>'
                b'<Placemark><name>Est 1</name><Point><coordinates>-70.4,18.9,0</coordinates></Point></Placemark></Folder></Document></kml>')
    if host == "download.geonames.org":
        if ruta.endswith("admin1CodesASCII.txt"):
            return "DO.30\tLa Vega\tLa Vega\t1\n".encode()
        fila = ["1", "Pico Duarte", "Pico Duarte", "", "19.0231", "-70.9981", "T", "PK", "DO", "", "30", "", "", "", "0", "3098", "3000", "America/Santo_Domingo", "2026-01-01"]
        mem = io.BytesIO()
        with zipfile.ZipFile(mem, "w") as zf:
            zf.writestr("DO.txt", "\t".join(fila) + "\n")
        return mem.getvalue()
    if host == "data-starcloud.pcl.ac.cn":
        if "getCatalogTree" in url:
            return {"table": "gaia", "suffix": "tif", "type": "raster", "catalog": [{"label": "GAIA", "children": [{"label": "2020"}]}]}
        return [{"file": "GAIA_2020_a.tif", "gid": 1, "size": 2097152, "coords": [-71, 18, -70, 18, -70, 19, -71, 19]}]
    if host == "mapageneral.mineria.gob.do":
        return _fc(_poligono(Parties="Falcondo", Name="X", ESRI_OID=1))
    if host == "portalgeoestadistico-api.one.gob.do":
        if ruta.endswith("/thematic-tree"):
            return _sobre([{"name": "Demografia", "children": [{"indicator_id": 7, "name": "Poblacion"}]}])
        if ruta.endswith("/indicator"):
            return _sobre([{"id": 7, "descripcion": "Poblacion total", "definicion": "", "unidad_de_medida": "personas", "publicado": True}])
        if ruta.endswith("/map/2"):
            return {"atributos": {"geospatial_dimensions": {"1": {"geometry": "provincias", "fields": {"es": [{"label": "Provincia"}]}}}}}
        if ruta.endswith("/metadata"):
            return _sobre({"metadata": {"indicator_name": "Poblacion total", "unit": "personas"}})
        if ruta.endswith("/dimensions"):
            return _sobre({"dimensions": [{"id": 1, "name": "Provincia", "type": 1, "members": [{"id": 30, "code": "13", "name": "La Vega"}]},
                                          {"id": 2, "name": "Anos", "type": 2, "members": [{"id": 5, "code": "2022", "name": "2022"}]}]})
        if ruta.endswith("/records"):
            return _sobre({"data": [{"id": 1, "value": 446000, "dim_1": 30, "code_1": "13", "path_1": "La Vega", "dim_2": 5, "code_2": "2022", "path_2": "2022"}]})
    if host == "portalgeoestadistico-geo.one.gob.do":
        if ruta.endswith("/datasets"):
            return {"datasets": [{"pk": 1, "alternate": "geonode:provincias", "title": "Provincias de poblacion"}]}
        return _fc(_poligono(id=30, nombre="La Vega"))
    if host in ("geoportal.iderd.gob.do", "plataforma.sini.gob.do"):
        if q.get("request") == "GetCapabilities":
            return (b'<wfs:WFS_Capabilities xmlns:wfs="http://www.opengis.net/wfs/2.0"><wfs:FeatureTypeList><wfs:FeatureType><wfs:Name>ign:municipios</wfs:Name>'
                    b'<wfs:Title>Municipios</wfs:Title></wfs:FeatureType></wfs:FeatureTypeList></wfs:WFS_Capabilities>')
        return {"features": [_poligono(nombre="Bonao")], "numberMatched": 1}
    if host and host.endswith("sgn.gob.do"):
        if ruta.endswith(".pdf"):
            return _pdf()
        return ('<a href="https://sgn.gob.do/images/mapas/cartog_geologica_sgn/cgeo_rd/mg50/MG_6072_IV.pdf">Bonao <i>No. 6072-IV (1,2 Mb)</i></a>').encode()
    if host == "store.usgs.gov":
        return _pdf()
    if host and host.startswith("siuben"):
        return {"features": [{"id": "abc123_0", "properties": {"type": "Feature Service", "title": "Pobreza por provincia",
                                                              "url": "https://services1.arcgis.com/x/arcgis/rest/services/p/FeatureServer"}}], "links": []}
    if host and host.endswith("arcgis.com"):
        if "returnCountOnly" in url:
            return {"count": 1}
        if ruta.endswith("/query"):
            return {"type": "FeatureCollection", "features": [_poligono(provincia="La Vega")]}
        return {"name": "pobreza", "maxRecordCount": 1000, "geometryType": "esriGeometryPolygon"}
    if "MapServer" in ruta:                            # SIGEO RD
        if ruta.endswith("/query"):
            if q.get("returnCountOnly") == "true":
                return {"count": 2}
            return _fc(_poligono(NOMBRE="Area A"), _poligono(NOMBRE="Area B"))
        return {"layers": [{"id": 0, "name": "Areas_Protegidas", "type": "Feature Layer", "geometryType": "esriGeometryPolygon"}], "maxRecordCount": 1000}
    raise AssertionError("URL no simulada: " + url)


class _Respuesta(io.BytesIO):
    headers = {}


def _abrir(self, peticion, data=None, timeout=None):
    url = peticion if isinstance(peticion, str) else peticion.full_url
    if PEDIDOS:
        with open(PEDIDOS, "a", encoding="utf-8") as fh:
            fh.write(url + "\n")
    u = urlsplit(url)
    if u.hostname in ("nisar.asf.earthdatacloud.nasa.gov", NISAR_FIRMADO):
        return _nisar(peticion, url, u)
    r = responder(url, getattr(peticion, "data", data))
    return _Respuesta(r if isinstance(r, bytes) else json.dumps(r).encode("utf-8"))


urllib.request.OpenerDirector.open = _abrir
