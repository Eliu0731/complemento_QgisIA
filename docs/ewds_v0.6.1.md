# qgis_claude_agent: ewds_download (GloFAS, Copernicus EWDS), parche v0.6.1 (2026-12-04)

Nota: esto se documenta aparte para no pisar `changelog_historial.md` (que ya recoge v0.5.2 animate_layers y v0.6.0).

## Qué añade
- Herramienta `ewds_download`: datos de GloFAS del Early Warning Data Store (`https://ewds.climate.copernicus.eu/api/retrieve/v1`), dataset `cems-glofas-historical` (reanálisis hidrológico desde 1979; v5.0 por defecto, `system_version` configurable). Variables: `river_discharge_in_the_last_24_hours`, `runoff_water_equivalent`, `snow_depth_water_equivalent`, `soil_wetness_index`. Malla 0,05°, NetCDF o GRIB2.
- Parámetros: `bbox` y `years` obligatorios (`months`, `days`, `variable`, `product_type` consolidated/intermediate, `data_format`, `system_version`, `wait_minutes` 1-120, `job_id`, `reason`, `name`). Estima el tamaño (celdas × días × 4 B) frente al límite de descarga; pide confirmación.
- Flujo: POST `/processes/cems-glofas-historical/execution` (respaldo `/execute/` si da 404/405) con `{"inputs": {...}}` y `area` [N, O, S, E]; consulta periódica de `/jobs/<id>` (estados accepted/running/successful/failed/rejected; intervalo 6 s creciente hasta 20 s); `/jobs/<id>/results` → enlace de descarga; descarga sin token (otro host; `_gate` pide permiso una vez); detección NetCDF/GRIB/ZIP por cabecera; carga como raster (cada día una banda); aviso si la extensión del raster no coincide con el área (problema conocido de longitudes negativas en el recorte de GloFAS). Si la cola tarda más que la espera, devuelve `job_id` y se recupera llamando solo con `job_id`.
- Seguridad: token del EWDS guardado como fuente `ewds` (Ajustes > Adjuntos y datos > Claves de fuentes de datos), enviado solo en la cabecera `PRIVATE-TOKEN` a `ewds.climate.copernicus.eu`; `net.HttpJob` quita `PRIVATE-TOKEN` en redirecciones a otro host; el token se oculta en errores; el prompt prohíbe pedirlo o aceptarlo en el chat; errores con pistas (licencia no aceptada, token caducado, cuota).
- Catálogo: ficha `ewds` (`verified: false`; 48 fuentes). Textos de confirmación en `dock.CONFIRM_TEXTS` (también el de OpenTopography, que usaba el texto por defecto "Ejecutar").

## Entrega
- Como la instalación del usuario (v0.6.0) estaba por delante del entorno de desarrollo, la entrega fue un parche autoverificable (inserta el código en anclajes; comprueba todos antes de escribir; copia en `_backup_v<versión>_pre_ewds/`; idempotente; respeta CRLF; sube la versión +1 y añade changelog/README). Ya no hace falta: el código completo está en `plugin/`.
- Verificación: pruebas 9g6 (`tests/test_v04.py`) y GUI (token en Ajustes); parche probado sobre v0.5.1 limpia (resultado idéntico a la build), sobre una copia simulada de v0.6.0 con CRLF y archivos extra (las 5 suites pasan) y aborto limpio si falta un anclaje.

## Pendiente / sin verificar
- Probar con cuenta y token reales del EWDS: valores de v5.0 (`system_version`, nombres de variables y `hmonth`), ruta de ejecución, forma de la respuesta de `/results` y host de descarga.
- Pronósticos GloFAS en tiempo real: requieren solicitud al soporte de ECMWF; la versión v5.0 preoperacional está en la plataforma Stage de GloFAS.
