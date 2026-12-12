# qgis_claude_agent v0.6.9 — GeoNames

Fecha: 2026-12-12.

Petición: que el complemento pueda acceder a GeoNames.

## Qué se añadió
- Herramienta **`geonames`**: busca topónimos y los carga como capa de puntos (grupo «Claude»).
  - Usa el **volcado gratuito por país** (`https://download.geonames.org/export/dump/<ISO2>.zip`), sin clave ni cuenta. El de República Dominicana pesa ~1 MB y tiene ~37 000 nombres. Se guarda en la carpeta de datos del plugin (`data/geonames`) y se reutiliza 7 días; `actualizar=true` vuelve a descargarlo.
  - Filtros: `consulta` (nombre sin distinguir tildes ni mayúsculas; busca también en los nombres alternativos), `exacto`, `pais` (ISO-2, por defecto `DO`), `clase` (A, H, L, P, R, S, T, U, V), `codigo` (PPL, PPLA, ADM1, MT, HLL, ISL, STM, AIRP, SCH, HSP…), `admin1` (en RD, la provincia; `03` = Barahona), `poblacion_min`, `bbox` y `limite` (500 por defecto, tope 20 000).
  - Orden: coincidencia exacta del nombre, luego prefijo, luego el resto, y dentro de cada grupo por población.
  - Cada punto lleva: `geonameid`, nombre, clase, código, población, elevación (o el valor DEM de GeoNames), provincia (`admin1` y `admin1_nombre`, tomado de `admin1CodesASCII.txt`), `admin2`, otros nombres, zona horaria y fecha de actualización.
  - El resultado al agente trae el total de coincidencias, el resumen por código y los primeros nombres; avisa si hay más coincidencias que las cargadas.
- Entrada nueva `geonames` en el catálogo (56 fuentes) y línea en las instrucciones del agente: son puntos aproximados por nombre, no límites ni cartografía oficial; hay que citar a GeoNames (CC BY 4.0).
- Corrección en `georreferenciar`: con datos exactos, `auto` podía pasar a un método más complejo por diferencias de 1e-10 entre errores de validación. Ahora solo cambia si mejora al menos 1 mm.

## Decisiones y límites
- **No usa los servicios web** (`api.geonames.org`): exigen una cuenta gratuita y activar los servicios, y el nombre de usuario viajaría en cada URL. El volcado cubre la misma búsqueda por nombre sin claves. Por eso tampoco hay búsqueda «cerca de» (radio) ni geocodificación inversa: se puede hacer con `bbox`.
- Solo un país por consulta. No hay volcados mundiales (`allCountries` pesa cientos de MB).
- El volcado se lee entero en memoria; para países grandes (Estados Unidos, por ejemplo) puede tardar unos segundos y se limita a 400 MB descomprimido.
- Los nombres de provincia (`admin1_nombre`) salen de un segundo archivo pequeño; si falla su descarga, la capa se carga igual con el código.
- Solo hay nombre de `admin1`; municipios (`admin2`) y secciones se dejan como código.
- Las coordenadas son las que publica GeoNames (colaborativas, de calidad desigual): no sustituyen a la cartografía oficial.

## Verificación
- `tests/test_v04.py`, apartado 9f2: lectura del volcado (líneas corruptas y coordenadas inválidas descartadas), orden, `exacto`, tildes, filtros (clase, código, provincia, población, bbox), copia local sin red, `actualizar`, aviso por límite, zip inválido (se borra la copia), 404, fallo del archivo de provincias, argumentos no válidos y modo solo lectura.
- Prueba real en el QGIS del usuario (3.44, plugin 0.6.9 instalado desde GitHub): `clase=P, admin1=03` devolvió 171 poblados de la provincia de Barahona (169 PPL, 1 PPLA, 1 PPLA2; Santa Cruz de Barahona, 77 160 hab., primero) y `consulta="Monteria"` (sin tilde) devolvió 4 topónimos «La Montería»/«Monterías». Capas válidas en EPSG:4326; se quitaron después.
- Nota: GeoNames escribe algunos nombres de provincia en inglés (`Barahona Province`, `Santiago Province`) y otros sin sufijo (`Peravia`): es el contenido de su archivo `admin1CodesASCII.txt`, no un error del plugin.
- Sin probar: a través del chat con un modelo real, y países distintos de DO.
