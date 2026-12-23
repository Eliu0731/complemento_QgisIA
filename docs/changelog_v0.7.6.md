# v0.7.6: núcleo compartido (QGIS, servidor MCP y ArcGIS Pro) y caja de herramientas de ArcGIS Pro

Pedido: «¿es posible crear algo semejante para ArcGIS Pro?». Respuesta elegida por el usuario: **Python Toolbox con las herramientas de datos**, para **ArcGIS Pro 3.7**.

## Qué cambia
- `sigeo_core.py` (nuevo): la parte pura de `sigeo_rd` (URLs, validación, lectura de respuestas, GeoJSON) sale de `sigeo.py`; el comportamiento en QGIS no cambia.
- `soilgrids_core.py`: el cálculo (% , clases USDA, K) pasa a funciones numpy puras (`pct_arrays`, `texture_array`, `k_arrays`); GDAL solo lee y escribe. Se quita el estadístico `uncertainty` (su unidad no se verificó); quedan `mean`, `Q0.05`, `Q0.5`, `Q0.95`.
- `servidor_mcp`: nuevas herramientas `sigeo_capas`, `sigeo_descargar` y `soilgrids_descargar` (GeoTIFF crudo en g/kg).
- `arcgis_pro/` (nuevo): `RD_Datos.pyt` con 6 herramientas (SIGEO RD listar/descargar, DATAGUA, GeoNames, SoilGrids, iEarth buscar), `rd_datos_pro/` (ayudas puras y capa ArcPy), `vendor/` (copia del núcleo compartido; se regenera con `herramientas/empaquetar.py`) y README.

## Diseño
- La caja reutiliza las funciones de `rd_datos_mcp.herramientas` (red + archivos en disco) y solo convierte con ArcPy: GeoJSON normalizado → `JSON To Features`; GeoTIFF → NumPy → `NumPyArrayToRaster`.
- Mismas reglas que el complemento: sin login ni token del SIGEO RD, sin tabla de K propia (solo la que aporte el usuario), iEarth solo busca (el usuario descarga con su cuenta).
- GeoNames: la altura no se incluye (léase del DEM).

## Verificación
- Todas las suites en verde (test_v03, test_v04, test_v04b, test_ee, test_georef, test_providers, test_iearth, test_datagua, test_sigeo, test_soilgrids, test_soilgrids_core, servidor_mcp/test_herramientas y test_stdio, arcgis_pro/test_comun y test_pyt).
- `test_pyt.py` carga `RD_Datos.pyt` con un **arcpy simulado**: parámetros, validaciones y el flujo de cada `execute` con red y rásteres simulados.

## Límite honesto
No hay ArcGIS Pro en el entorno de desarrollo: `JSON To Features`, `RasterToNumPyArray`/`NumPyArrayToRaster`, la tabla de atributos de los rásteres de clases, la simbología y añadir al mapa **no se han ejecutado en un Pro real**. Requiere prueba del usuario.
