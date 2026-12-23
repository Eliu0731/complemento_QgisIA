"""Prueba de RD_Datos.pyt con un arcpy FALSO (no hay ArcGIS Pro aqui): parametros, validaciones y flujo de execute con red y rasters simulados.
Lo que NO prueba: el comportamiento real de arcpy (JSON To Features, NumPyArrayToRaster, simbologia...). Eso hay que verlo en Pro."""
import importlib.machinery
import importlib.util
import json
import os
import sys
import tempfile
import types

import numpy as np

AQUI = os.path.dirname(os.path.abspath(__file__))
RAIZ = os.path.dirname(AQUI)
TMP = tempfile.mkdtemp()
os.environ["RD_DATOS_DIR"] = TMP

# ---------------------------------------------------------------- arcpy falso
REG = {"rasters": {}, "clases": [], "llamadas": []}


class Filtro:
    type = "ValueList"
    list = []


class Parameter:
    def __init__(self, displayName, name, datatype, parameterType, direction):
        self.displayName, self.name, self.datatype, self.parameterType, self.direction = displayName, name, datatype, parameterType, direction
        self.filter, self.multiValue, self.value, self.err = Filtro(), False, None, None

    @property
    def valueAsText(self):
        if self.value is None:
            return None
        return ";".join(map(str, self.value)) if isinstance(self.value, (list, tuple)) else str(self.value)

    warn = ""

    def setWarningMessage(self, t):
        self.warn = t

    def setErrorMessage(self, m):
        self.err = m


class SR:
    def __init__(self, code=0, name="Unknown"):
        self.factoryCode, self.name = code, name


class Ext:
    def __init__(self, xmin, ymin, xmax, ymax, sr=None):
        self.XMin, self.YMin, self.XMax, self.YMax = xmin, ymin, xmax, ymax
        self.spatialReference = sr
        self.polygon = types.SimpleNamespace(projectAs=lambda s: types.SimpleNamespace(extent=Ext(xmin / 1e5 - 70, ymin / 1e5 + 10, xmax / 1e5 - 70, ymax / 1e5 + 10)))


class Point:
    def __init__(self, x, y):
        self.X, self.Y = x, y


class RasterF:
    def __init__(self, ruta):
        self.ruta = ruta
        self.extent = types.SimpleNamespace(XMin=-71.7, YMin=17.7)
        self.meanCellWidth = self.meanCellHeight = 0.0022


class Salvable:
    def __init__(self, arr):
        self.arr = arr

    def save(self, ruta):
        REG["rasters"][ruta] = self.arr


def _crea_nombre(n, espacio):
    return os.path.join(espacio, n)


def _json_to_features(ruta, destino, geom):
    with open(ruta, encoding="utf-8") as fh:
        d = json.load(fh)
    REG["llamadas"].append(("JSONToFeatures", os.path.basename(destino), geom, len(d["features"]), sorted(d["features"][0]["properties"])))
    REG.setdefault("fc", {})[destino] = len(d["features"])


class Cursor:
    def __init__(self, ruta, campos):
        self.filas = [[v, ""] for v in sorted(set(int(x) for x in np.unique(REG["rasters"][ruta])))]

    def __enter__(self):
        return self

    def __exit__(self, *a):
        REG["clases"].append([tuple(f) for f in self.filas])

    def __iter__(self):
        return iter(self.filas)

    def updateRow(self, f):
        pass


arcpy = types.ModuleType("arcpy")
arcpy.Parameter = Parameter
arcpy.SpatialReference = lambda c=0: SR(c, "GCS_WGS_1984" if c == 4326 else "Unknown")
arcpy.env = types.SimpleNamespace(scratchFolder=TMP, workspace=None)
arcpy.Point = Point
arcpy.Raster = RasterF
arcpy.RasterToNumPyArray = lambda r: REG["rasters"][r.ruta]
arcpy.NumPyArrayToRaster = lambda arr, esq, ancho, alto, nd=None: Salvable(arr)
arcpy.CreateUniqueName = _crea_nombre
arcpy.Describe = lambda d: types.SimpleNamespace(spatialReference=SR(4326, "GCS_WGS_1984"))
arcpy.ListFields = lambda d: [types.SimpleNamespace(name="Value")]
arcpy.conversion = types.SimpleNamespace(JSONToFeatures=_json_to_features)
arcpy.management = types.SimpleNamespace(GetCount=lambda d: [str(REG["fc"][d])], DefineProjection=lambda *a: None, BuildRasterAttributeTable=lambda *a: None,
                                         AddField=lambda *a, **k: None)
