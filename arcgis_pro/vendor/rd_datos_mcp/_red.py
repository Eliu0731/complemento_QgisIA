"""Descargas con urllib: solo https, anfitriones permitidos (tambien en cada redireccion), tope de tamano, sin credenciales."""
import urllib.error
import urllib.request

from ._nucleo import USER_AGENT, geodata


class RedError(Exception):
    pass


def _permitido(url, hosts):
    dec = geodata.check_url(url, hosts)
    if dec.kind != "ok":
        raise RedError("URL bloqueada (%s): %s" % (dec.reason, url))


class _Redireccion(urllib.request.HTTPRedirectHandler):
    def __init__(self, hosts):
        self.hosts = hosts

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        _permitido(newurl, self.hosts)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def pedir(url, hosts, max_mb=50, timeout=120, headers=None, cuerpo=None, a_archivo=None):
    """GET (o POST si hay cuerpo). Devuelve bytes, o la ruta si se pidio a_archivo. Corta si supera max_mb."""
    _permitido(url, hosts)
    cab = {"User-Agent": USER_AGENT, "Accept": "*/*"}
    cab.update(headers or {})
    req = urllib.request.Request(url, data=cuerpo, headers=cab, method="POST" if cuerpo is not None else "GET")
    opener = urllib.request.build_opener(_Redireccion(hosts))
    tope = int(max_mb * 1_000_000)
    try:
        with opener.open(req, timeout=timeout) as resp:
            largo = resp.headers.get("Content-Length")
            if largo and int(largo) > tope:
                raise RedError("El archivo pesa %.1f MB y el limite es %d MB." % (int(largo) / 1e6, max_mb))
            total = 0
            partes = []
            fh = open(a_archivo, "wb") if a_archivo else None
            try:
                while True:
                    trozo = resp.read(1 << 16)
                    if not trozo:
                        break
                    total += len(trozo)
                    if total > tope:
                        raise RedError("La descarga supera el limite de %d MB." % max_mb)
                    (fh.write if fh else partes.append)(trozo)
            finally:
                if fh:
                    fh.close()
    except urllib.error.HTTPError as exc:
        raise RedError("El servidor respondio HTTP %s en %s" % (exc.code, url))
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        raise RedError("No se pudo conectar con %s: %s" % (url, getattr(exc, "reason", exc)))
    return a_archivo if a_archivo else b"".join(partes)
