# qgis_claude_agent v0.7.2 — DATAGUA

Fecha: 2026-12-20.

Petición: que el complemento se conecte a https://www.datagua.com/plataformas para descargar datos.

## Qué ofrece DATAGUA (revisado en la web el 20-dic-2026)
DATAGUA es el proyecto de investigación, consultoría y capacitación en hidrología de Gabriel Barinas. Su página de plataformas tiene cuatro piezas:

| Plataforma | Qué es | ¿Se puede automatizar? |
|---|---|---|
| Estaciones de Medición | Mapa de Google My Maps («Estaciones de Medición v0.1») con estaciones históricas de lluvia, caudal, temperatura, evaporación y otros parámetros del INDRHI y la ONAMET, y las regiones hidrográficas (área en km² y %). La página avisa de que son ubicaciones de registros históricos y que probablemente solo una minoría sigue operando. | **Sí**: el mapa exporta un KML público, sin cuenta. |
| Curvas IDF | Mapa de Google My Maps («Curvas IDF v2») con las estaciones pluviométricas que tienen curvas intensidad-duración-frecuencia, según un estudio del IICA (1982) incluido en el Reglamento Técnico del INAPA (2018). Carpetas `pluviometricas_idf` (61 entidades) y `Curvas_IDF` (32 puntos); cada estación enlaza su archivo de curvas en mega.nz. | **Sí** para las estaciones (KML público). Los archivos de curvas están en Mega y no se descargan. |
| Caudagua | Tablero de Looker Studio con caudales mensuales históricos (estadística mensual, histórico de caudales medios anuales y curva de duración) con datos del INDRHI en el Hydroserver de la Universidad Brigham Young (BYU). | **No**: no tiene API ni descarga pública; exportar sus tablas, si el autor lo permite, exige sesión de Google. El servidor de BYU no respondió (403) al comprobarlo. |
| Análisis de Máximas Diarias | Aplicación Streamlit que ajusta distribuciones a la precipitación máxima diaria por estación. | **No**: es interactiva y no tiene API. |

Ninguna pieza pide clave para verla. No hay WMS, WFS ni ArcGIS REST.

## Herramienta nueva: `datagua`
| Acción | Qué hace |
|---|---|
| `plataformas` | Lista las cuatro plataformas, cuáles se pueden descargar y cómo abrir las demás (sin red) |
| `descargar` | `capa='estaciones'` o `capa='curvas_idf'`: baja el KML público del mapa (con confirmación, límite `min(max_download_mb, 50)` MB y copia local de 7 días), lo convierte a GeoJSON y carga una capa por carpeta del mapa y tipo de geometría en el grupo «Claude», con los campos de la ficha de cada punto |

Filtros: `bbox` o `capa_region` (solo lo que cae dentro; líneas y polígonos por su rectángulo envolvente), `carpetas` (texto del nombre de la carpeta, sin tildes) y `actualizar` para forzar una descarga nueva.

## Decisiones y límites
- La conversión KML → GeoJSON se hace en Python puro (`datagua.py`), no con el driver KML de GDAL, para controlar las carpetas, las multigeometrías mixtas y los campos (`ExtendedData`/`SchemaData`). Las columnas vacías en toda la capa se quitan y las que son numéricas pasan a número (acepta coma decimal). Una descripción que es solo un enlace se guarda en el campo `enlace`.
- Se rechazan respuestas que no son KML (HTML de inicio de sesión, KMZ, declaraciones `DOCTYPE`/`ENTITY`) y mapas de más de 20 000 entidades. Si la respuesta es mala, la copia buena anterior no se pisa.
- Entrada nueva en el catálogo (`datagua_rd`, 59 fuentes) con `www.datagua.com` y `maximasdiarias.streamlit.app`. La URL del KML (`www.google.com/maps/d/kml?mid=…&forcekml=1`) no se añade al catálogo a propósito, para no dejar todo `www.google.com` permitido a las demás herramientas: la herramienta construye solo esas dos URL fijas y pide confirmación antes de descargar.
- Caudagua y Máximas Diarias se abren con `open_in_browser`. El agente tiene prohibido inventar valores de caudal.
- No hay licencia publicada en la página: se cita a DATAGUA y a la fuente original (INDRHI, ONAMET, IICA/INAPA).
- Pruebas automáticas: `tests/test_datagua.py` (KML con la estructura de los mapas reales, red y capas simuladas).
- Comprobado en la web: los dos KML responden en público con la estructura descrita (raíz `kml` 2.2, carpetas, `ExtendedData`).

## Verificación real en QGIS 3.44.9 (20-dic-2026)
Instalada la 0.7.2 en el QGIS del usuario (commit `34a042c`, md5 de los 6 archivos cambiados comprobado, copia de seguridad previa) y llamada la herramienta como la usa el agente:
- `plataformas`: devuelve las 4 plataformas (2 descargables, 2 no).
- `descargar capa='estaciones'` con `bbox` de Barahona `[-71.7, 17.7, -70.9, 18.4]`: 586 entidades en el mapa, 29 cargadas en 4 capas (Regiones 1, Cuencas 10, Registros de Lluvia 12, Registros de Caudal 6). Los conteos coinciden con un recuento aparte hecho con `ElementTree` sobre el mismo KML (puntos dentro del bbox; polígonos que intersectan el bbox). Las coordenadas de cada punto coinciden con el campo `COORDENADAS DECIMALES` de su ficha (por ejemplo, la estación pluviométrica 4986 «Barahona» en 18.21389, -71.10278).
- `descargar capa='curvas_idf'` sin filtro: 93 de 93 entidades en 3 capas (`pluviometricas_idf` 60 puntos y 1 polígono; `Curvas_IDF` 32 puntos con el campo `enlace`). El enlace a mega.nz queda como atributo y no se descarga nada de Mega: en la carpeta solo hay `.kml` y `.geojson`.
- Todas las capas válidas, en EPSG:4326. La confirmación recibió la URL exacta del KML. Dibujado sobre el mapa base MapTiler Streets v2: las estaciones caen sobre sus poblaciones y no hay marca de agua.
- Limpieza posterior: capas de prueba y carpeta `data/datagua` quitadas.

## Caudales: lo que se comprobó y no se pudo
La fuente de Caudagua (Hydroserver de BYU) no es accesible: `byuhydro.byu.edu` no respondió (tiempo agotado) y `worldwater.byu.edu` devolvió 403 a las consultas automáticas desde el QGIS del usuario. No se intentó saltar ese bloqueo. Por eso no hay acción `caudales`; para series de caudal hace falta que DATAGUA o el INDRHI indiquen una dirección de servicio abierta (WaterOneFlow/WaterML) o que compartan los datos.

