"""Herramienta `iearth` (v0.7.1): datos de iEarth DataHub (Laboratorio Peng Cheng, Star Cloud), por ejemplo GAIA (id=13).

Lo que hace: consulta el catalogo y el indice de mosaicos de iEarth (publico, sin sesion), dice que mosaicos cubren tu zona y anio,
y carga/mosaica/recorta en QGIS los .tif que el usuario haya descargado con su propia cuenta. La DESCARGA exige iniciar sesion en
iEarth: el plugin no la automatiza ni pide ni guarda tokens.
"""
import json
import os
import re
import time

from qgis.core import QgsApplication, QgsRasterLayer, QgsTask

from . import geodata

TOOL = "iearth"
API = "https://data-starcloud.pcl.ac.cn/aiforearth/api"
SITE = "https://data-starcloud.pcl.ac.cn/iearthdata"
DEFAULT_ID = 13
MAX_YEARS = 12
MAX_TILES_REPLY = 60
KNOWN = {13: "GAIA: superficie artificial impermeable global, anual 1985-2025 (30 m, mosaicos de 5x5 grados)"}

SCHEMA = {
    "name": TOOL,
    "description": (
        "Datos de iEarth DataHub (Laboratorio Peng Cheng): por defecto id=13 = GAIA (superficie construida/impermeable anual 1985-2025, 30 m). "
        "El indice es publico pero la DESCARGA exige que el usuario inicie sesion en https://data-starcloud.pcl.ac.cn/iearthdata: el plugin no la automatiza ni pide tokens. "
        "Flujo: catalogo (que anios/capas hay) -> buscar (mosaicos que cubren la region y el/los anios, tamano, cuales ya estan en disco y una lista para bajarlos tu mismo) -> "
        "el usuario descarga los .tif a la carpeta indicada -> cargar (mosaica, recorta a la region y abre la capa). "
        "Para GAIA 1985-2018 tambien sirve Google Earth Engine (asset Tsinghua/FROM-GLC/GAIA/v10) sin descargar nada. Cita: Gong et al. (2020), Remote Sensing of Environment 236, 111510."
    ),
    "input_schema": {
        "type": "object",
        "properties": {
            "action": {"type": "string", "enum": ["catalogo", "buscar", "cargar"]},
            "id": {"type": "integer", "description": "Id del dato en iEarth (13 = GAIA). Otros ids funcionan si comparten la misma estructura (sin verificar)."},
            "anios": {"type": "array", "items": {"type": "string"}, "description": "Anios o rangos: [\"2020\"], [\"2000-2005\"], [\"1990\", \"2024\"] (maximo 12)"},
            "bbox": {"type": "array", "items": {"type": "number"}, "minItems": 4, "maxItems": 4, "description": "[oeste, sur, este, norte] en EPSG:4326"},
            "capa": {"type": "string", "description": "Capa del proyecto cuya extension define la region (se reproyecta a EPSG:4326)"},
            "carpeta": {"type": "string", "description": "Carpeta donde estan (o se pondran) los .tif descargados; por defecto la carpeta de datos del plugin (iearth)"},
            "recortar": {"type": "boolean", "description": "cargar: recorta a la region y guarda un GeoTIFF pequeno (true por defecto)"},
            "name": {"type": "string", "description": "cargar: nombre de la capa"},
        },
        "required": ["action"],
    },
}

INSTRUCCIONES = (
    "Descarga (la haces tu, con tu cuenta): 1) inicia sesion en https://data-starcloud.pcl.ac.cn/iearthdata/login; "
    "2) abre https://data-starcloud.pcl.ac.cn/iearthdata/map?id={id}&r_id={id}; 3) elige/descarga los archivos de la lista "
    "(el codigo de la pagina indica que permite dibujar un poligono para seleccionar mosaicos y ofrece una herramienta de descarga masiva en la propia plataforma: usa solo la que ofrezca el sitio oficial); "
    "4) guarda los .tif en la carpeta indicada y pidele al agente action='cargar'."
)


class IearthError(Exception):
    pass


