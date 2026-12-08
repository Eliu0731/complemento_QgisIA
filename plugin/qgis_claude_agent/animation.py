"""Herramienta animate_layers (v0.6.0): animaciones GIF/MP4 de datos con tiempo.

Dos modos:
  - date_field: capas vectoriales con un campo de fecha o ano (eventos, expansion urbana vectorizada,
    unidades territoriales...). Cada fotograma aplica un filtro temporal (acumulativo o por ventana).
  - epochs: una capa por epoca (p. ej. GHS-BUILT-S 1975..2030). Cada fotograma muestra una capa.

Desde v0.6.0 admite composicion del fotograma (panel con grafica de tendencia animada, leyenda, barra de escala,
norte, fuente, tema claro/oscuro).
La logica pura (fechas, filtros, series, GIF/MP4) esta en animation_core.py y la composicion Pillow en
animation_layout.py; aqui solo el pegamento con QGIS.
Se instala en ToolBox desde el final de tools.py (install), igual que webtools.
"""
import json
import os
import shutil
import time
import datetime as dt

from qgis.PyQt.QtCore import QSize, Qt
from qgis.PyQt.QtGui import QColor, QFont, QFontMetrics, QImage, QPainter
from qgis.core import (
    NULL,
    Qgis,
    QgsCoordinateTransform,
    QgsDistanceArea,
    QgsFeatureRequest,
    QgsLayerTree,
    QgsLayerTreeModel,
    QgsLegendRenderer,
    QgsLegendSettings,
    QgsMapRendererCustomPainterJob,
    QgsMapSettings,
    QgsPointXY,
    QgsProcessingContext,
    QgsProject,
    QgsRasterBandStats,
    QgsRasterLayer,
    QgsRectangle,
    QgsRenderContext,
    QgsVectorLayer,
)

from . import animation_core as core
from . import animation_layout as lay
from . import geodata
from .tools import TOOL_SCHEMAS, WRITE_TOOLS, ToolError, _dump, _no_geometry_flag, find_layer, find_vector

