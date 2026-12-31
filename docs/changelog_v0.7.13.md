# v0.7.13: tus capas desde una carpeta de Google Drive (solo QGIS)

## Qué hace
Herramienta nueva `drive`. El enlace de la carpeta se fija una vez (en Ajustes > Adjuntos y datos > **Carpeta de Google Drive**, o pidiéndolo en el chat) y se guarda en los ajustes de QGIS del equipo. **No va en el código ni en el repositorio.**

- `listar`: la carpeta y sus subcarpetas, agrupando los acompañantes de un shapefile o una imagen y las rejillas de Esri.
- `cargar`: pide confirmación con nombres y tamaños, descarga y abre las capas en el grupo «Claude». Si ya hay copia de la misma versión (tamaño y fecha) no vuelve a bajar.
- `fijar` y `estado`.

Formatos: GeoPackage, shapefile, GeoJSON, KML/KMZ, GML, FlatGeobuf, CSV, GeoTIFF, IMG, ASC, JP2, imágenes con fichero de coordenadas, rejilla de Esri y ZIP (solo se extraen datos GIS).

## Cómo se conecta y sus límites
- Sin cuenta ni claves: solo funciona con carpetas compartidas como «Cualquier persona con el enlace». Basta con permiso de **Lector**.
- Usa la vista incrustada de Drive y la descarga directa, que **no son una API oficial**: Google puede cambiarlas.
- Solo lee: no sube ni modifica nada.
- Nunca escribe encima de una copia ya descargada (puede estar editada o abierta).
- El estilo guardado dentro de un GeoPackage no se aplica salvo que se pida (`con_estilo`).
- Límite por descarga: el de Ajustes (300 MB por defecto). Google no analiza con antivirus los archivos de más de 100 MB.

## Qué se probó
- Pruebas con un Drive y un QGIS simulados (`tests/test_drive.py`) y el resto de la batería.
- En QGIS 3.44.9 (Windows) con una carpeta real: listado de la carpeta y sus dos subcarpetas, tamaños sin descargar, carga de un GeoPackage (1 polígono, EPSG:32619), segunda carga desde la copia local sin volver a bajar, y la ventana de Ajustes con el campo nuevo.
- **Sin probar en real:** carga de shapefile, rejilla de Esri, imagen y ZIP; aviso de archivos de más de 100 MB.
