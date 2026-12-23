import sys, os
_H = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, os.path.join(_H, "..", "plugin"))
import numpy as np
from qgis_claude_agent import soilgrids_core as sc

E = sc.SoilgridsError
def raises(fn, text, *a, **k):
    try: fn(*a, **k)
    except E as exc: assert text.lower() in str(exc).lower(), (text, str(exc)); return
    raise AssertionError("no lanzo error: " + text)

# 1. centroides de las 12 clases USDA (tabla de composicion tipica de PNNL/MEPAS: arena/limo/arcilla)
CENT = {"sand": (92, 5, 3), "loamy sand": (83, 11, 6), "sandy loam": (65, 25, 10), "loam": (42, 38, 20), "silt loam": (20, 65, 15), "silt": (7, 88, 5),
        "sandy clay loam": (60, 14, 26), "clay loam": (32, 35, 33), "silty clay loam": (10, 57, 33), "sandy clay": (52, 7, 41), "silty clay": (7, 46, 47), "clay": (20, 20, 60)}
names = {en: code for code, en, _, _ in sc.TEXTURAS}
for en, (s, t, c) in CENT.items():
    assert sc.clase_textura(s, t, c) == names[en], (en, sc.clase_textura(s, t, c))

# 2. cobertura exhaustiva del triangulo (paso 1%) y coherencia escalar/vectorizada
S, T, C = [], [], []
for c in range(0, 101):
    for s in range(0, 101 - c):
        S.append(s); T.append(100 - s - c); C.append(c)
S, T, C = map(np.array, (S, T, C))
vec = sc.clases_textura(S, T, C)
sca = np.array([sc.clase_textura(s, t, c) for s, t, c in zip(S, T, C)])
assert (vec == sca).all()
assert (vec > 0).all(), "puntos sin clase: %s" % list(zip(S[vec == 0], T[vec == 0], C[vec == 0]))[:10]
assert set(np.unique(vec)) == set(range(1, 13)), np.unique(vec)

# 3. suma 999/1001 (g/kg): se normaliza y no deja huecos; 0,0,0 = sin dato
rng = np.random.default_rng(1)
a = rng.integers(0, 1001, 20000); b = rng.integers(0, 1001 - a); c2 = 1000 - a - b
noise = rng.integers(-1, 2, 20000)
out = sc.clases_textura(a / 10, b / 10, (c2 + noise) / 10)
assert (out > 0).all()
assert sc.clase_textura(0, 0, 0) == 0 and sc.clases_textura([0], [0], [0])[0] == 0

# 4. validaciones
assert sc.parse_variables(None) == ["clay", "sand", "silt"] and sc.parse_variables(["Arcilla", "arena", "clay"]) == ["clay", "sand"]
raises(sc.parse_variables, "no valida", ["roca"])
assert sc.parse_depths(None) == ["0-5cm"] and sc.parse_depths(["5-15", "15-30cm"]) == ["5-15cm", "15-30cm"]
raises(sc.parse_depths, "no valida", ["0-10cm"])
raises(sc.parse_depths, "demasiadas", list(sc.PROFUNDIDADES), 3)
assert sc.parse_stat(None) == "mean" and sc.parse_stat("q0.5") == "Q0.5"
raises(sc.parse_stat, "no valido", "media")
assert sc.check_bbox([-71.7, 17.7, -70.9, 18.4]) == [-71.7, 17.7, -70.9, 18.4]
raises(sc.check_bbox, "invertida", [-70, 17, -71, 18]); raises(sc.check_bbox, "demasiado grande", [-80, 10, -70, 20]); raises(sc.check_bbox, "numeros", ["a", 1, 2, 3])

# 5. plan
p = sc.plan({"profundidades": ["0-5cm", "5-15cm"]}, "descargar", [-71.7, 17.7, -70.9, 18.4])
assert len(p["jobs"]) == 6 and p["jobs"][0]["coverage"] == "clay_0-5cm_mean" and p["jobs"][3]["coverage"] == "clay_5-15cm_mean"
p = sc.plan({"variables": ["clay"]}, "textura", [-71.7, 17.7, -70.9, 18.4])
assert [j["var"] for j in p["jobs"]] == ["clay", "sand", "silt"], "textura ignora variables y pide las tres"
raises(sc.plan, "region", {}, "descargar", None)
raises(sc.plan, "maximo", {"profundidades": list(sc.PROFUNDIDADES), "variables": ["clay", "sand", "silt"]}, "descargar", [-71.7, 17.7, -70.9, 18.4])
raises(sc.plan, "no valido", {"estadistico": "uncertainty"}, "textura", [-71.7, 17.7, -70.9, 18.4])
raises(sc.plan, "k_por_textura", {"rangos_k": [{"max": 1, "etiqueta": "a"}]}, "textura", [-71.7, 17.7, -70.9, 18.4])

