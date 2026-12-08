"""Panel de chat de Claude Agent."""
import html
import re

from qgis.PyQt.QtCore import QEvent, Qt, QUrl, pyqtSignal
from qgis.PyQt.QtCore import QTimer
from qgis.PyQt.QtGui import QImage, QTextCursor, QTextDocument
from qgis.PyQt.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDockWidget,
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QPlainTextEdit,
    QPushButton,
    QTextBrowser,
    QVBoxLayout,
    QWidget,
)
from qgis.core import Qgis, QgsApplication

from . import attachments as attachments_mod
from . import capabilities, settings
from .agent import AgentController
from .api import ApiError, make_client
from .dialogs import EarthdataLoginDialog, ConfirmDialog, LoginDialog, SettingsDialog
from .providers import PROVIDERS


def _markdown_to_html(text):
    """Convierte markdown a HTML con el motor de Qt; cae a texto escapado."""
    try:
        doc = QTextDocument()
        doc.setMarkdown(text)
        page = doc.toHtml()
        match = re.search(r"<body[^>]*>(.*)</body>", page, re.S)
        return match.group(1) if match else page
    except Exception:
        return "<p>" + html.escape(text).replace("\n", "<br>") + "</p>"


class ChatInput(QPlainTextEdit):
    """Caja de texto que acepta archivos arrastrados e imagenes pegadas como adjuntos."""

    files_dropped = pyqtSignal(list)
    image_pasted = pyqtSignal(object)

    def canInsertFromMimeData(self, source):
        return source.hasUrls() or source.hasImage() or super().canInsertFromMimeData(source)

    def insertFromMimeData(self, source):
        if source.hasUrls():
            paths = [u.toLocalFile() for u in source.urls() if u.isLocalFile()]
            if paths:
                self.files_dropped.emit(paths)
                return
        if source.hasImage():
            image = source.imageData()
            if not isinstance(image, QImage):
                image = QImage(image)
            if not image.isNull():
                self.image_pasted.emit(image)
                return
        super().insertFromMimeData(source)


