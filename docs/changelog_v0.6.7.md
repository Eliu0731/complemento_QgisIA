# qgis_claude_agent v0.6.7 — Meta Muse Ember (nuevo proveedor)

Fecha: 2026-12-09. Parche: `aplicar_parche_meta.py` (0.6.6 -> 0.6.7). Copia de seguridad en `_backup_v0.6.6_pre_meta`.

Petición: que el complemento tenga el modelo **Muse Ember** de Meta.

## Qué se añadió
- Proveedor **«Meta (Muse Ember / Spark)»** (`meta`) sobre la Meta Model API, compatible con OpenAI Chat Completions:
  - URL base `https://api.meta.ai/v1`, autenticación Bearer; la clave se crea en https://dev.meta.ai/api-keys (variable de entorno `META_API_KEY`).
  - Modelos: `muse-ember-1.1` (por defecto) y `muse-ember-1.0`; el botón de refrescar lista los demás ids del endpoint `/models` (Spark, etc.) y oculta los que no son de chat.
  - Entrada con imágenes (heurística de visión `muse`, ajustable en Ajustes). El PDF nativo sigue siendo solo de Anthropic: aquí los PDF se convierten a texto/imágenes como con los demás proveedores OpenAI-compatibles.
  - Se envía `max_completion_tokens` (Meta trata `max_tokens` como alias obsoleto).
  - Validación de la clave: primero `GET /models`; si responde 404/405/501 se valida con una llamada mínima de chat a `muse-ember-1.1`.
- OpenRouter: añadido el id `meta/muse-ember` a su lista de modelos (con visión).
- `api.py`: `segment` se suma a las palabras que excluyen modelos que no son de chat al refrescar la lista.

## Notas de coste
Meta ofrece `muse-ember-1.1` gratis hasta el 15 de diciembre de 2026 (11:59 pm hora del Pacífico); después se factura por consumo (referencia: 0,07 USD / 0,35 USD por millón de tokens de entrada/salida). Las tarifas no vienen incluidas: introdúcelas en Ajustes si quieres ver el coste estimado.

## Límites conocidos
- No se ha probado con una clave real de Meta: la cobertura son pruebas con respuestas simuladas (formato Chat Completions).
- `stream_options.include_usage` no se activa porque no está verificado que Meta lo admita; el contador de tokens en streaming puede quedar vacío.
- Meta recomienda su API *Responses* para conservar el razonamiento entre turnos con herramientas; el plugin usa Chat Completions, por lo que ese razonamiento no se reenvía.

## Cómo usarlo
Ajustes → proveedor «Meta (Muse Ember / Spark)» → pegar la clave de dev.meta.ai → modelo `muse-ember-1.1`. Al cambiar de proveedor la conversación se reinicia.

## Verificación
- `tests/test_providers.py` (apartado 4b): fábrica, `max_completion_tokens`, URLs, filtrado de `/models`, validación de clave con respaldo a chat, visión y ajustes por proveedor.
- `tests/test_v04b.py`: heurística de visión para Meta y OpenRouter.
- El parche se simuló sobre el plugin 0.6.6 (con finales de línea LF y CRLF): resultado idéntico al del repositorio, idempotente, y sin cambios si falta un anclaje.
