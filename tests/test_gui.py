import os, sys, types, tempfile, json
os.environ["QT_QPA_PLATFORM"] = "offscreen"
import os as _os; _H = _os.path.dirname(_os.path.abspath(__file__)); sys.path.insert(0, _H); sys.path.insert(0, _os.path.join(_H, "..", "plugin"))
from PyQt5.QtWidgets import QApplication
app = QApplication([])
sys.modules["processing"] = types.ModuleType("processing")
from unittest.mock import MagicMock
from qgis_claude_agent import dock, dialogs, settings, actionlog, providers
actionlog.log_path = lambda: os.path.join(tempfile.mkdtemp(), "a.jsonl")

d = dock.ClaudeDock(MagicMock())
d.show(); app.processEvents()
# proveedor/modelos
for i in range(d.provider.count()):
    d.provider.setCurrentIndex(i); app.processEvents()
    assert d.model.count() >= 0
d.provider.setCurrentIndex(d.provider.findData("deepseek")); assert settings.get_provider() == "deepseek"
# streaming en vivo
d._on_live_start(); d._on_live_delta("Hola **mun"); d._render_live(False); d._on_live_delta("do**\n\n- a\n- b"); d._on_live_end("Hola **mundo**\n\n- a\n- b")
txt = d.view.toPlainText()
assert txt.count("Hola mundo") == 1 and "Hola mun\n" not in txt, txt            # el texto parcial fue reemplazado, no duplicado
assert "**" not in txt, "el markdown final debe estar renderizado"
# segundo bloque en vivo no pisa el primero
d._on_live_start(); d._on_live_delta("Segundo bloque"); d._on_live_end("Segundo bloque")
t2 = d.view.toPlainText(); assert "Hola mundo" in t2 and "Segundo bloque" in t2, t2
# progreso y notas
d._on_progress(42.0); assert "42" in d.status_label.text()
d._on_tool_finished("x", False, "ok"); assert not d.status_label.isVisible()
d._append_note("nota"); d._on_usage("Tokens 1 / 2")
# dialogos
for pid in providers.PROVIDERS:
    lg = dialogs.LoginDialog(pid, d)
s = dialogs.SettingsDialog("deepseek", d)
s.price_in.setValue(0.25); s.price_out.setValue(1.5); s.budget_usd.setValue(2); s.compact.setValue(30000); s.readonly.setChecked(True); s._save()
assert settings.get_price("deepseek", settings.get_model("deepseek")) == (0.25, 1.5) and settings.read_only() and settings.compact_threshold() == 30000 and settings.budget_usd() == 2
d.readonly_cb.setChecked(settings.read_only()); assert d.readonly_cb.isChecked(); d.readonly_cb.setChecked(False); assert not settings.read_only()
dialogs.ConfirmDialog("t", "s", "{\n}", True, d)
# envio sin clave abre login (no bloquea: parcheamos exec)
dock.LoginDialog.exec = lambda self: 0
settings._session_keys.clear(); settings.QgsSettings._d.clear(); settings.set_provider("deepseek")
d.input.setPlainText("hola"); d._send()
print("GUI smoke OK")
