"""Logica pura (sin QGIS) de animate_layers (v0.5.2).

Planificacion de fotogramas, filtros de tiempo, etiquetas de epocas y montaje de GIF/MP4.
No importa qgis: se puede probar fuera de QGIS (test_animation.py).
"""
import bisect
import calendar
import datetime as dt
import glob
import os
import re
import shutil
import subprocess
import sys

MAX_FRAMES = 120
MIN_WIDTH = 200
MAX_WIDTH = 2400
MAX_HEIGHT = 2400
MAX_TOTAL_PIXELS = 150_000_000   # ancho * alto * fotogramas (el GIF se monta con 1 byte por pixel)
UNITS = ("year", "month", "day")
UNIT_ALIASES = {
    "year": "year", "years": "year", "ano": "year", "anos": "year", "anio": "year", "anios": "year", "a": "year", "y": "year",
    "month": "month", "months": "month", "mes": "month", "meses": "month", "m": "month",
    "day": "day", "days": "day", "dia": "day", "dias": "day", "d": "day",
}


class AnimError(Exception):
    """Error esperado: se devuelve al modelo como resultado de herramienta."""


# ------------------------------------------------------------------ fechas
def normalize_unit(unit):
    key = str(unit or "year").strip().lower()
    if key not in UNIT_ALIASES:
        raise AnimError(f"step_unit '{unit}' no valido. Usa year, month o day.")
    return UNIT_ALIASES[key]


def add_units(d, n, unit):
    """Suma n unidades (year/month/day) a una fecha. Para month/year usa el dia 1 del periodo."""
    if unit == "day":
        return d + dt.timedelta(days=n)
    if unit == "month":
        month0 = d.year * 12 + (d.month - 1) + n
        year, month = divmod(month0, 12)
        day = min(d.day, calendar.monthrange(year, month + 1)[1])
        return dt.date(year, month + 1, day)
    if unit == "year":
        year = d.year + n
        day = min(d.day, calendar.monthrange(year, d.month)[1])
        return dt.date(year, d.month, day)
    raise AnimError(f"Unidad desconocida: {unit}")


def parse_when(value):
    """Interpreta 1990, '1990', '1990-03', '1990-03-15' o una fecha.

    Devuelve (fecha_del_primer_dia_del_periodo, granularidad) con granularidad year/month/day.
    """
    if isinstance(value, dt.datetime):
        return value.date(), "day"
    if isinstance(value, dt.date):
        return value, "day"
    if isinstance(value, bool):
        raise AnimError(f"Fecha no valida: {value!r}")
    if isinstance(value, int) or (isinstance(value, float) and float(value).is_integer()):
        year = int(value)
        if not 1 <= year <= 9999:
            raise AnimError(f"Ano fuera de rango: {value!r}")
        return dt.date(year, 1, 1), "year"
    text = str(value).strip()
    m = re.fullmatch(r"(\d{4})(?:-(\d{1,2})(?:-(\d{1,2}))?)?(?:[T ].*)?", text)
    if not m:
        raise AnimError(f"No entiendo la fecha '{value}'. Usa AAAA, AAAA-MM o AAAA-MM-DD.")
    year = int(m.group(1))
    month = int(m.group(2)) if m.group(2) else None
    day = int(m.group(3)) if m.group(3) else None
    try:
        if day is not None:
            return dt.date(year, month, day), "day"
        if month is not None:
            return dt.date(year, month, 1), "month"
        return dt.date(year, 1, 1), "year"
    except ValueError:
        raise AnimError(f"Fecha inexistente: '{value}'.")


def frame_label(t, unit):
    if unit == "year":
        return str(t.year)
    if unit == "month":
        return f"{t.year}-{t.month:02d}"
    return t.isoformat()


