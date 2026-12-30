# RD Datos para RustGIS

Complemento de proceso (Python) con las fuentes de datos de República Dominicana y las globales del
complemento de QGIS, más una habilidad para que el asistente de RustGIS sepa cuándo usar cada una.
Requiere RustGIS 0.12.0 o posterior, de escritorio (no funciona en la versión web).

## Instalar

1. Descarga [`paquetes/rd-datos-0.3.1.rgplugin`](paquetes/rd-datos-0.3.1.rgplugin) (botón **Download raw file** en GitHub), o constrúyelo:

       python rustgis/empaquetar.py

2. En RustGIS abre **Plugins › Plugin Manager › Settings › Install From File…** y elige
   `rd-datos-0.3.1.rgplugin`.
3. Revisa los permisos (editar el proyecto, archivos y red) y acepta.
4. La primera vez RustGIS prepara un Python 3.12 propio con numpy, rasterio, h5py y earthengine-api.
   Hace falta internet y tarda un poco; el Plugin Manager muestra el avance (botón **Prepare** si no quedó listo).

Desde la terminal: `rustgis-cli plugins install rd-datos-0.3.1.rgplugin`

## Qué trae

Las herramientas están en la pestaña **Plugins** y en el panel **Tools › Plugins › RD Datos**.

| Herramienta | Fuente | Resultado |
|---|---|---|
| SIGEO RD: listar y descargar capas | Ministerio de Medio Ambiente (servicio público) | capas |
| ONE: buscar y descargar | Portal de la Oficina Nacional de Estadística | tablas y capas |
| Catastro minero | Dirección General de Minería | capas |
| SIUBEN | Portal de datos abiertos | tabla o capa |
| IDERD / SINI | Geoservicios oficiales | tabla o capa |
| Hojas 1:50.000 | Geología (SGN) y topografía (USGS) | PDF |
| DATAGUA | Estaciones y curvas IDF | capa |
| GeoNames | Pueblos, picos, montañas, ríos | capa |
| GEM-15: DEM de 15 m | Google (CC BY 4.0), terreno o superficie | GeoTIFF |
| SoilGrids | ISRIC, 250 m | GeoTIFF de % o textura USDA |
| iEarth (GAIA) | Catálogo de superficie construida | huellas de los mosaicos |
| NISAR: buscar escenas | Alaska Satellite Facility (sin cuenta) | tabla y huellas |
| NISAR: humedad del suelo | ASF, producto SME2 de 200 m (cuenta Earthdata) | GeoTIFF |
| NISAR: radar (retrodispersión) | ASF, producto GCOV, HH y HV (cuenta Earthdata) | GeoTIFF en dB |
| NISAR: humedad promedio | Google Earth Engine, `NASA/NISAR/L3_SME2` (tu sesión) | GeoTIFF |

Cuatro botones (comandos):

- **Añadir última descarga**: añade al mapa los GeoTIFF y PDF que dejaron GEM-15, NISAR, SoilGrids y las
  hojas (las herramientas de RustGIS no pueden añadir rásteres por sí solas).
- **NISAR vista rápida**: la imagen de color falso de un día, desde NASA GIBS (la misma de Worldview). Sin cuenta;
  es solo una imagen para mirar.
- **Cuenta Earthdata**: abre el archivo de tu equipo donde pegas el token para descargar NISAR.
- **Parcelario RI (WMS)**: el WMS público del Registro Inmobiliario, solo imagen.

Los archivos descargados quedan en `~/RD_Datos` (se cambia con la variable de entorno `RD_DATOS_DIR`).

## NISAR: cuenta y token

Buscar escenas y la vista rápida no necesitan nada. Para descargar humedad o radar:

1. Crea una cuenta gratuita en <https://urs.earthdata.nasa.gov> y genera un token (**Generate Token**).
2. En RustGIS pulsa **Cuenta Earthdata** y pega el token en el archivo que se abre (`~/RD_Datos/earthdata_token.txt`).
   También sirve la variable de entorno `EARTHDATA_TOKEN`.

El archivo guarda el token **sin cifrar** en tu equipo: no lo compartas. El token caduca (unos dos meses). No lo
escribas en el chat del asistente; las herramientas no lo aceptan como parámetro.

La humedad por Earth Engine usa tu sesión de Earth Engine (la de `earthengine authenticate` o la que ya tengas
en este equipo), no el token de Earthdata.

## Con el asistente

Pide, por ejemplo: «descarga las áreas protegidas de la zona de esta capa» o «añade la textura del
suelo de Monseñor Nouel». El asistente pide tu aprobación antes de ejecutar las herramientas del
complemento.

## Límites

- Las alturas de picos y nacientes se leen del DEM, no de GeoNames.
- DEM GEM-15: hasta unos 34 000 km² por descarga (600 MB sin comprimir). Puede traer huecos sin dato en cauces y agua.
- Las zonas filtran por el rectángulo que las envuelve; para el límite exacto, recorta después.
- SIGEO: solo capas públicas, sin usar el inicio de sesión del visor.
- Parcelario: la consulta de parcelas tiene una verificación que haces tú en el visor del RI.
- iEarth: los mosaicos los descargas tú con tu cuenta.
- NISAR: la humedad del suelo es **provisional** (sin validar) y no sustituye medidas de campo. Se lee solo la
  zona pedida del archivo remoto; aun así son decenas de MB (más en el radar).
- NISAR en RustGIS: la descarga con una cuenta real de Earthdata **no está probada** (en el complemento de QGIS sí, el 30-dic-2026); las pruebas usan respuestas simuladas.

## Pruebas

    python rustgis/tests/test_rd_datos.py       # sin RustGIS (SoilGrids y GEM-15 necesitan numpy y rasterio; NISAR, además h5py)
    pip install rustgis
    python rustgis/tests/test_en_rustgis.py     # instala el paquete en una sesión de RustGIS

Ambas usan servidores, celdas GEM-15, archivos NISAR y Earth Engine **simulados** (`tests/red_falsa/`). No comprueban que los servidores reales
respondan igual ni la interfaz de la aplicación de escritorio.

`rd-datos/rustgis_plugin.py` viene de la plantilla oficial de complementos Python de RustGIS
(licencia MIT, ver `LICENSE.rustgis_plugin.txt`).
