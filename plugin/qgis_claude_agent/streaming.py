"""Streaming SSE para Anthropic y para chat/completions de OpenAI.

Los parsers son logica pura (se prueban sin QGIS): reciben bytes y devuelven
eventos de interfaz ("start",), ("delta", texto), ("end", texto_completo).
Al terminar, result() entrega la respuesta completa en el formato interno del
plugin, identica a la que daria la llamada sin streaming.

StreamRequest ejecuta la peticion con QgsNetworkAccessManager (asincrona, en
el hilo principal, respetando proxy y certificados de QGIS).
"""
import json

from qgis.PyQt.QtCore import QByteArray, QObject, QUrl, pyqtSignal
from qgis.PyQt.QtNetwork import QNetworkRequest
from qgis.core import QgsNetworkAccessManager

from .api import _BaseClient, _status_attr, from_openai_response


class SSEBuffer:
    def __init__(self):
        self.buf = b""

    def feed(self, data):
        self.buf = (self.buf + data).replace(b"\r\n", b"\n")
        events = []
        while b"\n\n" in self.buf:
            raw, self.buf = self.buf.split(b"\n\n", 1)
            name, lines = None, []
            for line in raw.decode("utf-8", "replace").split("\n"):
                if line.startswith(":"):
                    continue
                if line.startswith("event:"):
                    name = line[6:].strip()
                elif line.startswith("data:"):
                    lines.append(line[5:].lstrip())
            if lines:
                events.append((name, "\n".join(lines)))
        return events


def _parse_tool_args(raw):
    if not raw:
        return {}
    try:
        value = json.loads(raw)
        if not isinstance(value, dict):
            raise ValueError
        return value
    except ValueError:
        return {"__invalid_arguments__": raw[:300]}


class AnthropicStreamParser:
    def __init__(self):
        self.sse = SSEBuffer()
        self.blocks = {}
        self.stop = None
        self.usage = {}
        self.error = None

    def feed(self, data):
        ui = []
        for name, payload in self.sse.feed(data):
            try:
                d = json.loads(payload)
            except ValueError:
                continue
            kind = d.get("type") or name
            if kind == "message_start":
                self.usage.update(d.get("message", {}).get("usage", {}))
            elif kind == "content_block_start":
                cb = dict(d["content_block"])
                if cb["type"] == "text":
                    cb.setdefault("text", "")
                    ui.append(("start", ""))
                elif cb["type"] == "tool_use":
                    cb = {"type": "tool_use", "id": cb["id"], "name": cb["name"], "input": {}, "_json": ""}
                self.blocks[d["index"]] = cb
            elif kind == "content_block_delta":
                blk, delta = self.blocks.get(d["index"]), d.get("delta", {})
                if blk is None:
                    continue
                if delta.get("type") == "text_delta":
                    blk["text"] += delta["text"]
                    ui.append(("delta", delta["text"]))
                elif delta.get("type") == "input_json_delta":
                    blk["_json"] += delta.get("partial_json", "")
            elif kind == "content_block_stop":
                blk = self.blocks.get(d["index"])
                if blk is None:
                    continue
                if blk["type"] == "tool_use":
                    blk["input"] = _parse_tool_args(blk.pop("_json", ""))
                elif blk["type"] == "text":
                    ui.append(("end", blk["text"]))
            elif kind == "message_delta":
                self.stop = d.get("delta", {}).get("stop_reason") or self.stop
                self.usage.update(d.get("usage", {}))
            elif kind == "error":
                self.error = d.get("error", {}).get("message", "Error en el stream")
        return ui

    def close(self):
        return []

    def result(self):
        content = [self.blocks[i] for i in sorted(self.blocks)]
        for blk in content:
            blk.pop("_json", None)
        if not any(b["type"] in ("text", "tool_use") for b in content):
            content.append({"type": "text", "text": "(el modelo no devolvio contenido)"})
        return {"content": content, "stop_reason": self.stop or "end_turn", "usage": self.usage}


