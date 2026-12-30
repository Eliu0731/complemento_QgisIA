"""Herramienta `earth_engine` (v0.7.0): pegamento entre el agente, QGIS y eeng.py.

Todo el trabajo con la red de Earth Engine va en una QgsTask (segundo plano) para no congelar QGIS.
Pide confirmacion para: instalar la libreria, autenticar, ejecutar codigo, exportar y cancelar tareas.
"""
import importlib.util
import json
import os
import re
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
import zipfile

from qgis.core import QgsApplication, QgsRasterLayer, QgsTask, QgsVectorLayer

from . import eeng, geodata, settings

EE_TOOL = "earth_engine"
UA = "QGIS-Claude-Agent (earth_engine)"

SCHEMA = {
    "name": EE_TOOL,
    "description": (
        "Google Earth Engine (necesita la libreria earthengine-api y tu sesion de Earth Engine; el plugin nunca ve tu token ni tu contrasena). "
        "Empieza con action='estado'. Acciones: estado (comprueba libreria, proyecto y conexion), instalar (pip de earthengine-api, pide permiso), "
        "autenticar (abre el navegador para que el usuario inicie sesion), configurar (proyecto de Google Cloud), info (bandas, fechas y numero de imagenes de un dato), "
        "capa (muestra una imagen/coleccion/indice como capa de teselas en el mapa), estadisticas (por poligono de una capa, bbox o geojson; con 'paso' da una serie temporal; "
        "con areas_por_clase calcula hectareas por clase), descargar (recorte como GeoTIFF local, tope ~32 MB), ejecutar (codigo Python con ee, pide permiso) y exportar (a Drive o Assets, pide permiso; "
        "usa tareas para ver el avance). Datos: fuente=<preset> (" + ", ".join(eeng.PRESETS) + ") o asset='<id de Earth Engine>' (cualquier Image/ImageCollection; "
        "busca ids en https://earthengine-stac.storage.googleapis.com/catalog/catalog.json con fetch_url). "
        "Filtros: fechas=[inicio, fin] (AAAA-MM-DD, ambos incluidos), region (capa=<nombre de capa>, solo_seleccion, campo_id; bbox=[oeste,sur,este,norte]; geojson), nubes_max, mascara_nubes (true por defecto), "
        "reductor (median, mean, min, max, sum, mosaic, mode, first), indice (ndvi, ndwi, mndwi, nbr, ndbi, evi, savi; solo sentinel2/landsat) o diferencia_normalizada=[banda1, banda2], bandas, escala (m). "
        "Visualizacion: bandas_vis, min, max, paleta (ndvi, agua, terreno, lluvia, calor, verde, gris o lista de colores), gamma. "
        "Los calculos gastan la cuota de Earth Engine del usuario: acota area y fechas. Las capas de teselas se calculan bajo demanda y caducan: para conservarlas usa descargar o exportar. "
        "Cita al productor de cada dato (licencias en el catalogo de Earth Engine)."
    ),
    "input_schema": {
        "type": "object",
        "properties": {
            "action": {"type": "string", "enum": list(eeng.ACTIONS)},
            "fuente": {"type": "string", "description": "Preset: " + ", ".join(eeng.PRESETS)},
            "asset": {"type": "string", "description": "Id de un dato de Earth Engine (alternativa a fuente), o de la imagen/coleccion a consultar con info"},
            "fechas": {"type": "array", "items": {"type": "string"}, "description": "[inicio, fin] AAAA-MM-DD, ambos incluidos"},
            "capa": {"type": "string", "description": "Nombre/id de una capa vectorial del proyecto que define la region (se reproyecta a EPSG:4326)"},
            "solo_seleccion": {"type": "boolean"},
            "campo_id": {"type": "string", "description": "Campo de la capa que identifica cada entidad en las estadisticas"},
            "bbox": {"type": "array", "items": {"type": "number"}, "minItems": 4, "maxItems": 4, "description": "[oeste, sur, este, norte] en EPSG:4326"},
            "geojson": {"type": "object", "description": "Geometria, Feature o FeatureCollection en EPSG:4326"},
            "nubes_max": {"type": "number", "description": "Porcentaje maximo de nubes por imagen (sentinel2, landsat)"},
            "mascara_nubes": {"type": "boolean"},
            "reductor": {"type": "string", "description": "Como combinar la coleccion en una imagen: median, mean, min, max, sum, mosaic, mode, first"},
            "indice": {"type": "string", "enum": list(eeng.INDICES)},
            "diferencia_normalizada": {"type": "array", "items": {"type": "string"}, "description": "[banda1, banda2] -> (b1-b2)/(b1+b2), banda 'nd'"},
            "bandas": {"type": "array", "items": {"type": "string"}, "description": "Bandas a conservar (o a mostrar si no hay indice)"},
            "bandas_vis": {"type": "array", "items": {"type": "string"}, "description": "1 banda (con paleta) o 3 (color) para la capa"},
            "min": {"type": "number"}, "max": {"type": "number"}, "gamma": {"type": "number"},
            "paleta": {"type": "string", "description": "Nombre (ndvi, agua, terreno, lluvia, calor, verde, gris) o colores separados por coma"},
            "escala": {"type": "number", "description": "Resolucion de trabajo en metros"},
            "crs": {"type": "string", "description": "EPSG:XXXX de salida (descargar, exportar); por defecto EPSG:4326"},
            "estadisticos": {"type": "array", "items": {"type": "string"}, "description": "mean, median, min, max, sum, stdDev, count"},
            "paso": {"type": "string", "enum": ["dia", "semana", "mes", "ano"], "description": "Con estadisticas: serie temporal por periodos (necesita fechas)"},
            "areas_por_clase": {"type": "boolean", "description": "Hectareas por clase de una banda categorica (worldcover, dynamicworld...)"},
            "tile_scale": {"type": "integer", "description": "1-16; sube si Earth Engine se queda sin memoria"},
            "name": {"type": "string", "description": "Nombre de la capa resultante"},
            "code": {"type": "string", "description": "ejecutar: codigo Python; `ee` ya esta inicializado; deja el resultado en la variable `result`"},
            "description": {"type": "string", "description": "ejecutar/exportar/autenticar: para que sirve, se muestra al usuario"},
            "destino": {"type": "string", "enum": ["drive", "asset"], "description": "exportar"},
            "nombre": {"type": "string", "description": "exportar: nombre de la tarea y del archivo"},
            "carpeta": {"type": "string", "description": "exportar a Drive: carpeta"},
            "asset_destino": {"type": "string", "description": "exportar a asset: projects/<proyecto>/assets/<nombre>"},
            "proyecto": {"type": "string", "description": "configurar: id del proyecto de Google Cloud registrado en Earth Engine"},
            "id": {"type": "string", "description": "tareas: id de una tarea"},
            "cancelar": {"type": "boolean", "description": "tareas: cancela la tarea 'id' (pide permiso)"},
        },
        "required": ["action"],
    },
}

