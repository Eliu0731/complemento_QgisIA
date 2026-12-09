# -*- coding: utf-8 -*-
"""Georreferenciacion de mapas escaneados y fotos aereas con puntos de control (GCP).

El usuario aporta pares (pixel -> coordenada). Este modulo:
  - interpreta las coordenadas (decimales, grados-minutos-segundos, hemisferios N/S/E/O),
  - ajusta la transformacion (similitud, afin, polinomial 2/3 o thin-plate spline),
  - mide la calidad (residuo por punto, RMSE y validacion cruzada "dejar uno fuera"),
  - avisa de problemas habituales (pocos puntos, mala distribucion, coordenadas invertidas, puntos sospechosos),
  - escribe un GeoTIFF nuevo con GDAL (inyectado, para poder probarlo sin QGIS).

Convencion de pixel: origen en la esquina superior izquierda de la imagen, x hacia la derecha e y hacia abajo,
en pixeles (admite decimales). El ajuste se hace siempre en un CRS proyectado (metros): si el usuario da latitud/longitud,
el manejador las pasa antes a UTM. El original nunca se modifica.
"""
import math
import re

import numpy as np


class GeorefError(Exception):
    """Error esperado: se devuelve al usuario/modelo con un mensaje util."""


# nombre: (minimo de puntos, descripcion)
METHODS = {
    "helmert": (2, "similitud (escala uniforme + giro + traslacion; no deforma): ideal para fotos aereas verticales y escaneos limpios"),
    "afin": (3, "afin (escala X/Y, giro y cizalla): el estandar para mapas escaneados"),
    "poly2": (6, "polinomial de 2.o orden: corrige deformacion suave del papel o de la lente"),
    "poly3": (10, "polinomial de 3.er orden: solo con muchos puntos bien repartidos; extrapola mal fuera de ellos"),
    "tps": (3, "thin-plate spline: pasa EXACTAMENTE por los puntos; util para mapas antiguos muy deformados, pero oculta errores de los puntos"),
}
ALIASES = {
    "similitud": "helmert", "conforme": "helmert", "helmert": "helmert", "rst": "helmert",
    "afin": "afin", "affine": "afin", "lineal": "afin", "poly1": "afin", "polinomial1": "afin",
    "poly2": "poly2", "polinomial2": "poly2", "cuadratico": "poly2", "poly3": "poly3", "polinomial3": "poly3", "cubico": "poly3",
    "tps": "tps", "spline": "tps", "thin_plate_spline": "tps", "thin-plate": "tps",
    "auto": "auto", "automatico": "auto", "": "auto",
}
AUTO_ORDER = ("helmert", "afin", "poly2", "poly3")
MAX_PIXELS = 400_000_000
MAX_GCPS = 500
AUTO_MIN_GAIN_M = 1e-3     # "auto" solo cambia a un metodo mas complejo si mejora la validacion cruzada al menos 1 mm


# ============================================================ coordenadas
_NUM = re.compile(r"\d+(?:[.,]\d+)?")
_MARKS = re.compile(r"[°º˚'’′\"”″]|(?<=\d)\s*[dms](?=\s|\d|$)", re.I)


