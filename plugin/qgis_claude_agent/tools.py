"""Herramientas que Claude puede invocar dentro de QGIS.

Todas se ejecutan en el hilo principal (los objetos de QGIS no son
thread-safe). Las que pueden modificar datos o ejecutar codigo piden
confirmacion al usuario mediante el callback `confirm`.
"""
import contextlib
import io
import json
import os
import statistics
import traceback
from collections import Counter

from qgis.PyQt.QtCore import QObject, pyqtSignal
from qgis.core import (
    NULL,
    Qgis,
    QgsApplication,
    QgsExpression,
    QgsFeatureRequest,
    QgsMapLayer,
    QgsProcessingContext,
    QgsProcessingDestinationParameter,
    QgsProcessingAlgRunnerTask,
    QgsProcessingFeedback,
    QgsProcessingParameterDefinition,
    QgsProcessingParameterEnum,
    QgsProject,
    QgsRasterLayer,
    QgsVectorLayer,
    QgsWkbTypes,
)

GROUP_NAME = "Claude"
WRITE_TOOLS = {"run_processing_algorithm", "run_pyqgis", "add_layer"}
MAX_RESULT_CHARS = 20000
MAX_ROWS = 200
STATS_FEATURE_CAP = 500000

LAYER_PARAM_TYPES = {"source", "vector", "raster", "layer", "mesh", "pointcloud", "vectortile"}
MULTI_LAYER_PARAM_TYPES = {"multilayer"}


class ToolError(Exception):
    """Error esperado: se devuelve al modelo como resultado de herramienta."""


class RichResult:
    """Resultado de herramienta con texto e imagenes (dicts {'media_type','data'} en base64)."""

    def __init__(self, text, images=None):
        self.text = text
        self.images = images or []

    def __str__(self):
        return self.text

    def blocks(self):
        out = [{"type": "text", "text": self.text}]
        for img in self.images:
            out.append({"type": "image", "source": {"type": "base64", "media_type": img["media_type"], "data": img["data"]}})
        return out


class PendingTool(QObject):
    """Resultado diferido de una herramienta que corre en segundo plano."""

    finished = pyqtSignal(str, bool)
    progress = pyqtSignal(float)

    def __init__(self, cancel_fn=None):
        super().__init__()
        self._cancel_fn = cancel_fn
        self._result = None
        self.keepalive = None

    def complete(self, text, is_error):
        if self._result is None:
            self._result = (text, is_error)
            self.finished.emit(text, is_error)

    def on_done(self, callback):
        if self._result is not None:
            callback(*self._result)
        else:
            self.finished.connect(callback)

    def relay_progress(self, value):
        self.progress.emit(float(value))

    def cancel(self):
        if self._cancel_fn is not None:
            try:
                self._cancel_fn()
            except Exception:
                pass
        self.complete("Cancelado por el usuario.", True)


class _CollectingFeedback(QgsProcessingFeedback):
    def __init__(self):
        super().__init__()
        self.log = []

    def pushInfo(self, info):
        self.log.append(info)

    def pushWarning(self, warning):
        self.log.append("AVISO: " + warning)

    def reportError(self, error, fatalError=False):
        self.log.append("ERROR: " + error)


def add_result_layer(layer):
    """Anade un resultado al proyecto dentro del grupo 'Claude' (arriba del arbol)."""
    prj = QgsProject.instance()
    root = prj.layerTreeRoot()
    group = root.findGroup(GROUP_NAME) or root.insertGroup(0, GROUP_NAME)
    prj.addMapLayer(layer, False)
    group.insertLayer(0, layer)
    return layer


# ---------------------------------------------------------------- utilidades
def _dump(obj, limit=MAX_RESULT_CHARS):
    text = json.dumps(obj, ensure_ascii=False, default=str, indent=None)
    if len(text) > limit:
        text = text[:limit] + f"... [truncado a {limit} caracteres de {len(text)}]"
    return text


