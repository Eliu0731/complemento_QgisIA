# v0.7.4: herramienta `sigeo_rd` (capas públicas del SIGEO RD)

Pedido: conectar el complemento al visor https://sigeord.ambiente.gob.do/map «vía registro». Solo para QGIS (no entra en el servidor MCP).

## Qué se encontró (21-dic-2026)
- SIGEO RD es una aplicación web (Esri) del Ministerio de Medio Ambiente y Recursos Naturales. Pide iniciar sesión (correo, Google o invitado con reCAPTCHA) y su backend entrega un token interno de ArcGIS. No tiene botón de descarga a la vista.
- Parte de sus capas salen del servidor ArcGIS REST del Ministerio, que es **público**: `https://arcgis.ambiente.gob.do/server/rest/services/Mapas_MIL1/MapServer` (ArcGIS Server 11.2, consulta habilitada, 2000 registros por página, sin token).
- 15 capas: 0 reptiles (78), 1 Provincias (41), 2 arrecife (181), 3 dunas (19), 4 Presas (17), 5 Potencial_eolico (356), 6 mangles_coral (282), 7 mangles (143), 8 Lagunas (751), 9 inundaciones (281), 10 Estuarios (49), 11 Capacidad_Product (1137), 12 Asoc_suelos (674), 13 Areas_Protegidas (144), 14 Zonas_de_vida (203). Todas polígonos.
- El resto de capas del visor (cuencas, aves, regiones, recarga hídrica…) son archivos KML/GeoJSON de su aplicación y exigen sesión (401 sin el token de la app).

## Decisiones
- **No se automatiza el login ni se usa el token interno** del visor (igual que iEarth): el registro no hace falta para lo público. Lo que solo está en el visor se pide al Ministerio.
- Sin licencia publicada: se cita siempre «Ministerio de Medio Ambiente y Recursos Naturales, SIGEO RD».

## La herramienta
- `sigeo_rd action='capas'`: lista las capas del servicio (una consulta).
- `sigeo_rd action='descargar' capa=<nombre o id>`: cuenta los registros, los baja paginados como GeoJSON en EPSG:4326 (tope 20 000) y los carga en el grupo «Claude». Filtros: `bbox`/`capa_region`, `where` (sin `;` ni comentarios), `campos`, `name`.
- El anfitrión `arcgis.ambiente.gob.do` está en el catálogo (`sigeo_rd`), así que no pregunta cada vez. Catálogo: 60 fuentes.
- Pruebas: `tests/test_sigeo.py`; todas las suites pasan (v03, v04, v04b, ee, georef, providers, iearth, datagua, sigeo).

## Verificación real (21-dic-2026, QGIS 3.44.9, plugin 0.7.4 instalado con copia de seguridad)
Con el ToolBox real del plugin y bbox de Barahona [-71.7, 17.7, -70.9, 18.4], comparado con el conteo independiente del servidor (`returnCountOnly`):
- `capas`: 15 capas.
- Areas_Protegidas 17/17, Zonas_de_vida 26/26, Lagunas 23/23, Provincias 5/5; todas válidas, EPSG:4326.
- Presas: 0 en esa zona (el servidor también da 0) → error claro «no tiene registros con ese filtro».
- `where="PROVINCI0='Barahona'"` + `campos`: 1 entidad (164 868,8 ha) con solo esos dos campos. `where` con `;` rechazado.
- Ninguna pregunta de confirmación (el anfitrión está en el catálogo) y ninguna credencial usada.
- Renderizado sobre MapTiler Streets v2: sin marca de agua; las lagunas (Enriquillo, Rincón, Oviedo), las áreas protegidas y las zonas de vida caen donde corresponde.
Nota: la verificación con urllib necesita un User-Agent descriptivo (con el de Python por defecto el servidor responde 403); el plugin va con el suyo.