def parse_coord(value, axis=None):
    """Convierte un numero o texto en grados decimales / metros.

    Admite 18.2083, "18,2083", "-70.5", "18°12'30\"N", "70d12m30sW", "18.2 N", "O 70.5" y "312 450,5" (miles con separador).
    Hemisferios: N, S, E, W, O (oeste), en mayuscula. axis 'lat' o 'lon' (opcional) valida el rango y el hemisferio."""
    if isinstance(value, bool):
        raise GeorefError("Coordenada no valida: %r" % (value,))
    if isinstance(value, (int, float, np.integer, np.floating)):
        v = float(value)
        if not math.isfinite(v):
            raise GeorefError("Coordenada no finita.")
        return _check_axis(v, axis)
    if not isinstance(value, str):
        raise GeorefError("Coordenada no valida: %r" % (value,))
    s = value.strip().replace("\u00a0", " ")
    if not s:
        raise GeorefError("Coordenada vacia.")
    hemi = None
    m = re.match(r"^([NSEWO])\s*(?=[\d.,+-])(.*)$", s)
    if m:
        hemi, s = m.group(1), m.group(2).strip()
    else:
        m = re.match(r"^(.*?)\s*([NSEWO])$", s)
        if m and m.group(1).strip():
            s, hemi = m.group(1).strip(), m.group(2)
    neg = False
    if s.startswith("-"):
        neg, s = True, s[1:].strip()
    elif s.startswith("+"):
        s = s[1:].strip()
    if _MARKS.search(s):
        nums = _NUM.findall(s)
        if not 1 <= len(nums) <= 3:
            raise GeorefError("No entiendo la coordenada %r (usa 18.2083 o 18°12'30\"N)." % value)
        parts = [float(n.replace(",", ".")) for n in nums]
        if (len(parts) > 1 and parts[1] >= 60) or (len(parts) > 2 and parts[2] >= 60):
            raise GeorefError("Minutos o segundos fuera de rango en %r." % value)
        v = parts[0] + (parts[1] / 60.0 if len(parts) > 1 else 0.0) + (parts[2] / 3600.0 if len(parts) > 2 else 0.0)
    else:
        if re.fullmatch(r"\d+(?:\.\d+)?", s):
            t = s
        elif re.fullmatch(r"\d+,\d+", s):
            if re.fullmatch(r"\d{1,3},\d{3}", s):
                raise GeorefError("La coordenada %r es ambigua (¿decimal o miles?): escribela sin separador de miles, p. ej. 312450 o 18.208." % value)
            t = s.replace(",", ".")
        elif re.fullmatch(r"\d{1,3}(?:,\d{3})+(?:\.\d+)?", s):
            t = s.replace(",", "")
        elif re.fullmatch(r"\d{1,3}(?:\.\d{3})+,\d+", s):
            t = s.replace(".", "").replace(",", ".")
        elif re.fullmatch(r"\d{1,3}(?: \d{3})+(?:[.,]\d+)?", s):
            t = s.replace(" ", "").replace(",", ".")
        else:
            raise GeorefError("No entiendo la coordenada %r (usa 18.2083, 18,2083 o 18°12'30\"N)." % value)
        v = float(t)
    if hemi in ("S", "W", "O") or neg:
        v = -abs(v)
    if (hemi in ("N", "S") and axis == "lon") or (hemi in ("E", "W", "O") and axis == "lat"):
        raise GeorefError("El hemisferio %s no corresponde a %s en %r." % (hemi, "una longitud" if axis == "lon" else "una latitud", value))
    return _check_axis(v, axis)


def _check_axis(v, axis):
    if axis == "lat" and abs(v) > 90:
        raise GeorefError("Latitud fuera de rango (%s): debe estar entre -90 y 90. ¿Intercambiaste latitud y longitud?" % v)
    if axis == "lon" and abs(v) > 180:
        raise GeorefError("Longitud fuera de rango (%s): debe estar entre -180 y 180." % v)
    return v


_PX = ("px", "col", "columna", "x_px", "pixel_x", "c")
_PY = ("py", "row", "fila", "linea", "y_px", "pixel_y", "r")


def _pick(d, keys):
    for k in keys:
        if k in d and d[k] is not None:
            return d[k]
    return None


