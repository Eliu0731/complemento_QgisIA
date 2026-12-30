# v0.7.11: NISAR (radar de banda L)

## Nuevo
- Herramienta `nisar` en QGIS:
  - `buscar`: escenas de ASF sobre tu zona (fecha, % de cobertura, madurez, tamaño) y sus huellas en el mapa. No pide cuenta.
  - `humedad`: recorta la humedad del suelo (SME2, 200 m) a GeoTIFF, con incertidumbre y el filtro de calidad del producto.
  - `retrodispersion`: recorta GCOV (HH, HV y HH−HV en dB, o potencia lineal), con promediado opcional.
  - `ver`: imagen de color falso de NASA GIBS en el mapa, sin cuenta.
- `earth_engine`: fuente `nisar_humedad` (colección `NASA/NISAR/L3_SME2`), para promedios y series sin descargar.
- Solo se lee la parte del archivo HDF5 que cubre tu zona (no hace falta bajar los 25 MB a 6 GB de cada escena).

## RustGIS: RD Datos 0.3.0
- Herramientas `nisar-buscar`, `nisar-humedad`, `nisar-radar` y `nisar-humedad-gee`.
- Comandos `nisar-ver` (vista de NASA GIBS como capa) y `cuenta-earthdata` (abre en tu equipo el archivo donde pegas el token).
- `anadir-descarga` añade los GeoTIFF y les pone color (humedad: café a verde azulado; radar en dB: composición HH, HV, HH−HV).
- El token se guarda sin cifrar en `~/RD_Datos/earthdata_token.txt` (o variable `EARTHDATA_TOKEN`): RustGIS no tiene almacén de secretos para complementos.
- La habilidad `fuentes-rd` indica cuándo usar cada una. Paquete con dos dependencias nuevas: h5py y earthengine-api.

## Arreglos
- `asf_download` rechazaba las escenas NISAR (otro servidor de datos).
- `asf_search` devolvía el tamaño de las escenas NISAR como un diccionario.

## Límites
- La humedad del suelo es **provisional**: NASA aún no la ha validado. No es una medida de campo.
- Para descargar hace falta una cuenta gratuita de NASA Earthdata. El plugin pide el usuario y la contraseña en su propio cuadro; el modelo no los ve.
- QGIS: necesita un GDAL con el controlador HDF5.

## Qué se probó
- Búsqueda contra ASF real y lectura con GDAL de HDF5 sintéticos servidos por HTTP, con QGIS simulado (`tests/test_nisar.py`).
- RustGIS: el paquete 0.3.0 instalado en una sesión de `rustgis` 0.12.0, con servidores, archivos NISAR y Earth Engine simulados (`rustgis/tests/`).
- **Sin probar:** la descarga de una escena real con cuenta Earthdata, la humedad por Earth Engine desde RustGIS con una cuenta real, el uso dentro de un QGIS real y la aplicación de escritorio de RustGIS.

## Fuentes
- ASF, documentación de NISAR: https://nisar-docs.asf.alaska.edu/
- Earth Engine: https://developers.google.com/earth-engine/datasets/catalog/NASA_NISAR_L3_SME2
