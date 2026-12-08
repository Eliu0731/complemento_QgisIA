import sys, types
import os as _os; _H = _os.path.dirname(_os.path.abspath(__file__)); sys.path.insert(0, _H); sys.path.insert(0, _os.path.join(_H, "..", "plugin"))
sys.modules["processing"] = types.ModuleType("processing")
from qgis_claude_agent import tools
tb = tools.ToolBox("IFACE", lambda *a: (True, False))
print(tb.execute("run_pyqgis", {"code": "print('hola', iface)\nresult = {'n': 3}", "description": "t"}))
print(tb.execute("run_pyqgis", {"code": "1/0", "description": "t"})[1])