arcpy.da = types.SimpleNamespace(UpdateCursor=Cursor)
arcpy.mp = types.SimpleNamespace(ArcGISProject=lambda x: (_ for _ in ()).throw(RuntimeError("sin proyecto")))
sys.modules["arcpy"] = arcpy

# ---------------------------------------------------------------- cargar el .pyt
ruta_pyt = os.path.join(RAIZ, "RD_Datos.pyt")
loader = importlib.machinery.SourceFileLoader("RD_Datos", ruta_pyt)
spec = importlib.util.spec_from_loader("RD_Datos", loader)
pyt = importlib.util.module_from_spec(spec)
loader.exec_module(pyt)
h = pyt.h


class Msg:
    def __init__(self):
        self.m, self.w, self.e = [], [], []

    def addMessage(self, t):
        self.m.append(t)

    def addWarningMessage(self, t):
        self.w.append(t)

    def addErrorMessage(self, t):
        self.e.append(t)


def geojson(nombre, feats):
    ruta = os.path.join(TMP, nombre)
    with open(ruta, "w", encoding="utf-8") as fh:
        json.dump({"type": "FeatureCollection", "features": feats}, fh)
    return ruta


def pt(x, y, **p):
    return {"type": "Feature", "geometry": {"type": "Point", "coordinates": [x, y]}, "properties": p}


def pol(**p):
    return {"type": "Feature", "geometry": {"type": "Polygon", "coordinates": [[[0, 0], [1, 0], [1, 1], [0, 0]]]}, "properties": p}


def params(tool):
    ps = tool.getParameterInfo()
    return ps, {p.name: p for p in ps}


tb = pyt.Toolbox()
assert [t.__name__ for t in tb.tools] == ["AsistenteIA", "SigeoCapas", "SigeoRD", "Datagua", "GeoNames", "SoilGrids", "IearthBuscar", "OneBuscar", "OneDescargar", "Mineria", "Parcelario", "Siuben", "Iderd", "HojasGeologia", "HojasTopograficas", "ComponerMapa"]
for T in tb.tools:
    t = T()
    assert t.label and t.description and t.canRunInBackground is False and t.isLicensed()
    ps, _ = params(t)
    assert len({p.name for p in ps}) == len(ps)
    for p in ps:
        assert p.direction in ("Input", "Output") and p.parameterType in ("Required", "Optional")
print("1 OK caja y parametros")

# ---------------------------------------------------------------- extension -> bbox
assert pyt.ea.extent_a_bbox(None) is None
e = Ext(-71.7, 17.7, -70.9, 18.4, SR(4326, "GCS_WGS_1984"))
assert pyt.ea.extent_a_bbox(e) == [-71.7, 17.7, -70.9, 18.4]
e2 = Ext(100000, 200000, 180000, 270000, SR(32619, "WGS_1984_UTM_Zone_19N"))
b = pyt.ea.extent_a_bbox(e2)
assert b == [-69.0, 12.0, -68.2, 12.7], b   # el falso proyecta con una formula fija: se comprueba que se llamo a projectAs
print("2 OK extension -> bbox")

# ---------------------------------------------------------------- SIGEO
sig = pyt.SigeoRD()
ps, p = params(sig)
assert p["capas"].multiValue and len(p["capas"].filter.list) == 15 and p["capas"].value == "Areas_Protegidas"
p["capas"].value, p["region"].value = ["Areas_Protegidas", "Provincias", "dunas"], e
p["espacio"].value = os.path.join(TMP, "x.gdb")
sig.updateMessages(ps); assert not p["where"].err and not p["espacio"].err
arch = geojson("sig.geojson", [pol(nombre="A", ha=10), pol(nombre="B", ha=None)])
vistos = []


