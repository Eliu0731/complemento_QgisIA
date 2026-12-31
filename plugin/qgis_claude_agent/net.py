"""Peticiones HTTP asincronas para las herramientas de datos (descargas, APIs, STAC).

HttpJob usa QgsNetworkAccessManager (respeta proxy, certificados y autenticacion de QGIS),
no bloquea la interfaz, limita el tamano, escribe a disco por trozos, informa del progreso
y valida cada redireccion con la politica de anfitriones antes de seguirla.
"""
import os

from qgis.PyQt.QtCore import QByteArray, QObject, QUrl, pyqtSignal
from qgis.PyQt.QtNetwork import QNetworkRequest
from qgis.core import QgsNetworkAccessManager

from .api import _status_attr
from .streaming import _err_code

MAX_REDIRECTS = 5
DEFAULT_TIMEOUT_MS = 60000


def _manual_redirect():
    pol = getattr(QNetworkRequest, "RedirectPolicy", QNetworkRequest)
    return getattr(pol, "ManualRedirectPolicy", None)


def _redirect_attr():
    attr = getattr(QNetworkRequest, "Attribute", QNetworkRequest)
    return getattr(attr, "RedirectionTargetAttribute", None)


def _policy_attr():
    attr = getattr(QNetworkRequest, "Attribute", QNetworkRequest)
    return getattr(attr, "RedirectPolicyAttribute", None)


class HttpResult:
    def __init__(self, url, status=0, content_type="", body=b"", path=None, size=0, error="", truncated=False, headers=None):
        self.url, self.status, self.content_type = url, status, content_type
        self.headers = headers or {}      # solo cabeceras utiles (X-Has-More de MapLark, Content-Range y Last-Modified)
        self.body, self.path, self.size = body, path, size
        self.error, self.truncated = error, truncated

    @property
    def ok(self):
        return not self.error and 200 <= self.status < 300

    def text(self):
        return self.body.decode("utf-8", "replace")


