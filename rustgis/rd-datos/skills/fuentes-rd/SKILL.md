---
name: fuentes-rd
description: Usar cuando se pidan datos de República Dominicana (áreas protegidas, provincias, población, minería, pobreza, hojas geológicas o topográficas, estaciones de lluvia, parcelas) o nombres geográficos, textura o humedad del suelo, radar NISAR, modelo de elevación (DEM) o superficie construida.
---

# Fuentes de datos (complemento RD Datos)

Las herramientas se ejecutan con `gp.run` usando `plugin:rd-datos/<id>`. Los comandos se ejecutan directamente como `plugin:rd-datos/<id>`.

## Qué herramienta usar

| Necesidad | Herramienta | Cómo |
|---|---|---|
| Áreas protegidas, ríos y otras capas ambientales | `sigeo-capas`, luego `sigeo-descargar` | `capas` = nombre o número de la lista |
| Límites, población, pobreza, censo | `one-buscar`, luego `one-descargar` | `indicador` = id, o `capa` = nombre (solo uno) |
| Concesiones y solicitudes mineras | `mineria` | `capas` = concesiones, solicitudes, reservas, denuncias, proteccion |
| Datos de focalización social | `siuben` | sin `conjunto` busca; con `conjunto` descarga |
| Capas oficiales IDERD o SINI | `iderd` | sin `capa` lista; con `capa` (espacio:nombre) descarga |
| Geología o topografía 1:50.000 | `hojas` | primero sin `codigos` para ver la lista |
| Estaciones de medición y curvas IDF | `datagua` | `capa` = estaciones o curvas_idf |
| Pueblos, picos, montañas, ríos | `geonames` | `clase` = "P pueblos", "T montañas", "H ríos y aguas" |
| Modelo de elevación (DEM) de 15 m | `gem15` | zona obligatoria; `producto` terreno (DTM) por defecto |
| Textura del suelo | `soilgrids` | zona obligatoria, máximo 6 × 6 grados |
| Superficie construida por año (GAIA) | `iearth` | zona obligatoria |
| Fechas y cobertura del radar NISAR | `nisar-buscar` | zona obligatoria; sin cuenta |
| Mirar el radar NISAR en el mapa | comando `nisar-ver` | parámetro `fecha` opcional; sin cuenta; solo para mirar |
| Humedad del suelo de un día (NISAR) | `nisar-humedad` | zona obligatoria; necesita token de Earthdata |
| Humedad del suelo promedio de un periodo | `nisar-humedad-gee` | zona obligatoria; usa la sesión de Earth Engine del usuario |
| Radar de banda L (retrodispersión) | `nisar-radar` | zona obligatoria; necesita token de Earthdata |
| Parcelario del Registro Inmobiliario | comando `parcelario` | parámetro `capa` (aprobadas, historicas...) |

## Zona de trabajo

Todas aceptan `zona` (nombre de una capa: se usa su extensión, o la de lo seleccionado) o `bbox` = "oeste, sur, este, norte" en WGS 84.
Si el usuario nombra una provincia o municipio, carga primero sus límites (ONE o IDERD), selecciona la unidad y pásala como `zona`.
La zona filtra por el rectángulo que la envuelve: si piden recortar al límite exacto, recorta después con las herramientas de RustGIS.

## Rásteres y PDF

`gem15`, `nisar-humedad`, `nisar-radar`, `nisar-humedad-gee`, `soilgrids` y `hojas` (con códigos) solo dejan archivos. Ejecuta después el comando `plugin:rd-datos/anadir-descarga`.

## Reglas

- Di siempre la fuente que devuelve la herramienta.
- Las alturas de picos o nacientes se leen del modelo de elevación; GeoNames solo sirve para nombres y posiciones.
- No inventes tablas de conductividad hidráulica (K): usa `tabla_k` solo si el usuario da los valores y su fuente.
- SIGEO: solo las capas públicas. Las que exigen sesión en el visor se piden al Ministerio.
- Parcelario: es solo imagen. La consulta de parcelas tiene una verificación que hace el usuario en el visor; no intentes evitarla.
- iEarth: la descarga de los mosaicos la hace el usuario con su propia cuenta.
- SoilGrids son valores modelados a 250 m, no mediciones de campo.
- GEM-15: cita a Google (CC BY 4.0). Usa el DTM para pendientes, cuencas y alturas; el DSM incluye árboles y edificios.
- NISAR: la humedad del suelo es PROVISIONAL (sin validar); dilo siempre, da la fecha y no la presentes como medida de campo.
- Token de Earthdata: si falta, di al usuario que use el comando `cuenta-earthdata`. Nunca pidas el token en el chat, ni leas ni muestres el archivo donde está.