def _py(value):
    """Convierte valores QVariant/Qt a tipos serializables."""
    if value is None:
        return None
    try:
        if value == NULL:
            return None
    except Exception:
        pass
    if hasattr(value, "toString") and not isinstance(value, str):
        try:
            return value.toString()
        except Exception:
            return str(value)
    return value


def _no_geometry_flag():
    try:
        return QgsFeatureRequest.NoGeometry
    except AttributeError:
        return Qgis.FeatureRequestFlag.NoGeometry


def _param_flag(param, name):
    try:
        return bool(param.flags() & getattr(QgsProcessingParameterDefinition, "Flag" + name))
    except AttributeError:
        return bool(param.flags() & getattr(Qgis.ProcessingParameterFlag, name))


def _geom_name(layer):
    try:
        return QgsWkbTypes.displayString(layer.wkbType())
    except Exception:
        return str(layer.geometryType())


def _crs_info(crs):
    if not crs or not crs.isValid():
        return None
    try:
        units = Qgis.DistanceUnit(crs.mapUnits()).name
    except Exception:
        units = str(crs.mapUnits())
    return {"authid": crs.authid(), "description": crs.description(), "units": units}


def _extent_info(rect):
    if rect is None or rect.isNull():
        return None
    return [rect.xMinimum(), rect.yMinimum(), rect.xMaximum(), rect.yMaximum()]


def find_layer(ref):
    prj = QgsProject.instance()
    layer = prj.mapLayer(ref)
    if layer is not None:
        return layer
    matches = prj.mapLayersByName(ref)
    if not matches:
        matches = [l for l in prj.mapLayers().values() if l.name().lower() == str(ref).lower()]
    if len(matches) == 1:
        return matches[0]
    if len(matches) > 1:
        ids = ", ".join(f"{l.name()} ({l.id()})" for l in matches)
        raise ToolError(f"Hay varias capas llamadas '{ref}': {ids}. Usa el id.")
    names = ", ".join(l.name() for l in prj.mapLayers().values()) or "(el proyecto no tiene capas)"
    raise ToolError(f"No existe la capa '{ref}'. Capas disponibles: {names}")


def find_vector(ref):
    layer = find_layer(ref)
    if not isinstance(layer, QgsVectorLayer):
        raise ToolError(f"La capa '{layer.name()}' no es vectorial.")
    return layer


def _layer_summary(layer):
    info = {"id": layer.id(), "name": layer.name(), "crs": layer.crs().authid()}
    if isinstance(layer, QgsVectorLayer):
        info.update(
            type="vector",
            geometry=_geom_name(layer),
            features=layer.featureCount(),
            selected=layer.selectedFeatureCount(),
            provider=layer.providerType(),
        )
    elif isinstance(layer, QgsRasterLayer):
        info.update(type="raster", bands=layer.bandCount(), size=[layer.width(), layer.height()])
    else:
        info["type"] = "other"
    return info


def project_context():
    """Resumen corto del proyecto para el prompt de sistema."""
    prj = QgsProject.instance()
    layers = [_layer_summary(l) for l in list(prj.mapLayers().values())[:40]]
    ctx = {
        "project_title": prj.title() or None,
        "project_file": prj.fileName() or None,
        "project_crs": _crs_info(prj.crs()),
        "layers": layers,
    }
    return _dump(ctx, 6000)