SCHEMA = {
    "name": "animate_layers",
    "description": (
        "Genera una animacion (GIF y opcionalmente MP4) del mapa a lo largo del tiempo y la guarda en la carpeta de descargas. "
        "Modo 'date_field': capas vectoriales con un campo de fecha o de ano (time_field); cada fotograma muestra los datos "
        "hasta esa fecha (cumulative=true, lo habitual para expansion) o solo el ultimo periodo (cumulative=false). "
        "Modo 'epochs': una capa por epoca (p. ej. GHS-BUILT-S 1975, 1980...2030 ya cargadas en el proyecto); cada fotograma muestra una capa. "
        "Las capas visibles que no se animan quedan fijas de fondo (o indica static_layers). Pide confirmacion. "
        "Antes de epochs con rasteres: comprueba que todas las epocas tienen el mismo estilo (misma rampa y minimo/maximo), si no los colores no son comparables. "
        "Con layout chart_right/chart_bottom compone cada fotograma con un panel (titulo, contador y grafica de tendencia animada calculada de los datos), leyenda, barra de escala y norte; usa projected_from para marcar proyecciones. Maximo 120 fotogramas. QGIS queda ocupado mientras se renderizan."
    ),
    "input_schema": {
        "type": "object",
        "properties": {
            "mode": {"type": "string", "enum": ["date_field", "epochs"], "description": "Por defecto: epochs si das 'epochs', si no date_field"},
            "layers": {"type": "array", "items": {"type": "string"}, "description": "Capas a animar (nombre o id). date_field: capas vectoriales con time_field. epochs: capas-epoca (la epoca se deduce del nombre, p. ej. _E2020_; si no, usa 'epochs')"},
            "epochs": {"type": "array", "items": {"type": "object", "properties": {"layer": {"type": "string"}, "label": {"type": "string"}}, "required": ["layer"]}, "description": "Epocas explicitas en orden: [{layer, label}]"},
            "time_field": {"type": "string", "description": "date_field: campo de fecha, fecha-hora, texto ISO (AAAA-MM-DD) o ano entero"},
            "start": {"type": "string", "description": "date_field: inicio (AAAA, AAAA-MM o AAAA-MM-DD). Por defecto el minimo de los datos"},
            "end": {"type": "string", "description": "date_field: final (mismo formato). Por defecto el maximo de los datos"},
            "step": {"type": "integer", "description": "date_field: salto entre fotogramas (por defecto 1)"},
            "step_unit": {"type": "string", "enum": ["year", "month", "day"], "description": "date_field: unidad del salto (por defecto year; un campo numerico solo admite year)"},
            "cumulative": {"type": "boolean", "description": "date_field: true (defecto) = todo hasta la fecha; false = solo los ultimos 'step' periodos"},
            "static_layers": {"type": "array", "items": {"type": "string"}, "description": "Capas fijas de fondo. Por defecto: las capas visibles que no se animan"},
            "extent": {"type": "array", "items": {"type": "number"}, "description": "[xmin, ymin, xmax, ymax] en el CRS del proyecto. Por defecto la extension actual del mapa"},
            "extent_layer": {"type": "string", "description": "Alternativa a extent: encuadra esta capa"},
            "width": {"type": "integer", "description": "Ancho total en pixeles (200-2400; por defecto 960, o 1280 con panel); el alto sale de la extension o del aspecto"},
            "dpi": {"type": "integer", "description": "DPI de renderizado (por defecto 96; sube para simbolos mas grandes en relacion al lienzo)"},
            "background": {"type": "string", "description": "Color de fondo (por defecto #ffffff)"},
            "fps": {"type": "number", "description": "Fotogramas por segundo (0.1-30, por defecto 2)"},
            "hold_last_s": {"type": "number", "description": "Segundos extra en el ultimo fotograma (por defecto 2)"},
            "loop": {"type": "boolean", "description": "GIF en bucle infinito (por defecto true)"},
            "title": {"type": "string", "description": "Titulo fijo, arriba al centro"},
            "label_template": {"type": "string", "description": "Rotulo de cada fotograma; {label} = fecha/epoca. Por defecto '{label}'. Ej. 'Ano {label}'"},
            "label_position": {"type": "string", "enum": ["top_left", "top_right", "bottom_left", "bottom_right"], "description": "Por defecto bottom_right"},
            "show_label": {"type": "boolean", "description": "Mostrar el rotulo (por defecto true)"},
            "font_size": {"type": "integer", "description": "Tamano del rotulo en pixeles (por defecto automatico)"},
            "formats": {"type": "array", "items": {"type": "string", "enum": ["gif", "mp4"]}, "description": "Por defecto ['gif']. mp4 necesita ffmpeg"},
            "output_name": {"type": "string", "description": "Nombre base del archivo (sin extension)"},
            "keep_frames": {"type": "boolean", "description": "Conservar los PNG de cada fotograma (por defecto false)"},
            "layout": {"type": "string", "enum": ["map", "chart_right", "chart_bottom"], "description": "Composicion: 'map' (solo mapa, defecto), 'chart_right' o 'chart_bottom' (mapa + panel con titulo, contador y grafica de tendencia que avanza). Si das 'chart' sin layout, chart_right"},
            "aspect": {"type": "string", "description": "Relacion de aspecto del lienzo total, p. ej. '16:9', '1:1', '4:5' o 'auto' (segun la extension). Con paneles, por defecto 16:9"},
            "panel_ratio": {"type": "number", "description": "Fraccion del lienzo que ocupa el panel (0.2-0.6; defecto 0.36 a la derecha, 0.34 abajo)"},
            "theme": {"type": "string", "enum": ["light", "dark"], "description": "Tema del panel y fondo (por defecto light). dark fija tambien el fondo del mapa salvo que des background"},
            "subtitle": {"type": "string", "description": "Subtitulo del panel (y titulo de la leyenda en modo epochs)"},
            "source": {"type": "string", "description": "Fuente/atribucion, p. ej. 'Fuente: GHSL (JRC, 2023)'; va al pie del panel (o sobre el mapa en layout map)"},
            "projected_from": {"type": "string", "description": "Etiqueta desde la que los fotogramas son proyecciones (p. ej. '2025'): tramo discontinuo en la grafica, rotulo PROYECCION y '(proy.)' en el rotulo del mapa"},
            "chart": {
                "type": "object",
                "description": "Grafica de tendencia interna que se va dibujando con el tiempo. Calcula las estadisticas de los propios datos.",
                "properties": {
                    "type": {"type": "string", "enum": ["line", "area", "bar"], "description": "Por defecto line"},
                    "metric": {"type": "string", "description": "count (defecto en vectores), sum, mean (necesitan field), area_km2, length_km (vectores); en rasteres sum (defecto), mean o count"},
                    "field": {"type": "string", "description": "Campo numerico para sum/mean en vectores"},
                    "layer": {"type": "string", "description": "date_field: capa vectorial de la serie (por defecto una serie por capa animada)"},
                    "zone_layer": {"type": "string", "description": "epochs con rasteres: capa de poligonos para estadistica zonal (por defecto se usa la extension del mapa)"},
                    "band": {"type": "integer", "description": "Banda del raster (por defecto 1)"},
                    "scale": {"type": "number", "description": "Factor aplicado a los valores (p. ej. 1e-6 para pasar m2 a km2)"},
                    "unit": {"type": "string", "description": "Unidad mostrada (p. ej. 'km2', 'edificios')"},
                    "decimals": {"type": "integer", "description": "Decimales (por defecto automatico)"},
                    "label": {"type": "string", "description": "Nombre de la serie / texto del contador"},
                    "names": {"type": "array", "items": {"type": "string"}, "description": "Nombres de las series en el orden de las capas"},
                    "colors": {"type": "array", "items": {"type": "string"}, "description": "Colores de las series (#rrggbb)"},
                    "y_min": {"type": "number", "description": "Minimo del eje Y (por defecto 0 para count/sum)"},
                    "ghost": {"type": "boolean", "description": "Dibujar tenue la serie completa como guia (defecto true)"},
                    "show_counter": {"type": "boolean", "description": "Contador grande con el valor actual (defecto true con una sola serie)"},
                    "show_change": {"type": "boolean", "description": "Mostrar el cambio porcentual desde el inicio (defecto true)"},
                    "data": {"type": "object", "description": "Datos propios en vez de calcular: {labels?: [...], series: [{name, values: [...]}]}; deben alinearse con las etiquetas de los fotogramas"},
                },
            },
            "legend": {"type": "boolean", "description": "Leyenda de QGIS sobre el mapa (por defecto true en layouts con panel)"},
            "legend_layers": {"type": "array", "items": {"type": "string"}, "description": "Capas de la leyenda (por defecto: la primera epoca, o las capas animadas)"},
            "legend_title": {"type": "string", "description": "Titulo de la leyenda"},
            "legend_position": {"type": "string", "enum": ["top_left", "top_right", "bottom_left", "bottom_right"], "description": "Por defecto top_left"},
            "legend_scale": {"type": "number", "description": "Tamano relativo de la leyenda (defecto 1.0)"},
            "scale_bar": {"type": "boolean", "description": "Barra de escala (por defecto true en layouts con panel)"},
            "north_arrow": {"type": "boolean", "description": "Flecha de norte (por defecto true en layouts con panel; asume el mapa sin rotar)"},
            "reason": {"type": "string", "description": "Una frase que explique al usuario que se anima y por que"},
        },
    },
}

TOOL_SCHEMAS.append(SCHEMA)
WRITE_TOOLS.add("animate_layers")

MAX_SCAN_FEATURES = 500000
LABEL_POSITIONS = ("top_left", "top_right", "bottom_left", "bottom_right")


# ------------------------------------------------------------ utilidades Qt
def _enum(cls, scope, name):
    """Acceso a miembros de enumeraciones compatible con Qt5 y Qt6."""
    holder = getattr(cls, scope, None)
    if holder is not None and hasattr(holder, name):
        return getattr(holder, name)
    return getattr(cls, name)


def _anim_field_kind(field):
    """numeric | date | datetime | string segun el campo."""
    tn = (field.typeName() or "").lower()
    if "datetime" in tn or "timestamp" in tn:
        return "datetime"
    if tn.startswith("date") and "time" not in tn:
        return "date"
    try:
        if field.isNumeric():
            return "numeric"
    except Exception:
        pass
    try:
        if field.isDateOrTime():
            return "datetime" if "time" in tn else "date"
    except Exception:
        pass
    return "string"


def _anim_to_date(value):
    """QDate / QDateTime / date / texto ISO -> datetime.date (o None)."""
    if value is None:
        return None
    try:
        if value == NULL:
            return None
    except Exception:
        pass
    if isinstance(value, dt.datetime):
        return value.date()
    if isinstance(value, dt.date):
        return value
    if hasattr(value, "date") and callable(value.date):  # QDateTime
        try:
            value = value.date()
        except Exception:
            return None
    if hasattr(value, "year") and callable(value.year):  # QDate
        try:
            if hasattr(value, "isValid") and not value.isValid():
                return None
            return dt.date(value.year(), value.month(), value.day())
        except Exception:
            return None
    try:
        return core.parse_when(str(value))[0]
    except core.AnimError:
        return None


