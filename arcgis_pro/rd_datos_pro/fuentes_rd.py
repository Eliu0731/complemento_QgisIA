"""Fuentes dominicanas para ArcGIS Pro (sin arcpy): consulta el servidor y deja GeoJSON o PDF en disco.

Reutiliza la logica pura del complemento de QGIS: portalone (ONE), catastros (mineria y RI) y dominicana (SIUBEN, IDERD/SINI, SGN, topograficas).
"""
import json
import os
import re
import time

from qgis_claude_agent import catastros as ct
from qgis_claude_agent import dominicana as dm
from qgis_claude_agent import geodata
from qgis_claude_agent import portalone as po
from rd_datos_mcp import _red
from rd_datos_mcp._nucleo import carpeta_datos

HOSTS_ONE = {"portalgeoestadistico-api.one.gob.do", "portalgeoestadistico-geo.one.gob.do"}
HOSTS_MIN = {"mapageneral.mineria.gob.do"}
HOSTS_SGN = {"sgn.gob.do", "www.sgn.gob.do"}
HOSTS_TOPO = {"store.usgs.gov"}
UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) RD-Datos-ArcGIS"}
MAX_PDF_MB = 60
ERRORES = (po.PortalError, ct.CatastroError, dm.DominicanaError, _red.RedError)
CITA_ONE = "Oficina Nacional de Estadistica (ONE), Portal Geoestadistico (portalgeoestadistico.one.gob.do)."
CITA_MIN = "Direccion General de Mineria (DGM), Catastro Minero (mapageneral.mineria.gob.do). Informativo: no sustituye una certificacion oficial."


def _texto(url, hosts, max_mb=40, timeout=180, cuerpo=None, extra=None):
    cab = dict(UA, Accept="application/json,text/xml,text/html,*/*")
    cab.update(extra or {})
    return _red.pedir(url, hosts, max_mb=max_mb, timeout=timeout, headers=cab, cuerpo=cuerpo).decode("utf-8", "replace")


def guardar_geojson(carpeta, nombre, features):
    ruta = os.path.join(carpeta_datos(carpeta), "%s_%s.geojson" % (geodata.safe_filename(nombre, "capa")[:60], time.strftime("%Y%m%d_%H%M%S")))
    with open(ruta, "w", encoding="utf-8") as fh:
        json.dump({"type": "FeatureCollection", "features": features}, fh)
    return ruta


# ================================================================ ONE
def _one(url, max_mb=40):
    return po.parse_json(_texto(url, HOSTS_ONE, max_mb=max_mb), url.split("?")[0].rsplit("/", 1)[-1])


def one_buscar(consulta, limite=15):
    out = {"indicadores": [], "capas": [], "cita": CITA_ONE}
    paths = po.tree_paths(_one(po.u_tree()))
    items = [i for i in po.parse_indicators(_one(po.u_indicators(), 20)) if i["publicado"]]
    for i in items:
        i["tema"] = paths.get(int(i["id"]), "")
    out["indicadores"] = [{"id": h["id"], "titulo": h["titulo"], "unidad": h["unidad"], "tema": h["tema"]}
                          for h in po.search_items(items, consulta or "", ["titulo", "tema", "definicion"], limite)] if consulta else []
    capas = po.parse_datasets(_one(po.u_datasets()))
    out["capas"] = [{"capa": h["capa"], "titulo": h["titulo"]} for h in po.search_items(capas, consulta or "", ["titulo", "resumen", "categoria", "palabras", "capa"], limite)]
    return out


