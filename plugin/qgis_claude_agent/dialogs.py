"""Dialogos del plugin: confirmacion, inicio de sesion y ajustes."""
import os

from qgis.PyQt.QtCore import QUrl
from qgis.PyQt.QtGui import QDesktopServices, QFont
from qgis.PyQt.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QDoubleSpinBox,
    QFormLayout,
    QGroupBox,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QSpinBox,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)
from qgis.core import QgsApplication

from . import actionlog, drive_core, edl, geodata, settings
from .api import ApiError, make_client
from .providers import PROVIDERS


class ConfirmDialog(QDialog):
    def __init__(self, title, summary, detail, allow_remember, parent=None, accept_text="Ejecutar", remember_text="No volver a preguntar para algoritmos de Processing en esta sesion"):
        super().__init__(parent)
        self.setWindowTitle(title)
        self.resize(640, 420)
        layout = QVBoxLayout(self)
        if summary:
            label = QLabel(summary)
            label.setWordWrap(True)
            layout.addWidget(label)
        view = QPlainTextEdit(detail)
        view.setReadOnly(True)
        font = QFont("Monospace")
        font.setStyleHint(QFont.StyleHint.TypeWriter)
        view.setFont(font)
        layout.addWidget(view, 1)
        self.remember = QCheckBox(remember_text)
        self.remember.setVisible(allow_remember)
        layout.addWidget(self.remember)
        box = QDialogButtonBox()
        run = box.addButton(accept_text, QDialogButtonBox.ButtonRole.AcceptRole)
        box.addButton("Rechazar", QDialogButtonBox.ButtonRole.RejectRole)
        run.setDefault(True)
        box.accepted.connect(self.accept)
        box.rejected.connect(self.reject)
        layout.addWidget(box)