# --------------------------------------------------------------- esquemas
TOOL_SCHEMAS = [
    {
        "name": "get_project_info",
        "description": "Devuelve el estado del proyecto QGIS: CRS, capas (id, nombre, tipo, geometria, numero de entidades, seleccion) y extension del mapa.",
        "input_schema": {"type": "object", "properties": {}},
    },
    {
        "name": "get_layer_details",
        "description": "Detalles de una capa: CRS, extension, campos y tipos, y una muestra de atributos (vectorial) o bandas y estadisticas (raster).",
        "input_schema": {
            "type": "object",
            "properties": {
                "layer": {"type": "string", "description": "Nombre o id de la capa"},
                "sample_rows": {"type": "integer", "description": "Filas de muestra (0-20, por defecto 5)"},
            },
            "required": ["layer"],
        },
    },
    {
        "name": "get_field_statistics",
        "description": "Estadisticas de un campo vectorial. Numerico: n, nulos, min, max, media, mediana, desviacion, cuartiles, suma. Texto: valores unicos y frecuencias principales.",
        "input_schema": {
            "type": "object",
            "properties": {
                "layer": {"type": "string"},
                "field": {"type": "string"},
                "selected_only": {"type": "boolean", "description": "Solo entidades seleccionadas"},
            },
            "required": ["layer", "field"],
        },
    },
    {
        "name": "query_features",
        "description": "Consulta entidades de una capa vectorial con una expresion QGIS (ej. \"poblacion\" > 1000 AND \"tipo\" = 'urbano'). Devuelve atributos (y opcionalmente geometria WKT truncada). Maximo 200 filas.",
        "input_schema": {
            "type": "object",
            "properties": {
                "layer": {"type": "string"},
                "expression": {"type": "string", "description": "Filtro en sintaxis de expresiones QGIS. Vacio = todas"},
                "fields": {"type": "array", "items": {"type": "string"}, "description": "Campos a devolver. Vacio = todos"},
                "limit": {"type": "integer", "description": "Maximo de filas (por defecto 20, tope 200)"},
                "selected_only": {"type": "boolean"},
                "include_geometry_wkt": {"type": "boolean"},
            },
            "required": ["layer"],
        },
    },
    {
        "name": "select_features",
        "description": "Selecciona entidades de una capa con una expresion QGIS (expresion vacia = deseleccionar) y opcionalmente hace zoom a ellas.",
        "input_schema": {
            "type": "object",
            "properties": {
                "layer": {"type": "string"},
                "expression": {"type": "string"},
                "zoom": {"type": "boolean"},
            },
            "required": ["layer", "expression"],
        },
    },
    {
        "name": "map_control",
        "description": "Controla el mapa: zoom_to_layer, zoom_to_selection, set_visibility (con 'visible'), set_active_layer, refresh.",
        "input_schema": {
            "type": "object",
            "properties": {
                "action": {"type": "string", "enum": ["zoom_to_layer", "zoom_to_selection", "set_visibility", "set_active_layer", "refresh"]},
                "layer": {"type": "string"},
                "visible": {"type": "boolean"},
            },
            "required": ["action"],
        },
    },
    {
        "name": "add_layer",
        "description": "Anade una capa al proyecto desde una ruta de archivo o URI. Detecta vectorial/raster automaticamente salvo que se indique 'provider' (ogr, gdal, wms, postgres, delimitedtext...).",
        "input_schema": {
            "type": "object",
            "properties": {
                "source": {"type": "string", "description": "Ruta o URI de la fuente de datos"},
                "name": {"type": "string"},
                "provider": {"type": "string"},
            },
            "required": ["source"],
        },
    },
    {
        "name": "list_processing_algorithms",
        "description": "Busca algoritmos de Processing por palabras (id, nombre, grupo o etiquetas). Devuelve hasta 25 coincidencias.",
        "input_schema": {
            "type": "object",
            "properties": {"search": {"type": "string"}, "limit": {"type": "integer"}},
            "required": ["search"],
        },
    },
    {
        "name": "get_algorithm_help",
        "description": "Parametros (nombre, tipo, opcional, valor por defecto, opciones de enumerados) y salidas de un algoritmo de Processing. Consultalo SIEMPRE antes de ejecutar un algoritmo que no conozcas.",
        "input_schema": {
            "type": "object",
            "properties": {"algorithm_id": {"type": "string", "description": "Ej. native:buffer"}},
            "required": ["algorithm_id"],
        },
    },
    {
        "name": "run_processing_algorithm",
        "description": "Ejecuta un algoritmo de Processing. En parametros de capa puedes usar el nombre o id de la capa del proyecto. Las salidas no indicadas se crean como capas temporales y se cargan en el proyecto. Pide confirmacion al usuario.",
        "input_schema": {
            "type": "object",
            "properties": {
                "algorithm_id": {"type": "string"},
                "parameters": {"type": "object", "description": "Diccionario nombre->valor segun get_algorithm_help"},
                "reason": {"type": "string", "description": "Una frase que explique al usuario por que se ejecuta"},
            },
            "required": ["algorithm_id", "parameters"],
        },
    },
    {
        "name": "run_pyqgis",
        "description": "Ejecuta codigo PyQGIS arbitrario en el hilo principal. Variables disponibles: iface, project (QgsProject.instance()), processing, y todo qgis.core. Usa print() para mostrar salida y asigna a 'result' un valor final. Pide confirmacion mostrando el codigo. Usalo solo si no basta con las otras herramientas.",
        "input_schema": {
            "type": "object",
            "properties": {
                "code": {"type": "string"},
                "description": {"type": "string", "description": "Que hace el codigo, en una frase"},
            },
            "required": ["code", "description"],
        },
    },
]