def falso(capa, bbox=None, where="", campos=None):
    vistos.append((capa, bbox, where))
    if capa == "dunas":
        raise h.HerramientaError("La capa dunas no tiene registros con ese filtro.")
    return {"capa": "SIGEO RD - " + capa, "entidades": 2, "archivo": arch, "cita": "Ministerio"}


h.sigeo_descargar = falso
m = Msg(); sig.execute(ps, m)
assert [v[0] for v in vistos] == ["Areas_Protegidas", "Provincias", "dunas"] and vistos[0][1] == [-71.7, 17.7, -70.9, 18.4]
assert [ll[1] for ll in REG["llamadas"][-2:]] == ["sigeo_Areas_Protegidas", "sigeo_Provincias"] and REG["llamadas"][-1][2] == "POLYGON"
assert any("2 de 3 capas" in x for x in m.m) and len(m.w) == 1 and "dunas" in m.w[0] and not m.e
p["where"].value = "ha > 1"; sig.updateMessages(ps); assert "una sola capa" in p["where"].err
m = Msg()
try:
    sig.execute(ps, m); raise SystemExit("debia fallar")
except RuntimeError as exc:
    assert "una capa" in str(exc)
p["where"].value, p["capas"].value = None, ["dunas"]
m = Msg()
try:
    sig.execute(ps, m); raise SystemExit("debia fallar")
except RuntimeError as exc:
    assert "ninguna capa" in str(exc) and m.e == [str(exc)]
h.sigeo_capas = lambda: {"capas": [{"id": 13, "nombre": "Areas_Protegidas", "geometria": "Polygon"}], "registros_por_consulta": 2000, "nota": "Servicio publico", "cita": "Min"}
m = Msg(); pyt.SigeoCapas().execute([], m)
assert any("13  Areas_Protegidas" in x for x in m.m)
print("3 OK SIGEO")

# ---------------------------------------------------------------- DATAGUA
dg = pyt.Datagua()
ps, p = params(dg)
a1, a2 = geojson("d1.geojson", [pt(-70, 18, nombre="E1", cuenca="Yaque")]), geojson("d2.geojson", [pt(-70.1, 18.1, nombre="E2", tipo="IDF"), pt(-70.2, 18.2, nombre="E3", tipo=None)])
h.datagua_descargar = lambda capa, bbox=None, carpetas=None, actualizar=False: {
    "mapa": "Estaciones", "origen": "copia local", "cita": "DATAGUA",
    "capas": [{"capa": "DATAGUA - Estaciones (puntos)", "archivo": a1}, {"capa": "DATAGUA - IDF (puntos)", "archivo": a2}]}
p["espacio"].value = os.path.join(TMP, "salida.gdb"); p["prefijo"].value = "dg"
m = Msg(); dg.updateMessages(ps); assert p["espacio"].err is None
dg.execute(ps, m)
destinos = [x for x in REG["fc"] if "dg_" in x]
assert len(destinos) == 2 and all(os.path.dirname(x) == p["espacio"].value for x in destinos), destinos
p["espacio"].value = os.path.join(TMP, "carpeta"); dg.updateMessages(ps); assert "geodatabase" in p["espacio"].err
print("4 OK DATAGUA")

# ---------------------------------------------------------------- GeoNames
gn = pyt.GeoNames()
ps, p = params(gn)
g1 = geojson("gn.geojson", [pt(-70.5, 18.5, nombre="Pico Duarte", codigo="MT"), pt(-70.6, 18.6, nombre="Loma X", codigo="MT")])
args = {}
h.geonames_buscar = lambda **k: args.update(k) or {"coincidencias_totales": 2, "archivo": g1, "aviso": None}
p["clase"].value, p["salida"].value = "T", os.path.join(TMP, "g.gdb", "picos")
m = Msg(); gn.execute(ps, m)
assert args["pais"] == "DO" and args["clase"] == "T" and args["bbox"] is None and args["limite"] == 500 and args["poblacion_min"] == 0, args
h.geonames_buscar = lambda **k: {"coincidencias_totales": 0, "aviso": "Sin coincidencias"}
m = Msg()
try:
    gn.execute(ps, m); raise SystemExit("debia fallar")
