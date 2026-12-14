# qgis_claude_agent v0.7.0 — Google Earth Engine

Fecha: 2026-12-14.

Petición: que el complemento se conecte a Google Earth Engine, con las cuatro capacidades: ver imágenes como capa, estadísticas y series de tiempo, descargar recortes en GeoTIFF y ejecutar código de `ee` / exportar. La librería se instala dentro del plugin.

## Herramienta nueva: `earth_engine`
Una sola herramienta con acciones (`action`):

| Acción | Qué hace | Permiso |
|---|---|---|
| `estado` | Comprueba librería, proyecto de Google Cloud y conexión | no |
| `instalar` | `pip install --target` de `earthengine-api` en `<perfil>/claude_agent/lib` | sí |
| `autenticar` | Abre el navegador para que el usuario inicie sesión (`ee.Authenticate(auth_mode="localhost")`) | sí |
| `configurar` | Guarda el proyecto de Google Cloud (ajuste `ee_project`) | no |
| `info` | Bandas, fechas y número de imágenes de un dato | no |
| `capa` | Imagen, colección o índice (NDVI, NDWI, MNDWI, NBR, NDBI, EVI, SAVI) como capa de teselas | no |
| `estadisticas` | Valores por polígono de una capa/bbox/GeoJSON; con `paso` (día, semana, mes, año) una serie temporal; con `areas_por_clase` hectáreas por clase. Escribe CSV y carga una capa | no |
| `descargar` | Recorte en GeoTIFF local (tope de Earth Engine ~32 MB y el ajuste de descarga del plugin) y lo carga | no |
| `ejecutar` | Código Python con `ee` ya inicializado; el resultado va en `result` | sí, enseñando el código |
| `exportar` | Tarea de exportación a Drive o a un asset | sí |
| `tareas` | Lista o consulta tareas; con `cancelar` la cancela | solo para cancelar |

Fuentes con nombre propio: `sentinel2`, `landsat`, `sentinel1`, `srtm`, `cop30`, `worldcover`, `dynamicworld`, `jrc_agua`, `hansen`, `chirps`, `modis_ndvi`; o cualquier `asset` de Earth Engine (ids en el catálogo STAC, que el agente consulta con `fetch_url`).

## Decisiones
- **Librería fuera del código del plugin**: `pip --target <perfil>/claude_agent/lib --only-binary=:all:`, añadida al final de `sys.path` para que los paquetes de QGIS tengan prioridad. Sobrevive a las actualizaciones del plugin y no toca el Python de QGIS.
- **El plugin nunca lee ni guarda tu token.** `ee.Initialize` lee el archivo de credenciales de la propia librería; el plugin solo puede leer la clave `project`. Los mensajes de error pasan por un filtro que borra tokens y claves.
- Proyecto: ajuste `ee_project` → variable `EARTHENGINE_PROJECT` → clave `project` de las credenciales.
- Los cálculos van en una `QgsTask` (QGIS no se congela) y todo lo que escribe o gasta cuota queda bajo el modo solo lectura y el interruptor de herramientas de red.
- Las teselas de `capa` las calcula Earth Engine bajo demanda y **caducan**; para conservar un resultado hay que usar `descargar` o `exportar`.

## Límites
- Las llamadas de Earth Engine no usan el proxy de QGIS.
- Cada cálculo gasta la cuota de la cuenta del usuario; `exportar` a Drive escribe en su cuenta.
- Pruebas automáticas con un `ee` simulado (`tests/test_ee.py`).
- Verificado de verdad en el QGIS 3.44.9 del usuario (proyecto `ee-eliu`, earthengine-api 1.7.57): estado, ids y bandas de los 11 presets, capa NDVI Sentinel-2 sobre Barahona (31 imágenes), estadísticas por polígono, serie mensual, áreas por clase de WorldCover, descarga de GeoTIFF alineada con el mapa base, ejecución de código y la ventana de confirmación de `exportar` (rechazada: no se lanzó ninguna exportación ni se escribió nada en su Drive).
- Con datos reales se corrigió: con `indice` ya se usa solo esa banda (antes las estadísticas traían las 26 bandas), columnas ordenadas y decimales recortados, logs de las librerías de Google silenciados.
- La sesión de Earth Engine guardada en 2025 estaba caducada: se reconectó con `autenticar` (el usuario inició sesión en el navegador).
- El GeoTIFF descargado se abre con estilo gris por defecto; aplicar una rampa de color queda pendiente.
