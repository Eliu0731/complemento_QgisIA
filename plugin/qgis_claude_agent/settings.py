"""Ajustes por proveedor: clave, modelo, URL base y lista de modelos.

Las claves se guardan en el perfil de QGIS (QgsSettings) solo si el usuario lo
pide; si no, viven unicamente en memoria durante la sesion. Tambien se acepta
la variable de entorno propia de cada proveedor (ANTHROPIC_API_KEY,
DEEPSEEK_API_KEY, ...).
"""
import os

from qgis.core import QgsApplication, QgsAuthMethodConfig, QgsSettings

from .providers import DEFAULT_PROVIDER, PROVIDERS

PREFIX = "qgis_claude_agent/"

_session_keys = {}


def _s():
    return QgsSettings()


# ------------------------------------------------------------- proveedor
def get_provider():
    pid = _s().value(PREFIX + "provider", DEFAULT_PROVIDER, type=str)
    return pid if pid in PROVIDERS else DEFAULT_PROVIDER


def set_provider(pid):
    _s().setValue(PREFIX + "provider", pid)


# ----------------------------------------------------------------- claves
# Almacenamiento: gestor de autenticacion de QGIS (cifrado con la contrasena
# maestra) > QgsSettings en claro (solo si el gestor no esta disponible) > memoria.
def _unpack(result, fallback):
    """SIP puede devolver (ok, objeto) o solo ok segun la version de QGIS."""
    if isinstance(result, tuple):
        return bool(result[0]), (result[1] if len(result) > 1 else fallback)
    return bool(result), fallback


def _load_encrypted(pid):
    cfg_id = _s().value(f"{PREFIX}authcfg/{pid}", "", type=str)
    if not cfg_id:
        return ""
    try:
        manager = QgsApplication.authManager()
        if not manager.setMasterPassword(True):
            return ""
        ok, cfg = _unpack(manager.loadAuthenticationConfig(cfg_id, QgsAuthMethodConfig(), True), None)
        return cfg.config("password") if ok and cfg is not None else ""
    except Exception:
        return ""


def _store_encrypted(pid, key):
    try:
        manager = QgsApplication.authManager()
        if not manager.setMasterPassword(True):
            return False
        cfg = QgsAuthMethodConfig("Basic")
        cfg.setName(f"Claude Agent - {pid}")
        cfg.setConfig("username", "apikey")
        cfg.setConfig("password", key)
        old = _s().value(f"{PREFIX}authcfg/{pid}", "", type=str)
        if old:
            cfg.setId(old)
            if manager.updateAuthenticationConfig(cfg):
                return True
        ok, cfg = _unpack(manager.storeAuthenticationConfig(cfg), cfg)
        if ok and cfg.id():
            _s().setValue(f"{PREFIX}authcfg/{pid}", cfg.id())
            return True
    except Exception:
        pass
    return False


def get_api_key(pid=None):
    pid = pid or get_provider()
    if _session_keys.get(pid):
        return _session_keys[pid]
    key = _load_encrypted(pid)
    if not key:
        key = _s().value(f"{PREFIX}api_key/{pid}", "", type=str)  # clave en claro (v0.2 o sin gestor)
    if not key and pid == "anthropic":
        key = _s().value(PREFIX + "api_key", "", type=str)  # clave guardada por la v0.1
    if key:
        _session_keys[pid] = key
        return key
    env = PROVIDERS[pid].get("env")
    return os.environ.get(env, "") if env else ""


def set_api_key(pid, key, persist):
    """Guarda la clave. Devuelve 'encrypted', 'plain' o 'session' segun donde quedo."""
    _session_keys[pid] = key
    _s().remove(f"{PREFIX}api_key/{pid}")
    if not persist:
        return "session"
    if _store_encrypted(pid, key):
        return "encrypted"
    _s().setValue(f"{PREFIX}api_key/{pid}", key)
    return "plain"


def clear_api_key(pid):
    _session_keys.pop(pid, None)
    cfg_id = _s().value(f"{PREFIX}authcfg/{pid}", "", type=str)
    if cfg_id:
        try:
            QgsApplication.authManager().removeAuthenticationConfig(cfg_id)
        except Exception:
            pass
        _s().remove(f"{PREFIX}authcfg/{pid}")
    _s().remove(f"{PREFIX}api_key/{pid}")
    if pid == "anthropic":
        _s().remove(PREFIX + "api_key")


def mask_key(key):
    if not key:
        return ""
    return key[:7] + "..." + key[-4:] if len(key) > 14 else "***"


# -------------------------------------------------------------- URL base
def get_base_url(pid=None):
    pid = pid or get_provider()
    override = _s().value(f"{PREFIX}base_url/{pid}", "", type=str)
    return (override or PROVIDERS[pid]["base_url"]).rstrip("/")


def set_base_url(pid, url):
    _s().setValue(f"{PREFIX}base_url/{pid}", (url or "").strip())


# ---------------------------------------------------------------- modelos
def get_models(pid=None):
    pid = pid or get_provider()
    cached = _s().value(f"{PREFIX}models/{pid}", "", type=str)
    models = [m for m in cached.split("\n") if m] if cached else list(PROVIDERS[pid]["models"])
    chosen = get_model(pid)
    if chosen and chosen not in models:
        models.insert(0, chosen)
    return models