def normalize_gcps(items, width=None, height=None):
    """Valida la lista de puntos. Cada punto: {px, py, x, y} o {px, py, lon, lat} (opcional 'nombre'), o [px, py, x, y].

    Devuelve (lista, geografico): geografico=True si se usaron lon/lat (CRS por defecto EPSG:4326)."""
    if not isinstance(items, (list, tuple)) or not items:
        raise GeorefError("Indica 'gcps': una lista de puntos de control {px, py, x, y} (o {px, py, lon, lat}).")
    if len(items) > MAX_GCPS:
        raise GeorefError("Demasiados puntos de control (maximo %d)." % MAX_GCPS)
    out, geo_flags = [], []
    for i, it in enumerate(items, 1):
        name = "P%d" % i
        if isinstance(it, (list, tuple)):
            if len(it) != 4:
                raise GeorefError("El punto %d debe tener 4 valores [px, py, x, y]." % i)
            px, py, x, y = it
            geo = False
        elif isinstance(it, dict):
            name = str(it.get("nombre") or it.get("name") or name)[:40]
            px, py = _pick(it, _PX), _pick(it, _PY)
            lon, lat = _pick(it, ("lon", "lng", "longitud", "longitude")), _pick(it, ("lat", "latitud", "latitude"))
            x, y = _pick(it, ("x", "este", "e", "easting")), _pick(it, ("y", "norte", "n", "northing"))
            geo = lon is not None and lat is not None
            if geo:
                x, y = lon, lat
            elif x is None or y is None:
                raise GeorefError("El punto %s necesita (x, y) o (lon, lat)." % name)
            if px is None or py is None:
                raise GeorefError("El punto %s necesita sus pixeles px y py (origen arriba a la izquierda)." % name)
        else:
            raise GeorefError("El punto %d no es un objeto {px, py, x, y}." % i)
        try:
            px, py = float(px), float(py)
        except (TypeError, ValueError):
            raise GeorefError("px y py de %s deben ser numeros (pixeles)." % name)
        if not (math.isfinite(px) and math.isfinite(py)):
            raise GeorefError("px y py de %s no son finitos." % name)
        if width and height and not (-1 <= px <= width + 1 and -1 <= py <= height + 1):
            raise GeorefError("El punto %s (px=%g, py=%g) cae fuera de la imagen (%d x %d px). Los pixeles cuentan desde la esquina superior izquierda." % (name, px, py, width, height))
        try:
            xv = parse_coord(x, "lon" if geo else None)
            yv = parse_coord(y, "lat" if geo else None)
        except GeorefError as exc:
            raise GeorefError("Punto %s: %s" % (name, exc))
        out.append({"nombre": name, "px": px, "py": py, "x": xv, "y": yv})
        geo_flags.append(geo)
    if any(geo_flags) and not all(geo_flags):
        raise GeorefError("No mezcles puntos con lon/lat y con x/y: usa el mismo tipo en todos.")
    for a in range(len(out)):
        for b in range(a + 1, len(out)):
            if abs(out[a]["px"] - out[b]["px"]) < 1e-9 and abs(out[a]["py"] - out[b]["py"]) < 1e-9:
                raise GeorefError("Los puntos %s y %s tienen el mismo pixel." % (out[a]["nombre"], out[b]["nombre"]))
            if abs(out[a]["x"] - out[b]["x"]) < 1e-12 and abs(out[a]["y"] - out[b]["y"]) < 1e-12:
                raise GeorefError("Los puntos %s y %s tienen las mismas coordenadas." % (out[a]["nombre"], out[b]["nombre"]))
    return out, all(geo_flags)


