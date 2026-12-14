# qgis_claude_agent v0.7.1 — iEarth DataHub (GAIA)

Fecha: 2026-12-14.

Petición: que el complemento acceda a los datos de https://data-starcloud.pcl.ac.cn/iearthdata/map?id=13&r_id=13.

## Qué es ese dato
`id=13` es **GAIA** (Global Artificial Impervious Areas, grupo de Peng Gong): superficie artificial impermeable global, anual **1985-2025**, 30 m, en GeoTIFF por mosaicos de **5° x 5°** (~4-5 MB cada uno, 1490 archivos por año). Cita: Gong et al. (2020), *Remote Sensing of Environment* 236, 111510.

## Cómo funciona iEarth (comprobado en la web real)
- **Público, sin sesión**: catálogo (`GET /aiforearth/api/data/getCatalogTree?id=13`), listado de archivos (`POST .../getFileListByPage`) y búsqueda por polígono (`POST .../polygonQuery` con `polygon` en WKT, `table` y `path`), que devuelve nombre, tamaño y huella de cada mosaico.
- **Con sesión**: la descarga (`POST /starcloud/api/file/downloadResource` con un token Bearer del usuario). El plugin **no la automatiza, no pide ni guarda ese token**.

## Herramienta nueva: `iearth`
| Acción | Qué hace |
|---|---|
| `catalogo` | Tabla, años y estructura de un dato de iEarth (id por defecto 13) |
| `buscar` | Mosaicos que cubren una región (`bbox` o `capa`) en los años pedidos (hasta 12): tamaño, huella, cuáles ya están en disco, un `.txt` con la lista a descargar y los pasos |
| `cargar` | Con los `.tif` ya descargados: mosaica (VRT), recorta a la región (GeoTIFF comprimido) y abre una capa por año, con mín/máx/media de los valores |

Flujo: `buscar` → el usuario descarga con su cuenta de iEarth a la carpeta indicada → `cargar`.

## Decisiones y límites
- Entrada nueva en el catálogo (`iearth_datahub`, 58 fuentes) para que el host quede permitido.
- No se aplica estilo por valores: no se pudo inspeccionar un mosaico real sin descargarlo (exige sesión); se informan mín/máx/media y se simboliza después.
- Para **GAIA 1985-2018** hay una vía sin descargas: Earth Engine, asset `Tsinghua/FROM-GLC/GAIA/v10` (CC BY 4.0) con la herramienta `earth_engine`. 2019-2025 solo está en iEarth.
- Otros ids de iEarth deberían funcionar si comparten la estructura (catálogo → tabla → polígono), pero solo se verificó el 13.
- iEarth publicó un aviso de mantenimiento en septiembre; si el servicio no responde, `iearth` devuelve el error del servidor.
- Pruebas automáticas: `tests/test_iearth.py` (red y GDAL simulados).
- Verificado en el QGIS 3.44.9 del usuario: `catalogo` y `buscar` contra la API real de iEarth (Barahona, 2000 y 2024: 1 mosaico por año, `GAIA_<año>_-75_20.tif`, ~4,3-4,5 MB); `cargar` con GeoTIFF sintéticos con el mismo nombre y cuadrícula que GAIA (recorte a 60x60 px correcto, mosaico de dos teselas contiguas correcto). Los mosaicos reales no se pudieron abrir porque la descarga exige sesión: el rango y significado de los valores de GAIA se confirma con el primer archivo real.