class HttpJob(QObject):
    """Una peticion GET/POST. Conectar `done(HttpResult)`; opcional `progress(float 0..100)`."""

    done = pyqtSignal(object)
    progress = pyqtSignal(float)

    def __init__(self, url, method="GET", headers=None, body=None, max_bytes=5_000_000, to_file=None, url_check=None, timeout_ms=DEFAULT_TIMEOUT_MS, auth_hosts=None, parent=None):
        super().__init__(parent)
        self.url = url
        self.method = method.upper()
        self.headers = dict(headers or {})
        self.body = body
        self.max_bytes = int(max_bytes)
        self.to_file = to_file
        self.url_check = url_check          # callable(url) -> (ok: bool, reason: str)
        self.auth_hosts = tuple(h.lower() for h in (auth_hosts or ()))   # dominios a los que SI se reenvian credenciales en redirecciones
        self.timeout_ms = timeout_ms
        self._reply = None
        self._buf = bytearray()
        self._fh = None
        self._size = 0
        self._hops = 0
        self._cancelled = False
        self._finished = False
        self._over = False

    # ------------------------------------------------------------ control
    def start(self):
        self._open(self.url)

    def cancel(self):
        self._cancelled = True
        if self._reply is not None:
            try:
                self._reply.abort()
            except Exception:
                pass
        self._cleanup_file(remove=True)

    def _open(self, url):
        rq = QNetworkRequest(QUrl(url))
        rq.setRawHeader(b"User-Agent", b"QGIS-Claude-Agent/0.4")
        for name, value in self.headers.items():
            rq.setRawHeader(name.encode("utf-8"), str(value).encode("utf-8"))
        try:
            rq.setTransferTimeout(self.timeout_ms)
        except AttributeError:
            pass
        pol, attr = _manual_redirect(), _policy_attr()
        if pol is not None and attr is not None:
            rq.setAttribute(attr, pol)
        nam = QgsNetworkAccessManager.instance()
        if self.method == "POST":
            self._reply = nam.post(rq, QByteArray(self.body or b""))
        else:
            self._reply = nam.get(rq)
        self._reply.readyRead.connect(self._on_ready)
        self._reply.finished.connect(self._on_finished)
        try:
            self._reply.downloadProgress.connect(self._on_progress)
        except AttributeError:
            pass

    # ------------------------------------------------------------- eventos
    def _status(self):
        status = self._reply.attribute(_status_attr())
        return int(status) if status is not None else 0

    def _on_progress(self, got, total):
        if total and total > 0:
            self.progress.emit(min(100.0, 100.0 * got / total))

    def _on_ready(self):
        if self._cancelled or self._over:
            return
        status = self._status()
        data = bytes(self._reply.readAll())
        if 300 <= status < 400:
            return
        self._size += len(data)
        if self.to_file and 200 <= status < 300:
            if self._fh is None:
                os.makedirs(os.path.dirname(self.to_file) or ".", exist_ok=True)
                self._fh = open(self.to_file, "wb")
            self._fh.write(data)
        else:
            self._buf += data
        if self._size > self.max_bytes:
            self._over = True
            try:
                self._reply.abort()
            except Exception:
                pass

    def _redirect_target(self):
        attr = _redirect_attr()
        target = self._reply.attribute(attr) if attr is not None else None
        if target is None or (hasattr(target, "isEmpty") and target.isEmpty()):
            loc = bytes(self._reply.rawHeader(b"Location")).decode("utf-8", "ignore")
            return QUrl(self._reply.url()).resolved(QUrl(loc)).toString() if loc else None
        return QUrl(self._reply.url()).resolved(target).toString()

    def _on_finished(self):
        if self._finished:
            return
        reply = self._reply
        if self._cancelled:
            reply.deleteLater()
            return
        status = self._status()
        # redireccion manual con validacion de cada salto
        if 300 <= status < 400 and status != 304:
            target = self._redirect_target()
            reply.deleteLater()
            if not target:
                return self._finish(HttpResult(self.url, status, error="Redireccion sin destino."))
            self._hops += 1
            if self._hops > MAX_REDIRECTS:
                return self._finish(HttpResult(self.url, status, error="Demasiadas redirecciones."))
            if self.url_check is not None:
                ok, reason = self.url_check(target)
                if not ok:
                    return self._finish(HttpResult(target, status, error=f"Redireccion bloqueada hacia {target}: {reason}"))
            if not target.startswith(("http://", "https://")):
                return self._finish(HttpResult(target, status, error="Redireccion a un esquema no permitido."))
            from urllib.parse import urlparse

            new_host = (urlparse(target).hostname or "").lower()
            if new_host != (urlparse(self.url).hostname or "").lower() and not any(new_host == h or new_host.endswith("." + h) for h in self.auth_hosts):
                self.headers = {k: v for k, v in self.headers.items() if k.lower() not in ("authorization", "x-api-key", "cookie", "private-token")}
            self.url = target
            self._buf = bytearray()
            return self._open(target)
        rest = bytes(reply.readAll())
        if rest:
            self._reply_data_tail(rest, status)
        ctype = bytes(reply.rawHeader(b"Content-Type")).decode("utf-8", "ignore")
        xh = {}
        for name in ("X-Returned", "X-Has-More", "X-Query-Hint", "Content-Range", "Last-Modified"):
            val = bytes(reply.rawHeader(name.encode("ascii"))).decode("utf-8", "ignore")
            if val:
                xh[name.lower()] = val
        err_text = reply.errorString()
        has_err = _err_code(reply.error()) != 0
        url = self.url
        reply.deleteLater()
        self._cleanup_file(remove=False)
        if self._over:
            self._cleanup_file(remove=True)
            if self.to_file and os.path.exists(self.to_file):
                os.remove(self.to_file)
            return self._finish(HttpResult(url, status, ctype, error=f"La respuesta supera el limite de {self.max_bytes // 1_000_000} MB.", truncated=True))
        if status == 0 and has_err:
            return self._finish(HttpResult(url, 0, ctype, error=err_text or "Error de red"))
        body = bytes(self._buf)
        path = self.to_file if (self.to_file and 200 <= status < 300 and os.path.exists(self.to_file)) else None
        error = "" if 200 <= status < 300 else f"HTTP {status}: {(body[:300].decode('utf-8', 'replace') or err_text).strip()}"
        self._finish(HttpResult(url, status, ctype, body=body if not path else b"", path=path, size=self._size, error=error, headers=xh))

    def _reply_data_tail(self, data, status):
        self._size += len(data)
        if self.to_file and 200 <= status < 300:
            if self._fh is None:
                os.makedirs(os.path.dirname(self.to_file) or ".", exist_ok=True)
                self._fh = open(self.to_file, "wb")
            self._fh.write(data)
        else:
            self._buf += data
        if self._size > self.max_bytes:
            self._over = True

    def _cleanup_file(self, remove):
        if self._fh is not None:
            try:
                self._fh.close()
            except Exception:
                pass
            self._fh = None
        if remove and self.to_file and os.path.exists(self.to_file):
            try:
                os.remove(self.to_file)
            except OSError:
                pass

    def _finish(self, result):
        if self._finished:
            return
        self._finished = True
        self.done.emit(result)