class OpenAIStreamParser:
    def __init__(self):
        self.sse = SSEBuffer()
        self.text = ""
        self.reasoning = ""
        self.calls = {}
        self.finish = None
        self.usage = {}
        self.error = None
        self._text_open = False

    def _close_text(self, ui):
        if self._text_open:
            self._text_open = False
            ui.append(("end", self.text))

    def feed(self, data):
        ui = []
        for _name, payload in self.sse.feed(data):
            if payload.strip() == "[DONE]":
                continue
            try:
                d = json.loads(payload)
            except ValueError:
                continue
            if isinstance(d, dict) and d.get("error"):
                err = d["error"]
                self.error = err.get("message", str(err)) if isinstance(err, dict) else str(err)
                continue
            if d.get("usage"):
                self.usage = d["usage"]
            for ch in (d.get("choices") or [])[:1]:
                delta = ch.get("delta") or {}
                if delta.get("reasoning_content"):
                    self.reasoning += delta["reasoning_content"]
                piece = delta.get("content")
                if piece:
                    if not self._text_open:
                        self._text_open = True
                        ui.append(("start", ""))
                    self.text += piece
                    ui.append(("delta", piece))
                for tc in delta.get("tool_calls") or []:
                    self._close_text(ui)
                    slot = self.calls.setdefault(tc.get("index", 0), {"id": None, "name": "", "args": "", "extra": {}})
                    if tc.get("id"):
                        slot["id"] = tc["id"]
                    fn = tc.get("function") or {}
                    if fn.get("name") and not slot["name"]:
                        slot["name"] = fn["name"]
                    if fn.get("arguments"):
                        slot["args"] += fn["arguments"]
                    for k, v in tc.items():
                        if k not in ("index", "id", "type", "function"):
                            slot["extra"][k] = v
                if ch.get("finish_reason"):
                    self.finish = ch["finish_reason"]
        return ui

    def close(self):
        ui = []
        self._close_text(ui)
        return ui

    def result(self):
        message = {"content": self.text or None, "reasoning_content": self.reasoning or None}
        calls = []
        for idx in sorted(self.calls):
            slot = self.calls[idx]
            call = {"type": "function", "function": {"name": slot["name"], "arguments": slot["args"] or "{}"}}
            if slot["id"]:
                call["id"] = slot["id"]
            call.update(slot["extra"])
            calls.append(call)
        if calls:
            message["tool_calls"] = calls
        return from_openai_response(
            {"choices": [{"finish_reason": self.finish, "message": message}], "usage": self.usage}
        )


def _err_code(err):
    value = getattr(err, "value", err)
    try:
        return int(value)
    except (TypeError, ValueError):
        return 0


class StreamRequest(QObject):
    ui_event = pyqtSignal(str, str)
    done = pyqtSignal(dict)
    failed = pyqtSignal(str, int)

    def __init__(self, client, payload, parent=None):
        super().__init__(parent)
        self._client = client
        self._payload = payload
        self._reply = None
        self._parser = None
        self._err_body = b""
        self._cancelled = False

    def start(self):
        url, headers, body, parser = self._client.stream_spec(self._payload)
        self._parser = parser
        rq = QNetworkRequest(QUrl(url))
        for name, value in headers.items():
            rq.setRawHeader(name.encode("utf-8"), value.encode("utf-8"))
        rq.setRawHeader(b"accept", b"text/event-stream")
        try:
            rq.setTransferTimeout(120000)
        except AttributeError:
            pass
        data = QByteArray(json.dumps(body, ensure_ascii=False).encode("utf-8"))
        self._reply = QgsNetworkAccessManager.instance().post(rq, data)
        self._reply.readyRead.connect(self._on_ready)
        self._reply.finished.connect(self._on_finished)

    def cancel(self):
        self._cancelled = True
        if self._reply is not None:
            try:
                self._reply.abort()
            except Exception:
                pass

    def _status(self):
        status = self._reply.attribute(_status_attr())
        return int(status) if status is not None else None

    def _consume(self, data):
        for kind, text in self._parser.feed(data):
            self.ui_event.emit(kind, text)

    def _on_ready(self):
        if self._cancelled:
            return
        data = bytes(self._reply.readAll())
        status = self._status()
        if status is not None and status != 200:
            self._err_body += data
        else:
            self._consume(data)

    def _on_finished(self):
        reply = self._reply
        if self._cancelled:
            reply.deleteLater()
            return
        rest = bytes(reply.readAll())
        status = self._status()
        net_err = _err_code(reply.error())
        text = reply.errorString()
        reply.deleteLater()
        if status is not None and status != 200:
            raw = (self._err_body + rest).decode("utf-8", "replace")
            self.failed.emit(_BaseClient._error_text(status, raw, text), status)
            return
        if net_err and status is None:
            self.failed.emit(text or "Error de red", 0)
            return
        self._consume(rest)
        for kind, payload in self._parser.close():
            self.ui_event.emit(kind, payload)
        if self._parser.error:
            self.failed.emit(self._parser.error, 0)
        elif net_err:
            self.failed.emit(f"Conexion interrumpida: {text}", 0)
        else:
            self.done.emit(self._parser.result())