def set_models(pid, models):
    _s().setValue(f"{PREFIX}models/{pid}", "\n".join(models))


def get_model(pid=None):
    pid = pid or get_provider()
    saved = _s().value(f"{PREFIX}model/{pid}", "", type=str)
    if not saved and pid == "anthropic":
        saved = _s().value(PREFIX + "model", "", type=str)  # ajuste de la v0.1
    if saved:
        return saved
    defaults = PROVIDERS[pid]["models"]
    return defaults[0] if defaults else ""


def set_model(pid, model):
    _s().setValue(f"{PREFIX}model/{pid}", (model or "").strip())


# ---------------------------------------------------------- confirmacion
def confirm_processing():
    return _s().value(PREFIX + "confirm_processing", True, type=bool)


def set_confirm_processing(value):
    _s().setValue(PREFIX + "confirm_processing", bool(value))


# ----------------------------------------------------- opciones de la v0.3
def _bool(name, default):
    return _s().value(PREFIX + name, default, type=bool)


def _set(name, value):
    _s().setValue(PREFIX + name, value)


def streaming():
    return _bool("streaming", True)


def background_processing():
    return _bool("background_processing", True)


def read_only():
    return _bool("read_only", False)


def compact_threshold():
    """Tokens de prompt a partir de los cuales se compacta el historial (0 = nunca)."""
    return int(_s().value(PREFIX + "compact_threshold", 40000, type=int))


def get_price(pid, model):
    """(USD/millon entrada, USD/millon salida). 0 = sin tarifa."""
    key = f"{PREFIX}price/{pid}/{model.replace('/', '_')}"
    return (
        float(_s().value(key + "/in", 0.0, type=float)),
        float(_s().value(key + "/out", 0.0, type=float)),
    )


def set_price(pid, model, price_in, price_out):
    key = f"{PREFIX}price/{pid}/{model.replace('/', '_')}"
    _s().setValue(key + "/in", float(price_in))
    _s().setValue(key + "/out", float(price_out))


def budget_usd():
    return float(_s().value(PREFIX + "budget_usd", 0.0, type=float))


def budget_tokens():
    return int(_s().value(PREFIX + "budget_tokens", 0, type=int))


def set_option(name, value):
    """Guarda una opcion simple (streaming, read_only, budget_usd, ...)."""
    _set(name, value)


# ------------------------------------------------------------- capacidades
def vision_override(pid, model):
    """None = decidir por heuristica; True/False = forzado por el usuario para ese modelo."""
    raw = _s().value(f"{PREFIX}vision/{pid}/{model.replace('/', '_')}", "", type=str)
    return {"yes": True, "no": False}.get(raw)


def set_vision_override(pid, model, value):
    key = f"{PREFIX}vision/{pid}/{model.replace('/', '_')}"
    if value is None:
        _s().remove(key)
    else:
        _s().setValue(key, "yes" if value else "no")


def keep_image_turns():
    """Cuantos turnos recientes conservan sus imagenes en el historial (las anteriores se sustituyen por un aviso)."""
    return int(_s().value(PREFIX + "keep_image_turns", 3, type=int))


# ------------------------------------------------- acceso a datos en la red
def network_tools_enabled():
    return _bool("network_tools", True)


def drive_folder():
    """ID de la carpeta de Google Drive fijada por el usuario ('' si no hay). No va en el codigo ni en el repositorio."""
    return _s().value(PREFIX + "drive_folder", "", type=str)


def set_drive_folder(folder_id):
    _s().setValue(PREFIX + "drive_folder", folder_id or "")


def ee_project():
    """Id del proyecto de Google Cloud para Earth Engine (no es un secreto)."""
    return str(_s().value(PREFIX + "ee_project", "", type=str)).strip()


def set_ee_project(value):
    _s().setValue(PREFIX + "ee_project", str(value or "").strip())


def max_download_mb():
    return int(_s().value(PREFIX + "max_download_mb", 300, type=int))


def get_allowed_hosts():
    """Anfitriones aprobados por el usuario ademas de los del catalogo."""
    raw = _s().value(PREFIX + "allowed_hosts", "", type=str)
    return sorted({h.strip().lower() for h in raw.split(",") if h.strip()})


def add_allowed_host(host):
    hosts = set(get_allowed_hosts())
    hosts.add(host.strip().lower())
    _s().setValue(PREFIX + "allowed_hosts", ",".join(sorted(hosts)))


def set_allowed_hosts(hosts):
    _s().setValue(PREFIX + "allowed_hosts", ",".join(sorted({h.strip().lower() for h in hosts if h.strip()})))


def get_source_token(source_id):
    """Token/clave de una fuente de datos del catalogo (cifrado en el gestor de autenticacion de QGIS si se guardo)."""
    pid = "src_" + source_id
    if _session_keys.get(pid):
        return _session_keys[pid]
    key = _load_encrypted(pid) or _s().value(f"{PREFIX}api_key/{pid}", "", type=str)
    if key:
        _session_keys[pid] = key
        return key
    return os.environ.get("QGIS_CLAUDE_TOKEN_" + source_id.upper(), "")


def set_source_token(source_id, token, persist):
    return set_api_key("src_" + source_id, token, persist)


def clear_source_token(source_id):
    clear_api_key("src_" + source_id)
