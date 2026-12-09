"""Clientes HTTP para Anthropic y para servidores compatibles con OpenAI.

El resto del plugin habla siempre en formato Anthropic (bloques text /
tool_use / tool_result). OpenAICompatClient traduce ese formato al dialecto
chat/completions y de vuelta, asi el bucle del agente no cambia segun el
proveedor. Usa QgsBlockingNetworkRequest: respeta el proxy y los certificados
de QGIS y no necesita instalar librerias.
"""
import json
import time

from qgis.PyQt.QtCore import QByteArray, QUrl
from qgis.PyQt.QtNetwork import QNetworkRequest
from qgis.core import QgsBlockingNetworkRequest

from .providers import PROVIDERS

API_VERSION = "2023-06-01"
RETRY_STATUS = {429, 500, 502, 503, 529}
MAX_RETRIES = 3
_SKIP_MODEL_WORDS = (
    "embed", "whisper", "tts", "moderation", "dall-e", "image", "rerank", "transcribe", "guard",
    "live", "veo", "lyria", "translate", "omni-flash", "deep-research", "computer-use", "robotics", "audio", "realtime", "imagen", "segment",
)


class ApiError(Exception):
    def __init__(self, message, status=None):
        super().__init__(message)
        self.status = status


def _status_attr():
    try:
        return QNetworkRequest.Attribute.HttpStatusCodeAttribute
    except AttributeError:
        return QNetworkRequest.HttpStatusCodeAttribute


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


# ============================================================== clientes
class _BaseClient:
    def __init__(self, api_key, base_url):
        self.api_key = api_key or ""
        self.base_url = base_url.rstrip("/")
        self.cancelled = False
        self._current = None

    # --- a implementar
    def _headers(self):
        raise NotImplementedError

    def _chat_url(self):
        raise NotImplementedError

    def _models_url(self):
        raise NotImplementedError

    def _prepare(self, payload):
        return payload

    def _parse(self, data):
        return data

    def _prepare_stream(self, payload):
        raise NotImplementedError

    def _new_parser(self):
        raise NotImplementedError

    def stream_spec(self, payload):
        """(url, cabeceras, cuerpo, parser) para una peticion con streaming SSE."""
        return self._chat_url(), self._headers(), self._prepare_stream(payload), self._new_parser()

    # --- comun
    def cancel(self):
        self.cancelled = True
        current = self._current
        if current is not None:
            try:
                current.abort()
            except Exception:
                pass

    def _request(self, url):
        rq = QNetworkRequest(QUrl(url))
        for name, value in self._headers().items():
            rq.setRawHeader(name.encode("utf-8"), value.encode("utf-8"))
        try:
            rq.setTransferTimeout(300000)
        except AttributeError:
            pass
        return rq

    def _send(self, url, body=None):
        blocking = QgsBlockingNetworkRequest()
        self._current = blocking
        rq = self._request(url)
        if body is None:
            err = blocking.get(rq, True)
        else:
            data = QByteArray(json.dumps(body, ensure_ascii=False).encode("utf-8"))
            err = blocking.post(rq, data, True)
        reply = blocking.reply()
        status = reply.attribute(_status_attr())
        status = int(status) if status is not None else None
        raw = bytes(reply.content()).decode("utf-8", "replace")
        net_error = blocking.errorMessage() if err != 0 else ""
        return status, raw, net_error

    @staticmethod
    def _error_text(status, raw, net_error):
        msg = ""
        try:
            data = json.loads(raw)
            if isinstance(data, list) and data:  # Gemini a veces responde con una lista
                data = data[0]
            err = data.get("error", {}) if isinstance(data, dict) else {}
            msg = err.get("message", "") if isinstance(err, dict) else str(err)
        except Exception:
            pass
        return msg or net_error or raw[:300] or "Error de red desconocido"

    def _get_json(self, url):
        status, raw, net_error = self._send(url)
        if status != 200:
            raise ApiError(self._error_text(status, raw, net_error), status)
        try:
            return json.loads(raw)
        except ValueError:
            raise ApiError("Respuesta no valida del proveedor", status)

    def list_models(self):
        data = self._get_json(self._models_url()).get("data", [])
        ids = []
        for item in data:
            mid = item.get("id", "") if isinstance(item, dict) else ""
            if mid.startswith("models/"):  # Gemini devuelve "models/<id>"
                mid = mid[len("models/"):]
            if mid and not any(w in mid.lower() for w in _SKIP_MODEL_WORDS):
                ids.append(mid)
        return sorted(set(ids))

    probe_model = None  # algunos servicios no exponen /models: se valida con un chat minimo

    def check_key(self):
        """Valida credenciales y URL con una llamada que no consume saldo (o casi nada si no hay /models)."""
        if self.probe_model:
            status, raw, net_error = self._send(self._models_url())
            if status == 200:
                return
            if status not in (404, 405, 501, None):
                raise ApiError(self._error_text(status, raw, net_error), status)
            body = self._prepare({
                "model": self.probe_model, "max_tokens": 1,
                "system": [], "messages": [{"role": "user", "content": [{"type": "text", "text": "hi"}]}],
            })
            status, raw, net_error = self._send(self._chat_url(), body)
            if status != 200:
                raise ApiError(self._error_text(status, raw, net_error), status)
            return
        self._get_json(self._models_url())

    def create_message(self, payload):
        body = self._prepare(payload)
        attempt = 0
        while True:
            if self.cancelled:
                raise ApiError("Cancelado", None)
            status, raw, net_error = self._send(self._chat_url(), body)
            if self.cancelled:
                raise ApiError("Cancelado", None)
            if status == 200:
                try:
                    return self._parse(json.loads(raw))
                except ValueError:
                    raise ApiError("Respuesta no valida del proveedor", status)
            retryable = status in RETRY_STATUS or (status is None and net_error)
            if retryable and attempt < MAX_RETRIES:
                attempt += 1
                for _ in range(attempt * 4):
                    if self.cancelled:
                        raise ApiError("Cancelado", None)
                    time.sleep(0.5)
                continue
            raise ApiError(self._error_text(status, raw, net_error), status)


