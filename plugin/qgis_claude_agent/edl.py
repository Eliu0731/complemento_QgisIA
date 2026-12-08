# -*- coding: utf-8 -*-
"""Inicio de sesion en NASA Earthdata Login (EDL), necesario para descargar productos de ASF DAAC.

Diseno de seguridad:
- La contrasena la escribe el usuario en un dialogo propio del plugin: NUNCA pasa por el modelo, el
  historial de la conversacion, el registro de acciones ni los resultados de las herramientas.
- Solo se usa una vez, por HTTPS, para pedir a Earthdata Login un token de usuario
  (POST /api/users/find_or_create_token con cabecera Basic). La contrasena no se guarda.
- Se guarda unicamente el token (revocable desde el perfil de Earthdata), cifrado en el gestor de
  autenticacion de QGIS si el usuario lo permite. El token solo se envia a los anfitriones de ASF.
"""
import base64
import json

from . import net, settings

EDL_HOST = "urs.earthdata.nasa.gov"
EDL_TOKEN_URL = f"https://{EDL_HOST}/api/users/find_or_create_token"
SOURCE_ID = "asf"


class EdlError(Exception):
    pass


def basic_header(user, password):
    raw = f"{user}:{password}".encode("utf-8")
    return "Basic " + base64.b64encode(raw).decode("ascii")


def redact(text, *secrets):
    text = str(text or "")
    for secret in secrets:
        if secret:
            text = text.replace(secret, "***")
    return text


def parse_token_response(text):
    """Devuelve (token, caducidad) de la respuesta de Earthdata Login o lanza EdlError."""
    try:
        data = json.loads(text)
    except (TypeError, ValueError):
        raise EdlError("Respuesta inesperada de Earthdata Login.")
    if not isinstance(data, dict):
        raise EdlError("Respuesta inesperada de Earthdata Login.")
    token = data.get("access_token") or data.get("token")
    if not token or not isinstance(token, str):
        detail = data.get("error_description") or data.get("error") or "sin detalle"
        raise EdlError(f"Earthdata Login no devolvio un token ({detail}).")
    return token, str(data.get("expiration_date") or "")


def explain_http_error(status, body_text):
    if status == 401:
        return "Usuario o contrasena incorrectos (o la cuenta de Earthdata no esta activada)."
    if status == 403:
        return "Earthdata Login rechazo la peticion (403): puede que la cuenta ya tenga el maximo de tokens (2). Borra uno en tu perfil de Earthdata (urs.earthdata.nasa.gov > Generate Token)."
    if status == 429:
        return "Demasiados intentos: espera unos minutos."
    return f"Earthdata Login respondio HTTP {status}."


def login(user, password, persist, callback, url_check=None):
    """Pide un token a Earthdata Login. callback(ok: bool, mensaje: str) se llama al terminar.

    Devuelve el HttpJob (el llamador debe mantener una referencia hasta que termine)."""
    user = (user or "").strip()
    if not user or not password:
        callback(False, "Indica usuario y contrasena.")
        return None
    job = net.HttpJob(
        EDL_TOKEN_URL,
        method="POST",
        headers={"Authorization": basic_header(user, password), "Accept": "application/json"},
        body=b"",
        max_bytes=200_000,
        url_check=url_check,
        timeout_ms=30000,
    )

    def done(res):
        try:
            if not res.ok:
                if res.status:
                    return callback(False, explain_http_error(res.status, res.error))
                return callback(False, redact(res.error, password, user))
            token, expiry = parse_token_response(res.text())
        except EdlError as exc:
            return callback(False, redact(str(exc), password))
        settings.set_source_token(SOURCE_ID, token, bool(persist))
        settings.set_option("edl_user", user)
        settings.set_option("edl_expiry", expiry)
        callback(True, f"Sesion iniciada como {user}" + (f" (el token caduca el {expiry})." if expiry else "."))

    job.done.connect(done)
    job.start()
    return job


def status():
    """(hay_token, usuario, caducidad) sin exponer el token."""
    s = settings._s()
    return (
        bool(settings.get_source_token(SOURCE_ID)),
        s.value(settings.PREFIX + "edl_user", "", type=str),
        s.value(settings.PREFIX + "edl_expiry", "", type=str),
    )


def logout():
    settings.clear_source_token(SOURCE_ID)
    settings.set_option("edl_user", "")
    settings.set_option("edl_expiry", "")