def plan_frames(start, end, step=1, unit="year"):
    """Lista de fechas (primer dia del periodo de cada fotograma) de start a end, ambos incluidos."""
    unit = normalize_unit(unit)
    try:
        step = int(step)
    except (TypeError, ValueError):
        raise AnimError("step debe ser un entero positivo.")
    if step < 1:
        raise AnimError("step debe ser un entero positivo.")
    if end < start:
        raise AnimError(f"El final ({end}) es anterior al inicio ({start}).")
    out, k = [], 0
    while True:
        t = add_units(start, k * step, unit)
        if t > end:
            break
        out.append(t)
        k += 1
        if len(out) > MAX_FRAMES:
            raise AnimError(f"Demasiados fotogramas (maximo {MAX_FRAMES}). Aumenta step o acota start/end.")
    if out[-1] != end:
        out.append(end)
        if len(out) > MAX_FRAMES:
            raise AnimError(f"Demasiados fotogramas (maximo {MAX_FRAMES}). Aumenta step o acota start/end.")
    return out


# ----------------------------------------------------------------- filtros
def _quote_field(name):
    return '"' + str(name).replace('"', '""') + '"'


def _literal(d, kind, memory):
    iso = d.isoformat()
    if memory and kind == "date":
        return f"to_date('{iso}')"
    if memory and kind == "datetime":
        return f"to_datetime('{iso}')"
    return f"'{iso}'"


def build_filter(kind, field, t, step, unit, cumulative, memory=False):
    """Expresion de subconjunto para el fotograma de fecha t (estado 'a fecha de' t).

    kind: numeric (ano entero), date, datetime o string (ISO). Acumulativo: todo lo anterior al fin
    del periodo t. No acumulativo: solo los ultimos `step` periodos (t-step, t].
    memory=True usa sintaxis de expresiones QGIS (proveedor memory); si no, SQL con literales ISO.
    """
    unit = normalize_unit(unit)
    f = _quote_field(field)
    if kind == "numeric":
        if unit != "year":
            raise AnimError("Un campo numerico solo se interpreta como ano: usa step_unit='year' o un campo de fecha.")
        upper = t.year
        if cumulative:
            return f"{f} <= {upper}"
        return f"{f} > {upper - int(step)} AND {f} <= {upper}"
    if kind not in ("date", "datetime", "string"):
        raise AnimError(f"Tipo de campo de tiempo no soportado: {kind}")
    upper_excl = add_units(t, 1, unit)
    if cumulative:
        return f"{f} < {_literal(upper_excl, kind, memory)}"
    lower_incl = add_units(t, 1 - int(step), unit)
    return f"{f} >= {_literal(lower_incl, kind, memory)} AND {f} < {_literal(upper_excl, kind, memory)}"


def combine_subset(original, new):
    original = (original or "").strip()
    if not original:
        return new
    return f"({original}) AND ({new})"


# ------------------------------------------------------------------ epocas
def epoch_label(name):
    """Extrae el ano/epoca de un nombre de capa. GHSL usa _E2020_ (y R2023A es la release, no la epoca).

    Devuelve str o None si es ambiguo.
    """
    m = re.search(r"(?<![A-Za-z0-9])E(\d{4})(?!\d)", name)
    if m:
        return m.group(1)
    years = set(re.findall(r"(?<!\d)(1[5-9]\d\d|20\d\d)(?!\d)", name))
    if len(years) == 1:
        return years.pop()
    return None


def sort_key(label):
    s = str(label)
    m = re.match(r"-?\d+", s)
    return (0, int(m.group(0)), s) if m else (1, 0, s)


# ------------------------------------------------------------------ series
AGG_BASE = {
    "count": "count", "conteo": "count", "n": "count",
    "sum": "sum", "suma": "sum", "area_km2": "sum", "length_km": "sum",
    "mean": "mean", "media": "mean", "promedio": "mean",
}


def normalize_agg(agg):
    key = str(agg or "count").strip().lower()
    if key not in AGG_BASE:
        raise AnimError(f"metric '{agg}' no valido. Usa count, sum, mean, area_km2 o length_km.")
    return AGG_BASE[key]


