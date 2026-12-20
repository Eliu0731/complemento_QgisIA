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
- Comprobado en la web: los dos KML responden en público con la estructura descrita (raíz `kml` 2.2, carpetas, `ExtendedData`). **Sin probar dentro de un QGIS real.**