# ---------------------------------------------------------------- ToolBox
class ToolBox:
    def __init__(self, iface, confirm):
        """confirm(title, summary, detail, allow_remember) -> (ok, remember)."""
        self.iface = iface
        self.confirm = confirm
        self.ask_login = None      # callable(titulo, motivo) -> (usuario, contrasena, guardar) | None; lo define el dock
        self.auto_processing = False

    # ------------------------------------------------------------ dispatch
    def schemas(self):
        from . import capabilities, providers, settings, webtools

        out = list(TOOL_SCHEMAS)
        if settings.read_only():
            out = [s for s in out if s["name"] not in WRITE_TOOLS]
        if not settings.network_tools_enabled():
            out = [s for s in out if s["name"] not in webtools.NET_TOOLS]
        if not self._vision_ok():
            out = [s for s in out if s["name"] not in webtools.VISION_TOOLS]
        return out

    @staticmethod
    def _vision_ok():
        from . import capabilities, providers, settings

        pid = settings.get_provider()
        model = settings.get_model(pid)
        kind = providers.PROVIDERS.get(pid, {}).get("kind", "openai")
        return capabilities.supports_vision(pid, model, settings.vision_override(pid, model))

    def describe(self, name, args):
        if name == "run_processing_algorithm":
            return f"{name}: {args.get('algorithm_id', '?')}"
        if name == "run_pyqgis":
            return f"{name}: {args.get('description', '')}"
        for key in ("layer", "algorithm_id", "search", "source", "url", "catalog", "query", "source_id"):
            if args.get(key):
                return f"{name}: {args[key]}"
        return name

    def execute(self, name, args):
        """Devuelve (texto, es_error)."""
        handler = getattr(self, "_tool_" + name, None)
        if handler is None:
            return f"Herramienta desconocida: {name}", True
        from . import settings as _settings, webtools
        from .settings import read_only

        if name in webtools.NET_TOOLS and not _settings.network_tools_enabled():
            return "Las herramientas de red estan desactivadas en Ajustes. Explica al usuario que puede activarlas para acceder a plataformas de datos.", True
        if name in webtools.VISION_TOOLS and not self._vision_ok():
            return "El modelo actual no admite imagenes: no se puede capturar el mapa. Describe el estado con get_project_info.", True
        if name in WRITE_TOOLS and read_only():
            return "Modo solo lectura activo: esta herramienta esta deshabilitada. Explica al usuario que debe desactivarlo para continuar.", True
        if args and "__invalid_arguments__" in args:
            return "Los argumentos de la herramienta no eran JSON valido. Repite la llamada con un objeto JSON correcto.", True
        try:
            return handler(args or {}), False
        except ToolError as exc:
            return str(exc), True
        except Exception:
            return "Error inesperado:\n" + traceback.format_exc(limit=4)[-2500:], True

    # ----------------------------------------------------------- lectura
    def _tool_get_project_info(self, args):
        prj = QgsProject.instance()
        root = prj.layerTreeRoot()
        layers = []
        for layer in prj.mapLayers().values():
            item = _layer_summary(layer)
            node = root.findLayer(layer.id())
            item["visible"] = node.isVisible() if node else None
            layers.append(item)
        canvas = self.iface.mapCanvas()
        return _dump(
            {
                "title": prj.title() or None,
                "file": prj.fileName() or None,
                "crs": _crs_info(prj.crs()),
                "canvas_extent": _extent_info(canvas.extent()),
                "layers": layers,
            }
        )

    def _tool_get_layer_details(self, args):
        layer = find_layer(args["layer"])
        info = _layer_summary(layer)
        info["crs_detail"] = _crs_info(layer.crs())
        info["extent"] = _extent_info(layer.extent())
        info["source"] = layer.source()[:300]
        if isinstance(layer, QgsVectorLayer):
            info["fields"] = [{"name": f.name(), "type": f.typeName()} for f in layer.fields()]
            n = max(0, min(int(args.get("sample_rows", 5)), 20))
            rows = []
            if n:
                req = QgsFeatureRequest().setLimit(n)
                req.setFlags(_no_geometry_flag())
                names = [f.name() for f in layer.fields()]
                for feat in layer.getFeatures(req):
                    rows.append({k: _py(feat[k]) for k in names})
            info["sample"] = rows
        elif isinstance(layer, QgsRasterLayer):
            prov = layer.dataProvider()
            info["pixel_size"] = [layer.rasterUnitsPerPixelX(), layer.rasterUnitsPerPixelY()]
            bands = []
            for b in range(1, layer.bandCount() + 1):
                entry = {"band": b, "name": layer.bandName(b)}
                try:
                    entry["nodata"] = prov.sourceNoDataValue(b) if prov.sourceHasNoDataValue(b) else None
                    st = prov.bandStatistics(b)
                    entry.update(min=st.minimumValue, max=st.maximumValue, mean=st.mean, stdev=st.stdDev)
                except Exception:
                    pass
                bands.append(entry)
            info["bands_detail"] = bands
        return _dump(info)

    def _tool_get_field_statistics(self, args):
        layer = find_vector(args["layer"])
        field = args["field"]
        if layer.fields().indexOf(field) < 0:
            raise ToolError(f"El campo '{field}' no existe. Campos: {', '.join(f.name() for f in layer.fields())}")
        req = QgsFeatureRequest().setSubsetOfAttributes([field], layer.fields())
        req.setFlags(_no_geometry_flag())
        if args.get("selected_only"):
            req.setFilterFids(layer.selectedFeatureIds())
        values, nulls, truncated = [], 0, False
        for i, feat in enumerate(layer.getFeatures(req)):
            if i >= STATS_FEATURE_CAP:
                truncated = True
                break
            v = _py(feat[field])
            if v is None or v == "":
                nulls += 1
            else:
                values.append(v)
        out = {"layer": layer.name(), "field": field, "non_null": len(values), "null": nulls}
        if truncated:
            out["warning"] = f"Se analizaron solo las primeras {STATS_FEATURE_CAP} entidades"
        nums = [float(v) for v in values if isinstance(v, (int, float)) and not isinstance(v, bool)]
        if nums and len(nums) == len(values):
            out.update(kind="numeric", min=min(nums), max=max(nums), sum=sum(nums), mean=statistics.fmean(nums), median=statistics.median(nums))
            if len(nums) > 1:
                out["stdev"] = statistics.stdev(nums)
                q = statistics.quantiles(nums, n=4)
                out["q1"], out["q3"] = q[0], q[2]
        else:
            counts = Counter(str(v) for v in values)
            out.update(kind="categorical", unique=len(counts), top_values=counts.most_common(20))
        return _dump(out)

    def _tool_query_features(self, args):
        layer = find_vector(args["layer"])
        limit = max(1, min(int(args.get("limit", 20)), MAX_ROWS))
        expr = (args.get("expression") or "").strip()
        req = QgsFeatureRequest()
        if expr:
            qe = QgsExpression(expr)
            if qe.hasParserError():
                raise ToolError("Expresion invalida: " + qe.parserErrorString())
            req.setFilterExpression(expr)
        if args.get("selected_only"):
            req.setFilterFids(layer.selectedFeatureIds())
        want_geom = bool(args.get("include_geometry_wkt"))
        if not want_geom:
            req.setFlags(_no_geometry_flag())
        names = args.get("fields") or [f.name() for f in layer.fields()]
        missing = [n for n in names if layer.fields().indexOf(n) < 0]
        if missing:
            raise ToolError(f"Campos inexistentes: {missing}")
        req.setLimit(limit + 1)
        rows, more = [], False
        for feat in layer.getFeatures(req):
            if len(rows) >= limit:
                more = True
                break
            row = {"$id": feat.id()}
            row.update({n: _py(feat[n]) for n in names})
            if want_geom and feat.hasGeometry():
                row["$geometry"] = feat.geometry().asWkt(4)[:300]
            rows.append(row)
        return _dump({"layer": layer.name(), "returned": len(rows), "has_more": more, "rows": rows})

    # ----------------------------------------------------------- mapa
    def _tool_select_features(self, args):
        layer = find_vector(args["layer"])
        expr = (args.get("expression") or "").strip()
        if not expr:
            layer.removeSelection()
            return "Seleccion limpiada."
        qe = QgsExpression(expr)
        if qe.hasParserError():
            raise ToolError("Expresion invalida: " + qe.parserErrorString())
        layer.selectByExpression(expr)
        n = layer.selectedFeatureCount()
        if args.get("zoom") and n:
            self.iface.mapCanvas().zoomToSelected(layer)
        return f"{n} entidades seleccionadas en '{layer.name()}'."

    def _tool_map_control(self, args):
        action = args["action"]
        canvas = self.iface.mapCanvas()
        if action == "refresh":
            canvas.refreshAllLayers()
            return "Mapa actualizado."
        layer = find_layer(args["layer"]) if args.get("layer") else None
        if layer is None:
            raise ToolError("Esta accion requiere el parametro 'layer'.")
        if action == "zoom_to_layer":
            self.iface.setActiveLayer(layer)
            self.iface.zoomToActiveLayer()
        elif action == "zoom_to_selection":
            if not isinstance(layer, QgsVectorLayer):
                raise ToolError("Solo capas vectoriales.")
            canvas.zoomToSelected(layer)
        elif action == "set_visibility":
            node = QgsProject.instance().layerTreeRoot().findLayer(layer.id())
            if node is None:
                raise ToolError("La capa no esta en el arbol de capas.")
            node.setItemVisibilityChecked(bool(args.get("visible", True)))
        elif action == "set_active_layer":
            self.iface.setActiveLayer(layer)
        return f"{action} aplicado a '{layer.name()}'."

    def _tool_add_layer(self, args):
        source = args["source"]
        name = args.get("name") or source.replace("\\", "/").rsplit("/", 1)[-1]
        provider = args.get("provider")
        candidates = []
        if provider:
            candidates = [QgsVectorLayer(source, name, provider), QgsRasterLayer(source, name, provider)]
        else:
            candidates = [QgsVectorLayer(source, name, "ogr"), QgsRasterLayer(source, name)]
        for layer in candidates:
            if layer.isValid():
                QgsProject.instance().addMapLayer(layer)
                return _dump(_layer_summary(layer))
        raise ToolError(f"No se pudo abrir la fuente: {source}")

    # ----------------------------------------------------------- Processing
    def _tool_list_processing_algorithms(self, args):
        words = args["search"].lower().split()
        limit = max(1, min(int(args.get("limit", 25)), 25))
        found = []
        for alg in QgsApplication.processingRegistry().algorithms():
            hay = " ".join([alg.id(), alg.displayName(), alg.group(), " ".join(alg.tags())]).lower()
            if all(w in hay for w in words):
                found.append({"id": alg.id(), "name": alg.displayName(), "group": alg.group()})
        return _dump({"matches": found[:limit], "total": len(found)})

    def _algorithm(self, alg_id):
        alg = QgsApplication.processingRegistry().algorithmById(alg_id)
        if alg is None:
            raise ToolError(f"Algoritmo no encontrado: {alg_id}. Usa list_processing_algorithms.")
        return alg

    def _tool_get_algorithm_help(self, args):
        alg = self._algorithm(args["algorithm_id"])
        params = []
        for p in alg.parameterDefinitions():
            if _param_flag(p, "Hidden"):
                continue
            entry = {
                "name": p.name(),
                "description": p.description(),
                "type": p.type(),
                "optional": _param_flag(p, "Optional"),
                "default": _py(p.defaultValue()),
            }
            if isinstance(p, QgsProcessingParameterEnum):
                entry["options"] = {i: o for i, o in enumerate(p.options())}
            params.append(entry)
        outs = [{"name": o.name(), "description": o.description(), "type": o.type()} for o in alg.outputDefinitions()]
        return _dump({"id": alg.id(), "name": alg.displayName(), "help": alg.shortHelpString()[:1500], "parameters": params, "outputs": outs})

    def _resolve_parameters(self, alg, params):
        """Sustituye nombres de capa por ids y rellena salidas con TEMPORARY_OUTPUT."""
        resolved = dict(params)
        for p in alg.parameterDefinitions():
            name = p.name()
            if name in resolved and p.type() in LAYER_PARAM_TYPES:
                value = resolved[name]
                if isinstance(value, str):
                    try:
                        resolved[name] = find_layer(value).id()
                    except ToolError:
                        pass  # puede ser una ruta de archivo
            elif name in resolved and p.type() in MULTI_LAYER_PARAM_TYPES and isinstance(resolved[name], list):
                items = []
                for value in resolved[name]:
                    try:
                        items.append(find_layer(value).id())
                    except ToolError:
                        items.append(value)
                resolved[name] = items
            elif (
                name not in resolved
                and isinstance(p, QgsProcessingDestinationParameter)
                and not _param_flag(p, "Optional")
            ):
                resolved[name] = "TEMPORARY_OUTPUT"
        return resolved

    def _collect_outputs(self, alg, context, results):
        """Carga las salidas en el proyecto (grupo 'Claude') y las describe."""
        prj = QgsProject.instance()
        outputs = {}
        for key, value in (results or {}).items():
            layer = context.getMapLayer(value) if isinstance(value, str) else None
            if layer is not None and layer.isValid():
                if prj.mapLayer(layer.id()) is not None:  # ya estaba en el proyecto (p. ej. seleccion)
                    outputs[key] = {"layer": layer.name(), "id": layer.id(), "existing": True}
                    continue
                owned = context.takeResultLayer(layer.id()) or layer
                add_result_layer(owned)
                outputs[key] = {"layer": owned.name(), "id": owned.id()}
                continue
            if isinstance(value, str) and os.path.isfile(value):
                name = os.path.splitext(os.path.basename(value))[0]
                loaded = QgsVectorLayer(value, name, "ogr")
                if not loaded.isValid():
                    loaded = QgsRasterLayer(value, name)
                if loaded.isValid():
                    add_result_layer(loaded)
                    outputs[key] = {"layer": loaded.name(), "id": loaded.id(), "file": value}
                    continue
            if isinstance(value, QgsMapLayer):
                outputs[key] = {"layer": value.name(), "id": value.id()}
            elif isinstance(value, (str, int, float, bool)) or value is None:
                outputs[key] = value
            else:
                outputs[key] = str(value)[:300]
        return outputs

    def _tool_run_processing_algorithm(self, args):
        from . import settings

        alg = self._algorithm(args["algorithm_id"])
        params = self._resolve_parameters(alg, args.get("parameters") or {})
        if settings.confirm_processing() and not self.auto_processing:
            detail = json.dumps(params, ensure_ascii=False, indent=2, default=str)
            ok, remember = self.confirm(
                "Ejecutar algoritmo de Processing",
                f"{alg.displayName()} ({alg.id()})\n{args.get('reason', '')}".strip(),
                detail,
                True,
            )
            if not ok:
                raise ToolError("El usuario rechazo la ejecucion. No lo reintentes sin preguntar.")
            if remember:
                self.auto_processing = True

        context = QgsProcessingContext()
        context.setProject(QgsProject.instance())
        feedback = _CollectingFeedback()

        if settings.background_processing():
            try:
                return self._run_background(alg, params, context, feedback)
            except Exception as exc:  # sin tarea posible: ejecuta en el hilo principal
                feedback.log.append(f"No se pudo lanzar en segundo plano ({exc}); ejecutando en primer plano.")
        import processing

        try:
            results = processing.run(alg.id(), params, context=context, feedback=feedback)
        except Exception as exc:
            raise ToolError(f"El algoritmo fallo: {exc}\n" + "\n".join(feedback.log[-15:]))
        outputs = self._collect_outputs(alg, context, results)
        return _dump({"status": "ok", "outputs": outputs, "log": feedback.log[-20:]})

    def _run_background(self, alg, params, context, feedback):
        task = QgsProcessingAlgRunnerTask(alg, params, context, feedback)
        pending = PendingTool(cancel_fn=lambda: (feedback.cancel(), task.cancel()))
        pending.keepalive = (context, feedback, task)  # la tarea no debe recolectarse mientras corre
        feedback.progressChanged.connect(pending.relay_progress)

        def on_executed(ok, results):
            if not ok:
                pending.complete("El algoritmo fallo o fue cancelado.\n" + "\n".join(feedback.log[-15:]), True)
                return
            try:
                outputs = self._collect_outputs(alg, context, results)
                pending.complete(_dump({"status": "ok", "outputs": outputs, "log": feedback.log[-20:]}), False)
            except Exception:
                pending.complete("El algoritmo termino pero no se pudieron cargar las salidas:\n" + traceback.format_exc(limit=3)[-1500:], True)

        task.executed.connect(on_executed)
        QgsApplication.taskManager().addTask(task)
        return pending

    # ----------------------------------------------------------- PyQGIS
    def _tool_run_pyqgis(self, args):
        code = args["code"]
        ok, _ = self.confirm(
            "Ejecutar codigo PyQGIS",
            args.get("description", ""),
            code,
            False,
        )
        if not ok:
            raise ToolError("El usuario rechazo la ejecucion del codigo. No lo reintentes sin preguntar.")
        import processing

        ns = {"iface": self.iface, "project": QgsProject.instance(), "processing": processing, "result": None}
        exec("from qgis.core import *\nfrom qgis.PyQt.QtCore import *", ns)
        buf = io.StringIO()
        try:
            with contextlib.redirect_stdout(buf), contextlib.redirect_stderr(buf):
                exec(compile(code, "<claude>", "exec"), ns)
        except Exception:
            tb = traceback.format_exc(limit=5)[-2500:]
            raise ToolError(f"El codigo lanzo una excepcion:\n{tb}\nSalida previa:\n{buf.getvalue()[-2000:]}")
        out = buf.getvalue()
        text = out[-8000:] if out else "(sin salida)"
        if ns.get("result") is not None:
            text += "\nresult = " + _dump(ns["result"], 6000)
        return text


# Herramientas de plataformas de datos (v0.4): se registran al final para evitar importaciones circulares.
from . import webtools  # noqa: E402

webtools.install(ToolBox)

# Animaciones GIF/MP4 (v0.5.2).
from . import animation  # noqa: E402

animation.install(ToolBox)