def compute_series(records, times, step, unit, cumulative, agg="count"):
    """Valor de la metrica en cada fotograma, con la misma semantica que build_filter.

    records: lista de (fecha, valor); para 'count' el valor se ignora. Acumulativo: todo lo anterior al fin
    del periodo t; no acumulativo: [t-(step-1) periodos, fin de t). Devuelve una lista (None si la media
    no tiene datos).
    """
    base = normalize_agg(agg)
    unit = normalize_unit(unit)
    recs = sorted(((d, (1.0 if base == "count" else float(v))) for d, v in records if d is not None and v is not None), key=lambda r: r[0])
    dates = [d for d, _ in recs]
    pref = [0.0]
    for _, v in recs:
        pref.append(pref[-1] + v)
    out = []
    for t in times:
        hi = bisect.bisect_left(dates, add_units(t, 1, unit))
        lo = 0 if cumulative else bisect.bisect_left(dates, add_units(t, 1 - int(step), unit))
        n = hi - lo
        s = pref[hi] - pref[lo]
        if base == "mean":
            out.append(s / n if n else None)
        else:
            out.append(s)
    return out


def scale_series(values, scale=1.0):
    scale = float(scale or 1.0)
    return [None if v is None else v * scale for v in values]


def align_explicit(data, frame_labels):
    """Series dadas por el usuario -> lista [{'name','values'}] alineada con los fotogramas.

    data = {"labels": [...opcional...], "series": [{"name": str, "values": [...]}]}. Si hay labels, se casan con
    las etiquetas de los fotogramas (las que falten quedan en None); si no, la longitud debe coincidir.
    """
    if not isinstance(data, dict) or not data.get("series"):
        raise AnimError("chart.data debe ser {labels?: [...], series: [{name, values}]}.")
    labels = [str(x) for x in frame_labels]
    out = []
    for s in data["series"]:
        vals = s.get("values")
        if not isinstance(vals, list) or not vals:
            raise AnimError("Cada serie de chart.data necesita 'values' (lista de numeros).")
        try:
            vals = [None if v is None else float(v) for v in vals]
        except (TypeError, ValueError):
            raise AnimError("Los 'values' de chart.data deben ser numeros o null.")
        if data.get("labels") is not None:
            src = [str(x) for x in data["labels"]]
            if len(src) != len(vals):
                raise AnimError("chart.data: 'labels' y 'values' deben tener la misma longitud.")
            lookup = dict(zip(src, vals))
            aligned = [lookup.get(lab) for lab in labels]
            if all(v is None for v in aligned):
                raise AnimError(f"chart.data: ninguna etiqueta coincide con los fotogramas ({labels[0]}..{labels[-1]}).")
        else:
            if len(vals) != len(labels):
                raise AnimError(f"chart.data: la serie '{s.get('name', '?')}' tiene {len(vals)} valores y hay {len(labels)} fotogramas. Anade 'labels' o ajusta la longitud.")
            aligned = vals
        out.append({"name": str(s.get("name") or "Serie"), "values": aligned})
    return out


# ------------------------------------------------------------ composicion
LAYOUTS = ("map", "chart_right", "chart_bottom")
MIN_PANEL = 120


def parse_aspect(value):
    """'16:9' -> 1.777...; None/'auto' -> None."""
    if value in (None, "", "auto"):
        return None
    m = re.fullmatch(r"\s*(\d+(?:\.\d+)?)\s*[:/x]\s*(\d+(?:\.\d+)?)\s*", str(value))
    if not m or float(m.group(2)) <= 0 or float(m.group(1)) <= 0:
        raise AnimError(f"aspect '{value}' no valido. Usa p. ej. 16:9, 4:3, 1:1, 9:16 o auto.")
    return float(m.group(1)) / float(m.group(2))


