"""GEM-15 (Google Elevation Models, 15 m): recorta el DEM de una zona leyendo solo las ventanas necesarias de los COG.

La localizacion de celdas y las validaciones son las del complemento de QGIS (gem15.py); aqui el recorte usa
rasterio (el de QGIS usa osgeo, que no se instala con pip).
"""
import math
import os

from qgis_claude_agent import gem15 as gm
from rd_datos_mcp._red import RedError, pedir

import comun

HOSTS = ("storage.googleapis.com",)
MAX_MB = 600            # sin comprimir: unos 34 000 km2 a 15 m
BLOQUE = 1024


def celdas_disponibles(bbox):
    """(celdas que existen, ids sin cobertura) segun el catalogo STAC de cada grupo de 10 grados."""
    celdas = gm.cells_for_bbox(bbox)
    catalogos = {}
    for grupo in sorted({c["group"] for c in celdas}):
        try:
            texto = pedir(gm.group_catalog_url(grupo), HOSTS, max_mb=2, timeout=60).decode("utf-8")
        except RedError as exc:
            if "HTTP 404" not in str(exc):
                raise
            catalogos[grupo] = set()
            continue
        catalogos[grupo] = gm.parse_group_catalog(texto)
    hay = [c for c in celdas if c["cell"] in catalogos[c["group"]]]
    return hay, [c["cell"] for c in celdas if c not in hay]


def recortar(bbox, producto, destino, epsg=None, progreso=None):
    """Escribe en `destino` el recorte del bbox [o, s, e, n]. epsg=None: UTM de origen, sin remuestrear."""
    import numpy as np
    import rasterio
    from rasterio.enums import Resampling
    from rasterio.vrt import WarpedVRT
    from rasterio.warp import transform_bounds
    from rasterio.windows import Window

    try:
        bbox = gm.parse_bbox(list(bbox))
        mb = gm.estimate(bbox, 1)["mb_sin_comprimir"]
        if mb > MAX_MB:
            raise comun.EntradaError("La zona ocuparia unos %d MB sin comprimir (maximo %d). Acotala o pidela por partes." % (mb, MAX_MB))
        hay, sin_cobertura = celdas_disponibles(bbox)
    except gm.GemError as exc:
        raise comun.EntradaError(str(exc))
    if not hay:
        raise comun.EntradaError("GEM-15 no tiene celdas en esa zona. Revisa las coordenadas: oeste, sur, este, norte.")

    centro = ((bbox[0] + bbox[2]) / 2.0, (bbox[1] + bbox[3]) / 2.0)
    hay.sort(key=lambda c: not (c["lon0"] <= centro[0] < c["lon0"] + 1 and c["lat0"] <= centro[1] < c["lat0"] + 1))
    fuentes, vrts = [], []
    ajustes = {"GDAL_DISABLE_READDIR_ON_OPEN": "EMPTY_DIR", "GDAL_HTTP_TIMEOUT": "60", "GDAL_HTTP_MAX_RETRY": "3",
               "GDAL_HTTP_RETRY_DELAY": "2", "GDAL_HTTP_MERGE_CONSECUTIVE_RANGES": "YES", "VSI_CACHE": True}
    with rasterio.Env(**ajustes):
        try:
            for c in hay:                      # la celda del centro va primero: manda el CRS y la rejilla
                url = gm.asset_url(c["group"], c["cell"], producto)
                try:
                    fuentes.append(rasterio.open("/vsicurl/" + url))
                except rasterio.errors.RasterioError as exc:
                    raise comun.EntradaError("No se pudo abrir la celda %s de GEM-15: %s" % (c["cell"], str(exc)[:200]))
            base = fuentes[0]
            crs = rasterio.crs.CRS.from_epsg(epsg) if epsg else base.crs
            paso = gm.GSD / 111320.0 if crs.is_geographic else gm.GSD
            xmin, ymin, xmax, ymax = transform_bounds("EPSG:4326", crs, *bbox, densify_pts=21)
            misma_rejilla = crs == base.crs and not crs.is_geographic
            if misma_rejilla:                  # alinea a los pixeles de origen para copiar los valores tal cual
                x0, y0, paso = base.transform.c, base.transform.f, base.transform.a
                xmin = x0 + math.floor((xmin - x0) / paso) * paso
                xmax = x0 + math.ceil((xmax - x0) / paso) * paso
                ymin = y0 - math.ceil((y0 - ymin) / paso) * paso
                ymax = y0 - math.floor((y0 - ymax) / paso) * paso
            ancho, alto = max(1, int(round((xmax - xmin) / paso))), max(1, int(round((ymax - ymin) / paso)))
            rejilla = rasterio.transform.from_origin(xmin, ymax, paso, paso)
            metodo = Resampling.nearest if misma_rejilla and all(f.crs == crs for f in fuentes) else Resampling.bilinear
            for f in fuentes:
                vrts.append(WarpedVRT(f, crs=crs, transform=rejilla, width=ancho, height=alto, resampling=metodo,
                                      src_nodata=float("nan"), nodata=float("nan"), dtype="float32"))
            perfil = {"driver": "GTiff", "height": alto, "width": ancho, "count": 1, "dtype": "float32", "crs": crs,
                      "transform": rejilla, "nodata": float("nan"), "compress": "deflate", "predictor": 3}
            if ancho >= 512 and alto >= 512:
                perfil.update(tiled=True, blockxsize=512, blockysize=512)
            ventanas = [Window(x, y, min(BLOQUE, ancho - x), min(BLOQUE, alto - y))
                        for y in range(0, alto, BLOQUE) for x in range(0, ancho, BLOQUE)]
            validos, minimo, maximo = 0, None, None
            parcial = destino + ".parcial.tif"
            try:
                with rasterio.open(parcial, "w", **perfil) as dst:
                    for i, v in enumerate(ventanas):
                        datos = vrts[0].read(1, window=v)
                        for vrt in vrts[1:]:
                            huecos = np.isnan(datos)
                            if not huecos.any():
                                break
                            datos[huecos] = vrt.read(1, window=v)[huecos]
                        dst.write(datos, 1, window=v)
                        buenos = datos[~np.isnan(datos)]
                        if buenos.size:
                            validos += buenos.size
                            minimo = float(buenos.min()) if minimo is None else min(minimo, float(buenos.min()))
                            maximo = float(buenos.max()) if maximo is None else max(maximo, float(buenos.max()))
                        if progreso:
                            progreso(int(100 * (i + 1) / len(ventanas)))
                if not validos:
                    raise comun.EntradaError("El recorte salio vacio (todo sin dato): la zona es mar o un hueco de GEM-15.")
                os.replace(parcial, destino)
            except rasterio.errors.RasterioError as exc:
                raise comun.EntradaError("Fallo la lectura de GEM-15 (revisa la conexion y reintenta): %s" % str(exc)[:200])
            finally:
                if os.path.exists(parcial):
                    os.remove(parcial)
        finally:
            for r in vrts + fuentes:
                r.close()
    return {"archivo": destino, "ancho": ancho, "alto": alto, "crs": crs.to_string(), "celdas": [c["cell"] for c in hay],
            "sin_cobertura": sin_cobertura, "validos_pct": round(100.0 * validos / (ancho * alto), 1),
            "min": round(minimo, 1), "max": round(maximo, 1), "cita": gm.CITA}