except RuntimeError:
    assert m.w == ["Sin coincidencias"]
print("5 OK GeoNames")

# ---------------------------------------------------------------- SoilGrids
sg_t = pyt.SoilGrids()
ps, p = params(sg_t)
assert p["profundidades"].multiValue and p["profundidades"].filter.list == list(pyt.sc.PROFUNDIDADES)
p["region"].value = e; sg_t.updateMessages(ps); assert p["region"].err is None
grande = Ext(-75, 15, -65, 22, SR(4326, "GCS_WGS_1984")); p["region"].value = grande; sg_t.updateMessages(ps); assert "demasiado grande" in p["region"].err
p["region"].value = None; sg_t.updateMessages(ps); assert p["region"].err
p["region"].value = e
p["rangos_k"].value = "2:Baja; :Alta"; sg_t.updateMessages(ps); assert "tabla de K" in p["rangos_k"].err
p["rangos_k"].value = None; p["rangos_k"].err = None

forma = (6, 8)
sand, silt, clay = (np.full(forma, v, dtype="int16") for v in (400, 300, 300))     # franco arcilloso? (clay 30, sand 40, silt 30)
clay[0, :] = 400; sand[0, :] = 300; silt[0, :] = 300                                  # arcilla franca/ arcilla segun reglas
sand[5, 7] = clay[5, 7] = silt[5, 7] = 0                                              # sin dato
rutas = {}
for var, arr in (("sand", sand), ("silt", silt), ("clay", clay)):
    rr = os.path.join(TMP, "%s_g.tif" % var); REG["rasters"][rr] = arr; rutas[var] = rr
h.soilgrids_descargar = lambda bbox, variables=None, profundidades=None, estadistico="mean": {
    "archivos": [{"variable": v, "profundidad": profundidades[0], "estadistico": estadistico, "archivo": rutas[v]} for v in variables], "cita": "ISRIC"}
p["modo"].value = "Arena, limo y arcilla (%)"; p["profundidades"].value = ["0-5cm"]
p["espacio"].value = os.path.join(TMP, "s.gdb"); p["prefijo"].value = "SG"
REG["rasters"] = {k: v for k, v in REG["rasters"].items() if k in rutas.values()}
m = Msg(); sg_t.execute(ps, m)
salidas = [k for k in REG["rasters"] if k not in rutas.values()]
assert len(salidas) == 3 and all("pct" in k for k in salidas), salidas
arena = [REG["rasters"][k] for k in salidas if "arena" in k][0]
assert arena.dtype == np.float32 and abs(float(arena[1, 0]) - 40.0) < 1e-4 and float(arena[5, 7]) == -9999 and not m.e
# texturas + K
p["modo"].value = "Clases de textura USDA"
p["tabla_k"].value = "clay=0.06; clay loam=0.2"; p["rangos_k"].value = "0.1:Baja; :Alta"
REG["rasters"] = {k: v for k, v in REG["rasters"].items() if k in rutas.values()}; REG["clases"].clear()
m = Msg(); sg_t.execute(ps, m)
nuevos = [k for k in REG["rasters"] if k not in rutas.values()]
tex = [k for k in nuevos if "textura_USDA" in k][0]
cls = REG["rasters"][tex]
assert cls.dtype == np.uint8 and cls[5, 7] == 0 and (cls[1:, :7] != 0).all(), cls
kk = [k for k in nuevos if k.endswith("K_cm_h_0_5cm") or "K_cm_h" in k]
assert kk and len(REG["clases"]) == 2 and not m.e, (kk, len(REG["clases"]))
assert any("pixeles por clase" in x for x in m.m) and any("cita su fuente" in x for x in m.m)
print("6 OK SoilGrids (clases presentes: %s)" % sorted(set(int(v) for v in np.unique(cls))))
# errores esperados
p["tabla_k"].value = "arcilla_inventada=3"
m = Msg()
try:
    sg_t.execute(ps, m); raise SystemExit("debia fallar")
except RuntimeError:
    assert m.e
