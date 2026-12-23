# RD Datos: caja de herramientas de ArcGIS Pro

Caja de herramientas Python (`RD_Datos.pyt`) para **ArcGIS Pro 3.x** (pensada para 3.7) con las mismas fuentes de datos abiertos que el complemento de QGIS.
Usa el mismo núcleo (`sigeo_core`, `datagua_core`, `iearth_core`, `soilgrids_core`, `geodata`), copiado a `vendor/`; no necesita instalar nada más (ArcPy y NumPy ya vienen con Pro).

| Herramienta | Qué hace |
|---|---|
| Asistente IA | Pides en lenguaje normal; el modelo que elijas consulta el mapa y usa las demás herramientas (y ArcPy, si lo permites). |
| SIGEO RD: listar capas | Lista las capas del servicio ArcGIS público del SIGEO RD (Ministerio de Medio Ambiente). |
| SIGEO RD: descargar capas | Marca una o varias capas → una clase de entidades por capa en la geodatabase, añadidas al mapa; filtro por región y, con una sola capa, por atributos. |
| DATAGUA: estaciones y curvas IDF | KML público de DATAGUA → una clase de entidades por carpeta y tipo de geometría, en una geodatabase. |
| GeoNames: buscar nombres | Pueblos, montañas, ríos… de un país → clase de puntos. La altura de GeoNames no se incluye: léela de un DEM. |
| SoilGrids: textura del suelo | Arena, limo y arcilla (%) o clases de textura USDA (12) por profundidad; con una tabla de K que **tú** pongas, también K y su reclasificación. |
| iEarth GAIA: buscar mosaicos | Índice público: qué mosaicos cubren tu región y años, y la lista de los que faltan. No descarga ni usa tu sesión. |
| ONE: buscar / descargar | Indicadores del Portal Geoestadístico unidos a sus límites, y capas geográficas de la ONE. |
| Catastro minero: descargar | Concesiones, solicitudes y reservas de la DGM, por región, titular o mineral. |
| Registro Inmobiliario: parcelario (WMS) | Añade el WMS público de parcelas (solo imagen). No evita la verificación del visor. |
| SIUBEN: buscar y descargar | Datos abiertos de ArcGIS Hub. |
| IDERD / SINI: capas oficiales (WFS) | Lista y descarga capas vectoriales oficiales. |
| SGN: geología 1:50.000 | Lista las hojas y baja el PDF; lo convierte a GeoTIFF con *PDF To TIFF*. |
| Hojas topográficas 1:50.000 | Igual, con la serie E733 (copia de la tienda del USGS). |
| Componer mapa | Diseño del mapa activo con cuadrícula, título, escala, norte, ubicación, créditos, logos, leyenda y tabla; exporta a PDF o PNG. |

En el Asistente IA, con la clave ya escrita o guardada, la lista **Modelo** se carga desde tu cuenta del proveedor; sin clave o sin red muestra una lista fija.