CITAS = {
    "sentinel2": "Copernicus Sentinel-2 (ESA), via Google Earth Engine.",
    "landsat": "Landsat 8/9 Collection 2 (USGS/NASA), via Google Earth Engine.",
    "sentinel1": "Copernicus Sentinel-1 (ESA), via Google Earth Engine.",
    "srtm": "NASA SRTM, via Google Earth Engine.",
    "cop30": "Copernicus DEM GLO-30 (ESA), via Google Earth Engine.",
    "worldcover": "ESA WorldCover 2021 (CC BY 4.0), via Google Earth Engine.",
    "dynamicworld": "Dynamic World (Google/WRI, CC BY 4.0), via Google Earth Engine.",
    "jrc_agua": "JRC Global Surface Water (Pekel et al. 2016), via Google Earth Engine.",
    "hansen": "Hansen/UMD/Google/USGS/NASA Global Forest Change, via Google Earth Engine.",
    "chirps": "CHIRPS (UCSB Climate Hazards Center), via Google Earth Engine.",
    "modis_ndvi": "MODIS MOD13Q1 (NASA LP DAAC), via Google Earth Engine.",
    "nisar_humedad": "NASA/JPL/NISAR (2026), NISAR Provisional Soil Moisture (Version 1), doi:10.5067/NIL3SME2-P1, via Google Earth Engine. Producto PROVISIONAL.",
}


# =============================================================== utilidades
def _project():
    return eeng.resolve_project(settings.ee_project())


def _needs_lib():
    eeng.activate_lib()
    if importlib.util.find_spec("ee") is None:
        raise ToolError("La libreria earthengine-api no esta instalada en este QGIS. Usa action='instalar' (pide permiso al usuario) o action='estado'.")


def _fail(exc):
    if isinstance(exc, eeng.EeError):
        return str(exc)
    return eeng.friendly_error(exc, _project())