p["tabla_k"].value = None; p["rangos_k"].value = "0.1:Baja"
m = Msg()
try:
    sg_t.execute(ps, m); raise SystemExit("debia fallar")
except RuntimeError as exc:
    assert "tabla de K" in str(exc)
print("7 OK errores esperados")

# ---------------------------------------------------------------- iEarth
ie_t = pyt.IearthBuscar()
ps, p = params(ie_t)
p["region"].value = e; p["anios"].value = "2000;2012;2024"
vis = {}
h.iearth_buscar = lambda bbox, anios, id=None, carpeta="": vis.update(bbox=bbox, anios=anios) or {"mosaicos_totales": 3, "faltan_por_descargar": 3, "tamano_total_mb": 30.5, "cita": "iEarth"}
m = Msg(); ie_t.execute(ps, m)
assert vis["anios"] == ["2000", "2012", "2024"] and any("30.5" in x for x in m.m)
# ---------------------------------------------------------------- Asistente IA
ia = pyt.ia
ai = pyt.AsistenteIA()
ps, p = params(ai)
assert p["clave"].datatype == "GPStringHidden" and p["permitir_codigo"].value is False and len(p["proveedor"].filter.list) == 10
p["proveedor"].value = "DeepSeek"; ai.updateParameters(ps); assert p["modelo"].value == "deepseek-flash"
p["espacio"].value = os.path.join(TMP, "ia.gdb")
enviado = []


def red(respuestas):
    def abrir(url, cab, cuerpo, timeout):
        enviado.append((url, dict(cab), json.loads(json.dumps(cuerpo))))
        estado, r = respuestas.pop(0)
        return estado, json.dumps(r)
    return abrir


def oai(texto=None, llamada=None):
    msg = {"content": texto}
    if llamada:
        msg["tool_calls"] = [{"id": "c1", "type": "function", "function": {"name": llamada[0], "arguments": json.dumps(llamada[1])}}]
    return 200, {"choices": [{"message": msg, "finish_reason": "stop"}], "usage": {"prompt_tokens": 10, "completion_tokens": 5}}


p["pedido"].value, p["clave"].value = "baja las provincias de Barahona", "sk-secreta"
h.sigeo_descargar = falso
vistos.clear()
ia._abrir = red([oai(llamada=("sigeo_descargar", {"capas": ["Provincias"], "bbox": [-71.7, 17.7, -70.9, 18.4]})), oai("Listo: descargue Provincias.")])
m = Msg(); ai.execute(ps, m)
assert vistos == [("Provincias", [-71.7, 17.7, -70.9, 18.4], "")], vistos
assert enviado[0][0] == "https://api.deepseek.com/chat/completions" and enviado[0][1]["authorization"] == "Bearer sk-secreta"
assert "ejecutar_arcpy" not in json.dumps(enviado[0][2]) and "sigeo_Provincias" in enviado[1][2]["messages"][-1]["content"]
assert any("Listo: descargue" in x for x in m.m) and not any("sk-secreta" in x for x in m.m + m.w) and not m.e
print("8 OK asistente (OpenAI/DeepSeek + herramienta de datos)")

# Anthropic, codigo no permitido y luego permitido; continuar conversacion; error con clave oculta
p["proveedor"].value = "Anthropic (Claude)"; ai.updateParameters(ps); assert p["modelo"].value == "claude-sonnet-5-6"
ant = lambda *bloques: (200, {"content": list(bloques), "stop_reason": "end_turn", "usage": {"input_tokens": 1, "output_tokens": 1}})
uso = {"type": "tool_use", "id": "t1", "name": "ejecutar_arcpy", "input": {"codigo": "print('hola', 2+2)"}}
enviado.clear(); ia._abrir = red([ant(uso), ant({"type": "text", "text": "fin"})])
m = Msg(); ai.execute(ps, m)
assert enviado[1][2]["messages"][-1]["content"][0]["is_error"] and "no disponible" in enviado[1][2]["messages"][-1]["content"][0]["content"].lower()
p["permitir_codigo"].value, p["continuar"].value = True, True
enviado.clear(); ia._abrir = red([ant(uso), ant({"type": "text", "text": "fin"})])
m = Msg(); ai.execute(ps, m)
assert enviado[0][0] == "https://api.anthropic.com/v1/messages" and enviado[0][1]["x-api-key"] == "sk-secreta" and len(enviado[0][2]["messages"]) > 1
assert "hola 4" in enviado[1][2]["messages"][-1]["content"][0]["content"]
ia._abrir = red([(401, {"error": {"message": "invalid key sk-secreta"}})])
m = Msg()
try:
    ai.execute(ps, m); raise SystemExit("debia fallar")
