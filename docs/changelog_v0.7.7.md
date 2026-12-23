# v0.7.7: Asistente IA en ArcGIS Pro

Pedido: integrar en ArcGIS Pro los distintos modelos como en QGIS. Elegido por el usuario: **herramienta de geoprocesamiento "Asistente IA"** (no un panel de chat en C#).

## Qué hay
- `AsistenteIA` en `RD_Datos.pyt`: proveedor y modelo (mismos de `providers.py`), pedido, API key oculta (opcionalmente recordada con DPAPI), continuar conversación, casilla para ejecutar ArcPy (desactivada).
- Herramientas del modelo: capas del mapa, consultar tablas, SIGEO RD, GeoNames, DATAGUA, SoilGrids y, con permiso, `ejecutar_arcpy`.
- `rd_datos_pro/ia.py` (sin arcpy): HTTP por urllib, bucle del agente (máx. 12 pasos), claves y conversación. `api_core.py` (nuevo): traducción Anthropic ↔ chat/completions, compartida con QGIS.
- SIGEO RD: se pueden marcar varias capas; cada una se guarda y se añade al mapa.
- Lista de Anthropic: se añaden claude-sonnet-5-6 y claude-opus-5-6.

## Cuidado
- La URL base solo se puede cambiar en Qwen, Ollama y Personalizado, para no enviar una clave a otro servidor.
- Los datos consultados se envían al proveedor elegido (salvo Ollama).
- El historial de geoprocesamiento de Pro puede conservar el campo de la clave; la variable de entorno lo evita.

## Verificación
Todas las suites en verde. El asistente solo se probó con proveedores y ArcPy **simulados**: falta probarlo en Pro real con una clave real (incluido que el campo oculto entregue el texto de la clave).
