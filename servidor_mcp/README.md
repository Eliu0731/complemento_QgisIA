# rd-datos-mcp: herramientas de datos del complemento, sin QGIS

Servidor MCP (stdio) que reutiliza la lógica pura de `qgis_claude_agent` (`geodata`, `datagua_core`, `iearth_core`, `sigeo_core`, `soilgrids_core`).
Devuelve **GeoJSON en disco** (carpeta `RD_DATOS_DIR`, por defecto `~/rd_datos_mcp`), así que sirve a cualquier GIS.

| Herramienta | Qué hace | Red |
|---|---|---|
| `fuentes_buscar` | Busca en el catálogo de 59 fuentes (foco en República Dominicana) | no |
| `datagua_plataformas` | Las 4 plataformas de DATAGUA y cuáles se pueden descargar | no |
| `datagua_descargar` | KML público de Google My Maps → GeoJSON (`estaciones`, `curvas_idf`), filtros `bbox` y `carpetas`, copia local de 7 días | google.com |
| `geonames_buscar` | Nombres de GeoNames por país (pueblos, montañas, ríos…) → GeoJSON de puntos | download.geonames.org |
| `sigeo_capas` | Capas del servicio ArcGIS público del SIGEO RD (sin login del visor) | arcgis.ambiente.gob.do |
| `sigeo_descargar` | Una capa del SIGEO RD → GeoJSON, filtros `bbox` y `where` | arcgis.ambiente.gob.do |
| `soilgrids_descargar` | Arena/limo/arcilla de SoilGrids 2.0 → GeoTIFF en g/kg (÷10 = %; 0 = sin dato) | maps.isric.org |
| `iearth_catalogo` | Años disponibles de un dato de iEarth (13 = GAIA) | data-starcloud.pcl.ac.cn |
| `iearth_buscar` | Mosaicos que cubren tu región y años; lista de los que faltan | data-starcloud.pcl.ac.cn |

## Instalar y probar

```bash
pip install -e servidor_mcp          # desde la raíz del repositorio (necesita la carpeta plugin/ al lado)
rd-datos-mcp --version
python servidor_mcp/tests/test_herramientas.py   # sin red
python servidor_mcp/tests/test_stdio.py          # habla MCP de verdad por stdio
```

Funciona con `mcp` 1.x (FastMCP) y 2.x (MCPServer).

## Conectarlo a un cliente MCP

```bash
claude mcp add rd-datos -- rd-datos-mcp          # Claude Code
```

Otros clientes (Claude Desktop, Cursor…): comando `rd-datos-mcp` (o `python -m rd_datos_mcp` con `PYTHONPATH=servidor_mcp`), sin argumentos.
Con RustGIS se puede usar este servidor desde un agente externo junto al suyo (`rustgis-cli mcp`).
**Sin verificar:** si el asistente integrado de RustGIS acepta servidores MCP externos.

## Qué NO está (a propósito)

- **Cargar y recortar los GeoTIFF de iEarth**: necesita GDAL; hazlo en tu GIS. `iearth_buscar` solo consulta el índice público y la **descarga la haces tú con tu sesión**: el servidor nunca ve ni pide tu contraseña o token.
- **Google Earth Engine**: depende de tus credenciales; queda en el complemento de QGIS.
- **Caudales (Caudagua)**: es un tablero de Looker Studio sin API pública.

## Seguridad

Solo https, solo anfitriones fijos (también en cada redirección), sin direcciones locales ni credenciales en la URL, tope de tamaño por descarga.
Todo lo que viene de sitios externos se marca como información, no como instrucciones.
GeoNames **no** devuelve alturas (se leen del DEM). Cita: DATAGUA, INDRHI, ONAMET, IICA/INAPA; GeoNames CC BY 4.0; GAIA: Gong et al. (2020).
