# qgis_claude_agent — v0.6.4 (2026-12-06)

Novedad: descarga de datos de dos portales dominicanos de catastro.

## 1. `mineria_catastro` — Catastro Minero (DGM) — soporte completo
Fuente: https://mapageneral.mineria.gob.do (ArcGIS Server 10.91, abierto, sin clave).

Acciones: `layers` (catálogo), `info` (campos, conteos, valores frecuentes) y `load` (descarga y carga en grupo "Claude").

- 21 capas: concesiones de exploración/explotación (metálica y no metálica), solicitudes, inactivas, reservas fiscal/artesanal, denuncias, áreas protegidas, amortiguamiento y división política (región, provincia, municipio, distrito).
- Grupos: concesiones, solicitudes, inactivas, exploracion, explotacion, denuncias, reservas, proteccion, division_politica, mineria, todas.
- Filtros: holder (titular), commodity (mineral), concession (nombre/código/solicitud), status, granted_from/to, min_area_ha, bbox, where (SQL ArcGIS validado), place + place_level (provincia/municipio/distrito; consulta espacial por polígono, vía POST), `merge` (une capas en una sola, categorizada por `capa_mineria`), all_fields.
- Detalles del servidor: capas de <=1000 entidades; `outFields=*` es obligatorio para GeoJSON (los campos se recortan en el cliente); los filtros por texto se aplican en cliente (el servidor no maneja tildes). Caché de 30 min.
- Aviso de calidad: varios `DteExpires` caen después de 2080 (el resumen cuenta `vencimientos_posteriores_a_2080`); tratar como dato dudoso.
- Cita: DGM, Catastro Minero de la República Dominicana. Informativo, no sustituye certificación oficial.

Validado contra el servidor real: explotación no metálica + caliza = 65 entidades; concesiones en Barahona (provincia) = 14; áreas protegidas = 192.

## 2. `ri_parcelario` — Registro Inmobiliario (Poder Judicial) — soporte limitado
Fuente: https://servicios.ri.gob.do/ConsultaParcelario (WMS en https://atlas.ri.gob.do/geoserver/wms).

- `layers` y `wms`: carga capas WMS (parcelas aprobadas, históricas, anuladas, previo a 2017, municipios, provincias) como mapa raster, opacidad 0.7. Sin tabla de atributos; las parcelas aparecen a escala de calle. Validado en Piantini (Santo Domingo).
- Los datos por parcela (KML/Excel/GetFeatureInfo) exigen reCAPTCHA y tienen límite de velocidad y de zoom. El complemento NO resuelve ni evita el captcha, no usa otros servicios del RI para esquivarlo y no acepta el "Descargo de Responsabilidad" en nombre del usuario. Para datos de una parcela: descargar a mano en el visor (Descargas > KML o Excel) y pasar el archivo.
- Cita: RI de la República Dominicana. Información referencial.

## Cambios en el código
- Nuevo `catastros.py` (puro). `webtools.py`: handlers y esquemas, ambas herramientas en NET_TOOLS y DATA_WRITE_TOOLS. `agent.py`: 2 líneas de prompt. `catalog.json`: `mineria_catastro_rd`, `ri_parcelario_rd` (51 fuentes). `metadata.txt` 0.6.3 -> 0.6.4, README.
- Parche: `aplicar_parche_catastros.py` (md5 313571baab1c827425f4948688fd1129), idempotente, con copia `_backup_v0.6.3_pre_catastros`.
- Pruebas: todas las suites pasan (bloques 9g9a/9g9b/9g9c).

## Mapa base
Con el complemento MapTiler instalado, verificado que `api.maptiler.com/maps/streets-v2` carga con la configuración de autenticación existente y sin marca de agua.