def utm_epsg(lon, lat):
    """EPSG de la zona UTM (WGS84) que contiene el punto."""
    zone = int((lon + 180.0) // 6.0) % 60 + 1
    return (32600 if lat >= 0 else 32700) + zone


def canonical_method(name):
    key = str(name or "").strip().lower()
    if key not in ALIASES:
        raise GeorefError("method desconocido: %r. Usa auto, helmert, afin, poly2, poly3 o tps." % name)
    return ALIASES[key]


# ============================================================ ajuste
class Model:
    """Transformacion pixel -> mapa ya ajustada."""

    def __init__(self, method, fn, npar, pix_center, pix_scale, map_center, map_scale):
        self.method, self._fn, self.npar = method, fn, npar
        self._pc, self._ps, self._mc, self._ms = pix_center, pix_scale, map_center, map_scale

    def predict(self, px, py):
        u = (np.atleast_1d(np.asarray(px, dtype=float)) - self._pc[0]) / self._ps
        v = (np.atleast_1d(np.asarray(py, dtype=float)) - self._pc[1]) / self._ps
        xs, ys = self._fn(u, v)
        return xs * self._ms + self._mc[0], ys * self._ms + self._mc[1]


def _poly_terms(order):
    return [(i, j) for tot in range(order + 1) for i in range(tot, -1, -1) for j in [tot - i]]


def _design(u, v, order):
    return np.column_stack([u ** i * v ** j for i, j in _poly_terms(order)])


def _tps_kernel(r2):
    with np.errstate(divide="ignore", invalid="ignore"):
        k = np.where(r2 > 0, 0.5 * r2 * np.log(r2), 0.0)     # r^2 ln r = 0.5 r^2 ln r^2
    return k


def fit(method, pix, coords):
    """Ajusta 'method' a pix (n x 2, pixeles) -> coords (n x 2, metros). Devuelve un Model."""
    method = canonical_method(method)
    if method == "auto":
        raise GeorefError("fit necesita un metodo concreto.")
    P = np.asarray(pix, dtype=float)
    C = np.asarray(coords, dtype=float)
    n = len(P)
    need = METHODS[method][0]
    if n < need:
        raise GeorefError("El metodo %s necesita al menos %d puntos y hay %d." % (method, need, n))
    pc = P.mean(axis=0)
    ps = max(float(np.ptp(P, axis=0).max()) / 2.0, 1e-9)
    mc = C.mean(axis=0)
    ms = max(float(np.ptp(C, axis=0).max()) / 2.0, 1e-9)
    u, v = (P[:, 0] - pc[0]) / ps, (P[:, 1] - pc[1]) / ps
    X, Y = (C[:, 0] - mc[0]) / ms, (C[:, 1] - mc[1]) / ms
    if n >= 3:
        sv = np.linalg.svd(np.column_stack([u, v]), compute_uv=False)
        if sv[0] <= 0 or sv[-1] / sv[0] < 1e-6:
            raise GeorefError("Los puntos estan (casi) alineados en la imagen: no definen la transformacion. Reparte los puntos por toda la imagen, no en una linea.")
    elif float(np.hypot(np.ptp(u), np.ptp(v))) < 1e-9:
        raise GeorefError("Los dos puntos tienen el mismo pixel.")
    if method == "helmert":
        A = np.zeros((2 * n, 4))
        A[0::2] = np.column_stack([u, v, np.ones(n), np.zeros(n)])
        A[1::2] = np.column_stack([-v, u, np.zeros(n), np.ones(n)])
        b = np.empty(2 * n)
        b[0::2], b[1::2] = X, Y
        sol, _, rank, _ = np.linalg.lstsq(A, b, rcond=None)
        if rank < 4:
            raise GeorefError("Puntos degenerados para la similitud.")
        a, bb, tx, ty = sol

        def fn(uu, vv):
            return a * uu + bb * vv + tx, bb * uu - a * vv + ty

        return Model(method, fn, 4, pc, ps, mc, ms)
    if method in ("afin", "poly2", "poly3"):
        order = {"afin": 1, "poly2": 2, "poly3": 3}[method]
        A = _design(u, v, order)
        sol, _, rank, _ = np.linalg.lstsq(A, np.column_stack([X, Y]), rcond=None)
        if rank < A.shape[1]:
            raise GeorefError("Los puntos no bastan para %s: estan mal repartidos (algunos terminos quedan sin determinar). Anade puntos en zonas distintas o usa un metodo mas simple." % method)

        def fn(uu, vv):
            B = _design(uu, vv, order)
            return B @ sol[:, 0], B @ sol[:, 1]

        return Model(method, fn, 2 * A.shape[1], pc, ps, mc, ms)
    # tps
    d2 = (u[:, None] - u[None, :]) ** 2 + (v[:, None] - v[None, :]) ** 2
    K = _tps_kernel(d2)
    Pm = np.column_stack([np.ones(n), u, v])
    M = np.zeros((n + 3, n + 3))
    M[:n, :n], M[:n, n:], M[n:, :n] = K, Pm, Pm.T
    rhs = np.zeros((n + 3, 2))
    rhs[:n, 0], rhs[:n, 1] = X, Y
    try:
        sol = np.linalg.solve(M, rhs)
    except np.linalg.LinAlgError:
        raise GeorefError("El spline no se puede resolver con esos puntos (alineados o repetidos).")
    if not np.all(np.isfinite(sol)):
        raise GeorefError("El spline dio valores no finitos: revisa los puntos.")

    def fn(uu, vv):
        r2 = (uu[:, None] - u[None, :]) ** 2 + (vv[:, None] - v[None, :]) ** 2
        Kq = _tps_kernel(r2)
        Bq = np.column_stack([np.ones(len(uu)), uu, vv])
        return Kq @ sol[:n, 0] + Bq @ sol[n:, 0], Kq @ sol[:n, 1] + Bq @ sol[n:, 1]

    return Model(method, fn, 2 * n + 6, pc, ps, mc, ms)


def residuals(model, pix, coords):
    P, C = np.asarray(pix, dtype=float), np.asarray(coords, dtype=float)
    xs, ys = model.predict(P[:, 0], P[:, 1])
    return np.hypot(xs - C[:, 0], ys - C[:, 1])


def loo_residuals(method, pix, coords):
    """Error al predecir cada punto con un modelo ajustado SIN el. None si no hay puntos suficientes."""
    P, C = np.asarray(pix, dtype=float), np.asarray(coords, dtype=float)
    n = len(P)
    if n - 1 < METHODS[method][0]:
        return None
    out = np.empty(n)
    for k in range(n):
        keep = np.arange(n) != k
        try:
            m = fit(method, P[keep], C[keep])
        except GeorefError:
            return None
        xs, ys = m.predict(P[k:k + 1, 0], P[k:k + 1, 1])
        out[k] = math.hypot(float(xs[0]) - C[k, 0], float(ys[0]) - C[k, 1])
    return out


def _rmse(a):
    return float(math.sqrt(float(np.mean(np.square(a))))) if a is not None and len(a) else None


def affine_summary(pix, coords):
    """Escala (unidades de mapa por pixel), giro y cizalla de un ajuste afin (o similitud con 2 puntos)."""
    P, C = np.asarray(pix, dtype=float), np.asarray(coords, dtype=float)
    try:
        m = fit("afin" if len(P) >= 3 else "helmert", P, C)
    except GeorefError:
        return None
    o = m.predict([0.0, 1.0, 0.0], [0.0, 0.0, 1.0])
    a11, a21 = float(o[0][1] - o[0][0]), float(o[1][1] - o[1][0])      # derivada respecto a la columna
    a12, a22 = float(o[0][2] - o[0][0]), float(o[1][2] - o[1][0])      # derivada respecto a la fila
    sx, sy = math.hypot(a11, a21), math.hypot(a12, a22)
    det = a11 * a22 - a12 * a21
    rot = math.degrees(math.atan2(a21, a11))
    skew = 0.0
    if sx > 0 and sy > 0:
        cosang = max(-1.0, min(1.0, (a11 * a12 + a21 * a22) / (sx * sy)))
        skew = abs(math.degrees(math.acos(cosang)) - 90.0)
    return {"pixel_x": sx, "pixel_y": sy, "giro_grados": rot, "cizalla_grados": skew, "det": det, "a": (a11, a12, a21, a22)}


def _hull_area(pts):
    pts = sorted(set((round(x, 6), round(y, 6)) for x, y in pts))
    if len(pts) < 3:
        return 0.0

    def cross(o, a, b):
        return (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0])

    lo, up = [], []
    for p in pts:
        while len(lo) >= 2 and cross(lo[-2], lo[-1], p) <= 0:
            lo.pop()
        lo.append(p)
    for p in reversed(pts):
        while len(up) >= 2 and cross(up[-2], up[-1], p) <= 0:
            up.pop()
        up.append(p)
    h = lo[:-1] + up[:-1]
    return abs(sum(h[i][0] * h[(i + 1) % len(h)][1] - h[(i + 1) % len(h)][0] * h[i][1] for i in range(len(h)))) / 2.0


