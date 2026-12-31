"""Herramienta `drive` (v0.7.13): las capas del usuario en una carpeta de Google Drive fijada en los ajustes.

listar: recorre la carpeta (y sus subcarpetas) sin iniciar sesion. cargar: pide confirmacion con nombres y tamanos, descarga a
la carpeta de datos del plugin y abre las capas. No sube ni modifica nada en Drive. La logica sin QGIS esta en drive_core.py.
"""
import json
import os

from qgis.core import QgsProviderRegistry, QgsRasterLayer, QgsVectorLayer

from . import drive_core as dc
from . import geodata, settings

SIN_CARPETA = ("No hay ninguna carpeta de Drive fijada. Pide al usuario el enlace de su carpeta (compartida como 'Cualquier persona con el "
               "enlace', Lector) y llama a drive action='fijar' carpeta=<enlace>, o que lo pegue en Ajustes > Adjuntos y datos.")


class DriveTools:
    def _tool_drive(self, args):
        action = geodata.fold(args.get("action") or "").strip()
        if action not in ("listar", "cargar", "fijar", "estado"):
            raise ToolError("action debe ser listar, cargar, fijar o estado.")
        if action == "fijar":
            return self._drive_fijar(args)
        fid = settings.drive_folder()
        if action == "estado":
            return _dump({"carpeta_fijada": bool(fid), "id": (fid[:6] + "...") if fid else None, "copias_locales": geodata.data_dir("drive"),
                          "nota": None if fid else SIN_CARPETA})
        if not fid:
            raise ToolError(SIN_CARPETA)
        pedidos = args.get("archivo") or []
        pedidos = [p for p in ([pedidos] if isinstance(pedidos, str) else pedidos) if str(p).strip()]
        if action == "cargar" and not pedidos:
            raise ToolError("Di que cargar en 'archivo' (usa action='listar' para ver los nombres).")
        pending, state = self._pending()

        def listo(arbol, truncado):
            datos = dc.indice(arbol)
            if action == "listar":
                pending.complete(self._drive_listado(arbol, datos, truncado, args), False)
            else:
                self._drive_elegir(pending, state, fid, datos, pedidos, args)

        self._drive_arbol(pending, state, fid, listo)
        return pending

    # ------------------------------------------------------------- listar
    def _drive_leer(self, pending, state, folder_id, on_ok):
        def ok(res):
            try:
                titulo, entradas = dc.leer_carpeta(res.text())
            except dc.DriveError as exc:
                raise ToolError(str(exc))
            on_ok(titulo, entradas)

        self._request(pending, state, dc.LIST_URL % folder_id, ok, "drive (comprueba que la carpeta este compartida por enlace)",
                      headers={"Accept-Language": "es"}, max_bytes=8_000_000, timeout_ms=60000)

    def _drive_arbol(self, pending, state, root, on_ok):
        cola, arbol, vistas = [(root, [])], [], set()

        def siguiente():
            if not cola or len(arbol) >= dc.MAX_CARPETAS:
                on_ok(arbol, bool(cola))
                return
            fid, ruta = cola.pop(0)
            vistas.add(fid)

            def leida(titulo, entradas):
                arbol.append({"ruta": ruta, "titulo": titulo, "entradas": entradas})
                if len(ruta) < dc.MAX_PROFUNDIDAD:
                    cola.extend((e["id"], ruta + [e["nombre"]]) for e in entradas if e["carpeta"] and e["id"] not in vistas)
                siguiente()

            self._drive_leer(pending, state, fid, leida)

        siguiente()

    def _drive_listado(self, arbol, datos, truncado, args):
        sub, texto = str(args.get("subcarpeta") or "").strip(), str(args.get("texto") or "").strip()
        sel = dc.en_subcarpeta(datos, sub)
        if texto:
            sel = dc.buscar(sel, texto)
        elif not sub:
            sel = [d for d in sel if not d["ruta"]]
        filas = []
        for d in sel[:150]:
            fila = {"nombre": d["nombre"], "tipo": d["tipo"], "modificado": d["principal"]["modificado"]}
            if d["ruta"]:
                fila["subcarpeta"] = d["ruta"]
            if len(d["archivos"]) > 1:
                fila["archivos"] = len(d["archivos"])
            filas.append(fila)
        out = {"carpeta": arbol[0]["titulo"].strip(), "datos": filas}
        if len(sel) > 150:
            out["aviso_recorte"] = "%d datos en total; se muestran 150 (usa 'texto' o 'subcarpeta')." % len(sel)
        if not texto:
            out["subcarpetas"] = []
            for nodo in arbol[1:]:
                ruta = "/".join(nodo["ruta"])
                propios = [d["nombre"] for d in datos if d["ruta"] == ruta]
                out["subcarpetas"].append({"subcarpeta": ruta, "datos": len(propios), "ejemplos": propios[:6]})
        if not texto and not sub:
            otros = dc.agrupar(arbol[0]["entradas"], out["carpeta"])[1]
            if otros:
                out["otros_archivos_no_cargables"] = otros[:30]
        if truncado:
            out["aviso_carpetas"] = "Solo se recorrieron %d carpetas." % dc.MAX_CARPETAS
        if not filas and (texto or sub):
            out["aviso"] = "Sin coincidencias."
        out["como"] = "drive action='cargar' archivo=['nombre']. El tamano de cada archivo se ve al pedir la descarga."
        return geodata.untrusted(json.dumps(out, ensure_ascii=False, indent=1), "drive.google.com")

    # ------------------------------------------------------------- cargar
    def _drive_elegir(self, pending, state, fid, datos, pedidos, args):
        base = dc.en_subcarpeta(datos, args.get("subcarpeta"))
        elegidos = []
        for pedido in pedidos:
            hallados = dc.buscar(base, pedido)
            if not hallados:
                disp = ", ".join((d["ruta"] + "/" + d["nombre"]).lstrip("/") for d in base[:40]) or "nada"
                raise ToolError("No encuentro '%s' en la carpeta de Drive. Hay: %s." % (pedido, disp))
            if len(hallados) > 1:
                varios = ", ".join((d["ruta"] + "/" + d["nombre"]).lstrip("/") for d in hallados[:20])
                raise ToolError("'%s' coincide con varios: %s. Pide uno por su nombre completo." % (pedido, varios))
            if hallados[0] not in elegidos:
                elegidos.append(hallados[0])
        elegidos = [dict(d, archivos=[dict(a) for a in d["archivos"]]) for d in elegidos]
        archivos = [a for d in elegidos for a in d["archivos"]]
        if len(archivos) > dc.MAX_ARCHIVOS:
            raise ToolError("Son %d archivos; pide menos datos a la vez (maximo %d)." % (len(archivos), dc.MAX_ARCHIVOS))
        self._drive_medir(pending, state, archivos, lambda: self._drive_confirmar(pending, state, fid, elegidos, args))

    def _drive_medir(self, pending, state, archivos, on_ok):
        cola = list(archivos)

        def siguiente():
            if not cola:
                on_ok()
                return
            f = cola.pop(0)

            def medido(res):
                total = dc.tamano_de(res.headers.get("content-range"))
                if total is None:
                    if res.status == 200 and not dc.es_pagina_html(res.body):
                        total = len(res.body)
                    else:
                        raise ToolError("Drive no dio el tamano de '%s': puede que no sea publico o que se haya agotado la cuota de descargas." % f["nombre"])
                f["bytes"], f["fecha"] = total, res.headers.get("last-modified", "")
                siguiente()

            self._request(pending, state, dc.DOWNLOAD_URL % f["id"], medido, "drive (%s)" % f["nombre"],
                          headers={"Range": "bytes=0-0"}, max_bytes=5_000_000, timeout_ms=60000)

        siguiente()

    @staticmethod
    def _drive_completo(destino, dato):
        return os.path.isfile(os.path.join(destino, ".completo")) and all(
            os.path.isfile(os.path.join(destino, dc.nombre_seguro(a["nombre"]))) for a in dato["archivos"])

    def _drive_confirmar(self, pending, state, fid, elegidos, args):
        raiz = os.path.join(geodata.data_dir("drive"), fid[:8])
        for d in elegidos:
            base = os.path.join(raiz, dc.clave(d), dc.version(d["archivos"]))
            copias, n = [base], 2
            while os.path.exists("%s_%d" % (base, n)):
                copias.append("%s_%d" % (base, n))
                n += 1
            completas = [c for c in copias if self._drive_completo(c, d)]
            if completas and not args.get("actualizar"):
                d["destino"], d["en_cache"] = completas[-1], True
            else:
                # nunca se escribe encima de una copia terminada: puede estar abierta en QGIS o editada por el usuario
                d["destino"], d["en_cache"] = ("%s_%d" % (base, n) if completas else base), False
        faltan = [d for d in elegidos if not d["en_cache"]]
        total = sum(a["bytes"] for d in faltan for a in d["archivos"])
        limite = settings.max_download_mb()
        lineas = ["- %s  (%s%s)" % ((d["ruta"] + "/" + d["nombre"]).lstrip("/"), dc.legible(sum(a["bytes"] for a in d["archivos"])),
                                    ", %d archivos" % len(d["archivos"]) if len(d["archivos"]) > 1 else "") for d in faltan]
        if total > limite * 1_000_000:
            raise ToolError("La descarga son %s y el limite por descarga es %d MB:\n%s\nPide menos datos o que el usuario suba el limite en "
                            "Ajustes > Adjuntos y datos." % (dc.legible(total), limite, "\n".join(lineas)))
        if faltan:
            aviso = ""
            if any(a["bytes"] > dc.SIN_ANTIVIRUS_MB * 1_000_000 for d in faltan for a in d["archivos"]):
                aviso = "\nGoogle no analiza con antivirus los archivos de mas de %d MB." % dc.SIN_ANTIVIRUS_MB
            ok, _ = self.confirm(
                "Descargar de Google Drive",
                (args.get("reason") or "Capas de tu carpeta de Drive.") + "\nTotal: %s. Descarga solo si confias en quien puede editar la carpeta." % dc.legible(total) + aviso,
                "Origen: Google Drive (carpeta fijada en tus ajustes)\n%s\n\nDestino: %s" % ("\n".join(lineas), raiz),
                False,
            )
            if not ok:
                raise ToolError("El usuario rechazo la descarga. No la reintentes sin preguntar.")
        self._drive_bajar(pending, state, faltan, lambda: pending.complete(self._drive_abrir(elegidos, args), False))

    def _drive_bajar(self, pending, state, faltan, on_ok):
        cola = [(d, a) for d in faltan for a in d["archivos"]]

        def siguiente():
            if not cola:
                on_ok()
                return
            d, a = cola.pop(0)
            try:
                final = os.path.join(d["destino"], dc.nombre_seguro(a["nombre"]))
            except dc.DriveError as exc:
                raise ToolError(str(exc))
            os.makedirs(d["destino"], exist_ok=True)
            parcial = final + ".part"

            def bajado(res):
                if a["bytes"] == 0 and not res.path:
                    open(final, "wb").close()
                else:
                    with open(res.path, "rb") as fh:
                        cabecera = fh.read(200)
                    real = os.path.getsize(res.path)
                    if real != a["bytes"] or dc.es_pagina_html(cabecera):
                        os.remove(res.path)
                        raise ToolError("La descarga de '%s' no coincide con el archivo de Drive (%s en vez de %s). Puede que se haya agotado "
                                        "la cuota de descargas; prueba mas tarde." % (a["nombre"], dc.legible(real), dc.legible(a["bytes"])))
                    os.replace(res.path, final)
                if not any(x is d for x, _ in cola):
                    with open(os.path.join(d["destino"], ".completo"), "w", encoding="utf-8") as fh:
                        fh.write(a.get("fecha") or "")
                siguiente()

            self._request(pending, state, dc.DOWNLOAD_URL % a["id"], bajado, "drive (%s)" % a["nombre"],
                          max_bytes=a["bytes"] + 65536, to_file=parcial, timeout_ms=180000)

        siguiente()

    # ------------------------------------------------------------- abrir
    def _drive_abrir(self, elegidos, args):
        capas, avisos, datos = [], [], []
        filtro = dc.plano(args.get("capa"))
        for d in elegidos:
            datos.append({"dato": d["nombre"], "subcarpeta": d["ruta"] or None, "tamano": dc.legible(sum(a["bytes"] for a in d["archivos"])),
                          "origen": "copia local (misma version que en Drive)" if d["en_cache"] else "descargado ahora", "carpeta_local": d["destino"]})
            principal = os.path.join(d["destino"], dc.nombre_seguro(d["principal"]["nombre"]))
            try:
                if d["tipo"] == "zip":
                    partes = self._drive_zip(principal, d["destino"], avisos)
                else:
                    partes = [(d["tipo"], principal, os.path.splitext(d["nombre"])[0])]
                for tipo, ruta, nombre in partes:
                    self._drive_capas(tipo, ruta, nombre, filtro, bool(args.get("con_estilo")), capas, avisos)
            except dc.DriveError as exc:
                avisos.append("%s: %s" % (d["nombre"], exc))
        out = {"datos": datos, "capas": capas}
        if avisos:
            out["avisos"] = avisos
        return geodata.untrusted(json.dumps(out, ensure_ascii=False, indent=1, default=str), "drive.google.com")

    @staticmethod
    def _drive_zip(zip_path, destino, avisos):
        dentro = os.path.join(destino, "contenido")
        marca = os.path.join(dentro, ".extraido")
        if not os.path.isfile(marca):
            os.makedirs(dentro, exist_ok=True)
            _, omitidos = dc.extraer_zip(zip_path, dentro)
            if omitidos:
                avisos.append("Del ZIP no se extrajo (no son datos GIS): %s." % ", ".join(omitidos[:10]))
            open(marca, "w").close()
        partes = []
        for carpeta, _, nombres in sorted(os.walk(dentro)):
            entradas = [{"id": os.path.join(carpeta, n), "nombre": n, "carpeta": False, "nativo": False} for n in nombres]
            for d in dc.agrupar(entradas, os.path.basename(carpeta))[0]:
                if d["tipo"] != "zip":
                    partes.append((d["tipo"], d["principal"]["id"], os.path.splitext(d["nombre"])[0]))
        if not partes:
            avisos.append("El ZIP no trae capas reconocibles.")
        return partes

    def _drive_capas(self, tipo, ruta, nombre, filtro, con_estilo, capas, avisos):
        """Abre un archivo (todas sus capas si es un contenedor) y anota el resultado en 'capas'."""
        if tipo in ("raster", "rejilla_esri"):
            fuentes = [(nombre, ruta, "gdal")]
        elif os.path.splitext(ruta)[1].lower() in dc.CONTENEDORES:
            subs = QgsProviderRegistry.instance().querySublayers(ruta)
            if not subs:
                avisos.append("QGIS no encontro capas en %s." % os.path.basename(ruta))
                return
            elegidas = [s for s in subs if not filtro or filtro in dc.plano(s.name())]
            if not elegidas:
                avisos.append("%s no tiene capas que contengan '%s'. Tiene: %s." % (nombre, filtro, ", ".join(s.name() for s in subs[:30])))
            fuentes = [(nombre if len(subs) == 1 else "%s - %s" % (nombre, s.name()), s.uri(), s.providerKey()) for s in elegidas]
        else:
            fuentes = [(nombre, ruta, "ogr")]
        for titulo, uri, proveedor in fuentes:
            if len(capas) >= dc.MAX_CAPAS:
                avisos.append("Solo se cargan %d capas de una vez; usa 'capa' para elegir las demas." % dc.MAX_CAPAS)
                return
            if proveedor == "gdal":
                layer = QgsRasterLayer(uri, titulo, "gdal")
            else:
                opciones = QgsVectorLayer.LayerOptions()
                opciones.loadDefaultStyle = con_estilo
                layer = QgsVectorLayer(uri, titulo, "ogr", opciones)
            if not layer.isValid():
                avisos.append("QGIS no pudo abrir '%s' (%s)." % (titulo, os.path.basename(ruta)))
                continue
            add_result_layer(layer)
            info = _layer_summary(layer)
            if isinstance(layer, QgsVectorLayer):
                info["campos"] = [f.name() for f in layer.fields()][:25]
            if not layer.crs().isValid() and info.get("geometry") != "NoGeometry":
                info["aviso"] = "Sin sistema de referencia: hay que asignarlo antes de medir o superponer."
            capas.append(info)

    # ------------------------------------------------------------- fijar
    def _drive_fijar(self, args):
        try:
            fid = dc.id_carpeta(args.get("carpeta"))
        except dc.DriveError as exc:
            raise ToolError(str(exc))
        pending, state = self._pending()

        def leida(titulo, entradas):
            ok, _ = self.confirm(
                "Fijar carpeta de Google Drive",
                "El complemento usara la carpeta '%s' (%d elementos) como tus capas de Drive. El enlace se guarda en los ajustes de QGIS de este equipo."
                % (titulo.strip(), len(entradas)),
                dc.FOLDER_URL % fid,
                False,
            )
            if not ok:
                raise ToolError("El usuario no quiso cambiar la carpeta fijada.")
            settings.set_drive_folder(fid)
            pending.complete(_dump({"fijada": True, "carpeta": titulo.strip(), "elementos": len(entradas)}), False)

        self._drive_leer(pending, state, fid, leida)
        return pending


def register_methods(net_tools_cls):
    for key, value in DriveTools.__dict__.items():
        if key.startswith("_drive_") or key == "_tool_drive":
            setattr(net_tools_cls, key, value)


# Al final para evitar el import circular (tools -> webtools -> drive -> tools).
from .tools import ToolError, _dump, _layer_summary, add_result_layer  # noqa: E402
