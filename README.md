# Claude Agent para QGIS (`qgis_claude_agent`)

Complemento (plugin) de QGIS que añade un **panel de chat con un agente de IA** que trabaja sobre tu proyecto: inspecciona capas, consulta atributos, calcula estadísticas, ejecuta algoritmos de Processing y código PyQGIS (con confirmación), adjunta imágenes y documentos, y descarga datos de plataformas geográficas abiertas. No usa MCP, ni servidores propios, ni librerías externas: solo la API del proveedor que elijas con tu propia clave.

- **Versión actual:** 0.7.7 (experimental). QGIS ≥ 3.28, compatible con Qt6.
- **Proveedores:** Anthropic (Claude), Google Gemini, Alibaba Qwen, DeepSeek, OpenAI, Meta (Muse Ember), Groq, OpenRouter, Ollama (local) y cualquier servidor compatible con OpenAI.
- **Idioma de trabajo:** español (mensajes del agente, documentación y changelogs).

> Estado honesto: la lógica se prueba con una suite sintética (sin red ni QGIS reales) y además se ha validado a mano, con datos reales, dentro de un QGIS 3.44 para la mayoría de las herramientas dominicanas, GEM-15, animaciones, `weather_models` y `portal_geoestadistico`. Hay herramientas **sin probar con cuenta o clave real** (ver [Limitaciones](#limitaciones-y-pendientes)).

## Qué puede hacer

### Agente y proyecto
- Chat con streaming, historial compactable, presupuesto por conversación (tokens/USD) y **modo solo lectura**.
- 11 herramientas base: información del proyecto, detalle de capas, estadísticas de campos, consulta/selección de entidades, control del mapa, `add_layer`, catálogo y ayuda de Processing, `run_processing_algorithm` (en segundo plano, con progreso y cancelación) y `run_pyqgis` (siempre con confirmación).
- Los resultados se cargan en el grupo **«Claude»** y cada acción se registra en `actions.jsonl` con la llamada `processing.run(...)` reproducible.
- Adjuntos: imágenes, PDF, Word/Excel/PowerPoint/ODF, texto y CSV (arrastrar, pegar o botón). Captura del mapa que vuelve al modelo (`capture_map`).
- Claves cifradas con el gestor de autenticación de QGIS.

### Plataformas de datos (catálogo de 59 fuentes, ver `plugin/qgis_claude_agent/catalog.json`)
| Herramienta | Qué hace | Clave/cuenta |
|---|---|---|
| `list_data_sources`, `fetch_url`, `inspect_service` | Catálogo, lectura de URL y diagnóstico de WMS/WMTS/WFS/STAC/ArcGIS/OGC API | no |
| `search_stac` | Búsqueda STAC (firma automática en Planetary Computer) | no |
| `add_remote_layer` | XYZ, WMS, WMTS, WFS, ArcGIS, COG, vector tiles | no |
| `download_file`, `open_in_browser` | Descarga con confirmación y límite de tamaño; abrir un visor en el navegador | no |
| `gbif_occurrences`, `overpass_query` | Biodiversidad (GBIF) y OSM (Overpass) | no |
| `earth_engine` | Google Earth Engine: capas de teselas (imágenes, NDVI…), estadísticas y series temporales por polígono, áreas por clase, descarga de GeoTIFF, código `ee` y exportación a Drive/Assets (pide permiso; usa tu cuenta y tu cuota) | no |
| `iearth` | iEarth DataHub (Peng Cheng): GAIA 1985-2025 (superficie construida). Busca mosaicos de tu zona/años, lista para descargar con tu cuenta y carga/mosaica/recorta los .tif en QGIS (la descarga exige tu sesión; no se automatiza) | no |
| `geonames` | Topónimos de GeoNames por país (volcado gratuito): poblados, relieve, hidrografía, sitios y divisiones; capa de puntos aproximados | no |
| `maplark_query` | OSM como API | clave MapLark |
| `opentopography_dem` | MDE (COP30, NASADEM, SRTM…) por bbox | clave OpenTopography |
| `gem15` | Elevación **GEM-15** de Google (15 m, DTM/DSM) recortada por bbox desde COG públicos | no |
| `weather_data` | Previsión e histórico (Open-Meteo, desde 1940) en puntos o malla | no |
| `weather_models` | Compara ECMWF, GFS, ICON, GEM, Météo-France… sobre un área; verificación contra ERA5 | no |
| `asf_search`, `asf_download` | Radar SAR (Sentinel-1, ALOS…) de ASF DAAC / NASA Earthdata | cuenta Earthdata (cuadro propio del plugin) |
| `nisar` | Radar NISAR de banda L: busca escenas, recorta humedad del suelo (SME2, 200 m, provisional) y retrodispersión (GCOV, HH/HV) leyendo solo tu zona, y vista rápida de NASA GIBS. La humedad también está en `earth_engine` (`nisar_humedad`) | buscar y ver: no; descargar: cuenta Earthdata |
| `ewds_download` | GloFAS (Copernicus EWDS): caudal histórico por bbox | token EWDS |
| `animate_layers` | GIF/MP4 de datos con fecha/año o de capas por época, con panel y gráfica de tendencia | no |

### República Dominicana (sin claves)
| Herramienta | Fuente | Notas |
|---|---|---|
| `portal_geoestadistico` | Portal Geoestadístico de la ONE | ~339 indicadores (Censo 2022…) unidos a límites provincia/municipio/distrito + capas del GeoNode |
| `mineria_catastro` | Catastro Minero (Dirección General de Minería) | 21 capas con filtros por titular, mineral, estado, lugar |
| `ri_parcelario` | Registro Inmobiliario | Solo capas WMS como mapa. La consulta de parcelas exige reCAPTCHA: el plugin **no lo resuelve ni lo evita** |
| `topo_rd` | Hojas topográficas 1:50.000 NGA (serie E733, 121 hojas) | GeoPDF → GeoTIFF; se bajan de la tienda del USGS porque la página de la Univ. de Texas está tras un control anti-bots que no se sortea |
| `sgn_geologia` | Mapas geológicos 1:50.000 del Servicio Geológico Nacional | Índice leído en vivo (119 hojas); raster escaneado, no vectores |
| `arcgis_hub` | SIUBEN (o cualquier `*.hub.arcgis.com`) | search → info → load, con `where`/`bbox` y paginación |
| `iderd_geoservicios` | WFS de la IDERD y del SINI | `services` → `layers` → `load` (GeoJSON EPSG:4326) |
| `datagua` | Plataformas de DATAGUA (datagua.com/plataformas) | `descargar` carga los mapas de estaciones de medición históricas (INDRHI/ONAMET, con regiones hidrográficas) y de estaciones con curvas IDF desde su KML público de Google My Maps. Caudagua (caudales mensuales) y Máximas Diarias son aplicaciones web **sin API**: solo se abren en el navegador |

### Georreferenciación (local, sin red)
| Herramienta | Qué hace | Notas |
|---|---|---|
| `georreferenciar` | Mapas escaneados y fotos aéreas **sin coordenadas** → GeoTIFF georreferenciado a partir de puntos de control que da el usuario (`px, py` → `x, y` o `lon, lat`) | Similitud, afín, polinomial 2.º/3.er orden, spline (TPS) o `auto`. `check` calcula error por punto, RMSE (m y píxeles), validación cruzada y avisos sin escribir nada; `apply` escribe un GeoTIFF **nuevo** (el original no se toca). Acepta decimales y grados-minutos-segundos |

## Seguridad (modelo de confianza)
- Todo lo que devuelven las herramientas de red es **dato externo no confiable**: el agente tiene prohibido obedecer instrucciones que aparezcan dentro.
- Solo https a sitios públicos; se bloquean redes privadas/loopback y credenciales en URL, también en redirecciones. Los sitios fuera del catálogo piden permiso.
- Descargas con **confirmación** y límite (`max_download_mb`); ZIP sin zip-slip; interruptor global de red y modo solo lectura.
- Tokens por fuente: se envían solo a los hosts de esa fuente y se retiran en redirecciones a otro host; se ocultan en los mensajes de error.
- **Nunca** se piden ni se aceptan contraseñas o tokens en el chat: se introducen en los cuadros del propio plugin. La contraseña de Earthdata solo sirve para obtener un token y no se guarda.
- Los CAPTCHA y controles anti-bots **no se resuelven ni se evitan**.
- Cada herramienta de datos devuelve la cita de su fuente; los datos de SIUBEN/DGM/RI son informativos y no sustituyen certificaciones oficiales.

## Instalación
1. Copia la carpeta `plugin/qgis_claude_agent/` en el directorio de plugins de tu perfil de QGIS:
   - Windows: `%APPDATA%\QGIS\QGIS3\profiles\default\python\plugins\`
   - Linux: `~/.local/share/QGIS/QGIS3/profiles/default/python/plugins/`
   - macOS: `~/Library/Application Support/QGIS/QGIS3/profiles/default/python/plugins/`
2. En QGIS: *Complementos → Administrar e instalar → Instalados* y activa **Claude Agent**. Como es experimental, activa *Mostrar complementos experimentales* si no aparece.
3. Abre el panel, entra en **Ajustes**, elige proveedor/modelo y guarda tu API key (se almacena cifrada en el gestor de autenticación de QGIS).
4. Claves de fuentes de datos (MapLark, OpenTopography, EWDS…) en *Ajustes → Adjuntos y datos → Claves de fuentes de datos*.

Dependencias opcionales: Pillow (animaciones; viene con QGIS en la mayoría de instalaciones), ffmpeg (MP4), `pypdf`/`fitz` (texto de PDF en proveedores sin lectura nativa). GDAL con soporte PDF es necesario para convertir las hojas de `topo_rd`/`sgn_geologia`.

## Estructura del repositorio
```
plugin/qgis_claude_agent/   Código del complemento (v0.7.12)
  tests/test_animation.py   42 pruebas del módulo de animación (corren fuera de QGIS)
servidor_mcp/               Servidor MCP independiente con las herramientas de datos (sin QGIS)
arcgis_pro/                 Caja de herramientas de ArcGIS Pro (RD_Datos.pyt) con las mismas fuentes de datos
rustgis/                    Complemento RD Datos para RustGIS (mismas fuentes de datos); ver rustgis/README.md
tests/                      Suite sintética (stubs de QGIS en tests/qgis, PyQt5 requerido)
  bloques/                  Bloques de pruebas que cada parche añadió a test_v04.py
patches/                    Maquinaria de parches usada para actualizar instalaciones en caliente
  aplicables/               aplicar_parche_*.py (autocontenidos, idempotentes)
  generadores/              make_patch_*.py (regeneran los parches desde plugin/)
  plantillas/ fragmentos/   Plantillas y fragmentos de manejadores/esquemas
docs/                       Historial por versión, decisiones y pendientes
```

## Pruebas
```bash
pip install PyQt5               # solo para la suite fuera de QGIS
python tests/test_v04.py        # catálogo, geodata, red simulada y todas las herramientas (~45 s)
python tests/test_v04b.py       # adjuntos, adaptador, compactación, e2e, GUI offscreen
python tests/test_agent.py; python tests/test_v03.py; python tests/test_providers.py
python tests/test_georef.py    # georreferenciación: ajuste, plan, GDAL simulado y herramienta completa
python tests/test_iearth.py    # iEarth (GAIA): catálogo, búsqueda de mosaicos y carga con GDAL simulado
python tests/test_ee.py        # Google Earth Engine con un `ee` simulado: lógica, permisos y herramienta completa
python tests/test_sigeo.py; python tests/test_soilgrids.py; python tests/test_soilgrids_core.py   # SIGEO RD y SoilGrids
python tests/test_nisar.py     # NISAR: lectura real de HDF5 sintéticos por HTTP (necesita h5py y osgeo)
python tests/test_datagua.py   # DATAGUA: lectura de KML, filtros, copia local y herramienta completa con red simulada
python plugin/qgis_claude_agent/tests/test_animation.py
```
`test_v04.py` termina con `ALL PASSED (parte 1 …)` y `test_v04b.py` con `ALL PASSED (parte 2 …)`. Las pruebas usan respuestas simuladas; no tocan la red.

## Parches
Mientras el desarrollo y la instalación del usuario iban por separado, las novedades se entregaron como parches autoverificables (`patches/aplicables/`): comprueban todos los anclajes antes de escribir, hacen copia en `_backup_v<versión>_pre_<nombre>/`, respetan CRLF, son idempotentes y suben la versión. **Ya no son necesarios** si instalas `plugin/` completo; se conservan como documentación y para reproducir el proceso (ver [docs/DESARROLLO.md](docs/DESARROLLO.md)).

## Limitaciones y pendientes
Sin probar con cuenta, clave o datos reales: `georreferenciar` a través del chat con un modelo real (el ajuste y la escritura con GDAL sí se validaron con una imagen sintética de georreferencia conocida), `ewds_download` (GloFAS), `asf_search`/`asf_download`, la descarga de `nisar` con una cuenta Earthdata real y dentro de un QGIS real, `maplark_query`, `opentopography_dem`, `animate_layers` con GHSL real y MP4 con ffmpeg, `datagua` dentro de un QGIS real (los KML públicos se comprobaron en la web, pero la conversión se probó con copias sintéticas de su misma estructura); Qt6 no se ha ejercitado en un QGIS 4. Varias URL del catálogo están marcadas `verified: false`. El aviso de CRS de las hojas dominicanas dice «normalmente EPSG:32619», pero los CRS reales observados fueron 26919 (topo) y 26719 (geología). El GeoJSON de SIUBEN por provincia es pesado: usa `bbox`/`where`/`max_features`. Lista completa en [docs/changelog_historial.md](docs/changelog_historial.md#pendiente).

## Documentación
- [Historial v0.1 – v0.6.0 y decisiones](docs/changelog_historial.md)
- [v0.6.1 – v0.6.3](docs/changelog_v0.6.1-0.6.3.md) · [GloFAS/EWDS](docs/ewds_v0.6.1.md)
- [v0.6.4 Catastros](docs/changelog_v0.6.4.md) · [v0.6.5 GEM-15](docs/changelog_v0.6.5.md) · [v0.6.6 Datos dominicanos](docs/changelog_v0.6.6.md) · [v0.6.7 Meta Muse Ember](docs/changelog_v0.6.7.md) · [v0.6.8 Georreferenciar](docs/changelog_v0.6.8.md) · [v0.6.9 GeoNames](docs/changelog_v0.6.9.md) · [v0.6.10 DeepSeek 1214](docs/changelog_v0.6.10.md) · [v0.7.0 Google Earth Engine](docs/changelog_v0.7.0.md) · [v0.7.1 iEarth](docs/changelog_v0.7.1.md) · [v0.7.2 DATAGUA](docs/changelog_v0.7.2.md) · [v0.7.3 Servidor MCP](docs/changelog_v0.7.3.md) · [v0.7.4 SIGEO RD](docs/changelog_v0.7.4.md) · [v0.7.11 NISAR](docs/changelog_v0.7.11.md)
- [Guía de desarrollo y parches](docs/DESARROLLO.md)

## Créditos y citas de datos
Cita siempre a la fuente que devuelve cada herramienta: ONE (Portal Geoestadístico), Dirección General de Minería, Registro Inmobiliario, SGN, SIUBEN, IDERD/SINI, NGA/USGS (hojas E733), Google (GEM-15, CC-BY-4.0), GeoNames (CC BY 4.0), Google Earth Engine (cada dato con su licencia), iEarth DataHub / GAIA (Gong et al. 2020, Remote Sensing of Environment 236, 111510), DATAGUA (Gabriel Barinas; estaciones del INDRHI y la ONAMET, curvas IDF del IICA/INAPA), Open-Meteo (CC BY 4.0) y ERA5/Copernicus, ASF DAAC, OpenTopography, GBIF y OpenStreetMap contributors. Los nombres de marcas pertenecen a sus dueños; este proyecto no está afiliado a ellos.

Los campos `author`/`email` de `metadata.txt` son marcadores (`Tu nombre`, `tu@correo.com`): complétalos antes de publicar. El repositorio **no incluye licencia** todavía; elige una (p. ej. MIT o GPL-2.0+, esta última habitual en plugins de QGIS) y añade el archivo `LICENSE`.
