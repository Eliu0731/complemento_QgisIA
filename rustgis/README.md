# RD Datos para RustGIS

Complemento de proceso (Python) con las fuentes de datos de República Dominicana y las globales del
complemento de QGIS, más una habilidad para que el asistente de RustGIS sepa cuándo usar cada una.
Requiere RustGIS 0.12.0 o posterior, de escritorio (no funciona en la versión web).

## Instalar

1. Descarga [`paquetes/rd-datos-0.2.0.rgplugin`](paquetes/rd-datos-0.2.0.rgplugin) (botón **Download raw file** en GitHub), o constrúyelo:

       python rustgis/empaquetar.py

2. En RustGIS abre **Plugins › Plugin Manager › Settings › Install From File…** y elige
   `rd-datos-0.2.0.rgplugin`.
3. Revisa los permisos (editar el proyecto, archivos y red) y acepta.
4. La primera vez RustGIS prepara un Python 3.12 propio con numpy y rasterio. Hace falta internet y tarda
   un poco; el Plugin Manager muestra el avance (botón **Prepare** si no quedó listo).

Desde la terminal: `rustgis-cli plugins install rd-datos-0.2.0.rgplugin`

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

Dos botones (comandos):

- **Añadir última descarga**: añade al mapa los GeoTIFF y PDF que dejaron GEM-15, SoilGrids y las hojas
  (las herramientas de RustGIS no pueden añadir rásteres por sí solas).
- **Parcelario RI (WMS)**: el WMS público del Registro Inmobiliario, solo imagen.

Los archivos descargados quedan en `~/RD_Datos` (se cambia con la variable de entorno `RD_DATOS_DIR`).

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

## Pruebas

    python rustgis/tests/test_rd_datos.py       # sin RustGIS (SoilGrids y GEM-15 necesitan numpy y rasterio)
    pip install rustgis
    python rustgis/tests/test_en_rustgis.py     # instala el paquete en una sesión de RustGIS

Ambas usan servidores y celdas GEM-15 **simulados** (`tests/red_falsa/`). No comprueban que los servidores reales
respondan igual ni la interfaz de la aplicación de escritorio.

`rd-datos/rustgis_plugin.py` viene de la plantilla oficial de complementos Python de RustGIS
(licencia MIT, ver `LICENSE.rustgis_plugin.txt`).