def _anim_time_range(layer, field, kind):
    """(minimo, maximo) como fechas del campo de tiempo y numero de valores no interpretables."""
    idx = layer.fields().indexOf(field)
    if kind == "numeric":
        mn, mx = layer.minimumAndMaximumValue(idx)
        try:
            mn, mx = int(mn), int(mx)
        except (TypeError, ValueError):
            raise core.AnimError(f"El campo '{field}' de '{layer.name()}' no tiene valores numericos.")
        if not (1000 <= mn <= 3000 and 1000 <= mx <= 3000):
            raise core.AnimError(f"El campo numerico '{field}' ({mn}..{mx}) no parece contener anos. Usa un campo de fecha o indica start/end.")
        return dt.date(mn, 1, 1), dt.date(mx, 1, 1), 0
    req = QgsFeatureRequest().setSubsetOfAttributes([field], layer.fields())
    req.setFlags(_no_geometry_flag())
    lo = hi = None
    bad = 0
    for i, feat in enumerate(layer.getFeatures(req)):
        if i >= MAX_SCAN_FEATURES:
            break
        d = _anim_to_date(feat[field])
        if d is None:
            bad += 1
            continue
        lo = d if lo is None or d < lo else lo
        hi = d if hi is None or d > hi else hi
    if lo is None:
        raise core.AnimError(f"No pude interpretar ningun valor de '{field}' en '{layer.name()}' como fecha.")
    return lo, hi, bad


def _anim_round(v):
    """Redondea y trata NaN como 'sin valor' (NaN != NaN daria falsos avisos de estilo distinto)."""
    try:
        v = float(v)
    except (TypeError, ValueError):
        return None
    return None if v != v else round(v, 6)


def _anim_raster_style_warnings(layers):
    """Avisa si los rasteres-epoca no comparten renderizador ni rango de valores."""
    sigs = {}
    for lyr in layers:
        if not isinstance(lyr, QgsRasterLayer):
            continue
        try:
            r = lyr.renderer()
            sig = [r.type()]
            if r.type() == "singlebandpseudocolor":
                sig += [_anim_round(r.classificationMin()), _anim_round(r.classificationMax())]
            elif r.type() == "singlebandgray":
                ce = r.contrastEnhancement()
                if ce is not None:
                    sig += [_anim_round(ce.minimumValue()), _anim_round(ce.maximumValue())]
            sigs[lyr.name()] = tuple(sig)
        except Exception:
            continue
    if len(set(sigs.values())) > 1:
        sample = "; ".join(f"{k}: {v}" for k, v in list(sigs.items())[:6])
        return [
            "Las epocas no comparten el mismo estilo (renderizador o minimo/maximo): los colores no seran comparables entre fotogramas. "
            "Aplica el mismo estilo a todas (copiar/pegar estilo de capa) antes de animar. Detalle: " + sample
        ]
    return []


def _anim_draw_box(painter, font, text, x, y, pad):
    fm = QFontMetrics(font)
    tw = fm.horizontalAdvance(text)
    th = fm.height()
    return tw + 2 * pad, th + pad, fm.ascent()


