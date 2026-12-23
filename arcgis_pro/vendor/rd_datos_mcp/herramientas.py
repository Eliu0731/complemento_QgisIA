"""Herramientas de datos como funciones normales (sin MCP ni QGIS). `servidor.py` las registra como herramientas MCP.

Cada funcion devuelve un diccionario listo para serializar. Los archivos generados (GeoJSON) van a RD_DATOS_DIR
(por defecto ~/rd_datos_mcp): cualquier GIS los abre (RustGIS, QGIS, geopandas...).
"""
import json
import os
import time
import zipfile
from collections import Counter

from . import _red
from ._nucleo import carpeta_datos, datagua_core as dg, geodata, iearth_core as ie, sigeo_core as sg, soilgrids_core as sc

HOSTS_SIGEO = {sg.HOST}
HOSTS_SOILGRIDS = {sc.HOST}
HOSTS_KML = {"www.google.com", "google.com", "mymaps.googleusercontent.com", "www.googleusercontent.com"}


class HerramientaError(Exception):
    """Error pensado para el usuario/modelo: mensaje claro, sin traza."""


def _fresco(ruta, dias):
    return os.path.isfile(ruta) and os.path.getsize(ruta) > 0 and (time.time() - os.path.getmtime(ruta)) < dias * 86400


def _bbox(valor):
    if valor in (None, "", []):
        return None
    try:
        return ie.bbox_ok(valor)
    except ie.IearthError as exc:
        raise HerramientaError(str(exc))


# ============================================================ catalogo de fuentes
def fuentes_buscar(consulta="", categoria="", acceso="", limite=15):
    """Busca en el catalogo de fuentes de datos geograficos (59 fuentes, foco en Republica Dominicana)."""
    entradas = geodata.load_catalog(force=True)
    hallados = geodata.search_catalog(entradas, consulta, categoria, acceso, max(1, min(int(limite or 15), 60)))
    return {"total_en_catalogo": len(entradas), "resultados": [geodata.entry_line(e) for e in hallados]}


# ============================================================ DATAGUA
def datagua_plataformas():
    """Lista las plataformas de DATAGUA y cuales se pueden descargar."""
    return {"sitio": dg.SITE, "plataformas": dg.PLATAFORMAS,
            "verificado": "Pagina revisada el 20-dic-2026; los dos mapas exportan KML publico. Caudagua y Maximas Diarias no tienen API.",
            "cita": dg.CITA}


def datagua_descargar(capa, bbox=None, carpetas=None, actualizar=False):
    """Descarga un mapa de DATAGUA (KML publico de Google My Maps) y lo convierte a GeoJSON, una capa por carpeta y tipo de geometria."""
    try:
        capa = dg.norm_capa(capa)
    except dg.DataguaError as exc:
        raise HerramientaError(str(exc))
    bbox = _bbox(bbox)
    if isinstance(carpetas, str):
        carpetas = [carpetas]
    carpetas = carpetas or []
    base = carpeta_datos("datagua")
    kml = os.path.join(base, "datagua_%s.kml" % capa)
    if _fresco(kml, dg.CACHE_DAYS) and not actualizar:
        with open(kml, "rb") as fh:
            datos, origen = fh.read(), "copia local (menos de %d dias)" % dg.CACHE_DAYS
    else:
        try:
            datos = _red.pedir(dg.kml_url(capa), HOSTS_KML, max_mb=dg.MAX_KML_MB, timeout=180,
                               headers={"Accept": "application/vnd.google-earth.kml+xml, application/xml, */*"})
        except _red.RedError as exc:
            raise HerramientaError("DATAGUA: %s" % exc)
        origen = "descargado ahora de Google My Maps"
    try:
        parsed = dg.parse_kml(datos)
    except dg.DataguaError as exc:
        raise HerramientaError("DATAGUA: %s" % exc)
    if origen.startswith("descargado"):          # solo se guarda una copia si el KML se pudo leer
        with open(kml, "wb") as fh:
            fh.write(datos)
    total = sum(len(f["entidades"]) for f in parsed["carpetas"])
    grupos = dg.layer_groups(dg.filter_parsed(parsed, bbox, carpetas))
    if not grupos:
        disp = [f["nombre"] for f in parsed["carpetas"]]
        raise HerramientaError("Nada que devolver con esos filtros (%d entidades en el mapa). Carpetas del mapa: %s." % (total, ", ".join(disp[:30]) or "ninguna"))
    salida = os.path.join(base, "%s_%s" % (capa, time.strftime("%Y%m%d_%H%M%S")))
    os.makedirs(salida, exist_ok=True)
    capas = []
    for i, g in enumerate(grupos, 1):
        nombre_archivo = "%02d_%s_%s.geojson" % (i, geodata.safe_filename(g["carpeta"], "capa")[:60], g["grupo"])
        ruta = dg.write_geojson(os.path.join(salida, nombre_archivo), g["features"])
        info = {"capa": dg.layer_name(capa, g), "carpeta": g["carpeta"], "geometria": g["grupo"], "entidades": len(g["features"]), "archivo": ruta,
                "campos": list(g["features"][0]["properties"].keys())[:25],
                "ejemplos": [f["properties"].get("nombre") for f in g["features"][:5] if f["properties"].get("nombre")]}
        enlaces = dg.links_in(g["features"])
        if enlaces:
            info["enlaces"] = "%d entidades traen enlaces externos (p. ej. mega.nz): quedan en la tabla; no se descargan." % enlaces
        capas.append(info)
    return {"mapa": dg.MAPAS[capa]["titulo"], "documento": parsed["documento"], "kml": kml, "origen": origen, "entidades_en_el_mapa": total,
            "entidades_devueltas": sum(c["entidades"] for c in capas), "carpetas_del_mapa": [f["nombre"] for f in parsed["carpetas"]],
            "filtro": {"bbox": bbox, "carpetas": carpetas or None}, "capas": capas, "nota": dg.MAPAS[capa]["descripcion"], "cita": dg.CITA}


