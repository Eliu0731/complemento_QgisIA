"""Herramienta `datagua` (v0.7.2): plataformas de DATAGUA (https://www.datagua.com/plataformas, Gabriel Barinas).

Que hay en esa pagina (revisado el 20-dic-2026):
- "Estaciones de Medicion": mapa de Google My Maps con las estaciones historicas de lluvia, caudal, temperatura, evaporacion...
  del INDRHI y la ONAMET, y las regiones hidrograficas. Se puede exportar como KML publico (sin cuenta).
- "Curvas IDF": mapa de Google My Maps con las estaciones pluviometricas con curvas intensidad-duracion-frecuencia (IICA 1982,
  incluidas en el Reglamento Tecnico del INAPA 2018). Cada estacion enlaza su archivo de curvas en mega.nz.
- "Caudagua": tablero de Looker Studio con caudales mensuales historicos del INDRHI (Hydroserver de BYU). Sin API ni descarga publica.
- "Analisis de Maximas Diarias": aplicacion Streamlit para ajustar precipitaciones maximas diarias. Interactiva, sin API.

Lo que hace la herramienta: descarga el KML de los dos mapas (con confirmacion y limite de tamano), lo convierte a GeoJSON
(una capa por carpeta del mapa y tipo de geometria, con los campos de la ficha de cada punto) y lo carga en el grupo "Claude".
Caudagua y Maximas Diarias solo se abren en el navegador (open_in_browser): no se pueden automatizar.
La logica sin QGIS (KML -> GeoJSON, filtros, catalogo) esta en datagua_core.py; este modulo solo la conecta con el agente y las capas de QGIS.
"""

from qgis.core import QgsVectorLayer

from . import geodata, settings
from .datagua_core import *  # noqa: F401,F403
from .datagua_core import (  # noqa: F401  (nombres internos que usan las pruebas)
    ALIAS, CACHE_DAYS, CITA, GROUP, KML_HOST, MAPAS, MAX_FEATURES, MAX_KML_MB, PLATAFORMAS, SCHEMA, SITE, TOOL,
    DataguaError, _bounds, _child, _children, _coords, _geoms, _local, _merge, _num, _props, _ring, _strip_html, _text,
    clean_columns, filter_parsed, fresh, in_bbox, kml_url, layer_groups, layer_name, links_in, norm_capa, parse_kml, write_geojson,
)

import json
import os
import time