def layout_sizes(layout, width, ext_aspect, n_frames, aspect=None, ratio=None):
    """Tamanos del mapa, del lienzo total y del panel.

    ext_aspect = alto/ancho de la extension del mapa. aspect = ancho/alto del lienzo total (opcional).
    Devuelve {'map': (w, h), 'total': (W, H), 'panel': (x, y, w, h) | None}. Con aspect, la extension se
    ajusta sola al hueco del mapa (QGIS amplia la extension para encajar).
    """
    if layout not in LAYOUTS:
        raise AnimError(f"layout debe ser uno de {', '.join(LAYOUTS)}.")
    try:
        width = int(width)
    except (TypeError, ValueError):
        raise AnimError("width debe ser un entero (pixeles).")
    width = max(MIN_WIDTH, min(width, MAX_WIDTH))
    if ext_aspect <= 0:
        raise AnimError("La extension del mapa no es valida.")
    if ratio is not None:
        try:
            ratio = float(ratio)
        except (TypeError, ValueError):
            raise AnimError("panel_ratio debe ser un numero entre 0.2 y 0.5.")
        if not 0.2 <= ratio <= 0.5:
            raise AnimError("panel_ratio debe estar entre 0.2 y 0.5.")

    if layout == "map":
        mw = width
        mh = int(round(width / aspect)) if aspect else int(round(width * ext_aspect))
        sizes = {"map": (mw, mh), "total": (mw, mh), "panel": None}
    elif layout == "chart_right":
        r = ratio or 0.36
        pw = int(round(width * r))
        mw = width - pw
        H = int(round(width / aspect)) if aspect else int(round(mw * ext_aspect))
        sizes = {"map": (mw, H), "total": (width, H), "panel": (mw, 0, pw, H)}
    else:  # chart_bottom
        r = ratio or 0.34
        if aspect:
            H = int(round(width / aspect))
            ph = int(round(H * r))
            mh = H - ph
        else:
            mh = int(round(width * ext_aspect))
            ph = int(round(mh * r / (1 - r)))
            H = mh + ph
        sizes = {"map": (width, mh), "total": (width, H), "panel": (0, mh, width, ph)}

    W, H = sizes["total"]
    if H > MAX_HEIGHT:
        return layout_sizes(layout, int(width * MAX_HEIGHT / H), ext_aspect, n_frames, aspect, ratio)
    mw, mh = sizes["map"]
    if mh < 100 or mw < 100:
        raise AnimError("El mapa queda demasiado pequeno con esta combinacion de aspect/panel_ratio/extension. Aumenta width o cambia el aspecto.")
    if sizes["panel"] and min(sizes["panel"][2], sizes["panel"][3]) < MIN_PANEL:
        raise AnimError("El panel de la grafica queda demasiado pequeno. Aumenta width o usa otro aspect.")
    if W * H * n_frames > MAX_TOTAL_PIXELS:
        raise AnimError(
            f"{n_frames} fotogramas de {W}x{H} px superan el limite de memoria para montar el GIF. Reduce width o el numero de fotogramas."
        )
    return sizes


# ---------------------------------------------------------------- tamanos
def frame_size(extent_w, extent_h, width, n_frames):
    """(ancho, alto) en pixeles conservando la proporcion de la extension."""
    try:
        width = int(width)
    except (TypeError, ValueError):
        raise AnimError("width debe ser un entero (pixeles).")
    width = max(MIN_WIDTH, min(width, MAX_WIDTH))
    if extent_w <= 0 or extent_h <= 0:
        raise AnimError("La extension del mapa no es valida.")
    height = int(round(width * extent_h / extent_w))
    if height > MAX_HEIGHT:
        width = int(round(width * MAX_HEIGHT / height))
        height = MAX_HEIGHT
    height = max(height, 100)
    if width * height * n_frames > MAX_TOTAL_PIXELS:
        raise AnimError(
            f"{n_frames} fotogramas de {width}x{height} px superan el limite de memoria para montar el GIF. "
            "Reduce width o el numero de fotogramas."
        )
    return width, height


# ----------------------------------------------------------------- montaje
def _durations(n, fps, hold_last_s):
    try:
        fps = float(fps)
    except (TypeError, ValueError):
        raise AnimError("fps debe ser un numero.")
    if not 0.1 <= fps <= 30:
        raise AnimError("fps debe estar entre 0.1 y 30.")
    base = int(round(1000.0 / fps))
    out = [base] * n
    hold = int(round(max(0.0, float(hold_last_s or 0)) * 1000))
    if n and hold > base:
        out[-1] = hold
    return out


