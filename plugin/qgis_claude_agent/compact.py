"""Compactacion del historial (logica pura).

Cuando el prompt crece, los turnos antiguos se resumen con el propio modelo y se
sustituyen por un unico mensaje de contexto. Se conserva integro el ultimo turno
(desde el ultimo mensaje de usuario con texto) para no romper la pareja
tool_use / tool_result.
"""
import json

SUMMARY_SYSTEM = (
    "Eres un asistente que condensa conversaciones tecnicas de analisis SIG en QGIS. "
    "Resume la conversacion para que otro asistente pueda continuarla sin perder nada importante. "
    "Incluye, en espanol y de forma compacta: objetivo del usuario, capas y campos relevantes (nombres exactos y CRS), "
    "operaciones ya realizadas (algoritmos y parametros clave, capas nuevas creadas), resultados y cifras obtenidas, "
    "decisiones y supuestos acordados, errores encontrados y su solucion, y tareas pendientes. "
    "No inventes datos. No incluyas saludos ni comentarios sobre el resumen."
)
SUMMARY_MAX_TOKENS = 1800
TRANSCRIPT_CHAR_CAP = 60000
TOOL_RESULT_CHARS = 400


TURN_BLOCKS = ("text", "image", "document")


def is_turn_start(message):
    """Un turno empieza con un mensaje de usuario sin resultados de herramienta (texto y adjuntos)."""
    return message["role"] == "user" and all(b.get("type") in TURN_BLOCKS for b in message["content"])


def strip_old_media(messages, keep_turns):
    """Copia del historial donde las imagenes/PDF de turnos antiguos se sustituyen por un aviso de texto.

    keep_turns = numero de turnos recientes que conservan sus adjuntos; 0 desactiva el recorte.
    Las etiquetas <archivo ...> que preceden a cada adjunto se mantienen, asi el modelo sabe que hubo.
    """
    if keep_turns <= 0:
        return messages
    starts = [i for i, m in enumerate(messages) if is_turn_start(m)]
    if len(starts) <= keep_turns:
        return messages
    boundary = starts[-keep_turns]
    out = []
    for i, m in enumerate(messages):
        if i >= boundary or not any(_is_media(b) for b in _blocks(m)):
            out.append(m)
            continue
        new_blocks = []
        for b in m["content"]:
            if _is_media(b):
                new_blocks.append({"type": "text", "text": "[contenido adjunto omitido para ahorrar tokens; pidele al usuario que lo vuelva a adjuntar si hace falta]"})
            elif b.get("type") == "tool_result" and isinstance(b.get("content"), list):
                text = " ".join(x.get("text", "") for x in b["content"] if x.get("type") == "text")
                new_blocks.append(dict(b, content=text + " [imagen omitida]"))
            else:
                new_blocks.append(b)
        out.append(dict(m, content=new_blocks))
    return out


def _blocks(message):
    blocks = list(message["content"])
    for b in message["content"]:
        if b.get("type") == "tool_result" and isinstance(b.get("content"), list):
            blocks.extend(b["content"])
    return blocks


def _is_media(block):
    return block.get("type") in ("image", "document")


def find_cut(messages):
    """Indice donde empieza el ultimo turno. 0 significa que no hay nada que compactar."""
    for i in range(len(messages) - 1, -1, -1):
        if is_turn_start(messages[i]):
            return i
    return 0


def build_transcript(messages):
    lines = []
    for m in messages:
        for b in m["content"]:
            kind = b.get("type")
            if kind == "text":
                who = "Usuario" if m["role"] == "user" else "Asistente"
                lines.append(f"{who}: {b['text']}")
            elif kind in ("image", "document"):
                lines.append("[adjunto multimedia]")
            elif kind == "tool_use":
                args = json.dumps(b.get("input") or {}, ensure_ascii=False)[:500]
                lines.append(f"[Herramienta {b['name']} {args}]")
            elif kind == "tool_result":
                content = b.get("content", "")
                if isinstance(content, list):
                    content = " ".join(x.get("text", "") for x in content if x.get("type") == "text")
                text = str(content)[:TOOL_RESULT_CHARS]
                flag = " (error)" if b.get("is_error") else ""
                lines.append(f"[Resultado{flag}: {text}]")
    text = "\n".join(lines)
    if len(text) > TRANSCRIPT_CHAR_CAP:
        text = "[...inicio omitido...]\n" + text[-TRANSCRIPT_CHAR_CAP:]
    return text


def summary_payload(messages, model):
    return {
        "model": model,
        "max_tokens": SUMMARY_MAX_TOKENS,
        "system": [{"type": "text", "text": SUMMARY_SYSTEM}],
        "messages": [
            {
                "role": "user",
                "content": [{"type": "text", "text": "Conversacion a resumir:\n\n" + build_transcript(messages)}],
            }
        ],
    }


def apply_summary(messages, cut, summary):
    head = [
        {"role": "user", "content": [{"type": "text", "text": "Resumen de la conversacion anterior (generado automaticamente):\n" + summary}]},
        {"role": "assistant", "content": [{"type": "text", "text": "Entendido. Continuo con ese contexto."}]},
    ]
    return head + messages[cut:]
