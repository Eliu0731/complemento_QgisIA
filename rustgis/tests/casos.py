"""Casos comunes a las pruebas: (herramienta, parametros, capas esperadas, tablas esperadas, texto que debe aparecer)."""
BBOX = "-70.6, 18.8, -70.2, 19.1"
ZONA_NISAR = "-70.45, 18.9, -70.35, 19.0"
TOKEN_PRUEBA = "TOKEN-DE-PRUEBA"     # el que acepta el servidor simulado

HERRAMIENTAS = [
    ("sigeo-capas", {}, 0, 1, "Areas_Protegidas"),
    ("sigeo-descargar", {"capas": "Areas_Protegidas"}, 1, 0, "2 entidades"),
    ("one-buscar", {"consulta": "poblacion"}, 0, 2, "indicador 7"),
    ("one-descargar", {"indicador": 7}, 1, 0, "Unidad: personas"),
    ("one-descargar", {"capa": "geonode:provincias"}, 1, 0, "1 entidades"),
    ("mineria", {"capas": "exploracion_metalica"}, 1, 0, "1 entidades"),
    ("siuben", {"consulta": "pobreza"}, 0, 1, "abc123_0"),
    ("siuben", {"conjunto": "abc123_0"}, 1, 0, "1 entidades"),
    ("iderd", {"servicio": "iderd"}, 0, 1, "ign:municipios"),
    ("iderd", {"servicio": "iderd", "capa": "ign:municipios"}, 1, 0, "1 entidades"),
    ("datagua", {"capa": "estaciones"}, 1, 0, "1 entidades"),
    ("geonames", {"clase": "T montañas"}, 1, 0, "leelas del DEM"),
    ("iearth", {"bbox": BBOX, "anios": "2020"}, 1, 0, "Faltan por descargar: 1"),
    ("hojas", {"familia": "geologia SGN"}, 0, 1, "6072-IV Bonao"),
    ("hojas", {"familia": "geologia SGN", "codigos": "6072-IV"}, 0, 0, "Bonao ->"),
    ("gem15", {"bbox": BBOX}, 0, 0, "DEM 15 m GEM-15 DTM"),
    ("gem15", {"bbox": BBOX, "producto": "Superficie (DSM)", "crs": "WGS 84 (EPSG:4326)"}, 0, 0, "EPSG:4326"),
    ("soilgrids", {"bbox": BBOX}, 0, 0, "textura_USDA"),
    ("soilgrids", {"bbox": BBOX, "producto": "Arena, limo y arcilla (%)"}, 0, 0, "arcilla"),
    ("soilgrids", {"bbox": BBOX, "tabla_k": "clay=0.5", "rangos_k": "2:Baja; :Alta"}, 0, 0, "K_clases"),
    ("nisar-buscar", {"bbox": ZONA_NISAR}, 1, 1, "2 escenas"),
    ("nisar-humedad", {"bbox": ZONA_NISAR}, 0, 0, "NISAR humedad 2026-12-22"),
    ("nisar-radar", {"bbox": ZONA_NISAR}, 0, 0, "NISAR radar 2026-12-16"),
    ("nisar-humedad-gee", {"bbox": ZONA_NISAR, "inicio": "2026-12-01", "fin": "2026-12-29"}, 0, 0, "NISAR humedad GEE"),
]
