# qgis_claude_agent v0.6.5 — GEM-15 (Google Elevation Models, 15 m)

Fecha: 2026-12-06. Parche: `aplicar_parche_gem15.py` (0.6.4 -> 0.6.5). Copia de seguridad en `_backup_v0.6.4_pre_gem15`.

## Nueva herramienta `gem15`
Recorta DTM/DSM de GEM-15 (15 m, sin clave) por bbox leyendo solo las ventanas necesarias de los COG por `/vsicurl` con `gdal.Warp`. No descarga celdas completas (DTM ~50-260 MB, DSM ~0.2-1.3 GB por celda de 1x1 grado).

Acciones:
- `info`: resumen del producto, licencia y datum.
- `cells`: celdas/URLs/items STAC que cubren un bbox y estimación del recorte (sin descarga).
- `load`: recorta, guarda en `downloads/`, carga la capa en el grupo "Claude" con rampa hipsométrica. Corre en segundo plano (QgsTask), con confirmación y cancelación; respeta `max_download_mb` (300 por defecto).

Argumentos: `bbox` [oeste, sur, este, norte], `product` (`dtm` por defecto / `dsm`), `bands` (DSM: dsm, dsm_percentile_5/50/95, dsm_std), `crs` (nativo UTM o EPSG), `resampling` (near/bilinear/cubic), `name`, `reason`. Máximo 16 celdas.

## Datos
- Catálogo STAC estático: catálogo -> colección `gem-15` (297 grupos de 10°) -> catálogo de grupo -> item.
- Grupo = esquina SW del bloque de 10° (`p10_m80`); celda `w{lon}s{lat}` (`wm71s18`).
- Activo: `.../gem-15_v1.1.0/{grupo}/{celda}/{dtm|dsm}/zall/mosaic.tif`; float32, nodata NaN, UTM local.
- Cobertura latitud -61 a 84. Licencia CC-BY-4.0 © Google (citar). Datum vertical EGM96 según el visor bertt/gem15 (confirmar en la documentación de Google).
- Hay NaN genuinos (mar, huecos, relieve abrupto): propiedad del dato, no fallo del recorte.
- DSM es superficie (árboles/edificios): no usarlo para hidrología o pendientes.

## Cambios en el código
- `gem15.py` nuevo (funciones puras + `clip`).
- `webtools.py`: esquema y `_tool_gem15`, `_style_dem`; `gem15` en `NET_TOOLS` y `DATA_WRITE_TOOLS`.
- `agent.py`: línea de guía para elevación de alta resolución.
- `catalog.json`: entrada `gem15` (51 fuentes).

## Validación
- Pruebas sintéticas: todas las suites en verde (bloque 9g9d).
- Real (QGIS del usuario, plugin 0.6.5): `info` y `cells` (Distrito Nacional: 2 celdas wm71s18/wm70s18, 7,8 Mpx) correctos. `load` DTM Santo Domingo [-69.99,18.43,-69.83,18.53]: EPSG:32619, 1131x744 px, 1,77 MB, 77,4 % válidos, -2,2 a 68 m, ~25 s sin bloquear la interfaz. `load` DSM 2 bandas en EPSG:4326 con bilinear: 297x223 px, 96,8 % válidos. Render comprobado; capas y archivos de prueba eliminados.