class EeTools:
    """Manejadores de la herramienta earth_engine (se copian a ToolBox junto a los de NetTools)."""

    # ------------------------------------------------------------ nucleo
    def _ee_run(self, title, work, done, pending=None, state=None):
        """Ejecuta work(task) en segundo plano; done(pending, valor) se llama en el hilo principal.
        Con pending/state se reutiliza un PendingTool que ya tiene la herramienta que llama."""
        if pending is None:
            pending, state = self._pending()

        def finished(exc, value=None):
            if pending._result is not None:
                return
            if exc is not None:
                return pending.complete(_fail(exc), True)
            self._guard(pending, lambda: done(pending, value))

        task = QgsTask.fromFunction(title, work, on_finished=finished)
        state["job"] = task
        pending.keepalive = (state, task)
        try:
            task.progressChanged.connect(pending.relay_progress)
        except Exception:
            pass
        QgsApplication.taskManager().addTask(task)
        return pending

    def _ee_region(self, args, required=False):
        gj = None
        if args.get("bbox") in (None, "", []) and args.get("capa"):
            gj = self._ee_layer_geojson(args)
        try:
            region = eeng.normalize_region(args, gj)
        except eeng.EeError as exc:
            raise ToolError(str(exc))
        if region is None and required:
            raise ToolError("Indica la region: capa=<nombre de una capa vectorial>, bbox=[oeste,sur,este,norte] o geojson.")
        return region

    def _ee_layer_geojson(self, args):
        from qgis.core import QgsCoordinateReferenceSystem, QgsCoordinateTransform, QgsGeometry, QgsProject, QgsVectorLayer as VL

        layer = find_layer(args["capa"])
        if not isinstance(layer, VL):
            raise ToolError("La capa '%s' no es vectorial." % layer.name())
        if args.get("solo_seleccion") and layer.selectedFeatureCount():
            feats = layer.selectedFeatures()
        else:
            feats = layer.getFeatures()
        tr = QgsCoordinateTransform(layer.crs(), QgsCoordinateReferenceSystem("EPSG:4326"), QgsProject.instance().transformContext())
        field = args.get("campo_id")
        if field and layer.fields().indexOf(field) < 0:
            raise ToolError("La capa no tiene el campo '%s'. Campos: %s" % (field, ", ".join(f.name() for f in layer.fields())))
        out = []
        for f in feats:
            g = QgsGeometry(f.geometry())
            if g.isNull() or g.isEmpty():
                continue
            g.transform(tr)
            props = {}
            if field:
                v = f[field]
                props[field] = v if isinstance(v, (int, float, str)) else str(v)
            out.append({"type": "Feature", "geometry": json.loads(g.asJson(6)), "properties": props})
            if len(out) > eeng.MAX_FEATURES:
                break
        if not out:
            raise ToolError("La capa '%s' no tiene geometrias utilizables." % layer.name())
        return {"type": "FeatureCollection", "features": out}

    def _ee_check_args(self, args):
        """Validaciones baratas (sin red) comunes a capa/estadisticas/descargar/exportar."""
        try:
            preset = eeng.resolve_source(args)
            eeng.normalize_dates(args.get("fechas"))
            if preset["clave"] != "asset":
                eeng.resolve_index(args, preset)
                eeng.resolve_reductor(args, preset)
            elif args.get("indice"):
                raise eeng.EeError("indice solo existe para sentinel2 y landsat; con un asset usa diferencia_normalizada=[banda1, banda2].")
            return preset
        except eeng.EeError as exc:
            raise ToolError(str(exc))

    def _ee_cite(self, preset):
        return CITAS.get(preset.get("clave"), "Dato de Google Earth Engine: cita al productor (licencia en el catalogo de Earth Engine).")

    # ------------------------------------------------------------ acciones
    def _tool_earth_engine(self, args):
        action = geodata.fold(args.get("action") or "estado").strip()
        if action not in eeng.ACTIONS:
            raise ToolError("action debe ser una de: " + ", ".join(eeng.ACTIONS))
        if action not in ("estado", "instalar", "configurar"):
            _needs_lib()
        return getattr(self, "_ee_" + action)(args)

    def _ee_estado(self, args):
        project = _project()
        origin = "ajuste" if settings.ee_project() else ("entorno" if os.environ.get("EARTHENGINE_PROJECT") else ("credenciales" if eeng.project_from_credentials() else "ninguno"))

        def work(task):
            out = {"carpeta_libreria": eeng.lib_dir(), "credenciales_guardadas": os.path.isfile(eeng.credentials_path()), "proyecto": project or None, "proyecto_origen": origin}
            try:
                ee = eeng.import_ee()
            except eeng.EeError as exc:
                out["libreria"] = "NO instalada"
                out["siguiente"] = "Usa action='instalar' (descarga earthengine-api con pip; pide permiso)."
                return out
            out["libreria"] = "earthengine-api " + str(getattr(ee, "__version__", "?"))
            if not project:
                out["conexion"] = "sin proyecto"
                out["siguiente"] = "Indica el proyecto de Google Cloud con action='configurar' proyecto='...'."
                return out
            try:
                eeng.ensure_init(project, force=True)
                ok = int(ee.Number(1).add(1).getInfo()) == 2
                out["conexion"] = "ok" if ok else "respuesta inesperada"
            except Exception as exc:  # noqa: BLE001
                out["conexion"] = "ERROR: " + _fail(exc)
                out["siguiente"] = "Revisa el mensaje; si es de sesion usa action='autenticar'."
            return out

        return self._ee_run("Comprobando Earth Engine", work, lambda p, v: p.complete(_dump(v, 4000), False))

    def _ee_instalar(self, args):
        target = eeng.lib_dir()
        py = eeng.find_python(sys.executable)
        if not py:
            raise ToolError("No encuentro el python de QGIS para ejecutar pip. Instala earthengine-api a mano: pip install --target \"%s\" earthengine-api" % target)
        ok, _ = self.confirm(
            "Instalar earthengine-api",
            (args.get("description") or "Earth Engine necesita su libreria oficial de Python.") + "\nSe descargan ~30 MB (earthengine-api y dependencias, solo paquetes ya compilados) de pypi.org y se guardan en una carpeta propia del plugin; no se modifica el Python de QGIS.",
            "%s -m pip install --target \"%s\" --only-binary=:all: earthengine-api" % (py, target),
            False,
        )
        if not ok:
            raise ToolError("El usuario rechazo instalar la libreria. No lo reintentes sin preguntar.")
        os.makedirs(target, exist_ok=True)
        cmd = eeng.pip_command(py, target)

        def work(task):
            log = tempfile.NamedTemporaryFile("w+b", suffix=".log", prefix="pip_ee_", delete=False)
            flags = 0x08000000 if os.name == "nt" else 0
            proc = subprocess.Popen(cmd, stdout=log, stderr=subprocess.STDOUT, creationflags=flags)
            t0 = time.time()
            try:
                while proc.poll() is None:
                    if task.isCanceled():
                        proc.kill()
                        raise eeng.EeError("Instalacion cancelada.")
                    if time.time() - t0 > 1500:
                        proc.kill()
                        raise eeng.EeError("pip tardo mas de 25 minutos: se cancelo. Revisa tu conexion y repite action='instalar'.")
                    time.sleep(1)
            finally:
                log.close()
            with open(log.name, "rb") as fh:
                text = fh.read().decode("utf-8", "replace").replace("\r", "")
            try:
                os.remove(log.name)
            except OSError:
                pass
            if proc.returncode != 0:
                raise eeng.EeError("pip fallo (codigo %s):\n%s" % (proc.returncode, text[-1200:]))
            importlib.invalidate_caches()
            eeng.reset_init()
            ee = eeng.import_ee()
            return {"instalada": "earthengine-api " + str(getattr(ee, "__version__", "?")), "carpeta": target}

        def done(pending, value):
            value["siguiente"] = "Comprueba la conexion con action='estado' (si falta la sesion: action='autenticar')."
            pending.complete(_dump(value, 3000), False)

        return self._ee_run("Instalando earthengine-api", work, done)

    def _ee_autenticar(self, args):
        project = _project()
        if project and not settings.ee_project():
            settings.set_ee_project(project)  # ee.Authenticate reescribe las credenciales sin la clave 'project'
        ok, _ = self.confirm(
            "Iniciar sesion en Earth Engine",
            (args.get("description") or "Earth Engine necesita que inicies sesion con tu cuenta de Google.") + "\nSe abrira tu navegador: inicia sesion y acepta los permisos alli. El plugin no ve tu contrasena ni tu token: la libreria los guarda en ~/.config/earthengine/credentials. QGIS puede quedar ocupado hasta que termines.",
            "ee.Authenticate(auth_mode='localhost', force=True)",
            False,
        )
        if not ok:
            raise ToolError("El usuario rechazo iniciar sesion. No lo reintentes sin preguntar.")

        def work(task):
            ee = eeng.import_ee()
            eeng.reset_init()
            try:
                ee.Authenticate(auth_mode="localhost", force=True)
            except Exception as exc:  # noqa: BLE001
                raise eeng.EeError("No se pudo completar el inicio de sesion: " + eeng.redact(str(exc))[:400])
            out = {"sesion": "iniciada"}
            proj = eeng.resolve_project(settings.ee_project())
            if proj:
                eeng.ensure_init(proj, force=True)
                out["conexion"] = "ok"
                out["proyecto"] = proj
            else:
                out["siguiente"] = "Falta el proyecto de Google Cloud: action='configurar' proyecto='...'."
            return out

        return self._ee_run("Autenticando en Earth Engine", work, lambda p, v: p.complete(_dump(v, 2000), False))

    def _ee_configurar(self, args):
        proj = str(args.get("proyecto") or "").strip()
        if not re.fullmatch(r"[a-z][a-z0-9\-]{4,28}[a-z0-9]", proj):
            raise ToolError("proyecto debe ser el id del proyecto de Google Cloud (6-30 caracteres: minusculas, numeros y guiones; por ejemplo ee-mi-nombre).")
        settings.set_ee_project(proj)
        eeng.reset_init()
        return _dump({"proyecto": proj, "siguiente": "Comprueba con action='estado'."})

    def _ee_info(self, args):
        if not (args.get("fuente") or args.get("asset")):
            return _dump({"presets": eeng.preset_list(), "indices": list(eeng.INDICES), "paletas": list(eeng.PALETTES),
                          "siguiente": "Indica fuente o asset para ver bandas, fechas y numero de imagenes. Ids de otros datos: https://earthengine-stac.storage.googleapis.com/catalog/catalog.json (fetch_url)."}, 6000)
        self._ee_check_args(args)
        region = self._ee_region(args)
        project = _project()

        def work(task):
            ee = eeng.ensure_init(project)
            return eeng.asset_info(ee, args, region)

        return self._ee_run("Consultando Earth Engine", work, lambda p, v: p.complete(_dump(v, 7000), False))

    def _ee_capa(self, args):
        preset = self._ee_check_args(args)
        region = self._ee_region(args)
        project = _project()

        def work(task):
            ee = eeng.ensure_init(project)
            img, meta, pre = eeng.build_image(ee, args, region)
            idx = eeng.resolve_index(args, pre) if pre.get("sensor") else None
            nd = args.get("diferencia_normalizada")
            vis = eeng.resolve_vis(args, pre, eeng.final_band_names(args, pre, idx), idx, nd)
            if "min" not in vis and "max" not in vis and len(vis["bands"]) == 1:
                if region is None:
                    raise eeng.EeError("Para este dato indica min y max (o una region con bbox/capa para estirar el contraste automaticamente).")
                vis["min"], vis["max"] = eeng.auto_stretch(ee, img, region, vis["bands"][0], eeng.resolve_scale(args, pre, 100))
            return {"url": eeng.tile_url(ee, img, vis), "vis": vis, "meta": meta}

        def done(pending, value):
            spec = geodata.build_layer_spec("xyz", value["url"], zmin=0, zmax=int(args.get("zmax") or 18))
            name = args.get("name") or "EE " + " ".join(x for x in (preset.get("clave") if preset.get("clave") != "asset" else str(args.get("asset")), value["meta"].get("indice"), "/".join(args.get("fechas") or [])) if x)
            layer = QgsRasterLayer(spec["uri"], name, spec["provider"])
            if not layer.isValid():
                return pending.complete("QGIS no pudo abrir las teselas de Earth Engine. Prueba con otro area o fechas; si persiste, usa action='descargar'.", True)
            add_result_layer(layer)
            out = {"capa": name, "fuente": value["meta"].get("fuente"), "imagenes_usadas": value["meta"].get("n_imagenes"), "reductor": value["meta"].get("reductor"),
                   "indice": value["meta"].get("indice"), "visualizacion": value["vis"], "extension": region["bbox"] if region else None,
                   "nota": "Teselas calculadas por Earth Engine bajo demanda: la capa caduca y no se guarda con el proyecto de forma duradera. Para conservarla usa action='descargar' o 'exportar'.",
                   "cita": self._ee_cite(preset)}
            if value["meta"].get("aviso_imagenes"):
                out["aviso"] = value["meta"]["aviso_imagenes"]
            pending.complete(_dump(out, 4000), False)

        return self._ee_run("Earth Engine: preparando capa", work, done)

    def _ee_estadisticas(self, args):
        preset = self._ee_check_args(args)
        region = self._ee_region(args, required=True)
        project = _project()
        paso = args.get("paso")
        if paso and args.get("areas_por_clase"):
            raise ToolError("paso (serie temporal) y areas_por_clase no se pueden combinar.")
        if paso:
            try:
                dates = eeng.normalize_dates(args.get("fechas"))
                if not dates:
                    raise eeng.EeError("La serie temporal necesita fechas=[inicio, fin].")
                eeng.step_ranges(dates[0], dates[1], paso)
            except eeng.EeError as exc:
                raise ToolError(str(exc))

        def work(task):
            ee = eeng.ensure_init(project)
            if paso:
                rows, keys, bands, scale, meta = eeng.series(ee, args, preset, region)
                return {"modo": "serie", "rows": rows, "keys": keys, "bandas": bands, "escala": scale, "meta": meta}
            img, meta, pre = eeng.build_image(ee, args, region)
            rows, keys, scale = eeng.zonal(ee, img, region, args, pre)
            return {"modo": "zonal", "rows": rows, "keys": keys, "escala": scale, "meta": meta}

        def done(pending, value):
            rows = value["rows"]
            if not rows:
                return pending.complete("Earth Engine no devolvio valores: la region no toca datos validos (nubes, fuera de cobertura) o las fechas no tienen imagenes.", False)
            folder = geodata.data_dir("ee")
            stamp = time.strftime("%Y%m%d_%H%M%S")
            csv_path = os.path.join(folder, "ee_%s_%s_%s.csv" % ("serie" if value["modo"] == "serie" else "estadisticas", preset.get("clave") if preset.get("clave") != "asset" else "asset", stamp))
            clean = [{k: v for k, v in r.items() if k != "_i"} for r in rows]
            cols = eeng.write_csv(csv_path, clean)
            out = {"modo": value["modo"], "filas": len(rows), "columnas": cols, "escala_m": value["escala"], "csv": csv_path, "fuente": value["meta"].get("fuente"),
                   "imagenes_usadas": value["meta"].get("n_imagenes"), "indice": value["meta"].get("indice"), "muestra": clean[:eeng.MAX_ROWS_REPLY], "cita": self._ee_cite(preset)}
            if len(clean) > eeng.MAX_ROWS_REPLY:
                out["aviso"] = "Solo se muestran %d filas; el CSV las tiene todas." % eeng.MAX_ROWS_REPLY
            name = args.get("name") or ("EE serie %s" if value["modo"] == "serie" else "EE estadisticas %s") % (preset.get("clave") if preset.get("clave") != "asset" else str(args.get("asset")))
            geo_layer = None
            if value["modo"] == "zonal" and region["kind"] != "bbox" and not args.get("areas_por_clase") and all("_i" in r for r in rows):
                feats = []
                by_i = {int(r["_i"]): r for r in rows}
                for i, f in enumerate(region["features"], 1):
                    if i in by_i:
                        props = {k: v for k, v in by_i[i].items() if k != "_i"}
                        feats.append({"type": "Feature", "geometry": f["geometry"], "properties": props})
                fd, gpath = tempfile.mkstemp(prefix="ee_estadisticas_", suffix=".geojson", dir=folder)
                with os.fdopen(fd, "w", encoding="utf-8") as fh:
                    json.dump({"type": "FeatureCollection", "features": feats}, fh)
                geo_layer = QgsVectorLayer(gpath, name, "ogr")
                out["geojson"] = gpath
            if geo_layer is not None and geo_layer.isValid():
                add_result_layer(geo_layer)
                out["capa"] = geo_layer.name()
            else:
                uri = "file:///%s?type=csv&detectTypes=yes&geomType=none&subsetIndex=no&watchFile=no" % csv_path.replace("\\", "/").lstrip("/")
                table = QgsVectorLayer(uri, name, "delimitedtext")
                if table.isValid():
                    add_result_layer(table)
                    out["capa"] = table.name()
            pending.complete(_dump(out, 9000), False)

        return self._ee_run("Earth Engine: estadisticas", work, done)

    def _ee_descargar(self, args):
        preset = self._ee_check_args(args)
        region = self._ee_region(args, required=True)
        project = _project()
        max_bytes = settings.max_download_mb() * 1_000_000
        folder = geodata.data_dir("ee")
        base = re.sub(r"[^\w\-]+", "_", "ee_%s_%s" % (preset.get("clave") if preset.get("clave") != "asset" else "asset", args.get("indice") or "")).strip("_")
        dest = os.path.join(folder, "%s_%s.tif" % (base, time.strftime("%Y%m%d_%H%M%S")))

        def work(task):
            ee = eeng.ensure_init(project)
            img, meta, pre = eeng.build_image(ee, args, region)
            url, info = eeng.download(ee, img, region, args, pre, max_bytes)
            req = urllib.request.Request(url, headers={"User-Agent": UA})
            tmp = dest + ".part"
            try:
                with urllib.request.urlopen(req, timeout=300) as resp, open(tmp, "wb") as fh:
                    got = 0
                    while True:
                        if task.isCanceled():
                            raise eeng.EeError("Descarga cancelada.")
                        chunk = resp.read(1 << 20)
                        if not chunk:
                            break
                        got += len(chunk)
                        if got > max_bytes:
                            raise eeng.EeError("La descarga supera el limite de %d MB." % (max_bytes // 1_000_000))
                        fh.write(chunk)
            except urllib.error.HTTPError as exc:
                body = exc.read(1500).decode("utf-8", "replace") if hasattr(exc, "read") else ""
                raise eeng.EeError(eeng.friendly_error("HTTP %s %s" % (exc.code, body), project))
            except urllib.error.URLError as exc:
                raise eeng.EeError("No se pudo descargar de Earth Engine: " + eeng.redact(str(exc.reason))[:200])
            except BaseException:
                if os.path.exists(tmp):
                    os.remove(tmp)
                raise
            with open(tmp, "rb") as fh:
                magic = fh.read(4)
            files = []
            if magic[:2] == b"PK":
                with zipfile.ZipFile(tmp) as zf:
                    for member in zf.namelist():
                        if member.lower().endswith((".tif", ".tiff")):
                            target = os.path.join(folder, "%s_%s" % (os.path.splitext(os.path.basename(dest))[0], os.path.basename(member)))
                            with zf.open(member) as src, open(target, "wb") as dst:
                                dst.write(src.read())
                            files.append(target)
                os.remove(tmp)
                if not files:
                    raise eeng.EeError("Earth Engine devolvio un zip sin GeoTIFF.")
            elif magic in (b"II*\x00", b"MM\x00*", b"II+\x00", b"MM\x00+"):
                os.replace(tmp, dest)
                files.append(dest)
            else:
                head = open(tmp, "rb").read(600).decode("utf-8", "replace")
                os.remove(tmp)
                raise eeng.EeError("Earth Engine no devolvio un GeoTIFF: " + eeng.friendly_error(head, project))
            return {"files": files, "info": info, "meta": meta}

        def done(pending, value):
            out = {"archivos": value["files"], "bytes": sum(os.path.getsize(f) for f in value["files"]), "descarga": value["info"], "fuente": value["meta"].get("fuente"),
                   "imagenes_usadas": value["meta"].get("n_imagenes"), "indice": value["meta"].get("indice"), "cita": self._ee_cite(preset), "capas": []}
            for i, path in enumerate(value["files"]):
                nm = (args.get("name") or "EE " + os.path.splitext(os.path.basename(path))[0]) + ("" if len(value["files"]) == 1 else " [%d]" % (i + 1))
                layer = QgsRasterLayer(path, nm)
                if layer.isValid():
                    add_result_layer(layer)
                    out["capas"].append(_layer_summary(layer))
            if not out["capas"]:
                out["aviso"] = "El archivo se descargo pero QGIS no pudo abrirlo; usa add_layer con la ruta."
            pending.complete(_dump(out, 6000), False)

        return self._ee_run("Earth Engine: descargando", work, done)

    def _ee_ejecutar(self, args):
        code = args.get("code")
        if not code or not str(code).strip():
            raise ToolError("Indica 'code' con el codigo Python (usa `ee` y deja el resultado en `result`).")
        ok, _ = self.confirm("Ejecutar codigo de Earth Engine", args.get("description") or "", str(code), False)
        if not ok:
            raise ToolError("El usuario rechazo la ejecucion del codigo. No lo reintentes sin preguntar.")
        project = _project()

        def work(task):
            ee = eeng.ensure_init(project)
            try:
                return eeng.run_code(ee, str(code))
            except eeng.EeError:
                raise
            except Exception as exc:  # noqa: BLE001
                import traceback

                raise eeng.EeError("El codigo lanzo una excepcion:\n" + eeng.redact(traceback.format_exc(limit=4))[-1800:] + "\n" + _fail(exc)[:400])

        def done(pending, value):
            text, res = value
            out = text[-8000:] if text else "(sin salida)"
            if res is not None:
                out += "\nresult = " + _dump(res, 6000)
            pending.complete(out, False)

        return self._ee_run("Earth Engine: ejecutando codigo", work, done)

    def _ee_exportar(self, args):
        preset = self._ee_check_args(args)
        region = self._ee_region(args, required=True)
        project = _project()
        scale = None
        try:
            scale = eeng.resolve_scale(args, preset)
        except eeng.EeError as exc:
            raise ToolError(str(exc))
        w, h = eeng.approx_size(region["bbox"], scale)
        dest = geodata.fold(args.get("destino") or "drive")
        if dest not in ("drive", "asset"):
            raise ToolError("destino debe ser 'drive' o 'asset'.")
        summary = "%s | %s%s | region %.1f km2 (~%dx%d px a %g m) | destino: %s%s" % (
            preset.get("clave") if preset.get("clave") != "asset" else args.get("asset"), args.get("indice") or "", " " + "/".join(args.get("fechas") or []) if args.get("fechas") else "",
            eeng.bbox_area_km2(region["bbox"]), w, h, scale, "Google Drive (carpeta %s)" % (args.get("carpeta") or "EarthEngine") if dest == "drive" else "asset " + str(args.get("asset_destino")), "")
        ok, _ = self.confirm("Exportar desde Earth Engine", (args.get("description") or "Exportacion pedida por el agente.") + "\nSe crea una tarea en tu cuenta (gasta cuota y escribe en tu Drive/Assets).", summary, False)
        if not ok:
            raise ToolError("El usuario rechazo la exportacion. No la reintentes sin preguntar.")

        def work(task):
            ee = eeng.ensure_init(project)
            img, meta, pre = eeng.build_image(ee, args, region)
            t, info = eeng.export_task(ee, img, region, args, pre)
            t.start()
            st = t.status() or {}
            return {"tarea": st.get("id") or getattr(t, "id", None), "estado": st.get("state"), "exportacion": info, "meta": meta}

        def done(pending, value):
            out = {"tarea": value["tarea"], "estado": value["estado"], "exportacion": value["exportacion"], "fuente": value["meta"].get("fuente"),
                   "siguiente": "Consulta el avance con action='tareas' (id=...). Cuando termine, el archivo aparece en el destino indicado.", "cita": self._ee_cite(preset)}
            pending.complete(_dump(out, 4000), False)

        return self._ee_run("Earth Engine: lanzando exportacion", work, done)

    def _ee_tareas(self, args):
        project = _project()
        task_id = str(args.get("id") or "").strip()
        cancel = bool(args.get("cancelar"))
        if cancel:
            if not task_id:
                raise ToolError("Para cancelar indica el id de la tarea.")
            ok, _ = self.confirm("Cancelar tarea de Earth Engine", args.get("description") or "", "Tarea " + task_id, False)
            if not ok:
                raise ToolError("El usuario rechazo cancelar la tarea.")

        def work(task):
            ee = eeng.ensure_init(project)
            if cancel:
                ee.data.cancelTask(task_id)
                return {"cancelada": task_id}
            if task_id:
                st = ee.data.getTaskStatus(task_id)
                st = (st or [{}])[0] if isinstance(st, list) else (st or {})
                return {"tarea": task_id, "estado": st.get("state"), "tipo": st.get("task_type"), "descripcion": st.get("description"), "error": eeng.redact(st.get("error_message") or "")[:400] or None,
                        "destino": st.get("destination_uris")}
            return {"tareas": eeng.task_rows(ee)}

        return self._ee_run("Earth Engine: tareas", work, lambda p, v: p.complete(_dump(v, 6000), False))


def register_methods(net_tools_cls):
    """Copia los manejadores a NetTools (webtools.install los pasa despues a ToolBox)."""
    for key, value in EeTools.__dict__.items():
        if key.startswith("_ee_") or key == "_tool_earth_engine":
            setattr(net_tools_cls, key, value)


# Al final para evitar el import circular (tools -> webtools -> eetools -> tools).
from .tools import ToolError, _dump, _layer_summary, add_result_layer, find_layer  # noqa: E402