# ----------------------------------------------------------------- logica pura
def parse_years(spec, available=None):
    """['2000-2003', '2010'] -> [2000, 2001, 2002, 2003, 2010] (ordenado, sin repetir)."""
    if spec in (None, "", []):
        return []
    items = spec if isinstance(spec, (list, tuple)) else re.split(r"[;,\s]+", str(spec))
    out = set()
    for it in items:
        s = str(it).strip()
        if not s:
            continue
        m = re.fullmatch(r"(\d{4})\s*[-:/]\s*(\d{4})", s)
        if m:
            a, b = int(m.group(1)), int(m.group(2))
            if b < a:
                raise IearthError("Rango de anios invertido: %s." % s)
            out.update(range(a, b + 1))
        elif re.fullmatch(r"\d{4}", s):
            out.add(int(s))
        else:
            raise IearthError("Anio no valido: '%s' (usa 2020 o 2000-2005)." % s)
    years = sorted(out)
    if available is not None:
        missing = [y for y in years if y not in available]
        if missing:
            raise IearthError("Ese dato no tiene los anios %s. Disponibles: %s." % (", ".join(map(str, missing)), _span(sorted(available))))
    if len(years) > MAX_YEARS:
        raise IearthError("Pediste %d anios; el maximo por consulta es %d." % (len(years), MAX_YEARS))
    return years


def _span(years):
    if not years:
        return "ninguno"
    return "%d-%d (%d anios)" % (years[0], years[-1], len(years)) if len(years) > 3 else ", ".join(map(str, years))


def parse_catalog(data):
    """Respuesta de getCatalogTree -> {'table', 'suffix', 'tipo', 'grupos': [{'label', 'hijos': [{'label', 'anio'}]}]}."""
    if not isinstance(data, dict) or not data.get("table") or not isinstance(data.get("catalog"), list):
        raise IearthError("iEarth no devolvio un catalogo para ese id (¿id inexistente o servicio en mantenimiento?).")
    groups = []
    for g in data["catalog"]:
        kids = []
        for c in g.get("children") or []:
            label = str(c.get("label") or "")
            m = re.findall(r"(?<!\d)(\d{4})(?!\d)", label)
            kids.append({"label": label, "anio": int(m[-1]) if m else None})
        groups.append({"label": str(g.get("label") or ""), "hijos": kids})
    return {"table": str(data["table"]), "suffix": str(data.get("suffix") or ""), "tipo": str(data.get("type") or ""), "grupos": groups}


def years_available(cat):
    return {k["anio"]: (g["label"], k["label"]) for g in cat["grupos"] for k in g["hijos"] if k["anio"] is not None}


def bbox_ok(bbox):
    try:
        w, s, e, n = [float(x) for x in bbox]
    except (TypeError, ValueError):
        raise IearthError("bbox debe ser [oeste, sur, este, norte] con numeros.")
    if not (-180 <= w < e <= 180 and -90 <= s < n <= 90):
        raise IearthError("bbox no valido o invertido: usa [oeste, sur, este, norte] en grados (EPSG:4326).")
    return [w, s, e, n]


def polygon_wkt(b):
    w, s, e, n = b
    return "POLYGON((%s %s, %s %s, %s %s, %s %s, %s %s))" % (w, s, e, s, e, n, w, n, w, s)


def tile_rows(items):
    """Respuesta de polygonQuery -> filas normalizadas y ordenadas."""
    rows = []
    for it in items or []:
        coords = it.get("coords") or []
        xs, ys = coords[0::2], coords[1::2]
        foot = [round(min(xs), 4), round(min(ys), 4), round(max(xs), 4), round(max(ys), 4)] if xs and ys else None
        rows.append({"archivo": str(it.get("file") or ""), "gid": it.get("gid"), "tamano_mb": round((it.get("size") or 0) / 1_048_576, 2), "huella": foot})
    rows.sort(key=lambda r: r["archivo"])
    return [r for r in rows if r["archivo"]]


def find_local(rows, folder):
    """Marca cada fila con 'ruta' si el .tif existe (busca en la carpeta y subcarpetas, sin distinguir mayusculas)."""
    found = {}
    if folder and os.path.isdir(folder):
        for base, _dirs, files in os.walk(folder):
            for f in files:
                found.setdefault(f.lower(), os.path.join(base, f))
    for r in rows:
        r["ruta"] = found.get(r["archivo"].lower())
        r["en_disco"] = bool(r["ruta"])
    return rows