class AnthropicClient(_BaseClient):
    def _headers(self):
        return {"x-api-key": self.api_key, "anthropic-version": API_VERSION, "content-type": "application/json"}

    def _chat_url(self):
        return self.base_url + "/v1/messages"

    def _models_url(self):
        return self.base_url + "/v1/models?limit=100"

    def _prepare_stream(self, payload):
        return dict(payload, stream=True)

    def _new_parser(self):
        from .streaming import AnthropicStreamParser

        return AnthropicStreamParser()


class OpenAICompatClient(_BaseClient):
    def __init__(self, api_key, base_url, token_param="max_tokens", replay_reasoning=False, stream_usage=False, probe_model=None):
        super().__init__(api_key, base_url)
        self.probe_model = probe_model
        self.token_param = token_param
        self.replay_reasoning = replay_reasoning
        self.stream_usage = stream_usage

    def _headers(self):
        headers = {"content-type": "application/json"}
        if self.api_key:
            headers["authorization"] = "Bearer " + self.api_key
        return headers

    def _chat_url(self):
        return self.base_url + "/chat/completions"

    def _models_url(self):
        return self.base_url + "/models"

    def _prepare(self, payload):
        return to_openai_payload(payload, self.token_param, self.replay_reasoning)

    def _parse(self, data):
        return from_openai_response(data)

    def _prepare_stream(self, payload):
        body = to_openai_payload(payload, self.token_param, self.replay_reasoning)
        body["stream"] = True
        if self.stream_usage:
            body["stream_options"] = {"include_usage": True}
        return body

    def _new_parser(self):
        from .streaming import OpenAIStreamParser

        return OpenAIStreamParser()


ApiClient = AnthropicClient  # alias de la v0.1


def make_client(provider_id, api_key, base_url):
    info = PROVIDERS[provider_id]
    if not base_url:
        raise ApiError("Falta la URL base del proveedor. Configurala en Iniciar sesion.", None)
    if info["kind"] == "anthropic":
        return AnthropicClient(api_key, base_url)
    return OpenAICompatClient(
        api_key,
        base_url,
        token_param=info.get("token_param", "max_tokens"),
        replay_reasoning=info.get("replay_reasoning", False),
        stream_usage=info.get("stream_usage", False),
        probe_model=info.get("probe_model"),
    )
