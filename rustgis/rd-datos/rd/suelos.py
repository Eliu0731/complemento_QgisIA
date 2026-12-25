"""SoilGrids: convierte los GeoTIFF crudos (g/kg) a % o a clases de textura USDA con rasterio."""
import os
from xml.sax.saxutils import escape

from qgis_claude_agent import soilgrids_core as sc


def _leer(ruta):
    import rasterio

    with rasterio.open(ruta) as src:
        return src.read(1), src.transform, src.crs


def _escribir(ruta, datos, transform, crs, nodata, colores=None, nombres=None):
    import rasterio

    perfil = {"driver": "GTiff", "height": datos.shape[0], "width": datos.shape[1], "count": 1, "dtype": str(datos.dtype),
              "crs": crs, "transform": transform, "nodata": nodata, "compress": "deflate"}
    if colores:
        perfil["photometric"] = "palette"
    with rasterio.open(ruta, "w", **perfil) as dst:
        if colores:
            dst.write_colormap(1, {int(c): tuple(rgb) + (255,) for c, rgb in colores.items()})
        dst.write(datos, 1)
    if nombres:                     # nombres de clase para la leyenda (archivo auxiliar de GDAL)
        filas = "".join("<Category>%s</Category>" % escape(n) for n in nombres)
        with open(ruta + ".aux.xml", "w", encoding="utf-8") as fh:
            fh.write('<PAMDataset><PAMRasterBand band="1"><CategoryNames>%s</CategoryNames></PAMRasterBand></PAMDataset>' % filas)
    return ruta


def porcentajes(rutas, destino_de):
    """rutas {variable: GeoTIFF g/kg} -> [(ruta en %, nombre de capa)]."""
    arreglos, transform, crs = {}, None, None
    for var, ruta in rutas.items():
        arreglos[var], transform, crs = _leer(ruta)
    hechas = []
    for var, pct in sc.pct_arrays(arreglos).items():
        hechas.append((_escribir(destino_de(var), pct, transform, crs, sc.NODATA_PCT), sc.NOMBRES_VAR[var]))
    return hechas


def texturas(rutas, destino, k_por_clase=None, rangos=None, destino_k=None, destino_rangos=None):
    """Raster de clases USDA y, con la tabla K del usuario, K (cm/h) y sus rangos. Devuelve ([(ruta, nombre)], conteos, conteos_k)."""
    arena, transform, crs = _leer(rutas["sand"])
    limo, _, _ = _leer(rutas["silt"])
    arcilla, _, _ = _leer(rutas["clay"])
    clases, conteo = sc.texture_array(arena, limo, arcilla)
    colores = {c: rgb for c, _, _, rgb in sc.TEXTURAS}
    nombres = [""] + [es for _, _, es, _ in sc.TEXTURAS]
    hechas = [(_escribir(destino, clases, transform, crs, 0, colores, nombres), "textura_USDA")]
    conteo_k = None
    if k_por_clase:
        k, rc, conteo_k = sc.k_arrays(clases, k_por_clase, rangos or [])
        hechas.append((_escribir(destino_k, k, transform, crs, sc.NODATA_PCT), "K_cm_h"))
        if rc is not None:
            nombres_k = [""] + [etiqueta for _, etiqueta in rangos]
            hechas.append((_escribir(destino_rangos, rc, transform, crs, 0, sc.k_class_colors(len(rangos)), nombres_k), "K_clases"))
    return hechas, conteo, conteo_k