def evaluate(method, gcps, width=None, height=None):
    """Ajusta y valora. gcps ya normalizados y en CRS proyectado (metros). Devuelve (informe, Model, metodo_elegido)."""
    method = canonical_method(method)
    pix = [(g["px"], g["py"]) for g in gcps]
    xy = [(g["x"], g["y"]) for g in gcps]
    n = len(gcps)
    if n < 2:
        raise GeorefError("Hacen falta al menos 2 puntos de control (3 para un ajuste con comprobacion; lo recomendable son 4 o mas, en las esquinas).")
    comparacion = {}
    chosen = method
    if method == "auto":
        best, best_loo = None, None
        for m in AUTO_ORDER:
            if n < METHODS[m][0]:
                break
            try:
                mod = fit(m, pix, xy)
            except GeorefError:
                continue
            loo = loo_residuals(m, pix, xy)
            comparacion[m] = {"rmse_m": _rmse(residuals(mod, pix, xy)), "rmse_validacion_m": _rmse(loo)}
            if best is None:
                best, best_loo = m, _rmse(loo)
            elif loo is not None and (best_loo is None or (_rmse(loo) < 0.75 * best_loo and best_loo - _rmse(loo) > AUTO_MIN_GAIN_M)):
                best, best_loo = m, _rmse(loo)
        if best is None:
            raise GeorefError("No se pudo ajustar ningun metodo con esos puntos: revisa que no esten alineados.")
        chosen = best
    elif n < METHODS[chosen][0]:
        raise GeorefError("El metodo %s necesita al menos %d puntos y hay %d." % (chosen, METHODS[chosen][0], n))
    model = fit(chosen, pix, xy)
    res = residuals(model, pix, xy)
    loo = loo_residuals(chosen, pix, xy)
    summ = affine_summary(pix, xy)
    px_size = None
    if summ:
        px_size = (summ["pixel_x"] + summ["pixel_y"]) / 2.0
    warnings = []
    minimo = METHODS[chosen][0]
    if n == minimo:
        warnings.append("Con %d puntos el ajuste %s es exacto y no hay forma de comprobar el error: el RMSE sale ~0 aunque algun punto este mal. Anade al menos 2 puntos mas." % (n, chosen))
    elif n < minimo + 2 and chosen not in ("tps",):
        warnings.append("Hay pocos puntos para %s (%d): poca redundancia para detectar errores. Lo recomendable es el minimo + 2 o mas." % (chosen, n))
    if chosen == "tps":
        warnings.append("El spline pasa exacto por los puntos (error 0): fijate en 'validacion_cruzada', no en el RMSE. Un punto mal puesto deforma la imagen alrededor.")
    if chosen == "poly3" and n < 14:
        warnings.append("poly3 con menos de 14 puntos tiende a ondular fuera de los puntos.")
    if summ and n >= 3 and summ["det"] > 0:
        warnings.append("La orientacion sale invertida (el norte apunta hacia abajo o la imagen esta espejada): ¿intercambiaste x/y o norte/este, o contaste los pixeles desde abajo?")
    if summ and summ["pixel_x"] > 0 and summ["pixel_y"] > 0:
        ratio = max(summ["pixel_x"], summ["pixel_y"]) / min(summ["pixel_x"], summ["pixel_y"])
        if ratio > 1.15 and chosen != "tps":
            warnings.append("El pixel sale %.0f%% mas largo en un eje que en el otro (ratio %.2f): sospecha de un punto mal ubicado, o de un escaneo estirado." % ((ratio - 1) * 100, ratio))
    if width and height and n >= 3:
        area = _hull_area(pix)
        frac = area / float(width * height) if width * height else 0.0
        if frac < 0.25:
            warnings.append("Los puntos cubren solo el %d%% de la imagen: el ajuste se vuelve poco fiable fuera de ellos. Pon puntos cerca de las 4 esquinas." % round(frac * 100))
    sospechosos = []
    if loo is not None and n >= minimo + 2:
        med = float(np.median(loo))
        for g, e in zip(gcps, loo):
            if e > max(3.0 * med, 1e-9) and (px_size is None or e > 2.0 * px_size):
                sospechosos.append({"punto": g["nombre"], "error_validacion_m": round(float(e), 3)})
        if sospechosos:
            warnings.append("Posible error en: %s. Compruebalo (coordenadas y pixel) y repite sin el si estaba mal." % ", ".join(s["punto"] for s in sospechosos))
    rmse = _rmse(res)
    rmse_loo = _rmse(loo)
    quality = None
    if px_size and rmse_loo is not None:
        q = rmse_loo / px_size
        quality = "excelente (<1 px)" if q < 1 else "buena (1-3 px)" if q < 3 else "aceptable (3-10 px)" if q < 10 else "mala (>10 px): revisa los puntos"
    elif px_size and n > minimo and chosen != "tps":
        q = rmse / px_size
        quality = "excelente (<1 px)" if q < 1 else "buena (1-3 px)" if q < 3 else "aceptable (3-10 px)" if q < 10 else "mala (>10 px): revisa los puntos"
    report = {
        "metodo": chosen,
        "metodo_descripcion": METHODS[chosen][1],
        "puntos": n,
        "rmse_m": _round(rmse),
        "rmse_px": _round(rmse / px_size) if px_size else None,
        "validacion_cruzada": ({"rmse_m": _round(rmse_loo), "rmse_px": _round(rmse_loo / px_size) if px_size else None} if loo is not None else "no disponible (faltan puntos)"),
        "calidad": quality,
        "residuos": [{"punto": g["nombre"], "error_m": _round(float(e)), "error_validacion_m": _round(float(loo[i])) if loo is not None else None}
                     for i, (g, e) in enumerate(zip(gcps, res))],
        "tamano_pixel_m": _round(px_size, 4) if px_size else None,
    }
    if summ:
        report["giro_grados"] = _round(summ["giro_grados"], 3)
        report["cizalla_grados"] = _round(summ["cizalla_grados"], 3)
    if comparacion:
        report["comparacion_metodos"] = {k: {kk: _round(vv) for kk, vv in d.items()} for k, d in comparacion.items()}
    if sospechosos:
        report["sospechosos"] = sospechosos
    report["avisos"] = warnings
    return report, model, chosen


