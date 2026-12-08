# qgis_claude_agent v0.6.6 — Datos abiertos de la República Dominicana (topo NGA, geología SGN, SIUBEN/ArcGIS Hub, IDERD/SINI)

Fecha: 2026-12-08. Parche: `aplicar_parche_dominicana.py` (0.6.5 -> 0.6.6). Copia de seguridad en `_backup_v0.6.5_pre_dominicana`.

Petición: que el complemento pueda entrar a (1) Univ. de Texas, mapas topográficos de RD; (2) SGN, cartografía geológica; (3) SIUBEN (ArcGIS Hub); (4) IDERD, directorio de geoservicios, y descargar datos.

## Nuevas herramientas (4, sin claves)
- `topo_rd`: hojas topográficas 1:50.000 de la NGA/NIMA (serie E733, 121 hojas GeoPDF, 5-11 MB). `list` (query/código/bbox, sin red) y `download` (máx. 6 por llamada): descarga los PDF, los convierte a GeoTIFF norte-arriba comprimido (RGBA, DEFLATE, en segundo plano con QgsTask) y los carga. Capa: "{Nombre} {hoja} - Topografico 1:50.000 (NGA E733)".
- `sgn_geologia`: mapas geológicos 1:50.000 del Servicio Geológico Nacional. Lee en vivo el índice de la página del SGN (119 hojas, con caché de 1 h) y baja/convierte igual que `topo_rd`. Capa: "... - Geologia 1:50.000 (SGN)".
- `arcgis_hub`: catálogo de ArcGIS Hub (por defecto SIUBEN; cualquier `*.hub.arcgis.com`). `search` (query, type, level provincia/municipio/barrio) -> `info` (campos, nº de entidades) -> `load` (pagina el FeatureServer, filtros `where` y `bbox`, `max_features` por defecto 20000, tope 100000; GeoJSON a `downloads/` y capa). Un Shapefile/Web Map se resuelve al Feature Service homónimo. `where` validado (sin `;`, `--`, `/*`, DDL/DML).
- `iderd_geoservicios`: WFS 2.0 de la IDERD (geoportal.iderd.gob.do) y del SINI (plataforma.sini.gob.do). `services` (sin red), `layers` (GetCapabilities, caché), `load` (GeoJSON en EPSG:4326, páginas de 5000, `bbox`, `cql`).

Todas piden confirmación antes de descargar, respetan `max_download_mb`, el interruptor de red y el modo solo lectura, y devuelven la cita de la fuente.

## Decisiones
- La página de la Univ. de Texas está tras un control anti-bots (Anubis) y NO se sortea. Los mismos GeoPDF E733 están en la tienda del USGS (`store.usgs.gov/assets/MOD/StoreFiles/NGA/E733X{SSSS}{Q}_geo.pdf`), que exige un User-Agent de navegador. Nombre de archivo = cuadrícula: código de hoja 4 dígitos + cuadrante (I=1..IV=4).
- Las hojas topográficas y geológicas son mapas escaneados (raster con collar y leyenda), no vectores: sirven para ver, digitalizar o georreferenciar.
- Los datos de SIUBEN son indicadores agregados por unidad territorial (no microdatos).
- CRS de las capas convertidas = el del propio PDF (observado EPSG:26919 topo / EPSG:26719 geología; no siempre 32619). Si el PDF no tiene proyección pero sí GCP se asume EPSG:32619.

## Cambios en el código
- `dominicana.py` nuevo (funciones puras: rejilla de hojas, índice SGN, URLs/parsers de Hub y WFS, `pdf_to_geotiff`).
- `webtools.py`: esquemas y manejadores de las 4 herramientas; nombres en `NET_TOOLS` y `DATA_WRITE_TOOLS`; import de `dominicana`.
- `agent.py`: línea de guía. `catalog.json`: `topo_rd_nima`, `sgn_geologia_rd`, `siuben_rd`, `iderd_sini_rd` (55 fuentes). README y metadata.

## Validación
- Pruebas sintéticas: suite completa en verde (bloque 9g9e); el parche aplicado sobre una copia deja archivos idénticos a los probados y es idempotente.
- Real (QGIS del usuario, plugin 0.6.6):
  - `topo_rd` Barahona 5970-I: PDF 5-11 MB -> GeoTIFF 2945x2300 px, 4 bandas, extensión (-71,30..-70,95; 18,08..18,35) coherente con la rejilla; superpuesta a MapTiler Streets v2 encaja con la ciudad y la costa y sin marca de agua.
  - `sgn_geologia`: índice en vivo = 119 hojas; Barahona 5970-I descargada y convertida (4037x3357 px).
  - `arcgis_hub` (SIUBEN): catálogo de 263 elementos; INFORMATICA_PROVINCIA = 32 provincias, campos de indicadores (p. ej. Porc_Ning), 20 MB de GeoJSON.
  - `iderd_geoservicios`: `layers` iderd (ign:provincias) y sini; `load` ign:provincias con bbox = 6 provincias; SINI centros de salud con bbox Barahona = 36 puntos.
- Observaciones: el aviso "normalmente EPSG:32619" de las hojas puede ajustarse (los CRS reales fueron 26919/26719). El GeoJSON de SIUBEN por provincia es pesado (geometría muy detallada); usar `bbox`/`where` o `max_features` si hace falta.