except RuntimeError as exc:
    assert "401" in str(exc) and "sk-secreta" not in str(exc) and "***" in str(exc)
p["clave"].value = None; os.environ.pop("ANTHROPIC_API_KEY", None)
m = Msg()
try:
    ai.execute(ps, m); raise SystemExit("debia fallar")
except RuntimeError as exc:
    assert "Falta la API key" in str(exc)
print("9 OK asistente (Claude, codigo con permiso, errores)")

# claves cifradas (cifrado simulado) y URL base protegida
r = os.path.join(TMP, "c.json")
ia.guardar_clave(r, "openai", "sk-abc", cifrar=lambda b: b[::-1])
assert "sk-abc" not in open(r).read() and ia.buscar_clave(r, "openai", descifrar=lambda b: b[::-1]) == "sk-abc"
for prov, url in (("openai", "https://otro.example/v1"), ("custom", "http://malo.example/v1")):
    try:
        ia.Cliente(prov, "k", url); raise SystemExit("debia fallar")
    except ia.ApiError:
        pass
ia.Cliente("ollama")
print("10 OK claves y URL base")
# ---------------------------------------------------------------- fuentes dominicanas (red simulada)
from urllib.parse import parse_qs, urlsplit

rd = pyt.rd
pedidos = []
FIG = [pol(nombre="A"), pol(nombre="B")]


def falsa(url, hosts, max_mb=50, timeout=120, headers=None, cuerpo=None, a_archivo=None):
    pedidos.append(url)
    assert urlsplit(url).scheme == "https" and urlsplit(url).hostname in ({hosts} if isinstance(hosts, str) else set(hosts)), url
    q = {k: v[0] for k, v in parse_qs(urlsplit(url).query).items()}
    if a_archivo:
        with open(a_archivo, "wb") as fh:
            fh.write(b"%PDF-1.4" + b"0" * 2000)
        return a_archivo
    if "mineria.gob.do" in url:
        return json.dumps({"type": "FeatureCollection", "features": [pol(Parties="Falcondo", Name="X")]}).encode()
    if "iderd" in url and q.get("request") == "GetCapabilities":
        return b"<wfs:FeatureType><wfs:Name>ign:municipios</wfs:Name><wfs:Title>Municipios</wfs:Title></wfs:FeatureType>"
    if "iderd" in url:
        return json.dumps({"features": FIG, "numberMatched": 2}).encode()
    raise AssertionError("url inesperada " + url)


rd._red.pedir = falsa
gdb = os.path.join(TMP, "rd.gdb")

mi = pyt.Mineria()
ps, p = params(mi)
assert "mineria" in p["capas"].filter.list
p["capas"].value, p["espacio"].value = [rd.ct.LAYERS[0]["key"]], gdb
m = Msg(); mi.execute(ps, m)
assert any("1 entidades" in x for x in m.m) and not m.e, m.m
print("11 OK catastro minero")

ide = pyt.Iderd()
ps, p = params(ide)
p["espacio"].value = gdb
m = Msg(); ide.execute(ps, m); assert any("ign:municipios" in x for x in m.m)
p["capa"].value = "ign:municipios"
m = Msg(); ide.execute(ps, m); assert any("2 entidades" in x for x in m.m)
print("12 OK IDERD")

