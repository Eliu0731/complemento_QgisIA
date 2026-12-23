import os, sys
_H = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, os.path.join(_H, ".."))
from rd_datos_pro import comun as c

def raises(fn, text, *a):
    try: fn(*a)
    except c.EntradaError as exc: assert text.lower() in str(exc).lower(), (text, str(exc)); return
    raise AssertionError("no lanzo error: " + text)

# nombres
assert c.nombre_campo("Nombre del sitio") == "Nombre_del_sitio" and c.nombre_campo("2020 ha") == "c_2020_ha" and c.nombre_campo("OBJECTID") == "OBJECTID_1"
assert c.nombre_campo("área") == "rea"
assert c.nombre_campo("", ()) == "campo" and c.nombre_campo("a", ["A"]) == "a_2" and len(c.nombre_campo("x" * 100)) == 60
assert c.nombre_salida("SoilGrids", "arcilla", "0-5cm", "%") == "SoilGrids_arcilla_0_5cm" and c.nombre_salida("Árboles", "2024") == "Arboles_2024" and c.nombre_salida("1x") == "d_1x" and c.nombre_salida("") == "salida"
# geometria dominante
P = {"type": "Point", "coordinates": [0, 0]}; L = {"type": "MultiLineString", "coordinates": []}; G = {"type": "Polygon", "coordinates": []}
assert c.tipo_geometria([{"geometry": P}, {"geometry": P}, {"geometry": G}]) == "POINT" and c.tipo_geometria([{"geometry": L}]) == "POLYLINE" and c.tipo_geometria([{"geometry": G}]) == "POLYGON"
raises(c.tipo_geometria, "geometrias", [{"geometry": None}, {}])
# preparar_geojson
F = lambda g, **p: {"type": "Feature", "geometry": g, "properties": p}
feats = [F(P, nombre="A", lluvia=None, anio=2000, ok=True, extra={"x": 1}, **{"Código x": 1}),
         F(P, nombre="B", lluvia=12.5, anio=2001, ok=False, extra=[1, 2], **{"Código x": 2}),
         F(P, nombre=None, lluvia=3, anio=2002, ok=True, extra=None, **{"Código x": 3.5})]
out, mapa = c.preparar_geojson(feats)
assert mapa["Código x"] == "C_digo_x" and set(out[0]["properties"]) == set(mapa.values())
assert out[0]["properties"]["nombre"] == "B", "la primera es la de menos nulos"
by = {f["properties"]["nombre"]: f["properties"] for f in out}
assert by["A"]["lluvia"] is None and by["B"]["lluvia"] == 12.5 and by[""]["lluvia"] == 3.0 and isinstance(by[""]["lluvia"], float), "numerica con primera no nula: se mantiene (int y float -> float)"
assert by["A"]["anio"] == 2000 and isinstance(by["B"]["anio"], int), "numerica completa se mantiene"
assert isinstance(by["A"]["C_digo_x"], float) and by["B"]["C_digo_x"] == 2.0, "int y float mezclados -> float"
assert by["A"]["ok"] == "true" and by["B"]["ok"] == "false" and by["A"]["extra"] == '{"x": 1}' and by["B"]["extra"] == "[1, 2]" and by[""]["extra"] == ""
assert all(f["geometry"] == P for f in out) and len(out) == 3
raises(c.preparar_geojson, "no hay entidades", [])
o2, _ = c.preparar_geojson([F(P, a="x"), F(P, b=1)])
assert set(o2[0]["properties"]) == {"a", "b"} and o2[0]["properties"]["b"] == "" and o2[0]["properties"]["a"] == "x", "columna nula en la primera -> texto vacio"
o3, _ = c.preparar_geojson([F(P, v=None), F(P, v=5)]); assert [f["properties"]["v"] for f in o3] == [5, None], "se elige primero la entidad con menos nulos: la columna numerica se mantiene"
# textos de K y rangos
assert c.parse_k("clay=0,06; sand = 21\nloam=4") == {"clay": 0.06, "sand": 21.0, "loam": 4.0} and c.parse_k("") == {}
raises(c.parse_k, "clase=valor", "clay 0.06"); raises(c.parse_k, "no es un numero", "clay=abc")
assert c.parse_rangos("2:Baja; 5:Media; :Alta") == [{"max": 2.0, "etiqueta": "Baja"}, {"max": 5.0, "etiqueta": "Media"}, {"max": None, "etiqueta": "Alta"}] and c.parse_rangos(None) == []
raises(c.parse_rangos, "limite:etiqueta", "Baja"); raises(c.parse_rangos, "no es un numero", "x:Baja")
# region
class E:  XMin, YMin, XMax, YMax = -71.7, 17.7, -70.9, 18.4
assert c.region_de_valor(E()) == (-71.7, 17.7, -70.9, 18.4) and c.region_de_valor("-71,7 17,7 -70,9 18,4") == (-71.7, 17.7, -70.9, 18.4) and c.region_de_valor(None) is None
raises(c.region_de_valor, "region", "Same as display")
print("comun: ALL PASSED")
