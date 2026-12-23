"""Herramienta `sigeo_rd` (v0.7.4): capas publicas del SIGEO RD (Ministerio de Medio Ambiente). La logica pura esta en sigeo_core.py.

Lo que hace la herramienta: lista las capas del servicio y descarga una (con filtro por zona y/o por atributo, paginando) como GeoJSON en EPSG:4326
que se carga en el grupo "Claude". El plugin NO usa el inicio de sesion del visor ni su token interno.
"""
import json
import os
import time

from qgis.core import QgsVectorLayer

from . import geodata
from .sigeo_core import *  # noqa: F401,F403
from .sigeo_core import (BASE, CITA, HOST, MAX_FEATURES, MAX_PAGE_BYTES, SCHEMA, TOOL, VISOR, SigeoError, clean_fields, clean_where, count_url, find_layer,
                         page_url, parse_count, parse_info, parse_page, service_url, write_geojson)


class SigeoTools:
    def _sg_json(self, res):
        try:
            return json.loads(res.text())
        except ValueError:
            raise ToolError("SIGEO RD: el servidor no devolvio JSON (puede estar en mantenimiento).")

    def _tool_sigeo_rd(self, args):
        action = geodata.fold(args.get("action") or "").strip()
        if action not in ("capas", "descargar"):
            raise ToolError("action debe ser capas o descargar.")
        bbox = None
        if action == "descargar":
            if not str(args.get("capa") if args.get("capa") is not None else "").strip():
                raise ToolError("Indica capa (nombre o id); action='capas' las lista.")
            if args.get("bbox") not in (None, "", []) or args.get("capa_region"):
                bbox = self._ie_region({"bbox": args.get("bbox"), "capa": args.get("capa_region")})
            try:
                clean_where(args.get("where"))
                clean_fields(args.get("campos"))
            except SigeoError as exc:
                raise ToolError(str(exc))
        self._gate(BASE)
        pending, state = self._pending()

        def info_done(res):
            try:
                info = parse_info(self._sg_json(res))
                if action == "capas":
                    out = {"servicio": BASE, "visor": VISOR, "capas": info["capas"], "registros_por_consulta": info["max_registros"],
                           "nota": "Servicio ArcGIS publico del Ministerio (sin token). El visor tiene mas capas (cuencas, aves, regiones...) que exigen sesion en la web: el plugin no las descarga.",
                           "descargar": "sigeo_rd action='descargar' capa='<nombre o id>' [bbox|capa_region] [where]", "cita": CITA}
                    return pending.complete(geodata.untrusted(json.dumps(out, ensure_ascii=False, indent=1), HOST), False)
                layer = find_layer(info["capas"], args.get("capa"))
            except SigeoError as exc:
                raise ToolError(str(exc))
            self._request(pending, state, count_url(layer["id"], args.get("where"), bbox), lambda r: self._guard(pending, lambda: count_done(r, info, layer)),
                          "sigeo_rd", headers={"Accept": "application/json"}, max_bytes=1_000_000, timeout_ms=60000)

        def count_done(res, info, layer):
            try:
                total = parse_count(self._sg_json(res))
            except SigeoError as exc:
                raise ToolError(str(exc))
            if total == 0:
                raise ToolError("La capa %s no tiene registros con ese filtro." % layer["nombre"])
            if total > MAX_FEATURES:
                raise ToolError("La capa %s tiene %d registros con ese filtro (maximo %d): acota con bbox/capa_region o where." % (layer["nombre"], total, MAX_FEATURES))
            acc = {"features": []}
            size = max(1, min(info["max_registros"], 2000))

            def next_page():
                self._request(pending, state, page_url(layer["id"], args.get("where"), bbox, args.get("campos"), len(acc["features"]), size),
                              lambda r: self._guard(pending, lambda: got(r)), "sigeo_rd", headers={"Accept": "application/json"},
                              max_bytes=MAX_PAGE_BYTES, timeout_ms=180000)

            def got(r):
                try:
                    feats, more = parse_page(self._sg_json(r))
                except SigeoError as exc:
                    raise ToolError(str(exc))
                acc["features"] += feats
                if feats and more and len(acc["features"]) < total:
                    return next_page()
                self._sg_finish(pending, args, info, layer, total, acc["features"], bbox)

            next_page()

        self._guard(pending, lambda: self._request(pending, state, service_url("", {"f": "json"}), lambda r: self._guard(pending, lambda: info_done(r)),
                                                   "sigeo_rd", headers={"Accept": "application/json"}, max_bytes=2_000_000, timeout_ms=60000))
        return pending

    def _sg_finish(self, pending, args, info, layer, total, feats, bbox):
        if not feats:
            raise ToolError("El servidor no devolvio entidades para %s." % layer["nombre"])
        folder = geodata.data_dir("sigeo_rd")
        path = write_geojson(os.path.join(folder, "sigeo_%s_%s.geojson" % (geodata.safe_filename(layer["nombre"], "capa")[:50], time.strftime("%Y%m%d_%H%M%S"))), feats)
        name = args.get("name") or "SIGEO RD - %s" % layer["nombre"]
        qlayer = QgsVectorLayer(path, name, "ogr")
        props = feats[0].get("properties") or {}
        out = {"capa": name, "capa_servicio": layer["nombre"], "id_servicio": layer["id"], "geometria": layer["geometria"], "entidades": len(feats), "entidades_con_el_filtro": total,
               "archivo": path, "campos": list(props.keys())[:30], "filtro": {"bbox": bbox, "where": clean_where(args.get("where")) if args.get("where") else None},
               "primeras_filas": [f.get("properties") for f in feats[:3]], "cita": CITA}
        if len(feats) < total:
            out["aviso"] = "Se recibieron %d de %d registros." % (len(feats), total)
        if qlayer.isValid():
            add_result_layer(qlayer)
        else:
            out["aviso"] = "QGIS no pudo abrir el GeoJSON; cargalo con add_layer."
        pending.complete(geodata.untrusted(json.dumps(out, ensure_ascii=False, indent=1, default=str)[:9000], HOST), False)


def register_methods(net_tools_cls):
    for key, value in SigeoTools.__dict__.items():
        if key.startswith("_sg_") or key == "_tool_sigeo_rd":
            setattr(net_tools_cls, key, value)


# Al final para evitar el import circular (tools -> webtools -> sigeo -> tools).
from .tools import ToolError, add_result_layer  # noqa: E402