ht = pyt.HojasTopograficas()
ps, p = params(ht)
m = Msg(); ht.execute(ps, m); assert any("Para descargar" in x for x in m.m)
codigo = rd.dm.topo_sheets()[0]["codigo"]
p["codigos"].value = codigo
convertidos = []
pyt.ea.pdf_a_tiff = lambda pdf, dpi=200: convertidos.append(pdf) or pdf[:-4] + ".tif"
m = Msg(); ht.execute(ps, m); assert convertidos and any("GeoTIFF" in x for x in m.m), m.m + m.w
print("13 OK hojas")

pyt.ea.agregar_wms = lambda url: None
m = Msg(); pyt.Parcelario().execute([], m)
assert any("New WMS Server" in x for x in m.w) and any("Aprobados" in x for x in m.m)
print("14 OK parcelario")

ej = pyt._ejecutor(gdb, False)
for nombre, args in (("mineria_descargar", {"capas": [rd.ct.LAYERS[0]["key"]]}), ("iderd", {"servicio": "iderd", "capa": "ign:municipios"}),
                     ("parcelario_wms", {}), ("hojas", {"familia": "topo"})):
    assert ej(nombre, args), nombre
nombres = [t["function"]["name"] if "function" in t else t["name"] for t in pyt.HERRAMIENTAS_IA]
assert len(nombres) == len(set(nombres)) and {"one_buscar", "one_descargar", "siuben", "iderd", "hojas"} <= set(nombres)
print("15 OK asistente con fuentes dominicanas")

ia._CACHE_MODELOS.clear()
ia._abrir = lambda url, cab, cuerpo, t: (200, json.dumps({"data": [{"id": "deepseek-flash"}, {"id": "models/x-pro"}, {"id": "text-embedding-3"}]}))
assert ia.modelos_de_cuenta("deepseek", "k") == ["deepseek-flash", "x-pro"]
assert ia.modelos_de_cuenta("deepseek", "") == ["deepseek-flash", "deepseek-v4-pro"]
ia._abrir = lambda *a: (401, "no")
assert ia.modelos_de_cuenta("openai", "mala") == list(ia.PROVIDERS["openai"]["models"])
print("16 OK modelos de la cuenta")
# la clave se guarda salvo que el proveedor la rechace, y se avisa de que ya existe
ai = pyt.AsistenteIA(); ps, p = params(ai)
p["proveedor"].value = "DeepSeek" if "DeepSeek" in p["proveedor"].filter.list else [x for x in p["proveedor"].filter.list if "DeepSeek" in x][0]
p["modelo"].value, p["pedido"].value, p["clave"].value, p["espacio"].value = "deepseek-flash", "hola", "sk-nueva", os.path.join(TMP, "k.gdb")
guardadas = []
original = ia.guardar_clave
ia.guardar_clave = lambda ruta, prov, clave: guardadas.append((prov, clave))
for estado, se_guarda in ((401, False), (500, True)):
    guardadas.clear(); ia._abrir = lambda *a, estado=estado: (estado, json.dumps({"error": {"message": "x"}}))
    pyt.ia.Cliente.__init__.__defaults__ = (pyt.ia.Cliente.__init__.__defaults__[0], pyt.ia.Cliente.__init__.__defaults__[1], lambda s: None)
    try:
        ai.execute(ps, Msg()); raise SystemExit("debia fallar")
    except RuntimeError:
        pass
    assert bool(guardadas) == se_guarda, (estado, guardadas)
ia.guardar_clave = original
p["clave"].value = None
os.environ["DEEPSEEK_API_KEY"] = "sk-env"; ai.updateMessages(ps); assert "Ya hay una clave" in p["clave"].warn; os.environ.pop("DEEPSEEK_API_KEY")
print("17 OK clave recordada")
# composicion con un arcpy simulado
NS = types.SimpleNamespace
creados = []


class Camara:
    scale = 37000.0

    def setExtent(self, e):
        creados.append("extent")

    def getExtent(self):
        return NS(XMin=0, YMin=0, XMax=1, YMax=1)


def marco(geo, mapa, nombre):
    creados.append("mapframe:" + nombre)
    return NS(camera=Camara(), getLayerExtent=lambda *a: NS(), addGrid=lambda i: creados.append("grid"))


def surround(geo, tipo, *a):
    creados.append(tipo)
    return NS()