# ============================================================ GeoNames
def geonames_buscar(pais="DO", consulta="", clase="", codigo="", admin1="", poblacion_min=0, bbox=None, exacto=False, limite=500, actualizar=False, nombre=""):
    """Busca nombres geograficos en el volcado de GeoNames de un pais y los guarda como GeoJSON (puntos). Sin filtros no se acepta."""
    try:
        cc = geodata.geonames_country(pais)
    except ValueError as exc:
        raise HerramientaError(str(exc))
    args = {"consulta": consulta, "clase": clase, "codigo": codigo, "admin1": admin1, "poblacion_min": poblacion_min, "bbox": _bbox(bbox),
            "exacto": exacto, "limite": limite}
    if not any(args.get(k) not in (None, "", [], 0) for k in ("consulta", "clase", "codigo", "admin1", "poblacion_min", "bbox")):
        raise HerramientaError("Indica al menos un filtro (consulta, clase, codigo, admin1, poblacion_min o bbox): sin filtros se devolveria todo el pais.")
    try:
        geodata.geonames_search([], args)          # valida antes de descargar
    except (ValueError, TypeError) as exc:
        raise HerramientaError("Argumentos no validos: %s" % exc)
    base = carpeta_datos("geonames")
    zip_path, adm_path = os.path.join(base, cc + ".zip"), os.path.join(base, "admin1CodesASCII.txt")
    hosts = {"download.geonames.org"}
    try:
        if actualizar or not _fresco(zip_path, geodata.GEONAMES_CACHE_DAYS):
            _red.pedir(geodata.GEONAMES_DUMP + cc + ".zip", hosts, max_mb=200, timeout=600, a_archivo=zip_path)
        if actualizar or not _fresco(adm_path, geodata.GEONAMES_CACHE_DAYS):
            try:
                _red.pedir(geodata.GEONAMES_DUMP + "admin1CodesASCII.txt", hosts, max_mb=20, timeout=120, a_archivo=adm_path)
            except _red.RedError:
                adm_path = None                      # los nombres de provincia son opcionales
    except _red.RedError as exc:
        raise HerramientaError("GeoNames: %s" % exc)
    try:
        with zipfile.ZipFile(zip_path) as zf:
            info = zf.getinfo(cc + ".txt")
            if info.file_size > geodata.GEONAMES_MAX_UNZIPPED:
                raise HerramientaError("El volcado del pais es demasiado grande para leerlo aqui; acota con otro pais.")
            texto = zf.read(info).decode("utf-8", "replace")
    except (zipfile.BadZipFile, KeyError, OSError):
        try:
            os.remove(zip_path)
        except OSError:
            pass
        raise HerramientaError("El archivo de GeoNames para '%s' no es valido o ese pais no existe (usa un codigo ISO-2). Se borro la copia local." % cc)
    registros = geodata.parse_geonames(texto)
    admin = {}
    if adm_path and os.path.isfile(adm_path):
        with open(adm_path, encoding="utf-8", errors="replace") as fh:
            admin = geodata.parse_geonames_admin1(fh.read(), cc)
    hallados, total = geodata.geonames_search(registros, args)
    if not hallados:
        return {"pais": cc, "nombres_en_el_volcado": len(registros), "coincidencias_totales": 0,
                "aviso": "Sin coincidencias. Prueba una parte mas corta del nombre, sin 'exacto' o sin codigo/clase."}
    feats = geodata.geonames_features(hallados, admin)
    for f in feats:                                  # la altura de GeoNames no es fiable: se lee del DEM
        f["properties"].pop("elevacion_m", None)
    ruta = os.path.join(base, "geonames_%s_%s.geojson" % (cc, time.strftime("%Y%m%d_%H%M%S")))
    with open(ruta, "w", encoding="utf-8") as fh:
        json.dump({"type": "FeatureCollection", "features": feats}, fh, ensure_ascii=False)
    out = {"pais": cc, "coincidencias_totales": total, "puntos_devueltos": len(hallados), "archivo": ruta, "nombre_sugerido": nombre or "GeoNames " + cc,
           "por_codigo": Counter(r["codigo"] for r in hallados).most_common(8),
           "primeros": [{"nombre": r["nombre"], "codigo": r["codigo"], "provincia": admin.get(r["admin1"], r["admin1"]), "poblacion": r["poblacion"],
                         "lon": round(r["lon"], 5), "lat": round(r["lat"], 5)} for r in hallados[:6]],
           "volcado_del": time.strftime("%Y-%m-%d", time.localtime(os.path.getmtime(zip_path))),
           "altura": "El GeoJSON NO incluye la elevacion de GeoNames; si necesitas alturas, leelas del DEM.",
           "cita": "GeoNames (https://www.geonames.org), licencia CC BY 4.0. Son puntos aproximados por nombre: no sustituyen a la cartografia oficial."}
    if total > len(hallados):
        out["aviso"] = "Hay mas coincidencias que las devueltas: sube 'limite' (tope 20000) o acota por clase, codigo, admin1 o bbox."
    return out