def _round(v, nd=3):
    return None if v is None else round(float(v), nd)


# ============================================================ plan completo (argumentos -> ajuste)
def plan(args, ctx):
    """Valida los argumentos de la herramienta y calcula el ajuste. No escribe nada.

    ctx (inyectado; en QGIS lo implementa webtools) debe ofrecer:
      resolve_image(ref) -> {"path", "width", "height", "name"}   (archivo local o capa raster del proyecto)
      crs(texto)         -> {"srs", "geographic", "meters"}        (GeorefError si no es valido)
      transform(xs, ys, src_srs, dst_srs) -> (xs, ys)
    Devuelve un dict con: image, gcps (en el CRS de ajuste), report, model, method, fit_srs, target_srs, notas."""
    img = ctx.resolve_image(args.get("image"))
    w, h = int(img["width"]), int(img["height"])
    if w <= 0 or h <= 0:
        raise GeorefError("No pude leer el tamano de la imagen.")
    gcps, geo = normalize_gcps(args.get("gcps"), w, h)
    omit = args.get("omitir")
    notas = []
    if omit:
        if isinstance(omit, str):
            omit = [x for x in re.split(r"[,;]+", omit) if x.strip()]
        want = {str(o).strip().lower() for o in omit}
        names = {g["nombre"].lower() for g in gcps}
        unknown = sorted(want - names)
        if unknown:
            raise GeorefError("'omitir' no coincide con ningun punto: %s. Puntos: %s." % (", ".join(unknown), ", ".join(g["nombre"] for g in gcps)))
        gcps = [g for g in gcps if g["nombre"].lower() not in want]
        notas.append("Puntos omitidos del ajuste: %s." % ", ".join(sorted(want)))
    crs_text = (args.get("crs") or "").strip() or ("EPSG:4326" if geo else "")
    if not crs_text:
        raise GeorefError("Indica 'crs', el sistema de coordenadas de los puntos (p. ej. 'EPSG:32619' para UTM 19N o 'EPSG:4326' para lat/lon). No lo adivino.")
    ci = ctx.crs(crs_text)
    if geo and not ci["geographic"]:
        raise GeorefError("Diste lon/lat pero el CRS %s no es geografico: usa x/y o EPSG:4326." % crs_text)
    if ci["geographic"] and not geo:
        for g in gcps:
            _check_axis(g["x"], "lon")
            _check_axis(g["y"], "lat")
    xs = [g["x"] for g in gcps]
    ys = [g["y"] for g in gcps]
    if ci["geographic"] or not ci["meters"]:
        if ci["geographic"]:
            lon0, lat0 = float(np.mean(xs)), float(np.mean(ys))
        else:
            lons, lats = ctx.transform(xs, ys, ci["srs"], "EPSG:4326")
            lon0, lat0 = float(np.mean(lons)), float(np.mean(lats))
        fit_srs = "EPSG:%d" % utm_epsg(lon0, lat0)
        fx, fy = ctx.transform(xs, ys, ci["srs"], fit_srs)
        notas.append("Las coordenadas se pasaron a %s (metros) para ajustar y medir el error en metros." % fit_srs)
    else:
        fit_srs, fx, fy = ci["srs"], xs, ys
    fit_g = [dict(g, x=float(a), y=float(b)) for g, a, b in zip(gcps, fx, fy)]
    target_text = (args.get("target_crs") or "").strip()
    target_srs = ctx.crs(target_text)["srs"] if target_text else fit_srs
    report, model, chosen = evaluate(args.get("method"), fit_g, w, h)
    if canonical_method(args.get("method")) == "auto":
        notas.append("Metodo elegido automaticamente: %s (compara el error de validacion de cada uno)." % chosen)
    return {"image": img, "gcps": fit_g, "report": report, "model": model, "method": chosen, "fit_srs": fit_srs,
            "target_srs": target_srs, "notas": notas, "size": (w, h)}