def assemble_gif(frame_paths, out_path, fps=2, loop=True, hold_last_s=2.0):
    """Monta un GIF con paleta global (evita parpadeo de colores entre fotogramas)."""
    try:
        from PIL import Image
    except ImportError:
        raise AnimError(
            "Falta Pillow en el Python de QGIS. Instalalo desde la OSGeo4W Shell con: python -m pip install pillow "
            "(los fotogramas PNG se conservan en la carpeta indicada)."
        )
    if not frame_paths:
        raise AnimError("No hay fotogramas que montar.")
    durations = _durations(len(frame_paths), fps, hold_last_s)

    quant = getattr(getattr(Image, "Quantize", None), "MEDIANCUT", 0)
    dither_none = getattr(getattr(Image, "Dither", None), "NONE", 0)

    # 1) paleta global a partir de miniaturas de todos los fotogramas
    thumbs = []
    for p in frame_paths:
        with Image.open(p) as im:
            rgb = im.convert("RGB")
            rgb.thumbnail((240, 240))
            thumbs.append(rgb.copy())
    tw = max(t.width for t in thumbs)
    th = max(t.height for t in thumbs)
    mosaic = Image.new("RGB", (tw, th * len(thumbs)), (255, 255, 255))
    for i, t in enumerate(thumbs):
        mosaic.paste(t, (0, i * th))
    palette = mosaic.quantize(colors=256, method=quant)

    # 2) cada fotograma con esa paleta
    frames = []
    for p in frame_paths:
        with Image.open(p) as im:
            frames.append(im.convert("RGB").quantize(palette=palette, dither=dither_none))
    kwargs = dict(save_all=True, append_images=frames[1:], duration=durations, disposal=2, optimize=False)
    if loop:
        kwargs["loop"] = 0
    frames[0].save(out_path, format="GIF", **kwargs)
    return out_path


def find_ffmpeg():
    exe = shutil.which("ffmpeg")
    if exe:
        return exe
    candidates = []
    root = os.environ.get("OSGEO4W_ROOT")
    if root:
        candidates.append(os.path.join(root, "bin", "ffmpeg.exe"))
    candidates += [r"C:\OSGeo4W\bin\ffmpeg.exe", r"C:\OSGeo4W64\bin\ffmpeg.exe", r"C:\Program Files\ffmpeg\bin\ffmpeg.exe"]
    candidates += glob.glob(r"C:\Program Files\QGIS*\bin\ffmpeg.exe")
    candidates += ["/usr/bin/ffmpeg", "/usr/local/bin/ffmpeg", "/opt/homebrew/bin/ffmpeg"]
    for c in candidates:
        if os.path.isfile(c):
            return c
    return None


def encode_mp4(frames_dir, out_path, fps=2, hold_last_s=2.0, ffmpeg=None):
    """Codifica frame_%04d.png de frames_dir en un MP4 H.264 (necesita ffmpeg)."""
    ffmpeg = ffmpeg or find_ffmpeg()
    if not ffmpeg:
        raise AnimError("No se encontro ffmpeg (ni en el PATH ni en OSGeo4W). El GIF si se genero.")
    vf = []
    hold = max(0.0, float(hold_last_s or 0))
    if hold > 0:
        vf.append(f"tpad=stop_mode=clone:stop_duration={hold:g}")
    vf.append("pad=ceil(iw/2)*2:ceil(ih/2)*2")
    cmd = [
        ffmpeg, "-y", "-loglevel", "error", "-framerate", f"{float(fps):g}", "-i", os.path.join(frames_dir, "frame_%04d.png"),
        "-vf", ",".join(vf), "-c:v", "libx264", "-pix_fmt", "yuv420p", "-movflags", "+faststart", out_path,
    ]
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0) if sys.platform == "win32" else 0
    try:
        proc = subprocess.run(cmd, capture_output=True, timeout=300, creationflags=flags)
    except subprocess.TimeoutExpired:
        raise AnimError("ffmpeg tardo mas de 5 minutos y se cancelo.")
    except OSError as exc:
        raise AnimError(f"No se pudo ejecutar ffmpeg: {exc}")
    if proc.returncode != 0 or not os.path.isfile(out_path):
        tail = (proc.stderr or b"").decode("utf-8", "replace")[-600:]
        raise AnimError(f"ffmpeg fallo: {tail}")
    return out_path


def unique_path(path):
    stem, ext = os.path.splitext(path)
    n, candidate = 1, path
    while os.path.exists(candidate):
        n += 1
        candidate = f"{stem}_{n}{ext}"
    return candidate