def window(bbox):
    """projWin de GDAL: [ulx, uly, lrx, lry]."""
    w, s, e, n = bbox
    return [w, n, e, s]


def gdal_mosaic_clip(paths, bbox, out_path, nodata=None):
    """Mosaica (si hay varios) y recorta a bbox (o copia entera si bbox es None). Devuelve out_path. Necesita GDAL (viene con QGIS)."""
    from osgeo import gdal  # noqa: PLC0415

    gdal.UseExceptions()
    src = paths[0]
    vrt = None
    if len(paths) > 1:
        vrt = out_path + ".vrt"
        ds = gdal.BuildVRT(vrt, list(paths))
        if ds is None:
            raise IearthError("GDAL no pudo mosaicar los archivos.")
        ds = None
        src = vrt
    opts = {"format": "GTiff", "creationOptions": ["COMPRESS=DEFLATE", "TILED=YES"]}
    if bbox:
        opts["projWin"] = window(bbox)
        opts["projWinSRS"] = "EPSG:4326"
    res = gdal.Translate(out_path, src, **opts)
    if res is None:
        raise IearthError("GDAL no pudo recortar el raster.")
    res = None
    if vrt and os.path.exists(vrt):
        try:
            os.remove(vrt)
        except OSError:
            pass
    return out_path