class DataguaTools:
    def _tool_datagua(self, args):
        action = geodata.fold(args.get("action") or "").strip()
        if action not in ("plataformas", "descargar"):
            raise ToolError("action debe ser plataformas o descargar.")
        if action == "plataformas":
            out = {"sitio": SITE, "plataformas": PLATAFORMAS,
                   "verificado": "Pagina revisada el 20-dic-2026; los dos mapas exportan KML publico. Caudagua y Maximas Diarias no tienen API.",
                   "cita": CITA}
            return json.dumps(out, ensure_ascii=False, indent=1)
        try:
            capa = norm_capa(args.get("capa"))
        except DataguaError as exc:
            raise ToolError(str(exc))
        bbox = None
        if args.get("bbox") not in (None, "", []) or args.get("capa_region"):
            bbox = self._ie_region({"bbox": args.get("bbox"), "capa": args.get("capa_region")})
        carpetas = args.get("carpetas") or []
        if isinstance(carpetas, str):
            carpetas = [carpetas]
        folder = geodata.data_dir("datagua")
        kml_path = os.path.join(folder, "datagua_%s.kml" % capa)
        if fresh(kml_path) and not args.get("actualizar"):
            with open(kml_path, "rb") as fh:
                return self._dg_finish(capa, fh.read(), kml_path, bbox, carpetas, cached=True)
        url = kml_url(capa)
        dec = geodata.check_url(url, {KML_HOST})
        if dec.kind != "ok":
            raise ToolError("URL bloqueada: %s." % dec.reason)
        max_mb = min(settings.max_download_mb(), MAX_KML_MB)
        ok, _ = self.confirm(
            "Descargar datos de DATAGUA",
            (args.get("reason") or "Mapa '%s' de DATAGUA (Google My Maps, KML publico)." % MAPAS[capa]["titulo"])
            + "\nDestino: %s\nLimite de tamano: %d MB. Se guarda una copia local de %d dias." % (kml_path, max_mb, CACHE_DAYS),
            url,
            False,
        )
        if not ok:
            raise ToolError("El usuario rechazo la descarga. No la reintentes sin preguntar.")
        pending, state = self._pending()
        tmp = kml_path + ".part"

        def done(res):
            with open(res.path, "rb") as fh:
                data = fh.read()
            try:
                text = self._dg_finish(capa, data, kml_path, bbox, carpetas, cached=False)
            except ToolError:
                try:
                    os.remove(res.path)
                except OSError:
                    pass
                raise
            os.replace(res.path, kml_path)
            pending.complete(text, False)

        self._request(pending, state, url, done, "datagua", headers={"Accept": "application/vnd.google-earth.kml+xml, application/xml, */*"},
                      max_bytes=max_mb * 1_000_000, to_file=tmp, timeout_ms=180000)
        return pending

    def _dg_finish(self, capa, data, kml_path, bbox, carpetas, cached):
        try:
            parsed = parse_kml(data)
        except DataguaError as exc:
            raise ToolError("DATAGUA: %s" % exc)
        total = sum(len(f["entidades"]) for f in parsed["carpetas"])
        sel = filter_parsed(parsed, bbox, carpetas)
        groups = layer_groups(sel)
        if not groups:
            disp = [f["nombre"] for f in parsed["carpetas"]]
            raise ToolError("Nada que cargar con esos filtros (%d entidades en el mapa). Carpetas del mapa: %s." % (total, ", ".join(disp[:30]) or "ninguna"))
        out_dir = os.path.join(geodata.data_dir("datagua"), "%s_%s" % (capa, time.strftime("%Y%m%d_%H%M%S")))
        os.makedirs(out_dir, exist_ok=True)
        layers = []
        for i, g in enumerate(groups, 1):
            fname = "%02d_%s_%s.geojson" % (i, geodata.safe_filename(g["carpeta"], "capa")[:60], g["grupo"])
            path = write_geojson(os.path.join(out_dir, fname), g["features"])
            name = layer_name(capa, g)
            layer = QgsVectorLayer(path, name, "ogr")
            info = {"capa": name, "carpeta": g["carpeta"], "geometria": g["grupo"], "entidades": len(g["features"]), "archivo": path,
                    "campos": list(g["features"][0]["properties"].keys())[:25],
                    "ejemplos": [f["properties"].get("nombre") for f in g["features"][:5] if f["properties"].get("nombre")]}
            n_links = links_in(g["features"])
            if n_links:
                info["enlaces"] = "%d entidades traen enlaces externos (p. ej. mega.nz): quedan en la tabla; el plugin no los descarga." % n_links
            if layer.isValid():
                add_result_layer(layer)
            else:
                info["aviso"] = "QGIS no pudo abrir el GeoJSON; cargalo con add_layer."
            layers.append(info)
        res = {"mapa": MAPAS[capa]["titulo"], "documento": parsed["documento"], "kml": kml_path,
               "origen": "copia local (menos de %d dias)" % CACHE_DAYS if cached else "descargado ahora de Google My Maps",
               "entidades_en_el_mapa": total, "entidades_cargadas": sum(x["entidades"] for x in layers),
               "carpetas_del_mapa": [f["nombre"] for f in parsed["carpetas"]], "filtro": {"bbox": bbox, "carpetas": carpetas or None},
               "capas": layers, "nota": MAPAS[capa]["descripcion"], "cita": CITA}
        return geodata.untrusted(json.dumps(res, ensure_ascii=False, indent=1), "datagua / google my maps")


def register_methods(net_tools_cls):
    for key, value in DataguaTools.__dict__.items():
        if key.startswith("_dg_") or key == "_tool_datagua":
            setattr(net_tools_cls, key, value)


# Al final para evitar el import circular (tools -> webtools -> datagua -> tools).
from .tools import ToolError, add_result_layer  # noqa: E402
