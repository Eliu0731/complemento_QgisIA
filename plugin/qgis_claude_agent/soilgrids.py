"""Herramienta `soilgrids` (v0.7.5): textura del suelo de SoilGrids 2.0 (ISRIC) por el WCS abierto, sin cuenta ni token.

Ver soilgrids_core.py para lo verificado (formato, unidades, el 0 = sin dato) y para la logica sin QGIS.
Acciones: info (sin red), descargar (rasters en g/kg + %), textura (clases USDA y, si el usuario aporta la tabla, K).
"""
import json
import os
import time

from qgis.core import QgsRasterLayer

from . import geodata
from .soilgrids_core import *  # noqa: F401,F403
from .soilgrids_core import (CITA, HOST, MAX_ARCHIVOS, MAX_LADO_GRADOS, NOMBRES_VAR, PROFUNDIDADES, SCHEMA, TEXTURAS, TOOL, VARIABLES, WCS, SoilgridsError,
                             clean_ranges, free_name, k_class_colors, make_k, make_pct, make_texture, plan, stem, table_k, wcs_url)

MAX_BYTES = 80_000_000


class SoilgridsTools:
    def _sg2_region(self, args):
        region = self._ie_region({"bbox": args.get("bbox"), "capa": args.get("capa_region")})
        return region

    def _tool_soilgrids(self, args):
        action = geodata.fold(args.get("action") or "").strip()
        if action not in ("info", "descargar", "textura"):
            raise ToolError("action debe ser info, descargar o textura.")
        if action == "info":
            out = {"variables": {k: NOMBRES_VAR[k] for k in VARIABLES}, "profundidades": list(PROFUNDIDADES), "estadisticos": ["mean", "Q0.05", "Q0.5", "Q0.95", "uncertainty"],
                   "unidad_original": "g/kg (dividir entre 10 = %); en el WCS el valor 0 es 'sin dato' (mar, agua, urbano)", "resolucion": "250 m", "licencia": "CC BY 4.0",
                   "servicio": WCS + "?map=/map/<clay|sand|silt>.map", "region_maxima": "%g x %g grados" % (MAX_LADO_GRADOS, MAX_LADO_GRADOS),
                   "ejemplos": ["soilgrids action='descargar' bbox=[-71.7,17.7,-70.9,18.4] profundidades=['0-5cm','5-15cm']",
                                "soilgrids action='textura' capa_region='Provincias' profundidades=['0-5cm']"],
                   "k": "El plugin no trae tabla de conductividad hidraulica: pasa k_por_textura (cm/h por clase) y, si quieres clases, rangos_k, citando la fuente de la tabla.",
                   "cita": CITA}
            return json.dumps(out, ensure_ascii=False, indent=1)
        try:
            region = self._sg2_region(args)
            job_plan = plan(args, action, region)
        except SoilgridsError as exc:
            raise ToolError(str(exc))
        self._gate(WCS)
        folder = geodata.data_dir("soilgrids")
        stamp = time.strftime("%Y%m%d_%H%M%S")
        bbox = job_plan["bbox"]
        for j in job_plan["jobs"]:
            j["dest"] = free_name(folder, stem(j, bbox, stamp) + "_gkg.tif")
        pending, state = self._pending()
        queue = list(job_plan["jobs"])

        def next_job():
            if not queue:
                return self._sg2_process(pending, state, args, action, job_plan, folder, stamp)
            job = queue.pop(0)
            self._request(pending, state, wcs_url(job["var"], job["coverage"], bbox), lambda res, job=job: self._guard(pending, lambda: got(res, job)),
                          "soilgrids", headers={"Accept": "image/tiff, */*"}, max_bytes=MAX_BYTES, to_file=job["dest"], timeout_ms=600000)

        def got(res, job):
            head = b""
            try:
                with open(res.path, "rb") as fh:
                    head = fh.read(512)
            except (OSError, TypeError):
                pass
            if not geodata.looks_like_tiff(head):
                msg = head.decode("utf-8", "replace").strip()[:300]
                try:
                    os.remove(res.path)
                except OSError:
                    pass
                raise ToolError("ISRIC no devolvio un GeoTIFF para %s%s." % (job["coverage"], (": " + msg) if msg else ""))
            job["bytes"] = res.size
            next_job()

        self._guard(pending, next_job)
        return pending

    def _sg2_process(self, pending, state, args, action, job_plan, folder, stamp):
        bbox, jobs = job_plan["bbox"], job_plan["jobs"]
        prefix = args.get("name") or "SoilGrids"
        kmap = table_k(args.get("k_por_textura")) if action == "textura" else {}
        ranges = clean_ranges(args.get("rangos_k")) if action == "textura" else []
        by_depth = {}
        for j in jobs:
            by_depth.setdefault(j["prof"], {})[j["var"]] = j["dest"]

        def work(task):
            made = []
            n = len(by_depth)
            for i, (prof, raws) in enumerate(by_depth.items()):
                if task.isCanceled():
                    raise SoilgridsError("Cancelado.")
                tag = "%s_%s_%s" % (prof, job_plan["stat"], stamp)
                if action == "descargar":
                    outs = make_pct(raws, lambda v, tag=tag: free_name(folder, "soilgrids_%s_%s_pct.tif" % (v, tag)))
                    for v, path in outs.items():
                        made.append({"tipo": "pct", "var": v, "prof": prof, "archivo": path, "crudo": raws[v]})
                else:
                    tex_path = free_name(folder, "soilgrids_textura_%s.tif" % tag)
                    cls, counts, (gt, proj) = make_texture(raws, tex_path)
                    item = {"tipo": "textura", "prof": prof, "archivo": tex_path, "pixeles": counts, "crudos": raws}
                    if kmap:
                        kp = free_name(folder, "soilgrids_K_cm_h_%s.tif" % tag)
                        cp = free_name(folder, "soilgrids_K_clases_%s.tif" % tag) if ranges else None
                        item["k_archivo"] = kp
                        counts_k = make_k(cls, kmap, ranges, gt, proj, kp, cp)
                        if cp:
                            item["k_clases_archivo"], item["k_clases_pixeles"] = cp, counts_k
                    made.append(item)
                task.setProgress(100.0 * (i + 1) / n)
            return made

        def done(p, made):
            from qgis.core import QgsPalettedRasterRenderer

            layers, notes = [], []

            def add(path, name, kind, extra=None, palette=None):
                layer = QgsRasterLayer(path, name)
                if not layer.isValid():
                    notes.append("QGIS no pudo abrir %s" % path)
                    return
                if kind == "paleta":
                    try:
                        # colores y etiquetas propios (classDataFromRaster no respeta la paleta del GeoTIFF en todas las versiones)
                        from qgis.PyQt.QtGui import QColor

                        items = palette or []
                        classes = [QgsPalettedRasterRenderer.Class(code, QColor(*rgb), label) for code, rgb, label in items]
                        layer.setRenderer(QgsPalettedRasterRenderer(layer.dataProvider(), 1, classes))
                    except Exception:  # noqa: BLE001
                        pass
                else:
                    self._sg2_ramp(layer)
                add_result_layer(layer)
                info = {"capa": layer.name(), "archivo": path, "tamano_px": [layer.width(), layer.height()], "crs": layer.crs().authid()}
                try:
                    st = layer.dataProvider().bandStatistics(1)
                    info["valores"] = {"min": round(st.minimumValue, 3), "max": round(st.maximumValue, 3), "media": round(st.mean, 3)}
                except Exception:  # noqa: BLE001
                    pass
                if extra:
                    info.update(extra)
                layers.append(info)

            for m in made:
                if m["tipo"] == "pct":
                    add(m["archivo"], "%s %s %s (%%) %s" % (prefix, NOMBRES_VAR[m["var"]], m["prof"], job_plan["stat"]), "rampa", {"crudo_g_kg": m["crudo"]})
                else:
                    add(m["archivo"], "%s textura USDA %s" % (prefix, m["prof"]), "paleta", {"pixeles_por_clase": m["pixeles"]}, [(c, rgb, es) for c, _, es, rgb in TEXTURAS])
                    if m.get("k_archivo"):
                        add(m["k_archivo"], "%s K (cm/h) %s" % (prefix, m["prof"]), "rampa")
                    if m.get("k_clases_archivo"):
                        cols = k_class_colors(len(ranges))
                        add(m["k_clases_archivo"], "%s K clases %s" % (prefix, m["prof"]), "paleta", {"pixeles_por_clase": m["k_clases_pixeles"]},
                            [(i, cols[i], lab) for i, (_, lab) in enumerate(ranges, 1)])
            res = {"region": bbox, "estadistico": job_plan["stat"], "profundidades": job_plan["profundidades"], "capas": layers, "unidades": "% (0-100); el sin dato de SoilGrids (0 g/kg) esta enmascarado",
                   "descargas": [{"cobertura": j["coverage"], "bytes": j.get("bytes")} for j in jobs], "cita": CITA}
            if action == "textura":
                res["textura"] = "Clases USDA de 12 (triangulo de textura) calculadas con arena, limo y arcilla de SoilGrids; sin dato donde SoilGrids no tiene prediccion."
                if args.get("k_por_textura"):
                    res["k"] = "K asignado con la tabla que aporto el usuario (cm/h): cita su fuente. SoilGrids no incluye K ni estructura/macroporos: es una estimacion por clase, no una medida."
                else:
                    res["k"] = "Sin k_por_textura no se calcula K: si lo quieres, aporta la tabla (cm/h por clase) y su fuente."
            if notes:
                res["avisos"] = notes
            p.complete(geodata.untrusted(json.dumps(res, ensure_ascii=False, indent=1, default=str)[:9000], HOST), False)

        self._ee_run("SoilGrids: preparando rasters", work, done, pending, state)

    @staticmethod
    def _sg2_ramp(layer):
        """Rampa continua (min-max real de la capa) sin tocar los datos."""
        try:
            from qgis.core import QgsColorRampShader, QgsRasterShader, QgsSingleBandPseudoColorRenderer, QgsStyle

            st = layer.dataProvider().bandStatistics(1)
            lo, hi = st.minimumValue, st.maximumValue
            if not hi > lo:
                return
            ramp = QgsStyle.defaultStyle().colorRamp("Viridis")
            shader = QgsColorRampShader(lo, hi, ramp, QgsColorRampShader.Interpolated)
            shader.classifyColorRamp(5, -1, layer.extent(), layer.dataProvider())
            raster_shader = QgsRasterShader()
            raster_shader.setRasterShaderFunction(shader)
            layer.setRenderer(QgsSingleBandPseudoColorRenderer(layer.dataProvider(), 1, raster_shader))
        except Exception:  # noqa: BLE001
            pass


def register_methods(net_tools_cls):
    for key, value in SoilgridsTools.__dict__.items():
        if key.startswith("_sg2_") or key == "_tool_soilgrids":
            setattr(net_tools_cls, key, value)


# Al final para evitar el import circular (tools -> webtools -> soilgrids -> tools).
from .tools import ToolError, add_result_layer  # noqa: E402