# ----------------------------------------------------------------- herramienta
class IearthTools:
    def _ie_get(self, pending, state, path, on_ok):
        url = API + path
        self._gate(url)
        self._request(pending, state, url, lambda res: on_ok(self._ie_json(res)), "iearth", method="GET", headers={"Accept": "application/json"}, max_bytes=2_000_000, timeout_ms=60000)

    def _ie_post(self, pending, state, path, payload, on_ok):
        url = API + path
        self._gate(url)
        body = json.dumps({"params": payload}).encode("utf-8")
        self._request(pending, state, url, lambda res: on_ok(self._ie_json(res)), "iearth", method="POST",
                      headers={"Accept": "application/json", "Content-Type": "application/json"}, body=body, max_bytes=4_000_000, timeout_ms=60000)

    @staticmethod
    def _ie_json(res):
        try:
            return json.loads(res.text())
        except ValueError:
            raise ToolError("iEarth no devolvio JSON (puede estar en mantenimiento o haber cambiado su servicio).")

    def _ie_region(self, args):
        from qgis.core import QgsCoordinateReferenceSystem, QgsCoordinateTransform, QgsProject

        if args.get("bbox") not in (None, "", []):
            try:
                return bbox_ok(args["bbox"])
            except IearthError as exc:
                raise ToolError(str(exc))
        if args.get("capa"):
            layer = find_layer(args["capa"])
            ext = layer.extent()
            if ext.isNull() or ext.isEmpty():
                raise ToolError("La capa '%s' no tiene extension." % layer.name())
            tr = QgsCoordinateTransform(layer.crs(), QgsCoordinateReferenceSystem("EPSG:4326"), QgsProject.instance().transformContext())
            e = tr.transformBoundingBox(ext)
            try:
                return bbox_ok([e.xMinimum(), e.yMinimum(), e.xMaximum(), e.yMaximum()])
            except IearthError as exc:
                raise ToolError(str(exc))
        return None

    def _ie_folder(self, args):
        folder = str(args.get("carpeta") or "").strip() or geodata.data_dir("iearth")
        return os.path.normpath(os.path.expanduser(folder))

    def _tool_iearth(self, args):
        action = geodata.fold(args.get("action") or "").strip()
        if action not in ("catalogo", "buscar", "cargar"):
            raise ToolError("action debe ser catalogo, buscar o cargar.")
        try:
            ds_id = int(args.get("id") or DEFAULT_ID)
        except (TypeError, ValueError):
            raise ToolError("id debe ser un numero entero (13 = GAIA).")
        if ds_id < 1 or ds_id > 10000:
            raise ToolError("id fuera de rango.")
        try:
            wanted = parse_years(args.get("anios"))
        except IearthError as exc:
            raise ToolError(str(exc))
        region = self._ie_region(args) if action != "catalogo" else None
        if action in ("buscar", "cargar"):
            if region is None:
                raise ToolError("Indica la region: bbox=[oeste,sur,este,norte] o capa=<nombre de capa>.")
            if not wanted:
                raise ToolError("Indica anios (por ejemplo [\"2020\"] o [\"2000-2005\"]).")
        folder = self._ie_folder(args)
        pending, state = self._pending()

        def catalog_done(raw):
            try:
                cat = parse_catalog(raw)
            except IearthError as exc:
                raise ToolError(str(exc))
            avail = years_available(cat)
            if action == "catalogo":
                ys = sorted(avail)
                out = {"id": ds_id, "descripcion": KNOWN.get(ds_id, "Dato de iEarth (sin verificar)"), "tabla": cat["table"], "tipo": cat["tipo"], "extension": cat["suffix"],
                       "grupos": [{"nombre": g["label"], "elementos": len(g["hijos"])} for g in cat["grupos"]], "anios": _span(ys) if ys else None,
                       "elementos_sin_anio": [k["label"] for g in cat["grupos"] for k in g["hijos"] if k["anio"] is None][:20],
                       "pagina": "%s/map?id=%d&r_id=%d" % (SITE, ds_id, ds_id), "acceso": "Indice publico; la descarga exige iniciar sesion en iEarth.",
                       "cita": "iEarth DataHub (Laboratorio Peng Cheng); para GAIA: Gong et al. (2020), Remote Sensing of Environment 236, 111510."}
                return pending.complete(geodata.untrusted(json.dumps(out, ensure_ascii=False, indent=1), "data-starcloud.pcl.ac.cn"), False)
            try:
                years = parse_years(wanted, set(avail))
            except IearthError as exc:
                raise ToolError(str(exc))
            self._ie_tiles(pending, state, ds_id, cat, avail, years, region, folder, args, action)

        self._guard(pending, lambda: self._ie_get(pending, state, "/data/getCatalogTree?id=%d" % ds_id, lambda raw: self._guard(pending, lambda: catalog_done(raw))))
        return pending

    def _ie_tiles(self, pending, state, ds_id, cat, avail, years, region, folder, args, action):
        result = {}
        queue = list(years)

        def next_year():
            if not queue:
                return self._guard(pending, lambda: finish())
            y = queue.pop(0)
            group, child = avail[y]
            self._ie_post(pending, state, "/data/polygonQuery", {"polygon": polygon_wkt(region), "table": cat["table"], "path": "%s/%s" % (group, child)},
                          lambda raw: got(y, raw))

        def got(y, raw):
            if not isinstance(raw, list):
                return pending.complete("iEarth devolvio una respuesta inesperada para %d." % y, True)
            result[y] = find_local(tile_rows(raw), folder)
            next_year()

        def finish():
            if action == "buscar":
                return self._ie_report(pending, ds_id, cat, years, region, folder, result)
            self._ie_load(pending, state, ds_id, years, region, folder, result, args)

        next_year()

    def _ie_report(self, pending, ds_id, cat, years, region, folder, result):
        total_mb = sum(r["tamano_mb"] for rows in result.values() for r in rows)
        missing = [r for rows in result.values() for r in rows if not r["en_disco"]]
        out = {"id": ds_id, "region": region, "carpeta": folder, "mosaicos_totales": sum(len(v) for v in result.values()), "tamano_total_mb": round(total_mb, 1),
               "faltan_por_descargar": len(missing), "anios": {}}
        for y in years:
            rows = result.get(y, [])
            out["anios"][str(y)] = {"mosaicos": [{"archivo": r["archivo"], "mb": r["tamano_mb"], "huella": r["huella"], "en_disco": r["en_disco"]} for r in rows[:MAX_TILES_REPLY]],
                                    "total_mb": round(sum(r["tamano_mb"] for r in rows), 1)}
            if not rows:
                out["anios"][str(y)]["aviso"] = "Sin mosaicos para esa region (sobre el mar, fuera de cobertura o aun no publicado)."
        folder_list = None
        if missing:
            os.makedirs(folder, exist_ok=True)
            folder_list = os.path.join(folder, "lista_iearth_%d_%s.txt" % (ds_id, time.strftime("%Y%m%d_%H%M%S")))
            with open(folder_list, "w", encoding="utf-8") as fh:
                fh.write("\n".join(r["archivo"] for r in missing) + "\n")
            out["lista_archivos"] = folder_list
            out["como_descargar"] = INSTRUCCIONES.format(id=ds_id)
        else:
            out["siguiente"] = "Ya estan todos en disco: usa action='cargar'."
        out["cita"] = "iEarth DataHub (Laboratorio Peng Cheng). GAIA: Gong et al. (2020), Remote Sensing of Environment 236, 111510."
        pending.complete(geodata.untrusted(json.dumps(out, ensure_ascii=False, indent=1), "data-starcloud.pcl.ac.cn"), False)

    def _ie_load(self, pending, state, ds_id, years, region, folder, result, args):
        todo = {y: rows for y, rows in result.items() if rows}
        if not todo:
            return pending.complete("Ninguno de esos anios tiene mosaicos en esa region.", True)
        lacking = [r["archivo"] for rows in todo.values() for r in rows if not r["en_disco"]]
        if lacking:
            os.makedirs(folder, exist_ok=True)
            return pending.complete("Faltan %d archivo(s) en %s: %s%s.\nDescargalos con tu cuenta de iEarth y vuelve a pedir 'cargar'. (action='buscar' te da la lista y los pasos.)" % (
                len(lacking), folder, ", ".join(lacking[:8]), " ..." if len(lacking) > 8 else ""), True)
        clip = args.get("recortar", True) is not False
        out_dir = geodata.data_dir("iearth")
        stamp = time.strftime("%Y%m%d_%H%M%S")
        tag = "%.3f_%.3f_%.3f_%.3f" % tuple(region)

        def work(task):
            made = []
            for i, (y, rows) in enumerate(sorted(todo.items())):
                if task.isCanceled():
                    raise IearthError("Cancelado.")
                dest = os.path.join(out_dir, "iearth_%d_%d_%s_%s.tif" % (ds_id, y, tag.replace("-", "m"), stamp))
                gdal_mosaic_clip([r["ruta"] for r in rows], region if clip else None, dest)
                made.append((y, dest, len(rows)))
                task.setProgress(100.0 * (i + 1) / len(todo))
            return made

        def done(p, made):
            layers = []
            for y, path, n in made:
                nm = (args.get("name") or "iEarth %d" % ds_id) + (" %d" % y if len(made) > 1 or not args.get("name") else "")
                layer = QgsRasterLayer(path, nm)
                if not layer.isValid():
                    layers.append({"anio": y, "archivo": path, "aviso": "QGIS no pudo abrir el resultado"})
                    continue
                add_result_layer(layer)
                info = {"anio": y, "capa": layer.name(), "archivo": path, "mosaicos_unidos": n, "crs": layer.crs().authid(), "tamano_px": [layer.width(), layer.height()]}
                try:
                    st = layer.dataProvider().bandStatistics(1)
                    info["valores"] = {"min": st.minimumValue, "max": st.maximumValue, "media": round(st.mean, 4)}
                except Exception:  # noqa: BLE001
                    pass
                layers.append(info)
            res = {"id": ds_id, "region": region if clip else "mosaico completo", "capas": layers,
                   "nota": "No se aplico estilo por valores: revisa el rango de 'valores' y la ficha del dato antes de simbolizar.",
                   "cita": "iEarth DataHub (Laboratorio Peng Cheng). GAIA: Gong et al. (2020), Remote Sensing of Environment 236, 111510."}
            p.complete(geodata.untrusted(json.dumps(res, ensure_ascii=False, indent=1), "data-starcloud.pcl.ac.cn"), False)

        self._ee_run("iEarth: preparando raster", work, done, pending, state)


def register_methods(net_tools_cls):
    for key, value in IearthTools.__dict__.items():
        if key.startswith("_ie_") or key == "_tool_iearth":
            setattr(net_tools_cls, key, value)


# Al final para evitar el import circular (tools -> webtools -> iearthtools -> tools).
from .tools import ToolError, add_result_layer, find_layer  # noqa: E402
