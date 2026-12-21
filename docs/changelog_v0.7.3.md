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

## Verificación real (21-dic-2026, Python 3.12 de QGIS 3.44.9, sin tocar el plugin instalado)
Ejecutado desde el commit 81c2fe4 en una carpeta temporal (borrada después):
- `datagua_descargar estaciones` con bbox de Barahona: 586 entidades en el mapa, 29 devueltas (Regiones 1, Cuencas 10, Registros de Lluvia 12, Registros de Caudal 6), igual que con el plugin en QGIS. La estación 4986 «Barahona» cae en [-71.10278, 18.21389].
- `datagua_descargar curvas_idf`: 93 de 93 (60 puntos + 1 polígono + 32 puntos).
- `geonames_buscar` «barahona» clase P: Santa Cruz de Barahona (PPLA, 77 160 hab.); 38 montes (clase T, código MT) dentro del bbox; los GeoJSON no traen `elevacion_m`.
- `iearth_catalogo`: GAIA 1985-2025 (41 años). `iearth_buscar` Barahona 2000-2024 cada 4 años: 7 mosaicos, 30,5 MB.
No se probó con un cliente real de RustGIS.