class ClaudeDock(QDockWidget):
    def __init__(self, iface, parent=None):
        super().__init__("Claude Agent", parent)
        self.iface = iface
        self.setObjectName("ClaudeAgentDock")
        self.controller = AgentController(iface, self._confirm, self)
        self.controller.assistant_text.connect(self._on_assistant)
        self.controller.live_start.connect(self._on_live_start)
        self.controller.live_delta.connect(self._on_live_delta)
        self.controller.live_end.connect(self._on_live_end)
        self.controller.tool_progress.connect(self._on_progress)
        self.controller.note.connect(self._append_note)
        self.controller.tool_started.connect(self._on_tool_started)
        self.controller.tool_finished.connect(self._on_tool_finished)
        self.controller.busy_changed.connect(self._on_busy)
        self.controller.error.connect(self._on_error)
        self.controller.auth_failed.connect(self.login)
        self.controller.toolbox.ask_login = self._ask_login
        self.controller.usage.connect(self._on_usage)
        self.attachments = []
        self._live_text = ""
        self._live_pos = 0
        self._live_timer = QTimer(self)
        self._live_timer.setSingleShot(True)
        self._live_timer.timeout.connect(lambda: self._render_live(False))
        self._build_ui()
        self._load_models()
        self._refresh_session()
        self._append_note("Hola. Pideme que analice tus capas, por ejemplo: <i>resume las capas del proyecto y dime que analisis tiene sentido hacer</i>.")

    # ------------------------------------------------------------------ UI
    def _build_ui(self):
        root = QWidget()
        lay = QVBoxLayout(root)
        lay.setContentsMargins(6, 6, 6, 6)

        top = QHBoxLayout()
        self.session_label = QLabel("")
        top.addWidget(self.session_label, 1)
        self.login_btn = QPushButton("Iniciar sesion")
        self.login_btn.clicked.connect(self.login)
        top.addWidget(self.login_btn)
        self.logout_btn = QPushButton("Cerrar sesion")
        self.logout_btn.clicked.connect(self.logout)
        top.addWidget(self.logout_btn)
        lay.addLayout(top)

        prov = QHBoxLayout()
        prov.addWidget(QLabel("Proveedor"))
        self.provider = QComboBox()
        for pid, info in PROVIDERS.items():
            self.provider.addItem(info["label"], pid)
        self.provider.setCurrentIndex(max(0, self.provider.findData(settings.get_provider())))
        self.provider.currentIndexChanged.connect(self._on_provider_changed)
        prov.addWidget(self.provider, 1)
        lay.addLayout(prov)

        opts = QHBoxLayout()
        opts.addWidget(QLabel("Modelo"))
        self.model = QComboBox()
        self.model.setEditable(True)
        self.model.currentTextChanged.connect(self._on_model_changed)
        opts.addWidget(self.model, 1)
        self.refresh_btn = QPushButton("\u21bb")
        self.refresh_btn.setToolTip("Consultar los modelos disponibles en el proveedor")
        self.refresh_btn.setFixedWidth(32)
        self.refresh_btn.clicked.connect(self._refresh_models)
        opts.addWidget(self.refresh_btn)
        self.readonly_cb = QCheckBox("Solo lectura")
        self.readonly_cb.setToolTip("El agente solo puede inspeccionar y consultar; no ejecuta Processing ni codigo")
        self.readonly_cb.setChecked(settings.read_only())
        self.readonly_cb.toggled.connect(lambda v: settings.set_option("read_only", v))
        opts.addWidget(self.readonly_cb)
        lay.addLayout(opts)

        self.hint = QLabel("")
        self.hint.setWordWrap(True)
        lay.addWidget(self.hint)

        self.view = QTextBrowser()
        self.view.setOpenExternalLinks(True)
        lay.addWidget(self.view, 1)

        self.chips = QHBoxLayout()
        self.chips_box = QWidget()
        self.chips_box.setLayout(self.chips)
        self.chips.setContentsMargins(0, 0, 0, 0)
        self.chips_box.setVisible(False)
        lay.addWidget(self.chips_box)

        self.input = ChatInput()
        self.input.setPlaceholderText("Escribe tu peticion. Enter envia, Shift+Enter nueva linea. Arrastra o pega archivos e imagenes.")
        self.input.setFixedHeight(80)
        self.input.installEventFilter(self)
        self.input.files_dropped.connect(self._add_files)
        self.input.image_pasted.connect(self._add_image)
        lay.addWidget(self.input)

        attach = QHBoxLayout()
        self.attach_btn = QPushButton("Adjuntar...")
        self.attach_btn.setToolTip("Imagenes, PDF, Word, Excel, PowerPoint, CSV, texto... (tambien puedes arrastrarlos o pegarlos)")
        self.attach_btn.clicked.connect(self._pick_files)
        attach.addWidget(self.attach_btn)
        self.capture_btn = QPushButton("Capturar mapa")
        self.capture_btn.setToolTip("Adjunta una imagen del mapa actual (requiere un modelo con vision)")
        self.capture_btn.clicked.connect(self._capture_map)
        attach.addWidget(self.capture_btn)
        attach.addStretch(1)
        lay.addLayout(attach)

        self.status_label = QLabel("")
        self.status_label.setVisible(False)
        lay.addWidget(self.status_label)

        row = QHBoxLayout()
        self.usage_label = QLabel("")
        row.addWidget(self.usage_label, 1)
        self.settings_btn = QPushButton("Ajustes")
        self.settings_btn.clicked.connect(self._open_settings)
        row.addWidget(self.settings_btn)
        self.compact_btn = QPushButton("Compactar")
        self.compact_btn.setToolTip("Resume los turnos anteriores para reducir tokens")
        self.compact_btn.clicked.connect(self.controller.compact_now)
        row.addWidget(self.compact_btn)
        self.new_btn = QPushButton("Nueva")
        self.new_btn.setToolTip("Nueva conversacion")
        self.new_btn.clicked.connect(self._new_chat)
        row.addWidget(self.new_btn)
        self.stop_btn = QPushButton("Detener")
        self.stop_btn.clicked.connect(self.controller.stop)
        self.stop_btn.setEnabled(False)
        row.addWidget(self.stop_btn)
        self.send_btn = QPushButton("Enviar")
        self.send_btn.clicked.connect(self._send)
        row.addWidget(self.send_btn)
        lay.addLayout(row)
        self.setWidget(root)

    def eventFilter(self, obj, event):
        if obj is self.input and event.type() == QEvent.Type.KeyPress:
            if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter) and not (event.modifiers() & Qt.KeyboardModifier.ShiftModifier):
                self._send()
                return True
        return super().eventFilter(obj, event)

    # ------------------------------------------------------------- sesion
    def _pid(self):
        return self.provider.currentData() or settings.get_provider()

    def _load_models(self):
        pid = self._pid()
        self.model.blockSignals(True)
        self.model.clear()
        self.model.addItems(settings.get_models(pid))
        self.model.setCurrentText(settings.get_model(pid))
        self.model.blockSignals(False)
        note = PROVIDERS[pid].get("note", "")
        if pid != "anthropic":
            note = (note + " " if note else "") + "La calidad al usar herramientas varia segun el modelo."
        self.hint.setText(note if pid != "anthropic" else "")
        self.hint.setVisible(bool(self.hint.text()))

    def _on_provider_changed(self):
        pid = self._pid()
        settings.set_provider(pid)
        self.controller.reset()
        self._load_models()
        self._refresh_session()
        self._reload_attachments()
        self._append_note(f"Proveedor: <b>{html.escape(PROVIDERS[pid]['label'])}</b>. Conversacion reiniciada.")

    def _on_model_changed(self, text):
        if text.strip():
            settings.set_model(self._pid(), text)
            self._render_chips()

    def _refresh_models(self):
        pid = self._pid()
        info = PROVIDERS[pid]
        key = settings.get_api_key(pid)
        if info["needs_key"] and not key:
            self.login()
            key = settings.get_api_key(pid)
            if not key:
                return
        self.refresh_btn.setEnabled(False)
        QgsApplication.processEvents()
        try:
            ids = make_client(pid, key, settings.get_base_url(pid)).list_models()
        except ApiError as exc:
            self._on_error(f"No se pudo listar los modelos: {exc}")
            self.refresh_btn.setEnabled(True)
            return
        self.refresh_btn.setEnabled(True)
        if not ids:
            self._append_note("El proveedor no devolvio modelos.")
            return
        settings.set_models(pid, ids)
        current = self.model.currentText()
        self.model.blockSignals(True)
        self.model.clear()
        self.model.addItems(ids)
        self.model.setCurrentText(current if current in ids else ids[0])
        self.model.blockSignals(False)
        settings.set_model(pid, self.model.currentText())
        self._append_note(f"{len(ids)} modelos disponibles en {html.escape(info['label'])}.")

    def _refresh_session(self):
        pid = self._pid()
        info = PROVIDERS[pid]
        key = settings.get_api_key(pid)
        if key:
            self.session_label.setText(f"Sesion: {settings.mask_key(key)}")
        elif not info["needs_key"]:
            self.session_label.setText("Sin clave (no requerida)")
        else:
            self.session_label.setText("Sin sesion")
        self.login_btn.setVisible(not key)
        self.logout_btn.setVisible(bool(key))

    def login(self):
        dlg = LoginDialog(self._pid(), self)
        if dlg.exec():
            self._refresh_session()
            where = {
                "encrypted": "clave guardada cifrada en el gestor de autenticacion de QGIS",
                "plain": "clave guardada SIN cifrar en el perfil (el gestor de autenticacion no esta disponible)",
                "session": "clave solo en memoria, se olvida al cerrar QGIS",
            }.get(dlg.storage, "")
            self._append_note("Sesion iniciada: " + where + ".")
        else:
            self._refresh_session()

    def logout(self):
        self.controller.reset()
        settings.clear_api_key(self._pid())
        self._refresh_session()
        self._append_note("Sesion cerrada y clave olvidada.")

    # ---------------------------------------------------------------- chat
    def _send(self):
        text = self.input.toPlainText().strip()
        if (not text and not self.attachments) or self.controller.is_busy():
            return
        pid = self._pid()
        if PROVIDERS[pid]["needs_key"] and not settings.get_api_key(pid):
            self.login()
            if not settings.get_api_key(pid):
                return
        atts = list(self.attachments)
        if any(a.has_image() for a in atts) and not self._vision():
            model = self.model.currentText()
            self._append_note(
                f"<span style='color:#c0392b'>El modelo <b>{html.escape(model)}</b> no parece admitir imagenes.</span> Quita las imagenes, elige un modelo con vision "
                "(p. ej. Claude, Gemini, GPT-4o, qwen3-vl, deepseek-flash) o, si el modelo si las admite, fuerzalo en Ajustes &gt; Adjuntos y datos."
            )
            return
        self.input.clear()
        body = html.escape(text).replace("\n", "<br>")
        if atts:
            body += "<br><span style='color:gray'>" + "<br>".join("&#128206; " + html.escape(a.summary) for a in atts) + "</span>"
        self._append_block("Tu", body, user=True)
        self.attachments = []
        self._render_chips()
        self.controller.send(text, atts)

    # ------------------------------------------------------------ adjuntos
    def _vision(self):
        pid, model = self._pid(), self.model.currentText()
        return capabilities.supports_vision(pid, model, settings.vision_override(pid, model))

    def _load_file(self, path):
        pid = self._pid()
        return attachments_mod.load(path, native_pdf=capabilities.supports_native_pdf(PROVIDERS[pid]["kind"]), vision=self._vision())

    def _add_attachment(self, att):
        if len(self.attachments) >= attachments_mod.MAX_ATTACHMENTS:
            self._append_note(f"Maximo {attachments_mod.MAX_ATTACHMENTS} adjuntos por mensaje.")
            return
        self.attachments.append(att)
        for warning in att.warnings:
            self._append_note("&#9888; " + html.escape(warning))
        self._render_chips()

    def _add_files(self, paths):
        for path in paths:
            try:
                self._add_attachment(self._load_file(path))
            except attachments_mod.AttachmentError as exc:
                self._append_note(f"<span style='color:#c0392b'>No se adjunto:</span> {html.escape(str(exc))}")
            except Exception as exc:  # archivo ilegible, permisos...
                self._append_note(f"<span style='color:#c0392b'>No se adjunto {html.escape(path)}:</span> {html.escape(str(exc))}")

    def _add_image(self, image):
        try:
            self._add_attachment(attachments_mod.from_qimage(image, "imagen_pegada.png"))
        except attachments_mod.AttachmentError as exc:
            self._append_note(f"<span style='color:#c0392b'>No se adjunto:</span> {html.escape(str(exc))}")

    def _pick_files(self):
        paths, _ = QFileDialog.getOpenFileNames(self, "Adjuntar archivos")
        if paths:
            self._add_files(paths)

    def _capture_map(self):
        canvas = self.iface.mapCanvas()
        image = None
        try:
            image = canvas.map().contentImage()
        except Exception:
            pass
        if image is None or image.isNull():
            image = canvas.grab().toImage()
        try:
            self._add_attachment(attachments_mod.from_qimage(image, "mapa_actual.png"))
        except attachments_mod.AttachmentError as exc:
            self._append_note(f"<span style='color:#c0392b'>No se pudo capturar el mapa:</span> {html.escape(str(exc))}")

    def _remove_attachment(self, att):
        if att in self.attachments:
            self.attachments.remove(att)
        self._render_chips()

    def _reload_attachments(self):
        """Tras cambiar de proveedor, vuelve a leer los archivos (el PDF nativo y la vision dependen del modelo)."""
        fresh = []
        for att in self.attachments:
            if att.path and att.kind in ("pdf", "office", "text", "image"):
                try:
                    fresh.append(self._load_file(att.path))
                    continue
                except Exception:
                    self._append_note(f"&#9888; '{html.escape(att.name)}' ya no se puede leer con este proveedor y se quito.")
                    continue
            fresh.append(att)
        self.attachments = fresh
        self._render_chips()

    def _render_chips(self):
        while self.chips.count():
            item = self.chips.takeAt(0)
            if item.widget():
                item.widget().deleteLater()
        vision = self._vision()
        for att in self.attachments:
            label = att.name if len(att.name) <= 22 else att.name[:19] + "..."
            warn = att.has_image() and not vision
            chip = QPushButton(("\u26a0 " if warn else "") + label + "  \u2715")
            chip.setFlat(True)
            chip.setToolTip(att.summary + ("\nEl modelo actual no parece admitir imagenes." if warn else "") + "\nClic para quitar.")
            chip.clicked.connect(lambda _=False, a=att: self._remove_attachment(a))
            self.chips.addWidget(chip)
        self.chips.addStretch(1)
        self.chips_box.setVisible(bool(self.attachments))

    def _new_chat(self):
        self.controller.reset()
        self.view.clear()
        self._append_note("Nueva conversacion.")

    def _bg(self, role):
        pal = self.palette()
        try:
            return pal.alternateBase().color().name() if role else pal.base().color().name()
        except Exception:
            return "#eeeeee" if role else "#ffffff"

    def _append_block(self, who, body_html, user=False):
        bg = self._bg(user)
        self.view.append(
            f'<table width="100%" cellpadding="6" style="margin:4px 0;"><tr><td style="background-color:{bg};">'
            f"<b>{who}</b><br>{body_html}</td></tr></table>"
        )

    def _append_note(self, body_html):
        self.view.append(f'<p style="color:gray;margin:2px 0;">{body_html}</p>')

    def _on_assistant(self, text):
        self._append_block("Claude", _markdown_to_html(text))

    # ---- streaming en vivo
    def _scroll_end(self):
        bar = self.view.verticalScrollBar()
        bar.setValue(bar.maximum())

    def _on_live_start(self):
        self._live_text = ""
        self.view.append("<b>Claude</b>")
        self.view.append("")
        self._live_pos = self.view.document().characterCount() - 1

    def _on_live_delta(self, piece):
        self._live_text += piece
        if not self._live_timer.isActive():
            self._live_timer.start(120)

    def _render_live(self, final):
        if final:
            body = _markdown_to_html(self._live_text)
        else:
            body = "<p>" + html.escape(self._live_text).replace("\n", "<br>") + "</p>"
        cursor = self.view.textCursor()
        cursor.setPosition(self._live_pos)
        cursor.movePosition(QTextCursor.MoveOperation.End, QTextCursor.MoveMode.KeepAnchor)
        cursor.insertHtml(body)
        self._scroll_end()

    def _on_live_end(self, full_text):
        self._live_timer.stop()
        self._live_text = full_text
        self._render_live(True)

    def _on_progress(self, value):
        self.status_label.setVisible(True)
        self.status_label.setText(f"Processing en segundo plano: {int(value)}%")

    def _open_settings(self):
        if SettingsDialog(self._pid(), self).exec():
            self.readonly_cb.setChecked(settings.read_only())
            self.controller._emit_usage()

    def _on_tool_started(self, summary):
        self._append_note("&#128295; " + html.escape(summary))

    def _on_tool_finished(self, name, is_error, preview):
        self.status_label.setVisible(False)
        mark = "&#10060;" if is_error else "&#10003;"
        self._append_note(f"&nbsp;&nbsp;{mark} {html.escape(preview)}")

    def _on_error(self, message):
        self.view.append(f'<p style="color:#c0392b;margin:4px 0;"><b>Error:</b> {html.escape(message)}</p>')
        try:
            self.iface.messageBar().pushMessage("Claude Agent", message, Qgis.MessageLevel.Warning, 8)
        except Exception:
            pass

    def _on_busy(self, busy):
        self.send_btn.setEnabled(not busy)
        self.stop_btn.setEnabled(busy)
        self.new_btn.setEnabled(not busy)
        self.compact_btn.setEnabled(not busy)
        if not busy:
            self._live_timer.stop()
            self.status_label.setVisible(False)
        if busy:
            self._append_note("Pensando...")

    def _on_usage(self, text):
        self.usage_label.setText(text)

    CONFIRM_TEXTS = {
        "Acceder a un sitio externo": ("Permitir", "Permitir siempre este sitio"),
        "Descargar archivo": ("Descargar", ""),
        "Descargar MDE de OpenTopography": ("Descargar", ""),
        "Pedir datos al EWDS (Copernicus)": ("Pedir y descargar", ""),
        "Abrir en el navegador": ("Abrir", ""),
    }

    def _ask_login(self, title, reason):
        """Dialogo propio para credenciales de Earthdata: el modelo nunca las recibe."""
        from . import edl

        dlg = EarthdataLoginDialog(reason, self, edl.status()[1])
        dlg.setWindowTitle("Claude Agent: " + title)
        if not dlg.exec():
            dlg.wipe()
            return None
        creds = dlg.credentials()
        dlg.wipe()
        return creds

    def _confirm(self, title, summary, detail, allow_remember):
        accept, remember = self.CONFIRM_TEXTS.get(title, ("Ejecutar", "No volver a preguntar para algoritmos de Processing en esta sesion"))
        dlg = ConfirmDialog(title, summary, detail, allow_remember, self, accept_text=accept, remember_text=remember or "")
        accepted = bool(dlg.exec())
        return accepted, accepted and dlg.remember.isChecked()