class EarthdataLoginDialog(QDialog):
    """Pide usuario y contrasena de NASA Earthdata (necesarios para descargar de ASF).

    La contrasena se usa una vez para obtener un token y NO se guarda ni se envia al modelo."""

    def __init__(self, reason="", parent=None, user=""):
        super().__init__(parent)
        self.setWindowTitle("Claude Agent: iniciar sesion en Earthdata (ASF)")
        self.resize(480, 300)
        layout = QVBoxLayout(self)
        text = (reason + "\n\n" if reason else "") + (
            "Escribe aqui tus credenciales de NASA Earthdata (cuenta gratuita en urs.earthdata.nasa.gov). "
            "El plugin las envia una sola vez, por HTTPS y solo a Earthdata Login, para obtener un token; "
            "despues olvida la contrasena. El modelo de IA nunca las ve. Solo se guarda el token, que puedes revocar en tu perfil de Earthdata."
        )
        label = QLabel(text)
        label.setWordWrap(True)
        layout.addWidget(label)
        form = QFormLayout()
        self.user = QLineEdit(user)
        self.user.setPlaceholderText("Usuario de Earthdata")
        self.password = QLineEdit()
        self.password.setEchoMode(QLineEdit.EchoMode.Password)
        self.password.setPlaceholderText("Contrasena de Earthdata")
        self.persist = QCheckBox("Guardar el token cifrado en el gestor de autenticacion de QGIS (si no, solo esta sesion)")
        self.persist.setChecked(True)
        form.addRow("Usuario", self.user)
        form.addRow("Contrasena", self.password)
        form.addRow(self.persist)
        layout.addLayout(form)
        link = QLabel('<a href="https://urs.earthdata.nasa.gov/users/new">Crear cuenta gratuita</a> &nbsp;|&nbsp; Recuerda aceptar el EULA de ASF entrando una vez en <a href="https://search.asf.alaska.edu">search.asf.alaska.edu</a>')
        link.setOpenExternalLinks(True)
        link.setWordWrap(True)
        layout.addWidget(link)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        buttons.button(QDialogButtonBox.StandardButton.Ok).setText("Iniciar sesion")
        buttons.accepted.connect(self._accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def _accept(self):
        if self.user.text().strip() and self.password.text():
            self.accept()

    def credentials(self):
        return self.user.text().strip(), self.password.text(), self.persist.isChecked()

    def wipe(self):
        self.password.clear()


class LoginDialog(QDialog):
    def __init__(self, provider_id, parent=None):
        super().__init__(parent)
        self.pid = provider_id
        info = PROVIDERS[provider_id]
        self.setWindowTitle(f"Claude Agent: iniciar sesion en {info['label']}")
        self.resize(500, 260)
        layout = QVBoxLayout(self)
        text = info.get("note") or f"Pega una API key de {info['label']}. Se factura segun las condiciones de ese proveedor."
        label = QLabel(text)
        label.setWordWrap(True)
        layout.addWidget(label)
        if info.get("key_url"):
            link = QPushButton("Crear / ver mis API keys")
            link.clicked.connect(lambda: QDesktopServices.openUrl(QUrl(info["key_url"])))
            layout.addWidget(link)
        form = QFormLayout()
        self.url = QLineEdit(settings.get_base_url(provider_id))
        if info.get("editable_url"):
            form.addRow("URL base", self.url)
        self.key = QLineEdit()
        self.key.setEchoMode(QLineEdit.EchoMode.Password)
        self.key.setPlaceholderText("sk-..." if info["needs_key"] else "(opcional)")
        form.addRow("API key", self.key)
        layout.addLayout(form)
        self.persist = QCheckBox("Recordar en este equipo (cifrada con la contrasena maestra de QGIS)")
        self.storage = "session"
        layout.addWidget(self.persist)
        self.status = QLabel("")
        self.status.setWordWrap(True)
        layout.addWidget(self.status)
        box = QDialogButtonBox()
        self.ok = box.addButton("Validar y guardar", QDialogButtonBox.ButtonRole.AcceptRole)
        box.addButton("Cancelar", QDialogButtonBox.ButtonRole.RejectRole)
        box.accepted.connect(self._validate)
        box.rejected.connect(self.reject)
        layout.addWidget(box)

    def _validate(self):
        info = PROVIDERS[self.pid]
        key = self.key.text().strip()
        url = self.url.text().strip().rstrip("/") if info.get("editable_url") else settings.get_base_url(self.pid)
        if info["needs_key"] and not key:
            self.status.setText("Pega tu API key.")
            return
        if not url:
            self.status.setText("Indica la URL base del servidor.")
            return
        self.ok.setEnabled(False)
        self.status.setText("Validando...")
        QgsApplication.processEvents()
        try:
            make_client(self.pid, key, url).check_key()
        except ApiError as exc:
            self.status.setText(f"No se pudo validar: {exc}")
            self.ok.setEnabled(True)
            return
        if info.get("editable_url"):
            settings.set_base_url(self.pid, url)
        self.storage = settings.set_api_key(self.pid, key, self.persist.isChecked())
        self.accept()


class SettingsDialog(QDialog):
    def __init__(self, provider_id, parent=None):
        super().__init__(parent)
        self.pid = provider_id
        self.model = settings.get_model(provider_id)
        self.setWindowTitle("Claude Agent: ajustes")
        self.resize(480, 520)
        outer = QVBoxLayout(self)
        tabs = QTabWidget()
        outer.addWidget(tabs, 1)
        general = QWidget()
        layout = QVBoxLayout(general)
        tabs.addTab(general, "General")

        box = QGroupBox("Comportamiento")
        form = QVBoxLayout(box)
        self.streaming = QCheckBox("Mostrar la respuesta en tiempo real (streaming)")
        self.streaming.setChecked(settings.streaming())
        self.background = QCheckBox("Ejecutar Processing en segundo plano (no bloquea QGIS)")
        self.background.setChecked(settings.background_processing())
        self.confirm = QCheckBox("Pedir confirmacion antes de ejecutar algoritmos de Processing")
        self.confirm.setChecked(settings.confirm_processing())
        self.readonly = QCheckBox("Modo solo lectura (sin Processing, codigo ni carga de datos)")
        self.readonly.setChecked(settings.read_only())
        for w in (self.streaming, self.background, self.confirm, self.readonly):
            form.addWidget(w)
        layout.addWidget(box)

        ctx = QGroupBox("Contexto")
        cform = QFormLayout(ctx)
        self.compact = QSpinBox()
        self.compact.setRange(0, 2_000_000)
        self.compact.setSingleStep(5000)
        self.compact.setSpecialValueText("Desactivada")
        self.compact.setValue(settings.compact_threshold())
        cform.addRow("Compactar historial desde (tokens de prompt)", self.compact)
        layout.addWidget(ctx)

        cost = QGroupBox(f"Coste: {PROVIDERS[provider_id]['label']} / {self.model}")
        kform = QFormLayout(cost)
        pin, pout = settings.get_price(provider_id, self.model)
        self.price_in = self._money(pin)
        self.price_out = self._money(pout)
        kform.addRow("Tarifa entrada (USD por millon de tokens)", self.price_in)
        kform.addRow("Tarifa salida (USD por millon de tokens)", self.price_out)
        self.budget_usd = self._money(settings.budget_usd())
        self.budget_tokens = QSpinBox()
        self.budget_tokens.setRange(0, 2_000_000_000)
        self.budget_tokens.setSingleStep(50000)
        self.budget_tokens.setSpecialValueText("Sin limite")
        self.budget_tokens.setValue(settings.budget_tokens())
        kform.addRow("Presupuesto por conversacion (USD, 0 = sin limite)", self.budget_usd)
        kform.addRow("Presupuesto por conversacion (tokens)", self.budget_tokens)
        note = QLabel(
            "Las tarifas no vienen incluidas porque cambian: copialas de la pagina de precios de tu proveedor. "
            "Sin tarifas solo se muestran tokens y el limite en USD no se aplica."
        )
        note.setWordWrap(True)
        kform.addRow(note)
        layout.addWidget(cost)

        log_btn = QPushButton("Abrir carpeta del registro de acciones")
        log_btn.clicked.connect(lambda: QDesktopServices.openUrl(QUrl.fromLocalFile(os.path.dirname(actionlog.log_path()))))
        layout.addWidget(log_btn)

        data = QWidget()
        dl = QVBoxLayout(data)
        tabs.addTab(data, "Adjuntos y datos")
        self._build_data_tab(dl)

        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(self._save)
        buttons.rejected.connect(self.reject)
        outer.addWidget(buttons)

    def _build_data_tab(self, dl):
        media = QGroupBox(f"Imagenes y documentos: {PROVIDERS[self.pid]['label']} / {self.model}")
        mform = QFormLayout(media)
        self.vision = QComboBox()
        self.vision.addItem("Automatico (segun el nombre del modelo)", None)
        self.vision.addItem("Forzar: el modelo SI admite imagenes", True)
        self.vision.addItem("Forzar: el modelo NO admite imagenes", False)
        self.vision.setCurrentIndex(self.vision.findData(settings.vision_override(self.pid, self.model)))
        mform.addRow("Vision", self.vision)
        self.keep_imgs = QSpinBox()
        self.keep_imgs.setRange(0, 50)
        self.keep_imgs.setSpecialValueText("Conservar todas")
        self.keep_imgs.setValue(settings.keep_image_turns())
        mform.addRow("Turnos recientes que conservan sus imagenes", self.keep_imgs)
        hint = QLabel(
            "La deteccion de vision es una estimacion por nombre de modelo; si tu modelo la admite y el plugin la bloquea, fuerzala aqui. "
            "Las imagenes de turnos antiguos se sustituyen por un aviso para ahorrar tokens."
        )
        hint.setWordWrap(True)
        mform.addRow(hint)
        dl.addWidget(media)

        net = QGroupBox("Acceso a plataformas de datos")
        nform = QFormLayout(net)
        self.net_enabled = QCheckBox("Permitir al agente consultar APIs, STAC y descargar datos")
        self.net_enabled.setChecked(settings.network_tools_enabled())
        nform.addRow(self.net_enabled)
        self.max_dl = QSpinBox()
        self.max_dl.setRange(1, 20000)
        self.max_dl.setSuffix(" MB")
        self.max_dl.setValue(settings.max_download_mb())
        nform.addRow("Tamano maximo por descarga", self.max_dl)
        self.hosts = QPlainTextEdit("\n".join(settings.get_allowed_hosts()))
        self.hosts.setFixedHeight(70)
        self.hosts.setPlaceholderText("Un anfitrion por linea (ej. datos.midominio.gob). Los del catalogo ya estan permitidos.")
        nform.addRow("Sitios adicionales permitidos", self.hosts)
        self.drive_folder = QLineEdit(drive_core.FOLDER_URL % settings.drive_folder() if settings.drive_folder() else "")
        self.drive_folder.setPlaceholderText("Enlace de tu carpeta de Drive compartida (Cualquier persona con el enlace: Lector)")
        nform.addRow("Carpeta de Google Drive", self.drive_folder)
        cat_btn = QPushButton("Abrir carpeta del catalogo propio (custom_sources.json)")
        cat_btn.clicked.connect(self._open_catalog_dir)
        nform.addRow(cat_btn)
        dl.addWidget(net)

        tok = QGroupBox("Claves de fuentes de datos (opcional)")
        tform = QFormLayout(tok)
        self.src = QComboBox()
        for e in geodata.load_catalog(force=True):
            if e.get("auth"):
                self.src.addItem(e["name"], e["id"])
        self.src_token = QLineEdit()
        self.src_token.setEchoMode(QLineEdit.EchoMode.Password)
        self.src_token.setPlaceholderText("Pega el token; vacio = no cambiar")
        self.src_encrypt = QCheckBox("Guardar cifrado en el gestor de autenticacion de QGIS")
        self.src_encrypt.setChecked(True)
        self.src_state = QLabel("")
        self.src_clear = QPushButton("Olvidar la clave guardada de esta fuente")
        self.src_clear.clicked.connect(self._clear_source)
        self.src.currentIndexChanged.connect(self._refresh_source)
        tform.addRow("Fuente", self.src)
        tform.addRow("Token / clave", self.src_token)
        tform.addRow(self.src_encrypt)
        tform.addRow(self.src_state)
        tform.addRow(self.src_clear)
        note = QLabel("El token solo se envia a los anfitriones de esa fuente, nunca a otros sitios. Las busquedas publicas (STAC de Copernicus, CMR de NASA) no lo necesitan.")
        note.setWordWrap(True)
        tform.addRow(note)
        dl.addWidget(tok)
        edl_box = QGroupBox("Cuenta de NASA Earthdata (ASF DAAC)")
        eform = QFormLayout(edl_box)
        self.edl_state = QLabel("")
        self.edl_state.setWordWrap(True)
        self.edl_login_btn = QPushButton("Iniciar sesion en Earthdata...")
        self.edl_login_btn.clicked.connect(self._edl_login)
        self.edl_logout_btn = QPushButton("Cerrar sesion (olvidar el token)")
        self.edl_logout_btn.clicked.connect(self._edl_logout)
        eform.addRow(self.edl_state)
        eform.addRow(self.edl_login_btn)
        eform.addRow(self.edl_logout_btn)
        enote = QLabel("Necesaria para descargar de ASF (Sentinel-1, ALOS, etc.). La contrasena solo se usa para pedir un token y no se guarda ni llega al modelo.")
        enote.setWordWrap(True)
        eform.addRow(enote)
        dl.addWidget(edl_box)
        self._edl_job = None
        self._refresh_edl()
        dl.addStretch(1)
        self._refresh_source()

    def _refresh_edl(self):
        have, user, expiry = edl.status()
        if have:
            self.edl_state.setText("Sesion iniciada" + (f" como {user}" if user else "") + (f" (token hasta {expiry})." if expiry else "."))
        else:
            self.edl_state.setText("Sin sesion de Earthdata.")
        self.edl_logout_btn.setEnabled(have)

    def _edl_login(self):
        dlg = EarthdataLoginDialog("", self, edl.status()[1])
        if not dlg.exec():
            dlg.wipe()
            return
        user, password, persist = dlg.credentials()
        dlg.wipe()
        self.edl_state.setText("Iniciando sesion...")
        self.edl_login_btn.setEnabled(False)

        def finished(ok, message):
            self.edl_login_btn.setEnabled(True)
            self._refresh_edl()
            self.edl_state.setText(message if not ok else self.edl_state.text())

        def url_check(u):
            host = (u.split("/")[2].split("@")[-1].split(":")[0].lower() if "://" in u else "")
            good = u.startswith("https://") and (host == edl.EDL_HOST or host.endswith(".earthdata.nasa.gov"))
            return good, "" if good else "Redireccion fuera de Earthdata"

        self._edl_job = edl.login(user, password, persist, finished, url_check=url_check)
        password = None

    def _edl_logout(self):
        edl.logout()
        self._refresh_edl()

    def _refresh_source(self):
        sid = self.src.currentData()
        have = bool(sid and settings.get_source_token(sid))
        self.src_state.setText("Hay una clave guardada para esta fuente." if have else "Sin clave guardada.")
        self.src_clear.setEnabled(have)

    def _clear_source(self):
        sid = self.src.currentData()
        if sid:
            settings.clear_source_token(sid)
        self._refresh_source()

    def _open_catalog_dir(self):
        folder = os.path.dirname(geodata.user_catalog_path())
        os.makedirs(folder, exist_ok=True)
        QDesktopServices.openUrl(QUrl.fromLocalFile(folder))

    @staticmethod
    def _money(value):
        box = QDoubleSpinBox()
        box.setDecimals(4)
        box.setRange(0, 100000)
        box.setValue(value)
        return box

    def _save(self):
        settings.set_option("streaming", self.streaming.isChecked())
        settings.set_option("background_processing", self.background.isChecked())
        settings.set_confirm_processing(self.confirm.isChecked())
        settings.set_option("read_only", self.readonly.isChecked())
        settings.set_option("compact_threshold", self.compact.value())
        settings.set_price(self.pid, self.model, self.price_in.value(), self.price_out.value())
        settings.set_option("budget_usd", self.budget_usd.value())
        settings.set_option("budget_tokens", self.budget_tokens.value())
        settings.set_vision_override(self.pid, self.model, self.vision.currentData())
        settings.set_option("keep_image_turns", self.keep_imgs.value())
        settings.set_option("network_tools", self.net_enabled.isChecked())
        settings.set_option("max_download_mb", self.max_dl.value())
        settings.set_allowed_hosts([h for h in self.hosts.toPlainText().replace(",", "\n").splitlines() if h.strip()])
        enlace = self.drive_folder.text().strip()
        try:
            settings.set_drive_folder(drive_core.id_carpeta(enlace) if enlace else "")
        except drive_core.DriveError as exc:
            QMessageBox.warning(self, "Carpeta de Google Drive", "%s\nNo se ha cambiado la carpeta guardada." % exc)
        token, sid = self.src_token.text().strip(), self.src.currentData()
        if token and sid:
            settings.set_source_token(sid, token, self.src_encrypt.isChecked())
        self.accept()
