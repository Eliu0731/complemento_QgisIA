# v0.7.5: herramienta `soilgrids` (textura del suelo de SoilGrids 2.0)

Pedido: que el complemento acceda a los mapas de textura del suelo (arena, limo, arcilla, ~250 m) de SoilGrids, para modelación hidrológica (reclasificar por conductividad hidráulica K).

## Qué se verificó (21-dic-2026, desde el QGIS del usuario)
- **WCS 2.0.1 abierto** de ISRIC: `https://maps.isric.org/mapserv?map=/map/<clay|sand|silt>.map`. 30 coverages por variable (6 profundidades × mean, Q0.05, Q0.5, Q0.95, uncertainty), p. ej. `clay_0-5cm_mean`.
- `GetCoverage` con `SUBSET=Lat(..)&SUBSET=Long(..)` en EPSG:4326 devuelve un GeoTIFF **Int16 en g/kg** (÷10 = %), sin nodata declarado. Barahona (bbox -71.7, 17.7, -70.9, 18.4): 354×293 px, ~67 KB por archivo.
- **El 0 es «sin dato»** (mar, agua, urbano): 37 170 píxeles con arcilla = 0 y 37 170 píxeles con arena+limo+arcilla = 0; donde hay dato la suma es 999-1001 g/kg. Se enmascara.
- Un píxel interior coincide exacto con la **API REST** puntual (399/315/286 g/kg).
- Licencia CC BY 4.0. Cita: Poggio et al. (2021), SOIL 7, 217-240.

## Qué hace
- `info` (sin red), `descargar` (variables × profundidades × estadístico para un bbox o capa; GeoTIFF crudo en g/kg + raster en %, enmascarado) y `textura` (clases USDA de 12, con paleta propia, a partir de arena+limo+arcilla normalizadas).
- Región máxima 6×6 grados; máximo 12 archivos por llamada; solo `maps.isric.org`, sin cuenta ni token.
- **K (conductividad hidráulica):** el plugin **no trae tabla propia**. No se pudo verificar una tabla FAO publicada, así que no se inventa: con `k_por_textura` (cm/h por clase, aportada por el usuario con su fuente) crea el raster de K, y con `rangos_k` lo reclasifica.

## Verificación
- Suites: test_soilgrids_core (12 centroides USDA, cobertura exhaustiva del triángulo con paso 1 %, escalar = vectorizado, validaciones, URL del WCS) y test_soilgrids (red y GDAL simulados); todas las suites anteriores siguen en verde.
- En QGIS 3.44.9 con la herramienta real: `descargar` 0-5 cm → arcilla 27,6-50,9 % (media 38,8), arena 16,1-39,9 (28,7), limo 23,3-44,0 (32,5); suman 100,0. `textura`: 66 552 píxeles con dato = 66 552 con clase (máscaras idénticas); 2 000 píxeles al azar coinciden con la función escalar; predominan franco arcilloso (44 368) y arcilla (22 105). K con valores **ficticios de prueba** para comprobar el mecanismo (borrados después): la reclasificación dio 66 473 / 18 / 61 píxeles, consistente con la tabla de prueba.
- Defecto hallado y corregido: la paleta embebida del GeoTIFF no la respetaba `classDataFromRaster` (salía gris); ahora se construyen colores y etiquetas propios. Render sobre MapTiler Streets v2: sin marca de agua.

## Límites
- Son predicciones modeladas (incertidumbre alta en suelos con poca información), no mediciones; 250 m.
- La textura sola no da K: faltan estructura, materia orgánica, compactación y macroporos; K por clase es una estimación.
