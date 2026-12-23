"""Parte sin Qt de api.py: ApiError y la traduccion entre el formato interno (Anthropic) y chat/completions.
La usan el complemento de QGIS y el Asistente IA de la caja de ArcGIS Pro."""
import json


class ApiError(Exception):
    def __init__(self, message, status=None):
        super().__init__(message)
        self.status = status


# ================================================== traduccion de formatos
def to_openai_payload(payload, token_param="max_tokens", replay_reasoning=False):
    """Convierte la peticion interna (formato Anthropic) a chat/completions."""
    system = "\n\n".join(b["text"] for b in payload.get("system", []) if b.get("type") == "text")
    messages = [{"role": "system", "content": system}] if system else []

    for msg in payload["messages"]:
        blocks = msg["content"]
        if msg["role"] == "assistant":
            texts, calls, reasoning = [], [], None
            for b in blocks:
                kind = b.get("type")
                if kind == "text":
                    texts.append(b["text"])
                elif kind == "reasoning":
                    reasoning = b.get("text")
                elif kind == "tool_use":
                    call = {
                        "id": b["id"],
                        "type": "function",
                        "function": {"name": b["name"], "arguments": json.dumps(b.get("input") or {}, ensure_ascii=False)},
                    }
                    call.update(b.get("_extra") or {})  # p. ej. extra_content con firmas de Gemini
                    calls.append(call)
            out = {"role": "assistant", "content": "\n".join(texts)}
            if calls:
                out["tool_calls"] = calls
                if not texts:
                    out["content"] = None
            if replay_reasoning and reasoning is not None:
                out["reasoning_content"] = reasoning
            messages.append(out)
        else:
            tool_images = []
            for b in blocks:
                if b.get("type") == "tool_result":
                    content = b.get("content", "")
                    if isinstance(content, list):  # texto + imagenes: las imagenes no caben en un mensaje 'tool'
                        text = "\n".join(x.get("text", "") for x in content if x.get("type") == "text")
                        tool_images.extend(x for x in content if x.get("type") == "image")
                        if any(x.get("type") == "image" for x in content):
                            text += "\n(La imagen llega en el siguiente mensaje.)"
                    else:
                        text = str(content)
                    if b.get("is_error"):
                        text = "ERROR: " + text
                    messages.append({"role": "tool", "tool_call_id": b["tool_use_id"], "content": text})
            if tool_images:
                content_parts = [{"type": "text", "text": "Imagen devuelta por la herramienta:"}]
                for img in tool_images:
                    src = img.get("source", {})
                    content_parts.append({"type": "image_url", "image_url": {"url": f"data:{src.get('media_type', 'image/png')};base64,{src.get('data', '')}"}})
                messages.append({"role": "user", "content": content_parts})
            parts, has_image = [], False
            for b in blocks:
                kind = b.get("type")
                if kind == "text":
                    parts.append({"type": "text", "text": b["text"]})
                elif kind == "image":
                    src = b.get("source", {})
                    url = f"data:{src.get('media_type', 'image/png')};base64,{src.get('data', '')}"
                    parts.append({"type": "image_url", "image_url": {"url": url}})
                    has_image = True
                elif kind == "document":
                    parts.append({"type": "text", "text": "[Un PDF adjunto no puede enviarse a este proveedor; pide al usuario el texto o usa Anthropic]"})
            if parts:
                if has_image:
                    messages.append({"role": "user", "content": parts})
                else:
                    messages.append({"role": "user", "content": "\n".join(p["text"] for p in parts)})

    body = {"model": payload["model"], "messages": messages, token_param: payload.get("max_tokens", 8192)}
    tools = payload.get("tools") or []
    if tools:
        body["tools"] = [
            {
                "type": "function",
                "function": {"name": t["name"], "description": t.get("description", ""), "parameters": t["input_schema"]},
            }
            for t in tools
        ]
    return body


def from_openai_response(resp):
    """Convierte la respuesta de chat/completions al formato interno."""
    choices = resp.get("choices") or []
    if not choices:
        raise ApiError("La respuesta del proveedor no contiene 'choices'.", None)
    choice = choices[0]
    msg = choice.get("message") or {}
    blocks = []
    if msg.get("reasoning_content"):
        blocks.append({"type": "reasoning", "text": msg["reasoning_content"]})
    if msg.get("content"):
        blocks.append({"type": "text", "text": msg["content"]})
    for i, tc in enumerate(msg.get("tool_calls") or []):
        fn = tc.get("function") or {}
        raw = fn.get("arguments") or "{}"
        try:
            args = json.loads(raw) if isinstance(raw, str) else dict(raw)
            if not isinstance(args, dict):
                raise ValueError("arguments no es un objeto")
        except ValueError:
            args = {"__invalid_arguments__": str(raw)[:300]}
        block = {"type": "tool_use", "id": tc.get("id") or f"call_{i}", "name": fn.get("name", ""), "input": args}
        extra = {k: v for k, v in tc.items() if k not in ("id", "type", "function")}
        if extra:
            block["_extra"] = extra
        blocks.append(block)

    has_tools = any(b["type"] == "tool_use" for b in blocks)
    finish = choice.get("finish_reason")
    if has_tools:
        stop = "tool_use"  # algunos servidores devuelven "stop" aunque haya tool_calls
    elif finish == "length":
        stop = "max_tokens"
    elif finish == "content_filter":
        stop = "refusal"
    else:
        stop = "end_turn"
    if not any(b["type"] in ("text", "tool_use") for b in blocks):
        blocks.append({"type": "text", "text": "(el modelo no devolvio contenido)"})

    usage = resp.get("usage") or {}
    return {
        "content": blocks,
        "stop_reason": stop,
        "usage": {"input_tokens": usage.get("prompt_tokens", 0), "output_tokens": usage.get("completion_tokens", 0)},
    }