def default_output(src_path, folder, exists):
    """Ruta nueva '<carpeta>/<nombre>_georef[_n].tif' que no pisa nada ('exists' es os.path.exists)."""
    import os

    stem = re.sub(r"[^A-Za-z0-9_.-]+", "_", os.path.splitext(os.path.basename(src_path))[0]).strip("._") or "imagen"
    cand = os.path.join(folder, stem + "_georef.tif")
    k = 2
    while exists(cand):
        cand = os.path.join(folder, "%s_georef_%d.tif" % (stem, k))
        k += 1
    return cand


# ============================================================ escritura con GDAL
def plan_warp(method, model, gcps, width, height):
    """Decide como pasar el ajuste a GDAL. Devuelve (lista_de_gcps_para_gdal, orden_polinomial|None, tps(bool), geotransform|None)."""
    if method in ("helmert", "afin"):
        # Una transformacion afin queda definida por 3 puntos: se calcula exactamente desde el modelo ajustado (GDAL no tiene similitud).
        w, h = float(width), float(height)
        cp = [(0.0, 0.0), (w, 0.0), (0.0, h), (w, h)]
        xs, ys = model.predict([p[0] for p in cp], [p[1] for p in cp])
        use = [{"px": p[0], "py": p[1], "x": float(xs[i]), "y": float(ys[i])} for i, p in enumerate(cp)]
        a11, a21 = float((xs[1] - xs[0]) / w), float((ys[1] - ys[0]) / w)
        a12, a22 = float((xs[2] - xs[0]) / h), float((ys[2] - ys[0]) / h)
        gt = (float(xs[0]), a11, a12, float(ys[0]), a21, a22)
        axis_aligned = abs(a12) < 1e-9 * max(abs(a11), 1e-30) and abs(a21) < 1e-9 * max(abs(a22), 1e-30) and a11 > 0 and a22 < 0
        return use, 1, False, (gt if axis_aligned else None)
    use = [{"px": g["px"], "py": g["py"], "x": g["x"], "y": g["y"]} for g in gcps]
    if method == "tps":
        return use, None, True, None
    return use, {"poly2": 2, "poly3": 3}[method], False, None