def _wfs_one(capa, bbox=None, maximo=50000):
    paginas, n = [], 0
    while n < maximo:
        tam = min(po.WFS_PAGE, maximo - n)
        datos = _one(po.u_wfs(capa, bbox, None, tam, n), po.WFS_MAX_BYTES // 1_000_000)
        feats = datos.get("features") if isinstance(datos, dict) else None
        if feats is None:
            raise po.PortalError("El GeoServer de la ONE no entrega esa capa como datos (puede que solo se publique como mapa).")
        paginas.append(datos)
        n += len(feats)
        if len(feats) < tam:
            break
    return po.merge_wfs(paginas)["features"]


def one_capa(nombre, bbox=None):
    nombre = str(nombre or "").strip()
    items = po.parse_datasets(_one(po.u_datasets()))
    pick = next((i for i in items if nombre.lower() in (i["capa"].lower(), str(i["pk"]), i["capa"].lower().split(":")[-1])), None)
    if pick is None:
        hits = po.search_items(items, nombre, ["titulo", "resumen", "capa"], 8)
        exact = [h for h in hits if po.norm(h["titulo"]) == po.norm(nombre)]
        if len(exact) == 1 or len(hits) == 1:
            pick = (exact or hits)[0]
        elif hits:
            raise po.PortalError("Varias capas coinciden; repite con el nombre exacto: " + "; ".join("%s (%s)" % (h["capa"], h["titulo"]) for h in hits))
        else:
            pick = {"capa": nombre, "titulo": nombre.split(":")[-1]}
    feats = _wfs_one(pick["capa"], bbox)
    if not feats:
        raise po.PortalError("La capa no devolvio entidades en esa region.")
    return {"nombre": pick["titulo"], "capa": pick["capa"], "entidades": len(feats), "archivo": guardar_geojson("one", pick["titulo"], feats), "cita": CITA_ONE}


def one_indicador(ind, filtros=None, ultimo=False):
    ind = int(ind)
    mapa = po.geo_dims(_one(po.u_map()))
    dims = po.parse_dimensions(_one(po.u_dimensions(ind)))
    meta = po.parse_metadata(_one(po.u_metadata(ind)))
    if not meta:
        raise po.PortalError("El indicador %d no existe. Buscalo con 'ONE: buscar'." % ind)
    elegidos = po.resolve_filters(dims, filtros or {})
    geo = po.choose_geo_dim(dims, mapa)
    filas = po.apply_filters(po.parse_records(_one(po.u_records(ind), po.RECORDS_MAX_BYTES // 1_000_000)), elegidos)
    if not filas:
        raise po.PortalError("El indicador no tiene registros con esos filtros.")
    avisos = []
    if ultimo:
        tdim = next((d["id"] for d in dims if d["tipo"] == po.DIM_TIME), None)
        if tdim is not None:
            filas, periodo = po.keep_latest(filas, tdim)
            avisos.append("Solo el ultimo periodo: %s." % periodo)
    titulo = (meta.get("indicator_name") or "Indicador %d" % ind).strip()
    csv_ruta = os.path.join(carpeta_datos("one"), "indicador_%d_%s.csv" % (ind, time.strftime("%Y%m%d_%H%M%S")))
    with open(csv_ruta, "w", newline="", encoding="utf-8-sig") as fh:
        fh.write(po.long_csv(filas, dims, geo["id"] if geo else None))
    out = {"nombre": titulo, "unidad": meta.get("unit"), "registros": len(filas), "csv": csv_ruta, "archivo": None, "avisos": avisos, "cita": CITA_ONE}
    if geo is None:
        avisos.append("No tiene dimension territorial con capa de limites: solo se guardo la tabla CSV.")
        return out
    try:
        cols, tabla, info = po.pivot(filas, geo["id"], dims)
    except po.PortalError as exc:
        detalle = " | ".join("%s: %s" % (d["nombre"], ", ".join(str(x) for x in d["ejemplos"])) for d in po.describe_dims(dims, mapa, sample=8))
        raise po.PortalError("%s Escribe en 'Filtros' una de estas dimensiones, como Nombre=valor. %s" % (exc, detalle))
    feats, stats = po.join_features(_wfs_one(mapa[geo["id"]]["capa"]), cols, tabla, auto_drop=True)
    if not stats["unidos"]:
        raise po.PortalError("Los territorios del indicador no coinciden con la capa de limites; la tabla quedo en " + csv_ruta)
    out.update(archivo=guardar_geojson("one", titulo, feats), entidades=len(feats), columnas={c: lab for c, lab in cols[:40]}, territorio=geo["nombre"], union=stats)
    return out


# ================================================================ Catastro minero (DGM)
def mineria_opciones():
    return sorted(ct.GROUPS) + [l["key"] for l in ct.LAYERS]


def mineria_descargar(capas, bbox=None, titular="", mineral="", maximo=5000):
    capas_ = ct.resolve_layers(list(capas))
    filtros = {k: v for k, v in (("holder", titular), ("commodity", mineral)) if v}
    hechas, avisos = [], []
    for lay in capas_:
        feats, off = [], 0
        while len(feats) < maximo:
            n = min(ct.PAGE, maximo - len(feats))
            data = ct.parse_arcgis(_texto(ct.u_query(lay, bbox=bbox, offset=off, count=n), HOSTS_MIN, max_mb=ct.MAX_BYTES // 1_000_000), lay["key"])
            pagina = data.get("features")
            if pagina is None:
                raise ct.CatastroError("El servidor de Mineria no devolvio entidades para " + lay["key"])
            feats += pagina
            off += len(pagina)
            if not (pagina and (len(pagina) >= n or data.get("exceededTransferLimit"))):
                break
        limpias, sin_campo = ct.prepare(feats, lay, filtros)
        if sin_campo:
            avisos.append("%s omitida: no tiene campo para %s." % (lay["key"], ", ".join(sin_campo)))
        elif not limpias:
            avisos.append("%s: sin entidades con esos filtros." % lay["key"])
        else:
            hechas.append({"nombre": lay["key"], "titulo": lay["nombre"], "entidades": len(limpias), "archivo": guardar_geojson("mineria", lay["key"], limpias)})
    if not hechas:
        raise ct.CatastroError("No hay entidades. " + " ".join(avisos))
    return {"capas": hechas, "avisos": avisos, "cita": CITA_MIN}


# ================================================================ SIUBEN (ArcGIS Hub)
def _hub_items():
    host = dm.hub_host("siuben")
    items, inicio = [], None
    for _ in range(dm.HUB_MAX_PAGES):
        pagina, siguiente, _total = dm.parse_hub_page(_texto(dm.hub_search_url(host, inicio), {host}, max_mb=20, timeout=90))
        items += pagina
        if not (siguiente and pagina):
            break
        inicio = len(items) + 1
    return items


def siuben_buscar(consulta="", limite=25):
    items = [i for i in _hub_items() if i["tipo"] == "Feature Service" and i["url"]]
    q = dm.norm(consulta)
    sel = [i for i in items if all(t in dm.norm(i["titulo"]) for t in q.split())]
    return {"total": len(items), "coinciden": len(sel), "conjuntos": [{"id": i["id"], "titulo": i["titulo"]} for i in sel[:limite]], "cita": dm.CITA_HUB}


def siuben_descargar(item, bbox=None, maximo=20000):
    clave = str(item or "").strip()
    items = [i for i in _hub_items() if i["tipo"] == "Feature Service" and i["url"]]
    cands = [i for i in items if clave and (i["id"] == clave or i["id"].split("_")[0] == clave.split("_")[0])]
    cands = cands or [i for i in items if dm.norm(i["titulo"]) == dm.norm(clave)] or [i for i in items if dm.norm(clave) and dm.norm(clave) in dm.norm(i["titulo"])]
    if not cands:
        raise dm.DominicanaError("No hay un conjunto '%s'. Buscalo primero." % clave)
    if len(cands) > 1:
        raise dm.DominicanaError("Hay varios; repite con el id: " + "; ".join("%s = %s" % (i["id"], i["titulo"]) for i in cands[:8]))
    url = dm.layer_url(cands[0]["url"], 0)
    if not dm.is_arcgis_url(url):
        raise dm.DominicanaError("El servicio no esta en ArcGIS Online: " + url)
    host = url.split("/")[2]
    info = dm.parse_layer_info(_texto(url + "?f=json", {host}, max_mb=3))
    total = dm.parse_count(_texto(dm.arcgis_query_url(url, None, bbox, count_only=True), {host}, max_mb=2))
    if not total:
        raise dm.DominicanaError("No hay entidades en esa region.")
    feats, tam = [], max(1, min(int(info["max_por_peticion"]), 1000))
    while len(feats) < min(total, maximo):
        pagina, _mas = dm.parse_feature_page(_texto(dm.arcgis_query_url(url, None, bbox, offset=len(feats), count=tam), {host}, max_mb=80, timeout=240))
        if not pagina:
            break
        feats += pagina[: max(0, min(total, maximo) - len(feats))]
    return {"nombre": cands[0]["titulo"], "entidades": len(feats), "en_servicio": total, "archivo": guardar_geojson("siuben", cands[0]["titulo"], feats), "cita": dm.CITA_HUB}


# ================================================================ IDERD / SINI (WFS)
def ide_capas(servicio, consulta="", limite=80):
    ide = dm.ide_name(servicio)
    capas = dm.parse_wfs_capabilities(_texto(dm.wfs_capabilities_url(ide), set(dm.IDE_HOSTS), max_mb=8, timeout=90))
    q = dm.norm(consulta)
    sel = [c for c in capas if not q or q in dm.norm(c["capa"] + " " + c["titulo"])]
    return {"total": len(capas), "coinciden": len(sel), "capas": [{"capa": c["capa"], "titulo": c["titulo"]} for c in sel[:limite]], "cita": dm.CITA_IDE}


def ide_descargar(servicio, capa, bbox=None, maximo=20000):
    ide, capa = dm.ide_name(servicio), dm.check_typename(capa)
    feats, tam, total = [], min(5000, maximo), None
    while len(feats) < maximo:
        pagina, total = dm.parse_wfs_features(_texto(dm.wfs_getfeature_url(ide, capa, bbox, None, min(tam, maximo - len(feats)), start=len(feats) or None),
                                                    set(dm.IDE_HOSTS), max_mb=100, timeout=300))
        feats += pagina
        if len(pagina) < tam or (total and len(feats) >= total):
            break
    if not feats:
        raise dm.DominicanaError("La capa no devolvio entidades: revisa el nombre y la region.")
    return {"nombre": capa.split(":")[-1], "entidades": len(feats), "en_servicio": total, "archivo": guardar_geojson(ide, capa.split(":")[-1], feats), "cita": dm.CITA_IDE}


# ================================================================ hojas 1:50.000 (SGN geologia y topograficas NGA)
def hojas(familia, consulta="", bbox=None, codigos=None):
    if familia == "topo":
        todas = dm.topo_sheets()
    else:
        todas = dm.parse_sgn_index(_texto(dm.SGN_INDEX, HOSTS_SGN, max_mb=8, timeout=90))
    return dm.find_sheets(todas, query=consulta or None, bbox=bbox, codes=codigos or None)


def descargar_hoja(familia, hoja):
    host = HOSTS_TOPO if familia == "topo" else HOSTS_SGN
    nombre = re.sub(r"[^a-z0-9]+", "_", dm.norm(hoja["nombre"])).strip("_")
    ruta = os.path.join(carpeta_datos("hojas"), geodata.safe_filename("%s_%s_%s.pdf" % ("topo50" if familia == "topo" else "geo50", hoja["codigo"], nombre), "hoja.pdf"))

    def es_pdf(r):
        if not os.path.isfile(r) or os.path.getsize(r) < 1000:
            return False
        with open(r, "rb") as fh:
            return fh.read(5) == b"%PDF-"

    if not es_pdf(ruta):
        _red.pedir(hoja["url"], host, max_mb=MAX_PDF_MB, timeout=600, headers=dict(UA, Accept="application/pdf,*/*"), a_archivo=ruta)
        if not es_pdf(ruta):
            os.remove(ruta)
            raise dm.DominicanaError("%s: el servidor no devolvio un PDF." % hoja["nombre"])
    return ruta
