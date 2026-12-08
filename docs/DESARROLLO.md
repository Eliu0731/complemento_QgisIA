# Guía de desarrollo

## Arquitectura en una página
- `plugin.py` / `dock.py` / `dialogs.py`: interfaz (panel de chat, ajustes, cuadros de confirmación y de inicio de sesión).
- `agent.py`: bucle del agente y **prompt del sistema** (cada herramienta nueva añade una línea de guía).
- `providers.py`, `api.py`, `streaming.py`, `capabilities.py`, `usage.py`, `compact.py`: adaptadores de proveedores, streaming SSE, heurística de visión, presupuesto y compactación del historial.
- `tools.py`: `ToolBox.execute(name, args)` devuelve `(texto_o_PendingTool, es_error)`. `PendingTool` (con `complete`, `on_done`, señales `finished`/`progress`) representa trabajo en segundo plano. Al final de `tools.py` se instalan los módulos que registran herramientas (`webtools.install(ToolBox)` y `animation.install(ToolBox)`) para evitar importaciones circulares.
- `webtools.py`: mixin `NetTools` con `NET_TOOLS` (herramientas que usan red), `DATA_WRITE_TOOLS` (descargan/escriben datos), los esquemas `TOOL_SCHEMAS.extend(...)` y los manejadores. Ayudantes: `_gate` (permisos de red), `_request(..., to_file=)`, `self.confirm(titulo, resumen, detalle, allow_remember)`.
- Módulos de lógica **pura** (sin QGIS, fáciles de probar): `geodata.py` (catálogo, URI de capas, anfitriones permitidos), `catastros.py`, `portalone.py`, `meteomodels.py`, `gem15.py`, `dominicana.py`, `edl.py`, `animation_core.py`, `animation_layout.py`.
- `net.py`: `HttpJob` sobre `QgsNetworkAccessManager` (redirecciones manuales, retirada de cabeceras de autenticación al cambiar de host, límites de tamaño, cancelación).
- `catalog.json`: fuentes de datos; los anfitriones de sus URL se permiten automáticamente (`geodata.catalog_hosts`).

## Cómo añadir una herramienta de datos
1. Lógica pura en un módulo nuevo (sin importar `qgis`), con funciones de URL, parseo y validación.
2. Esquema JSON en `TOOL_SCHEMAS` y manejador `_tool_<nombre>` en `webtools.py`; añadir el nombre a `NET_TOOLS` y, si escribe datos, a `DATA_WRITE_TOOLS`.
3. Una línea de guía en `agent.py` (incluye las prohibiciones relevantes: nunca pedir tokens, no evitar captchas…).
4. Ficha en `catalog.json` (con `verified: true/false` honesto) para que sus anfitriones queden permitidos.
5. Un bloque de pruebas en `tests/test_v04.py` con respuestas simuladas (`FakeNAM`, `FakeLayer`, `call()`); ver los ejemplos en `tests/bloques/`.
6. Subir la versión en `plugin/qgis_claude_agent/metadata.txt` (y su `changelog=`), actualizar el README del plugin y escribir `docs/changelog_vX.Y.Z.md`.

## Pruebas
Las suites se ejecutan desde la raíz del repositorio con `python tests/<suite>.py`. Cada archivo añade a `sys.path` `tests/` (stubs de `qgis` y `PyQt` en `tests/qgis/`) y `plugin/` (el paquete `qgis_claude_agent`). Necesitan PyQt5. `test_gui.py` y `test_v04b.py` usan Qt sin pantalla (`QT_QPA_PLATFORM=offscreen`).

`tests/bloques/test_*_block.py` son los bloques que cada parche insertó en `test_v04.py` (ya integrados); se conservan como referencia de cómo se probó cada parche.

## Parches (histórico)
Las instalaciones del usuario y el entorno de desarrollo se desincronizaron varias veces, así que cada versión se entregó como un script `aplicar_parche_<nombre>.py`:
- Bloques de código incrustados (zlib + base64) generados por `make_patch_<nombre>.py` a partir de `plugin/`.
- Se comprueban **todos los anclajes** antes de escribir; si falta uno, no cambia nada.
- Respeta saltos de línea CRLF, es idempotente, hace copia en `_backup_v<versión>_pre_<nombre>/` y sube la versión.
- Para regenerar uno: `python patches/generadores/make_patch_dominicana.py` (reproduce byte a byte `patches/aplicables/aplicar_parche_dominicana.py`).

Los parches son de un solo uso: sobre una instalación ya actualizada no hacen nada. Para una instalación nueva copia `plugin/qgis_claude_agent/` completo.

## Probar en un QGIS real
Desde Python de QGIS (consola o un servidor de ejecución de código) recarga el plugin tras copiar los archivos (`qgis.utils.reloadPlugin("qgis_claude_agent")`). Pruebas manuales recomendadas para una herramienta de datos: `list/info` sin red, una descarga pequeña (bbox acotado), cancelación a mitad y comprobar que la capa cae en el grupo «Claude» con su cita. Mapas base: comprueba que no aparezca marca de agua.

## Convenciones
- Todo el texto de cara al usuario y al agente va en español (sin tildes en el prompt y los mensajes del código para evitar problemas de codificación en consolas antiguas).
- Nunca se commitean claves, tokens, `custom_sources.json`, `actions.jsonl` ni la carpeta `downloads/` de un perfil real.
- Una herramienta que descarga debe: pedir confirmación, respetar `max_download_mb`, el interruptor de red y el modo solo lectura, y citar la fuente.
