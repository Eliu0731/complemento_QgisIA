# v0.7.12 (RustGIS RD Datos 0.3.1): pedir una escena NISAR por su nombre

## Arreglo
- `humedad`, `retrodispersion` y `buscar` con `escena=` fallaban con `HTTP 400`: ASF no admite `maxResults` junto con el nombre de una escena. Afectaba a QGIS y a RustGIS.

## Qué se probó
- Con ASF real: búsqueda por escena, por día, por periodo y por madurez.
- En QGIS 3.44.9 (Windows, GDAL 3.12.3): `buscar`, `ver`, la fuente `nisar_humedad` de Earth Engine y un recorte real de humedad del suelo con una sesión de Earthdata (escena SME2 del 2026-12-28, 8 s).
- En esa zona y fecha solo el 8 % de las celdas salieron con valor: la marca de calidad del producto descartó el 92 % de las que tenían dato.
- **Sin probar:** recorte real de retrodispersión (GCOV) y descarga real desde RustGIS.