capa = NS(name="Solicitudes", longName="Solicitudes", dataSource="x.gdb/s", isBasemapLayer=False,
          symbology=NS(renderer=NS(symbol=NS())))
mapa = NS(listLayers=lambda: [capa], spatialReference=NS(name="WGS_1984_UTM_Zone_19N", factoryCode=32619, projectionName="Transverse_Mercator", datumName=""),
          addDataFromPath=lambda r: capa, removeLayer=lambda c: None)
disenos = NS(createMapFrame=marco, createMapSurroundElement=surround, createTableFrameElement=lambda *a: creados.append("TABLE"),
             openView=lambda: None, exportToPDF=lambda r, resolution: creados.append("pdf"), exportToPNG=None)
proyecto = NS(activeMap=mapa, listMaps=lambda: [mapa], createLayout=lambda *a: disenos, createMap=lambda *a: mapa,
              listStyleItems=lambda *a: [NS(name="Measured Grid")],
              createTextElement=lambda lyt, g, t, texto_, *a, **k: creados.append("texto:" + k["name"]),
              createPictureElement=lambda *a: (_ for _ in ()).throw(RuntimeError("no existe")))
arcpy.mp.ArcGISProject = lambda x: proyecto
arcpy.Array = list
arcpy.Polygon = lambda *a: a[0]
arcpy.ListFields = lambda d: [NS(name="Nombre", type="String")]
o = {"titulo": "Solicitudes <Mineras> & mas", "capa_encuadre": "Solicitudes", "ubicacion_pais": "Solicitudes", "tabla": "Solicitudes", "logos": ["no.png"],
     "autor": "A;B", "codigo": "X-1", "formato": "PDF", "carpeta": os.path.join(TMP, "mapas"), "rectangulo": lambda e, sr: "r"}
m = Msg(); res = pyt.composicion.componer(o, m.addMessage, m.addWarningMessage)
for x in ("mapframe:Mapa principal", "mapframe:Ubicacion en el pais", "extent", "grid", "SCALE_BAR", "NORTH_ARROW", "LEGEND", "TABLE", "texto:titulo", "texto:creditos", "pdf"):
    assert x in creados, (x, creados, m.w)
assert len(m.w) == 1 and "logo" in m.w[0] and res["archivo"].endswith(".pdf"), m.w
assert pyt.composicion.escala_redonda(38850) == 40000 and pyt.composicion._limpio("a<&") == "a&lt;&amp;"
print("18 OK componer mapa")

# el asistente usa componer_mapa sin dar todos los parametros, y no puede tocar disenos con codigo
creados.clear()
salida = pyt._ejecutor(os.path.join(TMP, "a.gdb"), True)("componer_mapa", {"titulo": "Prueba"})
assert "Diseno creado" in salida and "pdf" in creados and "openView" not in creados, salida
for codigo in ("p.createLayout(1, 2, 'MILLIMETER')", "lyt.getDefinition('V3')"):
    try:
        pyt._ejecutor(os.path.join(TMP, "a.gdb"), True)("ejecutar_arcpy", {"codigo": codigo}); raise SystemExit("debia fallar")
    except RuntimeError as exc:
        assert "componer_mapa" in str(exc)
print("19 OK asistente compone mapa; disenos por codigo bloqueados")

# servidor de disenos: compone sobre una copia del proyecto y no sale de la carpeta permitida
import mcp_disenar
os.environ["RD_CARPETA_PROYECTOS"] = TMP
ruta = os.path.join(TMP, "Pruebas.aprx")
open(ruta, "w").write("x")
proyecto.defaultGeodatabase = os.path.join(TMP, "a.gdb")
proyecto.save = lambda: creados.append("save")
creados.clear()
res = mcp_disenar.trabajo_componer({"aprx": ruta, "titulo": "Copia", "formato": "PNG"})
assert res["proyecto_copia"] != ruta and os.path.exists(res["proyecto_copia"]) and "save" in creados, res
try:
    mcp_disenar.dentro(os.path.join(TMP, "..", "otro.aprx")); raise SystemExit("debia fallar")
except ValueError:
    pass
print("20 OK servidor de disenos")
print("ALL PASSED")