def _anim_draw_text(painter, W, H, text, position, font_px, kind="label"):
    font = QFont()
    font.setPixelSize(int(font_px))
    font.setBold(True)
    painter.setFont(font)
    pad = max(4, int(font_px) // 2)
    margin = max(6, int(font_px) // 2)
    w, h, ascent = _anim_draw_box(painter, font, text, 0, 0, pad)
    if kind == "title":
        x, y = (W - w) // 2, margin
    else:
        x = margin if position.endswith("left") else W - w - margin
        y = margin if position.startswith("top") else H - h - margin
    painter.setBrush(QColor(255, 255, 255, 215))
    painter.setPen(_enum(Qt, "PenStyle", "NoPen"))
    painter.drawRoundedRect(x, y, w, h, pad / 2, pad / 2)
    painter.setPen(QColor(30, 30, 30))
    painter.drawText(x + pad, y + pad // 2 + ascent, text)


# ------------------------------------------------------------------ mixin
class AnimationTools:
    """Mixin con el manejador _tool_animate_layers (se copia en ToolBox con install)."""

    def _tool_animate_layers(self, args):
        try:
            return self._anim_run(args)
        except core.AnimError as exc:
            raise ToolError(str(exc))

    # ---- planificacion ---------------------------------------------------
    def _anim_plan_epochs(self, args):
        items = args.get("epochs")
        explicit = bool(items)
        if not items:
            names = args.get("layers") or []
            if len(names) < 2:
                raise core.AnimError("El modo epochs necesita 'epochs' o al menos dos 'layers'.")
            items = [{"layer": n} for n in names]
        entries = []
        for it in items:
            if isinstance(it, str):
                it = {"layer": it}
            layer = find_layer(it["layer"])
            label = it.get("label") or core.epoch_label(layer.name())
            if not label:
                raise core.AnimError(
                    f"No pude deducir la epoca de '{layer.name()}'. Indica epochs=[{{layer, label}}] (p. ej. label '2020')."
                )
            entries.append((str(label), layer))
        if len(entries) < 2:
            raise core.AnimError("Hacen falta al menos dos epocas.")
        if not explicit:
            entries.sort(key=lambda e: core.sort_key(e[0]))
        labels = [e[0] for e in entries]
        warnings = []
        if len(set(labels)) != len(labels):
            warnings.append("Hay etiquetas de epoca repetidas: revisa que cada capa corresponda a una epoca distinta.")
        frames = [{"label": lab, "active": [lyr.id()], "filters": {}} for lab, lyr in entries]
        return [lyr for _, lyr in entries], frames, warnings, {"modo": "epochs"}, {"entries": entries}

    def _anim_plan_dates(self, args):
        names = args.get("layers") or []
        if not names:
            raise core.AnimError("El modo date_field necesita 'layers' (capas vectoriales).")
        field = args.get("time_field")
        if not field:
            raise core.AnimError("Indica 'time_field' (campo de fecha o de ano).")
        layers = [find_vector(n) for n in names]
        kinds = {}
        for lyr in layers:
            idx = lyr.fields().indexOf(field)
            if idx < 0:
                raise core.AnimError(f"El campo '{field}' no existe en '{lyr.name()}'. Campos: {', '.join(f.name() for f in lyr.fields())}")
            kinds[lyr.id()] = _anim_field_kind(lyr.fields()[idx])
        unit = core.normalize_unit(args.get("step_unit") or "year")
        step = args.get("step", 1)
        cumulative = args.get("cumulative", True)
        warnings = []

        if args.get("start") is not None and args.get("end") is not None:
            start, _ = core.parse_when(args["start"])
            end, _ = core.parse_when(args["end"])
        else:
            los, his, bad = [], [], 0
            for lyr in layers:
                lo, hi, b = _anim_time_range(lyr, field, kinds[lyr.id()])
                los.append(lo)
                his.append(hi)
                bad += b
            start = core.parse_when(args["start"])[0] if args.get("start") is not None else min(los)
            end = core.parse_when(args["end"])[0] if args.get("end") is not None else max(his)
            if bad:
                warnings.append(f"{bad} entidades con valor de tiempo nulo o no interpretable no saldran en ningun fotograma.")
        if unit == "year":
            start, end = start.replace(month=1, day=1), end.replace(month=1, day=1)
        elif unit == "month":
            start, end = start.replace(day=1), end.replace(day=1)
        times = core.plan_frames(start, end, step, unit)

        frames = []
        for t in times:
            filters = {}
            for lyr in layers:
                expr = core.build_filter(kinds[lyr.id()], field, t, step, unit, cumulative, memory=(lyr.providerType() == "memory"))
                filters[lyr.id()] = core.combine_subset(lyr.subsetString(), expr)
            frames.append({"label": core.frame_label(t, unit), "active": [l.id() for l in layers], "filters": filters})
        info = {"modo": "date_field", "campo": field, "tipos": {l.name(): kinds[l.id()] for l in layers}, "acumulativo": bool(cumulative),
                "paso": f"{int(step)} {unit}", "desde": core.frame_label(times[0], unit), "hasta": core.frame_label(times[-1], unit)}
        meta = {"times": times, "kinds": kinds, "field": field, "step": step, "unit": unit, "cumulative": bool(cumulative), "layers": layers}
        return layers, frames, warnings, info, meta

    # ---- grafica: validacion barata y calculo de series ---------------------
    def _anim_chart_plan(self, chart, mode, meta):
        """Valida la especificacion de grafica y resuelve capas/campos (sin recorrer datos)."""
        kind = str(chart.get("type") or "line").lower()
        if kind not in ("line", "area", "bar"):
            raise core.AnimError("chart.type debe ser line, area o bar.")
        plan = {"kind": kind, "explicit": bool(chart.get("data")), "scale": chart.get("scale", 1.0)}
        try:
            float(plan["scale"] if plan["scale"] is not None else 1.0)
        except (TypeError, ValueError):
            raise core.AnimError("chart.scale debe ser un numero (p. ej. 1e-6 para pasar m2 a km2).")
        if plan["explicit"]:
            return plan
        metric = chart.get("metric")
        if mode == "date_field":
            metric = metric or "count"
            base = core.normalize_agg(metric)
            plan["metric"] = metric
            if chart.get("layer"):
                lyr = find_vector(chart["layer"])
                idx = lyr.fields().indexOf(meta["field"])
                if idx < 0:
                    raise core.AnimError(f"La capa '{lyr.name()}' no tiene el campo de tiempo '{meta['field']}'.")
                plan["layers"] = [(lyr, _anim_field_kind(lyr.fields()[idx]))]
            else:
                plan["layers"] = [(l, meta["kinds"][l.id()]) for l in meta["layers"]]
            plan["field"] = chart.get("field")
            if base in ("sum", "mean") and metric not in ("area_km2", "length_km"):
                if not plan["field"]:
                    raise core.AnimError(f"La metrica '{metric}' necesita chart.field (campo numerico).")
                for lyr, _ in plan["layers"]:
                    idx = lyr.fields().indexOf(plan["field"])
                    if idx < 0:
                        raise core.AnimError(f"El campo '{plan['field']}' no existe en '{lyr.name()}'.")
                    if not lyr.fields()[idx].isNumeric():
                        raise core.AnimError(f"El campo '{plan['field']}' de '{lyr.name()}' no es numerico.")
            if metric in ("area_km2", "length_km"):
                for lyr, _ in plan["layers"]:
                    if lyr.geometryType() == 0 or (metric == "area_km2" and lyr.geometryType() != 2) or (metric == "length_km" and lyr.geometryType() == 0):
                        raise core.AnimError(f"La metrica '{metric}' no se puede calcular en '{lyr.name()}' (tipo de geometria).")
        else:
            entries = meta["entries"]
            any_raster = any(isinstance(l, QgsRasterLayer) for _, l in entries)
            metric = metric or ("sum" if any_raster else "count")
            core.normalize_agg(metric)
            if any_raster and metric in ("area_km2", "length_km"):
                raise core.AnimError("Para rasteres usa metric sum, mean o count (con chart.scale y chart.unit, p. ej. scale 1e-6 y unit km2 en GHS-BUILT-S).")
            plan["metric"] = metric
            plan["entries"] = entries
            plan["field"] = chart.get("field")
            plan["band"] = int(chart.get("band", 1))
            plan["zone"] = None
            if chart.get("zone_layer"):
                zone = find_vector(chart["zone_layer"])
                if zone.geometryType() != 2:
                    raise core.AnimError("chart.zone_layer debe ser una capa de poligonos.")
                plan["zone"] = zone
            for _, lyr in entries:
                if isinstance(lyr, QgsVectorLayer) and core.normalize_agg(metric) in ("sum", "mean") and metric not in ("area_km2", "length_km"):
                    if not plan["field"] or lyr.fields().indexOf(plan["field"]) < 0:
                        raise core.AnimError(f"La metrica '{metric}' necesita chart.field presente en '{lyr.name()}'.")
        return plan

    @staticmethod
    def _anim_distance_area(layer_crs):
        da = QgsDistanceArea()
        da.setSourceCrs(layer_crs, QgsProject.instance().transformContext())
        ell = QgsProject.instance().ellipsoid()
        if not ell or ell == "NONE":
            ell = "EPSG:7030"  # WGS84
        da.setEllipsoid(ell)
        return da

    @staticmethod
    def _anim_num(value):
        try:
            if value is None or value == NULL:
                return None
            return float(value)
        except (TypeError, ValueError):
            return None

    def _anim_records(self, layer, tfield, tkind, metric, vfield, warnings):
        """[(fecha|None, valor)] de cada entidad. tfield=None -> sin fecha (epocas)."""
        base = core.normalize_agg(metric)
        fields = [f for f in (tfield, vfield) if f]
        req = QgsFeatureRequest()
        if fields:
            req.setSubsetOfAttributes(fields, layer.fields())
        need_geom = metric in ("area_km2", "length_km")
        if not need_geom:
            req.setFlags(_no_geometry_flag())
        da = self._anim_distance_area(layer.crs()) if need_geom else None
        recs, truncated = [], False
        for i, feat in enumerate(layer.getFeatures(req)):
            if i >= MAX_SCAN_FEATURES:
                truncated = True
                break
            d = None
            if tfield:
                raw = feat[tfield]
                if tkind == "numeric":
                    y = self._anim_num(raw)
                    if y is None or not 1 <= y <= 9999:
                        continue
                    d = dt.date(int(y), 1, 1)
                else:
                    d = _anim_to_date(raw)
                if d is None:
                    continue
            if metric == "area_km2":
                g = feat.geometry()
                v = da.measureArea(g) / 1e6 if g is not None and not g.isNull() else None
            elif metric == "length_km":
                g = feat.geometry()
                v = da.measureLength(g) / 1000.0 if g is not None and not g.isNull() else None
            elif base == "count":
                v = 1.0
            else:
                v = self._anim_num(feat[vfield])
            recs.append((d, v))
        if truncated:
            warnings.append(f"La grafica de '{layer.name()}' se calculo con las primeras {MAX_SCAN_FEATURES} entidades.")
        return recs

    def _anim_vector_value(self, layer, plan, warnings):
        recs = [v for _, v in self._anim_records(layer, None, None, plan["metric"], plan.get("field"), warnings) if v is not None]
        base = core.normalize_agg(plan["metric"])
        if base == "count":
            return float(len(recs))
        if not recs:
            return None
        return sum(recs) / len(recs) if base == "mean" else sum(recs)

    def _anim_raster_value(self, layer, plan, rect, crs):
        band = plan["band"]
        base = core.normalize_agg(plan["metric"])
        total = count = None
        zone = plan.get("zone")
        if zone is not None:
            import processing

            ctx = QgsProcessingContext()
            ctx.setProject(QgsProject.instance())
            res = processing.run(
                "native:zonalstatisticsfb",
                {"INPUT": zone, "INPUT_RASTER": layer, "RASTER_BAND": band, "COLUMN_PREFIX": "_", "STATISTICS": [0, 1], "OUTPUT": "TEMPORARY_OUTPUT"},
                context=ctx,
            )
            out = res["OUTPUT"]
            out = ctx.getMapLayer(out) if isinstance(out, str) else out
            if out is None:
                raise core.AnimError(f"Estadistica zonal sin resultado para '{layer.name()}'.")
            total = sum(v for v in (self._anim_num(f["_sum"]) for f in out.getFeatures()) if v is not None)
            count = sum(v for v in (self._anim_num(f["_count"]) for f in out.getFeatures()) if v is not None)
        else:
            r = QgsRectangle(rect)
            if layer.crs() != crs:
                r = QgsCoordinateTransform(crs, layer.crs(), QgsProject.instance()).transformBoundingBox(r)
            try:
                flag = QgsRasterBandStats.All
            except AttributeError:
                flag = Qgis.RasterBandStatistic.All
            st = layer.dataProvider().bandStatistics(band, flag, r, 0)
            total, count = st.sum, st.elementCount
        if base == "count":
            return float(count)
        if base == "mean":
            return total / count if count else None
        return float(total)

    def _anim_chart_series(self, plan, chart, frames, meta, rect, crs, warnings):
        labels = [f["label"] for f in frames]
        if plan["explicit"]:
            series = core.align_explicit(chart["data"], labels)
        elif "layers" in plan:  # date_field
            series = []
            for lyr, tkind in plan["layers"]:
                recs = self._anim_records(lyr, meta["field"], tkind, plan["metric"], plan.get("field"), warnings)
                vals = core.compute_series(recs, meta["times"], meta["step"], meta["unit"], meta["cumulative"], plan["metric"])
                series.append({"name": lyr.name(), "values": vals})
        else:  # epochs
            vals = []
            for _, lyr in plan["entries"]:
                if isinstance(lyr, QgsRasterLayer):
                    vals.append(self._anim_raster_value(lyr, plan, rect, crs))
                else:
                    vals.append(self._anim_vector_value(lyr, plan, warnings))
            series = [{"name": chart.get("label") or chart.get("title") or "Serie", "values": vals}]
        if plan.get("scale") not in (None, 1, 1.0):
            for s in series:
                s["values"] = core.scale_series(s["values"], plan["scale"])
        names = chart.get("names")
        if isinstance(names, list):
            for s, nm in zip(series, names):
                s["name"] = str(nm)
        colors = chart.get("colors")
        if isinstance(colors, list):
            for s, col in zip(series, colors):
                c = QColor(str(col))
                if c.isValid():
                    s["color"] = (c.red(), c.green(), c.blue())
        if all(v is None for s in series for v in s["values"]):
            raise core.AnimError("La grafica no tiene ningun valor: revisa metric, field y el campo de tiempo.")
        return series

    # ---- leyenda y escala ------------------------------------------------
    def _anim_legend_image(self, layers, title, dpi):
        """Leyenda fija de QGIS como imagen PIL RGBA (se renderiza una vez con QgsLegendRenderer)."""
        import tempfile

        from PIL import Image

        root = QgsLayerTree()
        keep = []  # copias de las capas: deben vivir hasta terminar de dibujar la leyenda
        single = title and len(layers) == 1
        for lyr in layers:
            if single:
                lyr = lyr.clone()  # el nombre mostrado cambia solo en la copia, nunca en la capa del proyecto
                lyr.setName(title)
                keep.append(lyr)
            root.addLayer(lyr)
        model = QgsLayerTreeModel(root)
        settings = QgsLegendSettings()
        settings.setTitle(title if title and not single else "")
        renderer = QgsLegendRenderer(model, settings)
        scale = dpi / 25.4  # pixeles por mm
        fmt = _enum(QImage, "Format", "Format_ARGB32_Premultiplied")
        probe = QImage(8, 8, fmt)
        p0 = QPainter(probe)
        ctx0 = QgsRenderContext.fromQPainter(p0)
        ctx0.setScaleFactor(scale)
        size = renderer.minimumSize(ctx0)
        p0.end()
        pad = 2.0  # mm
        w_mm, h_mm = size.width() + 2 * pad, size.height() + 2 * pad
        if w_mm <= 2 * pad + 1 or h_mm <= 2 * pad + 1:
            raise core.AnimError("la leyenda salio vacia (las capas no tienen simbologia legible)")
        img = QImage(QSize(max(20, int(w_mm * scale)), max(20, int(h_mm * scale))), fmt)
        img.fill(QColor(255, 255, 255, 235))
        painter = QPainter(img)
        painter.setRenderHint(_enum(QPainter, "RenderHint", "Antialiasing"), True)
        ctx = QgsRenderContext.fromQPainter(painter)
        ctx.setScaleFactor(scale)
        painter.scale(scale, scale)
        painter.translate(pad, pad)
        renderer.drawLegend(ctx)
        painter.end()
        fd, path = tempfile.mkstemp(suffix=".png")
        os.close(fd)
        try:
            if not img.save(path, "PNG"):
                raise core.AnimError("No se pudo guardar la leyenda.")
            with Image.open(path) as im:
                return im.convert("RGBA").copy()
        finally:
            try:
                os.remove(path)
            except OSError:
                pass

    @staticmethod
    def _anim_meters_per_pixel(ms, crs, width_px):
        ext = ms.visibleExtent()
        da = QgsDistanceArea()
        da.setSourceCrs(crs, QgsProject.instance().transformContext())
        ell = QgsProject.instance().ellipsoid()
        da.setEllipsoid(ell if ell and ell != "NONE" else "EPSG:7030")
        cy = ext.center().y()
        dist = da.measureLine(QgsPointXY(ext.xMinimum(), cy), QgsPointXY(ext.xMaximum(), cy))
        return dist / float(width_px) if width_px else 0.0

    # ---- ejecucion -------------------------------------------------------
    def _anim_run(self, args):
        formats = args.get("formats") or ["gif"]
        if isinstance(formats, str):
            formats = [formats]
        formats = [str(f).lower() for f in formats]
        if not formats or any(f not in ("gif", "mp4") for f in formats):
            raise core.AnimError("formats solo admite 'gif' y/o 'mp4'.")
        try:
            import PIL  # noqa: F401
        except ImportError:
            raise core.AnimError("Falta Pillow en el Python de QGIS (OSGeo4W Shell: python -m pip install pillow).")
        ffmpeg = core.find_ffmpeg() if "mp4" in formats else None
        if "mp4" in formats and not ffmpeg and formats == ["mp4"]:
            raise core.AnimError("No se encontro ffmpeg para generar el MP4. Pide solo 'gif' o instala ffmpeg (OSGeo4W o PATH).")

        mode = args.get("mode") or ("epochs" if args.get("epochs") else "date_field")
        if mode == "epochs":
            animated, frames, warnings, info, meta = self._anim_plan_epochs(args)
        elif mode == "date_field":
            animated, frames, warnings, info, meta = self._anim_plan_dates(args)
        else:
            raise core.AnimError("mode debe ser 'date_field' o 'epochs'.")
        n = len(frames)
        if n < 2:
            raise core.AnimError("La animacion necesita al menos 2 fotogramas.")
        if n > core.MAX_FRAMES:
            raise core.AnimError(f"Demasiados fotogramas ({n}; maximo {core.MAX_FRAMES}).")
        labels = [f["label"] for f in frames]
        by_id = {l.id(): l for l in animated}
        if mode == "epochs":
            warnings += _anim_raster_style_warnings(animated)

        canvas = self.iface.mapCanvas()
        crs = canvas.mapSettings().destinationCrs()
        if args.get("static_layers") is not None:
            static = [find_layer(x) for x in args["static_layers"]]
        else:
            static = [l for l in canvas.layers() if l.id() not in by_id]
        static = [l for l in static if l.id() not in by_id]

        rect = self._anim_extent(args, canvas, crs)

        # ---- diseno: lienzo, panel, grafica, overlays
        chart_arg = args.get("chart")
        if chart_arg is not None and not isinstance(chart_arg, dict):
            raise core.AnimError("chart debe ser un objeto {type, metric, field, ...}.")
        layout = args.get("layout") or ("chart_right" if chart_arg else "map")
        if layout not in core.LAYOUTS:
            raise core.AnimError(f"layout debe ser uno de {', '.join(core.LAYOUTS)}.")
        if chart_arg and layout == "map":
            raise core.AnimError("chart necesita layout 'chart_right' o 'chart_bottom'.")
        panel_mode = layout != "map"
        theme = args.get("theme") or "light"
        if theme not in lay.THEMES:
            raise core.AnimError("theme debe ser 'light' o 'dark'.")
        aspect = core.parse_aspect(args["aspect"]) if args.get("aspect") is not None else (16 / 9 if panel_mode else None)
        sizes = core.layout_sizes(layout, args.get("width", 1280 if panel_mode else 960), rect.height() / rect.width(), n, aspect, args.get("panel_ratio"))
        width, height = sizes["map"]
        total_w, total_h = sizes["total"]
        title = (args.get("title") or "").strip()
        subtitle = (args.get("subtitle") or "").strip()
        source = (args.get("source") or "").strip()
        projected_from = args.get("projected_from")
        if projected_from is not None and str(projected_from) not in labels:
            warnings.append(f"projected_from '{projected_from}' no coincide con ninguna etiqueta ({labels[0]}..{labels[-1]}); se ignora.")
            projected_from = None
        want_legend = bool(args.get("legend", panel_mode))
        want_scale = bool(args.get("scale_bar", panel_mode))
        want_north = bool(args.get("north_arrow", panel_mode))
        legend_position = args.get("legend_position") or "top_left"
        if legend_position not in LABEL_POSITIONS:
            raise core.AnimError(f"legend_position debe ser uno de {', '.join(LABEL_POSITIONS)}.")
        if panel_mode and not chart_arg and not title:
            raise core.AnimError("Con layout de panel indica 'chart' (grafica) y/o 'title'.")
        chart_plan = self._anim_chart_plan(chart_arg, mode, meta) if chart_arg else None

        bg_arg = args.get("background")
        if bg_arg:
            bg = QColor(str(bg_arg))
            if not bg.isValid():
                raise core.AnimError(f"Color de fondo no valido: {bg_arg!r}")
        elif theme == "dark":
            t = lay.THEMES["dark"]["bg"]
            bg = QColor(t[0], t[1], t[2])
        else:
            bg = QColor("#ffffff")
        position = args.get("label_position") or "bottom_right"
        if position not in LABEL_POSITIONS:
            raise core.AnimError(f"label_position debe ser uno de {', '.join(LABEL_POSITIONS)}.")
        font_px = int(args.get("font_size") or max(14, width // 24))
        template = args.get("label_template") or "{label}"
        show_label = args.get("show_label", not panel_mode)
        dpi = max(48, min(int(args.get("dpi") or 96), 300))
        fps = args.get("fps", 2)
        hold = args.get("hold_last_s", 2.0)
        core._durations(n, fps, hold)  # valida fps/hold antes de renderizar

        folder = geodata.data_dir("downloads")
        base = geodata.safe_filename(os.path.splitext(args.get("output_name") or "animacion")[0], "animacion")
        gif_path = core.unique_path(os.path.join(folder, base + ".gif")) if "gif" in formats else None
        mp4_path = core.unique_path(os.path.join(folder, base + ".mp4")) if "mp4" in formats else None
        frames_dir = core.unique_path(os.path.join(folder, base + "_fotogramas"))

        summary = (
            f"{n} fotogramas de {total_w}x{total_h} px ({frames[0]['label']} -> {frames[-1]['label']}) -> "
            f"{' + '.join(f.upper() for f in formats)}\n{args.get('reason', '')}"
        ).strip()
        detail = json.dumps(
            {
                **info,
                "capas_animadas": [l.name() for l in animated],
                "capas_fijas": [l.name() for l in static],
                "diseno": {
                    "layout": layout, "tema": theme, "lienzo_px": [total_w, total_h], "mapa_px": [width, height],
                    "grafica": ({k: chart_arg.get(k) for k in ("type", "metric", "field", "layer", "zone_layer", "unit", "scale") if chart_arg.get(k) is not None} if chart_arg else None),
                    "leyenda": want_legend, "barra_escala": want_scale, "norte": want_north, "proyeccion_desde": projected_from,
                },
                "extension": [round(rect.xMinimum(), 5), round(rect.yMinimum(), 5), round(rect.xMaximum(), 5), round(rect.yMaximum(), 5)],
                "salida": [p for p in (gif_path, mp4_path) if p],
                "filtros_primer_fotograma": frames[0]["filters"] and {by_id[k].name(): v for k, v in frames[0]["filters"].items()},
                "filtros_ultimo_fotograma": frames[-1]["filters"] and {by_id[k].name(): v for k, v in frames[-1]["filters"].items()},
                "nota": "Durante el renderizado se aplican filtros temporales a las capas animadas; se restauran al terminar. Las estadisticas de la grafica recorren las entidades o rasteres una vez. QGIS queda ocupado unos segundos.",
            },
            ensure_ascii=False,
            indent=2,
            default=str,
        )
        if not getattr(self, "auto_animate", False):
            ok, remember = self.confirm("Generar animacion", summary, detail, True)
            if not ok:
                raise ToolError("El usuario rechazo generar la animacion. No lo reintentes sin preguntar.")
            if remember:
                self.auto_animate = True

        # ---- mapa
        order = list(QgsProject.instance().layerTreeRoot().layerOrder())
        order_ids = {l.id() for l in order}
        extra = [l for l in animated + static if l.id() not in order_ids]
        ms = QgsMapSettings()
        ms.setDestinationCrs(crs)
        ms.setTransformContext(QgsProject.instance().transformContext())
        ms.setOutputSize(QSize(width, height))
        ms.setOutputDpi(dpi)
        ms.setExtent(rect)
        ms.setBackgroundColor(bg)
        try:
            ms.setLabelingEngineSettings(QgsProject.instance().labelingEngineSettings())
        except Exception:
            pass
        try:
            ms.setFlag(Qgis.MapSettingsFlag.Antialiasing, True)
        except Exception:
            try:
                ms.setFlag(QgsMapSettings.Antialiasing, True)
            except Exception:
                pass
        fmt = _enum(QImage, "Format", "Format_ARGB32_Premultiplied")
        aa = _enum(QPainter, "RenderHint", "Antialiasing")

        # ---- grafica, leyenda, escala y compositor (una sola vez)
        composer, series_summary = None, None
        chart_cfg = None
        if chart_plan is not None:
            series = self._anim_chart_series(chart_plan, chart_arg, frames, meta, rect, crs, warnings)
            show_counter = chart_arg.get("show_counter", len(series) == 1)
            chart_cfg = lay.prepare_chart(
                {
                    "kind": chart_plan["kind"], "series": series, "unit": str(chart_arg.get("unit") or ""),
                    "decimals": chart_arg.get("decimals"), "y_min": chart_arg.get("y_min"), "ghost": chart_arg.get("ghost", True),
                    "show_counter": bool(show_counter), "show_change": chart_arg.get("show_change", True),
                    "counter_label": chart_arg.get("label") or chart_arg.get("title"),
                },
                labels, projected_from,
            )
            series_summary = {s["name"]: [s["values"][0], s["values"][-1]] for s in series}
        legend_img = None
        if want_legend:
            if args.get("legend_layers") is not None:
                leg_layers = [find_layer(x) for x in args["legend_layers"]]
            elif mode == "epochs":
                leg_layers = [animated[0]]
            else:
                leg_layers = list(animated)
            leg_title = args.get("legend_title") or (None if mode == "date_field" else (subtitle or title or None))
            try:
                legend_img = self._anim_legend_image(leg_layers, leg_title, max(60, min(int(width / 9), 170)))
            except Exception as exc:
                warnings.append(f"No se pudo generar la leyenda ({exc}); se omite.")
        mpp = self._anim_meters_per_pixel(ms, crs, width) if want_scale else 0.0
        proj_idx = chart_cfg.get("projected_idx") if chart_cfg else (labels.index(str(projected_from)) if projected_from is not None else None)
        overlays_needed = bool(legend_img is not None or (want_scale and mpp > 0) or want_north or (source and not panel_mode))
        if panel_mode or overlays_needed:
            cfg = {
                "theme": theme, "orientation": "right" if layout == "chart_right" else "bottom", "labels": labels, "chart": chart_cfg,
                "projected_idx": proj_idx, "title": title if panel_mode else "", "subtitle": subtitle if panel_mode else "",
                "source": source if panel_mode else "", "source_on_map": source if not panel_mode else "",
                "map_size": (width, height), "total": (total_w, total_h), "panel": sizes["panel"],
                "legend_img": legend_img, "legend_position": legend_position, "legend_scale": float(args.get("legend_scale", 1.0)),
                "scale_bar": {"m_per_px": mpp} if (want_scale and mpp > 0) else None, "north_arrow": want_north,
            }
            try:
                composer = lay.Composer(cfg)
            except lay.LayoutError as exc:
                raise core.AnimError(str(exc))

        originals = {l.id(): l.subsetString() for l in animated if isinstance(l, QgsVectorLayer)}
        os.makedirs(frames_dir, exist_ok=True)
        paths, steps, render_errors = [], [], []
        empty = []
        t0 = time.time()
        try:
            for i, fr in enumerate(frames, start=1):
                counts = {}
                for lid, expr in fr["filters"].items():
                    lyr = by_id[lid]
                    if not lyr.setSubsetString(expr):
                        raise core.AnimError(
                            f"El proveedor de '{lyr.name()}' ({lyr.providerType()}) rechazo el filtro temporal: {expr}. "
                            "Si la capa esta en edicion, guarda y cierra la edicion; si el formato no admite filtros, exportala a GeoPackage y vuelve a intentarlo."
                        )
                    counts[lyr.name()] = lyr.featureCount()
                if fr["filters"] and all(c == 0 for c in counts.values()):
                    empty.append(fr["label"])
                ids = set(fr["active"]) | {l.id() for l in static}
                layers_now = [l for l in order if l.id() in ids] + [l for l in extra if l.id() in ids]
                ms.setLayers(layers_now)

                img = QImage(QSize(width, height), fmt)
                img.fill(bg)
                painter = QPainter(img)
                painter.setRenderHint(aa, True)
                job = QgsMapRendererCustomPainterJob(ms, painter)
                job.start()
                job.waitForFinished()
                if i == 1:
                    try:
                        render_errors = [str(e.message) for e in job.errors()][:5]
                    except Exception:
                        pass
                if title and not panel_mode:
                    _anim_draw_text(painter, width, height, title, "top_left", font_px, kind="title")
                if show_label:
                    text = template.replace("{label}", fr["label"])
                    if proj_idx is not None and i - 1 >= proj_idx:
                        text += " (proy.)"
                    _anim_draw_text(painter, width, height, text, position, font_px)
                painter.end()
                path = os.path.join(frames_dir, f"frame_{i:04d}.png")
                if not img.save(path, "PNG"):
                    raise core.AnimError(f"No se pudo escribir el fotograma {path}.")
                if composer is not None:
                    from PIL import Image

                    with Image.open(path) as im:
                        map_img = im.convert("RGB")
                    composer.compose(map_img, i - 1).save(path, "PNG")
                paths.append(path)
                steps.append({"etiqueta": fr["label"], **({"entidades": counts} if counts else {})})
        except BaseException:
            shutil.rmtree(frames_dir, ignore_errors=True)  # fotogramas parciales
            raise
        finally:
            for lid, orig in originals.items():
                try:
                    by_id[lid].setSubsetString(orig)
                except Exception:
                    pass
        render_s = time.time() - t0

        out = {"status": "ok", **info, "fotogramas": n, "tamano_px": [total_w, total_h], "capas_animadas": [l.name() for l in animated],
               "capas_fijas": [l.name() for l in static], "pasos": steps[:60]}
        if len(steps) > 60:
            out["pasos_nota"] = f"Se muestran 60 de {n} pasos."
        if series_summary:
            out["grafica"] = {"tipo": chart_plan["kind"], "metrica": chart_plan.get("metric", "datos propios"), "unidad": chart_cfg.get("unit", ""), "primero_ultimo": series_summary}
        out["diseno"] = {"layout": layout, "tema": theme, "leyenda": legend_img is not None, "barra_escala": bool(want_scale and mpp > 0), "norte": want_north}
        try:
            if gif_path:
                core.assemble_gif(paths, gif_path, fps=fps, loop=args.get("loop", True), hold_last_s=hold)
                out["gif"] = gif_path
                out["gif_mb"] = round(os.path.getsize(gif_path) / 1e6, 2)
            if mp4_path:
                try:
                    core.encode_mp4(frames_dir, mp4_path, fps=fps, hold_last_s=hold, ffmpeg=ffmpeg)
                    out["mp4"] = mp4_path
                    out["mp4_mb"] = round(os.path.getsize(mp4_path) / 1e6, 2)
                except core.AnimError as exc:
                    if not gif_path:
                        raise
                    warnings.append("MP4 no generado: " + str(exc))
        except core.AnimError as exc:
            # los fotogramas se conservan para no perder el renderizado
            raise core.AnimError(f"{exc} Los fotogramas PNG quedaron en {frames_dir}")
        if args.get("keep_frames"):
            out["carpeta_fotogramas"] = frames_dir
        else:
            shutil.rmtree(frames_dir, ignore_errors=True)
        if empty:
            warnings.append(f"Fotogramas sin ninguna entidad: {', '.join(empty[:10])}. Revisa start/end y el campo de tiempo.")
        if render_errors:
            warnings.append("Errores de renderizado en el primer fotograma: " + " | ".join(render_errors))
        if warnings:
            out["avisos"] = warnings
        out["tiempo_s"] = {"render": round(render_s, 1), "total": round(time.time() - t0, 1)}
        return _dump(out, 7000)

    def _anim_extent(self, args, canvas, crs):
        ext = args.get("extent")
        if ext:
            try:
                x0, y0, x1, y1 = [float(v) for v in ext]
            except (TypeError, ValueError):
                raise core.AnimError("extent debe ser [xmin, ymin, xmax, ymax] numerico.")
            if x1 <= x0 or y1 <= y0:
                raise core.AnimError("extent no valido: xmax>xmin e ymax>ymin.")
            return QgsRectangle(x0, y0, x1, y1)
        if args.get("extent_layer"):
            lyr = find_layer(args["extent_layer"])
            rect = lyr.extent()
            if lyr.crs() != crs:
                rect = QgsCoordinateTransform(lyr.crs(), crs, QgsProject.instance()).transformBoundingBox(rect)
            rect.scale(1.05)
            return rect
        return QgsRectangle(canvas.extent())


def install(toolbox_cls):
    """Copia los manejadores de AnimationTools en ToolBox."""
    for key, value in AnimationTools.__dict__.items():
        if not key.startswith("__"):
            setattr(toolbox_cls, key, value)