## Instalar
1. Copia la carpeta `arcgis_pro/` completa (con `vendor/`) a una ruta local, p. ej. `C:\Herramientas\arcgis_pro`.
2. En Pro: **Catálogo → Cajas de herramientas → clic derecho → Agregar caja de herramientas** → elige `RD_Datos.pyt`.
3. Abre las herramientas desde la caja. Los datos crudos descargados quedan en `~\rd_datos_arcgis\` (variable `RD_DATOS_DIR` para cambiarlo).

La red debe poder llegar a: `arcgis.ambiente.gob.do`, `www.google.com` / `mymaps.googleusercontent.com` (DATAGUA), `download.geonames.org`, `maps.isric.org` y `data-starcloud.pcl.ac.cn` (iEarth). Cada herramienta solo habla con el servidor de su fuente.

## Cómo se usa cada una
- **Región**: parámetro *Extensión*; si está en otro sistema de coordenadas se pasa a WGS 84 (hay que tener definida la transformación de datum si hace falta). SoilGrids: máximo 6 × 6 grados.
- **SoilGrids**: salida en una geodatabase o carpeta. «Arena, limo y arcilla (%)» → un ráster Float32 por variable y profundidad, con NoData donde SoilGrids no tiene dato (el 0 original es «sin dato»: mar, agua, urbano). «Clases de textura USDA» → ráster de clases 1-12 con campo `Clase` en su tabla de atributos.
  - K: la caja **no trae tabla de K**. Si pones `clay=0.06; sand=21` (cm/h por clase, con tu fuente) crea el ráster de K; con rangos (`2:Baja; 5:Media; :Alta`) también su reclasificación.
  - Son valores **modelados** a 250 m (CC BY 4.0, Poggio et al. 2021, SOIL 7, 217-240), no mediciones.
- **SIGEO RD**: solo las capas del servicio público. Las demás del visor (cuencas, aves, regiones…) exigen sesión en la web; la caja **no usa** ese inicio de sesión: pídelas al Ministerio.
- **DATAGUA**: Caudagua y Máximas Diarias no tienen API y no se incluyen. Elige una geodatabase (los nombres de campo no caben en shapefile).
- **iEarth**: bájalos tú con tu cuenta; luego usa *Mosaic To New Raster* y *Clip Raster* de Pro.

## Asistente IA
- Proveedores: Claude, DeepSeek, OpenAI, Gemini, Qwen, Meta, Groq, OpenRouter, Ollama (local) o una URL compatible con OpenAI. Cada uno (menos Ollama) necesita su API key y cobra su uso.
- **Clave:** escríbela una vez con *Recordar* marcado (se guarda cifrada con Windows en `~\rd_datos_arcgis\claves.json`) o define la variable de entorno (`ANTHROPIC_API_KEY`, `DEEPSEEK_API_KEY`, `GEMINI_API_KEY`…). El historial de geoprocesamiento de Pro puede conservar lo escrito en el campo; la variable de entorno evita eso.
- **Qué se envía al proveedor:** tu pedido, nombres de capas y campos, las filas que el modelo consulte y los resultados de las herramientas. La conversación queda en `conversacion.json` para *Continuar la conversación anterior*.
- **Código ArcPy:** desactivado por defecto. Si lo permites, se ejecuta sin pedir confirmación y puede cambiar o borrar datos: trabaja sobre copias.
- No es un chat: un pedido por ejecución; la respuesta sale en *View Details → Messages*.
- Red: además de las fuentes de datos, la API del proveedor elegido.

## Qué está verificado y qué no
- **Lógica pura** (nombres de campo, tipos, GeoJSON normalizado, tablas de K, USDA 12 clases, URLs, lectura de KML y de las respuestas de cada servidor): probada con las suites del complemento, que ya se verificaron con datos reales desde QGIS (SIGEO RD, SoilGrids Barahona, DATAGUA, GeoNames, iEarth).
- **La caja con un ArcPy simulado** (`tests/test_pyt.py`): parámetros, validaciones y flujo de cada `execute`.
- **NO verificado en un ArcGIS Pro real**: el Asistente IA (solo probado con proveedores y ArcPy simulados), `JSON To Features`, `RasterToNumPyArray`/`NumPyArrayToRaster`, la tabla de atributos de los ráster de clases, la simbología por valores únicos y añadir al mapa. Las dos últimas son «mejor esfuerzo» (si fallan, la herramienta sigue y deja los datos en disco). Si algo falla en Pro, copia el mensaje del panel de geoprocesamiento.

## Desarrollo
```bash
python3 arcgis_pro/herramientas/empaquetar.py    # refresca vendor/ desde plugin/ y servidor_mcp/ (obligatorio tras cambiar esos fuentes)
python3 -I arcgis_pro/tests/test_comun.py
python3 -I arcgis_pro/tests/test_pyt.py          # necesita numpy
```

## Servidores MCP para diseñar desde Claude
`mcp_disenar.py` crea diseños en una copia de un proyecto de `RD_CARPETA_PROYECTOS`. Configuración: `mcp_claude_desktop.json`.
