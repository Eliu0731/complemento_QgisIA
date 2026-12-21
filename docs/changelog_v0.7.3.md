# v0.7.3: servidor MCP independiente (`servidor_mcp/`)

Pedido: llevar el complemento a RustGIS. Se descartó reescribirlo en Rust (los plugins WASM no tienen red ni estado; los de proceso no van en la versión web)
y se eligió extraer las herramientas de datos que no dependen de QGIS a un servidor MCP en Python.

## Cambios en el plugin (sin cambio de comportamiento)
- `datagua_core.py` e `iearth_core.py`: la lógica pura (KML→GeoJSON, filtros, catálogo y consultas de iEarth) sale de `datagua.py` e `iearthtools.py`, que ahora solo la conectan con QGIS y la reexportan.
- `tests/test_datagua.py`: el tope de entidades se cambia en `datagua_core`.
- Todas las suites pasan: test_v03, test_v04, test_v04b, test_ee, test_georef, test_providers, test_iearth, test_datagua.

## Servidor nuevo: `servidor_mcp/rd_datos_mcp` (0.1.0)
Seis herramientas: `fuentes_buscar`, `datagua_plataformas`, `datagua_descargar`, `geonames_buscar`, `iearth_catalogo`, `iearth_buscar`. Ver `servidor_mcp/README.md`.
- Descargas con urllib: https, anfitriones fijos (también en redirecciones), sin IP locales, tope de tamaño.
- GeoNames no devuelve `elevacion_m` (las alturas se leen del DEM).
- Pruebas: `test_herramientas.py` (sin red) y `test_stdio.py` (cliente MCP real por stdio; mcp 2.3.0).
- Compatible con mcp 1.x y 2.x (en 2.x los errores deben ser `ToolError` para que el mensaje llegue al cliente).

## Lo que no se hizo
- Cargar/recortar GeoTIFF de iEarth (GDAL), Earth Engine (credenciales) y caudales (sin API).
- No se comprobó que el asistente integrado de RustGIS use servidores MCP externos.