# ============================================================ SIGEO RD (servicio ArcGIS publico del Ministerio de Medio Ambiente)
def _sg_json(datos):
    try:
        return json.loads(datos.decode("utf-8", "replace"))
    except ValueError:
        raise HerramientaError("SIGEO RD: el servidor no devolvio JSON (puede estar en mantenimiento).")


def _sg_info():
    try:
        return sg.parse_info(_sg_json(_red.pedir(sg.service_url("", {"f": "json"}), HOSTS_SIGEO, max_mb=2, timeout=60, headers={"Accept": "application/json"})))
    except (sg.SigeoError, _red.RedError) as exc:
        raise HerramientaError("SIGEO RD: %s" % exc)


def sigeo_capas():
    """Lista las capas del servicio ArcGIS publico del SIGEO RD (Ministerio de Medio Ambiente). No usa el login del visor."""
    info = _sg_info()
    return {"servicio": sg.BASE, "visor": sg.VISOR, "capas": info["capas"], "registros_por_consulta": info["max_registros"],
            "nota": "Servicio publico (sin token). Las demas capas del visor (cuencas, aves, regiones...) exigen sesion en la web: pideselas al Ministerio.", "cita": sg.CITA}


def sigeo_descargar(capa, bbox=None, where="", campos=None):
    """Descarga una capa del SIGEO RD como GeoJSON (EPSG:4326, paginado) con filtro por zona (bbox) y/o atributos (where)."""
    bbox = _bbox(bbox)
    try:
        sg.clean_where(where)
        sg.clean_fields(campos)
        info = _sg_info()
        capa_ = sg.find_layer(info["capas"], capa)
    except sg.SigeoError as exc:
        raise HerramientaError(str(exc))
    try:
        total = sg.parse_count(_sg_json(_red.pedir(sg.count_url(capa_["id"], where, bbox), HOSTS_SIGEO, max_mb=1, timeout=60, headers={"Accept": "application/json"})))
    except (sg.SigeoError, _red.RedError) as exc:
        raise HerramientaError("SIGEO RD: %s" % exc)
    if total == 0:
        raise HerramientaError("La capa %s no tiene registros con ese filtro." % capa_["nombre"])
    if total > sg.MAX_FEATURES:
        raise HerramientaError("La capa %s tiene %d registros con ese filtro (maximo %d): acota con bbox o where." % (capa_["nombre"], total, sg.MAX_FEATURES))
    feats, tam = [], max(1, min(info["max_registros"], 2000))
    try:
        while len(feats) < total:
            pagina, mas = sg.parse_page(_sg_json(_red.pedir(sg.page_url(capa_["id"], where, bbox, campos, len(feats), tam), HOSTS_SIGEO,
                                                             max_mb=sg.MAX_PAGE_BYTES // 1_000_000, timeout=180, headers={"Accept": "application/json"})))
            feats += pagina
            if not pagina or not mas:
                break
    except (sg.SigeoError, _red.RedError) as exc:
        raise HerramientaError("SIGEO RD: %s" % exc)
    if not feats:
        raise HerramientaError("El servidor no devolvio entidades para %s." % capa_["nombre"])
    ruta = sg.write_geojson(os.path.join(carpeta_datos("sigeo_rd"), "sigeo_%s_%s.geojson" % (geodata.safe_filename(capa_["nombre"], "capa")[:50], time.strftime("%Y%m%d_%H%M%S"))), feats)
    props = feats[0].get("properties") or {}
    out = {"capa": capa_["nombre"], "id_servicio": capa_["id"], "geometria": capa_["geometria"], "entidades": len(feats), "entidades_con_el_filtro": total, "archivo": ruta,
           "campos": list(props.keys())[:30], "filtro": {"bbox": bbox, "where": sg.clean_where(where) if where else None}, "cita": sg.CITA}
    if len(feats) < total:
        out["aviso"] = "Se recibieron %d de %d registros." % (len(feats), total)
    return out


# ============================================================ SoilGrids (ISRIC): GeoTIFF en g/kg por el WCS abierto
def soilgrids_descargar(bbox, variables=None, profundidades=None, estadistico="mean"):
    """Descarga arena/limo/arcilla de SoilGrids 2.0 (250 m, CC BY 4.0) como GeoTIFF en g/kg (dividir entre 10 = %; el 0 es sin dato)."""
    region = _bbox(bbox)
    try:
        plan = sc.plan({"variables": variables, "profundidades": profundidades, "estadistico": estadistico}, "descargar", region)
    except sc.SoilgridsError as exc:
        raise HerramientaError(str(exc))
    base = carpeta_datos("soilgrids")
    sello = time.strftime("%Y%m%d_%H%M%S")
    archivos = []
    for j in plan["jobs"]:
        ruta = sc.free_name(base, sc.stem(j, plan["bbox"], sello) + "_gkg.tif")
        try:
            _red.pedir(sc.wcs_url(j["var"], j["coverage"], plan["bbox"]), HOSTS_SOILGRIDS, max_mb=80, timeout=600, headers={"Accept": "image/tiff, */*"}, a_archivo=ruta)
        except _red.RedError as exc:
            raise HerramientaError("SoilGrids: %s" % exc)
        with open(ruta, "rb") as fh:
            cabecera = fh.read(512)
        if not geodata.looks_like_tiff(cabecera):
            texto = cabecera.decode("utf-8", "replace").strip()[:300]
            try:
                os.remove(ruta)
            except OSError:
                pass
            raise HerramientaError("ISRIC no devolvio un GeoTIFF para %s%s." % (j["coverage"], (": " + texto) if texto else ""))
        archivos.append({"variable": j["var"], "profundidad": j["prof"], "estadistico": j["stat"], "cobertura": j["coverage"], "archivo": ruta, "bytes": os.path.getsize(ruta)})
    return {"region": plan["bbox"], "archivos": archivos, "unidades": "g/kg (dividir entre 10 = %); el valor 0 es 'sin dato' (mar, agua, urbano)",
            "nota": "Valores modelados a 250 m, no mediciones. Para %, clases de textura USDA y K usa el complemento de QGIS o la caja de herramientas de ArcGIS Pro.", "cita": sc.CITA}


# ============================================================ iEarth (solo indice publico; la descarga la hace el usuario)
def _ie_api(ruta, cuerpo=None):
    datos = None if cuerpo is None else json.dumps({"params": cuerpo}).encode("utf-8")
    cab = {"Accept": "application/json"}
    if datos is not None:
        cab["Content-Type"] = "application/json"
    try:
        crudo = _red.pedir(ie.API + ruta, {"data-starcloud.pcl.ac.cn"}, max_mb=4, timeout=60, headers=cab, cuerpo=datos)
        return json.loads(crudo.decode("utf-8", "replace"))
    except _red.RedError as exc:
        raise HerramientaError("iEarth: %s" % exc)
    except ValueError:
        raise HerramientaError("iEarth no devolvio JSON (puede estar en mantenimiento o haber cambiado su servicio).")


def _ie_id(valor):
    try:
        ds = int(valor or ie.DEFAULT_ID)
    except (TypeError, ValueError):
        raise HerramientaError("id debe ser un numero entero (13 = GAIA).")
    if ds < 1 or ds > 10000:
        raise HerramientaError("id fuera de rango.")
    return ds


def iearth_catalogo(id=ie.DEFAULT_ID):
    """Que anios/capas tiene un dato de iEarth DataHub (13 = GAIA, superficie impermeable anual)."""
    ds = _ie_id(id)
    try:
        cat = ie.parse_catalog(_ie_api("/data/getCatalogTree?id=%d" % ds))
    except ie.IearthError as exc:
        raise HerramientaError(str(exc))
    avail = ie.years_available(cat)
    ys = sorted(avail)
    return {"id": ds, "descripcion": ie.KNOWN.get(ds, "Dato de iEarth (sin verificar)"), "tabla": cat["table"], "tipo": cat["tipo"], "extension": cat["suffix"],
            "grupos": [{"nombre": g["label"], "elementos": len(g["hijos"])} for g in cat["grupos"]], "anios": ie._span(ys) if ys else None,
            "pagina": "%s/map?id=%d&r_id=%d" % (ie.SITE, ds, ds), "acceso": "Indice publico; la descarga exige iniciar sesion en iEarth.",
            "cita": "iEarth DataHub (Laboratorio Peng Cheng); para GAIA: Gong et al. (2020), Remote Sensing of Environment 236, 111510."}


def iearth_buscar(bbox, anios, id=ie.DEFAULT_ID, carpeta=""):
    """Mosaicos de iEarth que cubren una region y unos anios; dice cuales ya estan en la carpeta y escribe la lista de los que faltan."""
    ds = _ie_id(id)
    region = _bbox(bbox)
    if region is None:
        raise HerramientaError("Indica bbox=[oeste, sur, este, norte] en EPSG:4326.")
    try:
        pedidos = ie.parse_years(anios)
    except ie.IearthError as exc:
        raise HerramientaError(str(exc))
    if not pedidos:
        raise HerramientaError("Indica anios (por ejemplo ['2020'] o ['2000-2005']).")
    try:
        cat = ie.parse_catalog(_ie_api("/data/getCatalogTree?id=%d" % ds))
        avail = ie.years_available(cat)
        years = ie.parse_years(pedidos, set(avail))
    except ie.IearthError as exc:
        raise HerramientaError(str(exc))
    carpeta = os.path.normpath(os.path.expanduser(str(carpeta or "").strip() or carpeta_datos("iearth")))
    resultado = {}
    for y in years:
        grupo, hijo = avail[y]
        crudo = _ie_api("/data/polygonQuery", {"polygon": ie.polygon_wkt(region), "table": cat["table"], "path": "%s/%s" % (grupo, hijo)})
        if not isinstance(crudo, list):
            raise HerramientaError("iEarth devolvio una respuesta inesperada para %d." % y)
        resultado[y] = ie.find_local(ie.tile_rows(crudo), carpeta)
    faltan = [r for filas in resultado.values() for r in filas if not r["en_disco"]]
    out = {"id": ds, "region": region, "carpeta": carpeta, "mosaicos_totales": sum(len(v) for v in resultado.values()),
           "tamano_total_mb": round(sum(r["tamano_mb"] for f in resultado.values() for r in f), 1), "faltan_por_descargar": len(faltan), "anios": {}}
    for y in years:
        filas = resultado.get(y, [])
        out["anios"][str(y)] = {"mosaicos": [{"archivo": r["archivo"], "mb": r["tamano_mb"], "huella": r["huella"], "en_disco": r["en_disco"]} for r in filas[:ie.MAX_TILES_REPLY]],
                                "total_mb": round(sum(r["tamano_mb"] for r in filas), 1)}
        if not filas:
            out["anios"][str(y)]["aviso"] = "Sin mosaicos para esa region (sobre el mar, fuera de cobertura o aun no publicado)."
    if faltan:
        os.makedirs(carpeta, exist_ok=True)
        lista = os.path.join(carpeta, "lista_iearth_%d_%s.txt" % (ds, time.strftime("%Y%m%d_%H%M%S")))
        with open(lista, "w", encoding="utf-8") as fh:
            fh.write("\n".join(r["archivo"] for r in faltan) + "\n")
        out["lista_archivos"] = lista
        out["como_descargar"] = ie.INSTRUCCIONES.format(id=ds)
    else:
        out["siguiente"] = "Ya estan todos en disco: abrelos en tu GIS o mosaicalos/recortalos con GDAL."
    out["cita"] = "iEarth DataHub (Laboratorio Peng Cheng). GAIA: Gong et al. (2020), Remote Sensing of Environment 236, 111510."
    return out