def write_geotiff(src, dest, gdal, gcps, method, model, fit_srs, target_srs, resampling="bilinear", progress=None, cancelled=None):
    """Georreferencia 'src' y escribe un GeoTIFF nuevo en 'dest'. gdal se inyecta (osgeo.gdal).

    fit_srs: CRS (texto 'EPSG:xxxx') de las coordenadas de los puntos; target_srs: CRS del resultado."""
    gdal.UseExceptions()
    try:
        ds = gdal.Open(src)
    except Exception as exc:
        raise GeorefError("GDAL no pudo abrir la imagen: %s" % str(exc)[:200])
    if ds is None:
        raise GeorefError("GDAL no pudo abrir la imagen.")
    width, height = ds.RasterXSize, ds.RasterYSize
    if width * height > MAX_PIXELS:
        raise GeorefError("La imagen es demasiado grande (%d x %d px; maximo %d millones de pixeles). Reducela antes." % (width, height, MAX_PIXELS // 1_000_000))
    use, order, tps, gt = plan_warp(method, model, gcps, width, height)
    notes = []
    band = ds.GetRasterBand(1)
    try:
        palette = band.GetColorTable() is not None
    except Exception:
        palette = False
    if palette and resampling != "near":
        resampling = "near"
        notes.append("La imagen es de paleta (indexada): se usa remuestreo 'near' para no inventar colores.")
    creation = ["COMPRESS=DEFLATE", "PREDICTOR=2", "TILED=YES", "BIGTIFF=IF_SAFER"]
    if palette:
        creation = [c for c in creation if not c.startswith("PREDICTOR")]

    def cb(complete, message, data):
        if progress:
            try:
                progress(float(complete) * 100.0)
            except Exception:
                pass
        return 0 if (cancelled and cancelled()) else 1

    same_crs = str(fit_srs).upper() == str(target_srs).upper()
    if gt is not None and same_crs:
        # Escaneo norte-arriba sin giro: solo se escribe la georreferencia, sin remuestrear (no pierde calidad).
        ulx, uly = gt[0], gt[3]
        lrx, lry = gt[0] + gt[1] * width, gt[3] + gt[5] * height
        try:
            out = gdal.Translate(dest, ds, format="GTiff", outputBounds=[ulx, uly, lrx, lry], outputSRS=target_srs, creationOptions=creation, callback=cb)
        except Exception as exc:
            raise GeorefError("La escritura fallo: " + str(exc)[:200])
        modo = "sin remuestreo (solo se anade la georreferencia)"
    else:
        gcp_objs = [gdal.GCP(float(g["x"]), float(g["y"]), 0.0, float(g["px"]), float(g["py"])) for g in use]
        vrt = "/vsimem/georef_%d.vrt" % (abs(hash(dest)) % 10**9)
        try:
            vds = gdal.Translate(vrt, ds, format="VRT", GCPs=gcp_objs, outputSRS=fit_srs)
            kw = {"format": "GTiff", "dstSRS": target_srs, "resampleAlg": resampling, "dstAlpha": True, "multithread": True,
                  "creationOptions": creation, "callback": cb}
            if tps:
                kw["tps"] = True
            else:
                kw["polynomialOrder"] = order
            out = gdal.Warp(dest, vds, **kw)
        except Exception as exc:
            raise GeorefError("La georreferenciacion fallo: " + str(exc)[:240])
        finally:
            try:
                gdal.Unlink(vrt)
            except Exception:
                pass
        modo = "remuestreado a una rejilla norte-arriba (%s)" % resampling
    if out is None:
        raise GeorefError("Cancelado" if cancelled and cancelled() else "No se produjo resultado.")
    gt_out = out.GetGeoTransform()
    res = {"ancho": out.RasterXSize, "alto": out.RasterYSize, "resolucion": round(abs(gt_out[1]), 4), "modo": modo, "notas": notes}
    out = None
    ds = None
    return res