# 6. URL del WCS (la misma forma que se probo contra maps.isric.org)
u = sc.wcs_url("clay", "clay_0-5cm_mean", [-71.7, 17.7, -70.9, 18.4])
assert u.startswith("https://maps.isric.org/mapserv?map=%2Fmap%2Fclay.map&SERVICE=WCS&VERSION=2.0.1&REQUEST=GetCoverage&COVERAGEID=clay_0-5cm_mean&FORMAT=image%2Ftiff")
assert "SUBSET=Lat%2817.7%2C18.4%29" in u and "SUBSET=Long%28-71.7%2C-70.9%29" in u

# 7. tabla de K y rangos
assert sc.table_k({"Sand": 21, "arcilla": "0.06"}) == {1: 21.0, 12: 0.06}
raises(sc.table_k, "desconocida", {"roca": 1}); raises(sc.table_k, "numero", {"sand": "x"}); raises(sc.table_k, ">= 0", {"sand": -1}); raises(sc.table_k, "objeto", [1])
r = sc.clean_ranges([{"max": 1, "etiqueta": "Lenta"}, {"max": 5, "etiqueta": "Media"}, {"max": None, "etiqueta": "Rapida"}])
assert r == [(1.0, "Lenta"), (5.0, "Media"), (None, "Rapida")]
assert [sc.range_index(v, r) for v in (0.5, 1, 1.01, 5, 99)] == [1, 1, 2, 2, 3]
raises(sc.clean_ranges, "orden creciente", [{"max": 5, "etiqueta": "a"}, {"max": 1, "etiqueta": "b"}])
raises(sc.clean_ranges, "ultimo", [{"max": None, "etiqueta": "a"}, {"max": 1, "etiqueta": "b"}])
raises(sc.clean_ranges, "etiqueta", [{"max": 1}])
# 8. funciones numpy puras (las usan QGIS, el servidor MCP y ArcGIS Pro)
cl = np.array([[400, 0, 100]], dtype="int16"); sa = np.array([[300, 0, 800]], dtype="int16"); si = np.array([[300, 0, 100]], dtype="int16")
p = sc.pct_arrays({"clay": cl, "sand": sa, "silt": si})
assert p["clay"].dtype == np.float32 and p["clay"].tolist() == [[40.0, sc.NODATA_PCT, 10.0]] and p["sand"].tolist() == [[30.0, sc.NODATA_PCT, 80.0]]
p1 = sc.pct_arrays({"clay": np.array([[0, 250]], dtype="int16")}); assert p1["clay"].tolist() == [[sc.NODATA_PCT, 25.0]], "una sola variable: el 0 es sin dato"
raises(sc.pct_arrays, "mismo tamano", {"clay": cl, "sand": np.zeros((2, 2), dtype="int16")})
cls, counts = sc.texture_array(sa, si, cl)
assert cls.tolist() == [[12, 0, 3]] and counts["Arcilla"] == 1 and counts["Franco arenoso"] == 1 and sum(counts.values()) == 2
raises(sc.texture_array, "mismo tamano", sa, si, np.zeros((2, 2)))
k, rc, cnt = sc.k_arrays(cls, {12: 2.0, 3: 6.0}, sc.clean_ranges([{"max": 3, "etiqueta": "baja"}, {"max": None, "etiqueta": "alta"}]))
assert k.tolist() == [[2.0, sc.NODATA_PCT, 6.0]] and rc.tolist() == [[1, 0, 2]] and cnt == {"baja": 1, "alta": 1}
k2, rc2, cnt2 = sc.k_arrays(cls, {12: 2.0}, []); assert rc2 is None and cnt2 is None and k2.tolist() == [[2.0, sc.NODATA_PCT, sc.NODATA_PCT]]
assert sc.k_class_colors(3)[1] == (215, 48, 39) and sc.k_class_colors(3)[3] == (69, 117, 180) and len(sc.k_class_colors(1)) == 1
print("soilgrids_core: ALL PASSED")
