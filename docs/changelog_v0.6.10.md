# qgis_claude_agent v0.6.10 — DeepSeek V4.1 Flash 1214

Fecha: 2026-12-14.

Petición: añadir el último modelo que sacó DeepSeek (DeepSeek-V4.1-Flash-1214, publicado el 14-dic-2026).

## Lo que dice la documentación de DeepSeek
- La API **no estrena un id nuevo**: `deepseek-flash` pasó a servir DeepSeek-V4.1-Flash-1214 ese mismo día. Forma de llamar y precios, sin cambios. (Fuentes: https://api-docs.deepseek.com/updates/ y https://api-docs.deepseek.com/news/news261214/)
- Los ids `deepseek-v4-flash` y `deepseek-v4-flash-vision-exp` están retirados: DeepSeek los acepta y los sirve con el modelo nuevo, cobrados a precio Flash.
- Novedades del modelo: mejor uso autónomo del ordenador en tareas largas, llamadas a herramientas en paralelo, entrada multimodal (texto e imagen).
- El id con fecha `deepseek-flash-1214` que aparece en algunos enrutadores de terceros **no** figura en la API de DeepSeek; no se ha añadido.

## Qué cambió en el plugin
- `deepseek-flash` ya era el modelo por defecto del proveedor DeepSeek: quien lo use ya está con el modelo nuevo, sin actualizar nada. No hay que añadir un id.
- `providers.py`: nota en el panel y en Ajustes que explica lo anterior.
- `capabilities.py`: `deepseek-v4-flash` pasa a contar como modelo con visión (DeepSeek lo redirige al modelo multimodal). `deepseek-v4-pro` y `deepseek-chat` siguen como solo texto; se puede forzar en Ajustes > Adjuntos y datos.
- Las llamadas a herramientas en paralelo ya se leían bien (el adaptador agrupa por `index` en streaming y devuelve un mensaje `tool` por llamada); no hizo falta tocar nada.
- Pruebas: los casos «sin visión» de `test_v04.py` y `test_v04b.py` usan ahora `deepseek-v4-pro`.

## Límites
- No se ha probado con una clave real de DeepSeek: las pruebas usan respuestas simuladas.
- El modelo se anuncia con capacidad de «uso del ordenador»; el plugin no la usa. El agente sigue trabajando con las herramientas de QGIS.
- `deepseek-v4-pro` no está en la documentación revisada como redirigido al modelo nuevo, así que se deja tal cual.
